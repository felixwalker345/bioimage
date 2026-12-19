"""Running and storing detection analyses.

Each run is stored as ``<workspace>/analyses/<id>/`` with

* ``manifest.json``: inputs (image id, SHA-256, plane), every parameter, results, versions
* ``arrays.npz``: processed image, foreground mask, seed map, background (if any)
"""

from __future__ import annotations

import io
import json
import re
import uuid
import zipfile
from pathlib import Path
from typing import Any

import imageio.v3 as iio
import numpy as np
import pandas as pd
import tifffile
from pydantic import BaseModel, Field

from bioimage_engine.detection import DetectionParams, detect_nuclei
from bioimage_engine.measure import (
    FEATURES,
    UNEVEN_BACKGROUND_WARN,
    background_level,
    column_units,
    measure_nuclei,
    summarise,
)
from bioimage_engine.methods import get_method
from bioimage_engine.overlay import annotated_rgb
from bioimage_engine.preprocess import PreprocessParams, preprocess
from bioimage_engine.provenance import build_manifest
from bioimage_engine.segmentation import border_labels

from .storage import ImageStore

_ID_RE = re.compile(r"^[0-9a-f]{32}$")

EXPORT_README = """BioImage analysis export

*_measurements.csv  One row per segmented nucleus. Units are in the column headers.
                    Intensities are raw values from the original image plane.
                    touches_border = True: the nucleus is cut off by the image edge, so
                    its shape measurements are incomplete.
*_summary.json      Population statistics (shape statistics exclude border nuclei).
*_manifest.json     Everything needed to reproduce the analysis: input file SHA-256,
                    image plane, every parameter, software versions, warnings.
*_labels.tif        Label image: 0 = background, n = nucleus with label n.
*_annotated.png     Contrast-stretched image with nucleus outlines, for viewing only.

These are automated results from a research and teaching tool. They have not been
validated for this image; review the segmentation before interpreting measurements.
"""



