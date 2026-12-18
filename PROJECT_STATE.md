# Project state

_Last updated: 2026-12-18_

## Current phase
**Phase 1 — application foundation: complete.** Next: Phase 2 (preprocessing and nucleus detection).

## Application status
A user can upload a PNG, JPEG, TIFF, multipage TIFF, ImageJ TIFF or OME-TIFF in the browser, view it with zoom/pan, switch channel / z / t, change display contrast, and inspect metadata including physical calibration and its source. Invalid files give clear errors. No analysis yet.

Verified 2026-12-18: 46 Python tests pass, 3 frontend unit tests pass, browser smoke test (`frontend/e2e/smoke.mjs`) passes against live servers.

## Completed
- Phase 0: research, critical review, architecture (`docs/PHASE0_SPECIFICATION.md`).
- `bioimage_engine.io`: format detection by content; TCZYX normalisation; OME and ImageJ calibration with unit conversion and plausibility check; generic TIFF dpi deliberately ignored; unlabelled TIFF pages treated as z with a warning; RGB/alpha handling; JPEG lossy warning; XML parsed with defusedxml.
- `bioimage_engine.display`: percentile / min–max / dtype-range contrast windows, 8-bit display rendering separate from analysis data.
- `bioimage_engine.synthetic`: synthetic nuclei images with exact ground truth; sample files in `data/samples/` (all synthetic).
- Backend (FastAPI): upload with size limit and validation, list, metadata, delete, display PNG with window headers; storage keeps original bytes + SHA-256.
- Frontend (React + TS + Mantine): upload button and drag-and-drop, image list, zoom/pan viewer (wheel zoom around cursor, fit, 1:1, pixelated at high zoom), cursor position in px and µm, channel/z/t selectors, contrast modes, metadata panel with file notes.

## Decisions
- D1 Frontend: React + TypeScript, thin (Felix, 2026-12-18).
- D2 GitHub repo: **awaiting Felix.** Code currently lives in the container repo and is mirrored to the project files folder.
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
- Whole image is held in memory; very large images (> few GB) are not supported.

## Immediate next actions
1. Get D2 (GitHub repo) answer; push.
2. Phase 2: `preprocess` module (background subtraction, Gaussian/median), thresholding (Otsu, Li, local), seed detection; API `POST /runs`; UI parameter panel and overlays for mask and seeds.
3. First learning notebook: thresholding and Otsu's method.
