"""Comparing results with ground truth.

Phase 2 provides detection scoring only. Object-level segmentation metrics (IoU matching,
F1, average precision) are added in Phase 5.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np


@dataclass
class DetectionScore:
    """Seed-based detection counts against a ground-truth label image.

    * ``hit``: true nuclei containing exactly one seed (correct detections)
    * ``missed``: true nuclei containing no seed (false negatives)
    * ``split``: true nuclei containing two or more seeds (over-detection)
    * ``background_seeds``: seeds on background pixels (false positives)
    """

    n_true: int
    n_seeds: int
    hit: int
    missed: int
    split: int
    extra_seeds_in_split: int
    background_seeds: int

    @property
    def precision(self) -> float:
        # Correct seeds / all seeds. A split nucleus contributes one correct seed.
        return (self.hit + self.split) / self.n_seeds if self.n_seeds else 0.0

    @property
    def recall(self) -> float:
        return (self.hit + self.split) / self.n_true if self.n_true else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0

    def to_dict(self) -> dict:
        return {**asdict(self), "precision": self.precision, "recall": self.recall, "f1": self.f1}


def score_detection(seeds: np.ndarray, truth: np.ndarray) -> DetectionScore:
    seeds = np.asarray(seeds, int).reshape(-1, 2)
    true_ids = np.unique(truth)
    true_ids = true_ids[true_ids > 0]
    hit_labels = truth[seeds[:, 0], seeds[:, 1]] if len(seeds) else np.array([], int)
    counts = np.bincount(hit_labels, minlength=int(truth.max()) + 1)
    per_true = counts[true_ids]
    return DetectionScore(
        n_true=len(true_ids),
        n_seeds=len(seeds),
        hit=int((per_true == 1).sum()),
        missed=int((per_true == 0).sum()),
        split=int((per_true >= 2).sum()),
        extra_seeds_in_split=int((per_true[per_true >= 2] - 1).sum()),
        background_seeds=int(counts[0]),
    )
