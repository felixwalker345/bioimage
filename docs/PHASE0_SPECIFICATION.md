# BioImage — Phase 0 specification

Status: **proposal, awaiting Felix's decisions** (see section 8). Written 2026-12-18.

This document records the Phase 0 research, the critical review of the original directive, the proposed architecture, the roadmap with acceptance criteria, the dependency assessment and the main risks. Later phases should read `PROJECT_STATE.md` first and come here only for the reasoning behind decisions.

---

## 1. Environment assessment

| Item | Finding | Consequence |
|---|---|---|
| OS / CPU / RAM | Linux x86_64, 4 cores, 15 GB RAM, no GPU | Classical pipeline is fast here. Cellpose runs on CPU but slowly (seconds to tens of seconds per image). Training deep models is not realistic here. |
| Python | 3.13 | numpy 2.5, scipy 1.18, scikit-image 0.26, opencv-python-headless 5.1, tifffile 2026.12, fastapi 0.168 all install cleanly (checked in a scratch venv). |
| Node | 22 LTS, npm 10 | Fine for React + TypeScript + Vite. |
| Git / GitHub | git 2.43; GitHub CLI authenticated as `felixwalker345` | A private GitHub repository can be created once Felix agrees. Until then the repo lives in the container (lost within 30 days) and is mirrored to the project files folder. |
| Network | Package registries and GitHub reachable. `bbbc.broadinstitute.org`, `data.broadinstitute.org` and `www.cellpose.org` are blocked by the sandbox proxy. | Benchmark datasets (Phase 5) need those hosts allowed. Not needed before Phase 5. |
| Where Felix runs it | Locally in a browser (directive §13) | Everything must run with `uv`/`pip` + `npm` on a laptop, no cloud. |

## 2. Research summary

### 2.1 Existing tools: what to learn from, what to reuse

| Tool | What it is | Relevance to BioImage |
|---|---|---|
| **scikit-image** (BSD-3) | Python image-processing library: filters, thresholding (Otsu, Li, local), morphology, `measure.label`, `regionprops`, `segmentation.watershed`, `feature.peak_local_max`. | **Reuse as the core of the classical engine.** Its `regionprops` gives well-defined morphology; its algorithms are readable, which suits the learning goal. |
| **SciPy `ndimage`** (BSD-3) | Distance transforms, labelling, filters. | **Reuse.** Euclidean distance transform for splitting touching nuclei. |
| **OpenCV** (Apache-2.0) | Fast C++ CV library. | **Optional.** Overlaps heavily with scikit-image; useful mainly for fast contour extraction and annotated-image rendering. Not adopted at first, to keep one mental model. |
| **tifffile** (BSD-3) | Reads TIFF, multipage TIFF, OME-TIFF, ImageJ hyperstacks and their metadata. | **Reuse** for all TIFF/OME-TIFF reading, including pixel size. |
| **Cellpose** (code BSD-3; v4.2, Cellpose-SAM `cpsam`) | Deep-learning generalist cell and nucleus segmentation (PyTorch). Strongest general-purpose model today. Its docs state the models are trained on CC-BY-NC data. | **Benchmark in Phase 6** as an optional segmentation method. Fine for a non-commercial educational project; the NC terms must be recorded. Heavy dependency (PyTorch), slow on CPU. |
| **StarDist** (BSD-3; v0.9.2, Dec 2025) | Star-convex polygon nucleus detector; pretrained `2D_versatile_fluo`, `2D_paper_dsb2018`, `2D_versatile_he`. TensorFlow. | **Benchmark in Phase 6.** Nuclei are roughly star-convex, so it fits the problem well. TensorFlow on Python 3.13 is a compatibility risk, so it goes in its own environment. |
| **ImageJ/Fiji** | Reference desktop tool; "Analyze Particles", watershed (binary EDT-based). | **Reference for behaviour and definitions**, e.g. its circularity and its binary watershed. Not a dependency. |
| **CellProfiler** | Pipeline tool from the Broad Institute; `IdentifyPrimaryObjects` is the canonical classical nucleus pipeline (threshold → declump by intensity or shape → split with watershed). | **Main design reference for the classical engine.** Its module structure (identify, then measure) mirrors the detection/segmentation/quantification split the directive asks for. |
| **QuPath** | Whole-slide and histology analysis; StarDist integration. | Reference for UI (overlays, object tables). Out of scope for histology in v1. |
| **napari** | Python n-dimensional viewer with a labels layer. | **Useful as a learning/debugging tool** in notebooks; not the product UI. |

### 2.2 Scientific methods (classical)

