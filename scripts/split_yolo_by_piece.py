"""Separa un export YOLO de Label Studio en train/val por pieza física.

Uso (desde la raíz del repo, con el venv activado):
    python scripts/split_yolo_by_piece.py data/export_ls data/yolo_screws --val 0.2

Entrada: carpeta descomprimida del export "YOLO" de Label Studio
    images/  labels/  classes.txt
Salida:
    data/yolo_screws/images/{train,val}/  labels/{train,val}/  data.yaml

La pieza se toma del prefijo del nombre antes del primer "_" (p01_a.jpg -> p01).
Label Studio antepone un id tipo "1a2b3c4d-"; se ignora.
Así todas las fotos de una misma pieza quedan del mismo lado.
"""
import argparse, random, re, shutil
from collections import defaultdict
from pathlib import Path

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp"}


def piece_id(name: str) -> str:
    name = re.sub(r"^[0-9a-f]{8}-", "", name)  # prefijo de Label Studio
    return name.split("_")[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--val", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--by", choices=["piece", "image"], default="piece",
                    help="piece: agrupa por prefijo; image: cada foto es su propio grupo")
    a = ap.parse_args()

    strip = lambda s: re.sub(r"^[0-9a-f]{8}-", "", s)
    label_of = {strip(p.stem): p for p in (a.src / "labels").glob("*.txt")}
    all_imgs = [p for p in (a.src / "images").iterdir() if p.suffix.lower() in IMG_EXT]
    # fotos sin caja = no anotadas; YOLO las tomaría como "no hay tornillos" y aprendería mal
    imgs = [p for p in all_imgs if strip(p.stem) in label_of]
    print(f"fotos: {len(all_imgs)} · con cajas: {len(imgs)} · sin anotar (se omiten): {len(all_imgs) - len(imgs)}")
    if not imgs:
        raise SystemExit(f"No encontré fotos en {a.src / 'images'}. Copiá ahí las fotos de data/raw.")
    if a.dst.exists():
        shutil.rmtree(a.dst)  # empezar limpio en cada corrida
    a.dst.mkdir(parents=True)
    groups = defaultdict(list)
    for p in imgs:
        groups[piece_id(p.stem) if a.by == "piece" else p.stem].append(p)
    if a.by == "piece" and len(groups) < 5:
        print(f"aviso: solo {len(groups)} grupos por prefijo; separo por imagen")
        groups = defaultdict(list, {p.stem: [p] for p in imgs})

    pieces = sorted(groups)
    random.Random(a.seed).shuffle(pieces)
    n_val = max(1, round(len(pieces) * a.val))
    val = set(pieces[:n_val])


    counts = {"train": 0, "val": 0, "sin_label": 0}
    for pid, files in groups.items():
        split = "val" if pid in val else "train"
        for img in files:
            lbl = label_of.get(strip(img.stem), a.src / "labels" / "_no_existe.txt")
            (a.dst / "images" / split).mkdir(parents=True, exist_ok=True)
            (a.dst / "labels" / split).mkdir(parents=True, exist_ok=True)
            shutil.copy2(img, a.dst / "images" / split / img.name)
            if lbl.exists():
                shutil.copy2(lbl, a.dst / "labels" / split / (img.stem + ".txt"))
            else:
                counts["sin_label"] += 1
            counts[split] += 1

    classes = [c.strip() for c in (a.src / "classes.txt").read_text().splitlines() if c.strip()]
    (a.dst / "data.yaml").write_text(
        f"path: {a.dst.resolve().as_posix()}\ntrain: images/train\nval: images/val\n"
        f"names: {dict(enumerate(classes))}\n"
    )
    print(f"piezas: {len(pieces)} (val: {sorted(val)})")
    print(f"imágenes train: {counts['train']} · val: {counts['val']} · sin caja: {counts['sin_label']}")
    print("data.yaml listo en", a.dst / "data.yaml")


if __name__ == "__main__":
    main()
