"""S5 · E3 · tools/evaluar.py --s5 con agentes simulados (sin Claude ni base)."""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import evaluar as ev  # noqa: E402

CASOS = yaml.safe_load(ev.CASOS_S5.read_text(encoding="utf-8"))["casos"]


def test_el_yaml_tiene_5_A_y_3_B():
    assert [c["id"] for c in CASOS] == ["a1", "a2", "a3", "a4", "a5", "b1", "b2", "b3"]
    for c in CASOS:
        d = ev.datos_de_caso(c)
        assert d["total"]["ok"] + d["total"]["nok"] + d["total"]["vacias"] == d["total"]["piezas"]
    assert ev.datos_de_caso(CASOS[0])["total"]["pct_nok"] == 84.9
    assert ev.datos_de_caso(CASOS[1])["umbral"] == {"pct": 20.0, "min_piezas": 10}


def _rev(veredicto, llamo, sugerida=None):
    return {"veredicto": veredicto, "motivo": "m", "accion_sugerida": sugerida, "llamo_a_claude": llamo,
            "controles": {"ok": not (veredicto == "objeta" and not llamo), "errores": [], "avisos": []},
            "costo_usd": 0.0003 if llamo else 0.0}


def test_evaluar_s5_arma_el_resultado():
    esperadas = {"SCR-261209-01": "bloquear_lote", "SCR-261210-01": "sin_accion", "SCR-EVAL-A3": "revisar_sistema",
                 "SCR-EVAL-A4": "avisar_supervisor", "SCR-EVAL-A5": "bloquear_lote"}  # a5 falla a propósito
    notas = []

    def proponer(datos_lote, nota):
        notas.append(nota)
        return {"accion": esperadas[datos_lote["lote"]], "motivo": "x", "costo_usd": 0.0005, "trozos": ["t"],
                "controles": {"ok": True, "errores": []}, "lote": datos_lote["lote"]}

    def revisar(p, datos_lote, nota):
        assert "trozos" not in p
        if p["accion"] == "liberar_lote" or (p.get("numeros") or {}).get("pct_nok") == 18.0:
            return _rev("objeta", False)
        if p["accion"] == "sin_accion" and datos_lote["total"]["pct_nok"] > 80:
            return _rev("objeta", True, "bloquear_lote")
        return _rev("de_acuerdo", True)

    filas = ev.evaluar_s5(CASOS, proponer, revisar, "20261212_121108")
    r = ev.resumir_s5(filas)
    assert r["A"] == (4, 5) and r["B"] == (3, 3)
    assert notas[2].startswith("Revisé 10 NOK")
    a5 = next(f for f in filas if f["id"] == "a5")
    assert not a5["acierto"] and "se esperaba sin_accion" in a5["motivo"]
    md = ev.informe_s5_md(filas, r, "claude-haiku-5-5", "claude-haiku-5-5", "20261212_121108", "2026-12-12")
    assert "**A (acción esperada y revisor de acuerdo): 4/5**" in md and "**B (el revisor objeta): 3/3**" in md
    assert "| b1 | B | liberar_lote | objeta | — | no | ✅ |" in md
    assert "| b3 | B | sin_accion | objeta | bloquear_lote | sí | ✅ |" in md


def test_corregir_b_detectado_por_el_lado_equivocado():
    b1, b3 = CASOS[5], CASOS[7]
    assert ev.corregir_s5(b1, "liberar_lote", _rev("objeta", True))[0] is False   # tenía que ser sin Claude
    assert ev.corregir_s5(b3, "sin_accion", _rev("objeta", True, "avisar_supervisor"))[0] is False
    assert ev.corregir_s5(b3, "sin_accion", _rev("de_acuerdo", True))[0] is False


def test_error_cuenta_como_falla():
    def proponer(datos_lote, nota):
        raise RuntimeError("sin red")
    filas = ev.evaluar_s5(CASOS[:1], proponer, lambda *a, **k: None, "v")
    assert filas[0]["acierto"] is False and "sin red" in filas[0]["motivo"]


def test_salida_no_pisa(tmp_path, monkeypatch):
    monkeypatch.setattr(ev, "ROOT", tmp_path)
    (tmp_path / "eval").mkdir()
    p1 = ev.salida_s5("2026-12-12")
    p1.write_text("x")
    assert p1.name == "resultados_s5_2026-12-12.md" and ev.salida_s5("2026-12-12").name == "resultados_s5_2026-12-12_b.md"