def save_arrays(path: Path, arrays: dict[str, np.ndarray]) -> None:
    """Write arrays as a .npz that ``np.load`` reads, using fast (level 1) deflate.

    ``np.savez_compressed`` always uses level 6; on a 2080 x 4176 image that took
    3.0 s against 1.5 s for level 1, for files 45 MB vs 47 MB (Phase 7 profiling).
    Written to a temporary name and renamed, so a crash never leaves half a file.
    """
    tmp = path.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as zf:
        for name, arr in arrays.items():
            with zf.open(f"{name}.npy", "w", force_zip64=True) as f:
                np.lib.format.write_array(f, np.ascontiguousarray(arr), allow_pickle=False)
    tmp.replace(path)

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
        save_arrays(d / "arrays.npz", arrays)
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
        save_arrays(d / "arrays.npz", arrays)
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
        cal = image.metadata.calibration
        table = measure_nuclei(result.labels, plane, cal)
        summary = summarise(table, plane.shape, cal,
                            background_level(plane.astype(float), result.labels))
        warnings = list(result.warnings)
        unev = summary.get("background_unevenness")
        if unev is not None and unev > UNEVEN_BACKGROUND_WARN:
            warnings.append(
                f"Background is uneven: local background varies by {unev:.0%} of the typical "
                "nuclear signal across the image. Intensity measurements use the local "
                "background around each nucleus (intensity_integrated_localbg); check for "
                "uneven illumination or haze before comparing intensities.")
        results = {
            "n_objects": result.n_objects,
            "n_seeds": len(result.seeds),
            "threshold": result.threshold,
            "border_labels": border.tolist(),
            "warnings": warnings,
            "summary": summary,
            # image layers this method can show (deep-learning methods have no
            # intermediate images; their mask is simply "inside any nucleus")
            "layers": [k for k in ("processed", "seed_map", "background", "landscape")
                       if k in result.intermediates],
        }
        manifest = build_manifest(
            kind="segmentation",
            inputs=self._inputs(image_id, req.plane),
            params={"method": method.name, **params.model_dump()},
            results=results,
        )
        arrays = {"labels": result.labels, "seeds": result.seeds.astype(np.int32),
                  "plane": plane}
        for k in ("processed", "seed_map", "background", "landscape"):
            if k in result.intermediates:
                arrays[k] = result.intermediates[k].astype(np.float32)
        arrays["mask"] = result.intermediates.get("mask", result.labels > 0)
        analysis_id = self._save(manifest, arrays)
        table.to_csv(self.dir / analysis_id / "measurements.csv", index=False)
        return {**manifest, "seeds": result.seeds.tolist()}

    # ------------------------------------------------------------ measurements/export

    def measurements(self, analysis_id: str) -> pd.DataFrame:
        path = self._path(analysis_id) / "measurements.csv"
        if not path.exists():
            raise AnalysisNotFound(analysis_id)
        df = pd.read_csv(path)
        if "qc_flags" in df:
            qc = df["qc_flags"].astype(object)  # empty string is read back as NaN
            df["qc_flags"] = qc.where(qc.notna(), "")
        return df

    def measurements_json(self, analysis_id: str) -> dict[str, Any]:
        df = self.measurements(analysis_id)
        units = column_units(df)
        columns = [{"name": c, "unit": units[c],
                    "description": FEATURES[c.removesuffix("_um2").removesuffix("_um")].description
                    if c.removesuffix("_um2").removesuffix("_um") in FEATURES else ""}
                   for c in df.columns]
        rows = json.loads(df.to_json(orient="records"))  # NaN -> null
        return {"columns": columns, "rows": rows}

    def export_csv(self, analysis_id: str) -> str:
        """CSV with units in the header, e.g. 'area [px²]'."""
        return self.csv_with_units(self.measurements(analysis_id))

    @staticmethod
    def csv_with_units(df: pd.DataFrame) -> str:
        df = df.copy()
        units = column_units(df)
        df.columns = [f"{c} [{units[c]}]" if units[c] not in ("", "1") else c for c in df.columns]
        return df.to_csv(index=False, float_format="%.6g")

    def export_zip(self, analysis_id: str) -> bytes:
        manifest = self.manifest(analysis_id)
        arrays = self.arrays(analysis_id)
        if "plane" not in arrays:
            raise AnalysisNotFound(analysis_id)
        buf = io.BytesIO()
        stem = Path(manifest["inputs"]["filename"]).stem
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(f"{stem}_measurements.csv", self.export_csv(analysis_id))
            z.writestr(f"{stem}_summary.json", json.dumps(manifest["results"]["summary"],
                                                          indent=2, ensure_ascii=False))
            z.writestr(f"{stem}_manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))
            png = io.BytesIO()
            iio.imwrite(png, annotated_rgb(arrays["plane"], arrays["labels"]), extension=".png")
            z.writestr(f"{stem}_annotated.png", png.getvalue())
            tif = io.BytesIO()
            tifffile.imwrite(tif, arrays["labels"].astype(np.uint32 if arrays["labels"].max()
                                                          > 65535 else np.uint16))
            z.writestr(f"{stem}_labels.tif", tif.getvalue())
            z.writestr("README.txt", EXPORT_README)
        return buf.getvalue()

    def _remember(self, analysis_id, arrays):
        self._arrays[analysis_id] = arrays
        while len(self._arrays) > 6:
            self._arrays.pop(next(iter(self._arrays)))

    def list_for_image(self, image_id: str) -> list[dict[str, Any]]:
        """Past segmentations of one image, newest first (small summaries only)."""
        out = []
        for f in self.dir.glob("*/manifest.json"):
            m = json.loads(f.read_text())
            if m.get("kind") != "segmentation" or m["inputs"].get("image_id") != image_id:
                continue
            out.append({"id": m["id"], "created_at": m["created_at"],
                        "method": m["params"].get("method"), "plane": m["inputs"]["plane"],
                        "n_objects": m["results"]["n_objects"]})
        return sorted(out, key=lambda x: x["created_at"], reverse=True)

    def manifest(self, analysis_id: str) -> dict[str, Any]:
        return json.loads((self._path(analysis_id) / "manifest.json").read_text())

    def arrays(self, analysis_id: str) -> dict[str, np.ndarray]:
        if analysis_id not in self._arrays:
            with np.load(self._path(analysis_id) / "arrays.npz") as z:
                self._remember(analysis_id, {k: z[k] for k in z.files})
        return self._arrays[analysis_id]
