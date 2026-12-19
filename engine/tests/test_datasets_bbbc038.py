"""Run-length decoding and modality filter for BBBC038 (Data Science Bowl) annotations."""

import numpy as np

from bioimage_engine.datasets import is_fluorescence, rle_decode, to_gray


def test_rle_decode_is_column_major_and_one_based():
    # 3 x 4 image; run "2 3" covers flat (Fortran) indices 1..3:
    # (row 1, col 0), (row 2, col 0), (row 0, col 1)
    m = rle_decode("2 3 12 1", 3, 4)
    expected = np.zeros((3, 4), bool)
    expected[1, 0] = expected[2, 0] = expected[0, 1] = True
    expected[2, 3] = True  # index 11 = last pixel
    assert (m == expected).all()


def test_is_fluorescence_needs_grey_and_bright_nuclei():
    labels = np.zeros((20, 20), np.int32)
    labels[5:10, 5:10] = 1
    fluo = np.full((20, 20, 3), 10, np.uint8)
    fluo[labels > 0] = 200
    assert is_fluorescence(fluo, labels)
    brightfield = 255 - fluo  # dark nuclei on a bright background
    assert not is_fluorescence(brightfield, labels)
    stained = fluo.copy()
    stained[..., 0] = 0  # coloured, e.g. H&E
    assert not is_fluorescence(stained, labels)
    assert to_gray(fluo).shape == (20, 20) and to_gray(fluo).max() == 200
