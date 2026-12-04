"""Inspección en vivo (F5): fuente de imagen, loop de video para /stream (MJPEG) y modos manual / auto.

Dos hilos, para que el video no se frene si PatchCore tarda:
  - video: lee la fuente a `fps`, dibuja encima las cajas de la última inspección y deja listo el JPEG de /stream;
  - auto: en modo auto, cada `auto_s` s inspecciona el frame actual.
La inspección (POST /trigger o auto) usa el mismo camino que /predict (sesión, SQLite, outbox MQTT) y corre en
el hilo de quien la pide, nunca en el de video. Una sola a la vez: si hay una en curso, /trigger da 409 y el modo
auto saltea ese turno (no se apilan).
"""
from __future__ import annotations

import logging
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

log = logging.getLogger("aindustrial.live")

ROOT = Path(__file__).resolve().parents[1]
IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp"}
STREAM_WIDTH = 960            # el stream va achicado; la inspección usa el frame entero
OVERLAY_S = 3.0               # webcam: cuánto quedan dibujadas las cajas de la última inspección
GREEN, RED, GRAY, WHITE = (0, 170, 0), (0, 0, 230), (90, 90, 90), (255, 255, 255)

DEFAULTS = {"source": "replay",           # replay | webcam
            "replay_dir": "data/raw/ronda2",
            "replay_s": 3.0,               # replay: segundos por foto
            "webcam": 0,                   # índice de la cámara
            "width": 1920,                 # resolución que se fija al abrir la cámara (= fotos de entrenamiento)
            "height": 1080,
            "mode": "manual",              # manual (POST /trigger) | auto (cada auto_s)
            "auto_s": 5.0,
            "fps": 5.0}                    # frames por segundo del stream
MODES, SOURCES = ("manual", "auto"), ("replay", "webcam")


class ReplaySource:
    """Las fotos de una carpeta en loop: una cada `period_s` s. La clave del frame es el nombre de la foto."""

    kind = "replay"

    def __init__(self, folder, period_s: float, clock: Callable[[], float] = time.monotonic):
        folder = Path(folder) if Path(folder).is_absolute() else ROOT / folder
        self.files = sorted(p for p in folder.glob("*") if p.suffix.lower() in IMG_EXT) if folder.is_dir() else []
        if not self.files:
            raise FileNotFoundError(f"no hay fotos en {folder}")
        self.period_s, self.clock, self.t0 = max(0.05, float(period_s)), clock, clock()
        self._cached: tuple[Path | None, np.ndarray | None] = (None, None)

    def read(self) -> tuple[np.ndarray | None, str | None]:
        f = self.files[int((self.clock() - self.t0) // self.period_s) % len(self.files)]
        if self._cached[0] != f:
            self._cached = (f, cv2.imread(str(f)))
        return self._cached[1], f.stem

    def close(self):
        pass


CAM_SIZE = (1920, 1080)      # resolución por defecto al abrir la cámara: la de las fotos de entrenamiento
MAX_CAMERAS = 4


def _capture(index: int, size: tuple[int, int] = CAM_SIZE):
    api = cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY   # en Windows abre más rápido
    cap = cv2.VideoCapture(int(index), api)
    if cap.isOpened():
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))   # 1080p sin comprimir no entra en USB 2
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)                               # siempre el cuadro más nuevo
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, int(size[0]))
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(size[1]))
    return cap


class WebcamSource:
    """Una cámara por índice, abierta en la resolución fijada (por defecto 1920×1080, la del entrenamiento).
    Si la cámara no la da, sigue con la que dé y lo avisa en el log y en GET /live (`resolution`).
    Cada frame es nuevo: no tiene clave.

    Un hilo lee la cámara de corrido y guarda el último cuadro: si se lee más lento de lo que la cámara
    manda (el video va a `fps`), DirectShow entrega cuadros cortados (rayas de colores).
    """

    kind = "webcam"

    def __init__(self, index: int, size: tuple[int, int] = CAM_SIZE):
        self.index, self.size = int(index), (int(size[0]), int(size[1]))
        self.cap = _capture(self.index, self.size)
        if not self.cap.isOpened():
            raise RuntimeError(f"no se pudo abrir la cámara {self.index}")
        self._frame: np.ndarray | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._reader, name=f"cam-{self.index}", daemon=True)
        self._thread.start()

    def _reader(self):
        while not self._stop.is_set():
            ok, frame = self.cap.read()
            if ok:
                if self._frame is None and (frame.shape[1], frame.shape[0]) != self.size:
                    log.warning("cámara %d: da %dx%d y no %dx%d (las fotos de entrenamiento son 1920x1080)",
                                self.index, frame.shape[1], frame.shape[0], *self.size)
                with self._lock:
                    self._frame = frame
            else:
                self._stop.wait(0.05)

    def read(self) -> tuple[np.ndarray | None, str | None]:
        with self._lock:
            return self._frame, None

    def close(self):
        self._stop.set()
        self._thread.join(timeout=3)
        self.cap.release()


