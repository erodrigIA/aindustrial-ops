"""Integración con un Mosquitto real en localhost:1883. Se salta si no hay broker."""
import json
import socket
import threading
import time
import uuid

import paho.mqtt.client as mqtt
import pytest

from api.config import Config
from api.mqtt import MqttLink
from api.store import Store


def _hay_broker(host="localhost", port=1883) -> bool:
    try:
        with socket.create_connection((host, port), timeout=1):
            return True
    except OSError:
        return False


pytestmark = pytest.mark.skipif(not _hay_broker(), reason="no hay broker MQTT en localhost:1883")


def _esperar(cond, timeout=10.0):
    fin = time.monotonic() + timeout
    while time.monotonic() < fin:
        if cond():
            return True
        time.sleep(0.05)
    return False


def test_latido_evento_y_offline_con_mosquitto(tmp_path):
    run = uuid.uuid4().hex[:8]
    cfg = Config(node_id=f"test-{run}", mqtt_prefix=f"test/{run}", heartbeat_s=1)
    recibidos, lock = [], threading.Lock()

    def on_message(_c, _u, msg):
        if not msg.payload:  # el borrado del retained al final
            return
        with lock:
            recibidos.append((msg.topic, json.loads(msg.payload)))

    sub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"sub-{run}")
    sub.on_message = on_message
    sub.connect("localhost", 1883)
    sub.subscribe(f"test/{run}/#", qos=1)
    sub.loop_start()

    store = Store(tmp_path)
    store.open_session(cfg.node_id, "screws", "L1", "explorer")
    link = MqttLink(cfg, store, lambda: {"api_url": "x", "product": "screws", "lot": "L1",
                                         "session_id": "S-0001", "pieces_today": 0, "model": None,
                                         "uptime_s": 0})
    try:
        link.start()
        assert _esperar(lambda: link.connected), "no conectó al broker"

        def estados():
            with lock:
                return [p["status"] for t, p in recibidos if t == cfg.topic_status]

        assert _esperar(lambda: estados().count("online") >= 3), "no llegaron online + latidos"
        ev = {"piece_id": "p1", "status": "OK", "ts": "2026-12-03T10:00:00.000-03:00", "node_id": cfg.node_id}
        pid = store.add_piece("S-0001", ev, None)
        link.publish_piece(pid, ev)
        assert _esperar(lambda: store.piece(pid)["mqtt_status"] == "enviado"), "no llegó el PUBACK"
        assert _esperar(lambda: any(t == cfg.topic_inspection for t, _ in recibidos))
    finally:
        link.stop()
        assert _esperar(lambda: estados()[-1:] == ["offline"]), "no llegó el offline al apagar"
        # limpiar el retained del topic de prueba
        sub.publish(cfg.topic_status, b"", qos=1, retain=True).wait_for_publish(2)
        sub.loop_stop()
        sub.disconnect()
        store.close()


def test_config_retenida_y_modo_lote_con_mosquitto(tmp_path):
    run = uuid.uuid4().hex[:8]
    cfg = Config(node_id=f"test-{run}", mqtt_prefix=f"test/{run}", heartbeat_s=1)
    recibidos, lock = [], threading.Lock()

    def on_message(_c, _u, msg):
        if msg.payload:
            with lock:
                recibidos.append((msg.topic, json.loads(msg.payload)))

    sub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"sub-{run}")
    sub.on_message = on_message
    sub.connect("localhost", 1883)
    sub.subscribe(f"test/{run}/#", qos=1)
    sub.loop_start()
    # la config queda retenida ANTES de que arranque el nodo (como la deja QEdge)
    sub.publish(cfg.topic_config, json.dumps({"hb_s": 5, "pub_mode": "lote", "pub_s": 10}),
                qos=1, retain=True).wait_for_publish(2)

    store = Store(tmp_path)
    store.open_session(cfg.node_id, "screws", "L1", "explorer")
    link = MqttLink(cfg, store, lambda: {})
    try:
        link.start()
        assert _esperar(lambda: link.conf["pub_mode"] == "lote"), "no aplicó la config retenida"

        def latidos():
            with lock:
                return [p for t, p in recibidos if t == cfg.topic_status and p.get("status") == "online"
                        and "hb_s" in p]

        assert _esperar(lambda: any(b["hb_s"] == 5 and b["pub_mode"] == "lote" for b in latidos()))
        pids = []
        for n in range(3):
            ev = {"piece_id": f"p{n}", "status": "OK", "ts": "2026-12-03T10:00:00.000-03:00", "node_id": cfg.node_id}
            pids.append(store.add_piece("S-0001", ev, None))
            link.publish_piece(pids[-1], ev)
        assert _esperar(lambda: all(store.piece(p)["mqtt_status"] == "enviado" for p in pids), 20)
        with lock:
            lotes = [p for t, p in recibidos if t == cfg.topic_batch]
            sueltos = [p for t, p in recibidos if t == cfg.topic_inspection]
        assert len(lotes) == 1 and lotes[0]["n"] == 3 and not sueltos
        assert store.load_config()["pub_mode"] == "lote"
    finally:
        link.stop()
        for topic in (cfg.topic_status, cfg.topic_config):  # limpiar los retenidos de prueba
            sub.publish(topic, b"", qos=1, retain=True).wait_for_publish(2)
        sub.loop_stop()
        sub.disconnect()
        store.close()
