"""AUROC y latencia de PatchCore por backend, con el pre-proceso de la API (F4b).

Uso (desde la raíz del repo, con el venv activado; API y QEdge cerrados para medir latencia):
    python scripts/eval_patchcore.py                                  # torch, openvino:CPU, openvino:GPU
    python scripts/eval_patchcore.py --backends torch openvino:CPU

Split igual que el notebook 03: por foto de origen, 25 % de las fotos con tornillos buenos a test
(seed 42), más todos los recortes con defecto. Cada recorte pasa por square_pad + patchcore_input
(resize 256 con antialias), como en app/pipeline.py.
Latencia: mediana de 20 inferencias sobre recortes del test, después de 3 de calentamiento.
"""
import argparse
import csv
import random
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.pipeline import load_patchcore, patchcore_input, square_pad  # noqa: E402
from app.recipes import list_recipes  # noqa: E402

DATA = ROOT / "data" / "patchcore_screws"
TEST_FRAC, SEED = 0.25, 42


def test_split() -> list[tuple[str, int]]:
    """[(recorte, etiqueta)] con 0 = bueno, 1 = defecto. Mismo split que el notebook 03."""
    rows = list(csv.DictReader(open(DATA / "crops.csv", encoding="utf-8")))
    good_by_photo = defaultdict(list)
    for r in rows:
        if r["estado"] == "ok":
            good_by_photo[r["foto"]].append(r["crop"])
    photos = sorted(good_by_photo)
    random.Random(SEED).shuffle(photos)
    test_photos = set(photos[:max(1, round(len(photos) * TEST_FRAC))])
    return [(c, 0) for p, cs in good_by_photo.items() if p in test_photos for c in cs] + \
           [(r["crop"], 1) for r in rows if r["estado"] == "defecto"]


def auroc(scores: list[float], labels: list[int]) -> float:
    """Probabilidad de que un defecto tenga más score que un bueno (empates cuentan 1/2)."""
    pos = [s for s, y in zip(scores, labels) if y == 1]
    neg = [s for s, y in zip(scores, labels) if y == 0]
    return sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))


def run(label: str, anomaly: dict, xs: list, labels: list[int]) -> dict:
    backend, _, device = label.partition(":")
    t0 = time.perf_counter()
    model, real, notes = load_patchcore(ROOT / anomaly["model"], ov_model=ROOT / anomaly["openvino_model"],
                                        devices=[device or "CPU"], requested=backend,
                                        size=int(anomaly.get("resize", 256)))
    load_s = time.perf_counter() - t0
    if real != label:
        return {"backend": label, "error": f"cargó {real}: {'; '.join(notes)}"}
    scores = [float(model.predict(x).pred_score.flatten()[0]) for x in xs]
    for x in xs[:3]:                       # calentamiento
        model.predict(x)
    ms = []
    for x in xs[:20]:
        t = time.perf_counter()
        model.predict(x)
        ms.append((time.perf_counter() - t) * 1000)
    return {"backend": label, "auroc": auroc(scores, labels), "ms": statistics.median(ms), "load_s": load_s,
            "scores": scores}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backends", nargs="+", default=["torch", "openvino:CPU", "openvino:GPU"])
    a = ap.parse_args()
    anomaly = list_recipes()["screws"]["anomaly"]
    test = test_split()
    xs = [patchcore_input(square_pad(Image.open(DATA / c).convert("RGB"))[0]) for c, _ in test]
    labels = [y for _, y in test]
    print(f"test: {labels.count(0)} buenos + {labels.count(1)} con defecto")

    results = []
    for b in a.backends:
        print(f"{b} …", flush=True)
        results.append(run(b, anomaly, xs, labels))

    ref = next((r for r in results if r["backend"] == "torch" and "error" not in r), None)
    print("\n| Backend | AUROC | PatchCore por recorte (mediana) | Carga | Dif. máx. de score vs torch |")
    print("|---|---:|---:|---:|---:|")
    for r in results:
        if "error" in r:
            print(f"| {r['backend']} | — | — | — | {r['error']} |")
            continue
        dif = max(abs(x - y) for x, y in zip(r["scores"], ref["scores"])) if ref else float("nan")
        print(f"| {r['backend']} | {r['auroc']:.3f} | {r['ms']:.0f} ms | {r['load_s']:.1f} s | {dif:.4f} |")


if __name__ == "__main__":
    main()
