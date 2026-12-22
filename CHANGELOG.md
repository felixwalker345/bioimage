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

## 2026-12-19 — Phase 6: deep-learning comparison
- Engine: `dl_methods` with StarDist (`2D_versatile_fluo`) and Cellpose-SAM (`cpsam_v2`) behind the common method interface; optional `ml` extra; `available` flag in `/api/methods`.
- Benchmark: per-image timing, subset scoring, `--method`; stress tests per method; scores on the 41 BBBC039 test images that are not in DSB 2018 (training-data contamination check, `validation/results/bbbc039_in_dsb2018.json`).
- Results and recommendation in VALIDATION.md; notebook 05.
- UI: method picker in the Analysis tab; StarDist is the default (D6); deep-learning methods show their model settings; only layers a method produces are offered. Backend reports `results.layers`, always stores a mask, and returns 503 when an optional method is not installed.

## 2026-12-19 — Phase 7: refinement
- Background jobs (`backend/jobs.py`, `/api/jobs`): every analysis runs in one worker thread; the UI polls with an elapsed-time indicator.
- Batch processing: analyse all loaded images with one method and parameter set; per-image summary table, combined CSV (with `image` column), ZIP with manifests. One failing image does not stop the batch.
- Per-nucleus QC flags (`qc_flags`: small, large, irregular, border, saturated), counts in the summary, checked against BBBC039.
- Manual calibration entry (file value preserved); list and reopen past analyses of an image.
- Tests: jobs, batch export, failure isolation, history, calibration, QC flags; smoke test covers batch and calibration.

## 2026-12-19 — Phase 7 polish
- Cancel running jobs (`POST /api/jobs/{id}/cancel`; Cancel buttons for single runs and batches). A job stops after the current image; remaining images are marked cancelled.
- "Flagged" overlay layer: nuclei coloured by QC flag (irregular, large, small, saturated), legend with per-flag counts.
- Batch comparison: `GET /api/jobs/{id}/distribution` and a "Compare images" strip plot (one point per nucleus, median bar per image, border nuclei excluded by default, click opens the image).
- Performance (profiled on a 2080 × 4176 BBBC039 mosaic): analysis arrays saved with level-1 deflate (save 3.0 → 1.4 s, file 45 → 47 MB); PNGs encoded at level 3 (display 1.3 → 0.5 s); StarDist tiles images above 1 megapixel (identical labels, prediction memory ~3.8 → ~0.35 GB).
- Tests: distribution endpoint, flagged layer, cancel; smoke test covers flagged overlay and comparison chart.

## 2026-12-19 — Generalisation check (BBBC038)
- Engine: `datasets.load_bbbc038` (DSB run-length annotations, fluorescence filter), `rle_decode`, `to_gray`, `is_fluorescence`.
- `scripts/run_benchmark.py generalise`; results for classical (defaults and tuned), StarDist and Cellpose-SAM on 137 BBBC038 fluorescence test images; nucleus-size breakdown and figure; StarDist rescaling experiments (`scripts/experiment_stardist_rescale*.py`).
- VALIDATION.md section and notebook 05 section 6.

## 2026-12-19 — Default method: Cellpose-SAM (D7)
- The app selects Cellpose-SAM by default (fallback StarDist, then classical), following the BBBC038 result; method description and run-status hint state its speed and first-run model load.
- Smoke test checks the default and runs Cellpose-SAM once on the synthetic image (60 of 60 nuclei).


## 2026-12-19 — Phase 8: cell-cycle staging
- Engine: `cellcycle` (KDE peaks, outlier classes, Dean–Jett-style mixture model, per-image normalisation, model curves) with synthetic-population tests.
- Backend: `cellcycle_report`; `GET /api/analyses/{id}/cell-cycle`, `GET /api/jobs/{id}/cell-cycle`.
- Frontend: "Cell cycle" results tab and pooled batch report (stacked DNA histogram with model curves, phase fractions, warnings, per-image table, assumptions).
- Validation: synthetic gate-vs-model comparison; BBBC039 annotated vs segmented nuclei (`scripts/export_dna_content.py`); notebook 06.

