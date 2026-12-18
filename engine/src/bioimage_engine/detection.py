"""Nucleus detection: foreground thresholding and seed (marker) finding.

Detection answers *where are the nuclei?* It produces

* a **foreground mask**: which pixels belong to some nucleus, and
* **seeds**: one point per detected nucleus, intended to sit near its centre.

It does not decide which pixel belongs to which nucleus; that is segmentation
(Phase 3), which grows each seed into a region.

Seeds are found as local maxima of the Euclidean **distance transform** of the mask
(distance from each foreground pixel to the nearest background pixel). The centre of a
roughly convex nucleus is the point furthest from its edge, so two touching nuclei that
form one blob in the mask still give two distance maxima, as long as there is a "neck"
between them. Alternatively, seeds can be local maxima of the smoothed intensity, which
works when nuclei are brightest in the middle.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field
from scipy import ndimage as ndi
from skimage import feature, filters, measure, morphology

ThresholdMethod = Literal["otsu", "li", "triangle", "local", "manual"]


class DetectionParams(BaseModel):
    threshold_method: ThresholdMethod = Field(
        "otsu",
        description=(
            "otsu: maximises between-class variance of the histogram. li: minimises cross-"
            "entropy, often lower than Otsu for dim nuclei. triangle: good when foreground is "
            "a small fraction. local: a threshold per neighbourhood, for uneven background. "
            "manual: use threshold_value."
        ),
    )
    threshold_value: float | None = Field(
        None, description="Intensity threshold for 'manual' (in processed-image units)."
    )
    threshold_scale: float = Field(
        1.0, gt=0, le=5,
        description="Multiply the automatic threshold by this factor (>1 is stricter).",
    )
    local_block_size: int = Field(
        101, ge=3, le=2001,
        description="Neighbourhood size (px, odd) for local thresholding; ~3-5 nucleus diameters.",
    )
    local_offset: float = Field(
        0.0, description="Subtracted from the local mean; negative values are stricter."
    )
    min_area: int = Field(30, ge=1, description="Discard foreground blobs smaller than this (px).")
    fill_holes: bool = Field(True, description="Fill holes inside foreground blobs.")
    opening_radius: int = Field(
        1, ge=0, le=20,
        description="Morphological opening radius (px): removes thin protrusions and specks.",
    )
    seed_source: Literal["distance", "intensity"] = Field(
        "distance", description="Find seeds as maxima of the distance transform or intensity."
    )
    min_seed_distance: int = Field(
        6, ge=1, le=200,
        description=(
            "Minimum separation between seeds (px). Roughly the smallest nucleus radius: "
            "too small over-splits, too large merges touching nuclei."
        ),
    )
    seed_smoothing: float = Field(
        1.0, ge=0, le=10,
        description="Gaussian sigma applied to the seed map to suppress noisy maxima.",
    )


@dataclass
class DetectionResult:
    mask: np.ndarray  # bool, foreground
    components: np.ndarray  # int32 connected components of the mask
    seeds: np.ndarray  # (N, 2) int array of (row, col)
    seed_component: np.ndarray  # (N,) component label of each seed
    threshold: float | None  # global threshold used (None for local)
    seed_map: np.ndarray  # distance transform or smoothed intensity
    warnings: list[str] = field(default_factory=list)

    @property
    def n_seeds(self) -> int:
        return len(self.seeds)

    @property
    def n_components(self) -> int:
        return int(self.components.max())

    @property
    def foreground_fraction(self) -> float:
        return float(self.mask.mean())


def compute_threshold(
    image: np.ndarray, params: DetectionParams
) -> tuple[np.ndarray, float | None]:
    """Return ``(mask, threshold)``; threshold is None for local thresholding."""
    m = params.threshold_method
    if m == "manual":
        if params.threshold_value is None:
            raise ValueError("Manual thresholding needs a threshold value.")
        t = float(params.threshold_value)
    elif m == "local":
        block = params.local_block_size | 1  # must be odd
        local = filters.threshold_local(image, block_size=block, offset=params.local_offset)
        return image > local * params.threshold_scale, None
    else:
        fn = {"otsu": filters.threshold_otsu, "li": filters.threshold_li,
              "triangle": filters.threshold_triangle}[m]
        t = float(fn(image)) * params.threshold_scale
    return image > t, t


def clean_mask(mask: np.ndarray, params: DetectionParams) -> np.ndarray:
    if params.opening_radius > 0:
        mask = morphology.opening(mask, morphology.disk(params.opening_radius))
    if params.fill_holes:
        mask = ndi.binary_fill_holes(mask)
    if params.min_area > 1:
        mask = morphology.remove_small_objects(mask, max_size=params.min_area - 1)
    return mask


def find_seeds(image, mask, components, params: DetectionParams):
    if params.seed_source == "distance":
        seed_map = ndi.distance_transform_edt(mask)
    else:
        seed_map = np.where(mask, image, image[mask].min() if mask.any() else 0)
    if params.seed_smoothing > 0:
        seed_map = filters.gaussian(seed_map, sigma=params.seed_smoothing, preserve_range=True)
    peaks = feature.peak_local_max(
        seed_map,
        min_distance=params.min_seed_distance,
        labels=components,
        exclude_border=False,
    )
    # Every component gets at least one seed, even if it has no strict local maximum
    # (e.g. a flat plateau after smoothing). Use its point of maximum seed_map.
    have = set(components[tuple(peaks.T)]) if len(peaks) else set()
    extra = []
    for region in measure.regionprops(components, intensity_image=seed_map):
        if region.label not in have:
            coords = region.coords
            extra.append(coords[np.argmax(seed_map[coords[:, 0], coords[:, 1]])])
    if extra:
        peaks = np.vstack([peaks.reshape(-1, 2), np.array(extra)])
    peaks = peaks.astype(int).reshape(-1, 2)
    order = np.lexsort((peaks[:, 1], peaks[:, 0]))  # deterministic order: by row, then col
    peaks = peaks[order]
    return peaks, components[tuple(peaks.T)] if len(peaks) else np.array([], int), seed_map


def detect_nuclei(processed: np.ndarray, params: DetectionParams | None = None) -> DetectionResult:
    """Threshold, clean the mask and find one seed per candidate nucleus."""
    params = params or DetectionParams()
    if processed.ndim != 2:
        raise ValueError("detect_nuclei expects a 2D image")
    warnings: list[str] = []
    if np.ptp(processed) == 0:
        empty = np.zeros(processed.shape, bool)
        return DetectionResult(empty, empty.astype(np.int32), np.zeros((0, 2), int),
                               np.zeros(0, int), None, empty.astype(float),
                               ["The image is uniform; nothing can be detected."])
    raw_mask, threshold = compute_threshold(processed, params)
    mask = clean_mask(raw_mask, params)
    components = measure.label(mask, connectivity=1).astype(np.int32)
    seeds, seed_component, seed_map = find_seeds(processed, mask, components, params)

    frac = mask.mean()
    if frac > 0.6:
        warnings.append(
            f"{frac:.0%} of the image is foreground. The threshold may be too low, or the "
            "background uneven; try background correction or a different method."
        )
    if components.max() == 0:
        warnings.append("No foreground objects were found with these settings.")
    touching = np.unique(np.concatenate([components[0], components[-1],
                                         components[:, 0], components[:, -1]]))
    n_border = int((touching > 0).sum())
    if n_border:
        warnings.append(
            f"{n_border} object(s) touch the image border; their shape measurements will be "
            "incomplete."
        )
    multi = np.bincount(seed_component, minlength=components.max() + 1)[1:] if len(seeds) else []
    n_multi = int((np.asarray(multi) > 1).sum())
    if n_multi:
        warnings.append(
            f"{n_multi} foreground blob(s) contain more than one seed (likely touching nuclei, "
            "or over-splitting). Check these in the viewer."
        )
    return DetectionResult(mask, components, seeds, seed_component, threshold, seed_map, warnings)
