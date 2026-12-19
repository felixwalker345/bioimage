"""Rendering analysis results as transparent overlays for display."""

from __future__ import annotations

import numpy as np
from scipy import ndimage as ndi


def mask_overlay_rgba(mask: np.ndarray, color=(0, 220, 255), fill_alpha=70,
                      edge_alpha=255) -> np.ndarray:
    """RGBA image: translucent fill inside the mask and an opaque 1-px outline."""
    mask = mask.astype(bool)
    edge = mask & ~ndi.binary_erosion(mask, border_value=0)
    out = np.zeros((*mask.shape, 4), np.uint8)
    out[mask, :3] = color
    out[mask, 3] = fill_alpha
    out[edge, 3] = edge_alpha
    return out


def label_colors(n: int, seed: int = 0) -> np.ndarray:
    """Distinct-looking RGB colours for labels 1..n (row 0 is unused background).

    Hues are spread by the golden ratio so neighbouring label numbers differ strongly.
    """
    import colorsys

    out = np.zeros((n + 1, 3), np.uint8)
    for i in range(1, n + 1):
        h = (seed * 0.1 + i * 0.618033988749895) % 1.0
        out[i] = [round(255 * c) for c in colorsys.hsv_to_rgb(h, 0.75, 1.0)]
    return out


def labels_overlay_rgba(labels: np.ndarray, fill_alpha=90, edge_alpha=255,
                        outlines_only=False) -> np.ndarray:
    """RGBA rendering of a label image: each nucleus its own colour, outlined."""
    from skimage.segmentation import find_boundaries

    colors = label_colors(int(labels.max()))
    out = np.zeros((*labels.shape, 4), np.uint8)
    fg = labels > 0
    out[..., :3] = colors[labels]
    if not outlines_only:
        out[fg, 3] = fill_alpha
    edges = find_boundaries(labels, mode="inner") & fg
    out[edges, 3] = edge_alpha
    return out


REVIEW_FLAG_COLORS = {  # RGB per QC flag; first matching flag wins
    "irregular": (255, 80, 80),
    "large": (255, 150, 40),
    "small": (255, 220, 60),
    "saturated": (220, 90, 255),
}


def flagged_overlay_rgba(labels: np.ndarray, flags: dict[int, str], fill_alpha=60,
                         edge_alpha=255) -> np.ndarray:
    """Outline (and lightly fill) nuclei that have a review flag, coloured by flag.

    ``flags`` maps label -> ';'-separated qc_flags. 'border' alone is not shown: it marks
    an incomplete shape, not a likely segmentation error.
    """
    from skimage.segmentation import find_boundaries

    lut = np.zeros((int(labels.max()) + 1, 4), np.uint8)
    for label, f in flags.items():
        names = set(f.split(";")) if f else set()
        for name, rgb in REVIEW_FLAG_COLORS.items():
            if name in names and 0 < label < len(lut):
                lut[label] = (*rgb, fill_alpha)
                break
    out = lut[labels]
    edges = find_boundaries(labels, mode="inner") & (out[..., 3] > 0)
    out[edges, 3] = edge_alpha
    return out


def annotated_rgb(plane: np.ndarray, labels: np.ndarray, low_percentile: float = 0.5,
                  high_percentile: float = 99.5) -> np.ndarray:
    """8-bit RGB image of the plane (percentile contrast) with coloured nucleus outlines.

    For figures and quality control only; never for measurement.
    """
    from skimage.segmentation import find_boundaries

    from .display import display_window, to_display_uint8

    grey = to_display_uint8(plane, display_window(plane, "percentile", low_percentile,
                                                  high_percentile))
    rgb = np.repeat(grey[..., None], 3, axis=2)
    edges = find_boundaries(labels, mode="inner") & (labels > 0)
    rgb[edges] = label_colors(int(labels.max()))[labels[edges]]
    return rgb
