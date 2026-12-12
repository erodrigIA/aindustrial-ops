"""S5 · E2 · Agente 1: propone una acción del manual de referencia para una alerta o un lote.

Una sola llamada a Claude (sin el bucle del agente de S4), con salida estructurada: la herramienta
`proponer_accion` con tool_choice forzado. Las acciones posibles salen de la tabla "## Acciones" del manual
vigente (agents/referencia.py): el enum se arma en cada llamada, en el código no hay ninguna lista fija.
Solo usa el manual vigente (búsqueda filtrada por fuente) y los datos de S3 (agents/datos.py, solo lectura).

Después de la llamada, Python controla la respuesta sin volver a llamar a Claude: la acción está en el manual,
los números son los de la base y las citas son del manual. Si algo no coincide, la propuesta se devuelve igual
con controles {ok: false, errores: [...]}; no se corrige ni se reintenta. La decisión es de una persona (E4).
"""
from __future__ import annotations

import json

from agents import datos, rag, referencia

HERRAMIENTA = "proponer_accion"
MAX_TOKENS = 600
K = 3
BUSQUEDAS = ["qué hacer si un lote tiene NOK alto y a quién avisar", "acciones"]

SYSTEM = (
    "Sos el asistente de calidad de una línea de inspección visual de tornillos. Ante una alerta de % NOK, "
    "proponés qué hacer. Elegí una sola acción de la tabla \"Acciones\" del manual, por su id. Usá solo los trozos "
    "del manual y los datos que vienen en el mensaje, sin conocimiento general. Los números se copian tal cual de "
    "los datos: no los calcules ni los redondees. El motivo va en español, en 2 o 3 oraciones. Las citas son los "
    "títulos de los trozos que usaste, tal como vienen. La decisión final es de una persona: vos solo proponés."
)


class PropuestaError(Exception):
    """Error esperable (alerta inexistente, lote sin datos, manual sin acciones) con un mensaje claro."""


# ---------- datos, sin Claude ----------
SQL_ALERTA = """
SELECT id, lot, hora AT TIME ZONE 'America/Montevideo' AS hora, node_id, piezas, pct_nok, umbral_pct
FROM inspeccion.alertas WHERE id = %s"""


def leer_alerta(alerta_id: int, conn) -> dict:
    cur = conn.execute(SQL_ALERTA, (alerta_id,))
    fila = cur.fetchone()
    if fila is None:
        raise PropuestaError(f"no existe la alerta {alerta_id} en inspeccion.alertas")
    a = dict(zip([c.name for c in cur.description], fila))
    return {"id": a["id"], "lote": a["lot"], "hora": str(a["hora"]), "nodo": a["node_id"],
            "piezas_hora": int(a["piezas"]), "pct_nok_hora": float(a["pct_nok"]), "umbral_pct": float(a["umbral_pct"])}


def numeros_de(d: dict) -> dict:
    """Los números de la propuesta, tal como salen de datos.inspeccion (lo que Claude tiene que copiar)."""
    t = d["total"]
    return {"pct_nok": None if t["pct_nok"] is None else float(t["pct_nok"]),
            "umbral_pct": float(d["umbral"]["pct"]), "piezas": int(t["piezas"]), "nok": int(t["nok"])}


def trozos_manual(buscar=None) -> list[dict]:
    """Dos búsquedas solo en el manual vigente (k=3 cada una), sin repetir trozos."""
    buscar = buscar or rag.buscar
    out, vistos = [], set()
    for pregunta in BUSQUEDAS:
        for t in buscar(pregunta, K, fuente=referencia.FUENTE):
            clave = (t["titulo"], t["texto"])
            if clave not in vistos:
                vistos.add(clave)
                out.append(t)
    return out


# ---------- la llamada ----------
def herramienta(ids: list[str]) -> dict:
    """La herramienta proponer_accion con el enum armado con los ids del manual vigente."""
    numero = {"type": "number"}
    return {
        "name": HERRAMIENTA,
        "description": "Registra la acción propuesta para la alerta, con su motivo, los números copiados de los "
                       "datos y las citas del manual. Una persona la aprueba o la rechaza después.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["accion", "motivo", "numeros", "citas"],
            "properties": {
                "accion": {"type": "string", "enum": list(ids),
                           "description": "id de una fila de la tabla Acciones del manual"},
                "motivo": {"type": "string", "description": "2 o 3 oraciones en español"},
                "numeros": {"type": "object", "additionalProperties": False,
                            "required": ["pct_nok", "umbral_pct", "piezas", "nok"],
                            "properties": {"pct_nok": numero, "umbral_pct": numero,
                                           "piezas": {"type": "integer"}, "nok": {"type": "integer"}},
                            "description": "copiados tal cual de los datos, nunca calculados"},
                "citas": {"type": "array", "items": {"type": "string"},
                          "description": "títulos de los trozos del manual usados (\"referencia/manual.md · sección\")"},
            },
        },
    }


def _tabla(acciones: list[dict]) -> str:
    filas = "\n".join(f"| {a['id']} | {a['cuando']} | {a['avisar']} |" for a in acciones)
    return "| id | Cuándo | A quién avisar |\n|---|---|---|\n" + filas


def resumen_datos(d: dict) -> dict:
    """Lo que ven los agentes del lote: período, umbral (pct y min_piezas) y totales."""
    return {"lote": d.get("lote"), "desde": d.get("desde"), "hasta": d.get("hasta"), "umbral": d["umbral"],
            "total": d["total"]}


