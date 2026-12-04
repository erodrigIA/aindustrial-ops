"""Tests de la API. Los que necesitan modelos se saltan si no están en models/."""
import base64

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

import api.main as api_main
from app.recipes import list_recipes, models_present

hay_modelos = models_present(list_recipes()["screws"])


@pytest.fixture
def client_sin_modelos(monkeypatch):
    """API arrancada como si faltaran los modelos (no carga nada)."""
    monkeypatch.setattr(api_main, "models_present", lambda recipe: False)
    with TestClient(api_main.app) as c:
        yield c


@pytest.fixture(scope="module")
def client():
    with TestClient(api_main.app) as c:
        yield c


def _jpg(img):
    return cv2.imencode(".jpg", img)[1].tobytes()


def test_health_y_products_sin_modelos(client_sin_modelos):
    h = client_sin_modelos.get("/health")
    assert h.status_code == 200
    body = h.json()
    assert body["status"] == "degraded" and body["models_loaded"] is False
    assert body["node_id"] and body["product"] == "screws"

    p = client_sin_modelos.get("/products")
    assert p.status_code == 200
    screws = next(x for x in p.json() if x["id"] == "screws")
    assert screws["name"]["es"] and screws["name"]["en"]


def test_predict_sin_modelos_da_503(client_sin_modelos):
    gris = np.full((720, 1280, 3), 200, np.uint8)
    r = client_sin_modelos.post("/predict", files={"file": ("gris.jpg", _jpg(gris), "image/jpeg")})
    assert r.status_code == 503


def test_put_product_inexistente_da_404(client_sin_modelos):
    assert client_sin_modelos.put("/product", json={"id": "nada"}).status_code == 404


@pytest.mark.skipif(not hay_modelos, reason="faltan los modelos en models/screws/")
def test_predict_imagen_gris_es_empty(client):
    assert client.get("/health").json()["status"] == "ok"
    gris = np.full((720, 1280, 3), 200, np.uint8)
    r = client.post("/predict?lang=en", files={"file": ("pieza_001.jpg", _jpg(gris), "image/jpeg")})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "EMPTY" and body["n_screws"] == 0
    assert body["piece_id"] == "pieza_001" and body["node_id"] and body["ts"]
    img = cv2.imdecode(np.frombuffer(base64.b64decode(body["image_b64"]), np.uint8), cv2.IMREAD_COLOR)
    assert img.shape == (720, 1280, 3)


@pytest.mark.skipif(not hay_modelos, reason="faltan los modelos en models/screws/")
def test_predict_archivo_que_no_es_imagen_da_400(client):
    r = client.post("/predict", files={"file": ("nota.txt", b"no soy una imagen", "text/plain")})
    assert r.status_code == 400


# ---------- F3: lote, sesiones, piezas y MQTT (Inspector falso, SQLite temporal, MQTT falso) ----------
from datetime import date  # noqa: E402

from fakes import FakeInspector, OkCode  # noqa: E402


