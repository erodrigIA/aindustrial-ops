"""Tests del pipeline S2. Los que necesitan los modelos se saltan si no están en models/."""
import numpy as np
import pytest
from PIL import Image

from app.pipeline import PATCHCORE_PATH, YOLO_PATH, expand_box, square_pad


def test_square_pad_no_estira():
    im = Image.new("RGB", (40, 100), (10, 20, 30))
    sq, (ox, oy) = square_pad(im)
    assert sq.size == (100, 100)
    assert (ox, oy) == (30, 0)
    assert sq.getpixel((50, 50)) == (10, 20, 30)


def test_expand_box_no_se_sale_de_la_foto():
    assert expand_box(0, 0, 100, 50, 120, 60) == (0, 0, 108, 54)


modelos = pytest.mark.skipif(not (YOLO_PATH.exists() and PATCHCORE_PATH.exists()),
                             reason="faltan los modelos en models/screws/")


@modelos
def test_foto_vacia_es_empty():
    from app.pipeline import Inspector
    r, annotated = Inspector().inspect(np.full((720, 1280, 3), 200, np.uint8))
    assert r["status"] == "EMPTY"
    assert r["n_screws"] == 0
    assert annotated.shape == (720, 1280, 3)
