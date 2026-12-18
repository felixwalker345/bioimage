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


# --------------------------------------------------------------------- segmentation


def iou_matrix(pred: np.ndarray, truth: np.ndarray) -> np.ndarray:
    """IoU between every truth object (rows, 1..T) and predicted object (cols, 1..P).

    Computed from the pixel-overlap contingency table, so it is exact and fast.
    """
    t_max, p_max = int(truth.max()), int(pred.max())
    pairs = truth.ravel().astype(np.int64) * (p_max + 1) + pred.ravel()
    overlap = np.bincount(pairs, minlength=(t_max + 1) * (p_max + 1)).reshape(t_max + 1, p_max + 1)
    area_t = overlap.sum(axis=1, keepdims=True)
    area_p = overlap.sum(axis=0, keepdims=True)
    union = area_t + area_p - overlap
    with np.errstate(invalid="ignore", divide="ignore"):
        iou = np.where(union > 0, overlap / union, 0.0)
    return iou[1:, 1:]


@dataclass
class SegmentationScore:
    """Object-level scores at one IoU threshold.

    For thresholds >= 0.5 each object can match at most one other, because two objects
    cannot both overlap more than half of a third. Matches are therefore unique.
    """

    iou_threshold: float
    n_true: int
    n_pred: int
    tp: int
    fp: int
    fn: int
    mean_matched_iou: float
    splits: int  # true objects overlapped (IoU >= 0.1) by 2+ predictions
    merges: int  # predictions overlapping (IoU >= 0.1) 2+ true objects

    @property
    def precision(self) -> float:
        return self.tp / self.n_pred if self.n_pred else 0.0

    @property
    def recall(self) -> float:
        return self.tp / self.n_true if self.n_true else 0.0

    @property
    def f1(self) -> float:
        return 2 * self.tp / (self.n_true + self.n_pred) if self.n_true + self.n_pred else 0.0

    @property
    def dsb_ap(self) -> float:
        """Data Science Bowl 2018 'average precision' at this threshold: TP/(TP+FP+FN)."""
        d = self.tp + self.fp + self.fn
        return self.tp / d if d else 0.0

    def to_dict(self) -> dict:
        return {**asdict(self), "precision": self.precision, "recall": self.recall,
                "f1": self.f1, "dsb_ap": self.dsb_ap}


def score_segmentation(pred: np.ndarray, truth: np.ndarray,
                       iou_threshold: float = 0.5) -> SegmentationScore:
    if iou_threshold < 0.5:
        raise ValueError("IoU threshold must be >= 0.5 for unique matching.")
    iou = iou_matrix(pred, truth)
    true_present = np.bincount(truth.ravel(), minlength=iou.shape[0] + 1)[1:] > 0
    pred_present = np.bincount(pred.ravel(), minlength=iou.shape[1] + 1)[1:] > 0
    iou = iou[true_present][:, pred_present]
    matched = iou > iou_threshold
    tp = int(matched.sum())
    n_true, n_pred = iou.shape
    overl = iou >= 0.1
    return SegmentationScore(
        iou_threshold=iou_threshold,
        n_true=n_true,
        n_pred=n_pred,
        tp=tp,
        fp=n_pred - tp,
        fn=n_true - tp,
        mean_matched_iou=float(iou[matched].mean()) if tp else 0.0,
        splits=int((overl.sum(axis=1) >= 2).sum()),
        merges=int((overl.sum(axis=0) >= 2).sum()),
    )


DSB_THRESHOLDS = tuple(round(0.5 + 0.05 * i, 2) for i in range(10))  # 0.50 ... 0.95


def average_precision(pred: np.ndarray, truth: np.ndarray,
                      thresholds=DSB_THRESHOLDS) -> float:
    """Mean DSB-2018 average precision over IoU thresholds 0.50, 0.55, ..., 0.95."""
    return float(np.mean([score_segmentation(pred, truth, t).dsb_ap for t in thresholds]))
