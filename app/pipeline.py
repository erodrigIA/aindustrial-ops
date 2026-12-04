"""Pipeline de inspección S2: YOLO encuentra cada tornillo -> recorte cuadrado -> PatchCore dice OK/NOK.

Mismo preprocesado que en S1:
  - recorte con 8 % de margen (scripts/crop_screws_from_ls.py)
  - cuadrado sin estirar, relleno con el color medio del borde (notebook 03b, SQUARE=True)

Entrada: imagen BGR (numpy, como la da OpenCV o la webcam).
Salida: dict con un resultado por tornillo, el estado de la pieza (OK / NOK / EMPTY) y los tiempos;
imagen anotada aparte. Las claves y los estados van en inglés: son datos para máquinas (API, MQTT, base).
"""
from __future__ import annotations

import importlib.util
import logging
import os
import time
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import torch
from PIL import Image, ImageStat
from torchvision.transforms.v2.functional import resize, to_dtype, to_image

# El .pt de PatchCore se guarda con pickle; Anomalib exige este permiso explícito.
# Es seguro porque el modelo lo entrenaste vos en Colab.
os.environ.setdefault("TRUST_REMOTE_CODE", "1")

from app.compat import TorchInferencer  # noqa: E402  (.pt de Colab -> Windows/CPU)
from ultralytics import YOLO  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
YOLO_PATH = ROOT / "models" / "screws" / "yolo26n_screws_best.pt"
PATCHCORE_PATH = ROOT / "models" / "screws" / "patchcore_screws_square.pt"

MARGIN = 0.08      # igual que crop_screws_from_ls.py
IMGSZ = 1024       # igual que el entrenamiento de YOLO (notebook 02)
YOLO_CONF = 0.25   # confianza mínima de "esto es un tornillo"
THRESHOLD = 0.5    # Anomalib normaliza el score: >= 0.5 es anomalía (NOK)
RESIZE = 256       # entrada de PatchCore (igual que el entrenamiento en Colab)

# Backends (F4 YOLO, F4b PatchCore): openvino por defecto si existe el modelo exportado; si no, torch con warning.
# Se elige con el argumento, si no INFERENCE_BACKEND=torch|openvino, si no `backend` de la receta.
TORCH, OPENVINO = "torch", "openvino"
BACKENDS = (TORCH, OPENVINO)
PATCHCORE_DEVICES = ("GPU", "CPU")                  # orden de intento en OpenVINO; si fallan todos, torch
OV_CACHE_DIR = ROOT / "models" / "ov_cache"         # la compilación en GPU (~20 s) queda cacheada acá
EXPORT_HINT = "corré: python scripts/export_patchcore_openvino.py --recipe recipes/<producto>.yaml"
log = logging.getLogger("aindustrial.pipeline")


def openvino_dir(pt_path) -> Path:
    """Carpeta que deja `yolo export format=openvino`: <nombre>_openvino_model junto al .pt."""
    pt_path = Path(pt_path)
    return pt_path.with_name(f"{pt_path.stem}_openvino_model")


def resolve_backend(requested: str | None, model_path, ov_model=None,
                    default: str | None = None) -> tuple[str, Path, str | None]:
    """(backend, modelo a cargar, aviso). Pedido: argumento, si no INFERENCE_BACKEND, si no default, si no openvino.

    ov_model: el .xml exportado. Sin él se busca la carpeta de YOLO (<nombre>_openvino_model junto al .pt).
    """
    want = (requested or os.environ.get("INFERENCE_BACKEND") or default or OPENVINO).strip().lower()
    if want not in BACKENDS:
        return TORCH, Path(model_path), f"backend desconocido {want!r}: se usa torch"
    if want == TORCH:
        return TORCH, Path(model_path), None
    if ov_model is None:
        ov_dir = openvino_dir(model_path)
        found, target, name = (ov_dir / f"{Path(model_path).stem}.xml").exists(), ov_dir, ov_dir.name
        missing = f"no está el modelo OpenVINO {name}: se usa torch"
    else:
        found, target = Path(ov_model).exists(), Path(ov_model)
        missing = f"no está el modelo OpenVINO {target.name}: se usa torch ({EXPORT_HINT})"
    if not found:
        return TORCH, Path(model_path), missing
    if importlib.util.find_spec("openvino") is None:
        return TORCH, Path(model_path), "openvino no está instalado: se usa torch"
    return OPENVINO, target, None


