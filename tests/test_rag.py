"""S4 · agents/rag.py sin base real ni Claude: conexión, embeddings y cliente de Anthropic simulados."""
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agents import rag  # noqa: E402

TROZOS = [
    {"fuente": "docs/calidad/manual_tornillos.md", "titulo": "Qué hacer si un lote tiene NOK alto",
     "texto": "Separar el lote y avisar al jefe de calidad.", "similitud": 0.917},
    {"fuente": "PROJECT.md", "titulo": "Arquitectura", "texto": "PostgreSQL en 127.0.0.1:5433.", "similitud": 0.80},
]


# ---------- buscar ----------
class FakeEmbedder:
    def __init__(self):
        self.textos = []

    def encode(self, texto, normalize_embeddings=False):
        self.textos.append((texto, normalize_embeddings))
        return [0.1, 0.2, 0.3]


class FakeConn:
    def __init__(self, filas):
        self.filas, self.sql, self.params, self.cerrada = filas, None, None, False

    def execute(self, sql, params):
        self.sql, self.params = sql, params
        return NS(fetchall=lambda: self.filas)

    def close(self):
        self.cerrada = True


def test_buscar_usa_prefijo_query_coseno_y_k():
    emb = FakeEmbedder()
    conn = FakeConn([("docs/calidad/manual_tornillos.md", "Qué hacer", "texto", 0.91666)])
    out = rag.buscar("qué hago si un lote tiene NOK alto", k=3, conn=conn, embedder=emb)
    assert emb.textos == [("query: qué hago si un lote tiene NOK alto", True)]
    assert "<=>" in conn.sql and "rag.trozos" in conn.sql
    assert conn.params[-1] == 3
    assert out == [{"fuente": "docs/calidad/manual_tornillos.md", "titulo": "Qué hacer", "texto": "texto",
                    "similitud": 0.917}]
    assert not conn.cerrada  # una conexión de afuera no se cierra


def test_buscar_sin_base_da_error_claro(monkeypatch):
    def caida():
        raise OSError("connection refused")
    monkeypatch.setattr(rag, "conectar", caida)
    with pytest.raises(rag.RagError, match="PostgreSQL"):
        rag.buscar("x", embedder=FakeEmbedder())


# ---------- responder ----------
class FakeClient:
    """Imita client.beta.messages.create y guarda los argumentos."""
    def __init__(self, respuesta):
        self.respuesta, self.kwargs = respuesta, None
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kwargs):
        self.kwargs = kwargs
        return self.respuesta


def mensaje(content, stop_reason="end_turn", stop_details=None):
    return NS(content=content, stop_reason=stop_reason, stop_details=stop_details,
              usage=NS(input_tokens=1200, output_tokens=150))


def cita(titulo):
    return NS(type="char_location", document_title=titulo, cited_text="...")


def test_responder_con_citas():
    t0 = f"{TROZOS[0]['fuente']} · {TROZOS[0]['titulo']}"
    respuesta = mensaje([
        NS(type="thinking", thinking=""),
        NS(type="text", text="Separá el lote ", citations=[cita(t0)]),
        NS(type="text", text="y avisá al jefe de calidad.", citations=[cita(t0)]),
    ])
    client = FakeClient(respuesta)
    out = rag.responder("¿Qué hago si un lote tiene NOK alto?", client=client, trozos=TROZOS)

    assert out["respuesta"] == "Separá el lote y avisá al jefe de calidad."
    assert out["fuentes"] == [t0]  # sin repetir
    assert out["similitud_max"] == 0.917
    assert (out["tokens_entrada"], out["tokens_salida"]) == (1200, 150)

    kw = client.kwargs
    assert kw["model"] == "claude-opus-5-5" and kw["max_tokens"] == 16000
    assert kw["output_config"] == {"effort": "medium"}
    assert kw["betas"] == ["server-side-fallback-2026-07-01"] and kw["fallbacks"] == "default"
    docs = kw["messages"][0]["content"][:-1]
    assert len(docs) == 2 and all(d["type"] == "document" and d["citations"] == {"enabled": True} for d in docs)
    assert docs[0]["title"] == t0 and docs[0]["source"]["type"] == "text"
    assert kw["messages"][0]["content"][-1] == {"type": "text", "text": "¿Qué hago si un lote tiene NOK alto?"}
    assert "No está en la documentación" in kw["system"]


def test_responder_no_esta_en_la_documentacion():
    client = FakeClient(mensaje([NS(type="text", text="No está en la documentación.", citations=None)]))
    out = rag.responder("¿Cuál es el precio de un tornillo M6?", client=client, trozos=TROZOS)
    assert out["respuesta"] == rag.NO_ESTA
    assert out["fuentes"] == []


def test_responder_refusal_da_aviso_claro():
    client = FakeClient(mensaje([], stop_reason="refusal", stop_details=NS(category="cyber", explanation="x")))
    out = rag.responder("pregunta", client=client, trozos=TROZOS)
    assert "seguridad" in out["respuesta"] and "cyber" in out["respuesta"]
    assert out["fuentes"] == []


def test_responder_sin_trozos_no_llama_a_claude():
    client = FakeClient(None)
    out = rag.responder("x", client=client, trozos=[])
    assert out["respuesta"] == rag.NO_ESTA and client.kwargs is None


def test_responder_errores_de_la_api_en_espanol():
    import anthropic
    import httpx2

    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")

    class Caido(FakeClient):
        def __init__(self, exc):
            super().__init__(None)
            self.exc = exc

        def _create(self, **kwargs):
            raise self.exc

    casos = [
        (anthropic.APIConnectionError(request=req), "conexión"),
        (anthropic.AuthenticationError("x", response=httpx2.Response(401, request=req), body=None), "clave"),
        (anthropic.RateLimitError("x", response=httpx2.Response(429, request=req), body=None), "límite"),
    ]
    for exc, texto in casos:
        with pytest.raises(rag.RagError, match=texto):
            rag.responder("x", client=Caido(exc), trozos=TROZOS)


def test_cargar_clave_no_pisa_la_del_entorno(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "de-prueba")
    rag.cargar_clave()
    import os
    assert os.environ["ANTHROPIC_API_KEY"] == "de-prueba"
