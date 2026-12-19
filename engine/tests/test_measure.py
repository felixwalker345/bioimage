"""Measurement tests on shapes of known geometry (all synthetic)."""

import numpy as np
import pytest
from skimage.draw import disk, ellipse

from bioimage_engine.io import Calibration
from bioimage_engine.measure import FEATURES, column_units, measure_nuclei, summarise


def one(shape_fn, size=(200, 200), value=100.0, background=10.0, dtype=np.float64):
    labels = np.zeros(size, np.int32)
    rr, cc = shape_fn()
    labels[rr, cc] = 1
    img = np.full(size, background, dtype)
    img[labels == 1] = value
    return labels, img


@pytest.mark.parametrize("r", [12, 20, 40])
def test_disc_area_perimeter_circularity(r):
    labels, img = one(lambda: disk((100, 100), r + 0.5))
    row = measure_nuclei(labels, img).iloc[0]
    true_r = r + 0.5
    assert row["area"] == pytest.approx(np.pi * true_r**2, rel=0.02)
    assert row["perimeter"] == pytest.approx(2 * np.pi * true_r, rel=0.02)
    assert row["circularity"] == pytest.approx(1.0, abs=0.03)
    assert row["eccentricity"] < 0.1 and row["aspect_ratio"] == pytest.approx(1, abs=0.05)
    assert row["solidity"] > 0.95 and row["convexity"] == pytest.approx(1, abs=0.02)
    assert row["centroid_x"] == pytest.approx(100) and row["centroid_y"] == pytest.approx(100)


def test_small_disc_circularity_bias_is_documented():
    """Known limitation: circularity is biased (>1) for very small objects."""
    labels, img = one(lambda: disk((50, 50), 3.5), size=(100, 100))
    assert measure_nuclei(labels, img).iloc[0]["circularity"] > 1.02


def test_ellipse_axes_and_eccentricity():
    a, b = 40, 20  # semi-axes
    labels, img = one(lambda: ellipse(100, 100, a, b))  # major axis along rows (y)
    row = measure_nuclei(labels, img).iloc[0]
    assert row["major_axis_length"] == pytest.approx(2 * a, rel=0.02)
    assert row["minor_axis_length"] == pytest.approx(2 * b, rel=0.03)
    assert row["aspect_ratio"] == pytest.approx(2.0, rel=0.03)
    assert row["eccentricity"] == pytest.approx(np.sqrt(1 - (b / a) ** 2), abs=0.01)
    assert abs(row["orientation_deg"]) < 2
    assert row["feret_diameter_max"] == pytest.approx(2 * a, rel=0.03)


def test_square_extent_and_concave_solidity():
    labels, img = one(lambda: np.mgrid[50:90, 50:90].reshape(2, -1))
    row = measure_nuclei(labels, img).iloc[0]
    assert row["extent"] == 1.0 and row["solidity"] == pytest.approx(1.0)
    # L shape: concave
    labels = np.zeros((100, 100), np.int32)
    labels[10:60, 10:30] = 1
    labels[40:60, 10:60] = 1
    row = measure_nuclei(labels, np.ones((100, 100))).iloc[0]
    assert row["solidity"] < 0.8 and row["convexity"] < 0.95


def test_intensity_measurements_use_raw_values():
    labels, img = one(lambda: disk((100, 100), 10.5), value=100.0, background=10.0)
    row = measure_nuclei(labels, img).iloc[0]
    assert row["intensity_mean"] == 100 and row["intensity_std"] == 0
    assert row["intensity_integrated"] == pytest.approx(100 * row["area"])
    assert row["intensity_integrated_bgsub"] == pytest.approx(90 * row["area"])


def test_saturation_detected_for_integer_images():
    labels, img = one(lambda: disk((50, 50), 8), size=(100, 100), value=65535,
                      background=100, dtype=np.uint16)
    row = measure_nuclei(labels, img).iloc[0]
    assert row["saturated_fraction"] == 1.0


def test_border_flag_and_nearest_neighbour():
    labels = np.zeros((100, 100), np.int32)
    labels[0:10, 40:50] = 1  # touches top edge
    labels[45:55, 45:55] = 2
    labels[45:55, 75:85] = 3
    df = measure_nuclei(labels, np.ones((100, 100))).set_index("label")
    assert df.loc[1, "touches_border"] and not df.loc[2, "touches_border"]
    assert df.loc[2, "nearest_neighbour_distance"] == pytest.approx(30)


def test_micrometre_columns_only_when_calibrated():
    labels, img = one(lambda: disk((100, 100), 20.5))
    assert "area_um2" not in measure_nuclei(labels, img).columns
    df = measure_nuclei(labels, img, Calibration(0.5, 0.5, "user"))
    assert df["area_um2"].iloc[0] == pytest.approx(df["area"].iloc[0] * 0.25)
    assert df["perimeter_um"].iloc[0] == pytest.approx(df["perimeter"].iloc[0] * 0.5)
    units = column_units(df)
    assert units["area_um2"] == "µm²" and units["area"] == "px²"
    # anisotropic pixels: no conversion
    assert "area_um2" not in measure_nuclei(labels, img, Calibration(0.5, 0.6, "ome")).columns


