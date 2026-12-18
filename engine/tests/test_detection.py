"""Detection tests on SYNTHETIC images with exact ground truth."""

import numpy as np
import pytest
from skimage.draw import disk

from bioimage_engine.detection import DetectionParams, detect_nuclei
from bioimage_engine.evaluate import score_detection
from bioimage_engine.preprocess import PreprocessParams, preprocess
from bioimage_engine.synthetic import make_nuclei_image


def two_touching_discs():
    img = np.zeros((60, 100))
    truth = np.zeros((60, 100), int)
    for i, cx in enumerate((35, 60), start=1):  # radius 14, centres 25 px apart: overlap
        rr, cc = disk((30, cx), 14)
        img[rr, cc] = 1000
        truth[rr, cc] = i
    return img, truth


def test_preprocess_keeps_intensity_units_and_original():
    plane = np.full((50, 50), 1234, np.uint16)
    before = plane.copy()
    out, _ = preprocess(plane, PreprocessParams(denoise="gaussian", denoise_size=2))
    assert out.dtype == np.float64
    assert out.mean() == pytest.approx(1234)
    np.testing.assert_array_equal(plane, before)


def test_opening_background_removes_gradient_but_keeps_nuclei():
    yy, xx = np.mgrid[0:100, 0:100]
    gradient = 100 + 5.0 * xx
    img = gradient.copy()
    rr, cc = disk((50, 50), 8)
    img[rr, cc] += 500
    out, inter = preprocess(img, PreprocessParams(background="opening", background_radius=15,
                                                  denoise="none"))
    # Exact for a linear ramp more than 2 radii from the image edge (border effect documented)
    assert np.abs(out[10:20, 35:65]).max() < 1e-9
    assert out[50, 50] == pytest.approx(500, rel=0.05)  # background under nucleus is estimated
    assert "background" in inter


@pytest.mark.parametrize("method", ["gaussian", "median"])
def test_denoising_reduces_noise(method):
    rng = np.random.default_rng(0)
    noisy = 100 + rng.normal(0, 10, (100, 100))
    out, _ = preprocess(noisy, PreprocessParams(denoise=method, denoise_size=2))
    assert out.std() < noisy.std() / 2


def test_touching_discs_give_one_blob_two_seeds():
    img, truth = two_touching_discs()
    r = detect_nuclei(img, DetectionParams(opening_radius=0, min_seed_distance=5))
    assert r.n_components == 1
    score = score_detection(r.seeds, truth)
    assert (score.hit, score.missed, score.split, score.background_seeds) == (2, 0, 0, 0)
    assert any("more than one seed" in w for w in r.warnings)


def test_large_min_seed_distance_merges_touching_nuclei():
    """Documents the main failure mode: min distance larger than the nucleus spacing."""
    img, truth = two_touching_discs()
    r = detect_nuclei(img, DetectionParams(opening_radius=0, min_seed_distance=30))
    assert r.n_seeds == 1


def test_every_component_gets_a_seed():
    img = np.zeros((40, 40))
    img[5:8, 5:30] = 100  # thin flat bar: plateau in the distance map
    img[20:35, 20:35] = 100
    r = detect_nuclei(img, DetectionParams(opening_radius=0, min_area=5, seed_smoothing=0))
    assert set(r.seed_component.tolist()) == {1, 2}


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_synthetic_well_separated_detection(seed):
    s = make_nuclei_image((256, 320), 20, allow_touching=False, seed=seed)
    processed, _ = preprocess(s.image)
    score = score_detection(detect_nuclei(processed).seeds, s.labels)
    assert score.background_seeds == 0 and score.split == 0
    assert score.recall >= 0.95


def test_background_correction_helps_uneven_illumination():
    recalls = {}
    for bg in ("none", "opening"):
        hits = []
        for seed in range(3):
            s = make_nuclei_image((512, 640), 60, gradient=0.8, background=800, seed=seed)
            p, _ = preprocess(s.image, PreprocessParams(background=bg))
            hits.append(score_detection(detect_nuclei(p).seeds, s.labels).recall)
        recalls[bg] = np.mean(hits)
    assert recalls["opening"] > recalls["none"]


def test_threshold_methods_and_manual():
    img, _ = two_touching_discs()
    for m in ("otsu", "li", "triangle", "local"):
        assert detect_nuclei(img, DetectionParams(threshold_method=m)).n_seeds >= 1
    r = detect_nuclei(img, DetectionParams(threshold_method="manual", threshold_value=500))
    assert r.threshold == 500
    with pytest.raises(ValueError):
        detect_nuclei(img, DetectionParams(threshold_method="manual"))


def test_uniform_image_warns_and_finds_nothing():
    r = detect_nuclei(np.full((20, 20), 5.0))
    assert r.n_seeds == 0 and "uniform" in r.warnings[0]


def test_border_objects_flagged():
    img = np.zeros((40, 40))
    img[0:10, 10:20] = 100
    r = detect_nuclei(img, DetectionParams(opening_radius=0))
    assert any("touch the image border" in w for w in r.warnings)


def test_score_detection_counts():
    truth = np.zeros((10, 10), int)
    truth[0:5, 0:5] = 1
    truth[5:10, 5:10] = 2
    truth[0:3, 7:10] = 3
    seeds = np.array([[1, 1], [2, 2], [7, 7], [8, 1]])  # 1 split, 2 hit, 3 missed, 1 bg
    s = score_detection(seeds, truth)
    assert (s.hit, s.split, s.missed, s.background_seeds, s.extra_seeds_in_split) == (1, 1, 1, 1, 1)
    assert s.recall == pytest.approx(2 / 3)
    assert s.precision == pytest.approx(2 / 4)
