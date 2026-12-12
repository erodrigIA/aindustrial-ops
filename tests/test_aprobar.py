"""S5 · E4 · acciones.py ver | aprobar | rechazar | publicar, sin Claude, sin broker y sin base reales."""
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from agents import referencia

ROOT = Path(__file__).resolve().parents[1]
CLAVES = {"action_id", "lot", "alert_id", "action", "status", "approved_by", "approved_at", "comment",
          "reference_version", "reviewer_verdict", "ts"}


@pytest.fixture(autouse=True)
def aislado(tmp_path, monkeypatch):
    monkeypatch.setenv("REFERENCIA_DIR", str(tmp_path / "ref"))
    monkeypatch.setenv("MQTT_PREFIX", "planta/linea1")


@pytest.fixture
def cli():
    spec = importlib.util.spec_from_file_location("acciones_cli_e4", ROOT / "tools" / "acciones.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fila(id_, veredicto="de_acuerdo", version=None, revision=True, **extra):
    f = {"id": id_, "creada": datetime(2026, 12, 12, tzinfo=timezone.utc), "alerta_id": 5, "lote": "SCR-261209-01",
         "version_manual": version or referencia.vigente()["version"],
         "propuesta": {"accion": "bloquear_lote", "motivo": "Supera el umbral.", "citas": ["referencia/manual.md · A"],
                       "numeros": {"pct_nok": 84.9, "umbral_pct": 20.0, "piezas": 258, "nok": 219}},
         "revision": ({"veredicto": veredicto, "motivo": "m", "accion_sugerida": "sin_accion" if veredicto == "objeta"
                       else None, "llamo_a_claude": True, "controles": {"ok": True, "errores": [], "avisos": []}}
                      if revision else None),
         "estado": "pendiente", "decidido_por": None, "decidido_en": None, "comentario": None, "modelo": "m",
         "costo_usd": 0.0009, "publicado_en": None, "alerta_hora": None, "alerta_piezas": 258,
         "alerta_pct_nok": 84.9, "alerta_umbral": 20.0}
    f.update(extra)
    return f


class Base:
    """inspeccion.acciones en memoria; responde a las consultas de acciones.py por su texto."""

    def __init__(self, cli, *filas):
        self.cli, self.filas = cli, {f["id"]: f for f in filas}

    def execute(self, sql, params=()):
        c = self.cli
        if sql is c.SQL_COMPLETA:
            f = self.filas.get(params[0])
            return NS(fetchone=lambda: tuple(f[k] for k in c.COLUMNAS) if f else None)
        if sql is c.SQL_DECIDIR:
            estado, por, comentario, id_ = params
            f = self.filas[id_]
            if f["estado"] != "pendiente" or f["revision"] is None:
                return NS(fetchone=lambda: None)
            f.update(estado=estado, decidido_por=por, comentario=comentario,
                     decidido_en=datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc))
            return NS(fetchone=lambda: (id_,))
        if sql is c.SQL_PUBLICADA:
            f = self.filas[params[0]]
            if f["publicado_en"] is None:
                f["publicado_en"] = datetime(2026, 12, 12, 15, 0, 1, tzinfo=timezone.utc)
            return NS(rowcount=1)
        if sql is c.SQL_SIN_PUBLICAR:
            ids = [(i,) for i, f in sorted(self.filas.items()) if f["estado"] == "aprobada" and not f["publicado_en"]]
            return NS(fetchall=lambda: ids)
        if sql is c.SQL_LISTAR:
            out = [(f["id"], f["lote"], f["propuesta"]["accion"], (f["revision"] or {}).get("veredicto"),
                    (f["revision"] or {}).get("accion_sugerida"), f["estado"], f["costo_usd"], f["publicado_en"])
                   for f in self.filas.values()]
            return NS(fetchall=lambda: out)
        raise AssertionError(sql)