def pedido(modelo: str, acciones: list[dict], trozos: list[dict], datos_lote: dict, alerta: dict | None,
           nota: str | None = None) -> dict:
    documentos = [{"type": "document", "source": {"type": "text", "media_type": "text/plain", "data": t["texto"]},
                   "title": f"{t['fuente']} · {t['titulo']}"} for t in trozos]
    contexto = {**resumen_datos(datos_lote), "numeros_a_copiar": numeros_de(datos_lote), "alerta": alerta}
    texto = (f"Tabla Acciones del manual vigente:\n\n{_tabla(acciones)}\n\n"
             f"Datos del lote (base de inspección):\n{json.dumps(contexto, ensure_ascii=False, indent=1, default=str)}\n\n"
             + (f"Observación del operador: {nota}\n\n" if nota else "")
             + f"Proponé una acción con la herramienta {HERRAMIENTA}.")
    p = {
        "model": modelo,
        "max_tokens": MAX_TOKENS,
        "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        "tools": [herramienta([a["id"] for a in acciones])],
        "tool_choice": {"type": "tool", "name": HERRAMIENTA},
        # sin pensamiento: Haiku 5.5 piensa por defecto y no se puede pensar con una herramienta forzada
        "thinking": {"type": "disabled"},
        "messages": [{"role": "user", "content": documentos + [{"type": "text", "text": texto}]}],
    }
    if modelo in rag.CON_EFFORT:
        p["output_config"] = {"effort": "low"}  # "disabled" solo vale con effort high o menos
    return p


def entrada_de(r) -> dict | None:
    """El input de la herramienta proponer_accion, o None si Claude no la usó."""
    for b in r.content:
        if getattr(b, "type", "") == "tool_use" and b.name == HERRAMIENTA:
            return b.input if isinstance(b.input, dict) else json.loads(b.input)
    return None


# ---------- controles, sin Claude ----------
def controlar(entrada: dict | None, ids: list[str], numeros: dict) -> dict:
    errores = []
    if entrada is None:
        return {"ok": False, "errores": [f"Claude no devolvió la herramienta {HERRAMIENTA}"]}
    if entrada.get("accion") not in ids:
        errores.append(f"acción fuera del manual vigente: {entrada.get('accion')!r} (válidas: {', '.join(ids)})")
    dados = entrada.get("numeros") or {}
    for clave, esperado in numeros.items():
        valor = dados.get(clave)
        igual = (valor is None and esperado is None) or (
            valor is not None and esperado is not None and abs(float(valor) - float(esperado)) < 1e-9)
        if not igual:
            errores.append(f"número distinto en {clave}: {valor!r} (en la base: {esperado!r})")
    citas = entrada.get("citas") or []
    if not citas:
        errores.append("no cita el manual")
    for c in citas:
        if not str(c).startswith(f"{referencia.FUENTE} · "):
            errores.append(f"cita de otra fuente: {c!r}")
    return {"ok": not errores, "errores": errores}


# ---------- proponer ----------
def proponer(alerta_id: int | None = None, lote: str | None = None, client=None, conn=None, buscar=None,
             modelo: str | None = None, costos_csv=None, datos_lote: dict | None = None,
             nota: str | None = None) -> dict:
    """Propuesta para una alerta o un lote: {accion, motivo, numeros, citas, controles, version_manual, modelo,
    costo_usd, trozos}. Lanza PropuestaError (sin llamar a Claude) si falta la alerta, el lote no tiene datos o el
    manual no tiene acciones. datos_lote (evaluación) reemplaza el SQL; nota es una observación del operador."""
    alerta = None
    if datos_lote is not None:
        d, lote = datos_lote, datos_lote.get("lote") or lote
    else:
        if (alerta_id is None) == (lote is None):
            raise PropuestaError("indicá una alerta o un lote (uno de los dos)")
        propia = conn is None
        c = conn or datos.conectar_lectura()
        try:
            alerta = leer_alerta(alerta_id, c) if alerta_id is not None else None
            lote = alerta["lote"] if alerta else lote
            if not lote:
                raise PropuestaError(f"la alerta {alerta_id} no tiene lote")
            d = datos.inspeccion(lote=lote, conn=c)
        finally:
            if propia:
                c.close()
    if d.get("sin_datos"):
        raise PropuestaError(f"no hay piezas del lote {lote} en la base: no se propone nada")
    version = referencia.vigente()["version"]
    acciones = referencia.acciones()
    if not acciones:
        raise PropuestaError("el manual vigente no tiene filas en la sección Acciones")
    ids = [a["id"] for a in acciones]
    trozos = trozos_manual(buscar)
    numeros = numeros_de(d)

    modelo = modelo or rag.modelo_configurado()
    r, uso = rag.llamar_y_registrar(client or rag._cliente(), pedido(modelo, acciones, trozos, d, alerta, nota),
                                    "proponer", costos_csv,
                                    metadata={"lote": lote, "alerta_id": alerta_id, "version_manual": version})
    entrada = entrada_de(r)
    controles = controlar(entrada, ids, numeros)
    if r.stop_reason not in ("tool_use", "end_turn"):
        controles = {"ok": False, "errores": controles["errores"] + [f"stop_reason: {r.stop_reason}"]}
    entrada = entrada or {}
    return {"accion": entrada.get("accion"), "motivo": entrada.get("motivo"), "numeros": entrada.get("numeros"),
            "citas": entrada.get("citas") or [], "controles": controles, "version_manual": version,
            "lote": lote, "alerta_id": alerta_id, "modelo": uso["modelo"], "costo_usd": uso["costo_usd"],
            "trozos": [f"{t['fuente']} · {t['titulo']}" for t in trozos]}