def test_empty_labels():
    df = measure_nuclei(np.zeros((10, 10), np.int32), np.zeros((10, 10)))
    assert len(df) == 0 and list(df.columns) == list(FEATURES)
    s = summarise(df, (10, 10))
    assert s["count"] == 0 and s["features"]["area"] is None


def test_summary_excludes_border_from_shape_stats_and_reports_density():
    labels = np.zeros((100, 100), np.int32)
    labels[0:10, 0:10] = 1  # border, area 100
    labels[40:50, 40:50] = 2  # area 100
    labels[60:80, 60:80] = 3  # area 400
    df = measure_nuclei(labels, np.ones((100, 100)))
    s = summarise(df, (100, 100), Calibration(1.0, 1.0, "user"))
    assert s["count"] == 3 and s["count_interior"] == 2 and s["count_touching_border"] == 1
    assert s["features"]["area"]["mean"] == pytest.approx(250)  # border object excluded
    assert s["features"]["intensity_mean"]["n"] == 3  # intensity uses all
    assert s["density_per_mm2"] == pytest.approx(3 / (100 * 100 / 1e6))
    assert "clark_evans_R" in s


def test_clark_evans_regular_grid_above_one():
    labels = np.zeros((200, 200), np.int32)
    k = 1
    for y in range(20, 200, 40):
        for x in range(20, 200, 40):
            labels[y - 3:y + 3, x - 3:x + 3] = k
            k += 1
    s = summarise(measure_nuclei(labels, np.ones((200, 200))), (200, 200))
    assert s["clark_evans_R"] > 1.5  # regular spacing


def test_every_segmented_nucleus_has_a_record():
    """Phase 4 acceptance: one measurement row per label."""
    from bioimage_engine.methods import ClassicalWatershedParams, get_method
    from bioimage_engine.synthetic import make_nuclei_image

    s = make_nuclei_image((256, 320), 25, seed=5)
    r = get_method("classical-watershed").run(s.image, ClassicalWatershedParams())
    df = measure_nuclei(r.labels, s.image)
    assert sorted(df["label"]) == list(range(1, r.n_objects + 1))
    assert df[["area", "perimeter", "intensity_mean"]].notna().all().all()


def test_qc_flags_mark_small_large_irregular_and_border():
    from bioimage_engine.measure import qc_flags

    lab = np.zeros((120, 200), np.int32)
    k = 1
    for c in range(10, 130, 24):  # five normal 12x12 squares
        lab[20:32, c:c + 12] = k
        k += 1
    lab[60:63, 10:13] = k  # tiny
    k += 1
    lab[60:100, 40:80] = k  # huge
    k += 1
    lab[60:90, 100:130] = k  # L-shape: irregular
    lab[60:84, 106:130] = 0
    k += 1
    lab[105:120, 180:200] = k  # touches border
    df = measure_nuclei(lab, np.full(lab.shape, 100, np.uint16), None)
    f = dict(zip(df["label"], df["qc_flags"], strict=True))
    assert f[1] == ""
    assert "small" in f[6] and "large" in f[7]
    assert "irregular" in f[8] and "border" in f[9]
    assert qc_flags(df).equals(df["qc_flags"])


def test_local_background_follows_an_additive_ramp():
    # flat discs of known total signal on a background that rises left to right
    from skimage.draw import disk

    from bioimage_engine.measure import background_unevenness, local_background

    h, w = 120, 400
    ramp = np.linspace(100, 500, w)[None, :].repeat(h, 0)
    labels = np.zeros((h, w), np.int32)
    for i, cx in enumerate(range(40, 400, 80), start=1):
        labels[disk((60, cx), 12, shape=(h, w))] = i
    img = ramp + np.where(labels > 0, 300.0, 0.0)
    df = measure_nuclei(labels, img.astype(np.float32))
    true_signal = 300.0 * df["area"]
    # the global median misses the local offset; the ring recovers it
    assert (df["intensity_integrated_localbg"] - true_signal).abs().max() < 0.02 * true_signal.max()
    assert (df["intensity_integrated_bgsub"] - true_signal).abs().max() > 0.3 * true_signal.max()
    lbg = local_background(img, labels, global_bg=0.0)
    assert background_unevenness(lbg, 300.0) > 0.5


def test_local_background_falls_back_when_crowded():
    from bioimage_engine.measure import local_background

    labels = np.ones((30, 30), np.int32)  # one nucleus filling the image: no free ring
    assert local_background(np.zeros((30, 30)), labels, global_bg=7.0) == {1: 7.0}
