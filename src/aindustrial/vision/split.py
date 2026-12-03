"""Train/test split by physical piece, so the same screw never lands in both sets."""

from __future__ import annotations

import random
from collections import defaultdict
from pathlib import Path
from typing import Callable, Iterable


def piece_from_filename(path: str | Path) -> str:
    """Piece id = filename prefix before the first underscore: 'screw07_good_03.jpg' -> 'screw07'."""
    return Path(path).stem.split("_", 1)[0]


def split_by_piece(
    paths: Iterable[str | Path],
    test_ratio: float = 0.25,
    seed: int = 42,
    piece_of: Callable[[str | Path], str] = piece_from_filename,
) -> tuple[list[str], list[str]]:
    """Split image paths into (train, test) keeping every photo of one piece on the same side."""
    if not 0 < test_ratio < 1:
        raise ValueError("test_ratio must be between 0 and 1")

    groups: dict[str, list[str]] = defaultdict(list)
    for p in paths:
        groups[piece_of(p)].append(str(p))

    pieces = sorted(groups)
    if len(pieces) < 2:
        raise ValueError("need at least 2 pieces to split")

    random.Random(seed).shuffle(pieces)
    n_test = min(len(pieces) - 1, max(1, round(len(pieces) * test_ratio)))
    test_pieces = set(pieces[:n_test])

    train = sorted(p for k, v in groups.items() if k not in test_pieces for p in v)
    test = sorted(p for k, v in groups.items() if k in test_pieces for p in v)
    return train, test
