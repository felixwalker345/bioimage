"""Running and storing detection analyses.

Each run is stored as ``<workspace>/analyses/<id>/`` with

* ``manifest.json``: inputs (image id, SHA-256, plane), every parameter, results, versions
* ``arrays.npz``: processed image, foreground mask, seed map, background (if any)
"""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import BaseModel, Field

from bioimage_engine.detection import DetectionParams, detect_nuclei
from bioimage_engine.methods import get_method
from bioimage_engine.preprocess import PreprocessParams, preprocess
from bioimage_engine.provenance import build_manifest
from bioimage_engine.segmentation import border_labels

from .storage import ImageStore

_ID_RE = re.compile(r"^[0-9a-f]{32}$")


class PlaneRef(BaseModel):
    channel: int = Field(0, ge=0)
    z: int = Field(0, ge=0)
    t: int = Field(0, ge=0)


class DetectionRequest(BaseModel):
    plane: PlaneRef = PlaneRef()
    preprocess: PreprocessParams = PreprocessParams()
    detection: DetectionParams = DetectionParams()


class SegmentationRequest(BaseModel):
    plane: PlaneRef = PlaneRef()
    method: str = "classical-watershed"
    # Validated against the chosen method's parameter model in run_segmentation.
    params: dict[str, Any] = Field(default_factory=dict)


class AnalysisNotFound(KeyError):
    pass


class AnalysisStore:
    def __init__(self, root: Path, images: ImageStore):
        self.dir = Path(root) / "analyses"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.images = images
        self._arrays: dict[str, dict[str, np.ndarray]] = {}

    def _path(self, analysis_id: str) -> Path:
        if not _ID_RE.match(analysis_id) or not (self.dir / analysis_id).is_dir():
            raise AnalysisNotFound(analysis_id)
        return self.dir / analysis_id

    def run_detection(self, image_id: str, req: DetectionRequest) -> dict[str, Any]:
        image = self.images.image(image_id)
        record = self.images.record(image_id)
        plane = image.plane(req.plane.channel, req.plane.z, req.plane.t)  # IndexError if bad
        processed, inter = preprocess(plane, req.preprocess)
        result = detect_nuclei(processed, req.detection)

        cal = image.metadata.calibration
        results = {
            "threshold": result.threshold,
            "n_seeds": result.n_seeds,
            "n_components": result.n_components,
            "foreground_fraction": result.foreground_fraction,
            "warnings": result.warnings,
        }
        manifest = build_manifest(
            kind="detection",
            inputs={
                "image_id": image_id,
                "filename": record["metadata"]["filename"],
                "sha256": record["sha256"],
                "plane": req.plane.model_dump(),
                "calibration": {"pixel_size_x": cal.pixel_size_x,
                                "pixel_size_y": cal.pixel_size_y, "source": cal.source},
            },
            params={"preprocess": req.preprocess.model_dump(),
                    "detection": req.detection.model_dump()},
            results=results,
        )
        analysis_id = uuid.uuid4().hex
        manifest["id"] = analysis_id
        d = self.dir / analysis_id
        d.mkdir()
        arrays = {
            "processed": processed.astype(np.float32),
            "mask": result.mask,
            "seed_map": result.seed_map.astype(np.float32),
            "seeds": result.seeds.astype(np.int32),
        }
        if "background" in inter:
            arrays["background"] = inter["background"].astype(np.float32)
        np.savez_compressed(d / "arrays.npz", **arrays)
        (d / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
        self._remember(analysis_id, arrays)
        return {**manifest, "seeds": result.seeds.tolist()}

    def _inputs(self, image_id: str, plane: PlaneRef) -> dict[str, Any]:
        image = self.images.image(image_id)
        record = self.images.record(image_id)
        cal = image.metadata.calibration
        return {
            "image_id": image_id,
            "filename": record["metadata"]["filename"],
            "sha256": record["sha256"],
            "plane": plane.model_dump(),
            "calibration": {"pixel_size_x": cal.pixel_size_x,
                            "pixel_size_y": cal.pixel_size_y, "source": cal.source},
        }

    def _save(self, manifest: dict[str, Any], arrays: dict[str, np.ndarray]) -> str:
        analysis_id = uuid.uuid4().hex
        manifest["id"] = analysis_id
        d = self.dir / analysis_id
        d.mkdir()
        np.savez_compressed(d / "arrays.npz", **arrays)
        (d / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
        self._remember(analysis_id, arrays)
        return analysis_id

    def run_segmentation(self, image_id: str, req: SegmentationRequest) -> dict[str, Any]:
        method = get_method(req.method)  # ValueError if unknown
        params = method.Params.model_validate(req.params)  # ValidationError -> 422
        image = self.images.image(image_id)
        plane = image.plane(req.plane.channel, req.plane.z, req.plane.t)
        result = method.run(plane, params)
        border = border_labels(result.labels)
        results = {
            "n_objects": result.n_objects,
            "n_seeds": len(result.seeds),
            "threshold": result.threshold,
            "border_labels": border.tolist(),
            "warnings": result.warnings,
        }
        manifest = build_manifest(
            kind="segmentation",
            inputs=self._inputs(image_id, req.plane),
            params={"method": method.name, **params.model_dump()},
            results=results,
        )
        arrays = {"labels": result.labels, "seeds": result.seeds.astype(np.int32)}
        for k in ("processed", "seed_map", "background", "landscape"):
            if k in result.intermediates:
                arrays[k] = result.intermediates[k].astype(np.float32)
        if "mask" in result.intermediates:
            arrays["mask"] = result.intermediates["mask"]
        self._save(manifest, arrays)
        return {**manifest, "seeds": result.seeds.tolist()}

    def _remember(self, analysis_id, arrays):
        self._arrays[analysis_id] = arrays
        while len(self._arrays) > 6:
            self._arrays.pop(next(iter(self._arrays)))

    def manifest(self, analysis_id: str) -> dict[str, Any]:
        return json.loads((self._path(analysis_id) / "manifest.json").read_text())

    def arrays(self, analysis_id: str) -> dict[str, np.ndarray]:
        if analysis_id not in self._arrays:
            with np.load(self._path(analysis_id) / "arrays.npz") as z:
                self._remember(analysis_id, {k: z[k] for k in z.files})
        return self._arrays[analysis_id]