def camera_names() -> list[str]:
    """Nombres de las cámaras que ve Windows, en el orden en que suelen quedar los índices de OpenCV."""
    if os.name != "nt":
        return []
    import subprocess
    cmd = ("Get-CimInstance Win32_PnPEntity | Where-Object { $_.PNPClass -in 'Camera','Image' -and "
           "$_.Status -eq 'OK' } | ForEach-Object { $_.Name }")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True,
                             timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return [line.strip() for line in out.stdout.splitlines() if line.strip()]
    except (OSError, subprocess.SubprocessError):
        return []


def list_cameras(in_use: dict | None = None, max_index: int = MAX_CAMERAS) -> list[dict]:
    """[{index, name, width, height, in_use}] de las cámaras que abren. La que usa el vivo no se reabre:
    se informa con la resolución que está dando (in_use)."""
    names = camera_names()
    out = []
    for i in range(max_index):
        if in_use and in_use.get("index") == i:
            out.append({"index": i, "width": in_use.get("width"), "height": in_use.get("height"), "in_use": True})
            continue
        cap = _capture(i)
        try:
            if not cap.isOpened():
                continue
            ok, frame = cap.read()
            h, w = frame.shape[:2] if ok else (int(cap.get(4)), int(cap.get(3)))
            out.append({"index": i, "width": int(w), "height": int(h), "in_use": False})
        finally:
            cap.release()
    for cam in out:   # mismo número de nombres que de cámaras: se asignan en orden; si no, "Cámara n"
        cam["name"] = names[cam["index"]] if len(names) == len(out) and cam["index"] < len(names)             else f"Cámara {cam['index']}"
    return out


def open_source(cfg: dict):
    if cfg["source"] == "webcam":
        return WebcamSource(cfg["webcam"], (cfg["width"], cfg["height"]))
    return ReplaySource(cfg["replay_dir"], cfg["replay_s"])


