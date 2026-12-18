# Project state

_Last updated: 2026-12-18_

## Current phase
**Phase 2 — preprocessing and detection: complete.** Next: Phase 3 (marker-controlled watershed segmentation).

## Application status
A user can upload a PNG, JPEG, TIFF, multipage TIFF, ImageJ TIFF or OME-TIFF in the browser, view it with zoom/pan, switch channel / z / t, change display contrast, and inspect metadata including physical calibration and its source. Invalid files give clear errors. In the Analysis tab the user can set preprocessing (background subtraction, Gaussian/median denoising), choose a threshold method (Otsu, Li, triangle, local, manual), clean the mask, and detect one seed per candidate nucleus. The viewer overlays the foreground mask and seeds and can show the processed image, distance map and background. Every run stores a provenance manifest. Nuclei are not yet segmented into individual regions.

Verified 2026-12-18: 66 Python tests pass, 3 frontend unit tests pass, browser smoke test passes against live servers (finds 59 seeds for 60 synthetic nuclei), learning notebook 01 executes.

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
- Detection results are cleared when the plane changes; there is no list of past runs in the UI yet (they are stored on disk).
- Dim nuclei below the global threshold are missed (visible in notebook 01); the local method or a lower threshold scale helps.
- Whole image is held in memory; very large images (> few GB) are not supported.

## Immediate next actions
1. Phase 3: `segmentation` module (marker-controlled watershed on the distance map or intensity, restricted to the mask), method registry with a common `SegmentationResult`, label overlay with outlines, click-to-select nucleus.
2. Notebook 02: distance transform and watershed.
3. Start Phase 5 dataset download script early (BBBC039) so the watershed can be checked against real annotations as soon as it exists.
