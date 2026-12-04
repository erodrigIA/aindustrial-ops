"""API de inspección: la única puerta a los modelos (la app QEdge es un cliente HTTP).

Arranque:  uvicorn api.main:app --port 8000
Variables: QEDGE_PRODUCT (default "screws"), NODE_ID (default "pc-01"), API_URL, MQTT_HOST, MQTT_PORT,
           MQTT_PREFIX, HEARTBEAT_S, DATA_DIR (ver api/config.py).

Los modelos se cargan una sola vez con Inspector.from_recipe. Si faltan, la API arranca igual
(/health dice "degraded" y /predict responde 503). Fail-safe: si la inferencia falla, 500 con status NOK.
Cada pieza se guarda en data/node.db (sesión, lote, imagen) y se publica por MQTT; si el broker no
está, la API sigue andando y las piezas quedan 'pendiente'.
"""
from __future__ import annotations

import base64
import logging
import threading
import time
from contextlib import asynccontextmanager
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Literal

import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from api import config
from api.mqtt import MqttLink
from api.store import Store, now_iso
from app.recipes import list_recipes, models_present

log = logging.getLogger("aindustrial.api")

API_VERSION = "0.2.0"
JPEG_QUALITY = 88        # imagen de la respuesta de /predict
PIECE_JPEG_QUALITY = 80  # imagen guardada en data/pieces/
# Textos de la franja de la imagen; cv2 no dibuja acentos, así que van sin acentos.
STATUS_TEXT = {"es": {"OK": "OK", "NOK": "NOK", "EMPTY": "VACIO"},
               "en": {"OK": "OK", "NOK": "NOK", "EMPTY": "EMPTY"}}
Source = Literal["explorer", "replay", "webcam"]


class State:
    """Lo que la API tiene cargado. Un solo Inspector a la vez, protegido por un lock."""

    def __init__(self):
        self.cfg = config.load()
        self.recipes: dict[str, dict] = {}
        self.product: str | None = None
        self.inspector = None
        self.error: str | None = None
        self.lock = threading.Lock()
        self.store: Store | None = None
        self.mqtt: MqttLink | None = None
        self.lot: str | None = None
        self.lot_origin: str | None = None
        self.session_id: str | None = None   # sesión abierta, si hay
        self.session_lock = threading.RLock()
        self.started = time.monotonic()


state = State()


def node_id() -> str:
    return state.cfg.node_id


def _lib_version(name: str) -> str | None:
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def _load_inspector(recipe: dict):
    from app.pipeline import Inspector  # import tardío: importa torch, ultralytics y anomalib
    return Inspector.from_recipe(recipe)


def make_mqtt(cfg: config.Config, store: Store, status_fn) -> MqttLink:
    return MqttLink(cfg, store, status_fn)


def activate(product_id: str) -> None:
    """Carga los modelos del producto y lo deja activo. Lanza KeyError / FileNotFoundError."""
    recipe = state.recipes[product_id]
    if not models_present(recipe):
        raise FileNotFoundError(f"faltan los modelos del producto '{product_id}'")
    inspector = _load_inspector(recipe)
    with state.lock:
        state.product, state.inspector, state.error = product_id, inspector, None


# ---------- lote y sesiones ----------
def _lot_prefix(product_id: str) -> str:
    return state.recipes[product_id].get("lot_prefix") or product_id[:3].upper()


def new_auto_lot(product_id: str) -> None:
    lot = state.store.next_auto_lot(_lot_prefix(product_id), product_id)
    state.store.record_lot(lot, product_id, "auto")
    state.lot, state.lot_origin = lot, "auto"


def resume_lot(product_id: str) -> None:
    """Al arrancar: retoma el último lote de hoy de este producto; si no hay, uno auto nuevo."""
    last = state.store.last_lot_today(product_id)
    if last:
        state.lot, state.lot_origin = last["lot"], last["origin"]
    else:
        new_auto_lot(product_id)


def close_session() -> dict | None:
    with state.session_lock:
        sid, state.session_id = state.session_id, None
        if sid is None:
            return None
        state.store.close_session(sid)
        return state.store.session(sid)


def open_session(source: str) -> dict:
    with state.session_lock:
        close_session()
        s = state.store.open_session(node_id(), state.product, state.lot, source)
        state.session_id = s["id"]
        return s


