"""Pretrained deep-learning segmentation methods (Phase 6): StarDist and Cellpose-SAM.

Both are optional: install with ``uv sync --extra ml``. They plug into the same
``SegmentationMethod`` interface as the classical method, so measurement, overlays,
export and benchmarking work unchanged.

Neither model is trained here. Both are used exactly as published, with their default
thresholds, on the original image plane:

* **StarDist** ``2D_versatile_fluo`` (Schmidt et al. 2018, MICCAI; code BSD-3). Predicts,
  for every pixel, the probability of being near a nucleus centre and the distance to
  the boundary along 32 rays; overlapping star-convex polygons are pruned by non-maximum
  suppression. Trained on a subset of the Data Science Bowl 2018 images.
* **Cellpose-SAM** ``cpsam_v2`` (Pachitariu, Rariden, Stringer 2025; code BSD-3, model
  weights trained on data including CC-BY-NC datasets: non-commercial use). A
  transformer predicts flow fields that point to each cell's centre; pixels are grouped
  by following the flows.

Models are loaded once per process and cached.
"""

from __future__ import annotations

from functools import cache
from typing import ClassVar

import numpy as np
from pydantic import BaseModel, Field

from .segmentation import SegmentationResult, segmentation_warnings


def _require(module: str, extra: str = "ml"):
    try:
        return __import__(module)
    except ImportError as e:  # pragma: no cover - depends on environment
        raise RuntimeError(
            f"This method needs the optional '{module}' package. "
            f"Install it with: uv sync --extra {extra}"
        ) from e


def _centroids(labels: np.ndarray) -> np.ndarray:
    from scipy import ndimage as ndi

    n = int(labels.max())
    if n == 0:
        return np.zeros((0, 2))
    return np.array(ndi.center_of_mass(np.ones_like(labels), labels, range(1, n + 1)))


def _finish(labels: np.ndarray, min_area: int) -> SegmentationResult:
    from skimage.segmentation import relabel_sequential

    labels = relabel_sequential(labels.astype(np.int32))[0]
    return SegmentationResult(labels, _centroids(labels), {}, segmentation_warnings(labels,
                                                                                    min_area))


# --- StarDist -----------------------------------------------------------------------

class StarDistParams(BaseModel):
    model: str = Field("2D_versatile_fluo", description="Pretrained StarDist model name.")
    prob_thresh: float | None = Field(
        None, ge=0, le=1,
        description="Minimum object probability. Empty = the model's own tuned value.")
    nms_thresh: float | None = Field(
        None, ge=0, le=1,
        description="Overlap allowed between candidate polygons before the weaker is "
                    "removed. Empty = the model's own value.")
    norm_low: float = Field(1.0, description="Lower percentile for intensity normalisation.")
    norm_high: float = Field(99.8, description="Upper percentile for intensity normalisation.")


@cache
def _stardist_model(name: str):
    _require("stardist")
    from stardist.models import StarDist2D

    return StarDist2D.from_pretrained(name)


def _installed(module: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(module) is not None


class StarDistMethod:
    name: ClassVar[str] = "stardist"
    title: ClassVar[str] = "StarDist (pretrained, deep learning)"
    description: ClassVar[str] = (
        "Pretrained neural network that describes each nucleus as a star-convex polygon. "
        "Good at separating touching round nuclei; assumes star-convex shapes. Trained on "
        "Data Science Bowl 2018 images (some BBBC039 images are among them)."
    )
    Params = StarDistParams

    @property
    def available(self) -> bool:
        return _installed("stardist") and _installed("tensorflow")

    def run(self, plane: np.ndarray, params: StarDistParams) -> SegmentationResult:
        from csbdeep.utils import normalize

        model = _stardist_model(params.model)
        img = normalize(plane.astype(np.float32), params.norm_low, params.norm_high)
        # Tile large images (StarDist's own heuristic; tiles overlap, and predictions are
        # stitched before non-maximum suppression). On a 2080 x 4176 image this gave a
        # label image identical to untiled prediction while peak memory for the
        # prediction fell from ~3.8 GB to ~0.35 GB (Phase 7 profiling).
        n_tiles = model._guess_n_tiles(img) if img.size > 1024 * 1024 else None
        labels, _ = model.predict_instances(img, prob_thresh=params.prob_thresh,
                                            nms_thresh=params.nms_thresh, n_tiles=n_tiles,
                                            verbose=False, show_tile_progress=False)
        return _finish(labels, 15)


# --- Cellpose-SAM -------------------------------------------------------------------

class CellposeParams(BaseModel):
    model: str = Field("cpsam_v2", description="Pretrained Cellpose model name.")
    flow_threshold: float = Field(
        0.4, ge=0, description="Maximum allowed error of the flows for a mask to be kept; "
                               "higher keeps more (and worse) masks.")
    cellprob_threshold: float = Field(
        0.0, description="Pixels with cell probability (logit) above this are foreground; "
                         "lower finds more, dimmer objects.")
    min_size: int = Field(15, ge=0, description="Masks smaller than this (px) are removed.")


@cache
def _cellpose_model(name: str):
    _require("cellpose")
    from cellpose import models

    return models.CellposeModel(gpu=False, pretrained_model=name)


class CellposeMethod:
    name: ClassVar[str] = "cellpose"
    title: ClassVar[str] = "Cellpose-SAM (pretrained, deep learning)"
    description: ClassVar[str] = (
        "Pretrained generalist network predicting flows towards each object's centre. "
        "Most accurate method in our tests, and the only one that kept its accuracy on "
        "large nuclei (VALIDATION.md). Slow without a GPU: about 10-15 s per image here, "
        "plus about a minute to load the model on the first run. Model weights are for "
        "non-commercial use."
    )
    Params = CellposeParams

    @property
    def available(self) -> bool:
        return _installed("cellpose") and _installed("torch")

    def run(self, plane: np.ndarray, params: CellposeParams) -> SegmentationResult:
        model = _cellpose_model(params.model)
        labels, *_ = model.eval(plane.astype(np.float32), flow_threshold=params.flow_threshold,
                                cellprob_threshold=params.cellprob_threshold,
                                min_size=params.min_size)
        return _finish(labels, params.min_size)
