import numpy as np

from bioimage_engine.benchmark import run_benchmark, score_image
from bioimage_engine.datasets import AnnotatedImage, decode_colour_mask
from bioimage_engine.evaluate import average_precision, score_segmentation
from bioimage_engine.synthetic import make_nuclei_image


def test_decode_colour_mask_separates_touching_and_same_colour_objects():
    m = np.zeros((10, 12), np.uint8)
    m[1:4, 1:4] = 1  # nucleus A, colour 1
    m[1:4, 4:7] = 2  # nucleus B touches A, different colour
    m[6:9, 8:11] = 1  # nucleus C, colour 1 again but separate
    rgba = np.stack([m, m, m, np.full_like(m, 255)], axis=-1)
    lab = decode_colour_mask(rgba)
    assert lab.dtype == np.int32
    assert len(np.unique(lab)) - 1 == 3
    assert lab[2, 2] != lab[2, 5] and lab[2, 2] != lab[7, 9]
    assert (lab == 0).sum() == (m == 0).sum()


def test_score_image_agrees_with_score_segmentation():
    s = make_nuclei_image(shape=(200, 200), n_nuclei=20, seed=3)
    pred = np.roll(s.labels, 2, axis=1)  # imperfect prediction
    r = score_image("x", pred, s.labels).row()
    ref = score_segmentation(pred, s.labels, 0.5)
    assert (r["tp"], r["fp"], r["fn"]) == (ref.tp, ref.fp, ref.fn)
    assert np.isclose(r["ap"], average_precision(pred, s.labels))
    assert np.isclose(r["mean_iou"], ref.mean_matched_iou)


def test_perfect_prediction_and_pooling():
    imgs = [AnnotatedImage(f"s{i}", s.image, s.labels, "test", "synthetic")
            for i, s in enumerate(make_nuclei_image(shape=(150, 150), n_nuclei=8, seed=i)
                                  for i in range(2))]
    res = run_benchmark(imgs)
    pooled = res.pooled()
    assert pooled["n_images"] == 2
    assert pooled["n_true"] == sum(r.n_true for r in res.images)
    # perfect labels score 1 against themselves
    r = score_image("p", imgs[0].labels, imgs[0].labels).row()
    assert r["f1"] == 1.0 and r["ap"] == 1.0 and r["count_error"] == 0


def test_empty_image_scores():
    z = np.zeros((20, 20), np.int32)
    r = score_image("empty", z, z).row()
    assert r["f1"] == 1.0 and r["count_error"] == 0
