"""Per-nucleus DNA-content measurements on BBBC039, from annotations and from each method.

Writes validation/results/dna_content/bbbc039_<source>.csv with one row per nucleus:
image, split, label, area, intensity_integrated_bgsub, touches_border, qc_flags.
<source> is 'annotation' (expert masks) or a method name. Used for Phase 8 (cell-cycle
staging) to separate errors of the staging method from errors of segmentation.

    uv run --extra ml python scripts/export_dna_content.py annotation stardist
    uv run --extra ml python scripts/export_dna_content.py cellpose --split test
"""

import argparse
from pathlib import Path

import pandas as pd

from bioimage_engine.datasets import load_bbbc039
from bioimage_engine.measure import measure_nuclei
from bioimage_engine.methods import get_method

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "validation/results/dna_content"
COLS = ["label", "area", "intensity_integrated_bgsub", "intensity_mean", "touches_border",
        "qc_flags"]

ap = argparse.ArgumentParser()
ap.add_argument("sources", nargs="+")
ap.add_argument("--split", default=None)
a = ap.parse_args()
OUT.mkdir(parents=True, exist_ok=True)
for source in a.sources:
    frames = []
    method = None if source == "annotation" else get_method(source)
    for item in load_bbbc039(ROOT / "data/benchmarks/BBBC039", a.split):
        labels = item.labels if method is None else method.run(item.image, method.Params()).labels
        df = measure_nuclei(labels, item.image)[COLS]
        df.insert(0, "split", item.split)
        df.insert(0, "image", item.name)
        frames.append(df)
    out = OUT / f"bbbc039_{source}{'_' + a.split if a.split else ''}.csv"
    pd.concat(frames).to_csv(out, index=False)
    print("wrote", out)
