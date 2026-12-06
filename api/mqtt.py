"""MQTT del nodo (paho-mqtt 2.x): estado con Last Will, latido, config remota y piezas con store-and-forward.

Topics (MQTT_PREFIX = planta/linea1):
- {prefix}/nodos/{node_id}/estado · retained, qos 1: Last Will "offline", "online" al conectar,
  latido cada hb_s s (con hb_s, pub_mode, pub_s, outbox_pendientes y net: bytes MQTT de hoy y del mes)
  y "offline" al apagar la API.
- {prefix}/nodes/{node_id}/config · retained, lo publica QEdge: {"hb_s", "pub_mode", "pub_s"}.
- {prefix}/inspeccion · qos 1: modo "inmediato", un evento por pieza al terminarla.
- {prefix}/inspeccion/lote · qos 1: modo "lote", cada pub_s s un mensaje con las piezas pendientes.

Store-and-forward: cada pieza ya está en SQLite como 'pendiente' antes de publicarla y pasa a
'enviado' con el PUBACK (on_publish por mid). Un solo vaciado de la outbox a la vez (lock) y en orden
de id: una pieza nueva no se adelanta a las que esperan, y una pieza en vuelo no se vuelve a mandar.
Sin conexión al broker no se cuentan intentos: se espera y sale al reconectar. Si publish falla o no
llega el PUBACK en ACK_TIMEOUT_S, cuenta un intento y se reintenta; a los 5 queda 'error' con el
motivo (la pieza nunca se borra). Si el broker no está, la API sigue funcionando.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from typing import Callable

import paho.mqtt.client as mqtt

from api import node_config
from api.config import Config
from api.netmeter import FLUSH_S, CountingClient, NetMeter
from api.store import MQTT_PENDING, Store, now_iso

log = logging.getLogger("aindustrial.mqtt")

RETRY_S = 10.0
ACK_TIMEOUT_S = 10.0
TICK_S = 0.5
MAX_BATCH = 200  # piezas por mensaje en modo lote (el resto sale en el siguiente)


def status_payload(node_id: str, status: str) -> dict:
    """Last Will, "online" al conectar y "offline" al apagar."""
    return {"node_id": node_id, "status": status, "ts": now_iso()}


class MqttLink:
    def __init__(self, cfg: Config, store: Store, status_fn: Callable[[], dict],
                 client=None, clock: Callable[[], float] = time.monotonic):
        self.cfg, self.store, self.status_fn, self.clock = cfg, store, status_fn, clock
        self.meter = NetMeter(store)
        self.conf = node_config.defaults(cfg.heartbeat_s)
        saved = store.load_config()
        if saved:  # la última config aplicada sobrevive al reinicio
            conf, err = node_config.parse(saved, self.conf)
            if conf:
                self.conf = conf
            else:
                log.warning("config guardada en node.db inválida (%s): se usan los defaults", err)
        self.client = client if client is not None else self._make_client()
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_publish = self._on_publish
        self.client.on_message = self._on_message
        self.connected = False
        self._lock = threading.Lock()          # nunca se tiene tomado mientras se llama a paho
        self._drain_lock = threading.Lock()    # un solo vaciado de la outbox a la vez (orden, sin duplicar)
        self._inflight: dict[int, tuple[tuple[int, ...], float]] = {}  # mid → (ids de piezas, enviado en)
        self._early: dict[int, float] = {}     # PUBACK que llegó antes de registrar el mid
        self._stop = threading.Event()
        self._flush = threading.Event()
        self._thread: threading.Thread | None = None
        self._next_beat = 0.0
        self._next_retry = 0.0
        self._next_batch = clock() + self.conf["pub_s"]
        self._next_flush = clock() + FLUSH_S

    def _make_client(self):
        c = CountingClient(mqtt.CallbackAPIVersion.VERSION2, client_id=self.cfg.node_id, meter=self.meter)
        c.reconnect_delay_set(min_delay=1, max_delay=30)
        return c

    @property
    def batch_mode(self) -> bool:
        return self.conf["pub_mode"] == node_config.BATCH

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
        self.meter.flush()

    def _run(self) -> None:
        while not self._stop.wait(TICK_S):
            try:
                self.tick()
            except Exception:  # noqa: BLE001  el hilo de MQTT no puede caerse
                log.exception("error en el ciclo MQTT")

    def tick(self) -> None:
        """Latido, lotes y reintentos según el reloj (lo llama el hilo; los tests lo llaman a mano)."""
        now = self.clock()
        if self.connected and now >= self._next_beat:
            self.heartbeat()
            self._next_beat = now + self.conf["hb_s"]
        if self.batch_mode:
            if self._flush.is_set() or now >= self._next_batch:
                self._flush.clear()
                self.drain()
                self._next_batch = now + self.conf["pub_s"]
        elif self._flush.is_set() or now >= self._next_retry:
            self._flush.clear()
            self.drain()
            self._next_retry = now + RETRY_S
        if now >= self._next_flush:
            self.meter.flush()
            self._next_flush = now + FLUSH_S
        with self._lock:  # PUBACK tempranos que nunca se reclamaron (latidos, estado)
            for mid in [m for m, t in self._early.items() if now - t > 60]:
                del self._early[mid]

    # ---------- latido ----------
    def heartbeat_payload(self) -> dict:
        return {"node_id": self.cfg.node_id, "status": "online", "ts": now_iso(), **self.status_fn(),
                **node_config.for_heartbeat(self.conf),
                "outbox_pendientes": self.store.mqtt_counts()["pending"], "net": self.meter.totals()}

    def heartbeat(self) -> None:
        self.client.publish(self.cfg.topic_status, json.dumps(self.heartbeat_payload(), ensure_ascii=False),
                            qos=1, retain=True)

    # ---------- config remota ----------
    def apply_config(self, raw) -> bool:
        """Aplica y guarda en node.db. Inválida: warning y se ignora. Mensaje vacío (retenido borrado): nada."""
        if not raw:
            return False
        conf, err = node_config.parse(raw, self.conf)
        if conf is None:
            log.warning("config remota ignorada (%s): %r", err, raw[:200] if isinstance(raw, bytes) else raw)
            return False
        self.store.save_config(conf)
        old, self.conf = self.conf, conf
        now = self.clock()
        if conf["pub_s"] != old["pub_s"] or conf["pub_mode"] != old["pub_mode"]:
            self._next_batch = now + conf["pub_s"]
        if conf["pub_mode"] != old["pub_mode"]:
            self._flush.set()  # lo pendiente sale con el modo nuevo
        self._next_beat = 0.0  # latido ya: QEdge confirma la config con el hb_s del latido
        log.info("config remota aplicada: %s", node_config.for_heartbeat(conf))
        return True

    # ---------- piezas ----------
    def publish_piece(self, pid: int, event: dict) -> None:
        """La pieza ya está en node.db como 'pendiente'. Inmediato: vacía la outbox ya (en orden).
        Lote: espera al próximo envío cada pub_s."""
        if self.batch_mode:
            return
        if not self.connected:
            self.store.note_waiting(pid, "sin conexión al broker")
            return
        self.drain()

    def drain(self) -> None:
        """Vacía la outbox en orden de id: pieza por pieza (inmediato) o en un mensaje (lote)."""
        with self._drain_lock:
            ready = self._ready_rows()
            if not ready:
                return
            if not self.connected:
                for row in ready:
                    self.store.note_waiting(row["id"], "sin conexión al broker")
                return
            if self.batch_mode:
                for start in range(0, len(ready), MAX_BATCH):
                    if not self._send_batch(ready[start:start + MAX_BATCH]):
                        break
            else:
                for row in ready:
                    if not self._send(self.cfg.topic_inspection, (row["id"],), row["json"]):
                        break  # las siguientes no se adelantan: se reintenta todo en orden

    def _ready_rows(self) -> list[dict]:
        """Pendientes que se pueden mandar ya: no están en vuelo, o venció su PUBACK (cuenta intento)."""
        now = self.clock()
        with self._lock:
            waiting = {}
            for mid, (pids, t) in self._inflight.items():
                for pid in pids:
                    waiting[pid] = (mid, t)
        ready, expired = [], set()
        for row in self.store.pending():
            pid = row["id"]
            if pid in waiting:
                mid, sent_at = waiting[pid]
                if not self.connected or now - sent_at < ACK_TIMEOUT_S:
                    continue  # paho la reenvía al reconectar; se espera el PUBACK
                expired.add(mid)
                if self.store.mark_failed(pid, f"sin PUBACK en {ACK_TIMEOUT_S:.0f} s") != MQTT_PENDING:
                    continue
            ready.append(row)
        if expired:
            with self._lock:
                for mid in expired:
                    self._inflight.pop(mid, None)
        return ready

    def _send_batch(self, rows: list[dict]) -> bool:
        pieces = [{**json.loads(r["json"]), "record_id": r["id"]} for r in rows]
        payload = json.dumps({"node_id": self.cfg.node_id, "ts": now_iso(), "n": len(pieces), "piezas": pieces},
                             ensure_ascii=False)
        return self._send(self.cfg.topic_batch, tuple(r["id"] for r in rows), payload)

    def _send(self, topic: str, pids: tuple[int, ...], payload: str) -> bool:
        info = self.client.publish(topic, payload, qos=1, retain=False)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            for pid in pids:
                self.store.mark_failed(pid, f"publish rc={info.rc}: {mqtt.error_string(info.rc)}")
            return False
        with self._lock:
            acked = self._early.pop(info.mid, None) is not None
            if not acked:
                self._inflight[info.mid] = (pids, self.clock())
        if acked:
            for pid in pids:
                self.store.mark_sent(pid)
        return True

    # ---------- callbacks de paho (hilo de red) ----------
    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        if getattr(reason_code, "is_failure", False):
            log.warning("MQTT: conexión rechazada (%s)", reason_code)
            return
        self.connected = True
        log.info("MQTT conectado a %s:%s", self.cfg.mqtt_host, self.cfg.mqtt_port)
        client.publish(self.cfg.topic_status, json.dumps(status_payload(self.cfg.node_id, "online")),
                       qos=1, retain=True)
        client.subscribe(self.cfg.topic_config, qos=1)  # el retenido llega enseguida
        now = self.clock()
        with self._lock:  # el plazo del PUBACK corre de nuevo desde la reconexión
            self._inflight = {mid: (pids, now) for mid, (pids, _) in self._inflight.items()}
        self._next_beat = 0.0
        self._flush.set()  # lo que quedó pendiente sale al reconectar (también en modo lote)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties=None):
        if self.connected and not self._stop.is_set():
            log.warning("MQTT desconectado (%s); reintenta solo", reason_code)
        self.connected = False

    def _on_message(self, client, userdata, msg):
        if msg.topic == self.cfg.topic_config:
            self.apply_config(msg.payload)

    def _on_publish(self, client, userdata, mid, reason_code=None, properties=None):
        with self._lock:
            item = self._inflight.pop(mid, None)
            if item is None:
                self._early[mid] = self.clock()
        if item is not None:
            for pid in item[0]:
                self.store.mark_sent(pid)

    def counts(self) -> dict:
        return {"connected": self.connected, **self.store.mqtt_counts()}
