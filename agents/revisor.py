"""S5 · E3 · Agente 2: revisa la propuesta del agente 1 sin confiar en ella.

1. Controles en Python, sin Claude: la acción está en la tabla "Acciones" del manual vigente; los números
   coinciden con un datos.inspeccion(lote) nuevo (usuario de solo lectura); cada cita es
   "referencia/manual.md · <sección>" y la sección existe en el manual vigente. Una versión vieja del manual es solo
   un aviso. Si un control falla, el veredicto es "objeta" sin llamar a Claude.
2. Si pasan, una llamada a Claude (REVISOR_MODELO; vacío = RAG_MODELO) con el manual vigente completo (no los
   trozos que eligió el agente 1), los datos y la propuesta: herramienta revisar_propuesta forzada, sin pensamiento.

Si objeta, la propuesta no se descarta: queda pendiente con las dos opiniones y decide una persona (E4).
"""
from __future__ import annotations

import json
import os
import re

from agents import datos, rag, referencia
from agents.db import ENV_FILE, leer_env
from agents.proponer import numeros_de, resumen_datos

HERRAMIENTA = "revisar_propuesta"
MAX_TOKENS = 400

SYSTEM = (
    "Sos el revisor. Decí si la acción propuesta es la que corresponde según la tabla Acciones y las secciones del "
    "manual, con estos datos. No recalcules números. Si objetás, sugerí la acción que corresponde (un id de la "
    "tabla). Si la columna 'Cuándo' de una fila tiene condiciones unidas por 'o', alcanza con que se cumpla una. "
    "El motivo va en español, en 1 o 2 oraciones. La decisión final es de una persona."
)


def modelo_configurado() -> str:
    """REVISOR_MODELO del entorno o de infra/.env; vacío = el del RAG (RAG_MODELO o Haiku 5.5)."""
    valor = os.environ.get("REVISOR_MODELO") or (leer_env(ENV_FILE).get("REVISOR_MODELO", "") if ENV_FILE.exists() else "")
    return valor.strip() or rag.modelo_configurado()


def secciones(md: str) -> set[str]:
    """Títulos "#" y "##" del manual (los trozos del índice se titulan con ellos)."""
    return {m.group(1).strip() for m in re.finditer(r"^#{1,2}\s+(.+?)\s*$", md.replace("\r\n", "\n"), re.M)}


def _partes_de_cita(cita: str) -> list[str] | None:
    """Secciones de una cita "referencia/manual.md · A / B (parte 1/2)"; None si no es del manual."""
    prefijo = f"{referencia.FUENTE} · "
    if not cita.startswith(prefijo):
        return None
    titulo = re.sub(r"\s*\(parte \d+/\d+\)\s*$", "", cita[len(prefijo):].strip())
    return [p.strip() for p in titulo.split(" / ") if p.strip()]


def controlar(propuesta: dict, d: dict, version: str, md: str, ids: list[str]) -> dict:
    errores, avisos = [], []
    if propuesta.get("accion") not in ids:
        errores.append(f"la acción {propuesta.get('accion')!r} no está en la tabla Acciones del manual vigente")
    if propuesta.get("version_manual") != version:
        avisos.append(f"la propuesta usó el manual {propuesta.get('version_manual')}; el vigente es {version}")
    if d.get("sin_datos"):
        errores.append(f"no hay piezas del lote {propuesta.get('lote')} en la base")
    else:
        dados = propuesta.get("numeros") or {}
        for clave, esperado in numeros_de(d).items():
            valor = dados.get(clave)
            igual = (valor is None and esperado is None) or (
                valor is not None and esperado is not None and abs(float(valor) - float(esperado)) < 1e-9)
            if not igual:
                errores.append(f"{clave} = {valor!r} en la propuesta, {esperado!r} en la base")
    citas = propuesta.get("citas") or []
    if not citas:
        errores.append("la propuesta no cita el manual")
    validas = secciones(md)
    for c in citas:
        partes = _partes_de_cita(str(c))
        if partes is None:
            errores.append(f"cita de otra fuente: {c!r}")
        elif not partes or any(p not in validas for p in partes):
            errores.append(f"cita de una sección que no está en el manual vigente: {c!r}")
    return {"ok": not errores, "errores": errores, "avisos": avisos}


