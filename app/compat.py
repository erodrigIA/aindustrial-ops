"""Compatibilidad para cargar en esta PC (Windows, Python 3.11, torch CPU) un .pt exportado en Colab.

El .pt de PatchCore se guarda con pickle en Colab (Linux, Python 3.13, GPU) y trae dos cosas que acá fallan:
  1. rutas de `pathlib._local` (módulo que existe desde Python 3.13) y `PosixPath` (no se crea en Windows);
  2. métricas de torchmetrics que recuerdan device=cuda y, al mover el modelo a CPU, intentan usar CUDA.
"""
from __future__ import annotations

import os
import pathlib
import sys
import types

import torch
from anomalib.deploy import TorchInferencer as _TorchInferencer
from torchmetrics import Metric

if "pathlib._local" not in sys.modules:
    _shim = types.ModuleType("pathlib._local")
    for _name in ("Path", "PurePath", "PurePosixPath", "PureWindowsPath", "WindowsPath", "PosixPath"):
        setattr(_shim, _name, getattr(pathlib, _name))
    if os.name == "nt":
        _shim.PosixPath = pathlib.WindowsPath  # en Windows no se puede instanciar PosixPath
    sys.modules["pathlib._local"] = _shim


class TorchInferencer(_TorchInferencer):
    """TorchInferencer de Anomalib que deja las métricas en el device pedido (CPU)."""

    def _load_checkpoint(self, path):
        checkpoint = super()._load_checkpoint(path)
        for module in checkpoint["model"].modules():
            if isinstance(module, Metric):
                module._device = torch.device(self.device)
        return checkpoint
