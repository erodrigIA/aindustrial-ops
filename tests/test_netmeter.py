"""Consumo de datos MQTT: bytes por día y por mes en node.db, conteo en el socket de paho y `net` en el latido."""
import socket
from datetime import date

import paho.mqtt.client as mqtt
import pytest

from api.config import Config
from api.mqtt import MqttLink
from api.netmeter import FLUSH_S, CountingClient, NetMeter
from api.store import Store
from fakes import FakeClient


class Today:
    def __init__(self, d):
        self.d = d

    def __call__(self):
        return self.d


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path)
    yield s
    s.close()


def test_dia_y_mes_con_lo_no_guardado(store):
    today = Today(date(2026, 12, 3))
    m = NetMeter(store, today)
    m.add(tx=100, rx=40)
    assert m.totals() == {"day": {"tx": 100, "rx": 40}, "month": {"tx": 100, "rx": 40}}
    m.flush()
    m.add(tx=5)
    assert m.totals() == {"day": {"tx": 105, "rx": 40}, "month": {"tx": 105, "rx": 40}}


def test_cambio_de_dia_y_de_mes(store):
    today = Today(date(2026, 11, 30))
    m = NetMeter(store, today)
    m.add(tx=1000, rx=10)                    # noviembre
    today.d = date(2026, 12, 1)
    m.add(tx=200, rx=20)                     # al cambiar de día guarda lo anterior en su fila
    today.d = date(2026, 12, 2)
    m.add(tx=3, rx=1)
    m.flush()
    assert m.totals() == {"day": {"tx": 3, "rx": 1}, "month": {"tx": 203, "rx": 21}}
    assert store.net_totals("2026-11-30", "2026-11") == {"day": {"tx": 1000, "rx": 10},
                                                         "month": {"tx": 1000, "rx": 10}}


def test_sobrevive_al_reinicio(tmp_path):
    s = Store(tmp_path)
    m = NetMeter(s, Today(date(2026, 12, 3)))
    m.add(tx=7, rx=9)
    m.flush()
    s.close()
    s = Store(tmp_path)
    assert NetMeter(s, Today(date(2026, 12, 3))).totals()["month"] == {"tx": 7, "rx": 9}
    s.close()


def test_cliente_cuenta_bytes_del_socket(store):
    m = NetMeter(store, Today(date(2026, 12, 3)))
    c = CountingClient(mqtt.CallbackAPIVersion.VERSION2, client_id="pc-09", meter=m)
    a, b = socket.socketpair()
    try:
        c._sock = a
        assert c._sock_send(b"\x30\x05hello") == 7
        b.sendall(b"\x40\x02\x00\x01")
        assert c._sock_recv(1) == b"\x40"
        assert c._sock_recv(3) == b"\x02\x00\x01"
    finally:
        c._sock = None
        a.close()
        b.close()
    assert m.totals()["day"] == {"tx": 7, "rx": 4}


def test_latido_lleva_net_y_se_guarda_cada_minuto(store):
    t = [1000.0]
    link = MqttLink(Config(node_id="pc-09", heartbeat_s=5), store, lambda: {}, client=FakeClient(),
                    clock=lambda: t[0])
    link.meter.add(tx=300, rx=50)
    net = link.heartbeat_payload()["net"]
    assert net["day"] == {"tx": 300, "rx": 50} and net["month"] == {"tx": 300, "rx": 50}
    link.tick()
    assert store.net_totals(date.today().isoformat(), date.today().strftime("%Y-%m"))["day"]["tx"] == 0
    t[0] += FLUSH_S
    link.tick()
    assert store.net_totals(date.today().isoformat(), date.today().strftime("%Y-%m"))["day"]["tx"] == 300
