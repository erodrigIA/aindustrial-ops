"""S4 · E4 · T12 · tools/informe.py sin Claude, sin base y sin BigQuery."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agents import rag  # noqa: E402
from tools import informe as inf  # noqa: E402

D = {
    "lote": "SCR-261209-01", "desde": "2026-12-09T14:20:08-03:00", "hasta": "2026-12-09T14:42:24-03:00",
    "umbral": {"pct": 20.0, "min_piezas": 10}, "producto": "screws", "sesiones": "S-0014", "fuentes": "replay",
    "nodos": "pc-01", "total": {"piezas": 258, "ok": 39, "nok": 219, "vacias": 0, "pct_nok": 84.9, "pct_ok": 15.1},
    "por_lote": [{"lot": "SCR-261209-01"}],
    "por_hora": [{"hora": "2026-12-09T14:00:00", "piezas": 258, "pct_nok": 84.9}],
    "alertas": [{"hora": "2026-12-09T14:00:00", "lot": "SCR-261209-01", "piezas": 258, "pct_nok": 84.9,
                 "umbral_pct": 20.0}],
    "equipos": [{"equipo": "pc-01", "regla": "caída: 3 latidos = 90 s",
                 "caidas": [{"desde": "2026-12-09T14:35:00-03:00", "hasta": "2026-12-09T14:40:32-03:00",
                             "segundos": 332, "motivo": "3 latidos perdidos (más de 90 s sin latido)"}]},
                {"equipo": "knot-01", "sin_datos": "sin acceso a BigQuery"}],
    "sensor": {"sensor": "sim-th01", "sin_datos": True}, "en_gcp": False,
}
RESPUESTA = """### QUE_PASO
El lote cerró con 84,9 % NOK, sobre el umbral de 20 %.
### CAUSAS
- Defecto del lote [docs/calidad/manual_tornillos.md · Defectos típicos de un tornillo]
### RECOMENDACIONES
- Separar el lote [docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto]
- Avisar al jefe de calidad
### CAUSA_PROBABLE
Defecto del lote a confirmar.
### QUE_HACER
Separar el lote y avisar al jefe de calidad.
"""


def ia(**extra):
    return {**inf.parsear(RESPUESTA), "modelo": "claude-haiku-5-5", "costo_usd": 0.0007, **extra}


def test_parsear_las_5_partes_y_vinetas():
    p = inf.parsear(RESPUESTA)
    assert p["QUE_PASO"].startswith("El lote cerró") and p["QUE_HACER"].startswith("Separar")
    assert inf.vinetas(p["RECOMENDACIONES"]) == [
        "Separar el lote [docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto]",
        "Avisar al jefe de calidad"]
    assert inf.parsear("texto sin títulos")["CAUSAS"] == ""


def test_numeros_de_sql_sin_cita_del_manual():
    t = RESPUESTA.replace("umbral de 20 %.", "umbral de 20 %. [docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto]")
    p = inf.parsear(t)
    assert p["QUE_PASO"] == "El lote cerró con 84,9 % NOK, sobre el umbral de 20 %."
    assert "[docs/calidad/manual_tornillos.md · Defectos típicos de un tornillo]" in p["CAUSAS"]


def test_numeros_en_el_idioma_de_la_pantalla():
    assert inf.num(84.9, "es", 1, " %") == "84,9 %" and inf.num(84.9, "en", 1, " %") == "84.9 %"
    assert inf.num(None, "es") == "sin datos" and inf.num(None, "en") == "no data"
    assert inf.cuenta(inf.T["es"], "caidas", 1) == "1 caída" and inf.cuenta(inf.T["es"], "caidas", 3) == "3 caídas"
    assert inf.cuenta(inf.T["en"], "alertas", 0) == "No alerts"
    assert inf.duracion(332) == "5 min 32 s" and inf.duracion(4000) == "1 h 06 min"


def test_resumen_con_valores_configurados():
    r = inf.resumen(D, ia())
    assert (r["pct_nok"], r["umbral_pct"], r["supera_umbral"], r["alertas"], r["caidas"]) == (84.9, 20.0, True, 1, 1)
    d2 = {**D, "umbral": {"pct": 90.0, "min_piezas": 10}}  # otro umbral configurado → otro resultado
    assert inf.resumen(d2, ia())["supera_umbral"] is False


def test_markdown_tiene_encabezado_resumen_y_5_secciones():
    md = inf.armar_md(D, ia())
    for s in ("# Informe de inspección", "## 1. Datos generales", "## 2. Resultados y mediciones", "## 3. Eventos",
              "## 4. Diagnóstico", "## 5. Recomendaciones"):
        assert s in md
    assert "84,9 % · SUPERA EL UMBRAL (umbral 20 %)" in md
    assert "pc-01** (caída: 3 latidos = 90 s): 1 caída" in md and "**knot-01**: sin datos" in md
    assert "sin datos del sensor" in md and "| Producto | Tornillos |" in md
    assert "Portada" not in md and "Anexo" not in md
    en = inf.armar_md(D, ia(), "en")
    assert "## 4. Diagnosis" in en and "84.9 % · ABOVE THRESHOLD (threshold 20 %)" in en


def test_pdf_se_genera(tmp_path):
    ruta = inf.armar_pdf(D, ia(), tmp_path / "x" / "informe.pdf")
    assert ruta.exists() and ruta.read_bytes()[:4] == b"%PDF"


def test_redactar_una_sola_llamada_con_datos_y_documentos(monkeypatch, tmp_path):
    monkeypatch.setattr(rag, "ENV_FILE", tmp_path / "no.env")
    monkeypatch.setattr(rag, "COSTOS_CSV", tmp_path / "c.csv")
    pedidos = []

    def crear(**kw):
        pedidos.append(kw)
        return NS(content=[NS(type="text", text=RESPUESTA)], stop_reason="end_turn",
                  usage=NS(input_tokens=3000, output_tokens=300, cache_read_input_tokens=0,
                           cache_creation_input_tokens=0))
    trozos = [{"fuente": "docs/calidad/manual_tornillos.md", "titulo": "Defectos típicos", "texto": "Rosca dañada."}]
    out = inf.redactar(D, "es", client=NS(messages=NS(create=crear)), trozos=trozos)
    assert len(pedidos) == 1
    p = pedidos[0]
    assert p["model"] == "claude-haiku-5-5" and p["max_tokens"] == inf.MAX_TOKENS_INFORME and "fallbacks" not in p
    assert p["thinking"] == {"type": "disabled"} and p["output_config"] == {"effort": "low"}
    texto = p["messages"][0]["content"]
    datos_json = json.loads(texto.split("DATOS:\n", 1)[1].split("\n\nDOCUMENTOS:", 1)[0])
    assert datos_json["total"]["pct_nok"] == 84.9 and datos_json["umbral_pct"] == 20.0
    assert "[docs/calidad/manual_tornillos.md · Defectos típicos]" in texto
    assert out["QUE_HACER"].startswith("Separar") and out["costo_usd"] == pytest.approx((3000 * 0.1 + 300 * 0.5) / 1e6)
    assert "inglés" in inf.pedido(D, trozos, "en", "claude-haiku-5-5")["messages"][0]["content"]


def test_redactar_sin_texto_es_error_claro(monkeypatch, tmp_path):
    """Caso real: todo el límite se fue en pensamiento y no hubo texto -> no se guarda nada."""
    monkeypatch.setattr(rag, "ENV_FILE", tmp_path / "no.env")
    monkeypatch.setattr(rag, "COSTOS_CSV", tmp_path / "c.csv")

    def crear(**kw):
        return NS(content=[NS(type="thinking", thinking="")], stop_reason="max_tokens",
                  usage=NS(input_tokens=3000, output_tokens=1000, cache_read_input_tokens=0,
                           cache_creation_input_tokens=0))
    trozos = [{"fuente": "m.md", "titulo": "t", "texto": "x"}]
    with pytest.raises(inf.InformeError, match="no devolvió texto"):
        inf.redactar(D, "es", client=NS(messages=NS(create=crear)), trozos=trozos)


def test_guardar_inserta_la_fila(tmp_path):
    hechos = []

    class Conn:
        def execute(self, sql, params):
            hechos.append((sql, params))
            return NS(fetchone=lambda: (7,))
    pdf = inf.ROOT / "data" / "informes" / "x.pdf"
    assert inf.guardar(D, ia(), "# md", pdf, "es", conn=Conn()) == 7
    sql, p = hechos[0]
    assert "INSERT INTO inspeccion.informes" in sql
    assert p["lote"] == "SCR-261209-01" and p["ruta_pdf"] == "data/informes/x.pdf" and p["modelo"] == "claude-haiku-5-5"
    assert p["resumen"].obj["pct_nok"] == 84.9 and p["resumen"].obj["umbral_pct"] == 20.0
