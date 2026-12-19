"""Does rescaling images to StarDist's preferred nucleus size help? (2026-12-19)

Runs StarDist on the BBBC038 fluorescence test images three times: unscaled, and
rescaled so the *annotated* median nucleus diameter becomes 20 px or 28 px. Using the
annotation makes this an upper bound ("oracle"), not a usable method. Writes
validation/results/bbbc038_stardist_rescale_oracle.json: per image the annotated
diameter and (TP, FP, FN) at IoU > 0.5 for each setting.

    uv run --extra ml python scripts/experiment_stardist_rescale.py
"""

import json
from pathlib import Path

import numpy as np
from csbdeep.utils import normalize

from bioimage_engine.datasets import load_bbbc038
from bioimage_engine.dl_methods import _stardist_model
from bioimage_engine.evaluate import score_segmentation

ROOT = Path(__file__).resolve().parents[1]
model = _stardist_model("2D_versatile_fluo")
results = {}
for part in ("stage1_test", "stage2"):
    for item in load_bbbc038(ROOT / "data/benchmarks/BBBC038", part):
        areas = np.bincount(item.labels.ravel())[1:]
        diam = 2 * np.sqrt(np.median(areas[areas > 0]) / np.pi)
        img = normalize(item.image.astype(np.float32), 1, 99.8)
        row = {"diam": diam}
        for target in (None, 20, 28):
            scale = None if target is None else float(np.clip(target / diam, 0.25, 4))
            labels, _ = model.predict_instances(img, scale=scale, verbose=False)
            s = score_segmentation(labels, item.labels, 0.5)
            row[str(target)] = (s.tp, s.fp, s.fn)
        results[f"{part}/{item.name}"] = row
out = ROOT / "validation/results/bbbc038_stardist_rescale_oracle.json"
out.write_text(json.dumps(results))
print("wrote", out, len(results), "images")