## 2026-12-19 — Phase 8: local background for intensity
- Engine: `local_background` (ring 2–8 px around each nucleus, other nuclei excluded), new columns `background_local` and `intensity_integrated_localbg`, `background_unevenness` in the summary.
- Backend: uneven-background warning (score > 0.25); cell-cycle reports use local-background DNA content (older analyses fall back to the global one).
- Validation: `scripts/experiment_local_background.py` (illumination ramp, VALIDATION.md).

## 2026-12-19 — Completion review
- Fresh-clone check (install, tests, build, browser smoke test) passes.
- `exercises/`: six functions for Felix to write (Otsu, IoU, F1 matching, circularity, local-background intensity, DNA peaks), with tests that skip until written; verified against reference solutions.
- `docs/HOW_KARYO_WORKS.md`: the method on one page with self-check questions. README brought up to date.

## 2026-12-19 — v1.0.0 (final)
- Repository made public with a BSD-3 licence; README rewritten for new users with screenshots of real BBBC039 analyses.
- Version 1.0.0 across engine, backend and frontend; the app header shows the version.

## 2026-12-19 — v1.1.0: first-use tutorial
- Guided tour (`frontend/src/components/Tour.tsx`) that opens on first launch: 11 steps that spotlight each part of the app, wait for the user where an action is needed (load an image, run a segmentation) and offer to do it for them. Skippable with a button or Esc; remembered per browser; reopened from **Tutorial** in the header.
- Bundled real sample image `data/samples/bbbc039_u2os_hoechst_A09_s1.tif` (BBBC039, CC0) and `GET /api/samples`, `POST /api/samples/{name}` (fixed catalogue, no file paths accepted). "Try a sample image" button when no image is open.
- Tests: `backend/tests/test_samples.py`, `frontend/src/tour.test.ts`, browser test `frontend/e2e/tour.mjs` (passes at 1440×860 and at phone width 390×844). The smoke test now starts with the tour marked done.

## 2026-12-19 — v1.2.0: interface redesign
- New structure (`docs/UI_DESIGN.md`): a toolbar with View, Display, Export and Analyse; an image library with thumbnails; the image on a black canvas with a floating zoom control; an inspector with three sections, Analyse (method cards, settings), Results (counts, the selected nucleus, population statistics, past runs) and Info (metadata, calibration); measurements, charts and cell cycle in a drawer under the image. Batch analysis moved to a sheet opened from the library.
- Workflow: results are marked out of date when the method or settings change, and the button then reads "Analyse again"; Ctrl/⌘+Enter runs the analysis; opening an image or a sample goes straight to it. Escape closes only the topmost sheet, and the Display popover takes keyboard focus.
- Phone (≤ 760 px): one pane at a time with a bottom tab bar. Tablet (≤ 1100 px): the library slides over the canvas.
- Visuals: system font, follows the system light/dark setting, one accent colour, readable column names in the table, a review count that leaves out nuclei at the edge (shown separately).
- Tests: smoke test and tutorial test rewritten for the new layout; the tutorial now has 12 steps and is reopened from the ? menu.

## 2026-12-20 — v1.3.0: renamed to Karyo
- The project is now called **Karyo** (from Greek *karyon*, "nucleus"). Felix chose the name.
- Python packages renamed: `bioimage_engine` → `karyo_engine`, `bioimage_backend` → `karyo_backend` (distributions `karyo-engine`, `karyo-backend`, workspace `karyo-workspace`); frontend package `karyo-frontend`.
- Environment variables renamed: `BIOIMAGE_WORKSPACE`, `BIOIMAGE_SAMPLES`, `BIOIMAGE_MAX_UPLOAD_MB`, `BIOIMAGE_ML_TESTS` → `KARYO_*`.
- `exercises/my_bioimage.py` → `exercises/my_karyo.py`; `docs/HOW_BIOIMAGE_WORKS.md` → `docs/HOW_KARYO_WORKS.md`. Export file names now use `karyo`.
- Unchanged on purpose: the GitHub repository URL, and `validation/results/`, whose provenance records name the engine that actually produced them.
