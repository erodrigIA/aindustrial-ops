"""Config remota del nodo y store-and-forward (cliente paho falso, reloj manual)."""
import logging

import paho.mqtt.client as mqtt
import pytest

from api import node_config
from api.config import Config
from api.mqtt import MqttLink
from api.store import Store
from fakes import FakeClient, Msg, OkCode

CFG = Config(node_id="pc-09", mqtt_prefix="planta/linea1", heartbeat_s=5)
T_STATE = "planta/linea1/nodos/pc-09/estado"
T_INSP = "planta/linea1/inspeccion"
T_BATCH = "planta/linea1/inspeccion/lote"
T_CONFIG = "planta/linea1/nodes/pc-09/config"
DEF = node_config.defaults(5)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def env(tmp_path):
    store = Store(tmp_path)
    store.open_session("pc-09", "screws", "L1", "explorer")
    client, clock = FakeClient(), Clock()
    link = MqttLink(CFG, store, lambda: {}, client=client, clock=clock)
    yield link, client, store, clock
    store.close()


def piece(link, store, n):
    ev = {"piece_id": f"p{n}", "status": "OK", "ts": "2026-12-03T10:00:00.000-03:00", "node_id": "pc-09"}
    pid = store.add_piece("S-0001", ev, None)
    link.publish_piece(pid, ev)
    return pid


def ack_all(link, client, topic):
    for m in client.on(topic):
        link._on_publish(client, None, m["mid"])


# ---------------------------------------------------------------- validación
def test_config_valida_parcial_y_completa():
    assert node_config.parse(b'{"hb_s":60,"pub_mode":"lote","pub_s":30}', DEF) == \
        ({"hb_s": 60.0, "pub_mode": "lote", "pub_s": 30.0}, None)
    conf, err = node_config.parse('{"hb_s": 300}', DEF)           # lo que manda QEdge
    assert err is None and conf == {**DEF, "hb_s": 300.0}
    conf, _ = node_config.parse({"hb_s": 5, "sensor_s": 60}, DEF)  # claves ajenas se ignoran
    assert conf["hb_s"] == 5.0
    assert node_config.for_heartbeat({"hb_s": 60.0, "pub_mode": "lote", "pub_s": 12.5}) == \
        {"hb_s": 60, "pub_mode": "lote", "pub_s": 12.5}


@pytest.mark.parametrize("raw", [
    b'{"hb_s": 4}', b'{"hb_s": "60"}', b'{"hb_s": true}', b'{"pub_s": 9}', b'{"pub_mode": "rafaga"}',
    b'{"hb_s": 60, "pub_s": 5}', b'no es json', b'[60]', b'{"sensor_s": 60}', b'\xff\xfe',
])
def test_config_invalida_se_rechaza(raw):
    conf, err = node_config.parse(raw, DEF)
    assert conf is None and err


# ---------------------------------------------------------------- aplicar por MQTT
def test_aplica_config_cambia_latido_y_la_guarda(env, tmp_path):
    link, client, store, clock = env
    link._on_connect(client, None, {}, OkCode())
    assert (T_CONFIG, 1) in client.subscriptions
    link.tick()                                        # latido inmediato al conectar
    link._on_message(client, None, Msg(T_CONFIG, {"hb_s": 60, "pub_mode": "lote", "pub_s": 30}))
    link.tick()                                        # latido ya, para que QEdge confirme
    beat = client.on(T_STATE)[-1]["payload"]
    assert (beat["hb_s"], beat["pub_mode"], beat["pub_s"], beat["outbox_pendientes"]) == (60, "lote", 30, 0)
    n = len(client.on(T_STATE))
    clock.t += 30
    link.tick()
    assert len(client.on(T_STATE)) == n                # ya no late cada 5 s
    clock.t += 30
    link.tick()
    assert len(client.on(T_STATE)) == n + 1            # late cada 60 s
    # sobrevive al reinicio: otra instancia con la misma node.db arranca con esa config
    link2 = MqttLink(CFG, store, lambda: {}, client=FakeClient(), clock=clock)
    assert link2.conf == {"hb_s": 60.0, "pub_mode": "lote", "pub_s": 30.0}


def test_config_invalida_warning_y_se_ignora(env, caplog):
    link, client, store, _ = env
    link._on_message(client, None, Msg(T_CONFIG, {"hb_s": 60}))
    with caplog.at_level(logging.WARNING, logger="aindustrial.mqtt"):
        link._on_message(client, None, Msg(T_CONFIG, {"hb_s": 60, "pub_s": 3}))
        link._on_message(client, None, Msg(T_CONFIG, b"{roto"))
    assert len([r for r in caplog.records if "config remota ignorada" in r.message]) == 2
    assert link.conf["hb_s"] == 60.0 and link.conf["pub_s"] == 60.0
    assert store.load_config()["hb_s"] == 60.0
    link._on_message(client, None, Msg(T_CONFIG, b""))  # retenido borrado: no cambia nada
    assert link.conf["hb_s"] == 60.0


