# Project state

_Last updated: 2026-12-20 (v1.3.0)_

## Current phase
**Complete — version 1.0.0, finalised 2026-12-19 at Felix's request.** The repository is public (github.com/felixwalker345/bioimage, BSD-3). Phases 0–7 done; Phase 8 extensions done: cell-cycle staging from DNA content and local background correction. A completion review against the directive's definition of success is below; every criterion is met except the one only Felix can complete (understanding the methods; materials are in `notebooks/`, `exercises/` and `docs/HOW_KARYO_WORKS.md`).

v1.1.0 added a first-use tutorial and v1.2.0 redesigned the interface (layout, workflow and visuals; phone and tablet layouts), both at Felix's request; see CHANGELOG and `docs/UI_DESIGN.md`. No other work is in progress. Anything further is optional future work (end of this file).

## Application status
A user can upload a PNG, JPEG, TIFF, multipage TIFF, ImageJ TIFF or OME-TIFF in the browser, view it with zoom/pan, switch channel / z / t, change display contrast, and inspect metadata including physical calibration and its source. Invalid files give clear errors. In the Analysis tab the user sets preprocessing, thresholding, seed and watershed parameters and runs the classical segmentation method. The viewer shows each nucleus as a coloured region or outline, optional seeds, and intermediate layers; clicking a nucleus outlines it. Below the viewer a results panel shows a population summary (counts, density and Clark–Evans R when calibrated, mean ± SD and median/IQR of shape and intensity features), a sortable measurement table linked to the viewer, and charts (histogram, scatter, spatial map; points select nuclei). Exports: CSV with units in headers, and a ZIP with measurements, summary, provenance manifest, label TIFF and annotated PNG. Analyses run as background jobs with a progress indicator; a Batch section analyses all loaded images with the same settings (per-image table, combined CSV/ZIP); each nucleus carries QC flags; the pixel size can be entered by hand; past runs of an image can be reopened.

The Analysis tab has a method picker: Cellpose-SAM (default when the `ml` extra is installed, else StarDist, else classical), StarDist, classical watershed; deep-learning methods show their model settings, and only layers the method produces are offered.

Phase 7 polish (2026-12-19): running jobs can be cancelled (they stop after the current image); a "Flagged" overlay colours nuclei by QC flag with per-flag counts; "Compare images" after a batch shows every nucleus of one measurement per image as a strip plot with medians (border nuclei excluded by default; click a point to open that image); an 8.7-megapixel image (2080 × 4176, 2 358 nuclei) analyses in ~8 s classical / ~11 s StarDist, StarDist tiles large images automatically.

Verified 2026-12-19 (Phase 7 polish): 121 Python tests pass (+2 slow model tests, StarDist one re-run with tiling), 7 frontend unit tests pass, browser smoke test passes including the flagged overlay and the batch comparison chart; a separate browser run with the 8.7-megapixel mosaic loaded, segmented with StarDist and showed all 2 358 table rows without page errors. Job cancel is tested in the backend only (a browser test would need a slow run).

Verified 2026-12-19 (Phase 7): 117 Python tests pass (+2 slow model tests with KARYO_ML_TESTS=1), 7 frontend unit tests pass, browser smoke test passes including StarDist, manual calibration and a 2-image batch. Earlier, 2026-12-18: 104 Python tests pass, 7 frontend unit tests pass, browser smoke test passes against live servers (segmentation → summary → table → linked selection → charts → CSV/ZIP export), notebooks 01–03 execute.

