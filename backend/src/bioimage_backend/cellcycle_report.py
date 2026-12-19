"""Turn per-nucleus measurements into a cell-cycle report for the API (Phase 8).

This is interpretation, the fourth analytical stage: it assumes that background-
subtracted integrated intensity of a DNA stain is proportional to DNA content. The
report always carries the engine's warnings and a short statement of that assumption.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from bioimage_engine.cellcycle import model_curves, normalise_per_image, stage, usable_mask

ASSUMPTION = (
    "Phases are inferred from DNA content only: integrated intensity of a DNA stain minus "
    "the local background around each nucleus, assumed proportional to the amount of DNA. "
    "Valid for "
    "stoichiometric stains (e.g. Hoechst, DAPI in fixed cells), even illumination and "
    "unsaturated images. G2 and M cannot be told apart; merged nuclei can look like G2/M. "
    "Research use only; check the histogram before trusting the fractions."
)
DNA = "intensity_integrated_localbg"  # local ring background (VALIDATION.md, Phase 8)
DNA_FALLBACK = "intensity_integrated_bgsub"  # analyses saved before local background existed


def _dna(df: pd.DataFrame) -> str:
    return DNA if DNA in df.columns else DNA_FALLBACK


def _clean(obj: Any) -> Any:
    """JSON-safe: inf/NaN become None."""
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def _usable(df: pd.DataFrame) -> np.ndarray:
    return usable_mask(df["touches_border"].astype(bool), df["qc_flags"].fillna(""))


def single_image(df: pd.DataFrame) -> dict[str, Any]:
    use = _usable(df)
    col = _dna(df)
    result, phases = stage(df[col].to_numpy(float), use)
    keep = phases != ""
    return _clean({
        "unit": "intensity·px²", "relative": False, "assumption": ASSUMPTION, "dna_column": col,
        "result": result.to_dict(), "curves": model_curves(result),
        "nuclei": {"label": df["label"].to_numpy()[keep].astype(int).tolist(),
                   "dna": df[col].to_numpy(float)[keep].tolist(),
                   "phase": phases[keep].tolist()},
    })


def pooled(frames: list[tuple[str, str, pd.DataFrame]]) -> dict[str, Any]:
    """Pool several images analysed with the same settings. Each image's DNA content is
    divided by its own G1 peak first (exposure can differ between fields), so the
    pooled unit is 'relative DNA content, G1 = 1'. ``frames``: (image, analysis id, df)."""
    if not frames:
        return _clean({"result": None, "per_image": [], "assumption": ASSUMPTION})
    df = pd.concat([f.assign(image=img, analysis_id=aid) for img, aid, f in frames],
                   ignore_index=True)
    use = _usable(df)
    col = DNA if all(DNA in f.columns for _, _, f in frames) else DNA_FALLBACK
    rel = normalise_per_image(df[col].to_numpy(float), df["image"].to_numpy(), use)
    ok = use & np.isfinite(rel)
    result, phases = stage(rel, ok)
    df["phase"] = phases
    per_image = []
    for img, g in df.groupby("image", sort=False):
        staged = g[g["phase"] != ""]
        n = len(staged)
        per_image.append({"image": img, "analysis_id": g["analysis_id"].iloc[0],
                          "n_used": n,
                          **{p: (float((staged["phase"] == p).mean()) if n else None)
                             for p in ("sub-G1", "G1", "S", "G2/M", ">4N")}})
    keep = phases != ""
    return _clean({
        "unit": "relative DNA content (G1 = 1)", "relative": True, "assumption": ASSUMPTION,
        "dna_column": col,
        "result": result.to_dict(), "curves": model_curves(result),
        "per_image_note": "Per-image fractions count each nucleus's most likely phase "
                          "under the pooled model; they are noisier than the pooled "
                          "fractions, which come from the model's weights.",
        "per_image": per_image,
        "nuclei": {"image": df["image"].to_numpy()[keep].tolist(),
                   "label": df["label"].to_numpy()[keep].astype(int).tolist(),
                   "dna": rel[keep].tolist(), "phase": phases[keep].tolist()},
    })
