"""F5: inspección en vivo con replay (sin webcam). Inspector falso, data/ en tmp_path y MQTT falso."""
import threading
import time

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

import api.main as api_main
from api.live import ReplaySource
from fakes import FakeInspector, OkCode


class SlowInspector(FakeInspector):
    """Como un PatchCore lento: cada inspección tarda `delay` s."""

    def __init__(self, delay=1.0, **kw):
        super().__init__(**kw)
        self.delay = delay

    def inspect(self, img, draw=True, labels=None):
        time.sleep(self.delay)
        return super().inspect(img, draw, labels)


@pytest.fixture
def fotos(tmp_path):
    folder = tmp_path / "ronda"
    folder.mkdir()
    for name, color in (("a", 60), ("b", 200)):
        cv2.imwrite(str(folder / f"{name}.jpg"), np.full((120, 160, 3), color, np.uint8))
    return folder


def _nodo(monkeypatch, tmp_path, inspector):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(api_main, "models_present", lambda recipe: True)
    monkeypatch.setattr(api_main, "_load_inspector", lambda recipe: inspector)
    c = TestClient(api_main.app)
    c.__enter__()
    link = api_main.state.mqtt
    link._on_connect(link.client, None, {}, OkCode())
    return c, link.client


@pytest.fixture
def vivo(monkeypatch, tmp_path, fotos):
    c, client = _nodo(monkeypatch, tmp_path, FakeInspector(status="NOK", backend="openvino"))
    r = c.put("/live", json={"source": "replay", "replay_dir": str(fotos), "replay_s": 30, "fps": 20})
    assert r.status_code == 200 and r.json()["running"]
    yield c, client
    c.__exit__(None, None, None)


def test_replay_avanza_y_vuelve_a_empezar(fotos):
    t = [0.0]
    src = ReplaySource(fotos, 2.0, clock=lambda: t[0])
    keys = []
    for t[0] in (0.0, 1.9, 2.0, 4.1, 6.0):
        frame, key = src.read()
        assert frame.shape == (120, 160, 3)
        keys.append(key)
    assert keys == ["a", "a", "b", "a", "b"]


def test_replay_sin_fotos_falla(tmp_path):
    with pytest.raises(FileNotFoundError):
        ReplaySource(tmp_path, 1.0)


def test_stream_mjpeg(vivo):
    c, _ = vivo
    r = c.get("/stream?frames=2")
    assert r.status_code == 200 and r.headers["content-type"].startswith("multipart/x-mixed-replace")
    assert r.content.count(b"--frame\r\nContent-Type: image/jpeg") == 2
    assert r.content.count(b"\xff\xd8") >= 2           # dos JPEG


def test_trigger_inspecciona_el_frame_actual_y_pasa_por_la_outbox(vivo):
    c, client = vivo
    r = c.post("/trigger")
    assert r.status_code == 200
    b = r.json()
    assert b["piece_id"] == "a" and b["source"] == "replay" and b["status"] == "NOK" and b["record_id"]
    assert b["mqtt_status"] == "pendiente"
    ev = client.on("planta/linea1/inspeccion")
    assert len(ev) == 1 and ev[0]["payload"]["piece_id"] == "a" and ev[0]["payload"]["source"] == "replay"
    s = c.get("/live/stats").json()
    assert (s["total"], s["ok"], s["nok"], s["empty"], s["pct_nok"]) == (1, 0, 1, 0, 100.0)
    assert s["session_id"] == b["session_id"]
    assert s["last"]["piece_id"] == "a" and s["last"]["backend"] == "openvino"
    assert s["last"]["backends"] == {"yolo": "openvino:CPU", "patchcore": "torch"}
    assert s["last"]["screws"][0]["box"] == [0, 0, 10, 10]          # QEdge recorta el heatmap con la caja
    piezas = c.get(f"/sessions/{b['session_id']}/pieces").json()
    assert piezas[0]["backend"] == "openvino" and piezas[0]["backends"] == s["last"]["backends"]


def test_put_live_invalido(vivo, tmp_path):
    c, _ = vivo
    assert c.put("/live", json={"source": "cinta"}).status_code == 422
    assert c.put("/live", json={"auto_s": 0}).status_code == 422
    vacia = tmp_path / "vacia"
    vacia.mkdir()
    assert c.put("/live", json={"replay_dir": str(vacia)}).status_code == 409


