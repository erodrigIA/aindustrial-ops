"""Dobles de prueba compartidos: cliente paho falso (sin broker) e Inspector falso (sin modelos)."""
import json

import numpy as np
import paho.mqtt.client as mqtt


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
        self.subscriptions = []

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

    def subscribe(self, topic, qos=0):
        self.subscriptions.append((topic, qos))
        return (mqtt.MQTT_ERR_SUCCESS, self.mid)

    def on(self, topic):
        return [p for p in self.published if p["topic"] == topic]


class Msg:
    """Mensaje recibido (lo que paho le pasa a on_message)."""

    def __init__(self, topic, payload):
        self.topic = topic
        self.payload = payload if isinstance(payload, bytes) else json.dumps(payload).encode()


class OkCode:
    is_failure = False


class FakeInspector:
    """Devuelve siempre el mismo resultado; status configurable."""

    def __init__(self, status="OK", backend="torch", patchcore="torch"):
        self.status, self.backend = status, backend
        self.backends = {"yolo": "openvino:CPU" if backend == "openvino" else backend, "patchcore": patchcore}
        self.load_s, self.notes = 0.1, []
        self.version = {"product": "screws", "recipe_version": 1, "yolo": "fake.pt",
                        "patchcore": "fake.pt", "threshold": 0.5, "backends": self.backends}

    def inspect(self, img, draw=True, labels=None):
        nok = 1 if self.status == "NOK" else 0
        result = {"status": self.status, "n_screws": 1, "n_nok": nok,
                  "screws": [{"id": 1, "box": [0, 0, 10, 10], "yolo_conf": 0.9, "score": 0.7 if nok else 0.2,
                              "ok": not nok}],
                  "timing_ms": {"yolo": 1.0, "patchcore": 2.0, "total": 3.0}, "backend": self.backend,
                  "model": self.version}
        return result, np.zeros_like(img)
