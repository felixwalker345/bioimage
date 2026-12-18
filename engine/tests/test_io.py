"""Tests for image loading. All test images are synthetic and generated here."""

import io

import imageio.v3 as iio
import numpy as np
import pytest
import tifffile

from bioimage_engine.io import (
    ImageLoadError,
    load_image,
    load_image_bytes,
    safe_filename,
    to_tczyx,
    with_calibration,
)

rng = np.random.default_rng(0)


def png_bytes(arr):
    b = io.BytesIO()
    iio.imwrite(b, arr, extension=".png")
    return b.getvalue()


def tiff_bytes(arr, **kw):
    b = io.BytesIO()
    tifffile.imwrite(b, arr, **kw)
    return b.getvalue()


def test_png_8bit_greyscale_preserves_values():
    arr = rng.integers(0, 256, (40, 50), dtype=np.uint8)
    img = load_image_bytes(png_bytes(arr), "a.png")
    m = img.metadata
    assert m.format == "png"
    assert m.shape_tczyx == (1, 1, 1, 40, 50)
    assert m.dtype == "uint8" and m.bit_depth == 8
    np.testing.assert_array_equal(img.plane(), arr)
    assert not m.calibration.is_calibrated and m.calibration.unit == "px"


def test_png_16bit_preserves_full_precision():
    arr = rng.integers(0, 65536, (30, 30), dtype=np.uint16)
    img = load_image_bytes(png_bytes(arr), "a.png")
    assert img.metadata.dtype == "uint16"
    np.testing.assert_array_equal(img.plane(), arr)


def test_png_rgb_kept_as_three_channels():
    arr = rng.integers(0, 256, (20, 20, 3), dtype=np.uint8)
    img = load_image_bytes(png_bytes(arr), "rgb.png")
    assert img.metadata.is_rgb
    assert img.metadata.size_c == 3
    assert img.metadata.channel_names == ["Red", "Green", "Blue"]
    np.testing.assert_array_equal(img.plane(channel=1), arr[..., 1])


def test_png_rgb_with_identical_channels_becomes_greyscale():
    g = rng.integers(0, 256, (20, 20), dtype=np.uint8)
    img = load_image_bytes(png_bytes(np.stack([g, g, g], -1)), "grey.png")
    assert not img.metadata.is_rgb and img.metadata.size_c == 1
    np.testing.assert_array_equal(img.plane(), g)


def test_png_rgba_alpha_dropped():
    arr = rng.integers(0, 256, (20, 20, 4), dtype=np.uint8)
    arr[..., 3] = 255
    img = load_image_bytes(png_bytes(arr), "rgba.png")
    assert img.metadata.size_c == 3


def test_jpeg_loads_with_lossy_warning():
    arr = rng.integers(0, 256, (32, 32), dtype=np.uint8)
    b = io.BytesIO()
    iio.imwrite(b, arr, extension=".jpg")
    img = load_image_bytes(b.getvalue(), "a.jpg")
    assert img.metadata.format == "jpeg"
    assert any("lossy" in w for w in img.metadata.warnings)


def test_tiff_16bit_single_plane():
    arr = rng.integers(0, 4096, (64, 48), dtype=np.uint16)
    img = load_image_bytes(tiff_bytes(arr), "a.tif")
    m = img.metadata
    assert m.format == "tiff" and m.dtype == "uint16"
    assert m.value_max == arr.max()
    np.testing.assert_array_equal(img.plane(), arr)


def test_generic_tiff_resolution_is_not_used_as_calibration():
    arr = np.zeros((10, 10), np.uint8)
    img = load_image_bytes(tiff_bytes(arr, resolution=(72, 72)), "dpi.tif")
    assert not img.metadata.calibration.is_calibrated
    assert any("resolution tag" in w for w in img.metadata.warnings)


