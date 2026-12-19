"""Your implementations. Replace each `raise NotImplementedError` with working code.

Run `uv run pytest exercises -v` to check them (see exercises/README.md).
"""

from __future__ import annotations

import numpy as np


def otsu_threshold(image: np.ndarray, nbins: int = 256) -> float:
    """Return the Otsu threshold of ``image``.

    Build a histogram with ``nbins`` bins spanning image.min()..image.max(). For every
    possible split between bin k and k+1, compute the weights (fraction of pixels) and
    means of the two classes, and the between-class variance w0 * w1 * (mu0 - mu1)**2.
    Return the bin *centre* of the split that maximises it (the last bin centre of the
    lower class).

    Hint: np.histogram, then np.cumsum of counts and of counts * centres give every
    split at once without a loop.
    """
    raise NotImplementedError


def iou(mask_a: np.ndarray, mask_b: np.ndarray) -> float:
    """Intersection over union of two boolean masks of the same shape.

    Return 0.0 when both masks are empty.
    """
    raise NotImplementedError


def f1_at_iou(pred: np.ndarray, truth: np.ndarray, threshold: float = 0.5) -> float:
    """F1 score of a predicted label image against a true one.

    Label images hold 0 for background and 1..N for objects. A true object and a
    predicted object *match* when their IoU is greater than ``threshold`` (> 0.5 means
    each object can match at most one other, so no assignment problem). Then
    precision = matches / predicted objects, recall = matches / true objects,
    F1 = 2PR / (P + R). Return 0.0 if there are no matches.

    Hint: a loop over true objects, and for each the labels of the predicted objects it
    overlaps (np.unique(pred[truth == t])), is fast enough here.
    """
    raise NotImplementedError


def circularity(area: float, perimeter: float) -> float:
    """4 * pi * area / perimeter**2: 1 for a circle, smaller for anything else.

    (BioImage computes the perimeter with the Crofton formula, which is why its values
    are close to 1 for digital discs; here you only need the formula.)
    """
    raise NotImplementedError


def integrated_intensity_localbg(image: np.ndarray, labels: np.ndarray, label: int,
                                 inner: int = 2, outer: int = 8) -> float:
    """Sum of (pixel - local background) over one nucleus.

    Local background = median of the pixels that are
      * within ``outer`` px of this nucleus (use scipy.ndimage.binary_dilation with
        ``iterations=outer`` on the nucleus mask),
      * more than ``inner`` px away from *every* nucleus (dilate labels > 0 by ``inner``
        and exclude that), and
      * not nearer to another nucleus than to this one. For this exercise you may skip
        the last condition; the test images keep nuclei far apart.

    Hint: the answer is mask.sum() of the raw values minus area * background.
    """
    raise NotImplementedError


def g1_g2_peaks(dna: np.ndarray) -> tuple[float, float]:
    """Positions of the G1 and G2/M peaks in a set of DNA-content values.

    Make a histogram (e.g. 100 bins up to the 99.5th percentile), smooth it a little
    (e.g. a moving average of 5 bins), take the highest bin as G1, and the highest bin
    between 1.6 x and 2.4 x the G1 position as G2/M. Return the two bin centres.

    Think: what goes wrong if most cells are arrested in G2/M? (cellcycle.stage handles
    that case; your version does not have to.)
    """
    raise NotImplementedError