def herramienta(ids: list[str]) -> dict:
    return {
        "name": HERRAMIENTA,
        "description": "Registra el veredicto del revisor sobre la acción propuesta.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["veredicto", "motivo", "accion_sugerida"],
            "properties": {
                "veredicto": {"type": "string", "enum": ["de_acuerdo", "objeta"]},
                "motivo": {"type": "string", "description": "1 o 2 oraciones en español"},
                "accion_sugerida": {"anyOf": [{"type": "string", "enum": list(ids)}, {"type": "null"}],
                                    "description": "id de la tabla Acciones que corresponde, solo si objeta; si no, null"},
            },
        },
    }


def pedido(modelo: str, md: str, ids: list[str], d: dict, propuesta: dict, nota: str | None = None) -> dict:
    sin_costo = {k: v for k, v in propuesta.items() if k not in ("costo_usd", "trozos", "controles", "modelo")}
    texto = (f"Datos del lote (base de inspección):\n{json.dumps(resumen_datos(d), ensure_ascii=False, indent=1, default=str)}\n\n"
             + (f"Observación del operador: {nota}\n\n" if nota else "")
             + f"Propuesta del agente 1:\n{json.dumps(sin_costo, ensure_ascii=False, indent=1, default=str)}\n\n"
             f"Revisala con la herramienta {HERRAMIENTA}.")
    manual = {"type": "document", "source": {"type": "text", "media_type": "text/plain", "data": md},
              "title": f"{referencia.FUENTE} (manual vigente completo)", "cache_control": {"type": "ephemeral"}}
    p = {
        "model": modelo,
        "max_tokens": MAX_TOKENS,
        "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        "tools": [herramienta(ids)],
        "tool_choice": {"type": "tool", "name": HERRAMIENTA},
        "thinking": {"type": "disabled"},  # como en proponer.py: sin pensamiento con la herramienta forzada
        "messages": [{"role": "user", "content": [manual, {"type": "text", "text": texto}]}],
    }
    if modelo in rag.CON_EFFORT:
        p["output_config"] = {"effort": "low"}
    return p


def revisar(propuesta: dict, client=None, conn=None, datos_lote: dict | None = None, nota: str | None = None,
            modelo: str | None = None, costos_csv=None) -> dict:
    """{veredicto, motivo, accion_sugerida, controles: {ok, errores, avisos}, llamo_a_claude, modelo, costo_usd}.
    datos_lote (evaluación) reemplaza el SQL."""
    version = referencia.vigente()["version"]
    md = referencia.texto()
    ids = [a["id"] for a in referencia.acciones()]
    if datos_lote is not None:
        d = datos_lote
    else:
        propia = conn is None
        c = conn or datos.conectar_lectura()
        try:
            d = datos.inspeccion(lote=propuesta.get("lote"), conn=c)
        finally:
            if propia:
                c.close()

    controles = controlar(propuesta, d, version, md, ids)
    if not controles["ok"]:
        return {"veredicto": "objeta", "motivo": "No pasa los controles: " + "; ".join(controles["errores"]),
                "accion_sugerida": None, "controles": controles, "llamo_a_claude": False, "modelo": None,
                "costo_usd": 0.0}

    modelo = modelo or modelo_configurado()
    r, uso = rag.llamar_y_registrar(client or rag._cliente(), pedido(modelo, md, ids, d, propuesta, nota), "revisar",
                                    costos_csv, metadata={"lote": propuesta.get("lote"),
                                                          "alerta_id": propuesta.get("alerta_id"),
                                                          "accion_propuesta": propuesta.get("accion")})
    entrada = next((b.input for b in r.content
                    if getattr(b, "type", "") == "tool_use" and b.name == HERRAMIENTA), None)
    if isinstance(entrada, str):
        entrada = json.loads(entrada)
    if not entrada:
        return {"veredicto": "objeta", "motivo": f"el revisor no devolvió {HERRAMIENTA} (stop_reason: {r.stop_reason})",
                "accion_sugerida": None, "controles": controles, "llamo_a_claude": True, "modelo": uso["modelo"],
                "costo_usd": uso["costo_usd"]}
    sugerida = entrada.get("accion_sugerida")
    if entrada.get("veredicto") != "objeta" or sugerida not in ids:
        sugerida = None
    return {"veredicto": entrada.get("veredicto"), "motivo": entrada.get("motivo"), "accion_sugerida": sugerida,
            "controles": controles, "llamo_a_claude": True, "modelo": uso["modelo"], "costo_usd": uso["costo_usd"]}