class Mqtt:
    """Cliente paho simulado: con broker o sin broker, con o sin PUBACK."""

    def __init__(self, broker=True, puback=True):
        self.broker, self.puback, self.publicados = broker, puback, []

    def __call__(self):
        return self

    def connect(self, host, port, keepalive=60):
        if not self.broker:
            raise ConnectionRefusedError("sin broker")

    def loop_start(self):
        pass

    def loop_stop(self):
        pass

    def disconnect(self):
        pass

    def publish(self, topic, payload, qos=0, retain=False):
        self.publicados.append({"topic": topic, "payload": json.loads(payload), "qos": qos, "retain": retain})
        return NS(wait_for_publish=lambda timeout=None: None, is_published=lambda: self.puback)


def correr(cli, base, *argv, mqtt=None):
    return cli.main(list(argv), conn=base, crear_cliente=mqtt or Mqtt())


def test_aprobar_pide_por(cli):
    with pytest.raises(SystemExit):
        correr(cli, Base(cli, fila(1)), "aprobar", "1", "--si")


def test_aprobar_publica_con_puback_y_graba_publicado_en(cli, capsys):
    base, mqtt = Base(cli, fila(1)), Mqtt()
    assert correr(cli, base, "aprobar", "1", "--por", "Ernest", "--si", mqtt=mqtt) == 0
    f = base.filas[1]
    assert f["estado"] == "aprobada" and f["decidido_por"] == "Ernest" and f["publicado_en"] is not None
    [m] = mqtt.publicados
    assert m["topic"] == "planta/linea1/acciones" and m["qos"] == 1 and m["retain"] is False
    assert set(m["payload"]) == CLAVES
    assert m["payload"]["status"] == "approved" and m["payload"]["action"] == "bloquear_lote"
    assert m["payload"]["reviewer_verdict"] == "de_acuerdo" and m["payload"]["action_id"] == 1
    assert "publicada en planta/linea1/acciones" in capsys.readouterr().out


@pytest.mark.parametrize("f", [fila(1, veredicto="objeta"), fila(1, version="20200101_000000")])
def test_comentario_obligatorio_si_objeta_o_manual_viejo(cli, capsys, f):
    base, mqtt = Base(cli, f), Mqtt()
    assert correr(cli, base, "aprobar", "1", "--por", "Ernest", "--si", mqtt=mqtt) == 1
    assert base.filas[1]["estado"] == "pendiente" and mqtt.publicados == []
    assert "--comentario es obligatorio" in capsys.readouterr().out
    assert correr(cli, base, "aprobar", "1", "--por", "Ernest", "--comentario", "Lo reviso en planta", "--si",
                  mqtt=mqtt) == 0
    assert base.filas[1]["comentario"] == "Lo reviso en planta"


def test_ver_muestra_los_dos_avisos(cli, capsys):
    base = Base(cli, fila(1, veredicto="objeta", version="20261212_121108"))
    assert correr(cli, base, "ver", "1") == 0
    out = capsys.readouterr().out
    assert "**El revisor objeta**: sugiere sin_accion" in out
    assert f"**Propuesta hecha con el manual 20261212_121108; el vigente es {referencia.vigente()['version']}**" in out
    assert "bloquear_lote" in out and "84.9 % NOK (219 de 258 piezas)" in out


def test_no_se_decide_dos_veces(cli, capsys):
    base, mqtt = Base(cli, fila(1)), Mqtt()
    correr(cli, base, "aprobar", "1", "--por", "Ernest", "--si", mqtt=mqtt)
    assert correr(cli, base, "rechazar", "1", "--por", "Otra", "--motivo", "x", "--si", mqtt=mqtt) == 1
    assert correr(cli, base, "aprobar", "1", "--por", "Otra", "--si", mqtt=mqtt) == 1
    assert base.filas[1]["estado"] == "aprobada" and base.filas[1]["decidido_por"] == "Ernest"
    assert len(mqtt.publicados) == 1
    assert "ya decidida (aprobada, por Ernest," in capsys.readouterr().out


def test_carrera_entre_consolas_no_pisa(cli, capsys):
    """Si otra consola decide entre la lectura y el UPDATE, el UPDATE ... AND estado='pendiente' no devuelve fila."""
    base = Base(cli, fila(1))
    original = base.execute

    def execute(sql, params=()):
        if sql is cli.SQL_DECIDIR:
            base.filas[1].update(estado="rechazada", decidido_por="Otra")
        return original(sql, params)
    base.execute = execute
    assert correr(cli, base, "aprobar", "1", "--por", "Ernest", "--si") == 1
    assert base.filas[1]["decidido_por"] == "Otra" and "ya decidida (rechazada, por Otra" in capsys.readouterr().out