The established classical nucleus pipeline, which CellProfiler and most textbooks follow:

1. **Preprocess:** convert to float, optionally correct uneven illumination (rolling-ball or large Gaussian background subtraction), denoise (Gaussian or median).
2. **Foreground detection:** global threshold (Otsu, Li, triangle) or local/adaptive threshold for uneven backgrounds; clean up with morphological opening, hole filling and minimum-size filtering.
3. **Seed (marker) detection:** one marker per nucleus, from local maxima of the distance transform of the mask (shape-based) or of the smoothed intensity (intensity-based), with a minimum separation tied to expected nucleus size. Alternatives: h-maxima, Laplacian-of-Gaussian blob detection.
4. **Segmentation:** marker-controlled watershed on the negated distance transform (or the inverted intensity), restricted to the foreground mask.
5. **Post-processing:** remove objects below/above size limits; flag (do not silently drop) objects touching the image border.

Known failure modes: over-segmentation of elongated or irregular nuclei (several distance maxima), under-segmentation of tightly packed nuclei of similar brightness, sensitivity to the minimum-distance parameter, and poor performance on low-SNR images. These are exactly what the Phase 5 benchmark should expose.

### 2.3 Benchmark datasets

| Dataset | Content | Licence | Use |
|---|---|---|---|
| **BBBC039** | 200 fields of U2OS nuclei (Hoechst), 16-bit TIFF 520×696, ~23,000 hand-annotated nuclei; official train/val/test split | CC0 | **Primary benchmark.** Clean, single modality, matches v1 scope. Cite Caicedo et al. 2018 and Ljosa et al. 2012. |
| **BBBC038 / DSB 2018** | ~670 stage-1 training images from many modalities (fluorescence and histology), one PNG mask per nucleus | CC0 | **Generalisation test** on the fluorescence subset. Annotations are known to contain errors (BBBC links community-corrected versions); report that caveat. |
| scikit-image sample data (`human_mitosis`) | Small fluorescence nuclei image, no ground truth | BSD | Development and demos only. |
| Synthetic images (generated in-repo) | Ellipses with controlled size, overlap, noise, blur, contrast | Ours | Unit tests with exact ground truth; **always labelled synthetic**. |

Both BBBC hosts are currently blocked by the sandbox network allowlist (section 1).

### 2.4 Evaluation methodology

The standard in the field, from the 2018 Data Science Bowl paper (Caicedo et al., *Nature Methods* 2019, 16:1247):

* Match predicted and true objects one-to-one by **IoU** (intersection over union).
* At a given IoU threshold t, count TP / FP / FN, then **precision, recall, F1**.
* Report **F1 at IoU 0.5** (the usual headline number) and **average precision across t = 0.5…0.95** (DSB score; rewards accurate boundaries, not just detection).
* Separately report **split and merge errors** (one true nucleus covered by two predictions, and vice versa), because these are the failure modes of watershed.
* Report **object-level Dice/IoU for matched pairs** for boundary quality, and **counting error** for the use case "how many nuclei?".

Pixel accuracy is **not** used as a headline metric: background dominates most images, so a model that labels everything background still scores high.

## 3. Critical review of the directive

The directive is strong on scientific integrity and learning. These are the places where I think it is incomplete, risky or more complicated than it needs to be.

### 3.1 What is missing

1. **Scope of imaging modality.** "Microscopy images" covers fluorescence (DAPI/Hoechst), brightfield and H&E histology. These are different problems; histology nuclei need colour deconvolution and different models. **Proposal: v1 is 2D fluorescence nuclear stains only.** Histology becomes a Phase 8 extension.
2. **Intensity measurements.** The directive lists only shape. For nuclei, the most biologically informative single measurement is often **integrated DNA-stain intensity**, which is proportional to DNA content and so separates G1, S and G2/M cells. Add mean, integrated and standard-deviation intensity, measured on the **raw** (not preprocessed) image, with a clear warning that this only means DNA content under linear, unsaturated acquisition.
3. **The engine as a standalone library.** The directive wants it testable, but the stronger requirement for learning and validation is that it runs **without the web app**: from a notebook, a script or a CLI. The benchmark and the notebooks should call the same functions the web app calls.
4. **Display versus analysis data.** Browsers cannot show 16-bit TIFFs. The backend must render a contrast-stretched 8-bit *display* image while all analysis runs on the original data. This needs to be explicit or quantitative errors creep in.
5. **Run provenance.** Reproducibility needs a machine-readable record for each run: input file hash, all parameters, algorithm version and library versions. Proposed as a JSON "run manifest" stored with every result and included in every export.
6. **Border objects and saturation.** Nuclei cut by the image edge have wrong morphology; saturated pixels make intensity wrong. Both should be flagged in the QC panel.
7. **A way for Felix to create ground truth.** Not needed in v1 because public datasets exist, but correcting a segmentation by hand is a strong learning exercise. Deferred to Phase 7/8.

