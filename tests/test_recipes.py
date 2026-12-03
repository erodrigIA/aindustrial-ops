"""Cada receta de recipes/ tiene que cargar y tener nombre en español e inglés."""
from app.recipes import RECIPES_DIR, list_recipes


def test_recetas_validas():
    recipes = list_recipes()
    assert "screws" in recipes
    for pid, r in recipes.items():
        assert (RECIPES_DIR / f"{pid}.yaml").exists(), "el id tiene que coincidir con el nombre del archivo"
        for lang in ("es", "en"):
            assert r["name"][lang] and r["part_name"][lang]
        assert 0 < r["anomaly"]["threshold"] < 1
