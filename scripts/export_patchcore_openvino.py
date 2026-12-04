"""Exporta PatchCore (.pt de Colab) a OpenVINO IR para la API (F4b).

Uso (desde la raíz del repo, con el venv activado):
    python scripts/export_patchcore_openvino.py --recipe recipes/screws.yaml

Carga el .pt igual que el pipeline (TRUST_REMOTE_CODE=1 y app/compat.py) y llama a
model.to_openvino de Anomalib, que pasa por ONNX. La carpeta de salida sale de
anomaly.openvino_model de la receta (.../patchcore_ov/weights/openvino/<nombre>.xml).
Durante el export puede aparecer un traceback de onnxscript version_converter: es un aviso.
"""
import argparse
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("TRUST_REMOTE_CODE", "1")
for _stream in (sys.stdout, sys.stderr):   # torch.onnx imprime emojis; la consola de Windows (cp1252) no
    _stream.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.compat import TorchInferencer  # noqa: E402
from app.recipes import load_recipe  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--recipe", type=Path, default=ROOT / "recipes" / "screws.yaml")
    a = ap.parse_args()
    anomaly = load_recipe(a.recipe if a.recipe.is_absolute() else ROOT / a.recipe)["anomaly"]
    pt = ROOT / anomaly["model"]
    xml = ROOT / anomaly["openvino_model"]
    size = int(anomaly.get("resize", 256))
    export_root = xml.parents[2]          # <export_root>/weights/openvino/<nombre>.xml
    if xml.parent != export_root / "weights" / "openvino":
        sys.exit(f"openvino_model tiene que terminar en .../weights/openvino/<nombre>.xml: {xml}")

    print(f"cargando {pt.relative_to(ROOT)} …", flush=True)
    model = TorchInferencer(path=pt, device="cpu").model
    t0 = time.perf_counter()
    out = model.to_openvino(export_root=export_root, model_file_name=xml.stem, input_size=(size, size))
    print(f"exportado en {time.perf_counter() - t0:.0f} s")

    import openvino as ov
    out = Path(out)
    ir = ov.Core().read_model(out)
    print("xml:", out)
    print(f"tamaño: .xml {out.stat().st_size / 1e3:.0f} kB · .bin {out.with_suffix('.bin').stat().st_size / 1e6:.0f} MB")
    print("entrada:", ir.inputs[0].get_partial_shape())
    print("salidas:", ", ".join(o.get_any_name() for o in ir.outputs))
    if out.resolve() != xml.resolve():
        sys.exit(f"el export quedó en {out}, no en {xml} (revisá la receta)")


if __name__ == "__main__":
    main()
