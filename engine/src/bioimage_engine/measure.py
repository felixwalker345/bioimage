"""Quantification: measurements of each segmented nucleus and of the population.

Every measurement here has one stated definition (see ``FEATURES`` and
SCIENTIFIC_METHODS.md). Shape measurements come from the label image; intensity
measurements always use the **original, unprocessed** plane, never the
contrast-stretched display or the denoised image.

Units: lengths and areas are computed in pixels. When the image is calibrated, the
table also gets micrometre columns (``*_um``, ``*_um2``). Only isotropic calibration
(same pixel size in x and y) is converted; anisotropic pixels keep pixel units only.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from skimage import measure, segmentation

from .io import Calibration
from .segmentation import border_labels


@dataclass(frozen=True)
class Feature:
    unit: str  # "px", "px²", "1" (dimensionless), "deg", "intensity", "intensity·px²"
    description: str
    shape: bool = True  # shape features are unreliable for border-cut nuclei


FEATURES: dict[str, Feature] = {
    "label": Feature("1", "Nucleus identifier in the label image.", False),
    "centroid_x": Feature("px", "Mean x (column) coordinate of the nucleus pixels.", False),
    "centroid_y": Feature("px", "Mean y (row) coordinate of the nucleus pixels.", False),
    "bbox_min_x": Feature("px", "Bounding box, first column.", False),
    "bbox_min_y": Feature("px", "Bounding box, first row.", False),
    "bbox_max_x": Feature("px", "Bounding box, last column + 1.", False),
    "bbox_max_y": Feature("px", "Bounding box, last row + 1.", False),
    "area": Feature("px²", "Number of pixels in the nucleus."),
    "perimeter": Feature(
        "px", "Boundary length, Crofton estimate (averages line intersections over 4 "
        "directions; less biased on a pixel grid than counting edge pixels)."),
    "equivalent_diameter": Feature("px", "Diameter of a circle with the same area: √(4·area/π)."),
    "major_axis_length": Feature(
        "px", "Length of the major axis of the ellipse with the same second moments."),
    "minor_axis_length": Feature(
        "px", "Length of the minor axis of the ellipse with the same second moments."),
    "orientation_deg": Feature(
        "deg", "Angle between the image rows (y axis) and the major axis, −90° to 90°."),
    "feret_diameter_max": Feature("px", "Largest distance between two boundary points."),
    "aspect_ratio": Feature("1", "major_axis_length / minor_axis_length (≥ 1; 1 = round)."),
    "eccentricity": Feature(
        "1", "Eccentricity of the moment ellipse, √(1 − (minor/major)²): 0 circle, → 1 line."),
    "circularity": Feature(
        "1", "4π·area / perimeter². 1 for a perfect circle, lower for elongated or "
        "irregular outlines. Biased for very small objects (< ~8 px radius)."),
    "solidity": Feature(
        "1", "area / area of the convex hull. < 1 for concave (lobed, notched) shapes."),
    "convexity": Feature(
        "1", "Perimeter of the convex hull / perimeter. < 1 for wiggly or indented outlines."),
    "extent": Feature("1", "area / bounding-box area."),
    "intensity_mean": Feature("intensity", "Mean raw intensity of the nucleus pixels.", False),
    "intensity_median": Feature("intensity", "Median raw intensity.", False),
    "intensity_std": Feature("intensity", "Standard deviation of raw intensity (texture).", False),
    "intensity_max": Feature("intensity", "Maximum raw intensity.", False),
    "intensity_integrated": Feature(
        "intensity·px²", "Sum of raw intensities over the nucleus (includes background offset).",
        False),
    "intensity_integrated_bgsub": Feature(
        "intensity·px²", "intensity_integrated − area × image background level. Proportional to "
        "total stain (e.g. DNA content) only if acquisition is linear and unsaturated.", False),
    "background_local": Feature(
        "intensity", "Median raw intensity of a ring 2–8 px outside this nucleus, other nuclei "
        "excluded. Falls back to the image background when the ring has < 20 free pixels.",
        False),
    "intensity_integrated_localbg": Feature(
        "intensity·px²", "intensity_integrated − area × background_local. Like "
        "intensity_integrated_bgsub but robust to background that varies across the image "
        "(uneven illumination, out-of-focus haze). Used for DNA content.", False),
    "saturated_fraction": Feature(
        "1", "Fraction of nucleus pixels at the maximum value of the data type. Any "
        "saturation makes intensity measurements underestimates.", False),
    "nearest_neighbour_distance": Feature(
        "px", "Distance from this centroid to the nearest other nucleus centroid.", False),
    "touches_border": Feature(
        "1", "True if the nucleus touches the image edge; its shape is cut off.", False),
    "qc_flags": Feature(
        "", "Reasons to review this nucleus, ';'-separated (empty = none): small (< 1/4 of "
        "the image's median area: debris, fragment or micronucleus?), large (> 2.5 × median: "
        "two merged nuclei?), irregular (solidity < 0.85: merge or poor outline?), border, "
        "saturated. Flags are prompts for review, not errors.", False),
}

# Quality-control thresholds (relative to the image's own median nucleus area, so they
# adapt to magnification and cell type). Chosen from the BBBC039 error analysis: missed
# and merged objects were typically < 1/4 or > 2.5 x the median area.
QC_SMALL_FRACTION = 0.25
QC_LARGE_FACTOR = 2.5
QC_MIN_SOLIDITY = 0.85


def qc_flags(df: pd.DataFrame) -> pd.Series:
    """Per-nucleus review flags (see FEATURES['qc_flags'])."""
    if df.empty:
        return pd.Series([], dtype=object)
    med = float(df["area"].median())
    flags = {
        "small": df["area"] < QC_SMALL_FRACTION * med if len(df) >= 5 else df["area"] < 0,
        "large": df["area"] > QC_LARGE_FACTOR * med if len(df) >= 5 else df["area"] < 0,
        "irregular": df["solidity"] < QC_MIN_SOLIDITY,
        "border": df["touches_border"].astype(bool),
        "saturated": df["saturated_fraction"] > 0,
    }
    out = []
    for i in range(len(df)):
        out.append(";".join(k for k, v in flags.items() if bool(v.iloc[i])))
    return pd.Series(out, index=df.index, dtype=object)

# Features converted to micrometres when calibrated: name -> power of the pixel size.
_LENGTH = ["centroid_x", "centroid_y", "perimeter", "equivalent_diameter", "major_axis_length",
           "minor_axis_length", "feret_diameter_max", "nearest_neighbour_distance"]
_AREA = ["area"]

SUMMARY_FEATURES = ["area", "perimeter", "equivalent_diameter", "major_axis_length",
                    "minor_axis_length", "aspect_ratio", "eccentricity", "circularity",
                    "solidity", "convexity", "extent", "intensity_mean",
                    "intensity_integrated_bgsub", "nearest_neighbour_distance"]


def _isotropic_um(cal: Calibration | None) -> float | None:
    if cal is None or not cal.is_calibrated:
        return None
    if not np.isclose(cal.pixel_size_x, cal.pixel_size_y, rtol=1e-3):
        return None
    return float(cal.pixel_size_x)


def background_level(intensity: np.ndarray, labels: np.ndarray) -> float:
    """Median raw intensity of pixels outside every nucleus (a global background)."""
    outside = intensity[labels == 0]
    return float(np.median(outside)) if outside.size else 0.0


LOCAL_BG_INNER = 2  # px kept free around every nucleus (its blurred edge is not background)
LOCAL_BG_OUTER = 8  # px: outer edge of the ring
LOCAL_BG_MIN_PX = 20


def local_background(intensity: np.ndarray, labels: np.ndarray, global_bg: float,
                     inner: int = LOCAL_BG_INNER, outer: int = LOCAL_BG_OUTER,
                     min_px: int = LOCAL_BG_MIN_PX) -> dict[int, float]:
    """Per-nucleus background: median of a ring ``inner``..``outer`` px outside the nucleus.

    Pixels within ``inner`` px of *any* nucleus are excluded, so a neighbour's glow does
    not count as background. Each ring pixel belongs to the nearest nucleus
    (``expand_labels``). Rings with fewer than ``min_px`` free pixels (crowded nuclei) fall
    back to ``global_bg``.
    """
    ids = np.unique(labels)
    ids = ids[ids > 0]
    if ids.size == 0:
        return {}
    near_any = ndi.binary_dilation(labels > 0, iterations=inner)
    ring = np.where(near_any, 0, segmentation.expand_labels(labels, outer))
    counts = ndi.sum_labels(np.ones_like(ring), ring, ids)
    med = ndi.median(intensity, ring, ids)
    return {int(i): (float(m) if c >= min_px else float(global_bg))
            for i, m, c in zip(ids, np.atleast_1d(med), np.atleast_1d(counts), strict=True)}


UNEVEN_BACKGROUND_WARN = 0.25  # ~3x the median BBBC039 image (0.06); see VALIDATION.md


def background_unevenness(local_bg: dict[int, float], signal: float) -> float:
    """Spread of local backgrounds (95th − 5th percentile) relative to the typical nuclear
    signal above background. 0 = flat background; on BBBC039 the median image is ~0.06."""
    v = np.array(list(local_bg.values()), float)
    if v.size < 5 or not np.isfinite(signal) or signal <= 0:
        return float("nan")
    return float((np.percentile(v, 95) - np.percentile(v, 5)) / signal)


def measure_nuclei(labels: np.ndarray, intensity: np.ndarray,
                   calibration: Calibration | None = None) -> pd.DataFrame:
    """One row per nucleus. ``intensity`` must be the original (raw) 2D plane."""
    if labels.shape != intensity.shape:
        raise ValueError("labels and intensity must have the same shape")
    columns = list(FEATURES)
    if labels.max() == 0:
        return pd.DataFrame(columns=columns)
    raw = intensity.astype(np.float64)
    sat_value = np.iinfo(intensity.dtype).max if intensity.dtype.kind in "ui" else None
    bg = background_level(raw, labels)
    lbg = local_background(raw, labels, bg)
    border = set(border_labels(labels).tolist())

    rows: list[dict[str, Any]] = []
    for p in measure.regionprops(labels, intensity_image=raw):
        pix = raw[p.slice][p.image]
        major, minor = p.axis_major_length, p.axis_minor_length
        perim = p.perimeter_crofton
        hull_perim = measure.perimeter_crofton(p.image_convex)
        r0, c0, r1, c1 = p.bbox
        rows.append({
            "label": p.label,
            "centroid_x": p.centroid[1],
            "centroid_y": p.centroid[0],
            "bbox_min_x": c0, "bbox_min_y": r0, "bbox_max_x": c1, "bbox_max_y": r1,
            "area": float(p.area),
            "perimeter": perim,
            "equivalent_diameter": p.equivalent_diameter_area,
            "major_axis_length": major,
            "minor_axis_length": minor,
            "orientation_deg": np.degrees(p.orientation),
            "feret_diameter_max": p.feret_diameter_max,
            "aspect_ratio": major / minor if minor > 0 else np.nan,
            "eccentricity": p.eccentricity,
            "circularity": 4 * np.pi * p.area / perim**2 if perim > 0 else np.nan,
            "solidity": p.solidity,
            "convexity": hull_perim / perim if perim > 0 else np.nan,
            "extent": p.extent,
            "intensity_mean": float(pix.mean()),
            "intensity_median": float(np.median(pix)),
            "intensity_std": float(pix.std()),
            "intensity_max": float(pix.max()),
            "intensity_integrated": float(pix.sum()),
            "intensity_integrated_bgsub": float(pix.sum() - bg * pix.size),
            "background_local": lbg[p.label],
            "intensity_integrated_localbg": float(pix.sum() - lbg[p.label] * pix.size),
            "saturated_fraction": float((pix >= sat_value).mean()) if sat_value else 0.0,
            "nearest_neighbour_distance": np.nan,
            "touches_border": p.label in border,
        })
    df = pd.DataFrame(rows, columns=columns)
    if len(df) >= 2:
        pts = df[["centroid_y", "centroid_x"]].to_numpy()
        dist, _ = cKDTree(pts).query(pts, k=2)
        df["nearest_neighbour_distance"] = dist[:, 1]
    df["qc_flags"] = qc_flags(df)

    um = _isotropic_um(calibration)
    if um is not None:
        for name in _LENGTH:
            df[f"{name}_um"] = df[name] * um
        for name in _AREA:
            df[f"{name}_um2"] = df[name] * um**2
    return df


def column_units(df: pd.DataFrame) -> dict[str, str]:
    units = {}
    for col in df.columns:
        if col.endswith("_um2"):
            units[col] = "µm²"
        elif col.endswith("_um"):
            units[col] = "µm"
        else:
            units[col] = FEATURES[col].unit if col in FEATURES else ""
    return units


def _unevenness(df: pd.DataFrame) -> float | None:
    if "background_local" not in df:
        return None
    signal = float(np.median(df["intensity_mean"] - df["background_local"]))
    v = background_unevenness(dict(enumerate(df["background_local"])), signal)
    return None if not np.isfinite(v) else v


def summarise(df: pd.DataFrame, image_shape: tuple[int, int],
              calibration: Calibration | None = None,
              intensity_background: float | None = None) -> dict[str, Any]:
    """Population statistics.

    Shape statistics exclude border-touching nuclei (their shapes are cut off); counts
    and density include them. Density uses the full image area.
    """
    n = len(df)
    interior = df[~df["touches_border"].astype(bool)] if n else df
    stats = {}
    for f in SUMMARY_FEATURES:
        use = interior if FEATURES[f].shape else df
        v = use[f].dropna().to_numpy(dtype=float) if n else np.array([])
        stats[f] = None if v.size == 0 else {
            "n": int(v.size),
            "mean": float(v.mean()),
            "sd": float(v.std(ddof=1)) if v.size > 1 else None,
            "median": float(np.median(v)),
            "q25": float(np.percentile(v, 25)),
            "q75": float(np.percentile(v, 75)),
            "min": float(v.min()),
            "max": float(v.max()),
            "unit": FEATURES[f].unit,
        }
    h, w = image_shape
    area_px = float(h * w)
    out: dict[str, Any] = {
        "count": n,
        "count_interior": int(len(interior)),
        "count_touching_border": int(n - len(interior)),
        "count_saturated": int((df["saturated_fraction"] > 0).sum()) if n else 0,
        "count_flagged": int((df["qc_flags"].fillna("") != "").sum()) if n else 0,
        "flag_counts": {f: int(df["qc_flags"].fillna("").str.split(";")
                               .apply(lambda xs, f=f: f in xs).sum()) if n else 0
                        for f in ("small", "large", "irregular", "border", "saturated")},
        "image_area_px": area_px,
        "intensity_background": intensity_background,
        "background_unevenness": _unevenness(df) if n else None,
        "features": stats,
    }
    # Clark-Evans aggregation index R = observed mean NND / expected under complete
    # spatial randomness (0.5 / sqrt(density)). R < 1 clustered, ~1 random, > 1 regular.
    # Not edge-corrected: nuclei near the border have their neighbours cut off, which
    # inflates R slightly. No significance test is computed.
    if n >= 2:
        density_px = n / area_px
        out["clark_evans_R"] = float(df["nearest_neighbour_distance"].mean()
                                     / (0.5 / np.sqrt(density_px)))
    um = _isotropic_um(calibration)
    if um is not None:
        area_mm2 = area_px * um**2 / 1e6
        out["image_area_mm2"] = area_mm2
        out["density_per_mm2"] = n / area_mm2
        out["pixel_size_um"] = um
    return out
