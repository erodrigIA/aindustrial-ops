"""S4 · RAG sobre la documentación del proyecto (rag.trozos en pgvector).

- buscar(pregunta, k): los k trozos más parecidos por coseno, con su fuente.
- responder(pregunta, k): Claude responde solo con esos trozos (bloques "document" con citas) y dice
  "No está en la documentación" si no está. Devuelve también el costo en USD y lo anota en data/rag_costos.csv.

Modelo: RAG_MODELO en infra/.env (vacío = claude-haiku-5-5, el más barato). Sin fallback del servidor: nunca pasa
a un modelo más caro.
La clave sale de ANTHROPIC_API_KEY en infra/.env: se carga en el entorno del proceso y nunca se imprime.
Los errores (base caída, sin clave, sin conexión, límite de uso) se levantan como RagError con un mensaje en español.
"""
from __future__ import annotations

import csv
import os
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from agents.db import ENV_FILE, ROOT, conectar, leer_env

MODELO_EMB = "intfloat/multilingual-e5-small"   # el mismo que tools/rag_indexar.py
MODELO_POR_DEFECTO = "claude-haiku-5-5"
MAX_TOKENS = 1000
EFFORT = "low"
K_POR_DEFECTO = 3
NO_ESTA = "No está en la documentación."
COSTOS_CSV = ROOT / "data" / "rag_costos.csv"   # data/ no va a git
COLUMNAS_CSV = ["fecha", "modelo", "tokens_entrada", "tokens_salida", "tokens_cache", "costo_usd"]

# Precios en USD por millón de tokens, de https://platform.claude.com/docs/en/about-claude/pricing
# (consultada el 2026-12-09; la página no tiene fecha): entrada, escritura de caché 5 min, lectura de caché, salida.
# Haiku 5.5 cobra más si el prompt (entrada + caché) pasa de 100.000 tokens.
PRECIOS = {
    "claude-haiku-5-5":  {"entrada": 0.10, "cache_escritura": 0.125, "cache_lectura": 0.01, "salida": 0.50,
                          "largo": {"desde": 100_000, "entrada": 0.50, "cache_escritura": 0.625,
                                    "cache_lectura": 0.05, "salida": 2.50}},
    "claude-sonnet-5-5": {"entrada": 2.00, "cache_escritura": 2.50, "cache_lectura": 0.10, "salida": 10.00},
    "claude-opus-5-5":   {"entrada": 4.00, "cache_escritura": 5.00, "cache_lectura": 0.20, "salida": 20.00},
    "claude-haiku-4-5":  {"entrada": 1.00, "cache_escritura": 1.25, "cache_lectura": 0.10, "salida": 5.00},
}
# Modelos que aceptan output_config.effort (Haiku 4.5 da error con effort).
CON_EFFORT = {"claude-haiku-5-5", "claude-sonnet-5-5", "claude-sonnet-5", "claude-opus-5-5", "claude-opus-5",
              "claude-opus-4-8", "claude-opus-4-7", "claude-opus-4-6", "claude-sonnet-4-6"}

SYSTEM = (
    "Sos el asistente de documentación de aindustrial-ops, un sistema de inspección visual de tornillos. "
    "Respondé en español y breve: unas pocas oraciones o una lista corta, sin repetir la pregunta. No repitas la "
    "misma idea. Usá solo lo "
    "que dicen los documentos que vienen en el mensaje del usuario: no agregues conocimiento general ni supongas "
    "datos (las citas se agregan solas). Si los documentos no tienen la respuesta, respondé exactamente "
    f'"{NO_ESTA}" y nada más.'
)


class RagError(Exception):
    """Error esperable (base, clave, red, límite) con un mensaje en español para mostrar tal cual."""


def modelo_configurado() -> str:
    """RAG_MODELO del entorno o de infra/.env; vacío o ausente = claude-haiku-5-5."""
    valor = os.environ.get("RAG_MODELO") or (leer_env(ENV_FILE).get("RAG_MODELO", "") if ENV_FILE.exists() else "")
    return valor.strip() or MODELO_POR_DEFECTO


# ---------- buscar ----------
@lru_cache(maxsize=1)
def _embedder():
    """El modelo de embeddings se carga una sola vez por proceso (tarda unos segundos en CPU)."""
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(MODELO_EMB, device="cpu")


def buscar(pregunta: str, k: int = K_POR_DEFECTO, conn=None, embedder=None, fuente: str | None = None) -> list[dict]:
    """Los k trozos más parecidos a la pregunta: [{fuente, titulo, texto, similitud}], del más parecido al menos.
    Con fuente (S5), solo trozos de esa fuente (por ejemplo "referencia/manual.md")."""
    vector = (embedder or _embedder()).encode(f"query: {pregunta}", normalize_embeddings=True)
    if fuente is None:
        sql = ("SELECT fuente, titulo, texto, 1 - (embedding <=> %s) AS similitud "
               "FROM rag.trozos ORDER BY embedding <=> %s LIMIT %s")
        params = (vector, vector, k)
    else:
        sql = ("SELECT fuente, titulo, texto, 1 - (embedding <=> %s) AS similitud "
               "FROM rag.trozos WHERE fuente = %s ORDER BY embedding <=> %s LIMIT %s")
        params = (vector, fuente, vector, k)
    propia = conn is None
    try:
        if propia:
            conn = conectar()
        filas = conn.execute(sql, params).fetchall()
    except RagError:
        raise
    except Exception as e:  # noqa: BLE001  psycopg.OperationalError y similares
        raise RagError(f"No pude leer los documentos en PostgreSQL (¿está levantada la infra en localhost:5433?): {e}") from None
    finally:
        if propia and conn is not None:
            conn.close()
    return [{"fuente": f, "titulo": t, "texto": x, "similitud": round(float(s), 3)} for f, t, x, s in filas]