### 3.2 Assumptions that may be wrong

* **"Detection, then segmentation" as two separate algorithms.** In the classical pipeline they are separable (seeds, then watershed), which suits teaching. In Cellpose and StarDist they happen in one step. The method interface should therefore return a label image plus optional seeds, not force a two-stage API on every method.
* **Circularity is a clean shape measure.** On a pixel grid, perimeter estimates are biased; small objects can show circularity above 1. We will use scikit-image's `perimeter` (or Crofton) consistently, document the bias, and test against synthetic discs of known size.
* **Micrometres are usually available.** PNG/JPEG carry no reliable calibration and many TIFFs carry wrong values. Default to pixel units; show µm only when calibration is read from OME/ImageJ metadata or entered by the user, and record which source was used.
* **Deep learning needs to be "investigated" broadly.** Pretrained Cellpose and StarDist are the two credible options; training our own network is not realistic without a GPU and would dominate the project. Phase 6 should compare pretrained models only, unless results show a clear gap that fine-tuning would close.

### 3.3 What could be unnecessarily complicated

* **The full React + TypeScript frontend.** It is the right choice for a polished image viewer, but it is the part of the project that teaches the least computational biology. This is a genuine trade-off for Felix (decision D1).
* **Multipage TIFF and OME-TIFF in Phase 1.** Read them, but in v1 analyse one 2D plane (the user picks channel/plane). Full multi-channel and time-series analysis waits.
* **OpenCV alongside scikit-image.** Two libraries doing the same job. Start with scikit-image only.
* **A results database.** Not needed: one folder per analysis run with the manifest, label image and CSV.

### 3.4 Most scientifically appropriate initial approach

A transparent **classical marker-controlled watershed** pipeline (CellProfiler-style), with every intermediate image (background, mask, distance transform, seeds, labels) inspectable in the UI. It is fast, needs no training data, and every step can be explained. Then benchmark it on BBBC039 before any machine-learning work, so Phase 6 has a real baseline to beat.

### 3.5 Biggest implementation risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| Frontend work crowds out the science | High | Thin, deliberate UI; engine and validation first in each phase. |
| Watershed parameter sensitivity gives unconvincing results on real data | High | Size-aware defaults; expose the intermediates; benchmark early (Phase 5 can start right after Phase 3). |
| Metadata parsing errors produce wrong µm values | Medium | Unit tests with known OME/ImageJ TIFFs; always show units and their source. |
| TensorFlow/PyTorch environment conflicts | Medium | ML methods in optional extras / separate environment, behind the common method interface. |
| Dataset hosts blocked here | Certain | Ask Felix to allow them before Phase 5. |
| Container disk is wiped within 30 days | Certain | Push to a GitHub repository (decision D2). |

### 3.6 A better way to meet the learning objective

The directive says Felix should be able to explain and modify the software. Reading finished code rarely gets there. Proposal:

* One **Jupyter notebook per core concept** (thresholding, morphology, distance transform, watershed, measurement, evaluation metrics), using the engine's own functions on real images, ending with 2–3 short exercises.
* For a few small, central functions (e.g. circularity, IoU matching), I write the **tests first** and Felix can write the implementation, with my version available to compare.
* `LEARNING_LOG.md` records what was covered at each milestone.

How hands-on Felix wants to be is decision D3.

## 4. Proposed architecture

```
┌─────────────────────────┐        HTTP/JSON + PNG        ┌──────────────────────────────┐
│ Frontend (browser)       │  ───────────────────────────▶ │ Backend API (FastAPI)          │
│ React + TypeScript (Vite)│  ◀─────────────────────────── │  - upload, sessions, runs      │
│  - image viewer (zoom/pan│                               │  - renders display PNGs/overlays│
│    via OpenSeadragon or  │                               │  - CSV / image / manifest export│
│    canvas)               │                               └──────────────┬─────────────────┘
│  - parameter panel        │                                              │ Python calls
│  - results table, charts  │                                              ▼
│    (Plotly)               │                               ┌──────────────────────────────┐
└─────────────────────────┘                               │ bioimage_engine (pure Python)  │
                                                          │  io → preprocess → methods →   │
  Notebooks / CLI / benchmark scripts  ─────────────────▶ │  measure → qc → evaluate       │
                                                          └──────────────────────────────┘
                                                                         │
                                                          runs/<run-id>/ (labels.tif, measurements.csv,
                                                          manifest.json, overlay.png)
```

