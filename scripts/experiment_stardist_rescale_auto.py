"""Automatic rescaling for StarDist: estimate nucleus size from a first pass (2026-12-19).

If the median diameter of the first-pass nuclei exceeds 40 px, run again with the image
scaled so that diameter becomes 28 px. Scored on the BBBC039 test split and the BBBC038
fluorescence test images. Writes validation/results/stardist_rescale_auto.json.
Result: it did not help (see VALIDATION.md, "StarDist and scale").

    uv run --extra ml python scripts/experiment_stardist_rescale_auto.py
"""

import json
from pathlib import Path

import numpy as np
from csbdeep.utils import normalize

from bioimage_engine.datasets import load_bbbc038, load_bbbc039
from bioimage_engine.dl_methods import _stardist_model
from bioimage_engine.evaluate import score_segmentation

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/benchmarks"
model = _stardist_model("2D_versatile_fluo")


def two_pass(img, limit=40.0, target=28.0):
    labels, _ = model.predict_instances(img, verbose=False)
    areas = np.bincount(labels.ravel())[1:]
    areas = areas[areas > 0]
    if len(areas) == 0:
        return labels, None
    estimate = 2 * np.sqrt(np.median(areas) / np.pi)
    if estimate <= limit:
        return labels, None
    scale = target / estimate
    labels, _ = model.predict_instances(img, scale=scale, verbose=False)
    return labels, scale


sets = [("BBBC039_test", load_bbbc039(DATA / "BBBC039", "test"))]
sets += [(p, load_bbbc038(DATA / "BBBC038", p)) for p in ("stage1_test", "stage2")]
results = {}
for name, images in sets:
    for item in images:
        img = normalize(item.image.astype(np.float32), 1, 99.8)
        labels, scale = two_pass(img)
        s = score_segmentation(labels, item.labels, 0.5)
        results[f"{name}/{item.name}"] = {"tp": s.tp, "fp": s.fp, "fn": s.fn, "scale": scale}
out = ROOT / "validation/results/stardist_rescale_auto.json"
out.write_text(json.dumps(results))
print("wrote", out, len(results), "images")
