"""Loading microscopy images and their metadata.

Design rules (see SCIENTIFIC_METHODS.md, "Image input"):

* The pixel data are returned exactly as stored. No rescaling, no type conversion,
  no channel merging. Analysis must always run on these original values.
* Every image is normalised to the OME axis order **TCZYX** (time, channel, z, y, x),
  so the rest of the engine never has to guess what an axis means.
* Physical calibration (micrometres per pixel) is only reported when it comes from a
  source we trust (OME-XML or ImageJ metadata), and the source is always recorded.
  Generic TIFF resolution tags are usually "dots per inch" written by image editors and
  are therefore *not* treated as calibration.
"""

from __future__ import annotations

import io as _io
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

import imageio.v3 as iio
import numpy as np
import tifffile
from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException

CANONICAL_AXES = "TCZYX"

CalibrationSource = Literal["ome", "imagej", "user", "none"]

# Conversion factors to micrometres for the length units we accept.
_UNIT_TO_UM = {
    "um": 1.0,
    "µm": 1.0,
    "μm": 1.0,  # Greek mu, a different code point from the micro sign
    "micron": 1.0,
    "microns": 1.0,
    "micrometer": 1.0,
    "micrometre": 1.0,
    "nm": 1e-3,
    "nanometer": 1e-3,
    "mm": 1e3,
    "millimeter": 1e3,
}

