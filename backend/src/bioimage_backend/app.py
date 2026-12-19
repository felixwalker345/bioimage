"""BioImage HTTP API.

Run with:  uv run uvicorn bioimage_backend.app:app --reload
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal

import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, ValidationError
from skimage import measure

import bioimage_engine
from bioimage_engine.display import display_window, encode_png, to_display_uint8
from bioimage_engine.io import ImageLoadError
from bioimage_engine.methods import METHODS
from bioimage_engine.overlay import (
    flagged_overlay_rgba,
    labels_overlay_rgba,
    mask_overlay_rgba,
)

from . import cellcycle_report
from .analyses import (
    AnalysisNotFound,
    AnalysisStore,
    DetectionRequest,
    SegmentationRequest,
)
from .jobs import JobNotFound, JobRequest, JobStore
from .storage import ImageNotFound, ImageStore

LAYERS = ("processed", "seed_map", "background", "landscape", "mask", "labels", "outlines",
          "flagged")


class CalibrationRequest(BaseModel):
    """Isotropic pixel size in µm entered by the user; null removes the override."""

    pixel_size_um: float | None = None


def png_response(png: bytes, headers: dict[str, str] | None = None) -> Response:
    return Response(png, media_type="image/png",
                    headers={"Cache-Control": "no-cache", **(headers or {})})


DEFAULT_WORKSPACE = Path(os.environ.get("BIOIMAGE_WORKSPACE", "workspace"))
DEFAULT_MAX_UPLOAD_MB = int(os.environ.get("BIOIMAGE_MAX_UPLOAD_MB", "200"))
SAMPLES_DIR = Path(os.environ.get(
    "BIOIMAGE_SAMPLES", Path(__file__).resolve().parents[3] / "data" / "samples"))

# Fixed catalogue: only these files can be loaded through /api/samples, so the
# endpoint can never be used to read other files on disk.
SAMPLES = {
    "bbbc039": {
        "file": "bbbc039_u2os_hoechst_A09_s1.tif",
        "title": "Real: U2OS nuclei, Hoechst (BBBC039)",
        "description": "A real 16-bit fluorescence image from the BBBC039 benchmark "
                       "(Broad Bioimage Benchmark Collection, CC0). Used in the tutorial.",
        "kind": "real",
    },
    "synthetic": {
        "file": "synthetic_nuclei_2ch.ome.tif",
        "title": "Synthetic: 2-channel OME-TIFF",
        "description": "Generated test image with known ground truth and a 0.325 µm "
                       "pixel size. Not real data.",
        "kind": "synthetic",
    },
}


def create_app(workspace: Path = DEFAULT_WORKSPACE,
               max_upload_mb: int = DEFAULT_MAX_UPLOAD_MB) -> FastAPI:
    app = FastAPI(title="BioImage API", version=bioimage_engine.__version__)
    store = ImageStore(workspace)
    analyses = AnalysisStore(workspace, store)
    jobs = JobStore(workspace, analyses)
    max_bytes = max_upload_mb * 1024 * 1024

    # The Vite dev server proxies /api, but allow direct access from it too.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def get_or_404(image_id: str):
        try:
            return store.image(image_id)
        except ImageNotFound:
            raise HTTPException(404, "Image not found.") from None

    @app.get("/api/health")
    def health():
        return {"status": "ok", "engine_version": bioimage_engine.__version__}

    @app.post("/api/images", status_code=201)
    async def upload_image(request: Request, file: UploadFile = File(...)):
        length = request.headers.get("content-length")
        if length and int(length) > max_bytes + 1024 * 1024:
            raise HTTPException(413, f"File is larger than the {max_upload_mb} MB limit.")
        data = await file.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise HTTPException(413, f"File is larger than the {max_upload_mb} MB limit.")
        try:
            return store.add(data, file.filename or "image")
        except ImageLoadError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.get("/api/samples")
    def list_samples():
        return [{"name": k, **{f: v[f] for f in ("title", "description", "kind")},
                 "available": (SAMPLES_DIR / v["file"]).is_file()}
                for k, v in SAMPLES.items()]

    @app.post("/api/samples/{name}", status_code=201)
    def load_sample(name: str):
        sample = SAMPLES.get(name)
        if sample is None:
            raise HTTPException(404, "Unknown sample.")
        path = SAMPLES_DIR / sample["file"]
        if not path.is_file():
            raise HTTPException(404, "Sample file is missing from data/samples.")
        try:
            return store.add(path.read_bytes(), sample["file"])
        except ImageLoadError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.get("/api/images")
    def list_images():
        return store.list()

    @app.get("/api/images/{image_id}")
    def get_image(image_id: str):
        try:
            return store.record(image_id)
        except ImageNotFound:
            raise HTTPException(404, "Image not found.") from None

    @app.delete("/api/images/{image_id}", status_code=204)
    def delete_image(image_id: str):
        try:
            store.delete(image_id)
        except ImageNotFound:
            raise HTTPException(404, "Image not found.") from None
        return Response(status_code=204)

    @app.get("/api/images/{image_id}/display.png")
    def display_png(
        image_id: str,
        channel: int = Query(0, ge=0),
        z: int = Query(0, ge=0),
        t: int = Query(0, ge=0),
        mode: Literal["percentile", "full-range", "dtype-range"] = "percentile",
        low_percentile: float = Query(0.5, ge=0, le=100),
        high_percentile: float = Query(99.5, ge=0, le=100),
    ):
        image = get_or_404(image_id)
        try:
            plane = image.plane(channel=channel, z=z, t=t)
            window = display_window(plane, mode, low_percentile, high_percentile)
        except (IndexError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from None
        png = encode_png(to_display_uint8(plane, window))
        return Response(
            png,
            media_type="image/png",
            headers={
                # The window is reported so the UI can show which intensities are displayed.
                "X-Display-Low": repr(window.low),
                "X-Display-High": repr(window.high),
                "Access-Control-Expose-Headers": "X-Display-Low, X-Display-High",
                "Cache-Control": "no-cache",
            },
        )

    @app.get("/api/detection-params")
    def detection_params():
        """Default parameters and their JSON Schema (descriptions drive UI help text)."""
        return {"defaults": DetectionRequest().model_dump(),
                "schema": DetectionRequest.model_json_schema()}

    @app.post("/api/images/{image_id}/detections", status_code=201)
    def run_detection(image_id: str, req: DetectionRequest):
        get_or_404(image_id)
        try:
            return analyses.run_detection(image_id, req)
        except (IndexError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from None

    @app.get("/api/analyses/{analysis_id}")
    @app.get("/api/detections/{analysis_id}")
    def get_detection(analysis_id: str):
        try:
            manifest = analyses.manifest(analysis_id)
            seeds = analyses.arrays(analysis_id)["seeds"].tolist()
        except AnalysisNotFound:
            raise HTTPException(404, "Analysis not found.") from None
        return {**manifest, "seeds": seeds}

    @app.get("/api/analyses/{analysis_id}/layers/{layer}.png")
    @app.get("/api/detections/{analysis_id}/layers/{layer}.png")
    def detection_layer(analysis_id: str, layer: str,
                        mode: Literal["percentile", "full-range"] = "percentile"):
        if layer not in LAYERS:
            raise HTTPException(404, f"Unknown layer. Available: {', '.join(LAYERS)}.")
        try:
            arrays = analyses.arrays(analysis_id)
        except AnalysisNotFound:
            raise HTTPException(404, "Analysis not found.") from None
        source = "labels" if layer in ("labels", "outlines", "flagged") else layer
        if source not in arrays:
            raise HTTPException(404, f"This analysis has no '{layer}' layer.")
        if layer == "mask":
            return png_response(encode_png(mask_overlay_rgba(arrays["mask"])))
        if layer == "flagged":
            df = analyses.measurements(analysis_id)
            flags = dict(zip(df["label"].astype(int), df["qc_flags"], strict=True)) \
                if "qc_flags" in df else {}
            return png_response(encode_png(flagged_overlay_rgba(arrays["labels"], flags)))
        if layer in ("labels", "outlines"):
            return png_response(encode_png(
                labels_overlay_rgba(arrays["labels"], outlines_only=layer == "outlines")))
        data = arrays[layer]
        window = display_window(data, mode)
        return png_response(
            encode_png(to_display_uint8(data, window)),
            {"X-Display-Low": repr(window.low), "X-Display-High": repr(window.high),
             "Access-Control-Expose-Headers": "X-Display-Low, X-Display-High"},
        )

    @app.get("/api/methods")
    def list_methods():
        return [
            {"name": m.name, "title": m.title, "description": m.description,
             "available": getattr(m, "available", True),
             "defaults": m.Params().model_dump(), "schema": m.Params.model_json_schema()}
            for m in METHODS.values()
        ]

    @app.post("/api/images/{image_id}/segmentations", status_code=201)
    def run_segmentation(image_id: str, req: SegmentationRequest):
        get_or_404(image_id)
        try:
            return analyses.run_segmentation(image_id, req)
        except ValidationError as exc:
            msg = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
            raise HTTPException(422, msg) from None
        except (IndexError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from None
        except RuntimeError as exc:  # optional method not installed
            raise HTTPException(503, str(exc)) from None

    def measured(analysis_id: str):
        try:
            return analyses.measurements_json(analysis_id)
        except AnalysisNotFound:
            raise HTTPException(404, "No measurements for this analysis.") from None

    @app.get("/api/analyses/{analysis_id}/cell-cycle")
    def cell_cycle(analysis_id: str):
        try:
            df = analyses.measurements(analysis_id)
        except AnalysisNotFound:
            raise HTTPException(404, "No measurements for this analysis.") from None
        return cellcycle_report.single_image(df)

    @app.get("/api/jobs/{job_id}/cell-cycle")
    def job_cell_cycle(job_id: str):
        job_or_404(job_id)
        return cellcycle_report.pooled(jobs.measurement_frames(job_id))

    @app.put("/api/images/{image_id}/calibration")
    def set_calibration(image_id: str, body: CalibrationRequest):
        get_or_404(image_id)
        try:
            return store.set_calibration(image_id, body.pixel_size_um)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.get("/api/images/{image_id}/analyses")
    def image_analyses(image_id: str):
        get_or_404(image_id)
        return analyses.list_for_image(image_id)

    # ------------------------------------------------------------------ jobs (Phase 7)
    @app.post("/api/jobs", status_code=202)
    def create_job(req: JobRequest):
        try:
            return jobs.submit(req)
        except ImageNotFound as exc:
            raise HTTPException(404, f"Image not found: {exc}") from None
        except ValidationError as exc:
            msg = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
            raise HTTPException(422, msg) from None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from None

    def job_or_404(job_id: str):
        try:
            return jobs.get(job_id)
        except JobNotFound:
            raise HTTPException(404, "Job not found") from None

    @app.get("/api/jobs")
    def list_jobs():
        return [{k: j[k] for k in ("id", "created_at", "status", "method", "total", "done")}
                for j in jobs.list()]

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str):
        return job_or_404(job_id)

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str):
        try:
            return jobs.cancel(job_id)
        except JobNotFound:
            raise HTTPException(404, "Job not found") from None

    @app.get("/api/jobs/{job_id}/summary")
    def job_summary(job_id: str):
        job_or_404(job_id)
        df = jobs.per_image_summary(job_id)
        return {"rows": json.loads(df.to_json(orient="records"))}

    @app.get("/api/jobs/{job_id}/distribution")
    def job_distribution(job_id: str, column: str | None = None, include_border: bool = False):
        job_or_404(job_id)
        try:
            return jobs.distribution(job_id, column, include_border)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None

    @app.get("/api/jobs/{job_id}/export.csv")
    def job_csv(job_id: str):
        job_or_404(job_id)
        return Response(jobs.export_csv(job_id), media_type="text/csv", headers={
            "Content-Disposition": f'attachment; filename="bioimage_batch_{job_id[:8]}.csv"'})

    @app.get("/api/jobs/{job_id}/export.zip")
    def job_zip(job_id: str):
        job_or_404(job_id)
        return Response(jobs.export_zip(job_id), media_type="application/zip", headers={
            "Content-Disposition": f'attachment; filename="bioimage_batch_{job_id[:8]}.zip"'})

    @app.get("/api/analyses/{analysis_id}/measurements")
    def measurements(analysis_id: str):
        return measured(analysis_id)

    @app.get("/api/analyses/{analysis_id}/export.csv")
    def export_csv(analysis_id: str):
        try:
            csv = analyses.export_csv(analysis_id)
            stem = Path(analyses.manifest(analysis_id)["inputs"]["filename"]).stem
        except AnalysisNotFound:
            raise HTTPException(404, "No measurements for this analysis.") from None
        return Response(csv.encode("utf-8-sig"), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition":
                                 f'attachment; filename="{stem}_measurements.csv"'})

    @app.get("/api/analyses/{analysis_id}/export.zip")
    def export_zip(analysis_id: str):
        try:
            data = analyses.export_zip(analysis_id)
            stem = Path(analyses.manifest(analysis_id)["inputs"]["filename"]).stem
        except AnalysisNotFound:
            raise HTTPException(404, "No exportable analysis.") from None
        return Response(data, media_type="application/zip",
                        headers={"Content-Disposition":
                                 f'attachment; filename="{stem}_bioimage.zip"'})

    def labels_or_404(analysis_id: str) -> np.ndarray:
        try:
            arrays = analyses.arrays(analysis_id)
        except AnalysisNotFound:
            raise HTTPException(404, "Analysis not found.") from None
        if "labels" not in arrays:
            raise HTTPException(404, "This analysis has no segmentation.")
        return arrays["labels"]

    def describe_object(labels: np.ndarray, label: int) -> dict:
        rr, cc = np.nonzero(labels == label)
        if rr.size == 0:
            raise HTTPException(404, f"No nucleus with label {label}.")
        r0, r1, c0, c1 = rr.min(), rr.max() + 1, cc.min(), cc.max() + 1
        crop = np.pad(labels[r0:r1, c0:c1] == label, 1)
        contour = max(measure.find_contours(crop.astype(float), 0.5), key=len)
        # find_contours gives pixel-centre coordinates in the padded crop
        polygon = [[float(r + r0 - 1), float(c + c0 - 1)] for r, c in contour]
        return {
            "label": int(label),
            "area_px": int(rr.size),
            "centroid": [float(rr.mean()), float(cc.mean())],
            "bbox": [int(r0), int(c0), int(r1), int(c1)],
            "touches_border": bool(
                r0 == 0 or c0 == 0 or r1 == labels.shape[0] or c1 == labels.shape[1]
            ),
            "polygon": polygon,
        }

    @app.get("/api/analyses/{analysis_id}/objects/at")
    def object_at(analysis_id: str, row: int = Query(..., ge=0), col: int = Query(..., ge=0)):
        """The nucleus under a pixel, with its outline as a polygon in image coordinates."""
        labels = labels_or_404(analysis_id)
        if row >= labels.shape[0] or col >= labels.shape[1]:
            raise HTTPException(422, "Pixel outside the image.")
        label = int(labels[row, col])
        return {"label": 0} if label == 0 else describe_object(labels, label)

    @app.get("/api/analyses/{analysis_id}/objects/{label}")
    def object_by_label(analysis_id: str, label: int):
        return describe_object(labels_or_404(analysis_id), label)

    return app


app = create_app()
