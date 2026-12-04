"""F4b: el tensor que entra a PatchCore es igual al del entrenamiento (resize de torchvision con antialias)."""
import numpy as np
import torch
from PIL import Image
from torchvision.transforms.v2.functional import resize, to_dtype, to_image

from app.pipeline import patchcore_input


def _ruido(side: int) -> Image.Image:
    rng = np.random.default_rng(0)
    return Image.fromarray(rng.integers(0, 256, (side, side, 3), dtype=np.uint8))


def test_forma_y_rango():
    x = patchcore_input(_ruido(1000))
    assert x.shape == (1, 3, 256, 256) and x.dtype == torch.float32
    assert 0.0 <= float(x.min()) and float(x.max()) <= 1.0


def test_antialias_cambia_el_resultado_en_recortes_grandes():
    """Si alguien cambia a antialias=False (como el export de Anomalib), este test lo frena."""
    im = _ruido(1000)
    sin_aa = resize(to_dtype(to_image(im), torch.float32, scale=True), [256, 256], antialias=False)
    con_aa = patchcore_input(im)[0]
    assert (con_aa - sin_aa).abs().max() > 0.05
