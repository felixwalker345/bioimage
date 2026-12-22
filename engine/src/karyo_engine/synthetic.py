"""Synthetic nuclei images with exact ground truth.

These images are **synthetic**. They are for testing code and teaching, where knowing the
true answer exactly is useful. Results on them must never be reported as performance on
real microscopy data.

The model is deliberately simple: nuclei are filled ellipses with slightly varying
brightness, blurred by a Gaussian point-spread function, on a background with a smooth
illumination gradient, with Poisson (shot) noise and Gaussian (read) noise added.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import ndimage as ndi
from skimage.draw import ellipse


@dataclass
class SyntheticImage:
    image: np.ndarray  # uint16 intensities
    labels: np.ndarray  # int32 ground truth, 0 = background
    params: dict


def make_nuclei_image(
    shape: tuple[int, int] = (256, 256),
    n_nuclei: int = 25,
    radius_range: tuple[float, float] = (8.0, 14.0),
    max_eccentricity_ratio: float = 1.6,
    allow_touching: bool = True,
    background: float = 200.0,
    gradient: float = 0.3,
    signal: float = 1500.0,
    signal_cv: float = 0.2,
    psf_sigma: float = 1.5,
    read_noise: float = 20.0,
    seed: int = 0,
) -> SyntheticImage:
    """Generate a fluorescence-like nuclei image and its ground-truth label image.

    Ground truth is the set of pixels inside each ellipse *before* blurring. Where
    ellipses overlap, the later nucleus wins, as in a 2D projection with occlusion.
    """
    rng = np.random.default_rng(seed)
    h, w = shape
    labels = np.zeros(shape, np.int32)
    occupied = np.zeros(shape, bool)
    brightness = np.zeros(shape, np.float64)
    placed = 0
    for _ in range(n_nuclei * 50):
        if placed == n_nuclei:
            break
        r_minor = rng.uniform(*radius_range)
        r_major = r_minor * rng.uniform(1.0, max_eccentricity_ratio)
        cy, cx = rng.uniform(r_major, h - r_major), rng.uniform(r_major, w - r_major)
        rr, cc = ellipse(cy, cx, r_major, r_minor, shape=shape,
                         rotation=rng.uniform(0, np.pi))
        if rr.size == 0:
            continue
        overlap = occupied[rr, cc].mean()
        if (not allow_touching and overlap > 0) or overlap > 0.15:
            continue
        placed += 1
        labels[rr, cc] = placed
        occupied[rr, cc] = True
        brightness[rr, cc] = signal * max(0.2, rng.normal(1.0, signal_cv))

    yy, xx = np.mgrid[0:h, 0:w]
    illumination = 1.0 + gradient * (xx / w - 0.5) + 0.5 * gradient * (yy / h - 0.5)
    clean = ndi.gaussian_filter(brightness, psf_sigma) + background
    clean *= illumination
    noisy = rng.poisson(np.clip(clean, 0, None)).astype(np.float64)
    noisy += rng.normal(0.0, read_noise, shape)
    image = np.clip(noisy, 0, 65535).astype(np.uint16)
    params = dict(
        shape=shape, n_nuclei=n_nuclei, radius_range=radius_range,
        max_eccentricity_ratio=max_eccentricity_ratio, allow_touching=allow_touching,
        background=background, gradient=gradient, signal=signal, signal_cv=signal_cv,
        psf_sigma=psf_sigma, read_noise=read_noise, seed=seed, n_placed=placed,
    )
    return SyntheticImage(image, labels, params)