@pytest.fixture
def nodo(monkeypatch, tmp_path):
    """API con un Inspector falso, data/ en tmp_path y MQTT falso (conectado)."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(api_main, "models_present", lambda recipe: True)
    monkeypatch.setattr(api_main, "_load_inspector", lambda recipe: FakeInspector())
    with TestClient(api_main.app) as c:
        link = api_main.state.mqtt
        link._on_connect(link.client, None, {}, OkCode())
        yield c, link.client, tmp_path


def _predict(c, name="pieza_001.jpg", source=None):
    q = f"?source={source}" if source else ""
    gris = np.full((60, 80, 3), 200, np.uint8)
    return c.post(f"/predict{q}", files={"file": (name, _jpg(gris), "image/jpeg")})


def test_lote_auto_al_arrancar_y_manual(nodo):
    c, _, _ = nodo
    hoy = f"SCR-{date.today():%y%m%d}"
    assert c.get("/lot").json() == {"lot": f"{hoy}-01", "origin": "auto", "product": "screws"}
    assert c.put("/lot", json={"lot": "L-777", "origin": "manual"}).json()["lot"] == "L-777"
    assert c.put("/lot", json={"origin": "auto"}).json() == {"lot": f"{hoy}-02", "origin": "auto",
                                                             "product": "screws"}
    assert c.put("/lot", json={"origin": "manual"}).status_code == 422
    assert c.put("/lot", json={"lot": "X", "origin": "external"}).status_code == 422
    h = c.get("/health").json()
    assert h["lot"] == f"{hoy}-02" and h["backend"] == "torch"     # F4
    # F4b: backend real de cada modelo en /health, en versions.model y en el latido MQTT (model)
    assert h["backends"] == {"yolo": "torch", "patchcore": "torch"} == h["versions"]["model"]["backends"]
    assert h["load"]["seconds"] is not None and h["load"]["warnings"] == []
    assert api_main.node_status()["model"]["backends"] == h["backends"]


def test_predict_abre_una_sesion_y_publica(nodo):
    c, client, tmp = nodo
    r1, r2 = _predict(c, "a.jpg"), _predict(c, "b.jpg")
    assert r1.status_code == 200 and r2.status_code == 200
    b = r1.json()
    assert b["session_id"] == "S-0001" == r2.json()["session_id"]
    assert b["lot"].startswith("SCR-") and b["source"] == "explorer"
    assert b["mqtt_status"] == "pendiente" and b["image_b64"]
    assert (tmp / "pieces" / "S-0001" / "a.jpg").exists()

    eventos = client.on("planta/linea1/inspeccion")
    assert len(eventos) == 2
    ev = eventos[0]
    assert ev["qos"] == 1 and not ev["retain"] and "image_b64" not in ev["payload"]
    assert b["backend"] == "torch" == ev["payload"]["backend"]      # F4: el backend usado viaja en los dos
    assert b["model"]["backends"] == ev["payload"]["model"]["backends"] == {"yolo": "torch", "patchcore": "torch"}
    assert {ev["payload"][k] for k in ("node_id", "lot", "session_id", "source")} == \
        {"pc-01", b["lot"], "S-0001", "explorer"}
    api_main.state.mqtt._on_publish(client, None, ev["mid"])  # PUBACK simulado
    piezas = c.get("/sessions/S-0001/pieces").json()
    assert [p["mqtt_status"] for p in piezas] == ["enviado", "pendiente"]
    h = c.get("/health").json()
    assert h["mqtt"] == {"connected": True, "pending": 1, "error": 0} and h["session_id"] == "S-0001"

    img = c.get(f"/pieces/{piezas[0]['id']}/image")
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    assert c.get("/pieces/999/image").status_code == 404
    assert c.get("/sessions/S-9999/pieces").status_code == 404


def test_sesion_nueva_si_cambia_lote_o_fuente(nodo):
    c, _, _ = nodo
    assert _predict(c).json()["session_id"] == "S-0001"
    assert _predict(c, source="replay").json()["session_id"] == "S-0002"       # otra fuente
    c.put("/lot", json={"lot": "L-9", "origin": "manual"})
    assert _predict(c, source="replay").json()["session_id"] == "S-0003"       # otro lote
    assert _predict(c, source="replay").json()["session_id"] == "S-0003"       # igual: misma sesión
    assert _predict(c, source="camara").status_code == 422
    ses = c.get("/sessions").json()
    assert [s["id"] for s in ses] == ["S-0003", "S-0002", "S-0001"]
    assert ses[0]["ended_at"] is None and ses[1]["ended_at"] and ses[2]["ended_at"]
    assert ses[0]["pieces"] == 2 and ses[0]["lot"] == "L-9"
    assert [s["id"] for s in c.get("/sessions?lot=L-9").json()] == ["S-0003"]
    assert c.get("/sessions?only_nok=true").json() == []
    assert c.get("/sessions?since=ayer").status_code == 400


def test_sessions_start_y_stop(nodo):
    c, _, _ = nodo
    s = c.post("/sessions/start", json={"source": "webcam"}).json()
    assert s["id"] == "S-0001" and s["source"] == "webcam"
    assert _predict(c, source="webcam").json()["session_id"] == "S-0001"
    stopped = c.post("/sessions/stop").json()["session"]
    assert stopped["id"] == "S-0001" and stopped["ended_at"] and stopped["pieces"] == 1
    assert c.post("/sessions/stop").json() == {"session": None}
    assert _predict(c, source="webcam").json()["session_id"] == "S-0002"     # se abre sola de nuevo


def test_apagar_publica_offline(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(api_main, "models_present", lambda recipe: False)
    with TestClient(api_main.app):
        link = api_main.state.mqtt
        link._on_connect(link.client, None, {}, OkCode())
    estado = link.client.on("planta/linea1/nodos/pc-01/estado")
    assert estado[0]["payload"]["status"] == "online" and estado[-1]["payload"]["status"] == "offline"
    assert link.client.will["payload"]["status"] == "offline" and link.client.disconnected


def test_falla_de_inferencia_se_registra_como_nok(nodo, monkeypatch):
    c, client, _ = nodo

    def explota(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(api_main.state.inspector, "inspect", explota)
    r = _predict(c, "rota.jpg")
    assert r.status_code == 500
    b = r.json()
    assert b["status"] == "NOK" and b["error"] == "boom" and b["session_id"] == "S-0001"
    assert b["mqtt_status"] == "pendiente"
    ev = client.on("planta/linea1/inspeccion")[-1]["payload"]
    assert ev["status"] == "NOK" and ev["error"] == "boom"
    assert c.get("/sessions").json()[0]["nok"] == 1
