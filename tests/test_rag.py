"""S4 · agents/rag.py sin base real ni Claude: conexión, embeddings y cliente de Anthropic simulados."""
import csv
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


@pytest.fixture(autouse=True)
def aislado(tmp_path, monkeypatch):
    """Ni el .env real ni data/rag_costos.csv: un .env vacío y el CSV en una carpeta temporal."""
    monkeypatch.setattr(rag, "ENV_FILE", tmp_path / "no_existe.env")
    monkeypatch.setattr(rag, "COSTOS_CSV", tmp_path / "rag_costos.csv")
    monkeypatch.delenv("RAG_MODELO", raising=False)
    return tmp_path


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


def test_buscar_usa_prefijo_query_coseno_y_k_3_por_defecto():
    emb = FakeEmbedder()
    conn = FakeConn([("docs/calidad/manual_tornillos.md", "Qué hacer", "texto", 0.91666)])
    out = rag.buscar("qué hago si un lote tiene NOK alto", conn=conn, embedder=emb)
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
    """Imita client.messages.create y guarda los argumentos."""
    def __init__(self, respuesta):
        self.respuesta, self.kwargs = respuesta, None
        self.messages = NS(create=self._create)

    def _create(self, **kwargs):
        self.kwargs = kwargs
        return self.respuesta


def mensaje(content, stop_reason="end_turn", stop_details=None, entrada=1200, salida=150, lectura=0, escritura=0):
    return NS(content=content, stop_reason=stop_reason, stop_details=stop_details,
              usage=NS(input_tokens=entrada, output_tokens=salida,
                       cache_read_input_tokens=lectura, cache_creation_input_tokens=escritura))


def cita(titulo):
    return NS(type="char_location", document_title=titulo, cited_text="...")


def test_responder_con_citas_haiku_por_defecto_sin_fallback():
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
    assert out["similitud_max"] == 0.917 and out["modelo"] == "claude-haiku-5-5"
    assert (out["tokens_entrada"], out["tokens_salida"], out["tokens_cache"]) == (1200, 150, 0)

    kw = client.kwargs
    assert kw["model"] == "claude-haiku-5-5" and kw["max_tokens"] == 1000
    assert kw["output_config"] == {"effort": "low"}
    assert "betas" not in kw and "fallbacks" not in kw  # nunca pasa a un modelo más caro
    assert kw["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "No está en la documentación" in kw["system"][0]["text"]
    docs = kw["messages"][0]["content"][:-1]
    assert len(docs) == 2 and all(d["type"] == "document" and d["citations"] == {"enabled": True} for d in docs)
    assert docs[0]["title"] == t0 and docs[0]["source"]["type"] == "text"
    assert kw["messages"][0]["content"][-1] == {"type": "text", "text": "¿Qué hago si un lote tiene NOK alto?"}


def test_rag_modelo_del_env_y_effort_solo_si_lo_admite(aislado, monkeypatch):
    env = aislado / "infra.env"
    env.write_text("RAG_MODELO=claude-sonnet-5-5\n", encoding="utf-8")
    monkeypatch.setattr(rag, "ENV_FILE", env)
    client = FakeClient(mensaje([NS(type="text", text="ok", citations=None)]))
    assert rag.responder("x", client=client, trozos=TROZOS)["modelo"] == "claude-sonnet-5-5"
    assert client.kwargs["output_config"] == {"effort": "low"}

    client = FakeClient(mensaje([NS(type="text", text="ok", citations=None)]))
    rag.responder("x", client=client, trozos=TROZOS, modelo="claude-haiku-4-5")
    assert "output_config" not in client.kwargs  # Haiku 4.5 da error con effort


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


def test_responder_sin_trozos_no_llama_a_claude(aislado):
    client = FakeClient(None)
    out = rag.responder("x", client=client, trozos=[])
    assert out["respuesta"] == rag.NO_ESTA and client.kwargs is None
    assert not (aislado / "rag_costos.csv").exists()  # sin llamada, sin costo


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
        (anthropic.NotFoundError("x", response=httpx2.Response(404, request=req), body=None), "RAG_MODELO"),
    ]
    for exc, texto in casos:
        with pytest.raises(rag.RagError, match=texto):
            rag.responder("x", client=Caido(exc), trozos=TROZOS)


