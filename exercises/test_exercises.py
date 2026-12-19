"""Checks for exercises/my_bioimage.py. A test skips while its function is a stub."""

import my_bioimage as me
import numpy as np
import pytest
from scipy import ndimage as ndi
from skimage.draw import disk, ellipse
from skimage.filters import threshold_otsu

from bioimage_engine.evaluate import score_segmentation
from bioimage_engine.measure import measure_nuclei
from bioimage_engine.synthetic import make_nuclei_image


def attempt(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except NotImplementedError:
        pytest.skip(f"{fn.__name__} not written yet")


@pytest.fixture(scope="module")
def synth():
    return make_nuclei_image()


def test_1_otsu_threshold(synth):
    img = synth.image.astype(float)
    mine = attempt(me.otsu_threshold, img)
    ref = threshold_otsu(img, nbins=256)
    bin_width = (img.max() - img.min()) / 256
    assert abs(mine - ref) <= bin_width, f"yours {mine:.1f}, reference {ref:.1f}"


def test_2_iou():
    a = np.zeros((20, 20), bool)
    b = np.zeros((20, 20), bool)
    a[:10, :10] = True  # 100 px
    b[5:15, 5:15] = True  # 100 px, overlap 25 px
    assert attempt(me.iou, a, b) == pytest.approx(25 / 175)
    assert me.iou(a, a) == pytest.approx(1.0)
    assert me.iou(np.zeros_like(a), np.zeros_like(a)) == 0.0


def test_3_f1_at_iou(synth):
    truth = synth.labels
    # a deliberately imperfect prediction: shrink every nucleus, drop one, add one fake
    pred = np.where(ndi.binary_erosion(truth > 0, iterations=2), truth, 0)
    pred[pred == 1] = 0
    rr, cc = disk((5, 5), 4, shape=truth.shape)
    pred[rr, cc] = pred.max() + 1
    s = score_segmentation(pred, truth, 0.5)
    ref = 2 * s.tp / (s.n_pred + s.n_true)
    assert attempt(me.f1_at_iou, pred, truth, 0.5) == pytest.approx(ref)


def test_4_circularity():
    assert attempt(me.circularity, np.pi * 10**2, 2 * np.pi * 10) == pytest.approx(1.0)
    assert me.circularity(100.0, 40.0) == pytest.approx(np.pi / 4)  # a square


def test_5_integrated_intensity_localbg():
    h, w = 100, 300
    labels = np.zeros((h, w), np.int32)
    for i, cx in enumerate((50, 150, 250), start=1):
        labels[ellipse(50, cx, 12, 9, shape=(h, w))] = i
    img = np.linspace(100, 400, w)[None, :].repeat(h, 0) + np.where(labels > 0, 250.0, 0.0)
    ref = measure_nuclei(labels, img).set_index("label")["intensity_integrated_localbg"]
    for lab in (1, 2, 3):
        mine = attempt(me.integrated_intensity_localbg, img, labels, lab)
        assert mine == pytest.approx(ref[lab], rel=0.02)


def test_6_g1_g2_peaks():
    rng = np.random.default_rng(0)
    g1 = rng.normal(1000, 60, 1500)
    s = rng.uniform(1000, 2000, 600)
    g2 = rng.normal(2000, 120, 500)
    lo, hi = attempt(me.g1_g2_peaks, np.concatenate([g1, s, g2]))
    assert lo == pytest.approx(1000, rel=0.05)
    assert hi == pytest.approx(2000, rel=0.06)