class OpenVinoPatchcore:
    """PatchCore exportado (.xml) y compilado en un dispositivo. Misma interfaz que TorchInferencer.predict.

    Entra el tensor de patchcore_input ([1,3,256,256], 0..1); la normalización está adentro del grafo.
    El pred_score ya viene normalizado como en torch (0..1, umbral 0.5).
    """

    def __init__(self, compiled, device: str):
        self.compiled, self.device = compiled, device

    def predict(self, x):
        out = self.compiled(x.numpy() if isinstance(x, torch.Tensor) else x)
        return SimpleNamespace(pred_score=torch.from_numpy(np.asarray(out["pred_score"])),
                               anomaly_map=torch.from_numpy(np.asarray(out["anomaly_map"])))


def load_patchcore(pt_path, ov_model=None, devices=PATCHCORE_DEVICES, requested: str | None = None,
                   default: str | None = None, device: str = "cpu", size: int = 256, core=None):
    """Carga PatchCore: OpenVINO en el primer dispositivo de `devices` que compile e infiera; si no, torch.

    Devuelve (modelo, etiqueta del backend real: "openvino:GPU" | "openvino:CPU" | "torch", avisos).
    Cada intento compila y hace una inferencia de prueba; si falla, se loguea el motivo y sigue con el próximo.
    """
    backend, xml, warning = resolve_backend(requested, pt_path, ov_model=ov_model or Path(pt_path).with_suffix(".xml"),
                                            default=default)
    notes = [warning] if warning else []
    if backend == OPENVINO:
        if core is None:
            import openvino as ov
            core = ov.Core()
            OV_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            core.set_property({"CACHE_DIR": str(OV_CACHE_DIR)})
        probe = np.zeros((1, 3, size, size), np.float32)
        for dev in devices:
            dev = str(dev).upper()
            try:
                model = OpenVinoPatchcore(core.compile_model(str(xml), dev), dev)
                model.predict(probe)
                return model, f"{OPENVINO}:{dev}", notes
            except Exception as e:  # noqa: BLE001  el motivo queda en el log y en /health
                notes.append(f"OpenVINO {dev} falló: {str(e).strip().splitlines()[0][:200] if str(e).strip() else type(e).__name__}")
        notes.append("ningún dispositivo de OpenVINO anduvo: se usa torch")
    for note in notes:
        log.warning("PatchCore: %s", note)
    return TorchInferencer(path=pt_path, device=device), TORCH, notes


GREEN, RED, WHITE = (0, 170, 0), (0, 0, 230), (255, 255, 255)
# Textos de la franja superior. cv2.putText no dibuja acentos: solo ASCII.
LABELS_ES = {"OK": "OK", "NOK": "NOK", "EMPTY": "VACIO", "parts": "tornillos"}


