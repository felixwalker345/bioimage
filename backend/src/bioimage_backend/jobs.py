"""Background analysis jobs.

A job runs one segmentation method with one parameter set on one or more images, one
after another, in a single worker thread. The HTTP request that creates the job returns
at once; the browser polls the job for progress. This keeps the app responsive while a
slow model (Cellpose-SAM on a CPU: ~15 s per image) runs, and is the basis of batch
processing.

One worker thread on purpose: the models use all CPU cores already, and TensorFlow /
PyTorch models are loaded once and reused.

Job state is kept in memory and mirrored to ``<workspace>/jobs/<id>.json`` so that a
finished job's results survive a restart. Jobs still queued or running when the server
stops are reported as interrupted on restart.
"""

from __future__ import annotations

import io
import json
import re
import threading
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Literal

import pandas as pd
from pydantic import BaseModel, Field

from .analyses import AnalysisStore, PlaneRef, SegmentationRequest

_ID_RE = re.compile(r"^[0-9a-f]{32}$")


class JobRequest(BaseModel):
    image_ids: list[str] = Field(min_length=1, max_length=1000)
    plane: PlaneRef = PlaneRef()
    method: str = "classical-watershed"
    params: dict[str, Any] = Field(default_factory=dict)


class JobNotFound(KeyError):
    pass


Status = Literal["queued", "running", "done", "failed", "interrupted", "cancelled"]


