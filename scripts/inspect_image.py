"""Corre el pipeline YOLO + PatchCore sobre una o varias fotos, en CPU.

Uso (desde la raíz del repo, con el venv activado):
    python scripts/inspect_image.py data/raw/WIN_xxx.jpg
    python scripts/inspect_image.py data/raw --limit 10        # una carpeta
    python scripts/inspect_image.py data/raw/WIN_xxx.jpg --repeat 10   # mide latencia

Guarda cada foto anotada en results/s2_inspect/ e imprime el resultado en JSON.
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.pipeline import Inspector  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path, help="foto o carpeta de fotos")
    ap.add_argument("--out", type=Path, default=Path("results/s2_inspect"))
    ap.add_argument("--limit", type=int, default=0, help="máximo de fotos de la carpeta (0 = todas)")
    ap.add_argument("--repeat", type=int, default=1, help="repeticiones por foto para medir latencia")
    a = ap.parse_args()

    files = sorted(p for p in a.src.glob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png"}) \
        if a.src.is_dir() else [a.src]
    if a.limit:
        files = files[:a.limit]
    a.out.mkdir(parents=True, exist_ok=True)

    print("cargando modelos...")
    insp = Inspector()
    totals = []
    for f in files:
        img = cv2.imread(str(f))
        if img is None:
            print(f"no pude leer {f}")
            continue
        insp.inspect(img, draw=False)  # calentamiento (la primera pasada siempre es lenta)
        for _ in range(a.repeat):
            result, annotated = insp.inspect(img)
            totals.append(result["timing_ms"]["total"])
        cv2.imwrite(str(a.out / f"{f.stem}_insp.jpg"), annotated)
        print(f"\n{f.name}")
        print(json.dumps({k: v for k, v in result.items() if k != "model"}, indent=1, ensure_ascii=False))

    if totals:
        s = sorted(totals)
        p95 = s[min(len(s) - 1, int(round(0.95 * (len(s) - 1))))]
        print(f"\nlatencia total: media {statistics.mean(s):.0f} ms · p95 {p95:.0f} ms · n={len(s)}")
        print(f"fotos anotadas en {a.out.resolve()}")


if __name__ == "__main__":
    main()