# ---------- costo ----------
def costo_usd(modelo: str, entrada: int, salida: int, cache_lectura: int = 0, cache_escritura: int = 0) -> float | None:
    """Costo de una llamada en USD con la tabla PRECIOS. None si el modelo no está en la tabla."""
    p = PRECIOS.get(modelo)
    if p is None:
        return None
    largo = p.get("largo")
    if largo and entrada + cache_lectura + cache_escritura > largo["desde"]:
        p = largo
    total = (entrada * p["entrada"] + cache_escritura * p["cache_escritura"]
             + cache_lectura * p["cache_lectura"] + salida * p["salida"]) / 1_000_000
    return round(total, 6)


def registrar_costo(modelo: str, entrada: int, salida: int, cache: int, costo: float | None,
                    archivo: Path | None = None) -> None:
    """Agrega una línea al CSV de costos (sin la pregunta ni la clave). Crea el archivo con encabezado."""
    archivo = archivo or COSTOS_CSV
    archivo.parent.mkdir(parents=True, exist_ok=True)
    nuevo = not archivo.exists()
    with archivo.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if nuevo:
            w.writerow(COLUMNAS_CSV)
        w.writerow([datetime.now().astimezone().isoformat(timespec="seconds"), modelo, entrada, salida, cache,
                    "" if costo is None else f"{costo:.6f}"])


def resumen_costos(archivo: Path | None = None) -> dict:
    """Total, promedio por pregunta, costo por día y proyección a 7 y 30 días (con el promedio de los días con uso)."""
    archivo = archivo or COSTOS_CSV
    filas = list(csv.DictReader(archivo.open(encoding="utf-8"))) if archivo.exists() else []
    costos = [(f["fecha"][:10], f["modelo"], float(f["costo_usd"])) for f in filas if f.get("costo_usd")]
    por_dia: dict[str, float] = {}
    por_modelo: dict[str, list[float]] = {}
    for dia, modelo, c in costos:
        por_dia[dia] = por_dia.get(dia, 0.0) + c
        por_modelo.setdefault(modelo, []).append(c)
    total = sum(c for _, _, c in costos)
    diario = total / len(por_dia) if por_dia else 0.0
    return {"preguntas": len(costos), "total": total,
            "promedio": total / len(costos) if costos else 0.0,
            "por_dia": dict(sorted(por_dia.items())),
            "por_modelo": {m: (len(v), sum(v)) for m, v in sorted(por_modelo.items())},
            "proyeccion_7": diario * 7, "proyeccion_30": diario * 30}


