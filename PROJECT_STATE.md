# Project state

_Last updated: 2026-12-18_

## Current phase
**Phase 4 — quantification: complete.** Next: Phase 5 (validation on real annotated data, BBBC039).

## Application status
A user can upload a PNG, JPEG, TIFF, multipage TIFF, ImageJ TIFF or OME-TIFF in the browser, view it with zoom/pan, switch channel / z / t, change display contrast, and inspect metadata including physical calibration and its source. Invalid files give clear errors. In the Analysis tab the user sets preprocessing, thresholding, seed and watershed parameters and runs the classical segmentation method. The viewer shows each nucleus as a coloured region or outline, optional seeds, and intermediate layers; clicking a nucleus outlines it. Below the viewer a results panel shows a population summary (counts, density and Clark–Evans R when calibrated, mean ± SD and median/IQR of shape and intensity features), a sortable measurement table linked to the viewer, and charts (histogram, scatter, spatial map; points select nuclei). Exports: CSV with units in headers, and a ZIP with measurements, summary, provenance manifest, label TIFF and annotated PNG.

Verified 2026-12-18: 104 Python tests pass, 7 frontend unit tests pass, browser smoke test passes against live servers (segmentation → summary → table → linked selection → charts → CSV/ZIP export), notebooks 01–03 execute.

## Completed
- Phase 0: research, critical review, architecture (`docs/PHASE0_SPECIFICATION.md`).
- `bioimage_engine.io`: format detection by content; TCZYX normalisation; OME and ImageJ calibration with unit conversion and plausibility check; generic TIFF dpi deliberately ignored; unlabelled TIFF pages treated as z with a warning; RGB/alpha handling; JPEG lossy warning; XML parsed with defusedxml.
- `bioimage_engine.display`: percentile / min–max / dtype-range contrast windows, 8-bit display rendering separate from analysis data.
- `bioimage_engine.synthetic`: synthetic nuclei images with exact ground truth; sample files in `data/samples/` (all synthetic).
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
- Frontend (React + TS + Mantine): upload button and drag-and-drop, image list, zoom/pan viewer (wheel zoom around cursor, fit, 1:1, pixelated at high zoom), cursor position in px and µm, channel/z/t selectors, contrast modes, metadata panel with file notes.

## Decisions
- D1 Frontend: React + TypeScript, thin (Felix, 2026-12-18).
- D2 GitHub repo: private repo github.com/felixwalker345/bioimage (Felix, 2026-12-18).
- D3 Hands-on level: proceeding with guided notebooks + optional Felix-written functions.
- D4 v1 scope: 2D fluorescence nuclear stains.
- D5 BBBC hosts allowed in the sandbox network (Felix, 2026-12-18).

## Architectural decisions in force
- Engine is a standalone package; web app, notebooks, benchmarks call it.
- Every segmentation method will return an integer label image.
- Analysis on original data only; display rendering is separate.
- Pixel units unless calibration comes from OME/ImageJ metadata or the user; source always recorded.
- Local filesystem storage, no database. One folder per image (`workspace/images/<id>/`).
- scikit-image + SciPy + tifffile; no OpenCV.

## Known limitations / bugs
- Only the first series of a multi-series TIFF is loaded (warned).
- TIFF with both RGB samples and separate channels is rejected.
- No UI yet for entering a calibration manually (engine function `with_calibration` exists).
- Duplicate uploads of the same file are stored twice.
- Morphological-opening background is inaccurate within ~2 radii of the image border (documented).
- Analysis results are cleared when the plane changes; there is no list of past runs in the UI yet (they are stored on disk).
- Phase 3 acceptance on synthetic data: F1@0.5 ≥ 0.98 and mean matched IoU ≈ 0.93, but only 93–97 % of matched nuclei (not all) reach IoU ≥ 0.8; the shortfall is touching pairs with misplaced boundaries and occasional merges.
- `POST /api/images/{id}/detections` (Phase 2) is kept for API use; the UI now uses segmentations.
- Shape features are unreliable for very small nuclei (radius < ~8 px; circularity can exceed 1) — documented, not flagged per nucleus yet.
- Background for intensity subtraction is one global median; no local background yet.
- Clark–Evans R has no edge correction and no significance test (stated in UI).
- Anisotropic pixel sizes are not converted to µm (pixel units only).
- Dim nuclei below the global threshold are missed (visible in notebook 01); the local method or a lower threshold scale helps.
- Whole image is held in memory; very large images (> few GB) are not supported.

## Immediate next actions
1. Phase 5: `scripts/download_bbbc039.py` (CC0; hosts allowed), loader for its masks and official split, benchmark runner reporting F1@0.5, AP 0.5:0.95, mean IoU, splits/merges, counting error, per image and overall; parameter tuning on the training split only, evaluation on the test split; results into VALIDATION.md.
2. Notebook 04: validating against ground truth.
3. Then present Phase 6 (Cellpose/StarDist comparison) plan to Felix before adding heavy dependencies.