def test_el_video_no_se_frena_con_patchcore_lento(monkeypatch, tmp_path, fotos):
    c, _ = _nodo(monkeypatch, tmp_path, SlowInspector(delay=1.0))
    try:
        c.put("/live", json={"replay_dir": str(fotos), "replay_s": 30, "fps": 20})
        live = api_main.live
        live.wait_frame()
        hilo = threading.Thread(target=lambda: c.post("/trigger"))
        hilo.start()
        time.sleep(0.2)                                   # la inspección ya empezó
        assert c.post("/trigger").status_code == 409      # una a la vez
        antes = live.frames
        time.sleep(0.5)
        assert live.status()["busy"] and live.frames - antes >= 5   # ~10 frames a 20 fps mientras inspecciona
        hilo.join()
        assert c.get("/live/stats").json()["total"] == 1
    finally:
        c.__exit__(None, None, None)


def test_modo_auto(monkeypatch, tmp_path, fotos):
    c, client = _nodo(monkeypatch, tmp_path, FakeInspector())
    try:
        r = c.put("/live", json={"replay_dir": str(fotos), "replay_s": 30, "fps": 20, "mode": "auto",
                                 "auto_s": 0.3})
        assert r.json()["mode"] == "auto"
        time.sleep(1.5)
        s = c.get("/live/stats").json()
        assert s["total"] >= 2 and s["ok"] == s["total"] and s["pct_nok"] == 0.0
        assert len(client.on("planta/linea1/inspeccion")) == s["total"]
        c.post("/live/stop")
        assert not c.get("/live").json()["running"]
    finally:
        c.__exit__(None, None, None)


class FakeCap:
    """cv2.VideoCapture falso: las cámaras 0 (1280×720) y 1 (1920×1080) abren; el resto no."""
    SIZES = {0: (720, 1280), 1: (1080, 1920)}

    def __init__(self, index):
        self.index = index

    def isOpened(self):  # noqa: N802
        return self.index in self.SIZES

    def read(self):
        return True, np.zeros((*self.SIZES[self.index], 3), np.uint8)

    def get(self, prop):
        return 0

    def release(self):
        pass


def test_lista_de_camaras(monkeypatch):
    import api.live as live_mod
    monkeypatch.setattr(live_mod, "_capture", FakeCap)
    monkeypatch.setattr(live_mod, "camera_names", lambda: ["Integrated Webcam", "WebCamera"])
    cams = live_mod.list_cameras()
    assert [(c["index"], c["name"], c["width"], c["height"]) for c in cams] == \
        [(0, "Integrated Webcam", 1280, 720), (1, "WebCamera", 1920, 1080)]
    # la que usa el vivo no se reabre; con otra cantidad de nombres, "Cámara n"
    monkeypatch.setattr(live_mod, "camera_names", lambda: ["solo una"])
    cams = live_mod.list_cameras(in_use={"index": 1, "width": 1920, "height": 1080})
    assert cams[1] == {"index": 1, "width": 1920, "height": 1080, "in_use": True, "name": "Cámara 1"}


def test_webcam_con_indice_y_1920x1080(monkeypatch, caplog):
    """La cámara se abre con el índice de la config y se le fija 1920×1080; si da otra, se avisa."""
    import logging

    import cv2 as cv
    import api.live as live_mod

    abiertas = []

    class Cap:
        def __init__(self, index, api=None):
            self.index, self.props = index, {}
            abiertas.append(self)

        def isOpened(self):  # noqa: N802
            return True

        def set(self, prop, value):
            self.props[prop] = value

        def read(self):
            time.sleep(0.01)
            return True, np.zeros((720, 1280, 3), np.uint8)       # esta cámara no llega a 1080p

        def release(self):
            pass

    monkeypatch.setattr(live_mod.cv2, "VideoCapture", Cap)
    cfg = {**live_mod.DEFAULTS, "source": "webcam", "webcam": 1}
    assert (cfg["width"], cfg["height"]) == (1920, 1080)
    with caplog.at_level(logging.WARNING, logger="aindustrial.live"):
        src = live_mod.open_source(cfg)
        time.sleep(0.1)
        frame, key = src.read()
        src.close()
    cap = abiertas[0]
    assert cap.index == 1 and key is None and frame.shape == (720, 1280, 3)
    assert cap.props[cv.CAP_PROP_FRAME_WIDTH] == 1920 and cap.props[cv.CAP_PROP_FRAME_HEIGHT] == 1080
    assert "da 1280x720 y no 1920x1080" in caplog.text
    with pytest.raises(ValueError):
        live_mod.Live.validate({"width": 0})
