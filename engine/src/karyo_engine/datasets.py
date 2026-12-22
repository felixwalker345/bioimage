"""Loading annotated benchmark datasets.

BBBC039 (Caicedo et al. 2019, Cytometry A 95:952; Ljosa et al. 2012, Nat Methods 9:637;
licence CC0): 200 fields of U2OS cells, Hoechst stain, 16-bit TIFF (12-bit data),
520 × 696 px, with expert nucleus annotations and an official training / validation /
test split. Real data, not synthetic.

Mask encoding (verified on the files): RGBA PNG; channel 0 holds values 0-3, where 0 is
background and 1-3 are colours of a map colouring in which touching nuclei never share
a colour. A nucleus is therefore a connected component of one colour.

BBBC038 (Caicedo et al. 2019, Nat Methods 16:1247, the 2018 Data Science Bowl; licence
CC0): nuclei from many labs, stains, magnifications and cell types. Used here for a
generalisation check: the stage 1 test set (65 images) and the scored ("Private") part
of the stage 2 test set (106 images), whose annotations are run-length encoded in
``stage1_solution.csv`` / ``stage2_solution_final.csv``. StarDist's model was trained on
a subset of the stage 1 *training* set, which is not used here.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import imageio.v3 as iio
import numpy as np
import tifffile
from skimage import measure


@dataclass
class AnnotatedImage:
    name: str
    image: np.ndarray  # raw 2D plane
    labels: np.ndarray  # int32 ground truth
    split: str
    dataset: str


def decode_colour_mask(mask: np.ndarray) -> np.ndarray:
    """Turn a map-coloured mask (one colour per nucleus, touching nuclei differ) into
    an int32 label image: label each colour's connected components separately."""
    channel = mask[..., 0] if mask.ndim == 3 else mask
    labels = np.zeros(channel.shape, np.int32)
    offset = 0
    for value in np.unique(channel):
        if value == 0:
            continue
        comp = measure.label(channel == value, connectivity=1)
        labels[comp > 0] = comp[comp > 0] + offset
        offset += int(comp.max())
    return labels


def bbbc039_split(root: Path) -> dict[str, str]:
    """Map image stem -> 'training' | 'validation' | 'test' (official split)."""
    out = {}
    for split in ("training", "validation", "test"):
        for line in (root / "metadata" / f"{split}.txt").read_text().split():
            out[Path(line).stem] = split
    return out


def load_bbbc039(root: str | Path, split: str | None = None) -> Iterator[AnnotatedImage]:
    root = Path(root)
    splits = bbbc039_split(root)
    for stem in sorted(splits):
        if split is not None and splits[stem] != split:
            continue
        image = tifffile.imread(root / "images" / f"{stem}.tif")
        labels = decode_colour_mask(iio.imread(root / "masks" / f"{stem}.png"))
        yield AnnotatedImage(stem, image, labels, splits[stem], "BBBC039")


def rle_decode(rle: str, height: int, width: int) -> np.ndarray:
    """Decode one Data Science Bowl run-length mask. Runs are ``start length`` pairs with
    1-based starts counted down columns first (column-major / Fortran order)."""
    flat = np.zeros(height * width, bool)
    nums = np.asarray(rle.split(), dtype=np.int64)
    for start, length in zip(nums[0::2] - 1, nums[1::2], strict=True):
        flat[start:start + length] = True
    return flat.reshape((height, width), order="F")


def to_gray(rgb: np.ndarray) -> np.ndarray:
    """Single plane from a PNG that may be gray, RGB or RGBA (alpha dropped)."""
    if rgb.ndim == 2:
        return rgb
    rgb = rgb[..., :3]
    if np.array_equal(rgb[..., 0], rgb[..., 1]) and np.array_equal(rgb[..., 0], rgb[..., 2]):
        return rgb[..., 0]
    return np.round(rgb.astype(np.float64) @ [0.2126, 0.7152, 0.0722]).astype(rgb.dtype)


def is_fluorescence(rgb: np.ndarray, labels: np.ndarray) -> bool:
    """Crude modality test for DSB images: grey (channels equal within 2 levels) and
    nuclei brighter than the background. Brightfield and stained-tissue images fail
    one or both. Uses the annotation only to decide which side is foreground."""
    if rgb.ndim == 3:
        c = rgb[..., :3].astype(np.int16)
        if np.abs(c[..., 0] - c[..., 1]).max() > 2 or np.abs(c[..., 0] - c[..., 2]).max() > 2:
            return False
    gray = to_gray(rgb).astype(np.float64)
    fg = labels > 0
    return bool(fg.any() and (~fg).any() and gray[fg].mean() > gray[~fg].mean())


def load_bbbc038(root: str | Path, part: str = "stage1_test",
                 fluorescence_only: bool = True) -> Iterator[AnnotatedImage]:
    """Annotated BBBC038 test images. ``part`` is 'stage1_test' or 'stage2' (the 106
    scored images of stage 2; 'Ignored' rows have no real annotation)."""
    root = Path(root)
    csv_name, folder = {"stage1_test": ("stage1_solution.csv", "stage1_test"),
                        "stage2": ("stage2_solution_final.csv", "stage2_test_final")}[part]
    masks: dict[str, list[str]] = defaultdict(list)
    shapes: dict[str, tuple[int, int]] = {}
    with open(root / "raw" / csv_name, newline="") as f:
        for row in csv.DictReader(f):
            if row.get("Usage") == "Ignored":
                continue
            masks[row["ImageId"]].append(row["EncodedPixels"])
            shapes[row["ImageId"]] = (int(row["Height"]), int(row["Width"]))
    for image_id in sorted(masks):
        h, w = shapes[image_id]
        labels = np.zeros((h, w), np.int32)
        for k, rle in enumerate(masks[image_id], start=1):
            labels[rle_decode(rle, h, w)] = k  # DSB masks do not overlap
        rgb = iio.imread(root / folder / image_id / "images" / f"{image_id}.png")
        if rgb.shape[:2] != (h, w):
            raise ValueError(f"{image_id}: image {rgb.shape} vs annotation {(h, w)}")
        if fluorescence_only and not is_fluorescence(rgb, labels):
            continue
        yield AnnotatedImage(image_id, to_gray(rgb), labels, part, "BBBC038")

