"""Compara backends de inferencia (torch vs OpenVINO) en CPU: latencia media y p95 por etapa.

Uso (desde la raíz del repo, con el venv activado):
    python scripts/bench_backends.py                        # 20 fotos de data/raw, warm-up 3
    python scripts/bench_backends.py --n 20 --warmup 3 --backends torch openvino

Cada backend carga su Inspector, hace el warm-up con las primeras fotos (no se cuentan) y mide
las n fotos. Guarda la tabla en results/F4_bench.md. PatchCore corre en torch en los dos
(su export a OpenVINO quedó en el BACKLOG): la diferencia está en YOLO.
"""
import argparse
import platform
import statistics
import sys
from datetime import datetime
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.pipeline import Inspector  # noqa: E402
from app.recipes import list_recipes  # noqa: E402

STAGES = ("yolo", "patchcore", "total")


def p95(values: list[float]) -> float:
    """Percentil 95 por rango más cercano (con 20 valores: el 19.º ordenado)."""
    v = sorted(values)
    return v[max(0, -(-95 * len(v) // 100) - 1)]


def bench(backend: str, recipe: dict, images: list, warmup: int) -> dict:
    insp = Inspector.from_recipe(recipe, backend=backend)
    for img in images[:warmup]:
        insp.inspect(img, draw=False)
    times = {s: [] for s in STAGES}
    statuses = []
    for img in images:
        r, _ = insp.inspect(img, draw=False)
        statuses.append(r["status"])
        for s in STAGES:
            times[s].append(r["timing_ms"][s])
    return {"backend": insp.backend, "times": times, "statuses": statuses}


def table(runs: list[dict], n: int, warmup: int) -> str:
    base = next((r for r in runs if r["backend"] == "torch"), None)
    lines = ["| Backend YOLO | YOLO media | YOLO p95 | PatchCore media | PatchCore p95 | Total media | Total p95 |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for r in runs:
        cells = []
        for s in STAGES:
            cells += [f"{statistics.mean(r['times'][s]):.0f} ms", f"{p95(r['times'][s]):.0f} ms"]
        lines.append(f"| {r['backend']} | " + " | ".join(cells) + " |")
    out = "\n".join(lines) + "\n"
    if base:
        for r in runs:
            if r is base:
                continue
            gain = {s: statistics.mean(base["times"][s]) / statistics.mean(r["times"][s]) for s in ("yolo", "total")}
            same = sum(a == b for a, b in zip(base["statuses"], r["statuses"]))
            out += (f"\n**{r['backend']} vs torch:** YOLO {gain['yolo']:.2f}× más rápido, total {gain['total']:.2f}×. "
                    f"Mismo OK/NOK en {same} de {n} fotos.\n")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, default=ROOT / "data" / "raw")
    ap.add_argument("--n", type=int, default=20, help="fotos medidas")
    ap.add_argument("--warmup", type=int, default=3, help="pasadas de calentamiento (no se cuentan)")
    ap.add_argument("--backends", nargs="+", default=["torch", "openvino"])
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "F4_bench.md")
    a = ap.parse_args()

    files = sorted(p for p in a.src.glob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png"})[:a.n]
    images = [cv2.imread(str(p)) for p in files]
    recipe = list_recipes()["screws"]
    runs = []
    for b in a.backends:
        print(f"{b}: warm-up {a.warmup} + {len(images)} fotos…", flush=True)
        runs.append(bench(b, recipe, images, a.warmup))

    md = (f"# F4 · Benchmark de backends en CPU\n\n"
          f"**Fecha:** {datetime.now():%Y-%m-%d %H:%M} · {platform.processor()} · {platform.system()} {platform.release()}\n"
          f"**Fotos:** {len(images)} de `{a.src.relative_to(ROOT).as_posix()}` (warm-up {a.warmup}, no cuentan) · "
          f"YOLO {recipe['detector']['imgsz']} px · PatchCore en torch en los dos casos\n\n"
          + table(runs, len(images), a.warmup))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
