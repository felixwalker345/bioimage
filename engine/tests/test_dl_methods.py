"""Deep-learning methods. Running a model is slow and needs the optional 'ml' extra, so
those tests run only with BIOIMAGE_ML_TESTS=1 (see README)."""

import os

import numpy as np
import pytest

from bioimage_engine.evaluate import score_segmentation
from bioimage_engine.methods import METHODS, get_method
from bioimage_engine.synthetic import make_nuclei_image

ML = os.environ.get("BIOIMAGE_ML_TESTS") == "1"


def test_registry_lists_all_methods_with_param_models():
    assert {"classical-watershed", "stardist", "cellpose"} <= set(METHODS)
    for m in METHODS.values():
        m.Params()  # defaults are valid
        assert isinstance(getattr(m, "available", True), bool)


@pytest.mark.skipif(not ML, reason="set BIOIMAGE_ML_TESTS=1 with the 'ml' extra installed")
@pytest.mark.parametrize("name", ["stardist", "cellpose"])
def test_dl_method_segments_synthetic_nuclei(name):
    s = make_nuclei_image(shape=(256, 320), n_nuclei=20, seed=1)
    m = get_method(name)
    r = m.run(s.image, m.Params())
    assert r.labels.dtype == np.int32 and r.labels.shape == s.image.shape
    assert score_segmentation(r.labels, s.labels).f1 > 0.8
