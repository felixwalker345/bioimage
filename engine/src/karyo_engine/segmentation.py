"""Segmentation: turning seeds into one labelled region per nucleus.

**Marker-controlled watershed.** Picture the image as a landscape. Each seed is a
spring; water rises from every spring at the same rate, and where water from two
springs would meet, a boundary ("watershed line") is drawn. The result assigns every
foreground pixel to exactly one seed.

Which landscape?

* ``distance``: the *negated* distance transform of the mask. Nucleus centres are deep
  basins, and the boundary between touching nuclei falls along the narrow "neck".
  This is shape-based and ignores intensity.
* ``intensity``: the *negated* (smoothed) intensity. Boundaries follow dim valleys
  between bright nuclei. Better when nuclei touch without a neck but have a darker
  gap between them; worse for textured nuclei.

Flooding is restricted to the foreground mask, so segmentation never adds pixels that
detection excluded; it only divides them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field
from scipy import ndimage as ndi
from skimage import filters, segmentation

from .detection import DetectionResult


class SegmentationParams(BaseModel):
    landscape: Literal["distance", "intensity"] = Field(
        "distance",
        description=(
            "Surface flooded by the watershed. distance: boundaries along narrow necks "
            "between touching nuclei (shape-based). intensity: boundaries along dim valleys "
            "between nuclei (needs a darker gap)."
        ),
    )
    compactness: float = Field(
        0.0, ge=0, le=100,
        description=(
            "0 gives the classical watershed. Larger values make regions grow more evenly "
            "from their seed (compact watershed), giving straighter, more regular boundaries."
        ),
    )
    intensity_smoothing: float = Field(
        1.0, ge=0, le=10,
        description="Gaussian sigma (px) applied to the intensity landscape.",
    )


@dataclass
class SegmentationResult:
    """Common output of every segmentation method.

    ``labels`` is the contract: int32, 0 = background, 1..N = one nucleus each.
    """

    labels: np.ndarray
    seeds: np.ndarray  # (N, 2) seeds that produced the regions, or empty
    intermediates: dict[str, np.ndarray] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    threshold: float | None = None

    @property
    def n_objects(self) -> int:
        return int(self.labels.max())


def border_labels(labels: np.ndarray) -> np.ndarray:
    """Sorted label ids of objects touching the image edge."""
    edge = np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])
    ids = np.unique(edge)
    return ids[ids > 0]


def watershed_from_detection(
    processed: np.ndarray, detection: DetectionResult, params: SegmentationParams | None = None
) -> tuple[np.ndarray, np.ndarray]:
    """Return ``(labels, landscape)``. Label i grows from ``detection.seeds[i-1]``."""
    params = params or SegmentationParams()
    if detection.n_seeds == 0:
        return np.zeros(processed.shape, np.int32), np.zeros(processed.shape)
    markers = np.zeros(processed.shape, np.int32)
    rows, cols = detection.seeds.T
    markers[rows, cols] = np.arange(1, detection.n_seeds + 1)
    if params.landscape == "distance":
        landscape = -ndi.distance_transform_edt(detection.mask)
    else:
        smooth = filters.gaussian(processed, sigma=params.intensity_smoothing,
                                  preserve_range=True) if params.intensity_smoothing else processed
        landscape = -smooth
    labels = segmentation.watershed(
        landscape, markers=markers, mask=detection.mask, compactness=params.compactness
    ).astype(np.int32)
    return labels, landscape


def segmentation_warnings(labels: np.ndarray, min_area: int) -> list[str]:
    warnings = []
    areas = np.bincount(labels.ravel())[1:]
    small = int(((areas > 0) & (areas < min_area)).sum())
    if small:
        warnings.append(
            f"{small} nucleus region(s) are smaller than the minimum area after splitting; "
            "they may be fragments of over-split nuclei."
        )
    n_border = len(border_labels(labels))
    if n_border:
        warnings.append(
            f"{n_border} nucleus region(s) touch the image border and are cut off; they are "
            "flagged and should be excluded from shape statistics."
        )
    return warnings