def ensure_session(source: str) -> str:
    """La sesión abierta si coincide producto, lote y fuente; si no, cierra y abre otra."""
    with state.session_lock:
        cur = state.store.session(state.session_id) if state.session_id else None
        if cur and (cur["product"], cur["lot"], cur["source"]) == (state.product, state.lot, source):
            return cur["id"]
        return open_session(source)["id"]


def node_status() -> dict:
    """Lo que va en el latido MQTT (además de node_id, status y ts)."""
    insp = state.inspector
    return {"api_url": state.cfg.api_url, "product": state.product, "lot": state.lot,
            "session_id": state.session_id, "pieces_today": state.store.pieces_today(node_id()),
            "model": insp.version if insp is not None else None,
            "uptime_s": int(time.monotonic() - state.started)}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    state.cfg = cfg = config.load()
    state.started = time.monotonic()
    state.store = Store(cfg.data_dir)
    state.store.close_open_sessions()
    state.session_id = None
    state.recipes = list_recipes()
    state.product, state.inspector, state.error = None, None, None
    state.lot = state.lot_origin = None
    pid = cfg.product
    if pid not in state.recipes:
        state.error = f"el producto '{pid}' no tiene receta en recipes/"
    else:
        state.product = pid  # queda elegido aunque no carguen los modelos, para que /health lo informe
        resume_lot(pid)
        try:
            await run_in_threadpool(activate, pid)
        except Exception as e:  # noqa: BLE001  la API arranca igual, en modo degradado
            state.error = str(e)
    if state.error:
        log.warning("API en modo degradado: %s", state.error)
    state.mqtt = make_mqtt(cfg, state.store, node_status)
    state.mqtt.start()
    try:
        yield
    finally:
        await run_in_threadpool(state.mqtt.stop)  # "offline" retained y desconexión limpia
        close_session()
        state.store.close()


app = FastAPI(title="aindustrial-ops · inspección", version=API_VERSION, lifespan=lifespan)


def _product_summary(r: dict) -> dict:
    return {"id": r["id"], "name": r["name"], "part_name": r["part_name"],
            "icon": r.get("icon"), "version": r.get("version", 1)}


def _mqtt_counts() -> dict:
    if state.mqtt is not None:
        return state.mqtt.counts()
    return {"connected": False, **state.store.mqtt_counts()}


