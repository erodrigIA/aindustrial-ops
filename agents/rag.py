"""S4 · RAG sobre la documentación del proyecto (rag.trozos en pgvector).

- buscar(pregunta, k): los k trozos más parecidos por coseno, con su fuente.
- responder(pregunta, k): Claude responde solo con esos trozos (bloques "document" con citas) y dice
  "No está en la documentación" si no está.

La clave sale de ANTHROPIC_API_KEY en infra/.env: se carga en el entorno del proceso y nunca se imprime.
Los errores (base caída, sin clave, sin conexión, límite de uso) se levantan como RagError con un mensaje en español.
"""
from __future__ import annotations

import os
from functools import lru_cache

from agents.db import ENV_FILE, conectar, leer_env

MODELO_EMB = "intfloat/multilingual-e5-small"   # el mismo que tools/rag_indexar.py
MODELO_LLM = "claude-opus-5-5"
EFFORT = "medium"
MAX_TOKENS = 16000
BETA_FALLBACK = "server-side-fallback-2026-07-01"
NO_ESTA = "No está en la documentación."

SYSTEM = (
    "Sos el asistente de documentación de aindustrial-ops, un sistema de inspección visual de tornillos. "
    "Respondé siempre en español, claro y breve. Usá solo lo que dicen los documentos que vienen en el mensaje "
    "del usuario: no agregues conocimiento general ni supongas datos. Apoyá cada afirmación en los documentos "
    "(las citas se agregan solas). Si los documentos no tienen la respuesta, respondé exactamente "
    f'"{NO_ESTA}" y nada más.'
)


class RagError(Exception):
    """Error esperable (base, clave, red, límite) con un mensaje en español para mostrar tal cual."""


# ---------- buscar ----------
@lru_cache(maxsize=1)
def _embedder():
    """El modelo de embeddings se carga una sola vez por proceso (tarda unos segundos en CPU)."""
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(MODELO_EMB, device="cpu")


def buscar(pregunta: str, k: int = 5, conn=None, embedder=None) -> list[dict]:
    """Los k trozos más parecidos a la pregunta: [{fuente, titulo, texto, similitud}], del más parecido al menos."""
    vector = (embedder or _embedder()).encode(f"query: {pregunta}", normalize_embeddings=True)
    sql = ("SELECT fuente, titulo, texto, 1 - (embedding <=> %s) AS similitud "
           "FROM rag.trozos ORDER BY embedding <=> %s LIMIT %s")
    propia = conn is None
    try:
        if propia:
            conn = conectar()
        filas = conn.execute(sql, (vector, vector, k)).fetchall()
    except RagError:
        raise
    except Exception as e:  # noqa: BLE001  psycopg.OperationalError y similares
        raise RagError(f"No pude leer los documentos en PostgreSQL (¿está levantada la infra en localhost:5433?): {e}") from None
    finally:
        if propia and conn is not None:
            conn.close()
    return [{"fuente": f, "titulo": t, "texto": x, "similitud": round(float(s), 3)} for f, t, x, s in filas]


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


def _llamar(client, pregunta: str, trozos: list[dict]):
    import anthropic
    try:
        return client.beta.messages.create(
            model=MODELO_LLM,
            max_tokens=MAX_TOKENS,
            output_config={"effort": EFFORT},
            betas=[BETA_FALLBACK],
            fallbacks="default",
            system=SYSTEM,
            messages=[{"role": "user", "content": _documentos(trozos) + [{"type": "text", "text": pregunta}]}],
        )
    except anthropic.AuthenticationError:
        raise RagError("La clave de Anthropic no es válida (revisá ANTHROPIC_API_KEY en infra/.env).") from None
    except anthropic.PermissionDeniedError:
        raise RagError("La clave de Anthropic no tiene permiso para este modelo o esta función.") from None
    except anthropic.RateLimitError:
        raise RagError("Se alcanzó el límite de uso de la API de Anthropic. Probá de nuevo en un rato.") from None
    except anthropic.BadRequestError as e:
        raise RagError(f"La API de Anthropic rechazó el pedido: {e.message}") from None
    except anthropic.APIStatusError as e:
        raise RagError(f"Error de la API de Anthropic ({e.status_code}). Probá de nuevo más tarde.") from None
    except anthropic.APIConnectionError:  # incluye APITimeoutError
        raise RagError("No hay conexión con la API de Anthropic (¿internet?).") from None


def responder(pregunta: str, k: int = 5, client=None, trozos: list[dict] | None = None) -> dict:
    """Respuesta de Claude con los k trozos más parecidos.

    Devuelve {respuesta, fuentes, similitud_max, tokens_entrada, tokens_salida}. Las fuentes salen de las citas
    reales de la respuesta (títulos "fuente · sección"), sin repetir y en el orden en que aparecen.
    """
    trozos = buscar(pregunta, k) if trozos is None else trozos
    sim_max = max((t["similitud"] for t in trozos), default=None)
    if not trozos:
        return {"respuesta": NO_ESTA, "fuentes": [], "similitud_max": None, "tokens_entrada": 0, "tokens_salida": 0}

    r = _llamar(client or _cliente(), pregunta, trozos)
    uso = {"similitud_max": sim_max, "tokens_entrada": r.usage.input_tokens, "tokens_salida": r.usage.output_tokens}

    if r.stop_reason == "refusal":
        motivo = getattr(getattr(r, "stop_details", None), "category", None)
        return {"respuesta": "Claude no respondió esta pregunta por sus reglas de seguridad"
                             + (f" (categoría: {motivo})" if motivo else "") + ". Reformulala o consultá los documentos a mano.",
                "fuentes": [], **uso}

    textos, fuentes = [], []
    for bloque in r.content:
        if bloque.type != "text":
            continue  # thinking, fallback, etc.
        textos.append(bloque.text)
        for cita in getattr(bloque, "citations", None) or []:
            titulo = getattr(cita, "document_title", None)
            if titulo and titulo not in fuentes:
                fuentes.append(titulo)
    respuesta = "".join(textos).strip()
    if r.stop_reason == "max_tokens":
        respuesta += "\n\n[respuesta cortada: llegó al máximo de tokens]"
    return {"respuesta": respuesta, "fuentes": fuentes, **uso}
