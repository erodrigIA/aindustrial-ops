"""MQTT del nodo sin broker real: cliente paho falso y reloj manual."""
import json

import paho.mqtt.client as mqtt
import pytest

from api.config import Config
from api.mqtt import ACK_TIMEOUT_S, RETRY_S, MqttLink
from api.store import Store


class Info:
    def __init__(self, rc, mid):
        self.rc, self.mid = rc, mid

    def wait_for_publish(self, timeout=None):
        return None


class FakeClient:
    """Lo mínimo de paho.mqtt.client.Client que usa MqttLink."""

    def __init__(self):
        self.published, self.will, self.mid = [], None, 0
        self.fail_rc = mqtt.MQTT_ERR_SUCCESS
        self.disconnected = False

    def will_set(self, topic, payload, qos, retain):
        self.will = {"topic": topic, "payload": json.loads(payload), "qos": qos, "retain": retain}

    def connect_async(self, *a, **k):
        pass

    def loop_start(self):
        pass

    def loop_stop(self):
        pass

    def disconnect(self):
        self.disconnected = True

    def publish(self, topic, payload, qos=0, retain=False):
        self.mid += 1
        self.published.append({"topic": topic, "payload": json.loads(payload), "qos": qos,
                               "retain": retain, "mid": self.mid})
        return Info(self.fail_rc, self.mid)

    def on(self, topic):
        return [p for p in self.published if p["topic"] == topic]


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class OkCode:
    is_failure = False


STATUS = {"api_url": "http://localhost:8000", "product": "screws", "lot": "SCR-261203-01",
          "session_id": "S-0001", "pieces_today": 3,
          "model": {"product": "screws", "recipe_version": 1}, "uptime_s": 12}
CFG = Config(node_id="pc-09", mqtt_prefix="planta/linea1", heartbeat_s=5)
T_STATE = "planta/linea1/nodos/pc-09/estado"
T_INSP = "planta/linea1/inspeccion"


@pytest.fixture
def env(tmp_path):
    store = Store(tmp_path)
    store.open_session("pc-09", "screws", "L1", "explorer")
    client, clock = FakeClient(), Clock()
    link = MqttLink(CFG, store, lambda: dict(STATUS), client=client, clock=clock)
    yield link, client, store, clock
    store.close()


def _piece(store, name="p1"):
    ev = {"piece_id": name, "status": "OK", "ts": "2026-12-03T10:00:00.000-03:00", "n_screws": 1,
          "n_nok": 0, "timing_ms": {"total": 800.0}, "node_id": "pc-09", "lot": "L1",
          "session_id": "S-0001", "source": "explorer"}
    return store.add_piece("S-0001", ev, None), ev


def test_last_will_online_y_latido(env):
    link, client, _, clock = env
    link.start()
    link.stop()  # sin conexión: no publica nada y desconecta
    assert client.will["topic"] == T_STATE and client.will["qos"] == 1 and client.will["retain"]
    assert set(client.will["payload"]) == {"node_id", "status", "ts"}
    assert client.will["payload"]["status"] == "offline" and client.will["payload"]["node_id"] == "pc-09"

    link2 = MqttLink(CFG, env[2], lambda: dict(STATUS), client=FakeClient(), clock=clock)
    c2 = link2.client
    link2._on_connect(c2, None, {}, OkCode())
    online = c2.on(T_STATE)[0]
    assert online["payload"]["status"] == "online" and online["retain"] and online["qos"] == 1
    link2.tick()
    beat = c2.on(T_STATE)[-1]
    assert beat["retain"] and beat["qos"] == 1
    assert set(beat["payload"]) == {"node_id", "status", "ts", "api_url", "product", "lot", "session_id",
                                    "pieces_today", "model", "uptime_s"}
    n = len(c2.on(T_STATE))
    clock.t += 2
    link2.tick()
    assert len(c2.on(T_STATE)) == n            # todavía no pasaron 5 s
    clock.t += 3
    link2.tick()
    assert len(c2.on(T_STATE)) == n + 1        # latido cada HEARTBEAT_S


def test_stop_publica_offline_retained(env):
    link, client, _, _ = env
    link._on_connect(client, None, {}, OkCode())
    link.stop()
    last = client.on(T_STATE)[-1]
    assert last["payload"]["status"] == "offline" and last["retain"] and client.disconnected


def test_evento_pendiente_a_enviado_con_puback(env):
    link, client, store, _ = env
    link._on_connect(client, None, {}, OkCode())
    pid, ev = _piece(store)
    link.publish_piece(pid, ev)
    msg = client.on(T_INSP)[0]
    assert msg["qos"] == 1 and not msg["retain"] and msg["payload"] == ev
    assert store.piece(pid)["mqtt_status"] == "pendiente"
    link._on_publish(client, None, msg["mid"])
    assert store.piece(pid)["mqtt_status"] == "enviado"
    assert link.counts() == {"connected": True, "pending": 0, "error": 0}


def test_puback_antes_de_registrar_el_mid(env):
    link, client, store, _ = env
    link._on_connect(client, None, {}, OkCode())
    pid, ev = _piece(store)
    link._on_publish(client, None, client.mid + 1)  # el PUBACK le gana al registro del mid
    link.publish_piece(pid, ev)
    assert store.piece(pid)["mqtt_status"] == "enviado"


def test_sin_broker_queda_pendiente_y_sale_al_reconectar(env):
    link, client, store, clock = env
    pid, ev = _piece(store)
    link.publish_piece(pid, ev)
    for _ in range(8):  # sin conexión no se cuentan intentos
        clock.t += RETRY_S
        link.tick()
    row = store.piece(pid)
    assert row["mqtt_status"] == "pendiente" and row["mqtt_attempts"] == 0
    assert row["mqtt_error"] == "sin conexión al broker" and not client.on(T_INSP)
    link._on_connect(client, None, {}, OkCode())
    link.tick()  # vacía el outbox
    msg = client.on(T_INSP)[0]
    link._on_publish(client, None, msg["mid"])
    assert store.piece(pid)["mqtt_status"] == "enviado"


def test_cinco_fallas_quedan_error_con_motivo(env):
    link, client, store, clock = env
    link._on_connect(client, None, {}, OkCode())
    client.fail_rc = mqtt.MQTT_ERR_QUEUE_SIZE
    pid, ev = _piece(store)
    link.publish_piece(pid, ev)                # intento 1
    for _ in range(6):                         # 2..5 y uno de más
        clock.t += RETRY_S
        link.tick()
    row = store.piece(pid)
    assert row["mqtt_status"] == "error" and row["mqtt_attempts"] == 5
    assert "rc=" in row["mqtt_error"]
    assert len(client.on(T_INSP)) == 5         # no se reintenta más
    assert link.counts()["error"] == 1


def test_sin_puback_cuenta_intento_y_reenvia(env):
    link, client, store, clock = env
    link._on_connect(client, None, {}, OkCode())
    pid, ev = _piece(store)
    link.publish_piece(pid, ev)
    clock.t += ACK_TIMEOUT_S + 1
    link.tick()
    row = store.piece(pid)
    assert row["mqtt_attempts"] == 1 and "PUBACK" in row["mqtt_error"]
    assert len(client.on(T_INSP)) == 2
    link._on_publish(client, None, client.on(T_INSP)[-1]["mid"])
    assert store.piece(pid)["mqtt_status"] == "enviado"
