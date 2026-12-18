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

## 2026-12-18 — Phase 3
- Engine: `segmentation` (marker-controlled watershed, distance/intensity landscapes, compactness, border flags), `methods` registry with `classical-watershed`, object-level evaluation (IoU matrix, F1, DSB AP, splits/merges), label overlays.
- Backend: methods listing, segmentation runs validated per method, generic analysis layers, nucleus lookup with outline polygon.
- Frontend: segmentation panel, overlay modes (nuclei/outlines/mask), opacity, seeds toggle, click-to-inspect with highlighted outline and area in px/µm².
- Learning notebook 02 (watershed and scoring).
- Tests: 86 Python, 3 frontend unit, extended browser smoke test.

## 2026-12-18 — Phase 4
- Engine: `measure` (per-nucleus shape, intensity, spatial features with units and definitions; population summary), `overlay.annotated_rgb`.
- Backend: measurements stored with each segmentation; measurement JSON, CSV export (units in headers), ZIP export (CSV, summary, manifest, label TIFF, annotated PNG, README); object lookup by label.
- Frontend: results panel with summary, sortable measurement table and charts (histogram, scatter, spatial map) linked to the viewer selection; CSV/ZIP export buttons.
- Fixed: Freedman–Diaconis bin count (was inverted) caught by visual check; ruff configuration that had silently stopped linting.
- Learning notebook 03 (measurements).
- Tests: 104 Python, 7 frontend unit, extended browser smoke test.

## 2026-12-18 — Phase 5: validation on real data
- Engine: `datasets` (BBBC039 loader, map-coloured mask decoder, official split) and `benchmark` (per-image and pooled metrics: precision, recall, F1, AP 0.5:0.95, IoU, Dice, splits, merges, counting error).
- Scripts: `download_bbbc039.py` (checksums, safe unzip), `run_benchmark.py` (eval, training-split grid search, stress tests).
- Results: BBBC039 test split F1 0.898, AP 0.637 (tuned on training only, frozen before test); error analysis, stress tests and measurement agreement in VALIDATION.md. Raw results in `validation/results/`.
- Notebook 04 (validation). Tests for the mask decoder and benchmark scoring.