TIFF_MAGIC = (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"


class ImageLoadError(ValueError):
    """Raised when a file cannot be read as a supported microscopy image.

    The message is written for the end user and is shown in the interface.
    """


@dataclass(frozen=True)
class Calibration:
    """Physical size of one pixel.

    ``pixel_size_x``/``pixel_size_y`` are in micrometres, or ``None`` when unknown.
    """

    pixel_size_x: float | None = None
    pixel_size_y: float | None = None
    source: CalibrationSource = "none"

    @property
    def is_calibrated(self) -> bool:
        return self.pixel_size_x is not None and self.pixel_size_y is not None

    @property
    def unit(self) -> str:
        return "µm" if self.is_calibrated else "px"


@dataclass
class ImageMetadata:
    filename: str
    format: Literal["png", "jpeg", "tiff", "ome-tiff", "imagej-tiff"]
    dtype: str
    bit_depth: int
    shape_tczyx: tuple[int, int, int, int, int]
    original_axes: str
    channel_names: list[str]
    is_rgb: bool
    value_min: float
    value_max: float
    calibration: Calibration
    warnings: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def size_t(self) -> int:
        return self.shape_tczyx[0]

    @property
    def size_c(self) -> int:
        return self.shape_tczyx[1]

    @property
    def size_z(self) -> int:
        return self.shape_tczyx[2]

    @property
    def height(self) -> int:
        return self.shape_tczyx[3]

    @property
    def width(self) -> int:
        return self.shape_tczyx[4]

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["calibration"]["unit"] = self.calibration.unit
        d["calibration"]["is_calibrated"] = self.calibration.is_calibrated
        d["size_t"], d["size_c"], d["size_z"] = self.size_t, self.size_c, self.size_z
        d["height"], d["width"] = self.height, self.width
        return d


@dataclass
class MicroscopyImage:
    """Original pixel data in TCZYX order, plus metadata."""

    data: np.ndarray
    metadata: ImageMetadata

    def plane(self, channel: int = 0, z: int = 0, t: int = 0) -> np.ndarray:
        """Return one 2D (Y, X) plane, as a view on the original data."""
        m = self.metadata
        for name, value, size in (("channel", channel, m.size_c), ("z", z, m.size_z),
                                  ("t", t, m.size_t)):
            if not 0 <= value < size:
                raise IndexError(f"{name} index {value} out of range (0..{size - 1})")
        return self.data[t, channel, z]


# --------------------------------------------------------------------------- helpers


def _bit_depth(dtype: np.dtype) -> int:
    if dtype == np.bool_:
        return 1
    return dtype.itemsize * 8


def to_tczyx(data: np.ndarray, axes: str) -> np.ndarray:
    """Reorder/expand ``data`` with the given axis letters to TCZYX.

    ``S`` (RGB samples) is treated as channels. Axes other than T, C, Z, Y, X, S are
    rejected rather than silently squeezed.
    """
    axes = axes.upper().replace("S", "C") if "C" not in axes.upper() else axes.upper()
    if len(axes) != data.ndim:
        raise ImageLoadError(f"Axis description '{axes}' does not match {data.ndim}D data.")
    unknown = set(axes) - set(CANONICAL_AXES)
    if unknown:
        # Axes like 'Q' (unknown) of length 1 can be dropped safely; larger ones cannot.
        for ax in sorted(unknown):
            i = axes.index(ax)
            if data.shape[i] != 1:
                raise ImageLoadError(
                    f"Unsupported image dimension '{ax}' of size {data.shape[i]}. "
                    "BioImage supports time, channel, z, y and x."
                )
            data = np.take(data, 0, axis=i)
            axes = axes[:i] + axes[i + 1 :]
    if len(set(axes)) != len(axes):
        raise ImageLoadError(f"Repeated axis in '{axes}'.")
    for ax in CANONICAL_AXES:
        if ax not in axes:
            data = data[np.newaxis]
            axes = ax + axes
    return np.transpose(data, [axes.index(ax) for ax in CANONICAL_AXES])


def _to_um(value: float, unit: str | None) -> float:
    unit = (unit or "µm").strip()
    unit = unit.replace("\\u00B5", "µ")
    factor = _UNIT_TO_UM.get(unit.lower() if unit.isascii() else unit)
    if factor is None:
        raise ValueError(f"unknown unit {unit!r}")
    return float(value) * factor


def _plausible_pixel_size(um: float) -> bool:
    # Light microscopy pixel sizes are between a few nm (super-resolution) and ~100 µm.
    return 1e-3 <= um <= 100


def _ome_calibration(ome_xml: str, warnings: list[str]) -> tuple[Calibration, list[str]]:
    channel_names: list[str] = []
    try:
        root = ET.fromstring(ome_xml)
    except (ET.ParseError, DefusedXmlException):
        warnings.append("OME-XML metadata could not be parsed; calibration ignored.")
        return Calibration(), channel_names
    pixels = next((el for el in root.iter() if el.tag.endswith("Pixels")), None)
    if pixels is None:
        return Calibration(), channel_names
    channel_names = [
        ch.get("Name") or f"Channel {i}"
        for i, ch in enumerate(el for el in pixels if el.tag.endswith("Channel"))
    ]
    px, py = pixels.get("PhysicalSizeX"), pixels.get("PhysicalSizeY")
    if px is None or py is None:
        return Calibration(), channel_names
    try:
        sx = _to_um(float(px), pixels.get("PhysicalSizeXUnit"))
        sy = _to_um(float(py), pixels.get("PhysicalSizeYUnit"))
    except ValueError as exc:
        warnings.append(f"OME pixel size not usable ({exc}); reporting pixel units.")
        return Calibration(), channel_names
    if not (_plausible_pixel_size(sx) and _plausible_pixel_size(sy)):
        warnings.append(
            f"OME pixel size {sx:g} × {sy:g} µm is outside the plausible range for light "
            "microscopy; reporting pixel units."
        )
        return Calibration(), channel_names
    return Calibration(sx, sy, "ome"), channel_names


def _imagej_calibration(tif: tifffile.TiffFile, warnings: list[str]) -> Calibration:
    ij = tif.imagej_metadata or {}
    unit = ij.get("unit")
    page = tif.pages.first
    xres = page.tags.get("XResolution")
    yres = page.tags.get("YResolution")
    if not unit or xres is None:
        return Calibration()
    if unit.lower() in ("pixel", "pixels", "px", ""):
        return Calibration()

    def size(tag) -> float:
        num, den = tag.value
        if num == 0:
            raise ValueError("zero resolution")
        return den / num  # resolution is pixels per unit, we want units per pixel

    try:
        sx = _to_um(size(xres), unit)
        sy = _to_um(size(yres if yres is not None else xres), unit)
    except (ValueError, TypeError) as exc:
        warnings.append(f"ImageJ calibration not usable ({exc}); reporting pixel units.")
        return Calibration()
    if not (_plausible_pixel_size(sx) and _plausible_pixel_size(sy)):
        warnings.append(
            f"ImageJ pixel size {sx:g} × {sy:g} µm is implausible; reporting pixel units."
        )
        return Calibration()
    return Calibration(sx, sy, "imagej")


# --------------------------------------------------------------------------- readers


def _read_tiff(buf: bytes, filename: str) -> MicroscopyImage:
    warnings: list[str] = []
    extra: dict[str, Any] = {}
    try:
        with tifffile.TiffFile(_io.BytesIO(buf)) as tif:
            if not tif.series:
                raise ImageLoadError("The TIFF file contains no image data.")
            series = tif.series[0]
            if len(tif.series) > 1:
                warnings.append(
                    f"File contains {len(tif.series)} image series; only the first is loaded."
                )
            data = series.asarray()
            axes = series.axes
            # A plain multipage TIFF does not say what its pages are ('Q' or 'I' in
            # tifffile). Treat them as z-planes, and say so, rather than guessing silently.
            for generic in ("Q", "I"):
                if generic in axes and data.shape[axes.index(generic)] > 1:
                    target = next((a for a in "ZT" if a not in axes), None)
                    if target is None:
                        break
                    axes = axes.replace(generic, target, 1)
                    kind = "z-planes" if target == "Z" else "time points"
                    warnings.append(
                        f"The file has {data.shape[axes.index(target)]} unlabelled pages; "
                        f"they are treated as {kind}. Check this is correct."
                    )
            channel_names: list[str] = []
            if tif.is_ome and tif.ome_metadata:
                fmt = "ome-tiff"
                calibration, channel_names = _ome_calibration(tif.ome_metadata, warnings)
            elif tif.is_imagej:
                fmt = "imagej-tiff"
                calibration = _imagej_calibration(tif, warnings)
            else:
                fmt = "tiff"
                calibration = Calibration()
                if "XResolution" in tif.pages.first.tags:
                    extra["tiff_resolution_tag"] = str(tif.pages.first.tags["XResolution"].value)
                    warnings.append(
                        "The TIFF has a generic resolution tag, which is usually a print "
                        "resolution (dpi) rather than a microscope calibration, so it is not "
                        "used. Enter the pixel size manually to get micrometre measurements."
                    )
            page = tif.pages.first
            is_rgb = page.photometric == tifffile.PHOTOMETRIC.RGB
            sig = page.tags.get("SignificantBits") if hasattr(page, "tags") else None
            if sig is not None:
                extra["significant_bits"] = sig.value
    except ImageLoadError:
        raise
    except Exception as exc:  # tifffile raises many exception types for corrupt files
        raise ImageLoadError(f"Could not read TIFF file: {exc}") from exc
    return _finish(data, axes, filename, fmt, calibration, channel_names, is_rgb, warnings, extra)


def _read_flat(buf: bytes, filename: str, fmt: Literal["png", "jpeg"]) -> MicroscopyImage:
    warnings: list[str] = []
    try:
        data = iio.imread(buf, extension=".png" if fmt == "png" else ".jpg")
    except Exception as exc:
        raise ImageLoadError(f"Could not read {fmt.upper()} file: {exc}") from exc
    is_rgb = False
    if data.ndim == 3:
        if data.shape[-1] == 4:
            if not np.all(data[..., 3] == data[..., 3].flat[0]):
                warnings.append("The image has a non-uniform alpha channel; it was discarded.")
            data = data[..., :3]
        if data.shape[-1] == 3:
            if np.array_equal(data[..., 0], data[..., 1]) and np.array_equal(
                data[..., 1], data[..., 2]
            ):
                data = np.ascontiguousarray(data[..., 0])
                warnings.append("RGB image with identical channels was read as greyscale.")
            else:
                is_rgb = True
        elif data.shape[-1] == 2:  # greyscale + alpha
            data = np.ascontiguousarray(data[..., 0])
    if fmt == "jpeg":
        warnings.append(
            "JPEG uses lossy compression, which alters pixel intensities. Intensity "
            "measurements from JPEG files are not reliable; use TIFF or PNG if possible."
        )
    warnings.append(f"{fmt.upper()} files carry no microscope calibration; units are pixels.")
    axes = "YXS" if is_rgb else "YX"
    return _finish(data, axes, filename, fmt, Calibration(), [], is_rgb, warnings, {})


def _finish(data, axes, filename, fmt, calibration, channel_names, is_rgb, warnings, extra):
    if data.size == 0:
        raise ImageLoadError("The image is empty.")
    if data.dtype.kind not in "uif" and data.dtype != np.bool_:
        raise ImageLoadError(f"Unsupported pixel type {data.dtype}.")
    if data.dtype.kind == "c":
        raise ImageLoadError("Complex-valued images are not supported.")
    tczyx = to_tczyx(data, axes)
    t, c, z, y, x = tczyx.shape
    if y < 2 or x < 2:
        raise ImageLoadError(f"Image is too small ({y}×{x} pixels).")
    if is_rgb:
        channel_names = ["Red", "Green", "Blue"]
        warnings.append(
            "Colour (RGB) image. Choose the channel that contains the nuclear stain; "
            "BioImage v1 is designed for fluorescence nuclear stains, not histology."
        )
    if len(channel_names) != c:
        channel_names = [f"Channel {i}" for i in range(c)]
    if data.dtype.kind == "f" and not np.all(np.isfinite(tczyx)):
        warnings.append("Image contains NaN or infinite values.")
    finite = tczyx[np.isfinite(tczyx)] if data.dtype.kind == "f" else tczyx
    meta = ImageMetadata(
        filename=filename,
        format=fmt,
        dtype=str(data.dtype),
        bit_depth=_bit_depth(data.dtype),
        shape_tczyx=(t, c, z, y, x),
        original_axes=axes,
        channel_names=channel_names,
        is_rgb=is_rgb,
        value_min=float(finite.min()) if finite.size else float("nan"),
        value_max=float(finite.max()) if finite.size else float("nan"),
        calibration=calibration,
        warnings=warnings,
        extra=extra,
    )
    return MicroscopyImage(tczyx, meta)


def sniff_format(buf: bytes) -> Literal["tiff", "png", "jpeg"] | None:
    if buf[:4] in TIFF_MAGIC:
        return "tiff"
    if buf[:8] == PNG_MAGIC:
        return "png"
    if buf[:3] == JPEG_MAGIC:
        return "jpeg"
    return None


def load_image_bytes(buf: bytes, filename: str = "image") -> MicroscopyImage:
    """Load an image from raw file bytes. The format is detected from content, not name."""
    if not buf:
        raise ImageLoadError("The file is empty.")
    kind = sniff_format(buf)
    if kind == "tiff":
        return _read_tiff(buf, filename)
    if kind in ("png", "jpeg"):
        return _read_flat(buf, filename, kind)
    raise ImageLoadError(
        "Unsupported file format. BioImage reads TIFF (including multipage, ImageJ and "
        "OME-TIFF), PNG and JPEG."
    )


def load_image(path: str | Path) -> MicroscopyImage:
    """Load an image file from disk."""
    path = Path(path)
    return load_image_bytes(path.read_bytes(), filename=path.name)


def with_calibration(image: MicroscopyImage, pixel_size_um: float) -> MicroscopyImage:
    """Return the image with a user-supplied isotropic XY calibration."""
    if not _plausible_pixel_size(pixel_size_um):
        raise ValueError("Pixel size must be between 0.001 and 100 µm.")
    meta = ImageMetadata(**{**image.metadata.__dict__})
    meta.calibration = Calibration(pixel_size_um, pixel_size_um, "user")
    return MicroscopyImage(image.data, meta)


_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


def safe_filename(name: str) -> str:
    """Strip path components and unusual characters from an uploaded file name."""
    name = Path(name.replace("\\", "/")).name or "image"
    return _SAFE_NAME.sub("_", name)[:200]
