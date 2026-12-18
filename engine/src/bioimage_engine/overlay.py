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