### 4.1 Engine package `bioimage_engine` (the scientific core)

| Module | Responsibility | Key types |
|---|---|---|
| `io` | Load PNG/JPEG/TIFF/multipage/OME-TIFF; extract shape, dtype, bit depth, channels, planes, pixel size and its source; never alter the original array. | `MicroscopyImage(data, metadata)`, `Calibration(px_size_um, source)` |
| `preprocess` | Normalisation, background subtraction, Gaussian/median denoising, each a pure function with explicit parameters. | `PreprocessParams` |
| `methods` | Segmentation methods behind one interface; a registry so the API and UI list them automatically. | `SegmentationMethod` protocol: `name`, `params_schema`, `run(image, params) -> SegmentationResult` |
| `methods/classical` | Threshold → clean → seeds → watershed, returning all intermediates. | `SegmentationResult(labels, seeds, intermediates, warnings)` |
| `measure` | Per-object shape and intensity features via `regionprops`, plus population summaries; units attached to every column. | `MeasurementTable` (pandas DataFrame + unit map) |
| `qc` | Warnings: border objects, saturation, very small/large objects, low contrast, suspected merges. | `QCReport` |
| `evaluate` | IoU matching, precision/recall/F1 at thresholds, AP, split/merge counts, counting error. | `EvaluationReport` |
| `synthetic` | Generate test images with exact ground truth. | — |
| `provenance` | Build the run manifest (hash, params, versions, timestamps). | `RunManifest` |

**Contract:** every method returns an integer **label image** (0 = background, 1..N = nuclei). Everything downstream (measurement, overlays, evaluation, export) depends only on that, so a new method (Cellpose, StarDist) plugs in without frontend changes. Parameter schemas are JSON Schema / Pydantic models so the frontend can build parameter controls from them.

### 4.2 Backend (FastAPI)

* `POST /images` upload → returns image id and metadata (dims, dtype, channels, calibration).
* `GET /images/{id}/display?channel=&plane=` contrast-stretched 8-bit PNG for viewing.
* `GET /methods` lists methods and their parameter schemas.
* `POST /runs` runs a method on an image with parameters → run id, summary, QC.
* `GET /runs/{id}/labels`, `/overlay`, `/measurements` (JSON), `/export.csv`, `/export.zip` (CSV + annotated PNG + manifest).
* Storage: local folder `workspace/` with `images/` and `runs/`. No database. Files stay on Felix's machine (privacy). Upload limit configurable, default 200 MB.
* Analyses on typical images (≤ 2048²) run synchronously; a background task queue only if profiling shows a need.

### 4.3 Frontend (if D1 = React)

React + TypeScript + Vite; Mantine as the component library (dense, scientific-tool feel, good tables); Plotly for histograms and spatial plots; a canvas-based viewer (or OpenSeadragon) for zoom/pan with label overlay; nucleus selection linked between image and table. Thin: no client-side image analysis.

### 4.4 Tooling

`uv` for Python environments and lockfile; `pytest` + `hypothesis` (property tests for metrics); `ruff` for linting; `vitest` + Playwright for a few frontend tests; GitHub Actions running engine tests on push (once a repo exists).

## 5. Roadmap with acceptance criteria

Same phases as the directive, with tighter criteria.

| Phase | Deliverable | Acceptance criteria (all verified by running, not by inspection) |
|---|---|---|
| 1 Foundation | Engine `io`, FastAPI upload/display, React shell with viewer | Upload an 8-bit PNG, a 16-bit TIFF and an OME-TIFF; each displays; metadata panel shows dims, dtype, channels and calibration source; bad files give a clear error. Tests for loaders. |
| 2 Preprocessing + detection | `preprocess`, threshold, seed detection; overlay of mask and seeds | On synthetic images, detected seed count equals true count for well-separated nuclei; UI toggles raw / processed / mask / seeds. |
| 3 Segmentation | Marker-controlled watershed; label overlay; nucleus selection | Touching synthetic nuclei separated (IoU ≥ 0.8 per object on the synthetic suite); labels visualised with outlines. |
| 4 Quantification | Shape + intensity features, population stats, histograms, CSV export | Every label has a row; units explicit; synthetic disc of radius r gives area within 2% of πr² and circularity within documented tolerance. |
| 5 Validation | Benchmark runner on BBBC039 (test split) and DSB2018 fluorescence subset | `VALIDATION.md` reports F1@0.5, AP@0.5:0.95, split/merge, counting error, with parameters and versions; numbers reproducible from one command. |
| 6 ML evaluation | Cellpose (and StarDist if the environment allows) as optional methods | Same benchmark, same split; documented comparison and a recommendation to Felix. |
| 7 Refinement | Batch processing, annotated image export, UX, performance | Full flow import → analysis → export works on a folder of images; Playwright end-to-end test passes. |
| 8 Extensions | Chosen with Felix | — |

