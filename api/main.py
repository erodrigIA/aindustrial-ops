"""API de inspección: la única puerta a los modelos (la app QEdge es un cliente HTTP).

Arranque:  uvicorn api.main:app --port 8000
Variables: QEDGE_PRODUCT (producto activo, default "screws"), NODE_ID (default "pc-01").

Los modelos se cargan una sola vez con Inspector.from_recipe. Si faltan, la API arranca igual
(/health dice "degraded" y /predict responde 503). Fail-safe: si la inferencia falla, 500 con status NOK.
"""
from __future__ import annotations

import base64
import logging
import os
import threading
from contextlib import asynccontextmanager
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Literal

import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.recipes import list_recipes, models_present

log = logging.getLogger("aindustrial.api")

API_VERSION = "0.1.0"
JPEG_QUALITY = 88
# Textos de la franja de la imagen; cv2 no dibuja acentos, así que van sin acentos.
STATUS_TEXT = {"es": {"OK": "OK", "NOK": "NOK", "EMPTY": "VACIO"},
               "en": {"OK": "OK", "NOK": "NOK", "EMPTY": "EMPTY"}}


class State:
    """Lo que la API tiene cargado. Un solo Inspector a la vez, protegido por un lock."""

    def __init__(self):
        self.recipes: dict[str, dict] = {}
        self.product: str | None = None
        self.inspector = None
        self.error: str | None = None
        self.lock = threading.Lock()


state = State()


def node_id() -> str:
    return os.environ.get("NODE_ID", "pc-01")


def _lib_version(name: str) -> str | None:
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def _load_inspector(recipe: dict):
    from app.pipeline import Inspector  # import tardío: importa torch, ultralytics y anomalib
    return Inspector.from_recipe(recipe)


def activate(product_id: str) -> None:
    """Carga los modelos del producto y lo deja activo. Lanza KeyError / FileNotFoundError."""
    recipe = state.recipes[product_id]
    if not models_present(recipe):
        raise FileNotFoundError(f"faltan los modelos del producto '{product_id}'")
    inspector = _load_inspector(recipe)
    with state.lock:
        state.product, state.inspector, state.error = product_id, inspector, None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    state.recipes = list_recipes()
    state.product, state.inspector, state.error = None, None, None
    pid = os.environ.get("QEDGE_PRODUCT", "screws")
    if pid not in state.recipes:
        state.error = f"el producto '{pid}' no tiene receta en recipes/"
    else:
        state.product = pid  # queda elegido aunque no carguen los modelos, para que /health lo informe
        try:
            await run_in_threadpool(activate, pid)
        except Exception as e:  # noqa: BLE001  la API arranca igual, en modo degradado
            state.error = str(e)
    if state.error:
        log.warning("API en modo degradado: %s", state.error)
    yield


app = FastAPI(title="aindustrial-ops · inspección", version=API_VERSION, lifespan=lifespan)


def _product_summary(r: dict) -> dict:
    return {"id": r["id"], "name": r["name"], "part_name": r["part_name"],
            "icon": r.get("icon"), "version": r.get("version", 1)}


@app.get("/health")
def health():
    insp = state.inspector
    return {
        "status": "ok" if insp is not None else "degraded",
        "node_id": node_id(),
        "product": state.product,
        "models_loaded": insp is not None,
        "error": state.error,
        "versions": {
            "api": API_VERSION,
            "model": insp.version if insp is not None else None,
            "torch": _lib_version("torch"),
            "ultralytics": _lib_version("ultralytics"),
            "anomalib": _lib_version("anomalib"),
        },
    }


@app.get("/products")
def products():
    return [_product_summary(r) for r in state.recipes.values()]


@app.get("/product")
def product():
    if state.product is None:
        raise HTTPException(404, "no hay producto activo")
    r = state.recipes[state.product]
    return {**_product_summary(r), "threshold": r["anomaly"]["threshold"]}


class ProductIn(BaseModel):
    id: str


@app.put("/product")
async def set_product(body: ProductIn):
    if body.id not in state.recipes:
        raise HTTPException(404, f"no existe el producto '{body.id}'")
    if not models_present(state.recipes[body.id]):
        raise HTTPException(409, f"faltan los modelos del producto '{body.id}'")
    try:
        await run_in_threadpool(activate, body.id)
    except Exception as e:  # noqa: BLE001  el producto anterior sigue activo
        return JSONResponse(status_code=500, content={"error": f"no se pudieron cargar los modelos: {e}"})
    return product()


def _run_inspection(img: np.ndarray, labels: dict):
    with state.lock:
        return state.inspector.inspect(img, draw=True, labels=labels)


@app.post("/predict")
async def predict(file: UploadFile = File(...), lang: Literal["es", "en"] = Query("es")):
    if state.inspector is None:
        raise HTTPException(503, f"no hay modelos cargados: {state.error}")

    data = await file.read()
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
    if img is None:
        raise HTTPException(400, "no se pudo leer la imagen")

    recipe = state.recipes[state.product]
    labels = {**STATUS_TEXT[lang], "parts": recipe["part_name"][lang]}
    piece_id = Path(file.filename).stem if file.filename else None
    ts = datetime.now().astimezone().isoformat(timespec="milliseconds")
    try:
        result, annotated = await run_in_threadpool(_run_inspection, img, labels)
        ok, jpg = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        if not ok:
            raise RuntimeError("no se pudo codificar la imagen anotada")
    except Exception as e:  # noqa: BLE001  fail-safe: nunca OK por defecto
        log.exception("falló la inferencia de %s", piece_id)
        return JSONResponse(status_code=500, content={
            "status": "NOK", "error": str(e), "piece_id": piece_id, "node_id": node_id(), "ts": ts})

    return {**result, "piece_id": piece_id, "node_id": node_id(), "ts": ts,
            "image_b64": base64.b64encode(jpg.tobytes()).decode("ascii")}
