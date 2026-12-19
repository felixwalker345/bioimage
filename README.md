# BioImage

A browser-based tool for detecting, segmenting and measuring cell nuclei in 2D fluorescence microscopy images, built as a computational-biology learning project.

**Status:** Phase 1 complete (image import and viewing). See `PROJECT_STATE.md`.

BioImage is a research-support and educational tool. It is not a clinically validated diagnostic system.

## Documents

| File | Purpose |
|---|---|
| `PROJECT_STATE.md` | Current phase, status, next actions. **Read this first.** |
| `docs/PHASE0_SPECIFICATION.md` | Research, critical review, architecture proposal, roadmap, risks, open decisions |
| `ARCHITECTURE.md` | System components, data flow, interfaces |
| `SCIENTIFIC_METHODS.md` | Algorithms, mathematical definitions, assumptions, limitations |
| `VALIDATION.md` | Datasets, benchmark method, metrics, results |
| `LEARNING_LOG.md` | Concepts covered and skills developed |
| `CHANGELOG.md` | Meaningful changes |

## Layout

```
engine/     Python package bioimage_engine (the scientific core) + tests
backend/    FastAPI application
frontend/   Browser UI
notebooks/  Learning notebooks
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
uv run uvicorn bioimage_backend.app:app --reload

# terminal 2: browser UI on http://localhost:5173
cd frontend && npm run dev
```

Uploaded images are stored in `./workspace/` (change with `BIOIMAGE_WORKSPACE`). Nothing leaves your machine.

### Optional: deep-learning methods (StarDist, Cellpose-SAM)

```bash
uv sync --extra ml            # adds PyTorch, TensorFlow, cellpose, stardist (several GB)
uv run --extra ml uvicorn bioimage_backend.app:app --reload
```
Use `--extra ml` on every `uv run`, otherwise uv removes the extra packages again. Model weights are downloaded on first use (StarDist from GitHub, Cellpose-SAM ~1.2 GB from Hugging Face). Cellpose-SAM weights are for non-commercial use. On a machine without a GPU, Cellpose-SAM takes ~15 s per 520 × 696 image. The methods are available through the API (`/api/methods`); the analysis panel in the UI still shows only the classical method's controls.

Synthetic sample images are in `data/samples/` (regenerate with `uv run python scripts/make_sample_images.py`).

## Tests

```bash
uv run pytest                 # engine + backend
uv run ruff check .           # Python lint
cd frontend && npm test       # frontend unit tests
cd frontend && npm run e2e    # browser smoke test (needs both servers running and Chrome)
BIOIMAGE_ML_TESTS=1 uv run --extra ml pytest engine/tests/test_dl_methods.py   # slow model tests
```

## Benchmark (real data)

```bash
uv run python scripts/download_bbbc039.py               # BBBC039, CC0, ~70 MB
uv run python scripts/run_benchmark.py eval --split validation
uv run --extra ml python scripts/run_benchmark.py eval --split test --method stardist --name test_stardist
```
See VALIDATION.md for the protocol and results.
