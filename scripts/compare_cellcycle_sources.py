"""Compare cell-cycle staging from annotated vs segmented nuclei on the BBBC039 test split.

Needs the tables written by scripts/export_dna_content.py (annotation, classical-watershed,
stardist for all splits; cellpose for the test split). Writes two CSVs to
validation/results/cellcycle/.

Run:  uv run --no-sync python scripts/compare_cellcycle_sources.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

from bioimage_engine import cellcycle as cc

ROOT = Path(__file__).resolve().parents[1]
DC = ROOT / "validation/results/dna_content"
OUT = ROOT / "validation/results/cellcycle"
SOURCES = {"annotation": "bbbc039_annotation.csv", "classical": "bbbc039_classical-watershed.csv",
           "stardist": "bbbc039_stardist.csv", "cellpose": "bbbc039_cellpose_test.csv"}


def main() -> None:
    test_imgs = set(pd.read_csv(DC / SOURCES["cellpose"]).image.unique())
    rows, per = [], {}
    for name, fname in SOURCES.items():
        d = pd.read_csv(DC / fname)
        d = d[d.image.isin(test_imgs)].reset_index(drop=True)
        use = cc.usable_mask(d.touches_border.values, d.qc_flags.fillna("").values)
        rel = cc.normalise_per_image(d.intensity_integrated_bgsub.values, d.image.values, use)
        r, phases = cc.stage(rel[use])
        rows.append({"source": name, "images": d.image.nunique(), "used": int(use.sum()),
                     "ratio": r.g2_g1_ratio, "cv": r.g1_cv,
                     **{p: r.fractions.get(p) for p in cc.PHASES},
                     "warnings": "; ".join(r.warnings) or "none"})
        used = d[use].copy()
        used["phase"] = phases
        per[name] = used.groupby("image").phase.value_counts(normalize=True).unstack(fill_value=0)
    pooled = pd.DataFrame(rows).set_index("source")
    agree = []
    for name in ["classical", "stardist", "cellpose"]:
        a, b = per["annotation"].align(per[name], join="inner", fill_value=0)
        for p in ["G1", "S", "G2/M"]:
            agree.append({"source": name, "phase": p, "images": len(a),
                          "MAE": float(np.abs(a[p] - b[p]).mean()),
                          "r": float(np.corrcoef(a[p], b[p])[0, 1])})
    agree = pd.DataFrame(agree)
    OUT.mkdir(parents=True, exist_ok=True)
    pooled.round(4).to_csv(OUT / "bbbc039_test_pooled_by_source.csv")
    agree.round(4).to_csv(OUT / "bbbc039_test_per_image_agreement.csv", index=False)
    print(pooled.round(3).to_string())
    print(agree.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