def square_pad(im: Image.Image) -> tuple[Image.Image, tuple[int, int]]:
    """Centra el recorte en un cuadrado relleno con el color medio del borde (como el notebook 03b).

    Devuelve el cuadrado y el desplazamiento (ox, oy) del recorte dentro de él.
    """
    w, h = im.size
    s = max(w, h)
    edges = [im.crop((0, 0, w, 2)), im.crop((0, h - 2, w, h)),
             im.crop((0, 0, 2, h)), im.crop((w - 2, 0, w, h))]
    color = tuple(int(sum(ImageStat.Stat(e).mean[i] for e in edges) / 4) for i in range(3))
    canvas = Image.new("RGB", (s, s), color)
    offset = ((s - w) // 2, (s - h) // 2)
    canvas.paste(im, offset)
    return canvas, offset


def patchcore_input(square: Image.Image, size: int = RESIZE) -> torch.Tensor:
    """Tensor que entra a PatchCore en cualquier backend: float 0..1, [1,3,size,size].

    Mismo resize que el entrenamiento (torchvision con antialias=True). No lo cambies por el de PIL
    ni por antialias=False: Anomalib, al exportar, usa Resize(antialias=False) y con recortes grandes
    el score se corre (p. ej. 0.838 contra 0.759). La normalización ImageNet la hace el modelo.
    """
    x = to_dtype(to_image(square), torch.float32, scale=True)
    return resize(x, [size, size], antialias=True).unsqueeze(0)


def expand_box(x0, y0, x1, y1, W, H, margin=MARGIN):  # noqa: N803
    """Agrega el margen alrededor de la caja de YOLO, sin salirse de la foto."""
    mx, my = (x1 - x0) * margin, (y1 - y0) * margin
    return (max(0, int(x0 - mx)), max(0, int(y0 - my)),
            min(W, int(x1 + mx)), min(H, int(y1 + my)))


class Inspector:
    def __init__(self, yolo_path=YOLO_PATH, patchcore_path=PATCHCORE_PATH, threshold=THRESHOLD,
                 device="cpu", imgsz=IMGSZ, conf=YOLO_CONF, margin=MARGIN, product="screws", recipe_version=1,
                 backend: str | None = None, resize: int = RESIZE, yolo_default: str | None = None,
                 patchcore_backend: str | None = None, patchcore_default: str | None = None,
                 openvino_model=None, devices=PATCHCORE_DEVICES):
        t0 = time.perf_counter()
        self.backend, yolo_model, warning = resolve_backend(backend, yolo_path, default=yolo_default)
        self.notes = [f"YOLO: {warning}"] if warning else []
        if warning:
            log.warning("YOLO: %s", warning)
        self.yolo = YOLO(str(yolo_model), task="detect")
        # ultralytics corre el IR de OpenVINO en CPU con device="cpu"
        yolo_label = f"{OPENVINO}:CPU" if self.backend == OPENVINO else TORCH
        self.patchcore, pc_label, pc_notes = load_patchcore(
            patchcore_path, ov_model=openvino_model, devices=devices,
            requested=patchcore_backend or backend, default=patchcore_default, device=device, size=resize)
        self.notes += [f"PatchCore: {n}" for n in pc_notes]
        self.backends = {"yolo": yolo_label, "patchcore": pc_label}
        self.load_s = round(time.perf_counter() - t0, 1)
        self.threshold, self.device, self.resize = threshold, device, resize
        self.imgsz, self.conf, self.margin = imgsz, conf, margin
        self.version = {"product": product, "recipe_version": recipe_version,
                        "yolo": Path(yolo_path).name, "patchcore": Path(patchcore_path).name,
                        "threshold": threshold, "backends": self.backends}

    @classmethod
    def from_recipe(cls, recipe: dict, device="cpu", backend: str | None = None):
        """Crea el Inspector a partir de una receta de recipes/<producto>.yaml."""
        d, a = recipe["detector"], recipe["anomaly"]
        return cls(ROOT / d["model"], ROOT / a["model"], threshold=a.get("threshold", THRESHOLD),
                   device=device, imgsz=d.get("imgsz", IMGSZ), conf=d.get("conf", YOLO_CONF),
                   margin=a.get("crop_margin", MARGIN), product=recipe["id"],
                   recipe_version=recipe.get("version", 1), backend=backend,
                   resize=a.get("resize", RESIZE), yolo_default=d.get("backend"),
                   patchcore_default=a.get("backend"),
                   openvino_model=ROOT / a["openvino_model"] if a.get("openvino_model") else None,
                   devices=a.get("devices", PATCHCORE_DEVICES))

    def inspect(self, image_bgr: np.ndarray, draw: bool = True, labels: dict | None = None):
        """Inspecciona una foto. Devuelve (resultado, imagen_anotada_bgr).

        labels: textos de la franja en el idioma de la app (por defecto, LABELS_ES).
        """
        t0 = time.perf_counter()
        H, W = image_bgr.shape[:2]
        det = self.yolo.predict(image_bgr, imgsz=self.imgsz, conf=self.conf,
                                device=self.device, verbose=False)[0]
        t1 = time.perf_counter()

        rgb = Image.fromarray(cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB))
        annotated = image_bgr.copy() if draw else None
        screws = []
        for i, (xyxy, conf) in enumerate(zip(det.boxes.xyxy.cpu().numpy(),
                                             det.boxes.conf.cpu().numpy()), start=1):
            box = expand_box(*xyxy, W, H, self.margin)
            crop = rgb.crop(box)
            square, offset = square_pad(crop)
            pred = self.patchcore.predict(patchcore_input(square, self.resize))
            score = float(pred.pred_score.flatten()[0])
            ok = score < self.threshold
            screws.append({"id": i, "box": [int(v) for v in box], "yolo_conf": round(float(conf), 3),
                           "score": round(score, 3), "ok": ok})
            if draw:
                amap = pred.anomaly_map.squeeze().cpu().numpy()
                self._draw(annotated, box, amap, square.size[0], offset, score, ok)
        t2 = time.perf_counter()

        if not screws:
            status = "EMPTY"
        else:
            status = "OK" if all(s["ok"] for s in screws) else "NOK"
        result = {
            "status": status,
            "n_screws": len(screws),
            "n_nok": sum(not s["ok"] for s in screws),
            "screws": screws,
            "timing_ms": {"yolo": round((t1 - t0) * 1000, 1),
                          "patchcore": round((t2 - t1) * 1000, 1),
                          "total": round((t2 - t0) * 1000, 1)},
            "backend": self.backend,
            "model": self.version,
        }
        if draw:
            self._header(annotated, result, labels or LABELS_ES)
        return result, annotated

    @staticmethod
    def _draw(img, box, amap, side, offset, score, ok):
        """Heatmap de PatchCore sobre el tornillo + caja verde (OK) o roja (NOK)."""
        x0, y0, x1, y1 = box
        w, h = x1 - x0, y1 - y0
        ox, oy = offset
        m = cv2.resize(amap.astype(np.float32), (side, side))[oy:oy + h, ox:ox + w]
        heat = cv2.applyColorMap((np.clip(m, 0, 1) * 255).astype(np.uint8), cv2.COLORMAP_JET)
        img[y0:y1, x0:x1] = cv2.addWeighted(img[y0:y1, x0:x1], 0.6, heat, 0.4, 0)
        color = GREEN if ok else RED
        cv2.rectangle(img, (x0, y0), (x1, y1), color, 3)
        label = f"{'OK' if ok else 'NOK'} {score:.2f}"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2)
        cv2.rectangle(img, (x0, max(0, y0 - th - 10)), (x0 + tw + 8, y0), color, -1)
        cv2.putText(img, label, (x0 + 4, y0 - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.8, WHITE, 2)

    @staticmethod
    def _header(img, r, labels):
        color = {"OK": GREEN, "NOK": RED}.get(r["status"], (90, 90, 90))
        # El contador "NOK n" solo aparece si hay piezas NOK: en una foto OK confundía ("OK ... NOK 0").
        nok = f"NOK {r['n_nok']}  " if r["n_nok"] else ""
        text = (f"{labels.get(r['status'], r['status'])}  {labels['parts']} {r['n_screws']}  "
                f"{nok}{r['timing_ms']['total']:.0f} ms")
        cv2.rectangle(img, (0, 0), (img.shape[1], 50), color, -1)
        cv2.putText(img, text, (12, 36), cv2.FONT_HERSHEY_SIMPLEX, 1.1, WHITE, 2)
