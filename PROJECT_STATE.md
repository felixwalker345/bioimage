# Project state

_Last updated: 2026-12-18_

## Current phase
**Phase 0 — research and specification.** Research, critical review and architecture proposal are written (`docs/PHASE0_SPECIFICATION.md`). Waiting on Felix's decisions before Phase 1.

## Application status
No application code yet. Repository skeleton and documentation only.

## Completed
- Environment assessed (Python 3.13, Node 22, 4 CPU, 15 GB RAM, no GPU; core scientific packages install cleanly).
- Research: existing tools, classical methods, benchmark datasets and licences, evaluation methodology.
- Critical review of the directive (spec §3).
- Architecture proposal, roadmap with acceptance criteria, dependency assessment (spec §4–7).

## Open decisions (spec §8)
- D1 Frontend technology — recommended React + TypeScript (thin).
- D2 Private GitHub repository — recommended yes.
- D3 How hands-on Felix wants to be — recommended guided notebooks + a few Felix-written functions.
- D4 v1 scope = 2D fluorescence nuclear stains — proceeding on this unless Felix objects.
- D5 Allow benchmark hosts (bbbc.broadinstitute.org, data.broadinstitute.org) in sandbox network — needed by Phase 5.

## Current architectural decisions (provisional until D1–D3 are answered)
- Engine is a standalone pure-Python package; web app, notebooks and benchmark all call it.
- Every segmentation method returns an integer label image; everything downstream depends only on that.
- Analysis always on original data; separate 8-bit display rendering.
- Pixel units by default; µm only with calibration, source recorded.
- Local filesystem storage, one folder per run with a JSON provenance manifest. No database.
- scikit-image + SciPy + tifffile for the classical engine; OpenCV not adopted initially.

## Outstanding tasks
- Phase 1 (after decisions): engine `io` module with tests; FastAPI upload/display; frontend shell with viewer.

## Known bugs
None (no code yet).

## Immediate next actions
1. Get Felix's answers on D1–D5.
2. Create GitHub repo and push (if D2 = yes).
3. Start Phase 1 with `bioimage_engine.io` and its tests.