def test_no_se_decide_sin_revision(cli, capsys):
    base = Base(cli, fila(1, revision=False))
    assert correr(cli, base, "aprobar", "1", "--por", "Ernest", "--si") == 1
    assert base.filas[1]["estado"] == "pendiente" and "primero: acciones.py revisar --id 1" in capsys.readouterr().out


def test_rechazar_pide_motivo_y_no_publica(cli):
    base, mqtt = Base(cli, fila(1)), Mqtt()
    with pytest.raises(SystemExit):
        correr(cli, base, "rechazar", "1", "--por", "Ernest", "--si", mqtt=mqtt)
    assert correr(cli, base, "rechazar", "1", "--por", "Ernest", "--motivo", "Prueba", "--si", mqtt=mqtt) == 0
    f = base.filas[1]
    assert f["estado"] == "rechazada" and f["comentario"] == "Prueba" and f["publicado_en"] is None
    assert mqtt.publicados == []


def test_confirmacion_n_no_cambia_nada(cli, monkeypatch):
    base = Base(cli, fila(1))
    monkeypatch.setattr("builtins.input", lambda prompt="": "n")
    assert correr(cli, base, "aprobar", "1", "--por", "Ernest") == 1
    assert base.filas[1]["estado"] == "pendiente"


def test_sin_broker_queda_aprobada_sin_publicar_y_publicar_reintenta(cli, capsys):
    base = Base(cli, fila(1), fila(2, alerta_id=None, lote="SCR-X"))
    assert correr(cli, base, "aprobar", "1", "--por", "Ernest", "--si", mqtt=Mqtt(broker=False)) == 0
    assert correr(cli, base, "aprobar", "2", "--por", "Ernest", "--si", mqtt=Mqtt(puback=False)) == 0
    assert base.filas[1]["estado"] == "aprobada" and base.filas[1]["publicado_en"] is None
    assert base.filas[2]["publicado_en"] is None
    out = capsys.readouterr().out
    assert "#1: aprobada, pero no publicada (no hay broker" in out and "no llegó el PUBACK" in out
    correr(cli, base, "listar")
    assert "#1 · SCR-261209-01 · bloquear_lote · de_acuerdo · aprobada · publicada: no" in capsys.readouterr().out

    mqtt = Mqtt()
    assert correr(cli, base, "publicar", mqtt=mqtt) == 0
    assert [m["payload"]["action_id"] for m in mqtt.publicados] == [1, 2]
    assert base.filas[1]["publicado_en"] is not None and base.filas[2]["publicado_en"] is not None
    assert correr(cli, base, "publicar", mqtt=mqtt) == 0  # ya no queda ninguna
    assert correr(cli, base, "publicar", "--id", "1", mqtt=mqtt) == 0
    assert len(mqtt.publicados) == 2
    out = capsys.readouterr().out
    assert "no hay acciones aprobadas sin publicar" in out and "ya publicada" in out


def test_publicar_no_publica_una_rechazada(cli):
    base, mqtt = Base(cli, fila(1, estado="rechazada")), Mqtt()
    assert correr(cli, base, "publicar", "--id", "1", mqtt=mqtt) == 1 and mqtt.publicados == []


def test_payload_tiene_las_claves_del_contrato(cli):
    f = fila(1, estado="aprobada", decidido_por="Ernest", comentario="c",
             decidido_en=datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc))
    p = cli.payload(f)
    assert set(p) == CLAVES and p["approved_at"] == "2026-12-12T15:00:00+00:00" and p["alert_id"] == 5
    assert p["reference_version"] == f["version_manual"]


def test_sesion_de_langfuse(cli):
    assert cli.sesion_de(5, "SCR-261209-01") == "accion-5"
    assert cli.sesion_de(None, "SCR-261210-01") == "accion-lote-SCR-261210-01"
