"""Loading annotated benchmark datasets.

BBBC039 (Caicedo et al. 2019, Cytometry A 95:952; Ljosa et al. 2012, Nat Methods 9:637;
licence CC0): 200 fields of U2OS cells, Hoechst stain, 16-bit TIFF (12-bit data),
520 × 696 px, with expert nucleus annotations and an official training / validation /
test split. Real data, not synthetic.

Mask encoding (verified on the files): RGBA PNG; channel 0 holds values 0-3, where 0 is
background and 1-3 are colours of a map colouring in which touching nuclei never share
a colour. A nucleus is therefore a connected component of one colour.
"""

from __future__ import annotations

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
