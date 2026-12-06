"""Consumo de datos MQTT del nodo (bytes enviados y recibidos) por día, para el control de gastos.

Cuenta los bytes MQTT que paho escribe y lee en el socket (_sock_send / _sock_recv): todos los paquetes,
también PUBACK, keepalive (PINGREQ/PINGRESP), CONNECT y SUBSCRIBE. No cuenta TCP/IP ni el handshake TLS:
eso lo agrega la red (unos 40–60 bytes por segmento), así que el consumo real del SIM es algo mayor.

Los contadores van en memoria (paho lee de a 1 byte el header) y se guardan en data/node.db (tabla
net_usage, una fila por día) cada FLUSH_S s y al apagar. El latido lo informa como `net`.
"""
from __future__ import annotations

import threading
from datetime import date
from typing import Callable

import paho.mqtt.client as mqtt

FLUSH_S = 60.0


class NetMeter:
    def __init__(self, store, today: Callable[[], date] = date.today):
        self.store, self.today = store, today
        self._lock = threading.Lock()
        self._day = today().isoformat()
        self._tx = self._rx = 0

    def add(self, tx: int = 0, rx: int = 0) -> None:
        day = self.today().isoformat()
        if day != self._day:
            self.flush()  # lo del día anterior queda en su fila
        with self._lock:
            self._day = day
            self._tx += tx
            self._rx += rx

    def flush(self) -> None:
        with self._lock:
            day, tx, rx = self._day, self._tx, self._rx
            self._tx = self._rx = 0
        if tx or rx:
            self.store.add_net(day, tx, rx)

    def totals(self) -> dict:
        """{"day": {"tx", "rx"}, "month": {"tx", "rx"}} en bytes, lo guardado más lo que falta guardar."""
        d = self.today()
        out = self.store.net_totals(d.isoformat(), d.strftime("%Y-%m"))
        with self._lock:
            if self._day == d.isoformat():
                for k in ("day", "month"):
                    out[k]["tx"] += self._tx
                    out[k]["rx"] += self._rx
        return out


class CountingClient(mqtt.Client):
    """Cliente paho que suma al NetMeter cada byte que manda y recibe por el socket."""

    def __init__(self, *args, meter: NetMeter, **kwargs):
        super().__init__(*args, **kwargs)
        self.meter = meter

    def _sock_send(self, buf):
        n = super()._sock_send(buf)
        if n:
            self.meter.add(tx=n)
        return n

    def _sock_recv(self, bufsize):
        data = super()._sock_recv(bufsize)
        if data:
            self.meter.add(rx=len(data))
        return data
