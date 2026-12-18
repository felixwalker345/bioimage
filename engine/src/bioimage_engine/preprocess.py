"""Preprocessing: background correction and noise reduction.

All functions take the original 2D plane and return a new float64 array **in the same
intensity units as the input** (no rescaling to 0-1). Keeping the units means that a
threshold value can be read back against the original image.

The original image is never modified.
"""

from __future__ import annotations

from typing import Literal

import numpy as np
from pydantic import BaseModel, Field
from scipy import ndimage as ndi
from skimage import filters, morphology


class PreprocessParams(BaseModel):
    """Parameters for :func:`preprocess`. Defaults suit typical nuclear-stain images."""

    background: Literal["none", "opening"] = Field(
        "none",
        description=(
            "Background correction. 'opening' estimates the background as the morphological "
            "opening with a disk larger than any nucleus (a flat 'rolling ball') and "
            "subtracts it. Use for uneven illumination."
        ),
    )
    background_radius: float = Field(
        30.0, ge=2, le=500,
        description="Disk radius (px) for background estimation; must exceed nucleus radius.",
    )
    denoise: Literal["none", "gaussian", "median"] = Field(
        "gaussian",
        description=(
            "Noise reduction. Gaussian smoothing averages neighbours with Gaussian weights; "
            "median replaces each pixel by the median of its neighbourhood and preserves "
            "edges better but is slower."
        ),
    )
    denoise_size: float = Field(
        1.0, ge=0.3, le=20,
        description="Gaussian sigma (px), or median disk radius (px).",
    )


def subtract_background_opening(image: np.ndarray, radius: float) -> tuple[np.ndarray, np.ndarray]:
    """Return ``(corrected, background)``.

    The opening (erosion then dilation) with a disk removes every bright structure that
    the disk cannot fit inside, so with a disk larger than any nucleus what remains is
    the slowly varying background. Subtracting it is the "white top-hat" transform.
    """
    footprint = morphology.disk(int(round(radius)), decomposition="sequence")
    background = morphology.opening(image, footprint)
    return image - background, background


def denoise(image: np.ndarray, method: str, size: float) -> np.ndarray:
    if method == "none":
        return image
    if method == "gaussian":
        return filters.gaussian(image, sigma=size, preserve_range=True)
    if method == "median":
        return ndi.median_filter(image, footprint=morphology.disk(max(1, int(round(size)))))
    raise ValueError(f"Unknown denoise method {method!r}")


def preprocess(plane: np.ndarray, params: PreprocessParams | None = None):
    """Apply background correction, then noise reduction.

    Returns ``(processed, intermediates)`` where intermediates may contain ``background``.
    """
    params = params or PreprocessParams()
    if plane.ndim != 2:
        raise ValueError("preprocess expects a 2D plane")
    image = plane.astype(np.float64, copy=True)
    intermediates: dict[str, np.ndarray] = {}
    if params.background == "opening":
        image, background = subtract_background_opening(image, params.background_radius)
        intermediates["background"] = background
    image = denoise(image, params.denoise, params.denoise_size)
    return image, intermediates