def test_multipage_tiff_is_z_stack():
    arr = rng.integers(0, 255, (5, 16, 16), dtype=np.uint8)
    img = load_image_bytes(tiff_bytes(arr), "stack.tif")
    t, c, z, y, x = img.metadata.shape_tczyx
    assert (y, x) == (16, 16)
    assert z == 5 and any("unlabelled" in w for w in img.metadata.warnings)
    assert t * c * z == 5
    planes = [img.data[i // (c * z), (i // z) % c, i % z] for i in range(5)]
    np.testing.assert_array_equal(np.stack(planes), arr)


def test_imagej_tiff_calibration_read():
    arr = rng.integers(0, 255, (3, 20, 20), dtype=np.uint16)
    data = tiff_bytes(
        arr, imagej=True, resolution=(1 / 0.325, 1 / 0.325),
        metadata={"axes": "ZYX", "unit": "um"},
    )
    img = load_image_bytes(data, "ij.tif")
    cal = img.metadata.calibration
    assert img.metadata.format == "imagej-tiff"
    assert cal.source == "imagej"
    assert cal.pixel_size_x == pytest.approx(0.325, rel=1e-5)
    assert img.metadata.size_z == 3


def test_ome_tiff_calibration_channels_and_axes():
    arr = rng.integers(0, 1000, (2, 3, 24, 32), dtype=np.uint16)  # C Z Y X
    b = io.BytesIO()
    with tifffile.TiffWriter(b, ome=True) as tw:
        tw.write(
            arr, photometric="minisblack",
            metadata={
                "axes": "CZYX",
                "PhysicalSizeX": 0.65, "PhysicalSizeXUnit": "µm",
                "PhysicalSizeY": 650, "PhysicalSizeYUnit": "nm",
                "Channel": {"Name": ["DAPI", "GFP"]},
            },
        )
    img = load_image_bytes(b.getvalue(), "x.ome.tif")
    m = img.metadata
    assert m.format == "ome-tiff"
    assert m.shape_tczyx == (1, 2, 3, 24, 32)
    assert m.channel_names == ["DAPI", "GFP"]
    assert m.calibration.source == "ome"
    assert m.calibration.pixel_size_x == pytest.approx(0.65)
    assert m.calibration.pixel_size_y == pytest.approx(0.65)  # 650 nm converted
    np.testing.assert_array_equal(img.plane(channel=1, z=2), arr[1, 2])


def test_ome_implausible_pixel_size_rejected():
    arr = np.zeros((10, 10), np.uint16)
    b = io.BytesIO()
    tifffile.imwrite(b, arr, ome=True, metadata={"axes": "YX", "PhysicalSizeX": 5000,
                                                 "PhysicalSizeY": 5000})
    img = load_image_bytes(b.getvalue(), "bad.ome.tif")
    assert not img.metadata.calibration.is_calibrated
    assert any("plausible" in w for w in img.metadata.warnings)


def test_format_detected_from_content_not_extension():
    arr = np.zeros((10, 10), np.uint8)
    img = load_image_bytes(png_bytes(arr), "misnamed.tif")
    assert img.metadata.format == "png"


@pytest.mark.parametrize("payload", [b"", b"hello world", b"%PDF-1.4 ..."])
def test_unsupported_or_empty_files_raise(payload):
    with pytest.raises(ImageLoadError):
        load_image_bytes(payload, "x")


def test_truncated_tiff_raises_clean_error():
    data = tiff_bytes(rng.integers(0, 255, (100, 100), dtype=np.uint8))
    with pytest.raises(ImageLoadError):
        load_image_bytes(data[:200], "broken.tif")


def test_plane_index_out_of_range():
    img = load_image_bytes(png_bytes(np.zeros((5, 5), np.uint8)), "a.png")
    with pytest.raises(IndexError):
        img.plane(channel=1)


def test_to_tczyx_orders_axes():
    data = np.zeros((4, 5, 3))  # Y X S
    out = to_tczyx(data, "YXS")
    assert out.shape == (1, 3, 1, 4, 5)
    with pytest.raises(ImageLoadError):
        to_tczyx(np.zeros((2, 4, 5)), "QYX")  # unknown axis of size >1


def test_user_calibration():
    img = load_image_bytes(png_bytes(np.zeros((5, 5), np.uint8)), "a.png")
    cal = with_calibration(img, 0.5).metadata.calibration
    assert cal.source == "user" and cal.unit == "µm"
    assert not img.metadata.calibration.is_calibrated  # original unchanged
    with pytest.raises(ValueError):
        with_calibration(img, 0)


def test_load_from_path(tmp_path):
    p = tmp_path / "a.tif"
    tifffile.imwrite(p, np.ones((8, 8), np.uint16))
    assert load_image(p).metadata.filename == "a.tif"


def test_metadata_to_dict_is_json_serialisable():
    import json

    img = load_image_bytes(png_bytes(np.zeros((5, 5), np.uint8)), "a.png")
    d = img.metadata.to_dict()
    json.dumps(d)
    assert d["calibration"]["unit"] == "px" and d["width"] == 5


@pytest.mark.parametrize("name,expected", [
    ("../../etc/passwd", "passwd"), ("C:\\x\\cells.tif", "cells.tif"),
    ("my image (1).png", "my_image_1_.png"), ("", "image"),
])
def test_safe_filename(name, expected):
    assert safe_filename(name) == expected