## Completed
- Phase 0: research, critical review, architecture (`docs/PHASE0_SPECIFICATION.md`).
- `karyo_engine.io`: format detection by content; TCZYX normalisation; OME and ImageJ calibration with unit conversion and plausibility check; generic TIFF dpi deliberately ignored; unlabelled TIFF pages treated as z with a warning; RGB/alpha handling; JPEG lossy warning; XML parsed with defusedxml.
- `karyo_engine.display`: percentile / min–max / dtype-range contrast windows, 8-bit display rendering separate from analysis data.
- `karyo_engine.synthetic`: synthetic nuclei images with exact ground truth; sample files in `data/samples/` (all synthetic).
- Backend (FastAPI): upload with size limit and validation, list, metadata, delete, display PNG with window headers; storage keeps original bytes + SHA-256.
- Phase 2 engine: `preprocess` (opening background subtraction, Gaussian/median), `detection` (threshold, clean-up, distance/intensity seeds, QC warnings), `evaluate.score_detection`, `provenance`, `overlay`.
- Phase 2 backend: `POST /api/images/{id}/detections`, `GET /api/detections/{id}`, layer PNGs, `GET /api/detection-params` (defaults + schema descriptions). Runs stored in `workspace/analyses/<id>/` (manifest.json + arrays.npz).
- Phase 2 frontend: Analysis tab with parameter panel and help text, results and warnings, layer switching, mask overlay with opacity, seed markers.
- Learning notebook `notebooks/01_thresholding_and_seeds.ipynb` (built by `scripts/build_notebooks.py`).
- Phase 3 engine: `segmentation` (marker-controlled watershed on distance or intensity landscape, compactness, border flags), `methods` (registry + `SegmentationMethod` protocol, `classical-watershed`), `evaluate` object metrics (IoU matrix, TP/FP/FN at IoU > t, F1, DSB AP 0.5:0.95, splits/merges), `overlay.labels_overlay_rgba`.
- Phase 3 backend: `GET /api/methods`, `POST /api/images/{id}/segmentations`, generic `/api/analyses/{id}/layers/*.png` (labels, outlines, landscape…), `GET /api/analyses/{id}/objects/at`.
- Phase 3 frontend: Analysis panel with watershed section, overlay modes, click-to-inspect with highlighted outline.
- Learning notebook `notebooks/02_watershed_and_scoring.ipynb`.
- Phase 4 engine: `measure` (28 per-nucleus features incl. Crofton perimeter, moments ellipse, circularity, solidity, convexity, raw intensity incl. background-subtracted integrated intensity, saturation, nearest-neighbour distance, border flag; µm columns when isotropically calibrated; `summarise` with border-excluded shape stats, density, Clark–Evans R), `overlay.annotated_rgb`.
- Phase 4 backend: measurements computed with each segmentation; `/measurements`, `/export.csv`, `/export.zip`, `/objects/{label}`; summary in manifest.
- Phase 4 frontend: ResultsPanel (summary, table, charts via lazily loaded Plotly basic bundle), linked selection, export buttons; `stats.histogram` (Freedman–Diaconis).
- Learning notebook `notebooks/03_measuring_nuclei.ipynb`.
- Phase 5: `datasets` (BBBC039 loader, map-coloured mask decoder, official split), `benchmark` (per-image and pooled F1, AP 0.5:0.95, IoU, Dice, splits, merges, counting error), `scripts/download_bbbc039.py` (checksums), `scripts/run_benchmark.py` (eval / tune / stress). Results in `validation/results/` and VALIDATION.md. Headline (test split, tuned, frozen before test): F1 0.898, AP 0.637, mean IoU 0.895; area under-estimated ~4 %. Notebook `04_validation`.
- Phase 6: `dl_methods` (StarDist `2D_versatile_fluo`, Cellpose-SAM `cpsam_v2`, optional `ml` extra), contamination check (43/200 BBBC039 images are in DSB 2018; scores reported on the 41 clean test images), benchmark timing and subsets, stress tests per method, measurement agreement, paired bootstrap comparison. Clean test F1: classical 0.896, StarDist 0.950, Cellpose-SAM 0.956. UI method picker, StarDist default. Notebook `05_deep_learning_comparison`.
- Phase 7: background jobs (`backend/jobs.py`), batch panel (all images, per-image table, combined CSV/ZIP), per-nucleus `qc_flags` (validated: flagged nuclei are wrong 3–4× more often), manual calibration (PUT `/calibration`), past analyses list/reopen.
- Phase 8 (cell cycle): `cellcycle` engine module (usable-nucleus filter, KDE peak finding with G2-arrest check, sub-G1 / >4N outliers, mixture-model fit, per-image normalisation, model curves), `cellcycle_report` backend module, `GET /api/analyses/{id}/cell-cycle` and `GET /api/jobs/{id}/cell-cycle`, CellCyclePanel (stacked DNA histogram with model curves, phase table, warnings, per-image fractions, assumption text), `scripts/export_dna_content.py`, notebook 06.
- Frontend (React + TS + Mantine): upload button and drag-and-drop, image list, zoom/pan viewer (wheel zoom around cursor, fit, 1:1, pixelated at high zoom), cursor position in px and µm, channel/z/t selectors, contrast modes, metadata panel with file notes.

