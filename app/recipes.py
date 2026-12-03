"""Recetas de producto: un archivo recipes/<producto>.yaml por cada tipo de pieza."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
RECIPES_DIR = ROOT / "recipes"
REQUIRED = ("id", "name", "part_name", "detector", "anomaly", "replay_dir")


def load_recipe(path: Path) -> dict:
    recipe = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    missing = [k for k in REQUIRED if k not in recipe]
    if missing:
        raise ValueError(f"{path.name}: faltan claves {missing}")
    return recipe


def list_recipes() -> dict[str, dict]:
    """{id: receta} de todas las recetas en recipes/, ordenadas por nombre de archivo."""
    return {r["id"]: r for r in (load_recipe(p) for p in sorted(RECIPES_DIR.glob("*.yaml")))}


def models_present(recipe: dict) -> bool:
    return all((ROOT / recipe[k]["model"]).exists() for k in ("detector", "anomaly"))
