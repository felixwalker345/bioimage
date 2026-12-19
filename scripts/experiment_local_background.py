"""Does a local (per-nucleus) background make DNA content more robust? (Phase 8)

For every BBBC039 image with expert annotations, measure nuclei on the original image
and on copies with an additive illumination ramp (0 at the left edge, g x the image
median at the right; the same ramp as the Phase 5 stress test). Stage the pooled,
per-image-normalised DNA content with the global background (intensity_integrated_bgsub)
and with the local ring background (intensity_integrated_localbg).

Reports, per condition and background: G2/G1 ratio, G1 CV, phase fractions, warnings,
the share of nuclei whose phase call matches the call on the original image with the
same background, and the per-image background unevenness.

    uv run --no-sync python scripts/experiment_local_background.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

from bioimage_engine import cellcycle as cc
from bioimage_engine.datasets import load_bbbc039
from bioimage_engine.measure import measure_nuclei, summarise

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "validation/results/cellcycle"
COLUMNS = {"global": "intensity_integrated_bgsub", "local": "intensity_integrated_localbg"}
RAMPS = (0.0, 2.0, 5.0)


def main() -> None:
    frames, unev = [], []
    for item in load_bbbc039(ROOT / "data/benchmarks/BBBC039"):
        if item.labels.max() == 0:
            continue
        for g in RAMPS:
            img = item.image.astype(np.float64)
            if g:
                img = img + np.linspace(0, g * np.median(img), img.shape[1])[None, :]
            df = measure_nuclei(item.labels, img)
            s = summarise(df, img.shape)
            unev.append({"image": item.name, "ramp": g, "unevenness": s["background_unevenness"]})
            frames.append(df[["label", "touches_border", "qc_flags", *COLUMNS.values()]]
                          .assign(image=item.name, ramp=g))
    allm = pd.concat(frames, ignore_index=True)
    unev = pd.DataFrame(unev)
    rows, calls = [], {}
    for g in RAMPS:
        d = allm[allm.ramp == g].reset_index(drop=True)
        use = cc.usable_mask(d.touches_border.values, d.qc_flags.fillna("").values)
        for bg, col in COLUMNS.items():
            rel = cc.normalise_per_image(d[col].values, d.image.values, use)
            r, ph = cc.stage(rel, use & np.isfinite(rel))
            calls[(g, bg)] = ph
            rows.append({"ramp_x_median": g, "background": bg, "n_used": r.n_used,
                         "ratio": r.g2_g1_ratio, "g1_cv": r.g1_cv,
                         **{p: r.fractions.get(p) for p in cc.PHASES},
                         "same_call_as_original": None,
                         "warnings": "; ".join(r.warnings) or "none"})
    for row in rows:
        a, b = calls[(0.0, row["background"])], calls[(row["ramp_x_median"], row["background"])]
        both = (a != "") & (b != "")
        row["same_call_as_original"] = float((a[both] == b[both]).mean())
    res = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    res.round(4).to_csv(OUT / "local_background_ramp.csv", index=False)
    unev.round(4).to_csv(OUT / "background_unevenness_bbbc039.csv", index=False)
    pd.set_option("display.width", 200)
    print(res.drop(columns="warnings").round(3).to_string(index=False))
    print(res[["ramp_x_median", "background", "warnings"]].to_string(index=False))
    print(unev.groupby("ramp").unevenness.describe(percentiles=[.5, .9, .99]).round(3))


if __name__ == "__main__":
    main()