class JobStore:
    def __init__(self, workspace: Path, analyses: AnalysisStore):
        self.dir = Path(workspace) / "jobs"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.analyses = analyses
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bioimage-job")
        for f in self.dir.glob("*.json"):
            job = json.loads(f.read_text())
            if job["status"] in ("queued", "running"):
                job["status"] = "interrupted"
            self._jobs[job["id"]] = job

    # ------------------------------------------------------------------ state
    def _write(self, job: dict[str, Any]) -> None:
        tmp = self.dir / f"{job['id']}.json.tmp"
        tmp.write_text(json.dumps(job, indent=1))
        tmp.replace(self.dir / f"{job['id']}.json")

    def _update(self, job_id: str, **changes) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.update(changes)
            self._write(job)

    def get(self, job_id: str) -> dict[str, Any]:
        if not _ID_RE.match(job_id) or job_id not in self._jobs:
            raise JobNotFound(job_id)
        with self._lock:
            return json.loads(json.dumps(self._jobs[job_id]))

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            jobs = [dict(j) for j in self._jobs.values()]
        return sorted(jobs, key=lambda j: j["created_at"], reverse=True)

    # ------------------------------------------------------------------ running
    def submit(self, req: JobRequest) -> dict[str, Any]:
        """Validate cheaply up front (images exist, method and params valid), then queue."""
        from bioimage_engine.methods import get_method

        method = get_method(req.method)  # ValueError -> 422
        method.Params.model_validate(req.params)  # ValidationError -> 422
        if not getattr(method, "available", True):
            raise RuntimeError(f"Method {req.method!r} is not installed "
                               "(install the optional 'ml' extra).")
        names = {}
        for image_id in req.image_ids:
            names[image_id] = self.analyses.images.record(image_id)["metadata"]["filename"]
        job_id = uuid.uuid4().hex
        job = {
            "id": job_id,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "status": "queued",
            "method": req.method,
            "params": req.params,
            "plane": req.plane.model_dump(),
            "total": len(req.image_ids),
            "done": 0,
            "current": None,
            "items": [{"image_id": i, "filename": names[i], "status": "queued",
                       "analysis_id": None, "n_objects": None, "seconds": None,
                       "error": None} for i in req.image_ids],
        }
        with self._lock:
            self._jobs[job_id] = job
            self._write(job)
        self._pool.submit(self._run, job_id)
        return self.get(job_id)

    def cancel(self, job_id: str) -> dict[str, Any]:
        """Ask a job to stop. A queued job stops at once; a running job stops after the
        image it is working on (a model cannot be interrupted halfway through an image).
        Results already produced are kept."""
        job = self.get(job_id)  # JobNotFound
        if job["status"] in ("queued", "running"):
            self._update(job_id, cancel_requested=True)
        return self.get(job_id)

    def _cancelled(self, job_id: str) -> bool:
        with self._lock:
            return bool(self._jobs[job_id].get("cancel_requested"))

    def _finish_cancelled(self, job_id: str, from_item: int) -> None:
        with self._lock:
            job = self._jobs[job_id]
            for item in job["items"][from_item:]:
                if item["status"] in ("queued", "running"):
                    item["status"] = "cancelled"
            job.update(status="cancelled", current=None)
            self._write(job)

    def _run(self, job_id: str) -> None:
        job = self.get(job_id)
        if self._cancelled(job_id):
            self._finish_cancelled(job_id, 0)
            return
        self._update(job_id, status="running")
        failures = 0
        for k, item in enumerate(job["items"]):
            if self._cancelled(job_id):
                self._finish_cancelled(job_id, k)
                return
            self._set_item(job_id, k, status="running")
            self._update(job_id, current=item["filename"])
            t0 = time.perf_counter()
            try:
                res = self.analyses.run_segmentation(item["image_id"], SegmentationRequest(
                    plane=PlaneRef(**job["plane"]), method=job["method"], params=job["params"]))
                self._set_item(job_id, k, status="done", analysis_id=res["id"],
                               n_objects=res["results"]["n_objects"],
                               seconds=round(time.perf_counter() - t0, 2))
            except Exception as exc:  # one bad image must not stop the batch
                failures += 1
                self._set_item(job_id, k, status="failed", error=f"{type(exc).__name__}: {exc}",
                               seconds=round(time.perf_counter() - t0, 2))
            self._update(job_id, done=k + 1)
        status = "failed" if failures == len(job["items"]) else "done"
        self._update(job_id, status=status, current=None, failures=failures)

    def _set_item(self, job_id: str, k: int, **changes) -> None:
        with self._lock:
            self._jobs[job_id]["items"][k].update(changes)
            self._write(self._jobs[job_id])

    # ------------------------------------------------------------------ results
    def _done_items(self, job_id: str) -> list[dict[str, Any]]:
        return [i for i in self.get(job_id)["items"] if i["status"] == "done"]

    def measurement_frames(self, job_id: str) -> list[tuple[str, str, pd.DataFrame]]:
        """(filename, analysis id, measurements) for each successfully analysed image."""
        return [(i["filename"], i["analysis_id"], self.analyses.measurements(i["analysis_id"]))
                for i in self._done_items(job_id)]

    def combined_measurements(self, job_id: str) -> pd.DataFrame:
        """All nuclei of all successfully analysed images, with the image as a column."""
        frames = []
        for item in self._done_items(job_id):
            df = self.analyses.measurements(item["analysis_id"]).copy()
            df.insert(0, "image", item["filename"])
            df.insert(1, "analysis_id", item["analysis_id"])
            frames.append(df)
        return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()

    # columns that are identifiers or flags, not quantities worth comparing
    _NOT_COMPARABLE = {"label", "touches_border", "bbox_min_x", "bbox_min_y",
                       "bbox_max_x", "bbox_max_y", "qc_flags"}

    def distribution(self, job_id: str, column: str | None = None,
                     include_border: bool = False) -> dict[str, Any]:
        """Per-image values of one measurement, for comparing images side by side.

        Border-touching nuclei are left out by default: their shapes and areas are
        cut off by the image edge, so including them biases size and shape downwards.
        Only columns present in every analysed image are offered, so a calibrated
        column (area_um2) appears only when every image is calibrated.
        """
        from bioimage_engine.measure import column_units

        frames = [(item, self.analyses.measurements(item["analysis_id"]))
                  for item in self._done_items(job_id)]
        if not frames:
            return {"columns": [], "column": None, "unit": "", "images": []}
        def numeric_everywhere(col: str) -> bool:
            return all(col in df and pd.api.types.is_numeric_dtype(df[col]) for _, df in frames)

        common = [c for c in frames[0][1].columns
                  if c not in self._NOT_COMPARABLE and numeric_everywhere(c)]
        units = column_units(frames[0][1])
        if column is None:
            column = "area_um2" if "area_um2" in common else "area"
        if column not in common:
            raise ValueError(f"Unknown or non-comparable column {column!r}")
        images = []
        for item, df in frames:
            if not include_border and "touches_border" in df:
                df = df[~df["touches_border"].astype(bool)]
            vals = df[column]
            images.append({"image": item["filename"], "image_id": item["image_id"],
                           "analysis_id": item["analysis_id"],
                           "labels": df["label"].astype(int).tolist(),
                           "values": [None if pd.isna(v) else float(v) for v in vals]})
        return {"columns": [{"name": c, "unit": units.get(c, "")} for c in common],
                "column": column, "unit": units.get(column, ""),
                "include_border": include_border, "images": images}

    def per_image_summary(self, job_id: str) -> pd.DataFrame:
        """One row per image: count, density, and median of the main features."""
        rows = []
        for item in self.get(job_id)["items"]:
            row = {"image": item["filename"], "status": item["status"],
                   "n_nuclei": item["n_objects"], "error": item["error"]}
            if item["status"] == "done":
                summary = self.analyses.manifest(item["analysis_id"])["results"]["summary"]
                row["n_interior"] = summary.get("count_interior")
                row["n_flagged"] = summary.get("count_flagged")
                row["density_per_mm2"] = summary.get("density_per_mm2")
                feats = summary.get("features", {})
                for feat in ("area", "circularity", "solidity", "intensity_mean",
                             "intensity_integrated_bgsub"):
                    row[f"median_{feat}"] = (feats.get(feat) or {}).get("median")
                um = summary.get("pixel_size_um")  # only for isotropic calibration
                row["pixel_size_um"] = um
                row["median_area_um2"] = (row["median_area"] * um**2
                                          if um and row["median_area"] is not None else None)
            rows.append(row)
        return pd.DataFrame(rows)

    def export_csv(self, job_id: str) -> str:
        df = self.combined_measurements(job_id)
        return self.analyses.csv_with_units(df)

    def export_zip(self, job_id: str) -> bytes:
        job = self.get(job_id)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("all_measurements.csv", self.export_csv(job_id))
            z.writestr("per_image_summary.csv", self.per_image_summary(job_id).to_csv(index=False))
            z.writestr("job.json", json.dumps(job, indent=1))
            for item in self._done_items(job_id):
                stem = Path(item["filename"]).stem
                z.writestr(f"manifests/{stem}_manifest.json",
                           json.dumps(self.analyses.manifest(item["analysis_id"]), indent=1))
            z.writestr("README.txt", BATCH_README)
        return buf.getvalue()


BATCH_README = """BioImage batch export

all_measurements.csv   One row per nucleus from every successfully analysed image; the
                       'image' column names the source file. Units are in the headers.
per_image_summary.csv  One row per image: nucleus count, density (if calibrated), medians
                       of key features, number of QC-flagged nuclei, and any error.
job.json               The batch: method, parameters, image plane, per-image status.
manifests/             Full provenance (input SHA-256, parameters, versions) per image.

All images were analysed with the same method and parameters. Images differ in quality;
check the per-image summary for outliers and review flagged nuclei before comparing
conditions. Automated results from a research and teaching tool, not validated for
these images.
"""
