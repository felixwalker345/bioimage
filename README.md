# Karyo

A browser-based tool for detecting, segmenting and measuring cell nuclei in 2D fluorescence microscopy images, built as a computational-biology learning project. The name comes from the Greek *karyon*, "nucleus" (formerly BioImage).

**Status:** Phases 0–7 complete. Phase 8 extensions so far: cell-cycle staging from DNA content and local background correction. You can import an image, segment the nuclei with a classical watershed, StarDist or Cellpose-SAM, inspect and measure every nucleus, batch-process images and export the results. Validated on BBBC039 and BBBC038 (VALIDATION.md). See `PROJECT_STATE.md`.

Karyo is a research-support and educational tool. It is not a clinically validated diagnostic system.

![A BBBC039 image (U2OS, Hoechst) segmented with Cellpose-SAM: nuclei, results inspector and measurement table](docs/screenshots/segmentation.png)

![Cell-cycle phases from DNA content, twelve BBBC039 images pooled (StarDist)](docs/screenshots/cell_cycle_batch.png)

**What it does:** open a microscopy image (PNG, JPEG, TIFF, OME-TIFF), segment the nuclei (classical watershed, StarDist or Cellpose-SAM), inspect each nucleus, get size, shape and intensity measurements for every nucleus with population statistics and charts, estimate cell-cycle phases from DNA-stain intensity, batch-process many images and export CSV / annotated images. Everything runs on your own computer; images are not uploaded anywhere.

**How well it works:** see [VALIDATION.md](VALIDATION.md). In short, F1 for finding nuclei on held-out BBBC039 images: classical 0.90, StarDist 0.95, Cellpose-SAM 0.96; on BBBC038 images from many labs: 0.66, 0.84, 0.89. Check the outlines on your own images.

**How it works:** [docs/HOW_KARYO_WORKS.md](docs/HOW_KARYO_WORKS.md), then the notebooks in `notebooks/`.

## Documents

| File | Purpose |
|---|---|
| `PROJECT_STATE.md` | Current phase, status, next actions. **Read this first.** |
| `docs/HOW_KARYO_WORKS.md` | The whole method on one page, with self-check questions |
| `docs/PHASE0_SPECIFICATION.md` | Research, critical review, architecture proposal, roadmap, risks, open decisions |
| `ARCHITECTURE.md` | System components, data flow, interfaces |
| `SCIENTIFIC_METHODS.md` | Algorithms, mathematical definitions, assumptions, limitations |
| `VALIDATION.md` | Datasets, benchmark method, metrics, results |
| `LEARNING_LOG.md` | Concepts covered and skills developed |
| `CHANGELOG.md` | Meaningful changes |

## Layout

```
engine/     Python package karyo_engine (the scientific core) + tests
backend/    FastAPI application
frontend/   Browser UI
notebooks/  Learning notebooks (01–06, built by scripts/build_notebooks.py)
exercises/  Functions to write yourself, checked by tests (see exercises/README.md)
scripts/    Benchmark and dataset scripts
data/       Sample images (tracked) and benchmark datasets (git-ignored)
```

## Running locally

Requirements: Python 3.11+ with [uv](https://docs.astral.sh/uv/), Node.js 20+.

```bash
# one-time setup
uv sync                      # Python engine + backend into .venv
(cd frontend && npm install)

# terminal 1: backend API on http://127.0.0.1:8000
uv run uvicorn karyo_backend.app:app --reload

# terminal 2: browser UI on http://localhost:5173
cd frontend && npm run dev
```

Uploaded images are stored in `./workspace/` (change with `KARYO_WORKSPACE`). Nothing leaves your machine.

**First time?** The app opens with a short guided tutorial. It loads a real sample image (BBBC039, U2OS nuclei), runs one analysis with you and points out each part of the screen, from checking the pixel size to exporting results. Skip it at any time, and reopen it later from the **?** menu in the top bar.

### Optional: deep-learning methods (StarDist, Cellpose-SAM)

```bash
uv sync --extra ml            # adds PyTorch, TensorFlow, cellpose, stardist (several GB)
uv run --extra ml uvicorn karyo_backend.app:app --reload
```
Use `--extra ml` on every `uv run`, otherwise uv removes the extra packages again. Model weights are downloaded on first use (StarDist from GitHub, Cellpose-SAM ~1.2 GB from Hugging Face). Cellpose-SAM weights are for non-commercial use. On a machine without a GPU, Cellpose-SAM takes ~10–15 s per 520 × 696 image. With the extra installed, Cellpose-SAM is the default method in the Analysis panel (StarDist and classical selectable); without it, the classical method is the default and the others are shown as unavailable.

Synthetic sample images are in `data/samples/` (regenerate with `uv run python scripts/make_sample_images.py`).

## Tests

```bash
uv run pytest                 # engine + backend
uv run ruff check .           # Python lint
cd frontend && npm test       # frontend unit tests
cd frontend && npm run e2e    # browser smoke test (needs both servers running and Chrome)
uv run pytest exercises -v    # your exercise functions (skipped until written)
KARYO_ML_TESTS=1 uv run --extra ml pytest engine/tests/test_dl_methods.py   # slow model tests
```

## Benchmark (real data)

```bash
uv run python scripts/download_bbbc039.py               # BBBC039, CC0, ~70 MB
uv run python scripts/run_benchmark.py eval --split validation
uv run --extra ml python scripts/run_benchmark.py eval --split test --method stardist --name test_stardist
```
See VALIDATION.md for the protocol and results.

## Licence

Karyo's code is under the BSD 3-Clause licence (`LICENSE`). Third-party parts keep their own terms: Cellpose and StarDist code are BSD-3, but the **Cellpose-SAM model weights are for non-commercial use** (they are downloaded on first use, not included here). BBBC039 and BBBC038 are CC0; the per-nucleus tables in `validation/results/` are derived from them.

## Citing the methods

If you use the deep-learning methods, cite their authors: Schmidt et al. 2018 (StarDist), Pachitariu, Rariden & Stringer 2025 (Cellpose-SAM). Datasets: Ljosa, Sokolnicki & Carpenter 2012 (BBBC), Caicedo et al. 2019 (DSB 2018).
