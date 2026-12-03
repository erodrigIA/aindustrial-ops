"""Recorta cada tornillo del export JSON de Label Studio y lo guarda según su estado.

Uso (desde la raíz del repo, con el venv activado):
    python scripts/crop_screws_from_ls.py data/export_ls/screws.json data/raw data/patchcore_screws

Entrada:
    screws.json  export "JSON" de Label Studio (cajas 'label' + estado 'ok'/'defecto')
    data/raw     carpeta con las fotos originales
Salida:
    data/patchcore_screws/good/<foto>_b<n>.png
    data/patchcore_screws/defect/<foto>_b<n>.png
    data/patchcore_screws/crops.csv   (una fila por recorte, para trazabilidad)

Las cajas vienen en porcentaje (0-100) del ancho y alto de la foto.
Se agrega un margen chico alrededor y se omiten las cajas sin estado.
"""
import argparse, csv, json, re
from pathlib import Path
from PIL import Image

MARGIN = 0.08  # 8 % de margen alrededor de la caja
STATE_DIR = {"ok": "good", "defecto": "defect"}


def original_name(ls_path: str) -> str:
    """'/data/upload/2/c1c4329b-WIN_x.jpg' -> 'WIN_x.jpg' (saca el prefijo de Label Studio)."""
    return re.sub(r"^[0-9a-f]{8}-", "", Path(ls_path).name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("json_file", type=Path)
    ap.add_argument("raw_dir", type=Path)
    ap.add_argument("out_dir", type=Path)
    a = ap.parse_args()

    tasks = json.loads(a.json_file.read_text(encoding="utf-8"))
    for d in STATE_DIR.values():
        (a.out_dir / d).mkdir(parents=True, exist_ok=True)

    rows, skipped, missing = [], 0, []
    for t in tasks:
        anns = [x for x in t["annotations"] if not x.get("was_cancelled")]
        if not anns:
            continue
        result = anns[-1]["result"]
        boxes = {r["id"]: r for r in result if r["type"] == "rectanglelabels"}
        state = {r["id"]: r["value"]["choices"][0] for r in result if r["type"] == "choices"}

        name = original_name(t["data"]["image"])
        src = a.raw_dir / name
        if not src.exists():
            missing.append(name)
            continue
        img = Image.open(src).convert("RGB")
        W, H = img.size

        for n, (rid, r) in enumerate(boxes.items(), start=1):
            st = state.get(rid)
            if st not in STATE_DIR:
                skipped += 1
                continue
            v = r["value"]
            x, y = v["x"] / 100 * W, v["y"] / 100 * H
            w, h = v["width"] / 100 * W, v["height"] / 100 * H
            mx, my = w * MARGIN, h * MARGIN
            box = (max(0, int(x - mx)), max(0, int(y - my)),
                   min(W, int(x + w + mx)), min(H, int(y + h + my)))
            out = a.out_dir / STATE_DIR[st] / f"{Path(name).stem}_b{n}.png"
            img.crop(box).save(out)
            rows.append([out.relative_to(a.out_dir).as_posix(), name, n, st, *box])

    with open(a.out_dir / "crops.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["crop", "foto", "caja", "estado", "x0", "y0", "x1", "y1"])
        w.writerows(rows)

    good = sum(r[3] == "ok" for r in rows)
    print(f"recortes: {len(rows)} (good: {good}, defect: {len(rows) - good})")
    print(f"cajas sin estado (omitidas): {skipped}")
    if missing:
        print(f"fotos no encontradas en {a.raw_dir}: {len(missing)}, ej. {missing[:3]}")


if __name__ == "__main__":
    main()
