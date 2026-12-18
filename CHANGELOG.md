# Changelog

## 2026-12-18
- Phase 0: repository skeleton; Phase 0 specification (research, critical review, architecture, roadmap, dependencies, risks); initial project documents.

## 2026-12-18 — Phase 1
- Engine: `io` (PNG/JPEG/TIFF/multipage/ImageJ/OME-TIFF loading, calibration, TCZYX), `display` (contrast windows, 8-bit rendering), `synthetic` (ground-truth test images).
- Backend: FastAPI app with upload/list/get/delete/display endpoints; filesystem storage with SHA-256.
- Frontend: React + TypeScript + Mantine shell with zoom/pan viewer, channel/z/t controls, contrast modes, metadata panel, drag-and-drop upload, error display.
- Tests: 46 Python tests, 3 frontend unit tests, Playwright smoke test.
- Synthetic sample images in `data/samples/`.

## 2026-12-18 — Phase 2
- Engine: `preprocess` (opening background subtraction, Gaussian/median denoising), `detection` (Otsu/Li/triangle/local/manual thresholds, mask clean-up, distance or intensity seeds, QC warnings), `evaluate.score_detection`, `provenance`, `overlay`.
- Backend: detection runs with provenance manifests stored on disk; result layer PNGs; parameter defaults/schema endpoint.
- Frontend: Analysis tab with parameter controls and help text; result summary and warnings; mask overlay, seed markers, processed/distance/background layers.
- Learning notebook 01 (thresholding and seeds) and its build script.
- Tests: 66 Python, 3 frontend unit, extended browser smoke test.
