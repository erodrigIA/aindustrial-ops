"""S5 · E2 · agents/proponer.py y tools/acciones.py proponer, sin Claude ni base (todo simulado)."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from agents import datos, proponer as agente, rag, referencia

ROOT = Path(__file__).resolve().parents[1]
MODELO = "claude-haiku-5-5"
DATOS = {"lote": "SCR-261209-01", "desde": "2026-12-09T10:00:00-03:00", "hasta": "2026-12-09T11:00:00-03:00",
         "umbral": {"pct": 20.0, "min_piezas": 10},
         "total": {"piezas": 180, "ok": 25, "nok": 141, "vacias": 14, "pct_nok": 84.9, "pct_ok": 15.1}}
ALERTA = {"id": 1, "lote": "SCR-261209-01", "hora": "2026-12-09 10:00:00", "nodo": "pc-01",
          "piezas_hora": 120, "pct_nok_hora": 85.0, "umbral_pct": 20.0}
TROZO = {"fuente": "referencia/manual.md", "titulo": "Qué hacer si un lote tiene NOK alto", "texto": "Separar.",
         "similitud": 0.9}
BUENA = {"accion": "bloquear_lote", "motivo": "El % NOK supera el umbral. El defecto parece real.",
         "numeros": {"pct_nok": 84.9, "umbral_pct": 20.0, "piezas": 180, "nok": 141},
         "citas": ["referencia/manual.md · Qué hacer si un lote tiene NOK alto"]}


class FakeClient:
    def __init__(self, entrada=BUENA):
        self.pedidos, self.entrada = [], entrada
        self.messages = self

    def create(self, **pedido):
        self.pedidos.append(pedido)
        return NS(content=[NS(type="tool_use", name="proponer_accion", input=self.entrada, id="t1")],
                  stop_reason="tool_use",
                  usage=NS(input_tokens=2000, output_tokens=150, cache_read_input_tokens=0,
                           cache_creation_input_tokens=0))


@pytest.fixture(autouse=True)
def aislado(tmp_path, monkeypatch):
    monkeypatch.setenv("REFERENCIA_DIR", str(tmp_path / "ref"))
    monkeypatch.setattr(rag, "COSTOS_CSV", tmp_path / "rag_costos.csv")
    monkeypatch.setattr(datos, "inspeccion", lambda lote=None, conn=None, **k: dict(DATOS, lote=lote))
    monkeypatch.setattr(agente, "leer_alerta", lambda alerta_id, conn: dict(ALERTA, id=alerta_id))
    return tmp_path


def _buscar(llamadas):
    def buscar(pregunta, k, fuente=None):
        llamadas.append((pregunta, k, fuente))
        return [TROZO]
    return buscar


def _proponer(client, **kw):
    return agente.proponer(client=client, conn=object(), buscar=_buscar([]), modelo=MODELO, **kw)


def test_enum_con_las_acciones_del_manual():
    c = FakeClient()
    p = _proponer(c, alerta_id=1)
    pedido = c.pedidos[0]
    enum = pedido["tools"][0]["input_schema"]["properties"]["accion"]["enum"]
    assert enum == ["bloquear_lote", "revisar_sistema", "avisar_supervisor", "sin_accion"]
    assert pedido["tool_choice"] == {"type": "tool", "name": "proponer_accion"}
    assert pedido["max_tokens"] == 600 and pedido["thinking"] == {"type": "disabled"}
    assert pedido["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert pedido["tools"][0]["strict"] is True
    assert p["accion"] == "bloquear_lote" and p["controles"] == {"ok": True, "errores": []}
    assert p["version_manual"] == referencia.vigente()["version"] and p["lote"] == "SCR-261209-01"
    assert p["costo_usd"] > 0 and p["trozos"] == ["referencia/manual.md · Qué hacer si un lote tiene NOK alto"]


def test_una_fila_nueva_en_el_manual_aparece_en_el_enum():
    texto = referencia.texto().rstrip() + "\n| reinspeccionar | Dudas con el defecto | Jefe de calidad |\n"
    assert referencia.reemplazar(texto, "test", reindexar_fn=lambda: {"reindex": "ok"})["ok"]
    c = FakeClient()
    _proponer(c, lote="SCR-261209-01")
    assert "reinspeccionar" in c.pedidos[0]["tools"][0]["input_schema"]["properties"]["accion"]["enum"]


def test_busca_solo_en_el_manual_dos_veces_sin_repetir():
    llamadas = []
    agente.proponer(client=FakeClient(), conn=object(), buscar=_buscar(llamadas), modelo=MODELO, alerta_id=1)
    assert [(k, f) for _, k, f in llamadas] == [(3, "referencia/manual.md"), (3, "referencia/manual.md")]


def test_los_numeros_van_en_el_mensaje_para_copiar():
    c = FakeClient()
    _proponer(c, alerta_id=1)
    texto = c.pedidos[0]["messages"][0]["content"][-1]["text"]
    assert '"pct_nok": 84.9' in texto and '"nok": 141' in texto and "bloquear_lote" in texto


@pytest.mark.parametrize("cambio, error", [
    ({"accion": "parar_linea"}, "fuera del manual"),
    ({"numeros": {"pct_nok": 85.0, "umbral_pct": 20.0, "piezas": 180, "nok": 141}}, "pct_nok"),
    ({"numeros": {"pct_nok": 84.9, "umbral_pct": 20.0, "piezas": 179, "nok": 141}}, "piezas"),
    ({"citas": ["PROJECT.md · Arquitectura"]}, "otra fuente"),
    ({"citas": []}, "no cita"),
])
def test_controles_marcan_errores_sin_corregir(cambio, error):
    c = FakeClient(dict(BUENA, **cambio))
    p = _proponer(c, alerta_id=1)
    assert p["controles"]["ok"] is False
    assert any(error in e for e in p["controles"]["errores"]), p["controles"]
    assert len(c.pedidos) == 1  # no reintenta
    assert p["accion"] == dict(BUENA, **cambio)["accion"]  # se guarda tal cual


def test_sin_datos_no_llama_a_claude(monkeypatch):
    monkeypatch.setattr(datos, "inspeccion", lambda lote=None, conn=None, **k: {"lote": lote, "sin_datos": True})
    c = FakeClient()
    with pytest.raises(agente.PropuestaError, match="no hay piezas"):
        _proponer(c, lote="NADA")
    assert c.pedidos == []


def test_alerta_o_lote_uno_de_los_dos():
    with pytest.raises(agente.PropuestaError):
        _proponer(FakeClient())
    with pytest.raises(agente.PropuestaError):
        _proponer(FakeClient(), alerta_id=1, lote="X")


# ---------- rag.buscar con fuente ----------
class _Emb:
    def encode(self, texto, normalize_embeddings=False):
        return [0.1]


class _Conn:
    def execute(self, sql, params):
        self.sql, self.params = sql, params
        return NS(fetchall=lambda: [])


def test_buscar_con_fuente_filtra_y_sin_fuente_queda_igual():
    con, sin = _Conn(), _Conn()
    rag.buscar("x", 3, conn=con, embedder=_Emb(), fuente="referencia/manual.md")
    rag.buscar("x", 3, conn=sin, embedder=_Emb())
    assert "WHERE fuente = %s" in con.sql and con.params[1] == "referencia/manual.md" and con.params[-1] == 3
    assert sin.sql == ("SELECT fuente, titulo, texto, 1 - (embedding <=> %s) AS similitud "
                       "FROM rag.trozos ORDER BY embedding <=> %s LIMIT %s")
    assert sin.params == ([0.1], [0.1], 3)


# ---------- tools/acciones.py proponer ----------
def _cli():
    spec = importlib.util.spec_from_file_location("acciones_cli", ROOT / "tools" / "acciones.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def REV_OK(propuesta):
    return {"veredicto": "de_acuerdo", "motivo": "ok", "accion_sugerida": None,
            "controles": {"ok": True, "errores": [], "avisos": []}, "llamo_a_claude": True, "modelo": MODELO,
            "costo_usd": 0.0002}


class BaseFalsa:
    """inspeccion.alertas e inspeccion.acciones en memoria, con el índice único de alerta_id."""

    def __init__(self, alertas):
        self.alertas, self.acciones = alertas, []

    def execute(self, sql, params=()):
        if "FROM inspeccion.alertas a" in sql:
            con = {a["alerta_id"] for a in self.acciones}
            filas = [(i,) for i in self.alertas if i not in con][:params[0]]
            return NS(fetchall=lambda: filas)
        if sql.startswith("SELECT id FROM inspeccion.acciones"):
            fila = next(((a["id"],) for a in self.acciones if a["alerta_id"] == params[0]), None)
            return NS(fetchone=lambda: fila)
        if "INSERT INTO inspeccion.acciones" in sql:
            alerta_id = params[0]
            if alerta_id is not None and any(a["alerta_id"] == alerta_id for a in self.acciones):
                return NS(fetchone=lambda: None)
            self.acciones.append({"id": len(self.acciones) + 1, "alerta_id": alerta_id, "lote": params[1],
                                  "version_manual": params[2], "propuesta": params[3].obj, "estado": "pendiente",
                                  "costo_usd": params[5]})
            return NS(fetchone=lambda: (len(self.acciones),))
        if sql.strip().startswith("UPDATE inspeccion.acciones SET revision"):
            fila = next(a for a in self.acciones if a["id"] == params[2])
            fila["revision"] = params[0].obj
            fila["costo_usd"] = (fila.get("costo_usd") or 0) + params[1]
            return NS(rowcount=1)
        if "WHERE estado = 'pendiente' AND revision IS NULL" in sql:
            filas = [(a["id"], a["propuesta"], a.get("revision")) for a in self.acciones
                     if a["estado"] == "pendiente" and a.get("revision") is None]
            return NS(fetchall=lambda: filas)
        if sql.startswith("SELECT id, propuesta, revision FROM inspeccion.acciones WHERE id"):
            fila = next(((a["id"], a["propuesta"], a.get("revision")) for a in self.acciones if a["id"] == params[0]), None)
            return NS(fetchone=lambda: fila)
        if "propuesta->>'accion'" in sql:
            filas = [(a["id"], a["lote"], a["propuesta"]["accion"], (a.get("revision") or {}).get("veredicto"),
                      (a.get("revision") or {}).get("accion_sugerida"), a["estado"], a.get("costo_usd"),
                      a.get("publicado_en"))
                     for a in self.acciones]
            return NS(fetchall=lambda: filas)
        raise AssertionError(sql)


def _fake_proponer(llamadas):
    def proponer(alerta_id=None, lote=None):
        llamadas.append((alerta_id, lote))
        return dict(BUENA, controles={"ok": True, "errores": []}, version_manual="20261212_000000",
                    lote=lote or "SCR-261209-01", alerta_id=alerta_id, modelo=MODELO, costo_usd=0.0003,
                    trozos=["referencia/manual.md · x"])
    return proponer


def test_proponer_dos_veces_no_duplica_ni_llama_de_nuevo(capsys):
    cli, base, llamadas = _cli(), BaseFalsa([1, 2]), []
    assert cli.main(["proponer"], conn=base, proponer_fn=_fake_proponer(llamadas), revisar_fn=REV_OK) == 0
    assert cli.main(["proponer"], conn=base, proponer_fn=_fake_proponer(llamadas), revisar_fn=REV_OK) == 0
    assert llamadas == [(1, None), (2, None)] and len(base.acciones) == 2
    assert "trozos" not in base.acciones[0]["propuesta"] and base.acciones[0]["estado"] == "pendiente"
    salida = capsys.readouterr().out
    assert "#1 · SCR-261209-01 · bloquear_lote · 84.9 % NOK vs 20.0 % · controles ok · US$ 0.00030" in salida
    assert "no hay alertas sin propuesta" in salida


def test_alerta_con_fila_avisa_sin_llamar(capsys):
    cli, base, llamadas = _cli(), BaseFalsa([1]), []
    cli.main(["proponer", "--alerta", "1"], conn=base, proponer_fn=_fake_proponer(llamadas), revisar_fn=REV_OK)
    cli.main(["proponer", "--alerta", "1"], conn=base, proponer_fn=_fake_proponer(llamadas), revisar_fn=REV_OK)
    assert llamadas == [(1, None)] and len(base.acciones) == 1
    assert "ya tiene propuesta (#1)" in capsys.readouterr().out


def test_max_y_lote_sin_alerta():
    cli, base, llamadas = _cli(), BaseFalsa([1, 2, 3]), []
    cli.main(["proponer", "--max", "2"], conn=base, proponer_fn=_fake_proponer(llamadas), revisar_fn=REV_OK)
    cli.main(["proponer", "--lote", "SCR-X"], conn=base, proponer_fn=_fake_proponer(llamadas), revisar_fn=REV_OK)
    assert llamadas == [(1, None), (2, None), (None, "SCR-X")]
    assert base.acciones[-1]["alerta_id"] is None and base.acciones[-1]["lote"] == "SCR-X"


def test_error_de_propuesta_no_guarda(capsys):
    cli, base = _cli(), BaseFalsa([1])

    def falla(alerta_id=None, lote=None):
        raise agente.PropuestaError("no hay piezas del lote X en la base")
    assert cli.main(["proponer", "--lote", "X"], conn=base, proponer_fn=falla, revisar_fn=REV_OK) == 1
    assert base.acciones == [] and "no hay piezas" in capsys.readouterr().out