def test_cargar_clave_no_pisa_la_del_entorno(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "de-prueba")
    rag.cargar_clave()
    import os
    assert os.environ["ANTHROPIC_API_KEY"] == "de-prueba"


# ---------- costo ----------
def test_costo_usd_con_la_tabla_de_precios():
    # Haiku 5.5: 0,10 entrada / 0,50 salida / 0,01 lectura / 0,125 escritura por millón
    assert rag.costo_usd("claude-haiku-5-5", 100_000, 0) == pytest.approx(0.01)
    assert rag.costo_usd("claude-haiku-5-5", 2000, 200) == pytest.approx((2000 * 0.10 + 200 * 0.50) / 1e6)
    assert rag.costo_usd("claude-haiku-5-5", 0, 0, cache_lectura=100_000) == pytest.approx(0.001)
    assert rag.costo_usd("claude-haiku-5-5", 0, 0, cache_escritura=100_000) == pytest.approx(0.0125)
    # Opus 5.5: 4 / 20
    assert rag.costo_usd("claude-opus-5-5", 6620, 797) == pytest.approx((6620 * 4 + 797 * 20) / 1e6)
    # Haiku 5.5 con prompt de más de 100.000 tokens: 0,50 / 2,50
    assert rag.costo_usd("claude-haiku-5-5", 120_000, 1000) == pytest.approx((120_000 * 0.50 + 1000 * 2.50) / 1e6)
    assert rag.costo_usd("modelo-desconocido", 10, 10) is None


def test_cada_llamada_agrega_una_linea_al_csv_sin_la_pregunta(aislado):
    client = FakeClient(mensaje([NS(type="text", text="ok", citations=None)], entrada=2000, salida=100, lectura=600))
    out = rag.responder("PREGUNTA-SECRETA", client=client, trozos=TROZOS)
    rag.responder("otra", client=client, trozos=TROZOS)

    texto = (aislado / "rag_costos.csv").read_text(encoding="utf-8")
    assert "PREGUNTA-SECRETA" not in texto and "otra" not in texto
    filas = list(csv.DictReader(texto.splitlines()))
    assert list(filas[0]) == ["fecha", "modelo", "tokens_entrada", "tokens_salida", "tokens_cache", "costo_usd"]
    assert len(filas) == 2
    assert filas[0]["modelo"] == "claude-haiku-5-5"
    assert (filas[0]["tokens_entrada"], filas[0]["tokens_salida"], filas[0]["tokens_cache"]) == ("2000", "100", "600")
    esperado = (2000 * 0.10 + 100 * 0.50 + 600 * 0.01) / 1e6
    assert float(filas[0]["costo_usd"]) == pytest.approx(esperado, abs=1e-6)
    assert out["costo_usd"] == pytest.approx(esperado)


def test_resumen_costos_total_promedio_dia_y_proyeccion(aislado):
    archivo = aislado / "rag_costos.csv"
    archivo.write_text(
        "fecha,modelo,tokens_entrada,tokens_salida,tokens_cache,costo_usd\n"
        "2026-12-08T10:00:00-03:00,claude-haiku-5-5,1,1,0,0.001000\n"
        "2026-12-09T10:00:00-03:00,claude-haiku-5-5,1,1,0,0.002000\n"
        "2026-12-09T11:00:00-03:00,claude-opus-5-5,1,1,0,0.003000\n", encoding="utf-8")
    r = rag.resumen_costos()
    assert r["preguntas"] == 3
    assert r["total"] == pytest.approx(0.006)
    assert r["promedio"] == pytest.approx(0.002)
    assert r["por_dia"] == pytest.approx({"2026-12-08": 0.001, "2026-12-09": 0.005})
    assert r["por_modelo"]["claude-haiku-5-5"] == (2, pytest.approx(0.003))
    assert r["proyeccion_7"] == pytest.approx(0.003 * 7)    # promedio de 2 días con uso = 0,003 por día
    assert r["proyeccion_30"] == pytest.approx(0.003 * 30)


def test_resumen_costos_sin_archivo():
    r = rag.resumen_costos()
    assert r["preguntas"] == 0 and r["total"] == 0 and r["por_dia"] == {}
