import imageio.v3 as iio
import numpy as np
import pytest

from bioimage_engine.display import display_window, encode_png, to_display_uint8


def test_full_range_maps_min_to_0_and_max_to_255():
    plane = np.array([[100, 200], [300, 1100]], np.uint16)
    w = display_window(plane, "full-range")
    out = to_display_uint8(plane, w)
    assert out.dtype == np.uint8
    assert out.min() == 0 and out.max() == 255


def test_percentile_ignores_hot_pixel():
    plane = np.full((100, 100), 1000, np.uint16)
    plane[:50] = 2000
    plane[0, 0] = 65535  # one saturated hot pixel
    w = display_window(plane, "percentile", 0.5, 99.5)
    assert w.high == pytest.approx(2000)


def test_dtype_range():
    plane = np.array([[0, 4095]], np.uint16)
    w = display_window(plane, "dtype-range")
    assert (w.low, w.high) == (0, 65535)
    assert to_display_uint8(plane, w).max() == 16  # 12-bit data in a 16-bit container


def test_flat_image_does_not_divide_by_zero():
    plane = np.full((4, 4), 7, np.uint8)
    out = to_display_uint8(plane, display_window(plane))
    assert np.all(out == 0)


def test_display_does_not_modify_original():
    plane = np.arange(16, dtype=np.uint16).reshape(4, 4)
    before = plane.copy()
    to_display_uint8(plane, display_window(plane))
    np.testing.assert_array_equal(plane, before)


def test_float_with_nan():
    plane = np.array([[0.0, np.nan], [0.5, 1.0]])
    out = to_display_uint8(plane, display_window(plane, "full-range"))
    assert out[0, 1] == 0 and out[1, 1] == 255


def test_png_roundtrip():
    arr = np.arange(256, dtype=np.uint8).reshape(16, 16)
    np.testing.assert_array_equal(iio.imread(encode_png(arr)), arr)


def test_bad_percentiles():
    with pytest.raises(ValueError):
        display_window(np.zeros((2, 2)), "percentile", 90, 10)
