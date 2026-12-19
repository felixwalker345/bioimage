"""Rendering images for *display only*.

Screens show 8-bit values (0-255), but microscopy images are often 12- or 16-bit and
use only a small part of their range. To make them visible we stretch a chosen
intensity window [low, high] onto 0-255. This changes only what you see: analysis and
measurement always use the original data from :mod:`bioimage_engine.io`.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Literal

import imageio.v3 as iio
import numpy as np

ContrastMode = Literal["percentile", "full-range", "dtype-range"]


@dataclass(frozen=True)
class DisplayWindow:
    low: float
    high: float
    mode: ContrastMode


def display_window(
    plane: np.ndarray,
    mode: ContrastMode = "percentile",
    low_percentile: float = 0.5,
    high_percentile: float = 99.5,
) -> DisplayWindow:
    """Choose the intensity window to map onto 0-255.

    * ``percentile``: ignore the darkest/brightest few pixels (robust to hot pixels).
    * ``full-range``: the image's own minimum and maximum.
    * ``dtype-range``: the full range of the data type (e.g. 0-65535), which shows how
      much of the detector's range was actually used.
    """
    values = plane[np.isfinite(plane)] if plane.dtype.kind == "f" else plane
    if values.size == 0:
        return DisplayWindow(0.0, 1.0, mode)
    if mode == "percentile":
        if not 0 <= low_percentile < high_percentile <= 100:
            raise ValueError("Percentiles must satisfy 0 <= low < high <= 100.")
        low, high = np.percentile(values, [low_percentile, high_percentile])
    elif mode == "full-range":
        low, high = values.min(), values.max()
    elif mode == "dtype-range":
        if plane.dtype.kind in "ui":
            info = np.iinfo(plane.dtype)
            low, high = info.min, info.max
        elif plane.dtype == np.bool_:
            low, high = 0, 1
        else:
            low, high = values.min(), values.max()
    else:
        raise ValueError(f"Unknown contrast mode {mode!r}")
    low, high = float(low), float(high)
    if high <= low:  # flat image: avoid dividing by zero
        high = low + 1.0
    return DisplayWindow(low, high, mode)


def to_display_uint8(plane: np.ndarray, window: DisplayWindow) -> np.ndarray:
    """Linearly map ``window.low..window.high`` to 0..255, clipping outside values."""
    if plane.ndim != 2:
        raise ValueError("Display rendering expects a single 2D plane.")
    scaled = (plane.astype(np.float64) - window.low) / (window.high - window.low)
    scaled = np.nan_to_num(scaled, nan=0.0)
    return (np.clip(scaled, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)


def encode_png(array_uint8: np.ndarray, compress_level: int = 3) -> bytes:
    """Lossless PNG. Level 3 rather than zlib's default 6: on a 2080 x 4176 display
    image it encodes in 0.33 s instead of 1.15 s, for a file 12% larger (Phase 7)."""
    buf = io.BytesIO()
    iio.imwrite(buf, array_uint8, extension=".png", compress_level=compress_level)
    return buf.getvalue()
