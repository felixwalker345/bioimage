# BioImage

A browser-based tool for detecting, segmenting and measuring cell nuclei in 2D fluorescence microscopy images, built as a computational-biology learning project.

**Status:** Phase 0 (research and specification). Nothing runs yet. See `PROJECT_STATE.md`.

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
