"""F4: elección del backend de YOLO (torch | openvino), fallback a torch y mismo OK/NOK en los dos."""
import importlib.util
import logging
from pathlib import Path

import cv2
import pytest

from app import pipeline
from app.pipeline import OPENVINO, TORCH, YOLO_PATH, openvino_dir, resolve_backend


@pytest.fixture
def pt_con_openvino(tmp_path):
    """Un .pt falso con su carpeta exportada al lado, como la deja `yolo export format=openvino`."""
    pt = tmp_path / "yolo.pt"
    pt.write_bytes(b"x")
    ov = openvino_dir(pt)
    ov.mkdir()
    (ov / "yolo.xml").write_text("<net/>")
    return pt


def test_carpeta_del_export():
    assert openvino_dir("models/screws/yolo26n.pt") == Path("models/screws/yolo26n_openvino_model")


def test_openvino_por_defecto_si_existe(pt_con_openvino, monkeypatch):
    monkeypatch.delenv("INFERENCE_BACKEND", raising=False)
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: object())
    backend, model, warning = resolve_backend(None, pt_con_openvino)
    assert backend == OPENVINO and model == openvino_dir(pt_con_openvino) and warning is None


def test_eleccion_por_argumento_y_por_variable(pt_con_openvino, monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: object())
    assert resolve_backend("torch", pt_con_openvino)[:2] == (TORCH, pt_con_openvino)
    monkeypatch.setenv("INFERENCE_BACKEND", "torch")
    assert resolve_backend(None, pt_con_openvino)[0] == TORCH
    assert resolve_backend("OpenVINO", pt_con_openvino)[0] == OPENVINO      # el argumento gana a la variable


def test_fallback_a_torch_con_aviso(tmp_path, pt_con_openvino, monkeypatch):
    monkeypatch.delenv("INFERENCE_BACKEND", raising=False)
    sin_export = tmp_path / "otro.pt"
    backend, model, warning = resolve_backend("openvino", sin_export)
    assert (backend, model) == (TORCH, sin_export) and "otro_openvino_model" in warning
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)
    backend, _, warning = resolve_backend("openvino", pt_con_openvino)
    assert backend == TORCH and "no está instalado" in warning
    backend, _, warning = resolve_backend("tensorrt", pt_con_openvino)
    assert backend == TORCH and "desconocido" in warning


def test_el_inspector_avisa_el_fallback(tmp_path, monkeypatch, caplog):
    """Sin el modelo exportado, el Inspector carga torch y deja un warning en el log."""
    monkeypatch.setattr(pipeline, "YOLO", lambda path, task=None: ("yolo", path))
    monkeypatch.setattr(pipeline, "TorchInferencer", lambda path, device: ("patchcore", path))
    with caplog.at_level(logging.WARNING, logger="aindustrial.pipeline"):
        insp = pipeline.Inspector(yolo_path=tmp_path / "yolo.pt", patchcore_path=tmp_path / "pc.pt",
                                  backend="openvino")
    assert insp.backend == TORCH and insp.yolo == ("yolo", str(tmp_path / "yolo.pt"))
    assert insp.version["backends"] == {"yolo": TORCH, "patchcore": TORCH}
    assert "se usa torch" in caplog.text


hay_modelos = YOLO_PATH.exists() and (openvino_dir(YOLO_PATH) / f"{YOLO_PATH.stem}.xml").exists() \
    and pipeline.PATCHCORE_PATH.exists() and importlib.util.find_spec("openvino") is not None
FOTOS = sorted(Path(pipeline.ROOT / "data" / "raw").glob("*.jpg"))[:3]


@pytest.mark.skipif(not (hay_modelos and len(FOTOS) == 3), reason="faltan modelos (.pt y OpenVINO) o fotos en data/raw")
def test_mismo_ok_nok_en_los_dos_backends():
    from app.recipes import list_recipes
    recipe = list_recipes()["screws"]
    results = {}
    for b in (TORCH, OPENVINO):
        insp = pipeline.Inspector.from_recipe(recipe, backend=b)
        assert insp.backend == b
        results[b] = [insp.inspect(cv2.imread(str(f)), draw=False)[0] for f in FOTOS]
    for rt, ro in zip(results[TORCH], results[OPENVINO]):
        assert ro["backend"] == OPENVINO and rt["backend"] == TORCH
        assert (rt["status"], rt["n_screws"], rt["n_nok"]) == (ro["status"], ro["n_screws"], ro["n_nok"])
