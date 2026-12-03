import pytest

from aindustrial.vision.split import piece_from_filename, split_by_piece

PHOTOS = [f"screw{i:02d}_{kind}_{n}.jpg" for i in range(10) for kind in ("good", "rust") for n in range(3)]


def test_piece_from_filename():
    assert piece_from_filename("data/raw/screw07_good_03.jpg") == "screw07"


def test_no_piece_in_both_sets():
    train, test = split_by_piece(PHOTOS, test_ratio=0.3)
    train_pieces = {piece_from_filename(p) for p in train}
    test_pieces = {piece_from_filename(p) for p in test}
    assert train_pieces.isdisjoint(test_pieces)
    assert len(train) + len(test) == len(PHOTOS)
    assert len(test_pieces) == 3


def test_split_is_reproducible():
    assert split_by_piece(PHOTOS, seed=1) == split_by_piece(PHOTOS, seed=1)


@pytest.mark.parametrize("ratio", [0, 1, -0.1])
def test_invalid_ratio(ratio):
    with pytest.raises(ValueError):
        split_by_piece(PHOTOS, test_ratio=ratio)


def test_single_piece_rejected():
    with pytest.raises(ValueError):
        split_by_piece(["screw01_good_1.jpg", "screw01_good_2.jpg"])
