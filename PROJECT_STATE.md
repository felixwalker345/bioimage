# Project state

_Last updated: 2026-12-18_

## Current phase
**Phase 3 — segmentation: complete.** Next: Phase 4 (quantification: per-nucleus measurements, population statistics, CSV export).

## Application status
A user can upload a PNG, JPEG, TIFF, multipage TIFF, ImageJ TIFF or OME-TIFF in the browser, view it with zoom/pan, switch channel / z / t, change display contrast, and inspect metadata including physical calibration and its source. Invalid files give clear errors. In the Analysis tab the user sets preprocessing, thresholding, seed and watershed parameters and runs the classical segmentation method. The viewer shows each nucleus as a coloured region or outline (or the raw mask), optional seed markers, and the processed image, distance map or background. Clicking a nucleus outlines it and shows its area (px, and µm² when calibrated), centroid and a border flag. Every run stores a provenance manifest, the label image and intermediates. No measurement table or export yet.

Verified 2026-12-18: 86 Python tests pass, 3 frontend unit tests pass, browser smoke test passes against live servers (59 regions for 60 synthetic nuclei; click-to-inspect works), notebooks 01 and 02 execute.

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
- Dim nuclei below the global threshold are missed (visible in notebook 01); the local method or a lower threshold scale helps.
- Whole image is held in memory; very large images (> few GB) are not supported.

## Immediate next actions
1. Phase 4: `measure` module (area, perimeter, centroid, bbox, axes, eccentricity, aspect ratio, solidity, extent, circularity; intensity mean/integrated/SD on the raw plane; units), population summaries, border/QC flags per nucleus; API + measurement table, histograms (Plotly), CSV export with manifest.
2. Validate measurement formulas on synthetic discs/ellipses of known geometry (including perimeter bias).
3. Phase 5: BBBC039 download script and benchmark runner (hosts already allowed).
