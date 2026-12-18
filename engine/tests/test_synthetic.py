import numpy as np

from bioimage_engine.synthetic import make_nuclei_image


def test_synthetic_is_reproducible_and_labelled():
    a = make_nuclei_image(seed=3)
    b = make_nuclei_image(seed=3)
    np.testing.assert_array_equal(a.image, b.image)
    assert a.image.dtype == np.uint16
    assert len(np.unique(a.labels)) - 1 == a.params["n_placed"] > 10


def test_nuclei_brighter_than_background():
    s = make_nuclei_image(seed=1)
    assert s.image[s.labels > 0].mean() > 3 * s.image[s.labels == 0].mean()
