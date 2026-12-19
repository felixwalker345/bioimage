# Architecture

_Status: Phases 1–7 implemented (Phase 7 adds background jobs and batch processing (`backend/jobs.py`), QC flags, manual calibration, analysis history; Phase 6 adds `dl_methods`: StarDist and Cellpose-SAM behind the same method interface, optional `ml` extra; Phase 5 adds `datasets`, `benchmark`, `scripts/run_benchmark.py`, `validation/results/`); Phases 1–4: (io, display, synthetic, preprocess, detection, segmentation, methods registry, evaluate, provenance, overlay; upload/display/detection/segmentation API; viewer with overlays and click-to-inspect). Full reasoning in `docs/PHASE0_SPECIFICATION.md` §4._

## Components
1. **`bioimage_engine`** (Python package, `engine/`): the scientific core. No web code. Modules: `io`, `preprocess`, `methods` (registry: `classical-watershed`, and `stardist`, `cellpose` from `dl_methods`, which need the optional `ml` extra and report `available`), `measure`, `qc`, `evaluate`, `datasets` (annotated benchmark loaders), `benchmark` (runs a method over a dataset and scores it), `synthetic`, `provenance`.
2. **Backend** (FastAPI, `backend/`): file upload, display rendering, method listing, analysis runs, exports. Local filesystem storage under `workspace/`.
3. **Frontend** (`frontend/`): React 19 + TypeScript + Vite + Mantine 9. `src/api.ts` (typed client), `src/viewport.ts` (zoom/pan maths, unit-tested), `components/ImageViewer.tsx`, `components/MetadataPanel.tsx`, `AnalysisPanel`, `ResultsInspector`, `ResultsPanel` (data drawer), `BatchPanel`, `Tour`; layout and visual tokens in `src/app.css` (see `docs/UI_DESIGN.md`). Vite proxies `/api` to the backend.
4. **Notebooks and scripts**: learning notebooks and the benchmark runner, calling the engine directly.

## Data flow
upload → `io.load` (original array + metadata, never modified) → display PNG for the browser
run → `preprocess` → `method.run` → label image → `measure` + `qc` → stored in `runs/<id>/` with `manifest.json`
export → CSV + annotated PNG + manifest (zip)

## Key interface
```python
class SegmentationMethod(Protocol):
    name: str
    Params: type[pydantic.BaseModel]      # drives UI controls via JSON Schema
    def run(self, image: np.ndarray, params) -> SegmentationResult: ...

@dataclass
class SegmentationResult:
    labels: np.ndarray            # int32, 0 = background, 1..N = nuclei
    seeds: np.ndarray | None      # detection markers, if the method has a separate detection step
    intermediates: dict[str, np.ndarray]   # e.g. background, mask, distance — for inspection/teaching
    warnings: list[str]
```

## Dependencies
See spec §6. Core: numpy, scipy, scikit-image, tifffile, imageio, pydantic, pandas, FastAPI. Optional `ml` extra (Phase 6): cellpose 4.2 (+ PyTorch), stardist 0.9 (+ TensorFlow), kept out of the default install because they add several GB.

## Current API
| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness + engine version |
| POST | `/api/images` | Upload (multipart `file`); 201 with record, 413 too large, 422 unreadable |
| GET | `/api/images` | List records, newest first |
| GET | `/api/images/{id}` | Record: id, uploaded_at, sha256, size_bytes, metadata |
| DELETE | `/api/images/{id}` | Remove image |
| GET | `/api/images/{id}/display.png?channel&z&t&mode&low_percentile&high_percentile` | 8-bit display PNG; window in `X-Display-Low/High` headers |
| GET | `/api/detection-params` | Default detection request + JSON Schema (descriptions used as UI help) |
| POST | `/api/images/{id}/detections` | Body `{plane, preprocess, detection}`; 201 with manifest + seeds; 422 on invalid params |
| GET | `/api/detections/{id}` | Stored manifest + seeds |
| GET | `/api/analyses/{id}/layers/{processed,seed_map,background,landscape,mask,labels,outlines}.png` | Display renderings; mask/labels/outlines are RGBA overlays (also served under `/api/detections/...`) |
| GET | `/api/methods` | Registered segmentation methods: name, title, description, defaults, JSON Schema |
| POST | `/api/images/{id}/segmentations` | Body `{plane, method, params}`; params validated against the method's model; 201 with manifest + seeds |
| GET | `/api/analyses/{id}/objects/at?row&col` | Nucleus under a pixel: label, area, centroid, bbox, border flag, outline polygon |
| GET | `/api/analyses/{id}/objects/{label}` | Same, by label |
| GET | `/api/analyses/{id}/measurements` | `{columns: [{name, unit, description}], rows: [...]}` |
| GET | `/api/analyses/{id}/export.csv` | Measurements CSV, units in headers (UTF-8 with BOM for Excel) |
| GET | `/api/analyses/{id}/export.zip` | CSV, summary.json, manifest.json, labels.tif, annotated.png, README |
| GET | `/api/analyses/{id}` | Stored segmentation manifest + seeds (reopen a past run) |
| GET | `/api/images/{id}/analyses` | Past segmentations of an image, newest first |
| PUT | `/api/images/{id}/calibration` | Body `{pixel_size_um}` (null removes); user calibration, file value kept as `calibration_from_file` |
| POST | `/api/jobs` | Body `{image_ids, plane, method, params}`; 202 at once; runs in one background worker thread |
| GET | `/api/jobs`, `/api/jobs/{id}` | Job status: queued/running/done/failed/interrupted/cancelled, progress, per-image items (analysis id, count, error) |
| GET | `/api/jobs/{id}/summary` | One row per image: count, medians of key features, flagged nuclei, error |
| POST | `/api/jobs/{id}/cancel` | Ask a queued/running job to stop; it finishes the current image, then marks the rest `cancelled` |
| GET | `/api/jobs/{id}/distribution` | `?column=&include_border=`: per-image values of one measurement (interior nuclei by default) and the list of comparable columns |
| GET | `/api/analyses/{id}/cell-cycle` | DNA-content staging of one analysis: peaks, ratio, CV, gates, phase fractions and counts, model curves, warnings, per-nucleus phase |
| GET | `/api/jobs/{id}/cell-cycle` | Pooled staging of a batch, each image normalised by its own G1 peak (unit: relative DNA content, G1 = 1), plus per-image fractions |
| GET | `/api/jobs/{id}/export.csv`, `.zip` | All nuclei of all images with an `image` column; ZIP adds per-image summary, job.json, manifests |

The UI runs every analysis (single image or batch) as a job and polls for progress, so slow models never block the server's request handling. Job state is mirrored to `workspace/jobs/<id>.json`; jobs cut off by a restart are reported as `interrupted`.

Segmentation runs also write `measurements.csv` to `workspace/analyses/<id>/`, store the raw plane in `arrays.npz`, and put the population summary in `manifest.results.summary`.

## Performance notes (Phase 7, measured on a 2080 × 4176 image with ~2 350 nuclei, 4 CPUs)
| Step | Time |
|---|---|
| Upload + first display PNG | ~0.6 s |
| Classical segmentation | ~2.5 s |
| StarDist prediction (tiled automatically above 1 MP) | ~5 s |
| Measurement (`regionprops` loop, ~1.7 ms per nucleus) | ~4 s |
| Saving arrays (level-1 deflate) | ~1.4 s |
| Each overlay PNG | 0.2–0.5 s |

Measurement time grows with the number of nuclei, segmentation with the number of pixels. Arrays stay in memory for the 6 most recent analyses.