Learning notebooks are produced alongside phases 2–5.

## 6. Dependency assessment

| Dependency | Licence | Phase | Why | Risk |
|---|---|---|---|---|
| numpy, scipy, scikit-image, tifffile, imageio, pandas | BSD | 1+ | Core | Low |
| pydantic, fastapi, uvicorn, python-multipart | MIT/BSD | 1+ | API + parameter schemas | Low |
| pytest, hypothesis, ruff | MIT/MPL | 1+ | Tests, lint | Low |
| React, Vite, TypeScript, Mantine, Plotly.js | MIT | 1+ | UI (if D1 = React) | Low |
| jupyter, matplotlib | BSD | 2+ | Learning notebooks | Low |
| cellpose (+ PyTorch CPU) | BSD code; models trained on CC-BY-NC data | 6 | ML comparison | Medium: size (~1 GB with torch), CPU speed, NC terms |
| stardist (+ TensorFlow) | BSD-3 | 6 | ML comparison | Medium-high: TF on Python 3.13; isolate in separate env |
| opencv-python-headless | Apache-2.0 | only if needed | Speed | Not adopted initially |

## 7. Initial project structure

```
bioimage/
  README.md  PROJECT_STATE.md  ARCHITECTURE.md  SCIENTIFIC_METHODS.md
  VALIDATION.md  LEARNING_LOG.md  CHANGELOG.md
  docs/PHASE0_SPECIFICATION.md
  engine/        Python package bioimage_engine + tests
  backend/       FastAPI app + tests
  frontend/      React + TS app
  notebooks/     learning notebooks
  scripts/       benchmark and dataset-download scripts
  data/samples/  small sample images (with provenance notes)
  data/benchmarks/  downloaded datasets (git-ignored)
```

## 8. Decisions for Felix

| # | Decision | Recommendation |
|---|---|---|
| D1 | Frontend technology: React + TypeScript, or a Python-only UI (e.g. NiceGUI/Streamlit), or a napari desktop plugin | **React + TypeScript**, kept thin, with me doing most of the frontend so Felix's time goes to the engine. |
| D2 | Create a private GitHub repository `bioimage` in Felix's account | **Yes.** Otherwise work is lost when this container is recycled. |
| D3 | How hands-on: guided notebooks + some functions Felix writes against my tests, or I write everything and explain at milestones | **Guided notebooks + a few Felix-written functions** (optional each time). |
| D4 | v1 scope: 2D fluorescence nuclear stains only | **Yes**; histology later. Proceeding on this unless Felix objects. |
| D5 | Allow the benchmark data hosts in the sandbox network settings | **Yes**, needed by Phase 5. |

## 9. References

* Caicedo JC et al. (2019) Nucleus segmentation across imaging experiments: the 2018 Data Science Bowl. *Nature Methods* 16:1247–1253. PMID 31636459.
* Caicedo JC et al. (2019) Evaluation of deep learning strategies for nucleus segmentation in fluorescence images. *Cytometry A* 95:952–965 (BBBC039 paper; preprint bioRxiv 335216).
* Ljosa V, Sokolnicki KL, Carpenter AE (2012) Annotated high-throughput microscopy image sets for validation. *Nature Methods* 9:637.
* Stringer C, Wang T, Michaelos M, Pachitariu M (2021) Cellpose: a generalist algorithm for cellular segmentation. *Nature Methods* 18:100–106.
* Schmidt U, Weigert M, Broaddus C, Myers G (2018) Cell detection with star-convex polygons. *MICCAI 2018*.
* van der Walt S et al. (2014) scikit-image: image processing in Python. *PeerJ* 2:e453.
* Stirling DR et al. (2021) CellProfiler 4. *BMC Bioinformatics* 22:433.
* BBBC039: https://bbbc.broadinstitute.org/BBBC039 · BBBC038: https://bbbc.broadinstitute.org/BBBC038
* Cellpose: https://pypi.org/project/cellpose/ · StarDist: https://pypi.org/project/stardist