@app.get("/health")
def health():
    insp = state.inspector
    return {
        "status": "ok" if insp is not None else "degraded",
        "node_id": node_id(),
        "product": state.product,
        "lot": state.lot,
        "session_id": state.session_id,
        "models_loaded": insp is not None,
        "backend": insp.backend if insp is not None else None,
        "backends": getattr(insp, "backends", None) if insp is not None else None,
        "load": {"seconds": getattr(insp, "load_s", None), "warnings": getattr(insp, "notes", [])}
        if insp is not None else None,
        "error": state.error,
        "mqtt": _mqtt_counts(),
        "versions": {
            "api": API_VERSION,
            "model": insp.version if insp is not None else None,
            "torch": _lib_version("torch"),
            "ultralytics": _lib_version("ultralytics"),
            "anomalib": _lib_version("anomalib"),
            "openvino": _lib_version("openvino"),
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
    previous = state.product
    try:
        await run_in_threadpool(activate, body.id)
    except Exception as e:  # noqa: BLE001  el producto anterior sigue activo
        return JSONResponse(status_code=500, content={"error": f"no se pudieron cargar los modelos: {e}"})
    if body.id != previous:  # producto nuevo: lote auto nuevo y la sesión se cierra
        with state.session_lock:
            close_session()
            new_auto_lot(body.id)
    return product()


# ---------- lote ----------
class LotIn(BaseModel):
    lot: str | None = None
    origin: Literal["manual", "auto"] = "manual"


def _lot_out() -> dict:
    return {"lot": state.lot, "origin": state.lot_origin, "product": state.product}


@app.get("/lot")
def get_lot():
    return _lot_out()


@app.put("/lot")
def set_lot(body: LotIn):
    if state.product is None:
        raise HTTPException(409, "no hay producto activo")
    lot = (body.lot or "").strip()
    if body.origin == "manual" and not lot:
        raise HTTPException(422, "falta el lote")
    with state.session_lock:
        before = state.lot
        if body.origin == "auto":
            new_auto_lot(state.product)
        else:
            state.store.record_lot(lot, state.product, "manual")
            state.lot, state.lot_origin = lot, "manual"
        if state.lot != before:
            close_session()
    return _lot_out()


# ---------- sesiones ----------
class SessionStartIn(BaseModel):
    source: Source = "explorer"


@app.post("/sessions/start")
def sessions_start(body: SessionStartIn):
    if state.product is None:
        raise HTTPException(409, "no hay producto activo")
    return open_session(body.source)


@app.post("/sessions/stop")
def sessions_stop():
    return {"session": close_session()}


@app.get("/sessions")
def sessions(since: str | None = None, lot: str | None = None, only_nok: bool = False):
    try:
        return state.store.list_sessions(since=since, lot=lot, only_nok=only_nok)
    except ValueError as e:
        raise HTTPException(400, f"fecha inválida en since: {e}") from e


@app.get("/sessions/{session_id}/pieces")
def session_pieces(session_id: str):
    if state.store.session(session_id) is None:
        raise HTTPException(404, f"no existe la sesión '{session_id}'")
    return state.store.session_pieces(session_id)


@app.get("/pieces/{piece_ref}/image")
def piece_image(piece_ref: int):
    path = state.store.image_file(piece_ref)
    if path is None or not path.exists():
        raise HTTPException(404, "no hay imagen para esa pieza")
    return FileResponse(path, media_type="image/jpeg")


# ---------- inspección ----------
def _run_inspection(img: np.ndarray, labels: dict):
    with state.lock:
        return state.inspector.inspect(img, draw=True, labels=labels)


def _record(event: dict, jpg: bytes | None, source: str) -> tuple[dict, int | None, str]:
    """Sesión + SQLite + MQTT. Devuelve (evento, id de la pieza, mqtt_status). Nunca lanza."""
    try:
        sid = ensure_session(source)
        event = {**event, "lot": state.lot, "session_id": sid, "source": source}
        pid = state.store.add_piece(sid, event, jpg)
        state.mqtt.publish_piece(pid, event)
        return event, pid, state.store.piece(pid)["mqtt_status"]
    except Exception:  # noqa: BLE001  el resultado de la inspección se devuelve igual
        log.exception("no se pudo registrar la pieza %s", event.get("piece_id"))
        return {**event, "lot": state.lot, "session_id": state.session_id, "source": source}, None, "error"


def inspect_and_record(img: np.ndarray, piece_id: str | None, source: str,
                       lang: str = "es") -> tuple[int, dict]:
    """Pipeline completo + sesión + SQLite + outbox MQTT. Lo usan /predict, /trigger y el modo auto.

    Devuelve (código HTTP, cuerpo). Fail-safe: si la inferencia falla, 500 con status NOK (nunca OK).
    """
    recipe = state.recipes[state.product]
    labels = {**STATUS_TEXT[lang], "parts": recipe["part_name"][lang]}
    ts = now_iso()
    try:
        result, annotated = _run_inspection(img, labels)
        ok, jpg = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        ok80, jpg80 = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, PIECE_JPEG_QUALITY])
        if not (ok and ok80):
            raise RuntimeError("no se pudo codificar la imagen anotada")
    except Exception as e:  # noqa: BLE001  fail-safe: nunca OK por defecto
        log.exception("falló la inferencia de %s", piece_id)
        event = {"status": "NOK", "error": str(e), "piece_id": piece_id, "node_id": node_id(), "ts": ts}
        event, pid, mqtt_status = _record(event, None, source)
        return 500, {**event, "record_id": pid, "mqtt_status": mqtt_status}

    event = {**result, "piece_id": piece_id, "node_id": node_id(), "ts": ts}
    event, pid, mqtt_status = _record(event, jpg80.tobytes(), source)
    return 200, {**event, "record_id": pid, "mqtt_status": mqtt_status,
                 "image_b64": base64.b64encode(jpg.tobytes()).decode("ascii")}


@app.post("/predict")
async def predict(file: UploadFile = File(...), lang: Literal["es", "en"] = Query("es"),
                  source: Source = Query("explorer")):
    if state.inspector is None:
        raise HTTPException(503, f"no hay modelos cargados: {state.error}")

    data = await file.read()
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
    if img is None:
        raise HTTPException(400, "no se pudo leer la imagen")

    piece_id = Path(file.filename).stem if file.filename else None
    code, body = await run_in_threadpool(inspect_and_record, img, piece_id, source, lang)
    return body if code == 200 else JSONResponse(status_code=code, content=body)