# ---------- responder ----------
def cargar_clave() -> None:
    """Pone ANTHROPIC_API_KEY de infra/.env en el entorno del proceso (si no estaba ya). No la imprime."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return
    clave = leer_env(ENV_FILE).get("ANTHROPIC_API_KEY", "") if ENV_FILE.exists() else ""
    if not clave:
        raise RagError("Falta ANTHROPIC_API_KEY en infra/.env (o en el entorno).")
    os.environ["ANTHROPIC_API_KEY"] = clave


def _cliente():
    import anthropic
    cargar_clave()
    return anthropic.Anthropic()


def _documentos(trozos: list[dict]) -> list[dict]:
    """Cada trozo es un bloque "document" de texto con título "fuente · título" y citas habilitadas."""
    return [{"type": "document",
             "source": {"type": "text", "media_type": "text/plain", "data": t["texto"]},
             "title": f"{t['fuente']} · {t['titulo']}",
             "citations": {"enabled": True}} for t in trozos]


def _pedido(modelo: str, pregunta: str, trozos: list[dict]) -> dict:
    pedido = {
        "model": modelo,
        "max_tokens": MAX_TOKENS,
        # cache_control en el system: solo cachea si el prefijo llega al mínimo del modelo (512 tokens en Haiku 5.5)
        "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": _documentos(trozos) + [{"type": "text", "text": pregunta}]}],
    }
    if modelo in CON_EFFORT:
        pedido["output_config"] = {"effort": EFFORT}
    return pedido


def _llamar(client, pedido: dict):
    import anthropic
    try:
        return client.messages.create(**pedido)
    except anthropic.AuthenticationError:
        raise RagError("La clave de Anthropic no es válida (revisá ANTHROPIC_API_KEY en infra/.env).") from None
    except anthropic.PermissionDeniedError:
        raise RagError("La clave de Anthropic no tiene permiso para este modelo o esta función.") from None
    except anthropic.NotFoundError:
        raise RagError(f"El modelo {pedido['model']} no existe o no está disponible (revisá RAG_MODELO).") from None
    except anthropic.RateLimitError:
        raise RagError("Se alcanzó el límite de uso de la API de Anthropic. Probá de nuevo en un rato.") from None
    except anthropic.BadRequestError as e:
        raise RagError(f"La API de Anthropic rechazó el pedido: {e.message}") from None
    except anthropic.APIStatusError as e:
        raise RagError(f"Error de la API de Anthropic ({e.status_code}). Probá de nuevo más tarde.") from None
    except anthropic.APIConnectionError:  # incluye APITimeoutError
        raise RagError("No hay conexión con la API de Anthropic (¿internet?).") from None


def _salida(r):
    """Lo que devolvió Claude, para la traza: el texto y las herramientas pedidas."""
    texto = "".join(getattr(b, "text", "") for b in r.content if getattr(b, "type", "") == "text")
    usos = [{"herramienta": b.name, "entrada": b.input} for b in r.content if getattr(b, "type", "") == "tool_use"]
    return {"texto": texto, "herramientas": usos} if usos else texto


def llamar_y_registrar(client, pedido: dict, nombre: str, costos_csv: Path | None = None,
                       metadata: dict | None = None):
    """Una llamada a Claude: costo en data/rag_costos.csv y generación en Langfuse (si hay).

    Devuelve (respuesta, uso) con uso = {modelo, tokens_entrada, tokens_salida, tokens_cache, costo_usd}.
    """
    from agents import trazas
    modelo = pedido["model"]
    with trazas.observacion(nombre, "generation", model=modelo, input=pedido["messages"], metadata=metadata,
                            model_parameters={"max_tokens": pedido["max_tokens"]}) as obs:
        r = _llamar(client, pedido)
        u = r.usage
        lectura = getattr(u, "cache_read_input_tokens", 0) or 0
        escritura = getattr(u, "cache_creation_input_tokens", 0) or 0
        costo = costo_usd(modelo, u.input_tokens, u.output_tokens, lectura, escritura)
        registrar_costo(modelo, u.input_tokens, u.output_tokens, lectura + escritura, costo, costos_csv)
        obs.update(output=_salida(r),
                   usage_details={"input": u.input_tokens, "output": u.output_tokens,
                                  "cache_read_input_tokens": lectura, "cache_creation_input_tokens": escritura},
                   cost_details={"total": costo},
                   metadata={**(metadata or {}), "stop_reason": r.stop_reason})
    return r, {"modelo": modelo, "tokens_entrada": u.input_tokens, "tokens_salida": u.output_tokens,
               "tokens_cache": lectura + escritura, "costo_usd": costo, "traza": obs.trace_id}


def responder(pregunta: str, k: int = K_POR_DEFECTO, client=None, trozos: list[dict] | None = None,
              modelo: str | None = None, costos_csv: Path | None = None) -> dict:
    """Respuesta de Claude con los k trozos más parecidos.

    Devuelve {respuesta, fuentes, similitud_max, modelo, tokens_entrada, tokens_salida, tokens_cache, costo_usd}.
    Las fuentes salen de las citas reales (títulos "fuente · sección"), sin repetir y en orden de aparición.
    Cada llamada a Claude agrega una línea a data/rag_costos.csv.
    """
    modelo = modelo or modelo_configurado()
    trozos = buscar(pregunta, k) if trozos is None else trozos
    sim_max = max((t["similitud"] for t in trozos), default=None)
    if not trozos:
        return {"respuesta": NO_ESTA, "fuentes": [], "similitud_max": None, "modelo": modelo,
                "tokens_entrada": 0, "tokens_salida": 0, "tokens_cache": 0, "costo_usd": 0.0}

    r, uso = llamar_y_registrar(client or _cliente(), _pedido(modelo, pregunta, trozos), "rag.responder", costos_csv,
                                metadata={"trozos": [f"{t['fuente']} · {t['titulo']} ({t['similitud']:.2f})"
                                                     for t in trozos]})
    uso = {"similitud_max": sim_max, **uso}

    if r.stop_reason == "refusal":
        motivo = getattr(getattr(r, "stop_details", None), "category", None)
        return {"respuesta": "Claude no respondió esta pregunta por sus reglas de seguridad"
                             + (f" (categoría: {motivo})" if motivo else "") + ". Reformulala o consultá los documentos a mano.",
                "fuentes": [], **uso}

    textos, fuentes = [], []
    for bloque in r.content:
        if bloque.type != "text":
            continue  # thinking, etc.
        textos.append(bloque.text)
        for cita in getattr(bloque, "citations", None) or []:
            titulo = getattr(cita, "document_title", None)
            if titulo and titulo not in fuentes:
                fuentes.append(titulo)
    respuesta = "".join(textos).strip()
    if r.stop_reason == "max_tokens":
        respuesta += "\n\n[respuesta cortada: llegó al máximo de tokens]"
    return {"respuesta": respuesta, "fuentes": fuentes, **uso}
