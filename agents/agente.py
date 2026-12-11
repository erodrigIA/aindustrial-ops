"""S4 · E4 · T11 · Agente con LangGraph y 3 herramientas de SOLO LECTURA.

  buscar_docs(pregunta)                      → agents.rag.buscar (k=3): trozos de la documentación
  consultar_inspeccion(lote | desde, hasta)  → agents.datos.inspeccion: SQL fijo y parametrizado sobre S3
  estado_equipos(desde, hasta)               → latidos y caídas de pc-01 (PostgreSQL) y del KNOT (BigQuery);
                                               caída = 3 latidos perdidos según el intervalo que trae cada latido

El grafo tiene dos nodos: "modelo" (Claude, con las herramientas) y "herramientas" (las ejecuta y devuelve el
resultado). Vuelve al modelo hasta que contesta sin pedir herramientas, con un máximo de MAX_VUELTAS llamadas.
El modelo nunca escribe SQL. Claude se llama con el SDK de Anthropic directo (sin LangChain), el mismo modelo que
el RAG (RAG_MODELO, Haiku por defecto), sin fallback a otro modelo; cada llamada suma su costo a data/rag_costos.csv.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, TypedDict
from zoneinfo import ZoneInfo

from langgraph.graph import END, START, StateGraph

from agents import datos, rag, trazas

MAX_VUELTAS = 4
MAX_FILAS = 48  # filas por lista en lo que vuelve una herramienta (por hora, caídas), para no inflar tokens

SYSTEM = (
    "Sos el asistente de aindustrial-ops, un sistema de inspección visual de tornillos. Respondé en español y "
    "breve: unas pocas oraciones o una lista corta. No repitas la misma idea. Usá las herramientas: "
    "buscar_docs para procedimientos y documentación, consultar_inspeccion para piezas, % NOK y alertas, "
    "estado_equipos para latidos y caídas. Los números salen SOLO de lo que devuelven las herramientas: nunca "
    "inventes, estimes ni recalcules un número. Cuando uses la documentación, citá la fuente entre corchetes "
    "así: [archivo · sección]. Si ni la documentación ni los datos tienen la respuesta, respondé exactamente "
    f'"{rag.NO_ESTA}" y nada más.'
)

HERRAMIENTAS = [
    {"name": "buscar_docs",
     "description": "Busca en la documentación del proyecto (manual de calidad, formato del informe, planes y "
                    "verificaciones) los 3 trozos más parecidos a la pregunta. Devuelve fuente, sección y texto.",
     "input_schema": {"type": "object", "properties": {
         "pregunta": {"type": "string", "description": "Qué buscar, en español"}}, "required": ["pregunta"]}},
    {"name": "consultar_inspeccion",
     "description": "Datos de inspección de un lote o de un período: piezas, OK, NOK, EMPTY, % NOK (NOK/(OK+NOK)), "
                    "% NOK por hora, alertas de NOK alto y el umbral de alerta configurado. Pasá lote, o "
                    "desde/hasta (ISO, hora de Montevideo). Sin nada: las últimas 24 h.",
     "input_schema": {"type": "object", "properties": {
         "lote": {"type": "string", "description": "Código del lote, por ejemplo SCR-261209-01"},
         "desde": {"type": "string", "description": "Inicio, AAAA-MM-DD o AAAA-MM-DDTHH:MM"},
         "hasta": {"type": "string", "description": "Fin, AAAA-MM-DD o AAAA-MM-DDTHH:MM"}}}},
    {"name": "estado_equipos",
     "description": "Latidos y caídas de los equipos (nodo pc-01 y KNOT) en un período: intervalo de latido de "
                    "cada uno, corte de caída (3 latidos perdidos) y la lista de caídas. Sin fechas: últimas 24 h.",
     "input_schema": {"type": "object", "properties": {
         "desde": {"type": "string", "description": "Inicio, AAAA-MM-DD o AAAA-MM-DDTHH:MM"},
         "hasta": {"type": "string", "description": "Fin, AAAA-MM-DD o AAAA-MM-DDTHH:MM"}}}},
]


# ---------- herramientas (solo lectura) ----------
def _recortar(x: Any) -> Any:
    if isinstance(x, list):
        return [_recortar(v) for v in x[:MAX_FILAS]] + ([f"... {len(x) - MAX_FILAS} filas más"] if len(x) > MAX_FILAS else [])
    if isinstance(x, dict):
        return {k: _recortar(v) for k, v in x.items()}
    return x


def buscar_docs(pregunta: str) -> dict:
    trozos = rag.buscar(pregunta, k=rag.K_POR_DEFECTO)
    return {"trozos": [{"fuente": f"{t['fuente']} · {t['titulo']}", "texto": t["texto"]} for t in trozos]}


def consultar_inspeccion(lote: str | None = None, desde: str | None = None, hasta: str | None = None) -> dict:
    return datos.inspeccion(lote=lote or None, desde=desde, hasta=hasta)


def estado_equipos(desde: str | None = None, hasta: str | None = None) -> dict:
    from agents import bq
    ini, fin = datos.periodo(desde, hasta)
    equipos = datos.equipos_nodo(ini.isoformat(), fin.isoformat())
    try:
        equipos.append(datos.resumen_equipo(bq.KNOT, bq.latidos(ini, fin), min(fin, datetime.now(ini.tzinfo))))
    except bq.BQError as e:
        equipos.append({"equipo": bq.KNOT, "sin_datos": str(e)})
    return {"desde": ini.isoformat(timespec="seconds"), "hasta": fin.isoformat(timespec="seconds"), "equipos": equipos}


FUNCIONES = {"buscar_docs": buscar_docs, "consultar_inspeccion": consultar_inspeccion, "estado_equipos": estado_equipos}


def ejecutar(nombre: str, entrada: dict) -> str:
    """Corre una herramienta y devuelve JSON. Un error vuelve como texto al modelo (no corta el agente)."""
    f = FUNCIONES.get(nombre)
    if f is None:
        return json.dumps({"error": f"herramienta desconocida: {nombre}"}, ensure_ascii=False)
    try:
        return json.dumps(_recortar(f(**(entrada or {}))), ensure_ascii=False, default=str)
    except TypeError:
        return json.dumps({"error": f"parámetros no válidos para {nombre}"}, ensure_ascii=False)
    except (datos.DatosError, rag.RagError) as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)


# ---------- grafo ----------
class Estado(TypedDict, total=False):
    modelo: str
    mensajes: list
    vueltas: int
    herramientas: list
    fuentes: list
    respuesta: str
    tokens_entrada: int
    tokens_salida: int
    tokens_cache: int
    costo_usd: float
    pide_herramientas: bool  # tiene que estar acá: LangGraph filtra el estado según esta clase


def _bloque(b) -> dict:
    """Bloque de la respuesta de Claude como dict, para mandarlo de vuelta en el historial."""
    if isinstance(b, dict):
        return b
    return b.model_dump(exclude_none=True) if hasattr(b, "model_dump") else dict(vars(b))


def _pedido(modelo: str, mensajes: list) -> dict:
    pedido = {"model": modelo, "max_tokens": rag.MAX_TOKENS,
              "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
              "tools": HERRAMIENTAS, "messages": mensajes}
    if modelo in rag.CON_EFFORT:
        pedido["output_config"] = {"effort": rag.EFFORT}
    return pedido


def construir(client, costos_csv=None):
    """Grafo compilado. client: anthropic.Anthropic (o uno simulado en los tests)."""

    def modelo(e: Estado) -> Estado:
        r, uso = rag.llamar_y_registrar(client, _pedido(e["modelo"], e["mensajes"]), "agente.modelo", costos_csv,
                                        metadata={"vuelta": e.get("vueltas", 0) + 1})
        bloques = [_bloque(b) for b in r.content]
        texto = "".join(b.get("text", "") for b in bloques if b.get("type") == "text").strip()
        if r.stop_reason == "refusal":
            texto = "Claude no respondió esta pregunta por sus reglas de seguridad."
        elif r.stop_reason == "max_tokens":
            texto += "\n\n[respuesta cortada: llegó al máximo de tokens]"
        return {"mensajes": e["mensajes"] + [{"role": "assistant", "content": bloques}],
                "vueltas": e.get("vueltas", 0) + 1, "respuesta": texto,
                "pide_herramientas": r.stop_reason == "tool_use",
                "tokens_entrada": e.get("tokens_entrada", 0) + uso["tokens_entrada"],
                "tokens_salida": e.get("tokens_salida", 0) + uso["tokens_salida"],
                "tokens_cache": e.get("tokens_cache", 0) + uso["tokens_cache"],
                "costo_usd": round(e.get("costo_usd", 0.0) + (uso["costo_usd"] or 0.0), 6)}

    def herramientas(e: Estado) -> Estado:
        usos = [b for b in e["mensajes"][-1]["content"] if b.get("type") == "tool_use"]
        resultados, usadas, fuentes = [], list(e.get("herramientas", [])), list(e.get("fuentes", []))
        for b in usos:
            with trazas.observacion(b["name"], "tool", input=b.get("input") or {}) as obs:
                salida = ejecutar(b["name"], b.get("input") or {})
                trozos = json.loads(salida).get("trozos", []) if b["name"] == "buscar_docs" else []
                obs.update(output=salida, metadata={"trozos": [t["fuente"] for t in trozos]}
                           if trozos else None)
            usadas.append(b["name"])
            for t in trozos:
                if t["fuente"] not in fuentes:
                    fuentes.append(t["fuente"])
            resultados.append({"type": "tool_result", "tool_use_id": b["id"], "content": salida})
        return {"mensajes": e["mensajes"] + [{"role": "user", "content": resultados}],
                "herramientas": usadas, "fuentes": fuentes}

    def siguiente(e: Estado) -> str:
        if e.get("pide_herramientas") and e.get("vueltas", 0) < MAX_VUELTAS:
            return "herramientas"
        return END

    g = StateGraph(Estado)
    g.add_node("modelo", modelo)
    g.add_node("herramientas", herramientas)
    g.add_edge(START, "modelo")
    g.add_conditional_edges("modelo", siguiente, ["herramientas", END])
    g.add_edge("herramientas", "modelo")
    return g.compile()


def preguntar(pregunta: str, client=None, modelo: str | None = None, costos_csv=None) -> dict:
    """Corre el agente. Devuelve {respuesta, herramientas, fuentes, vueltas, modelo, tokens_*, costo_usd}."""
    modelo = modelo or rag.modelo_configurado()
    ahora = datetime.now(ZoneInfo(datos.ZONA)).strftime("%Y-%m-%d %H:%M")
    inicial = {"modelo": modelo, "vueltas": 0, "herramientas": [], "fuentes": [],
               "mensajes": [{"role": "user", "content": f"(Ahora en Montevideo: {ahora})\n\n{pregunta}"}]}
    with trazas.observacion("agente", "agent", input=pregunta, metadata={"modelo": modelo}) as obs:
        final = construir(client or rag._cliente(), costos_csv).invoke(inicial)
        respuesta = final.get("respuesta") or ""
        if final.get("pide_herramientas"):
            respuesta = (respuesta + "\n\n" if respuesta else "") + f"[el agente cortó tras {MAX_VUELTAS} llamadas]"
        out = {"respuesta": respuesta, "herramientas": final.get("herramientas", []),
               "fuentes": final.get("fuentes", []), "vueltas": final.get("vueltas", 0), "modelo": modelo,
               **{k: final.get(k, 0) for k in ("tokens_entrada", "tokens_salida", "tokens_cache", "costo_usd")}}
        obs.update(output=respuesta, metadata={k: v for k, v in out.items() if k != "respuesta"})
    return {**out, "traza": obs.trace_id}
