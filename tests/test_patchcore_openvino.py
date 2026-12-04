"""F4b: PatchCore en OpenVINO da el mismo score que torch con el mismo tensor de 256, y cae a torch si falla."""
import csv
import importlib.util
import logging

import pytest
from PIL import Image

from app import pipeline
from app.pipeline import ROOT, TORCH, load_patchcore, patchcore_input, square_pad
from app.recipes import list_recipes

ANOMALY = list_recipes()["screws"]["anomaly"]
PT = ROOT / ANOMALY["model"]
XML = ROOT / ANOMALY["openvino_model"]
DATA = ROOT / "data" / "patchcore_screws"
hay_modelos = PT.exists() and XML.exists() and importlib.util.find_spec("openvino") is not None \
    and (DATA / "crops.csv").exists()


def _recortes(n=5):
    """n recortes de data/patchcore_screws (buenos y con defecto), ya como tensor de 256."""
    rows = list(csv.DictReader(open(DATA / "crops.csv", encoding="utf-8")))
    elegidos = [r for r in rows if r["estado"] == "defecto"][:2] + [r for r in rows if r["estado"] == "ok"][:n - 2]
    return [patchcore_input(square_pad(Image.open(DATA / r["crop"]).convert("RGB"))[0]) for r in elegidos]


@pytest.fixture(scope="module")
def torch_scores():
    if not hay_modelos:
        pytest.skip("faltan el .pt, el .xml de PatchCore, openvino o data/patchcore_screws")
    model, label, _ = load_patchcore(PT, requested="torch")
    assert label == TORCH
    xs = _recortes()
    return xs, [float(model.predict(x).pred_score.flatten()[0]) for x in xs]


def _paridad(torch_scores, device, tol):
    import openvino as ov
    xs, ref = torch_scores
    model, label, notes = load_patchcore(PT, ov_model=XML, devices=[device], requested="openvino",
                                         core=ov.Core())
    assert label == f"openvino:{device}", notes
    scores = [float(model.predict(x).pred_score.flatten()[0]) for x in xs]
    difs = [abs(a - b) for a, b in zip(ref, scores)]
    assert max(difs) < tol, list(zip(ref, scores))


def test_paridad_torch_vs_openvino_cpu(torch_scores):
    _paridad(torch_scores, "CPU", 0.02)


def _hay_gpu():
    if importlib.util.find_spec("openvino") is None:
        return False
    import openvino as ov
    return any(d.startswith("GPU") for d in ov.Core().available_devices)


@pytest.mark.skipif(not _hay_gpu(), reason="OpenVINO no ve una GPU")
def test_paridad_torch_vs_openvino_gpu(torch_scores):
    _paridad(torch_scores, "GPU", 0.03)


class _CoreQueFalla:
    def __init__(self):
        self.intentos = []

    def compile_model(self, xml, device):
        self.intentos.append(device)
        raise RuntimeError(f"no compila en {device}")


def test_fallback_a_torch_si_fallan_gpu_y_cpu(tmp_path, monkeypatch, caplog):
    xml = tmp_path / "pc.xml"
    xml.write_text("<net/>")
    monkeypatch.delenv("INFERENCE_BACKEND", raising=False)
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: object())
    monkeypatch.setattr(pipeline, "TorchInferencer", lambda path, device: ("patchcore torch", path))
    core = _CoreQueFalla()
    with caplog.at_level(logging.WARNING, logger="aindustrial.pipeline"):
        model, label, notes = load_patchcore(tmp_path / "pc.pt", ov_model=xml, devices=["GPU", "CPU"], core=core)
    assert core.intentos == ["GPU", "CPU"]
    assert label == TORCH and model == ("patchcore torch", tmp_path / "pc.pt")
    assert any("GPU falló" in n for n in notes) and any("CPU falló" in n for n in notes)
    assert "se usa torch" in caplog.text


def test_el_inspector_informa_el_fallback(tmp_path, monkeypatch):
    """Sin el .xml, el Inspector usa torch, lo dice en backends y avisa cómo exportar."""
    monkeypatch.delenv("INFERENCE_BACKEND", raising=False)
    monkeypatch.setattr(pipeline, "YOLO", lambda path, task=None: ("yolo", path))
    monkeypatch.setattr(pipeline, "TorchInferencer", lambda path, device: ("patchcore", path))
    insp = pipeline.Inspector(yolo_path=tmp_path / "y.pt", patchcore_path=tmp_path / "pc.pt",
                              openvino_model=tmp_path / "no_esta.xml")
    assert insp.version["backends"] == {"yolo": TORCH, "patchcore": TORCH}
    assert any("export_patchcore_openvino.py" in n for n in insp.notes)
