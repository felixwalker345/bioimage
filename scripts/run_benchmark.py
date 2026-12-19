"""Benchmark the segmentation engine on BBBC039 (real, expert-annotated data).

    uv run python scripts/run_benchmark.py eval --split validation [--params p.json]
    uv run python scripts/run_benchmark.py tune            # grid search on 'training'
    uv run python scripts/run_benchmark.py stress --params p.json --split validation
    uv run python scripts/run_benchmark.py generalise --method stardist --name stardist

Results go to validation/results/ as JSON (full detail, with parameters and library
versions) and CSV (one row per image). The test split is meant to be scored once, with
parameters frozen beforehand: see VALIDATION.md.
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

from bioimage_engine.benchmark import run_benchmark
from bioimage_engine.datasets import load_bbbc038, load_bbbc039
from bioimage_engine.provenance import library_versions

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "benchmarks" / "BBBC039"
DATA038 = ROOT / "data" / "benchmarks" / "BBBC038"
OUT = ROOT / "validation" / "results"


def clean_images(split: str) -> list[str]:
    """BBBC039 images of a split that do NOT appear in the Data Science Bowl 2018 data
    (on which StarDist, and probably Cellpose's nuclei data, were trained). Found by
    image correlation, see validation/results/bbbc039_in_dsb2018.json."""
    info = json.loads((OUT / "bbbc039_in_dsb2018.json").read_text())
    return [k for k, v in info.items() if v["split"] == split and not v["dsb_match"]]


def save(name: str, res, extra: dict | None = None) -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    pooled = res.pooled()
    clean = res.subset(clean_images(res.split))
    doc = {"dataset": "BBBC039", "data_type": "real (expert annotations)",
           "split": res.split, "method": res.method, "params": res.params,
           "pooled": pooled,
           "pooled_not_in_dsb2018": clean.pooled() if clean.images else None,
           "versions": library_versions(),
           "date": time.strftime("%Y-%m-%d"), **(extra or {})}
    (OUT / f"{name}.json").write_text(json.dumps(doc, indent=2))
    rows = res.per_image()
    with open(OUT / f"{name}_per_image.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return pooled


def show(label: str, p: dict) -> None:
    print(f"{label:28s} n={p['n_true']:5d}/{p['n_pred']:5d}  P={p['precision']:.3f} "
          f"R={p['recall']:.3f} F1={p['f1']:.3f} AP={p['ap']:.3f} IoU={p['mean_iou']:.3f} "
          f"splits={p['splits']} merges={p['merges']} |cnt err|={p['mean_abs_count_error']:.1f}")


def load_params(path: str | None) -> dict:
    return json.loads(Path(path).read_text()) if path else {}


# --- tuning -------------------------------------------------------------------------

GRID = {
    "threshold_method": ["otsu", "li"],
    "min_seed_distance": [4, 6, 8, 10],
    "seed_smoothing": [0.0, 1.0, 2.0],
    "denoise_size": [1.0, 2.0],
    "background": ["none", "opening"],
    "min_area": [15, 30],
}


def grid_params(combo: dict) -> dict:
    return {
        "preprocess": {"background": combo["background"], "background_radius": 30,
                       "denoise": "gaussian", "denoise_size": combo["denoise_size"]},
        "detection": {"threshold_method": combo["threshold_method"],
                      "min_seed_distance": combo["min_seed_distance"],
                      "seed_smoothing": combo["seed_smoothing"],
                      "min_area": combo["min_area"]},
    }


_TRAIN = None


def _score(combo: dict) -> tuple[dict, dict]:
    global _TRAIN
    if _TRAIN is None:
        _TRAIN = list(load_bbbc039(DATA, "training"))
    return combo, run_benchmark(_TRAIN, params=grid_params(combo)).pooled()


def tune(workers: int) -> None:
    keys = list(GRID)
    combos = [dict(zip(keys, v, strict=True)) for v in itertools.product(*GRID.values())]
    print(f"{len(combos)} combinations on the training split, objective = pooled AP")
    t0 = time.time()
    with ProcessPoolExecutor(workers) as ex:
        results = list(ex.map(_score, combos, chunksize=2))
    results.sort(key=lambda r: -r[1]["ap"])
    OUT.mkdir(parents=True, exist_ok=True)
    table = [{**c, **{k: round(p[k], 4) for k in ("precision", "recall", "f1", "ap",
                                                    "mean_iou")},
              "splits": p["splits"], "merges": p["merges"]} for c, p in results]
    with open(OUT / "tuning_training.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)
    best = grid_params(results[0][0])
    (OUT / "tuned_params.json").write_text(json.dumps(best, indent=2))
    print(f"done in {time.time() - t0:.0f} s; top 5:")
    for c, p in results[:5]:
        show(json.dumps(c), p)
    print("worst:")
    show(json.dumps(results[-1][0]), results[-1][1])


# --- stress tests -------------------------------------------------------------------

def _degraders(seed: int = 0):
    """Image degradations applied to the raw 12-bit data. Each is (name, function)."""
    def noise(sd):
        def f(im):
            rng = np.random.default_rng(seed)
            return np.clip(im + rng.normal(0, sd, im.shape), 0, None)
        return f

    def contrast(k, sd=10):
        # Scaling alone changes nothing for Otsu (it is scale-invariant), so low contrast
        # is modelled as weaker signal over the same camera noise floor.
        def f(im):
            bg = np.median(im)
            rng = np.random.default_rng(seed)
            return np.clip(bg + (im.astype(float) - bg) * k + rng.normal(0, sd, im.shape),
                           0, None)
        return f

    def blur(s):
        return lambda im: ndi.gaussian_filter(im.astype(float), s)

    def gradient(g):
        def f(im):
            ramp = np.linspace(0, g * np.median(im), im.shape[1])[None, :]
            return im + ramp
        return f

    yield "original", None
    for sd in (10, 25, 50):
        yield f"gaussian noise sd={sd}", noise(sd)
    for k in (0.5, 0.25):
        yield f"signal x{k} + noise sd=10", contrast(k)
    for s in (1.5, 3.0):
        yield f"blur sigma={s}", blur(s)
    for g in (2.0, 5.0):
        yield f"illumination ramp {g}x median", gradient(g)


def stress(params: dict, split: str, method: str = "classical-watershed",
           only: list[str] | None = None, clean: bool = False) -> None:
    images = list(load_bbbc039(DATA, split))
    if clean:
        keep = set(clean_images(split))
        images = [i for i in images if i.name in keep]
    corrected = json.loads(json.dumps(params))
    corrected.setdefault("preprocess", {})["background"] = "opening"
    runs = [(n, f, params, "") for n, f in _degraders() if not only or n in only]
    if method == "classical-watershed" and not only:
        runs += [(n, f, corrected, "background=opening")
                 for n, f in _degraders() if n.startswith(("original", "illumination"))]
    rows = []
    for name, fn, prm, note in runs:
        p = run_benchmark(images, method=method, params=prm, transform=fn).pooled()
        show(f"{name} {note}", p)
        rows.append({"condition": name, "correction": note or "params as given",
                     **{k: round(p[k], 4) for k in ("precision", "recall", "f1", "ap",
                                                    "mean_iou")},
                     "splits": p["splits"], "merges": p["merges"]})
    tag = "" if method == "classical-watershed" and not clean else f"_{method}"
    tag += "_not_in_dsb" if clean else ""
    with open(OUT / f"stress_{split}{tag}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def generalise(method: str, params_file: str | None, name: str) -> None:
    """Score one method, with parameters frozen from BBBC039, on the fluorescence
    images of the BBBC038 stage 1 test set and the scored stage 2 test images."""
    params = load_params(params_file)
    for part in ("stage1_test", "stage2"):
        images = list(load_bbbc038(DATA038, part))
        res = run_benchmark(images, method=method, params=params)
        info = {}
        for im in images:
            areas = np.bincount(im.labels.ravel())[1:]
            areas = areas[areas > 0]
            info[im.name] = {"height": im.image.shape[0], "width": im.image.shape[1],
                             "gt_median_area_px": float(np.median(areas))}
        pooled = res.pooled()
        doc = {"dataset": "BBBC038", "part": part,
               "data_type": "real (Data Science Bowl 2018 annotations), fluorescence only",
               "method": method, "params": res.params, "params_file": params_file,
               "n_images": len(images), "pooled": pooled, "versions": library_versions(),
               "date": time.strftime("%Y-%m-%d")}
        OUT.mkdir(parents=True, exist_ok=True)
        stem = f"bbbc038_{part}_{name}"
        (OUT / f"{stem}.json").write_text(json.dumps(doc, indent=2))
        rows = [{**r, **info[r["image"]]} for r in res.per_image()]
        with open(OUT / f"{stem}_per_image.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        show(f"{part} {name}", pooled)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("eval")
    e.add_argument("--split", required=True, choices=["training", "validation", "test"])
    e.add_argument("--params")
    e.add_argument("--name")
    e.add_argument("--method", default="classical-watershed")
    t = sub.add_parser("tune")
    t.add_argument("--workers", type=int, default=4)
    s = sub.add_parser("stress")
    s.add_argument("--params")
    s.add_argument("--split", default="validation")
    s.add_argument("--method", default="classical-watershed")
    s.add_argument("--only", nargs="*", help="condition names to run (default: all)")
    s.add_argument("--clean", action="store_true", help="only images not in DSB 2018")
    g = sub.add_parser("generalise", help="BBBC038 fluorescence test images")
    g.add_argument("--method", default="classical-watershed")
    g.add_argument("--params")
    g.add_argument("--name", required=True)
    a = ap.parse_args()
    if a.cmd == "eval":
        res = run_benchmark(load_bbbc039(DATA, a.split), method=a.method,
                            params=load_params(a.params))
        name = a.name or f"{a.split}_{Path(a.params).stem if a.params else 'defaults'}"
        show(name, save(name, res, {"params_file": a.params}))
        show(name + " (not in DSB)", res.subset(clean_images(a.split)).pooled())
    elif a.cmd == "generalise":
        generalise(a.method, a.params, a.name)
    elif a.cmd == "tune":
        tune(a.workers)
    else:
        stress(load_params(a.params), a.split, a.method, a.only, a.clean)


if __name__ == "__main__":
    main()
