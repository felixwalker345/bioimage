import numpy as np

from bioimage_engine.overlay import label_colors, labels_overlay_rgba, mask_overlay_rgba


def test_label_overlay_colours_and_edges():
    labels = np.zeros((20, 20), np.int32)
    labels[2:10, 2:10] = 1
    labels[2:10, 10:18] = 2
    rgba = labels_overlay_rgba(labels)
    assert rgba.shape == (20, 20, 4)
    assert rgba[0, 0, 3] == 0  # background transparent
    assert rgba[5, 5, 3] == 90 and rgba[2, 5, 3] == 255  # fill and edge
    assert not np.array_equal(rgba[5, 5, :3], rgba[5, 15, :3])
    assert labels_overlay_rgba(labels, outlines_only=True)[5, 5, 3] == 0
    assert label_colors(3).shape == (4, 3)


def test_mask_overlay():
    m = np.zeros((5, 5), bool)
    m[1:4, 1:4] = True
    rgba = mask_overlay_rgba(m)
    assert rgba[2, 2, 3] == 70 and rgba[1, 1, 3] == 255 and rgba[0, 0, 3] == 0


def test_annotated_rgb():
    from bioimage_engine.overlay import annotated_rgb

    plane = np.random.default_rng(0).integers(0, 4000, (30, 30)).astype(np.uint16)
    labels = np.zeros((30, 30), np.int32)
    labels[5:15, 5:15] = 1
    rgb = annotated_rgb(plane, labels)
    assert rgb.shape == (30, 30, 3) and rgb.dtype == np.uint8
    assert not (rgb[5, 10, 0] == rgb[5, 10, 1] == rgb[5, 10, 2])  # coloured outline
