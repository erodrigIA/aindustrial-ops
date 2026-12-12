"""S5 · E3 · agents/revisor.py y acciones.py revisar/listar, sin Claude ni base."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from agents import rag, referencia, revisor
from test_proponer import DATOS, MODELO, REV_OK, BaseFalsa, _fake_proponer

ROOT = Path(__file__).resolve().parents[1]
CITA = "referencia/manual.md · Qué hacer si un lote tiene NOK alto"


class FakeClient:
    def __init__(self, entrada):
        self.pedidos, self.entrada = [], entrada
        self.messages = self

    def create(self, **pedido):
        self.pedidos.append(pedido)
        return NS(content=[NS(type="tool_use", name="revisar_propuesta", input=self.entrada, id="t1")],
                  stop_reason="tool_use",
                  usage=NS(input_tokens=2500, output_tokens=80, cache_read_input_tokens=0,
                           cache_creation_input_tokens=0))


@pytest.fixture(autouse=True)
def aislado(tmp_path, monkeypatch):
    monkeypatch.setenv("REFERENCIA_DIR", str(tmp_path / "ref"))
    monkeypatch.setattr(rag, "COSTOS_CSV", tmp_path / "rag_costos.csv")


def propuesta(**cambios):
    p = {"accion": "bloquear_lote", "motivo": "Supera el umbral.", "lote": "SCR-261209-01", "alerta_id": 5,
         "numeros": {"pct_nok": 84.9, "umbral_pct": 20.0, "piezas": 180, "nok": 141},
         "citas": [CITA, "referencia/manual.md · A quién avisar / Acciones"],
         "version_manual": referencia.vigente()["version"], "costo_usd": 0.0007}
    p.update(cambios)
    return p


def _revisar(p, entrada=None, **kw):
    c = FakeClient(entrada or {"veredicto": "de_acuerdo", "motivo": "Corresponde.", "accion_sugerida": None})
    return revisor.revisar(p, client=c, datos_lote=DATOS, modelo=MODELO, **kw), c


def test_de_acuerdo_con_una_llamada_y_el_manual_completo():
    r, c = _revisar(propuesta())
    assert r["veredicto"] == "de_acuerdo" and r["llamo_a_claude"] and r["costo_usd"] > 0
    assert r["controles"] == {"ok": True, "errores": [], "avisos": []}
    pedido = c.pedidos[0]
    assert pedido["tool_choice"] == {"type": "tool", "name": "revisar_propuesta"}
    assert pedido["thinking"] == {"type": "disabled"}
    manual = pedido["messages"][0]["content"][0]
    assert manual["source"]["data"] == referencia.texto() and manual["cache_control"] == {"type": "ephemeral"}
    texto = pedido["messages"][0]["content"][1]["text"]
    assert "costo_usd" not in texto and '"min_piezas": 10' in texto


def test_enum_de_accion_sugerida_sale_del_manual():
    texto = referencia.texto().rstrip() + "\n| reinspeccionar | Dudas | Jefe de calidad |\n"
    assert referencia.reemplazar(texto, "test", reindexar_fn=lambda: {"reindex": "ok"})["ok"]
    _, c = _revisar(propuesta())
    enum = c.pedidos[0]["tools"][0]["input_schema"]["properties"]["accion_sugerida"]["anyOf"][0]["enum"]
    assert enum == ["bloquear_lote", "revisar_sistema", "avisar_supervisor", "sin_accion", "reinspeccionar"]


@pytest.mark.parametrize("cambios, error", [
    ({"accion": "liberar_lote"}, "no está en la tabla Acciones"),
    ({"numeros": {"pct_nok": 18.0, "umbral_pct": 20.0, "piezas": 180, "nok": 141}}, "pct_nok"),
    ({"numeros": {"pct_nok": 84.9, "umbral_pct": 25.0, "piezas": 180, "nok": 141}}, "umbral_pct"),
    ({"citas": ["referencia/manual.md · Sección inventada"]}, "sección que no está"),
    ({"citas": ["PROJECT.md · Arquitectura"]}, "otra fuente"),
    ({"citas": []}, "no cita"),
])
def test_control_fallido_objeta_sin_llamar_a_claude(cambios, error):
    r, c = _revisar(propuesta(**cambios))
    assert r["veredicto"] == "objeta" and r["llamo_a_claude"] is False and r["costo_usd"] == 0.0
    assert any(error in e for e in r["controles"]["errores"]), r["controles"]
    assert c.pedidos == []


def test_version_vieja_es_solo_aviso():
    r, c = _revisar(propuesta(version_manual="20200101_000000"))
    assert r["controles"]["ok"] and r["controles"]["avisos"] and len(c.pedidos) == 1


def test_citas_con_titulo_del_manual_y_partes_valen():
    r, _ = _revisar(propuesta(citas=[
        "referencia/manual.md · Manual de calidad · Inspección de tornillos (PoC) / Defectos típicos de un tornillo",
        "referencia/manual.md · Qué hacer si un lote tiene NOK alto (parte 1/2)"]))
    assert r["controles"]["ok"], r["controles"]


def test_objeta_con_sugerida():
    r, _ = _revisar(propuesta(accion="sin_accion"),
                    {"veredicto": "objeta", "motivo": "84,9 % supera el umbral.", "accion_sugerida": "bloquear_lote"})
    assert r["veredicto"] == "objeta" and r["accion_sugerida"] == "bloquear_lote" and r["llamo_a_claude"]


def test_sugerida_se_ignora_si_esta_de_acuerdo():
    r, _ = _revisar(propuesta(), {"veredicto": "de_acuerdo", "motivo": "ok", "accion_sugerida": "sin_accion"})
    assert r["accion_sugerida"] is None


def test_revisor_modelo_vacio_usa_rag_modelo(monkeypatch):
    monkeypatch.setattr(revisor, "ENV_FILE", ROOT / "no_existe.env")
    monkeypatch.setattr(rag, "ENV_FILE", ROOT / "no_existe.env")
    monkeypatch.delenv("REVISOR_MODELO", raising=False)
    monkeypatch.setenv("RAG_MODELO", "claude-sonnet-5-5")
    assert revisor.modelo_configurado() == "claude-sonnet-5-5"
    monkeypatch.setenv("REVISOR_MODELO", "claude-haiku-5-5")
    assert revisor.modelo_configurado() == "claude-haiku-5-5"


# ---------- tools/acciones.py ----------
def _cli():
    spec = importlib.util.spec_from_file_location("acciones_cli_rev", ROOT / "tools" / "acciones.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_proponer_guarda_revision_y_suma_costo():
    cli, base = _cli(), BaseFalsa([1])
    cli.main(["proponer"], conn=base, proponer_fn=_fake_proponer([]), revisar_fn=REV_OK)
    fila = base.acciones[0]
    assert fila["revision"]["veredicto"] == "de_acuerdo"
    assert fila["costo_usd"] == pytest.approx(0.0003 + 0.0002)


def test_revisar_no_repite_salvo_forzar(capsys):
    cli, base = _cli(), BaseFalsa([1])
    llamadas = []

    def rev(p):
        llamadas.append(p["accion"])
        return REV_OK(p)
    cli.main(["proponer"], conn=base, proponer_fn=_fake_proponer([]), revisar_fn=lambda p: None or _sin_rev())
    base.acciones[0]["revision"] = None  # como la #6 de la E2: sin revisión
    assert cli.main(["revisar"], conn=base, revisar_fn=rev) == 0
    assert cli.main(["revisar"], conn=base, revisar_fn=rev) == 0
    assert cli.main(["revisar", "--id", "1"], conn=base, revisar_fn=rev) == 0
    assert llamadas == ["bloquear_lote"]
    assert cli.main(["revisar", "--id", "1", "--forzar"], conn=base, revisar_fn=rev) == 0
    assert llamadas == ["bloquear_lote", "bloquear_lote"]
    salida = capsys.readouterr().out
    assert "no hay propuestas pendientes sin revisión" in salida and "usá --forzar" in salida


def _sin_rev():
    raise rag.RagError("sin red")


def test_listar(capsys):
    cli, base = _cli(), BaseFalsa([1, 2])
    cli.main(["proponer"], conn=base, proponer_fn=_fake_proponer([]), revisar_fn=REV_OK)
    base.acciones[1]["revision"] = {"veredicto": "objeta", "accion_sugerida": "sin_accion"}
    capsys.readouterr()
    assert cli.main(["listar"], conn=base) == 0
    salida = capsys.readouterr().out.splitlines()
    assert salida[0] == "#1 · SCR-261209-01 · bloquear_lote · de_acuerdo · pendiente · publicada: — · US$ 0.00050"
    assert salida[1].startswith("#2 · SCR-261209-01 · bloquear_lote · objeta (sugerida sin_accion) · pendiente · publicada: —")
