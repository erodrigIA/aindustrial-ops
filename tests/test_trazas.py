"""Trazas en Langfuse (T13) con un Langfuse falso: ningún test llama a Claude ni a Langfuse."""
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agents import rag, trazas  # noqa: E402


class FakeLF:
    def __init__(self, falla_en=None):
        self.log, self.falla_en = [], falla_en

    def start_as_current_observation(self, *, name, as_type="span", **kw):
        if self.falla_en == "abrir":
            raise ConnectionError("langfuse caído")
        self.log.append(("abre", name, as_type, kw))
        lf = self

        class Obs:
            trace_id = "t-1"

            def update(self, **u):
                if lf.falla_en == "update":
                    raise ConnectionError("langfuse caído")
                lf.log.append(("update", name, u))

        class CM:
            def __enter__(self):
                return Obs()

            def __exit__(self, tipo, *a):
                lf.log.append(("cierra", name, tipo))
                return False
        return CM()

    def flush(self):
        if self.falla_en == "flush":
            raise ConnectionError("langfuse caído")
        self.log.append(("flush",))

    def get_trace_url(self, *, trace_id):
        return f"https://lf.example/trace/{trace_id}"


@pytest.fixture
def lf(monkeypatch):
    fake = FakeLF()
    monkeypatch.delenv("TRAZAS", raising=False)
    monkeypatch.setattr(trazas, "_estado", {"cliente": fake, "probado": True})
    return fake


def respuesta(texto="Hola"):
    return NS(content=[NS(type="text", text=texto)], stop_reason="end_turn",
              usage=NS(input_tokens=1000, output_tokens=200, cache_read_input_tokens=50, cache_creation_input_tokens=0))


def test_trazas_off_en_los_tests():
    assert trazas.cliente() is None
    with trazas.observacion("x") as obs:
        obs.update(output="nada")  # no hace nada y no falla
    assert obs.trace_id is None and trazas.enviar() is False


def test_claves_de_infra_env_sin_imprimirlas(monkeypatch, tmp_path, capsys):
    env = tmp_path / ".env"
    env.write_text('LANGFUSE_PUBLIC_KEY=pk-x\nLANGFUSE_SECRET_KEY=sk-x\nLANGFUSE_BASE_URL="https://lf.example"\n',
                   encoding="utf-8")
    for k in ("TRAZAS", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_BASE_URL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(trazas, "ENV_FILE", env)
    monkeypatch.setattr(trazas, "_estado", {"cliente": None, "probado": False})
    creados = []
    bueno = NS(auth_check=lambda: True)
    monkeypatch.setattr(trazas, "_crear", lambda p, s, u: creados.append((p, s, u)) or bueno)
    assert trazas.cliente() is bueno and creados == [("pk-x", "sk-x", "https://lf.example")]
    salida = capsys.readouterr()
    assert "sk-x" not in salida.out + salida.err


def test_claves_rechazadas_sigue_sin_trazas(monkeypatch, tmp_path, capsys):
    env = tmp_path / ".env"
    env.write_text("LANGFUSE_PUBLIC_KEY=pk-x\nLANGFUSE_SECRET_KEY=sk-x\n", encoding="utf-8")
    for k in ("TRAZAS", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_BASE_URL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(trazas, "ENV_FILE", env)
    monkeypatch.setattr(trazas, "_estado", {"cliente": None, "probado": False})

    def rechaza():
        raise RuntimeError("status_code: 401, Invalid credentials")
    monkeypatch.setattr(trazas, "_crear", lambda p, s, u: NS(auth_check=rechaza))
    assert trazas.cliente() is None
    err = capsys.readouterr().err
    assert "claves o región rechazadas" in err and "sk-x" not in err
    with trazas.observacion("x") as obs:
        obs.update(output="nada")
    assert trazas.enviar() is False


def test_sin_claves_no_hay_trazas(monkeypatch, tmp_path):
    for k in ("TRAZAS", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(trazas, "ENV_FILE", tmp_path / "no.env")
    monkeypatch.setattr(trazas, "_estado", {"cliente": None, "probado": False})
    assert trazas.cliente() is None


def test_generacion_con_tokens_costo_y_trozos(lf, tmp_path):
    client = NS(messages=NS(create=lambda **kw: respuesta()))
    pedido = {"model": "claude-haiku-5-5", "max_tokens": 1000, "messages": [{"role": "user", "content": "hola"}]}
    with trazas.observacion("agente", "agent"):
        r, uso = rag.llamar_y_registrar(client, pedido, "agente.modelo", tmp_path / "c.csv",
                                        metadata={"trozos": ["m.md · A"]})
    costo = rag.costo_usd("claude-haiku-5-5", 1000, 200, 50, 0)
    assert uso["costo_usd"] == pytest.approx(costo) and uso["traza"] == "t-1"
    abre = [e for e in lf.log if e[0] == "abre"]
    assert [(e[1], e[2]) for e in abre] == [("agente", "agent"), ("agente.modelo", "generation")]
    assert abre[1][3]["model"] == "claude-haiku-5-5"
    u = next(e[2] for e in lf.log if e[0] == "update" and e[1] == "agente.modelo")
    assert u["usage_details"]["input"] == 1000 and u["usage_details"]["output"] == 200
    assert u["cost_details"] == {"total": pytest.approx(costo)} and u["metadata"]["trozos"] == ["m.md · A"]
    assert u["output"] == "Hola"
    assert trazas.enviar() is True and trazas.url("t-1") == "https://lf.example/trace/t-1"


@pytest.mark.parametrize("falla", ["abrir", "update", "flush"])
def test_langfuse_caido_no_rompe_nada(monkeypatch, tmp_path, falla):
    monkeypatch.delenv("TRAZAS", raising=False)
    monkeypatch.setattr(trazas, "_estado", {"cliente": FakeLF(falla_en=falla), "probado": True})
    client = NS(messages=NS(create=lambda **kw: respuesta("Sigue andando")))
    pedido = {"model": "claude-haiku-5-5", "max_tokens": 1000, "messages": [{"role": "user", "content": "hola"}]}
    r, uso = rag.llamar_y_registrar(client, pedido, "rag.responder", tmp_path / "c.csv")
    assert r.content[0].text == "Sigue andando" and uso["tokens_salida"] == 200
    assert trazas.enviar() is (falla != "flush")


def test_error_propio_se_propaga_y_queda_marcado(lf):
    with pytest.raises(ValueError):
        with trazas.observacion("informe", "chain"):
            raise ValueError("sin piezas")
    assert ("update", "informe", {"level": "ERROR", "status_message": "sin piezas"}) in lf.log
    assert ("cierra", "informe", ValueError) in lf.log
