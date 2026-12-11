"""S5 · agents/referencia.py y tools/rag_indexar.py --solo-referencia, sin base real ni embeddings."""
import importlib.util
from pathlib import Path

import pytest

from agents import referencia

ROOT = Path(__file__).resolve().parents[1]

VALIDO = """# Manual de prueba

## Qué hacer
Separar el lote.

## Acciones

| id | Cuándo | A quién avisar |
|---|---|---|
| bloquear_lote | Defecto real | Jefe de calidad |
| `sin_accion` | Pocas piezas | Nadie |

## Después
Texto que no es parte de la tabla.
"""


@pytest.fixture(autouse=True)
def carpeta_temporal(tmp_path, monkeypatch):
    monkeypatch.setenv("REFERENCIA_DIR", str(tmp_path / "ref"))
    return tmp_path / "ref"


def test_crea_el_vigente_desde_la_semilla(carpeta_temporal):
    v = referencia.vigente()
    assert Path(v["ruta"]) == carpeta_temporal / "manual.md"
    assert (carpeta_temporal / "manual.md").read_bytes() == referencia.SEMILLA.read_bytes()
    assert len(v["version"]) == 15 and v["version"][8] == "_"
    assert len(v["sha256"]) == 64


def test_acciones_de_la_semilla():
    ids = [a["id"] for a in referencia.acciones()]
    assert ids == ["bloquear_lote", "revisar_sistema", "avisar_supervisor", "sin_accion"]
    a = referencia.acciones()[0]
    assert a["cuando"].startswith("% NOK sobre el umbral") and a["avisar"].startswith("Jefe de calidad")


def test_acciones_de_un_texto():
    filas = referencia.acciones_de(VALIDO)
    assert filas == [{"id": "bloquear_lote", "cuando": "Defecto real", "avisar": "Jefe de calidad"},
                     {"id": "sin_accion", "cuando": "Pocas piezas", "avisar": "Nadie"}]


def test_la_semilla_valida():
    assert referencia.validar(referencia.SEMILLA.read_bytes()) == []


def test_validar_valido():
    assert referencia.validar(VALIDO) == []
    assert referencia.validar(VALIDO.replace("\n", "\r\n").encode("utf-8")) == []


@pytest.mark.parametrize("texto, error", [
    ("", "vacío"),
    ("   \n", "vacío"),
    ("# Título\n\nSin acciones.\n", "## Acciones"),
    ("# T\n\n## Acciones\n\n| id | Cuándo | A quién |\n|---|---|---|\n", "ninguna fila"),
    (VALIDO.replace("sin_accion", "bloquear_lote"), "repetido"),
    (VALIDO.replace("sin_accion", "Sin-Accion"), "snake_case"),
    ("Sin título\n\n## Acciones\n\n| id | c | a |\n|---|---|---|\n| x | y | z |\n", "título"),
])
def test_validar_invalidos(texto, error):
    errores = referencia.validar(texto)
    assert errores
    assert any(error in e for e in errores), errores


def test_validar_no_utf8():
    assert referencia.validar(VALIDO.encode("latin-1")) == ["no es texto UTF-8"]


def test_validar_muy_grande():
    grande = VALIDO + "x" * referencia.MAX_BYTES
    assert any("1 MB" in e for e in referencia.validar(grande.encode("utf-8")))


def test_reemplazar_guarda_la_anterior(carpeta_temporal):
    previo = referencia.vigente()
    llamadas = []
    r = referencia.reemplazar(VALIDO, "ernest", reindexar_fn=lambda: llamadas.append(1) or {"reindex": "ok"})
    assert r["ok"] and r["reindex"] == "ok" and llamadas == [1]
    assert (carpeta_temporal / "manual.md").read_text(encoding="utf-8") == VALIDO
    anterior = carpeta_temporal / "anteriores" / f"manual_{previo['version']}.md"
    assert anterior.read_bytes() == referencia.SEMILLA.read_bytes()
    assert r["anterior"] == f"anteriores/manual_{previo['version']}.md"
    v = referencia.vigente()
    assert v["version"] == r["version"] > previo["version"] and v["sha256"] == r["sha256"]
    assert [a["id"] for a in referencia.acciones()] == ["bloquear_lote", "sin_accion"]
    info = referencia.info()
    assert info["acciones"] == ["bloquear_lote", "sin_accion"] and info["anteriores"] == 1


def test_dos_reemplazos_seguidos_no_pisan_anteriores(carpeta_temporal):
    ok = lambda: {"reindex": "ok"}  # noqa: E731
    referencia.reemplazar(VALIDO, None, reindexar_fn=ok)
    referencia.reemplazar(VALIDO + "\nOtra.\n", None, reindexar_fn=ok)
    assert len(referencia.anteriores()) == 2


def test_reemplazar_invalido_no_cambia_nada(carpeta_temporal):
    previo = referencia.vigente()
    r = referencia.reemplazar("# Sin acciones\n", "ernest", reindexar_fn=lambda: pytest.fail("no reindexa"))
    assert r["ok"] is False and r["errors"]
    assert referencia.vigente() == previo
    assert referencia.anteriores() == []


def test_reindexado_que_falla_deja_el_manual_reemplazado():
    r = referencia.reemplazar(VALIDO, None, reindexar_fn=lambda: {"reindex": "error", "reindex_error": "sin base"})
    assert r["ok"] and r["reindex"] == "error" and r["reindex_error"] == "sin base"
    assert referencia.texto() == VALIDO


# --- tools/rag_indexar.py ---------------------------------------------------------------------------------------

def _indexador():
    spec = importlib.util.spec_from_file_location("rag_indexar", ROOT / "tools" / "rag_indexar.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_corpus_sin_la_semilla_y_con_el_manual_de_referencia():
    idx = _indexador()
    assert referencia.SEMILLA not in idx.archivos()
    fuentes = {t["fuente"] for t in idx.trozos_referencia()}
    assert fuentes == {"referencia/manual.md"}


class _Cur:
    def __init__(self, n):
        self.rowcount = n


class _Conn:
    def __init__(self):
        self.sql = []

    def execute(self, sql, params=None):
        self.sql.append((sql, params))
        return _Cur(2)


def test_solo_referencia_borra_solo_trozos_del_manual():
    idx = _indexador()
    conn = _Conn()
    assert idx.borrar_viejos(conn, {"h1"}, solo_referencia=True) == 2
    sql, params = conn.sql[0]
    assert "fuente = %s" in sql and params[0] == "referencia/manual.md" and params[1] == ["h1"]


def test_sin_opciones_borra_lo_que_no_esta_en_el_corpus():
    idx = _indexador()
    conn = _Conn()
    idx.borrar_viejos(conn, {"h1"}, solo_referencia=False)
    sql, params = conn.sql[0]
    assert "fuente" not in sql and params == (["h1"],)
