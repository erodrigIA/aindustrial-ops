"""MQTT del nodo (paho-mqtt 2.x): estado con Last Will, latido y evento por pieza con outbox.

Topics (MQTT_PREFIX = planta/linea1):
- {prefix}/nodos/{node_id}/estado · retained, qos 1: Last Will "offline", "online" al conectar,
  latido cada HEARTBEAT_S s y "offline" al apagar la API.
- {prefix}/inspeccion · qos 1, no retained: un evento por pieza.

Outbox: cada pieza ya está en SQLite como 'pendiente' antes de publicarla. Pasa a 'enviado' con el
PUBACK (on_publish por mid). Sin conexión al broker no se cuentan intentos: se espera. Si publish
falla o no llega el PUBACK en ACK_TIMEOUT_S, cuenta un intento y se reintenta cada RETRY_S;
a los 5 intentos queda 'error' con el motivo. Si el broker no está, la API sigue funcionando.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from typing import Callable

import paho.mqtt.client as mqtt

from api.config import Config
from api.store import MQTT_PENDING, Store, now_iso

log = logging.getLogger("aindustrial.mqtt")

RETRY_S = 10.0
ACK_TIMEOUT_S = 10.0
TICK_S = 0.5


def status_payload(node_id: str, status: str) -> dict:
    """Last Will, "online" al conectar y "offline" al apagar."""
    return {"node_id": node_id, "status": status, "ts": now_iso()}


class MqttLink:
    def __init__(self, cfg: Config, store: Store, status_fn: Callable[[], dict],
                 client=None, clock: Callable[[], float] = time.monotonic):
        self.cfg, self.store, self.status_fn, self.clock = cfg, store, status_fn, clock
        self.client = client if client is not None else self._make_client()
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_publish = self._on_publish
        self.connected = False
        self._lock = threading.Lock()          # nunca se tiene tomado mientras se llama a paho
        self._inflight: dict[int, tuple[int, float]] = {}  # mid → (id de la pieza, enviado en)
        self._early: dict[int, float] = {}     # PUBACK que llegó antes de registrar el mid
        self._stop = threading.Event()
        self._flush = threading.Event()
        self._thread: threading.Thread | None = None
        self._next_beat = 0.0
        self._next_retry = 0.0

    def _make_client(self):
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=self.cfg.node_id)
        c.reconnect_delay_set(min_delay=1, max_delay=30)
        return c

    # ---------- ciclo de vida ----------
    def start(self) -> None:
        payload = json.dumps(status_payload(self.cfg.node_id, "offline"))
        self.client.will_set(self.cfg.topic_status, payload, qos=1, retain=True)
        keepalive = max(10, int(self.cfg.heartbeat_s * 3))
        self.client.connect_async(self.cfg.mqtt_host, self.cfg.mqtt_port, keepalive=keepalive)
        self.client.loop_start()  # reconecta solo, también si el broker no estaba al arrancar
        self._thread = threading.Thread(target=self._run, name="mqtt-node", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Apagado limpio: "offline" retained y desconexión (el broker no manda el Last Will)."""
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)
        if self.connected:
            info = self.client.publish(self.cfg.topic_status,
                                       json.dumps(status_payload(self.cfg.node_id, "offline")),
                                       qos=1, retain=True)
            try:
                info.wait_for_publish(timeout=2)
            except (RuntimeError, ValueError):
                pass
        self.client.disconnect()
        self.client.loop_stop()

    def _run(self) -> None:
        while not self._stop.wait(TICK_S):
            try:
                self.tick()
            except Exception:  # noqa: BLE001  el hilo de MQTT no puede caerse
                log.exception("error en el ciclo MQTT")

    def tick(self) -> None:
        """Latido y reintentos según el reloj (lo llama el hilo; los tests lo llaman a mano)."""
        now = self.clock()
        if self.connected and now >= self._next_beat:
            self.heartbeat()
            self._next_beat = now + self.cfg.heartbeat_s
        if self._flush.is_set() or now >= self._next_retry:
            self._flush.clear()
            self.retry_outbox()
            self._next_retry = now + RETRY_S
        with self._lock:  # PUBACK tempranos que nunca se reclamaron (latidos, estado)
            for mid in [m for m, t in self._early.items() if now - t > 60]:
                del self._early[mid]

    # ---------- payloads ----------
    def heartbeat_payload(self) -> dict:
        return {"node_id": self.cfg.node_id, "status": "online", "ts": now_iso(), **self.status_fn()}

    def heartbeat(self) -> None:
        self.client.publish(self.cfg.topic_status, json.dumps(self.heartbeat_payload(), ensure_ascii=False),
                            qos=1, retain=True)

    # ---------- piezas ----------
    def publish_piece(self, pid: int, event: dict) -> None:
        self._send(pid, json.dumps(event, ensure_ascii=False))

    def _send(self, pid: int, payload: str) -> None:
        if not self.connected:
            self.store.note_waiting(pid, "sin conexión al broker")
            return
        info = self.client.publish(self.cfg.topic_inspection, payload, qos=1, retain=False)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            self.store.mark_failed(pid, f"publish rc={info.rc}: {mqtt.error_string(info.rc)}")
            return
        with self._lock:
            acked = self._early.pop(info.mid, None) is not None
            if not acked:
                self._inflight[info.mid] = (pid, self.clock())
        if acked:
            self.store.mark_sent(pid)

    def retry_outbox(self) -> None:
        now = self.clock()
        with self._lock:
            waiting = {pid: (mid, t) for mid, (pid, t) in self._inflight.items()}
        for row in self.store.pending():
            pid = row["id"]
            if pid in waiting:
                mid, sent_at = waiting[pid]
                if not self.connected or now - sent_at < ACK_TIMEOUT_S:
                    continue  # paho la reenvía al reconectar; se espera el PUBACK
                with self._lock:
                    self._inflight.pop(mid, None)
                if self.store.mark_failed(pid, f"sin PUBACK en {ACK_TIMEOUT_S:.0f} s") != MQTT_PENDING:
                    continue
            self._send(pid, row["json"])

    # ---------- callbacks de paho (hilo de red) ----------
    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        if getattr(reason_code, "is_failure", False):
            log.warning("MQTT: conexión rechazada (%s)", reason_code)
            return
        self.connected = True
        log.info("MQTT conectado a %s:%s", self.cfg.mqtt_host, self.cfg.mqtt_port)
        client.publish(self.cfg.topic_status, json.dumps(status_payload(self.cfg.node_id, "online")),
                       qos=1, retain=True)
        now = self.clock()
        with self._lock:  # el plazo del PUBACK corre de nuevo desde la reconexión
            self._inflight = {mid: (pid, now) for mid, (pid, _) in self._inflight.items()}
        self._next_beat = 0.0
        self._flush.set()

    def _on_disconnect(self, client, userdata, flags, reason_code, properties=None):
        if self.connected and not self._stop.is_set():
            log.warning("MQTT desconectado (%s); reintenta solo", reason_code)
        self.connected = False

    def _on_publish(self, client, userdata, mid, reason_code=None, properties=None):
        with self._lock:
            item = self._inflight.pop(mid, None)
            if item is None:
                self._early[mid] = self.clock()
        if item is not None:
            self.store.mark_sent(item[0])

    def counts(self) -> dict:
        return {"connected": self.connected, **self.store.mqtt_counts()}
