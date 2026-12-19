"""Segmentation methods behind one interface, and a registry of them.

Every method takes one 2D plane (original values) and a parameter model, and returns a
:class:`~bioimage_engine.segmentation.SegmentationResult` whose ``labels`` image is the
only thing the rest of BioImage relies on. A deep-learning method (Cellpose, StarDist)
can therefore be added later as another entry in ``METHODS`` without changing the API
or the user interface.
"""

from __future__ import annotations

from typing import ClassVar, Protocol

import numpy as np
from pydantic import BaseModel

from .detection import DetectionParams, detect_nuclei
from .preprocess import PreprocessParams, preprocess
from .segmentation import (
    SegmentationParams,
    SegmentationResult,
    segmentation_warnings,
    watershed_from_detection,
)


class SegmentationMethod(Protocol):
    name: ClassVar[str]
    title: ClassVar[str]
    description: ClassVar[str]
    Params: ClassVar[type[BaseModel]]

    def run(self, plane: np.ndarray, params: BaseModel) -> SegmentationResult: ...


class ClassicalWatershedParams(BaseModel):
    preprocess: PreprocessParams = PreprocessParams()
    detection: DetectionParams = DetectionParams()
    segmentation: SegmentationParams = SegmentationParams()


class ClassicalWatershed:
    name = "classical-watershed"
    title = "Classical: threshold + marker-controlled watershed"
    description = (
        "Preprocess, threshold to a foreground mask, place one seed per nucleus at "
        "distance-transform (or intensity) maxima, then split the mask between seeds with "
        "a watershed. Fast, transparent, no training data; struggles with very dim, "
        "irregular or heavily clustered nuclei."
    )
    Params = ClassicalWatershedParams

    def run(self, plane: np.ndarray, params: ClassicalWatershedParams) -> SegmentationResult:
        processed, inter = preprocess(plane, params.preprocess)
        det = detect_nuclei(processed, params.detection)
        labels, landscape = watershed_from_detection(processed, det, params.segmentation)
        intermediates = {"processed": processed, "mask": det.mask, "seed_map": det.seed_map,
                         "landscape": landscape, **inter}
        # Detection warnings about borders are superseded by per-region ones below.
        warnings = [w for w in det.warnings if "touch the image border" not in w]
        warnings += segmentation_warnings(labels, params.detection.min_area)
        return SegmentationResult(labels, det.seeds, intermediates, warnings, det.threshold)


def _all_methods() -> tuple:
    from .dl_methods import CellposeMethod, StarDistMethod

    return (ClassicalWatershed, StarDistMethod, CellposeMethod)


# Deep-learning methods are always listed; they raise a clear error when run without the
# optional packages installed (see dl_methods).
METHODS: dict[str, SegmentationMethod] = {m.name: m() for m in _all_methods()}


def get_method(name: str) -> SegmentationMethod:
    try:
        return METHODS[name]
    except KeyError:
        raise ValueError(f"Unknown method {name!r}. Available: {', '.join(METHODS)}") from None