- v1.1.0 (2026-12-19): first-use guided tutorial with a bundled real sample image (see CHANGELOG).
- v1.2.0 (2026-12-19): interface redesign (`docs/UI_DESIGN.md`): toolbar, image library, black canvas, inspector with Analyse / Results / Info, data drawer, phone and tablet layouts, light and dark. Verified: smoke test and tutorial test pass (tutorial at 1440×860 and 390×844), 133 Python tests, 8 frontend unit tests.
- v1.3.0 (2026-12-20): project renamed from BioImage to Karyo (Felix's choice). Python packages are now `karyo_engine` / `karyo_backend`, environment variables `KARYO_*`. The GitHub repository is still `felixwalker345/bioimage`. Files in `validation/results/` keep the old `bioimage_engine` name because they record what produced them.

Note: the "Application status" paragraphs above describe features in the pre-1.2 layout; the features are unchanged, but their places in the UI are as described in `docs/UI_DESIGN.md`.

## Review against the directive's definition of success (2026-12-19)
Checked from a fresh clone of GitHub `main` (no deep-learning extra): `uv sync`, 131 Python tests pass (2 model tests skipped by design), lint clean, `npm ci`, 7 frontend tests, production build, browser smoke test passes with the classical method as default.

| Criterion | Status | Evidence |
|---|---|---|
| Functioning browser application | Met | Smoke test (upload → segment → inspect → measure → batch → export) on fresh clone and full install |
| Microscopy images can be imported | Met | PNG, JPEG, TIFF, multipage TIFF, ImageJ TIFF, OME-TIFF; calibration kept with its source |
| Nuclei automatically detected | Met | Seeds (classical) or network detections |
| Individual nuclei segmented | Met | Three methods with one label-image interface |
| Measurements extracted | Met | 30 per-nucleus features, population summary |
| Annotated images displayed | Met | Label, outline, flagged overlays; click to inspect |
| Quantitative data exported | Met | CSV, ZIP (labels TIFF, annotated PNG, provenance) |
| Tested against reference data | Met | BBBC039 (tuned on train, test once), BBBC038 generalisation |
| Performance limitations documented | Met | VALIDATION.md, Known limitations below |
| Architecture understandable | Met | ARCHITECTURE.md; engine independent of web app |
| User understands the principal methods | **Not verifiable by me** | Notebooks 01–06, `docs/HOW_KARYO_WORKS.md` (with self-check questions) and `exercises/` (six functions to write, checked by tests) are in place. Only Felix can do this part. |

Gap found and fixed in this review: the hands-on exercises promised in Phase 0 (D3) had never been written; they now exist in `exercises/`. The README was also out of date (it still said Phase 1).

## Decisions
- D1 Frontend: React + TypeScript, thin (Felix, 2026-12-18).
- D2 GitHub repo: private repo github.com/felixwalker345/bioimage (Felix, 2026-12-18).
- D3 Hands-on level: proceeding with guided notebooks + optional Felix-written functions.
- D4 v1 scope: 2D fluorescence nuclear stains.
- D5 BBBC hosts allowed in the sandbox network (Felix, 2026-12-18).
- Phase 6 scope: benchmark both Cellpose-SAM and StarDist, as an optional `ml` extra (Felix, 2026-12-18). huggingface.co and us.aws.cdn.hf.co allowed for Cellpose weights (Felix).
- D6 Default method: StarDist; classical and Cellpose-SAM selectable (Felix, 2026-12-19). Superseded by D7.
- D7 Default method: Cellpose-SAM, chosen by Felix on 2026-12-19 after the BBBC038 check (most accurate, F1 0.89 vs 0.84, and robust to nucleus size), accepting ~10-15 s per image on CPU, a ~1 min first model load and non-commercial weights. Fallback when not installed: StarDist, then classical.

## Architectural decisions in force
- Engine is a standalone package; web app, notebooks, benchmarks call it.
- Every segmentation method will return an integer label image.
- Analysis on original data only; display rendering is separate.
- Pixel units unless calibration comes from OME/ImageJ metadata or the user; source always recorded.
- Local filesystem storage, no database. One folder per image (`workspace/images/<id>/`).
- scikit-image + SciPy + tifffile; no OpenCV.

## Known limitations / bugs
- On a phone the app shows one pane at a time (Images, Image, Analysis, Data). It works, but long tables and charts are easier on a larger screen. The phone layout is tested in a desktop browser at phone size, not on a real device.
- Only the first series of a multi-series TIFF is loaded (warned).
- TIFF with both RGB samples and separate channels is rejected.
- Duplicate uploads of the same file are stored twice.
- Morphological-opening background is inaccurate within ~2 radii of the image border (documented).
- Analysis results are cleared when the plane changes (past runs can be reopened from the history list).
- Phase 3 acceptance on synthetic data: F1@0.5 ≥ 0.98 and mean matched IoU ≈ 0.93, but only 93–97 % of matched nuclei (not all) reach IoU ≥ 0.8; the shortfall is touching pairs with misplaced boundaries and occasional merges.
- `POST /api/images/{id}/detections` (Phase 2) is kept for API use; the UI now uses segmentations.
- Shape features are unreliable for very small nuclei (radius < ~8 px; circularity can exceed 1) — documented, not flagged per nucleus yet.
- Local background (ring 2–8 px) can be inflated by an unsegmented bright object beside a nucleus; the uneven-background warning (score > 0.25) fires on 1 of 197 BBBC039 images for that reason.
- Clark–Evans R has no edge correction and no significance test (stated in UI).
- Anisotropic pixel sizes are not converted to µm (pixel units only).
- Dim nuclei below the global threshold are missed (visible in notebook 01); the local method or a lower threshold scale helps.
- Real-data validation (BBBC039 test): ~15 % of nuclei not matched. Merges are the largest error (worst image: small, packed nuclei; the 8 px seed spacing assumes nucleus size); missed nuclei are mostly small (< 100 px) or dim (below the global Otsu threshold). Area is biased ~4 % low.
- Split/merge counts now use a containment rule (changed in Phase 5; the IoU ≥ 0.1 rule missed clumps).
- Uneven illumination badly hurts the default (no background correction) setting; background subtraction fixes it (VALIDATION.md stress tests).
- Accuracy on new images is lower than on BBBC039: on BBBC038 F1 classical 0.66, StarDist 0.84, Cellpose-SAM 0.89. StarDist drops to 0.80 on images whose nuclei are ≥ 40 px across (0.91 if the image is rescaled using the true size; automatic size estimation did not help). Cellpose-SAM's BBBC038 scores may be flattered by training-data overlap.
- With Cellpose-SAM as default, a batch of 100 images takes ~20 min on this CPU; StarDist (~0.3 s per image) is the fast alternative, with lower accuracy on large nuclei.
- Jobs run one at a time in one worker thread; a long Cellpose-SAM batch delays later single-image runs. Cancel stops a job only between images, not inside one (a single Cellpose-SAM image still runs to the end).
- Batch uses the current channel for every image and z = t = 0.
- The `ml` extra is large (~8 GB in this sandbox, CUDA PyTorch wheels); `uv run` without `--extra ml` silently uninstalls it.
- StarDist outlines are ~4 % larger than annotations, classical ~4 % smaller; Cellpose-SAM ~1 %.
- Whole image is held in memory; very large images (> few GB) are not supported. Measured cost: segmentation ~0.3 s per megapixel (classical), measurement ~1.7 ms per nucleus (the largest share on crowded images), so 10 000 nuclei take ~17 s to measure. The measurement table renders every row (no virtual scrolling); fine at ~2 400 rows, untested beyond.

- Cell-cycle staging measures DNA content, not phase: G2 and M are not separated, and two merged G1 nuclei look like one G2/M nucleus. Fractions carry random error of roughly 2–12 percentage points (synthetic tests; larger for small n and wide peaks). The flat-S assumption is an approximation. Pooled reports normalise each image by its own G1 peak, which assumes each image contains a G1 population.

- Phase 8 (local background, 2026-12-19): per-nucleus ring background (`background_local`, `intensity_integrated_localbg`), `background_unevenness` in the summary with a warning above 0.25; cell-cycle staging uses it. Under a 2× illumination ramp, staging with the global background failed (G1 CV 0.25) and with the local one matched the original (G1 CV 0.10, 99 % same calls).

## Optional future work (not started)
- Felix: work through `exercises/` and the self-check questions in `docs/HOW_KARYO_WORKS.md`.
- Validate cell-cycle staging on a dataset with a direct phase marker (EdU or phospho-histone H3).
- More morphology and texture features; a second marker channel.
- Virtual scrolling for the measurement table if images with > 5 000 nuclei become common.
- A hosted demo (classical method fits Render's free 512 MB plan; peak ~220 MB on a sample image). Not chosen on 2026-12-19.
