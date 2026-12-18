# Architecture

_Status: proposed (Phase 0). Full reasoning in `docs/PHASE0_SPECIFICATION.md` §4._

## Components
1. **`bioimage_engine`** (Python package, `engine/`): the scientific core. No web code. Modules: `io`, `preprocess`, `methods` (registry + `classical`, later `cellpose`, `stardist`), `measure`, `qc`, `evaluate`, `synthetic`, `provenance`.
2. **Backend** (FastAPI, `backend/`): file upload, display rendering, method listing, analysis runs, exports. Local filesystem storage under `workspace/`.
3. **Frontend** (`frontend/`): viewer with zoom/pan and overlays, parameter panel, results table, charts. Technology pending decision D1.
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
See spec §6.