class Live:
    """Estado del vivo. inspect_fn(img, piece_id, source) -> (código, cuerpo) es el camino de /predict."""

    def __init__(self, inspect_fn: Callable, ready_fn: Callable[[], bool], source_factory=open_source):
        self.inspect_fn, self.ready_fn, self.source_factory = inspect_fn, ready_fn, source_factory
        self.cfg = dict(DEFAULTS)
        self.src = None
        self.error: str | None = None
        self.frames = 0                     # frames leídos desde que arrancó (el test mira que siga subiendo)
        self.frame: np.ndarray | None = None
        self.frame_key: str | None = None
        self.jpeg: bytes | None = None
        self.last: dict | None = None       # última inspección (sin imagen) + cajas para dibujar
        self.session_id: str | None = None
        self._frame_lock = threading.Lock()
        self._busy = threading.Lock()       # una inspección a la vez
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

    # ---------- configuración y arranque ----------
    @staticmethod
    def validate(changes: dict) -> dict:
        out = {}
        for k, v in changes.items():
            if v is None:
                continue
            if k not in DEFAULTS:
                raise ValueError(f"clave desconocida: {k}")
            if k == "source" and v not in SOURCES:
                raise ValueError(f"source tiene que ser {' | '.join(SOURCES)}")
            if k == "mode" and v not in MODES:
                raise ValueError(f"mode tiene que ser {' | '.join(MODES)}")
            if k in ("replay_s", "auto_s", "fps"):
                v = float(v)
                if v <= 0:
                    raise ValueError(f"{k} tiene que ser mayor que 0")
            if k in ("webcam", "width", "height"):
                v = int(v)
                if v < 0 or (k != "webcam" and v == 0):
                    raise ValueError(f"{k} inválido: {v}")
            out[k] = v
        return out

    def configure(self, changes: dict, restart: bool = True) -> None:
        """Aplica cambios (validados). Si el vivo corría, o restart=True, lo (re)arranca con la fuente nueva."""
        changes = self.validate(changes)
        was_running = self.running
        if was_running:
            self.stop()
        self.cfg.update(changes)
        if restart or was_running:
            self.start()

    @property
    def running(self) -> bool:
        return any(t.is_alive() for t in self._threads)

    def start(self) -> None:
        if self.running:
            return
        self.src = self.source_factory(self.cfg)      # puede lanzar: carpeta vacía, webcam que no abre
        self.error, self.frames, self.frame, self.frame_key, self.jpeg = None, 0, None, None, None
        self._stop.clear()
        self._threads = [threading.Thread(target=self._video_loop, name="live-video", daemon=True),
                         threading.Thread(target=self._auto_loop, name="live-auto", daemon=True)]
        for t in self._threads:
            t.start()
        log.info("vivo: %s en modo %s", self.src.kind, self.cfg["mode"])

    def stop(self) -> None:
        self._stop.set()
        for t in self._threads:
            t.join(timeout=5)
        self._threads = []
        if self.src is not None:
            self.src.close()
            self.src = None

    def wait_frame(self, timeout: float = 3.0) -> bool:
        t_end = time.monotonic() + timeout
        while self.jpeg is None and time.monotonic() < t_end:
            time.sleep(0.02)
        return self.jpeg is not None

    def camera_in_use(self) -> dict | None:
        """La cámara que está usando el vivo, con la resolución que da (para /live/cameras)."""
        if not self.running or self.cfg["source"] != "webcam" or self.frame is None:
            return None
        h, w = self.frame.shape[:2]
        return {"index": self.cfg["webcam"], "width": w, "height": h}

    def status(self) -> dict:
        frame = self.frame
        resolution = f"{frame.shape[1]}x{frame.shape[0]}" if frame is not None else None
        return {**self.cfg, "running": self.running, "busy": self._busy.locked(), "frames": self.frames,
                "resolution": resolution, "error": self.error}

    # ---------- hilos ----------
    def _video_loop(self):
        while not self._stop.is_set():
            t0 = time.monotonic()
            try:
                frame, key = self.src.read()
                if frame is not None:
                    jpg = self._encode(frame, key)
                    with self._frame_lock:
                        self.frame, self.frame_key, self.jpeg = frame, key, jpg
                        self.frames += 1
                    self.error = None
                else:
                    self.error = "la fuente no dio imagen"
            except Exception as e:  # noqa: BLE001  el loop sigue; el motivo queda en GET /live
                self.error = str(e)
                log.warning("vivo: %s", e)
            self._stop.wait(max(0.0, 1.0 / self.cfg["fps"] - (time.monotonic() - t0)))

    def _auto_loop(self):
        next_t = time.monotonic() + self.cfg["auto_s"]
        while not self._stop.wait(0.1):
            if self.cfg["mode"] != "auto" or time.monotonic() < next_t:
                continue
            next_t = time.monotonic() + self.cfg["auto_s"]
            if self.ready_fn() and self.frame is not None:
                code, body = self.trigger()
                if code == 409:
                    log.info("vivo auto: inspección en curso, se saltea el turno")

    # ---------- inspección ----------
    def trigger(self) -> tuple[int, dict]:
        """Inspecciona el frame actual con el pipeline completo. (código HTTP, cuerpo como /predict)."""
        if not self.ready_fn():
            return 503, {"error": "no hay modelos cargados"}
        if not self._busy.acquire(blocking=False):
            return 409, {"error": "hay una inspección en curso"}
        try:
            with self._frame_lock:
                frame, key = self.frame, self.frame_key
            if frame is None:
                return 409, {"error": "todavía no hay imagen de la fuente"}
            kind = self.src.kind if self.src is not None else self.cfg["source"]
            piece_id = key or f"cam{self.cfg['webcam']}-{datetime.now():%Y%m%d_%H%M%S_%f}"[:-3]
            code, body = self.inspect_fn(frame.copy(), piece_id, kind)
            self.session_id = body.get("session_id") or self.session_id
            self.last = {**{k: v for k, v in body.items() if k != "image_b64"},
                         "frame_key": key, "t": time.monotonic()}
            return code, body
        finally:
            self._busy.release()

    # ---------- dibujo ----------
    def _encode(self, frame: np.ndarray, key: str | None) -> bytes:
        h, w = frame.shape[:2]
        scale = min(1.0, STREAM_WIDTH / w)
        img = cv2.resize(frame, (int(w * scale), int(h * scale))) if scale < 1 else frame.copy()
        last = self.last
        same = last is not None and (last["frame_key"] == key if key else time.monotonic() - last["t"] < OVERLAY_S)
        if same:
            for s in last.get("screws", []):
                x0, y0, x1, y1 = (int(v * scale) for v in s["box"])
                color = GREEN if s["ok"] else RED
                cv2.rectangle(img, (x0, y0), (x1, y1), color, 2)
                cv2.putText(img, f"{'OK' if s['ok'] else 'NOK'} {s['score']:.2f}", (x0 + 3, max(14, y0 - 5)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
            color = {"OK": GREEN, "NOK": RED}.get(last.get("status"), GRAY)
            text = (f"{last.get('status')}  piezas {last.get('n_screws', 0)}  NOK {last.get('n_nok', 0)}  "
                    f"{last.get('timing_ms', {}).get('total', 0):.0f} ms")
        else:
            color, text = GRAY, f"{self.cfg['source']} - {self.cfg['mode']}"
        if self._busy.locked():
            text += "  inspeccionando..."
        cv2.rectangle(img, (0, 0), (img.shape[1], 30), color, -1)
        cv2.putText(img, text, (8, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.6, WHITE, 2)
        return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 75])[1].tobytes()