# ---------------------------------------------------------------- modo lote
def test_modo_lote_un_mensaje_cada_pub_s(env):
    link, client, store, clock = env
    link._on_connect(client, None, {}, OkCode())
    link.tick()
    link._on_message(client, None, Msg(T_CONFIG, {"pub_mode": "lote", "pub_s": 20}))
    link.tick()
    pids = [piece(link, store, n) for n in range(3)]
    assert not client.on(T_INSP) and not client.on(T_BATCH)   # no publica pieza por pieza
    assert link.heartbeat_payload()["outbox_pendientes"] == 3
    clock.t += 10
    link.tick()
    assert not client.on(T_BATCH)                              # todavía no pasaron 20 s
    clock.t += 10
    link.tick()
    [msg] = client.on(T_BATCH)
    body = msg["payload"]
    assert msg["qos"] == 1 and not msg["retain"] and body["n"] == 3 and body["node_id"] == "pc-09"
    assert [p["record_id"] for p in body["piezas"]] == pids    # en orden
    assert [p["piece_id"] for p in body["piezas"]] == ["p0", "p1", "p2"]
    assert all(store.piece(p)["mqtt_status"] == "pendiente" for p in pids)
    clock.t += 5
    link.tick()
    assert len(client.on(T_BATCH)) == 1                        # en vuelo: no se duplica
    ack_all(link, client, T_BATCH)
    assert all(store.piece(p)["mqtt_status"] == "enviado" for p in pids)
    clock.t += 20
    link.tick()
    assert len(client.on(T_BATCH)) == 1                        # nada pendiente: no manda vacíos


def test_lote_que_falla_no_pierde_piezas(env):
    link, client, store, clock = env
    link._on_connect(client, None, {}, OkCode())
    link._on_message(client, None, Msg(T_CONFIG, {"pub_mode": "lote", "pub_s": 10}))
    pids = [piece(link, store, n) for n in range(2)]
    client.fail_rc = mqtt.MQTT_ERR_QUEUE_SIZE
    clock.t += 10
    link.tick()
    assert all(store.piece(p)["mqtt_status"] == "pendiente" and store.piece(p)["mqtt_attempts"] == 1 for p in pids)
    client.fail_rc = mqtt.MQTT_ERR_SUCCESS
    clock.t += 10
    link.tick()
    ack_all(link, client, T_BATCH)
    assert all(store.piece(p)["mqtt_status"] == "enviado" for p in pids)


# ---------------------------------------------------------------- store-and-forward
def test_broker_caido_pendientes_reconexion_enviadas_en_orden(env):
    link, client, store, clock = env
    old = [piece(link, store, n) for n in range(3)]            # broker caído
    assert not client.on(T_INSP)
    assert all(store.piece(p)["mqtt_status"] == "pendiente" for p in old)
    assert link.heartbeat_payload()["outbox_pendientes"] == 3
    link._on_connect(client, None, {}, OkCode())
    new = piece(link, store, 3)                                # llega una pieza justo al reconectar
    link.tick()
    sent = [m["payload"]["piece_id"] for m in client.on(T_INSP)]
    assert sent == ["p0", "p1", "p2", "p3"]                    # en orden: la nueva no se adelanta
    clock.t += 5
    link.tick()
    assert len(client.on(T_INSP)) == 4                         # en vuelo: no se duplica
    ack_all(link, client, T_INSP)
    assert all(store.piece(p)["mqtt_status"] == "enviado" for p in old + [new])
    assert link.heartbeat_payload()["outbox_pendientes"] == 0


def test_corte_con_piezas_en_vuelo_no_duplica(env):
    link, client, store, clock = env
    link._on_connect(client, None, {}, OkCode())
    pid = piece(link, store, 0)
    assert len(client.on(T_INSP)) == 1
    link._on_disconnect(client, None, {}, OkCode())
    clock.t += 60
    link.tick()                                                # sin conexión: se espera
    link._on_connect(client, None, {}, OkCode())               # paho reenvía lo suyo
    link.tick()
    assert len(client.on(T_INSP)) == 1                         # nosotros no la mandamos de nuevo
    link._on_publish(client, None, client.on(T_INSP)[0]["mid"])
    assert store.piece(pid)["mqtt_status"] == "enviado"


def test_falla_de_publicacion_no_pierde_la_pieza_ni_el_orden(env):
    link, client, store, clock = env
    link._on_connect(client, None, {}, OkCode())
    link.tick()
    client.fail_rc = mqtt.MQTT_ERR_QUEUE_SIZE
    a = piece(link, store, 0)
    assert store.piece(a)["mqtt_status"] == "pendiente" and store.piece(a)["mqtt_attempts"] == 1
    client.fail_rc = mqtt.MQTT_ERR_SUCCESS
    b = piece(link, store, 1)                                  # sale primero la que falló
    assert [m["payload"]["piece_id"] for m in client.on(T_INSP)][-2:] == ["p0", "p1"]
    ack_all(link, client, T_INSP)
    assert store.piece(a)["mqtt_status"] == "enviado" and store.piece(b)["mqtt_status"] == "enviado"


def test_lote_sin_puback_cuenta_intento_y_reenvia(env):
    link, client, store, clock = env
    link._on_connect(client, None, {}, OkCode())
    link._on_message(client, None, Msg(T_CONFIG, {"pub_mode": "lote", "pub_s": 20}))
    pid = piece(link, store, 0)
    clock.t += 20
    link.tick()
    clock.t += 20                                              # sin PUBACK en 10 s
    link.tick()
    assert len(client.on(T_BATCH)) == 2 and store.piece(pid)["mqtt_attempts"] == 1
    ack_all(link, client, T_BATCH)
    assert store.piece(pid)["mqtt_status"] == "enviado"
