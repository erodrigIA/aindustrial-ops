"""S4 · E3 · Corrección de tools/evaluar.py sin base ni Claude."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import evaluar as ev  # noqa: E402
from agents import referencia  # noqa: E402

FORMATO = "docs/calidad/formato_informe.md"
P_FORMATO = {"id": "f4", "grupo": "formato", "pregunta": "¿Cómo se calcula el % NOK?",
             "frases": ["ok + nok", "empty|vacías"], "fuentes": [FORMATO, "docs/calidad/manual_tornillos.md"]}
P_NO = {"id": "n1", "grupo": "no_esta", "pregunta": "¿Precio del M6?", "no_esta": True}


def test_normalizar_sin_tildes_mayusculas_ni_espacio_antes_de_porcentaje():
    assert ev.normalizar("Las **VACÍAS** no   cuentan: 20 %") == "las vacias no cuentan: 20%"
    assert ev.tiene_frase("Umbral del 20 % en la PoC", "20%")
    assert ev.tiene_frase("Se publica en `127.0.0.1:5433`", "5433")
    assert ev.tiene_frase("las EMPTY no entran", "vacias|empty")
    assert not ev.tiene_frase("solo OK", "nok")


def test_acierto_con_frases_y_fuente_citada():
    c = ev.corregir(P_FORMATO, "% NOK = NOK / (OK + NOK) × 100; las vacías no cuentan.",
                    [f"{FORMATO} · Sección 3 · Resultados"], [FORMATO])
    assert c["acierto"] and c["motivo"] == "" and c["busqueda"] is True


def test_falla_si_falta_una_frase():
    c = ev.corregir(P_FORMATO, "Se divide NOK por OK + NOK.", [f"{FORMATO} · x"], [FORMATO])
    assert not c["acierto"] and c["faltan"] == ["empty|vacías"] and "le faltan" in c["motivo"]


def test_falla_si_no_cita_la_fuente_esperada():
    c = ev.corregir(P_FORMATO, "NOK / (OK + NOK); sin las EMPTY.", ["PROJECT.md · Arquitectura"], [FORMATO])
    assert not c["acierto"] and c["fuente_ok"] is False and c["motivo"] == "respuesta: no cita la fuente esperada"


def test_motivo_busqueda_si_no_trajo_el_trozo():
    c = ev.corregir(P_FORMATO, "No está en la documentación.", [], ["PROJECT.md", "plan/S3.md"])
    assert not c["acierto"] and c["busqueda"] is False and c["motivo"].startswith("búsqueda")


def test_motivo_dijo_no_esta_con_el_trozo_correcto():
    c = ev.corregir(P_FORMATO, "No está en la documentación.", [], [FORMATO])
    assert not c["acierto"] and "No está" in c["motivo"]


P_SECCION = {"id": "m6", "grupo": "manual", "pregunta": "¿Qué pasa si una foto sale EMPTY?",
             "frases": ["se sigue"], "fuentes": ["docs/calidad/manual_tornillos.md"],
             "seccion": "OK, NOK y EMPTY"}


def test_no_esta_con_el_archivo_pero_otra_seccion_es_falla_de_busqueda():
    recuperadas = ["docs/calidad/manual_tornillos.md · Qué hacer si un lote tiene NOK alto / A quién avisar",
                   "verify/F5.md · Resultado"]
    c = ev.corregir(P_SECCION, "No está en la documentación.", [], recuperadas)
    assert not c["acierto"] and c["busqueda"] is True and c["seccion_ok"] is False
    assert c["motivo"] == "búsqueda: trajo el archivo pero no la sección «OK, NOK y EMPTY»"


def test_no_esta_con_la_seccion_correcta_es_falla_de_respuesta():
    recuperadas = ["docs/calidad/manual_tornillos.md · Qué significa OK, NOK y EMPTY en el sistema"]
    c = ev.corregir(P_SECCION, "No está en la documentación.", [], recuperadas)
    assert c["seccion_ok"] is True and c["motivo"] == "respuesta: dijo «No está» con la sección correcta en la mano"


def test_seccion_de_otro_archivo_no_cuenta():
    # la sección coincide de nombre pero el archivo no es el esperado
    c = ev.corregir(P_SECCION, "No está en la documentación.", [], ["PROJECT.md · OK, NOK y EMPTY"])
    assert c["busqueda"] is False and c["motivo"].startswith("búsqueda: no trajo")


def test_pregunta_no_esta():
    assert ev.corregir(P_NO, "No está en la documentación.", [], ["PROJECT.md"])["acierto"]
    c = ev.corregir(P_NO, "Cuesta 2 dólares.", ["PROJECT.md · x"], ["PROJECT.md"])
    assert not c["acierto"] and c["busqueda"] is None and "no está en los docs" in c["motivo"]


def test_resumir_total_por_grupo_tokens_y_costo():
    filas = [
        {"grupo": "formato", "acierto": True, "tokens_entrada": 100, "tokens_salida": 10, "tokens_cache": 5, "costo_usd": 0.001},
        {"grupo": "formato", "acierto": False, "tokens_entrada": 100, "tokens_salida": 10, "tokens_cache": 0, "costo_usd": 0.002},
        {"grupo": "no_esta", "acierto": True, "tokens_entrada": 50, "tokens_salida": 5, "tokens_cache": 0, "costo_usd": None},
    ]
    r = ev.resumir(filas)
    assert (r["aciertos"], r["preguntas"], r["pct"]) == (2, 3, 66.7)
    assert r["por_grupo"] == {"formato": (1, 2, 50.0), "no_esta": (1, 1, 100.0)}
    assert (r["tokens_entrada"], r["tokens_salida"], r["tokens_cache"]) == (250, 25, 5)
    assert r["costo_usd"] == 0.003 and r["costo_desconocido"] is True


def test_evaluar_con_buscar_y_responder_simulados_e_informe():
    llamadas = []

    def buscar(pregunta, k):
        return [{"fuente": FORMATO, "titulo": "Resultados", "texto": "...", "similitud": 0.9}]

    def responder(pregunta, k, trozos, modelo):
        llamadas.append((pregunta, k, len(trozos), modelo))
        if "M6" in pregunta:
            return {"respuesta": "No está en la documentación.", "fuentes": [], "tokens_entrada": 10,
                    "tokens_salida": 2, "tokens_cache": 0, "costo_usd": 0.0001}
        return {"respuesta": "NOK / (OK + NOK) × 100, sin las vacías.", "fuentes": [f"{FORMATO} · Resultados"],
                "tokens_entrada": 20, "tokens_salida": 5, "tokens_cache": 0, "costo_usd": 0.0002}

    preguntas = [P_FORMATO, {**P_NO, "pregunta": "¿Precio del M6?"}]
    filas = ev.evaluar(preguntas, "claude-haiku-5-5", 3, buscar, responder)
    assert [f["acierto"] for f in filas] == [True, True]
    assert llamadas[0][1:] == (3, 1, "claude-haiku-5-5")

    md = ev.informe_md(filas, ev.resumir(filas), "claude-haiku-5-5", 3, "2026-12-09")
    assert "Acierto total: 2/2 = 100.0 %" in md and "meta 80 %: cumplida" in md
    assert "| f4 | formato | ✅ | sí |" in md and "| n1 | no_esta | ✅ | — |" in md


def test_el_yaml_tiene_20_preguntas_bien_formadas():
    ps = ev.cargar_preguntas()
    assert len(ps) == 20 and len({p["id"] for p in ps}) == 20
    grupos = [p["grupo"] for p in ps]
    assert (grupos.count("formato"), grupos.count("manual"), grupos.count("proyecto"), grupos.count("no_esta")) == (8, 6, 3, 3)
    for p in ps:
        if p.get("no_esta"):
            assert "frases" not in p
        else:
            assert p["frases"] and p["fuentes"]
            # S5: el manual es el de referencia (data/referencia, fuera de git); su semilla está en el repo
            assert all(f == referencia.FUENTE or (ROOT / f).exists() for f in p["fuentes"]), p["id"]
