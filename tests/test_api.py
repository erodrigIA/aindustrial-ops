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
