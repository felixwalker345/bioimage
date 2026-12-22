"""Benchmarking a segmentation method against annotated images.

Every number reported here compares a method's label image with expert annotations,
object by object. Two levels are kept apart:

* per image: how well one field of view was segmented (so bad images are visible);
* pooled: true/false positives and negatives summed over all objects of all images
  before the ratios are taken, so that crowded images weigh more than sparse ones.

Metric definitions are in SCIENTIFIC_METHODS.md and evaluate.py.
"""

from __future__ import annotations

import time
from collections.abc import Iterable
from dataclasses import dataclass, field

import numpy as np
from pydantic import BaseModel

from .datasets import AnnotatedImage
from .evaluate import DSB_THRESHOLDS, iou_matrix, split_merge_counts
from .methods import get_method


@dataclass
class ImageResult:
    name: str
    n_true: int
    n_pred: int
    tp: dict[float, int]  # IoU threshold -> true positives
    matched_ious: list[float]  # IoU of each match at threshold 0.5
    splits: int
    merges: int
    seconds: float = 0.0  # wall-clock time of the method on this image

    def counts(self, t: float = 0.5) -> tuple[int, int, int]:
        tp = self.tp[t]
        return tp, self.n_pred - tp, self.n_true - tp

    def row(self) -> dict:
        tp, fp, fn = self.counts(0.5)
        aps = [self.tp[t] / (self.n_true + self.n_pred - self.tp[t])
               if self.n_true + self.n_pred else 1.0 for t in DSB_THRESHOLDS]
        return {
            "image": self.name,
            "n_true": self.n_true,
            "n_pred": self.n_pred,
            "count_error": self.n_pred - self.n_true,
            "tp": tp, "fp": fp, "fn": fn,
            "precision": tp / self.n_pred if self.n_pred else float(self.n_true == 0),
            "recall": tp / self.n_true if self.n_true else float(self.n_pred == 0),
            "f1": 2 * tp / (self.n_true + self.n_pred) if self.n_true + self.n_pred else 1.0,
            "ap": float(np.mean(aps)),
            "mean_iou": float(np.mean(self.matched_ious)) if self.matched_ious else float("nan"),
            "mean_dice": (float(np.mean([2 * i / (1 + i) for i in self.matched_ious]))
                          if self.matched_ious else float("nan")),
            "splits": self.splits,
            "merges": self.merges,
            "seconds": round(self.seconds, 3),
        }


def score_image(name: str, pred: np.ndarray, truth: np.ndarray) -> ImageResult:
    """Score one prediction at all DSB IoU thresholds from a single IoU matrix."""
    iou = iou_matrix(pred, truth)
    true_present = np.bincount(truth.ravel(), minlength=iou.shape[0] + 1)[1:] > 0
    pred_present = np.bincount(pred.ravel(), minlength=iou.shape[1] + 1)[1:] > 0
    iou = iou[true_present][:, pred_present]
    splits, merges = split_merge_counts(pred, truth)
    return ImageResult(
        name=name,
        n_true=iou.shape[0],
        n_pred=iou.shape[1],
        tp={t: int((iou > t).sum()) for t in DSB_THRESHOLDS},
        matched_ious=iou[iou > 0.5].tolist(),
        splits=splits,
        merges=merges,
    )


@dataclass
class BenchmarkResult:
    method: str
    params: dict
    dataset: str
    split: str
    images: list[ImageResult] = field(default_factory=list)

    def subset(self, names) -> BenchmarkResult:
        """The same result restricted to the named images (no re-running)."""
        keep = set(names)
        return BenchmarkResult(self.method, self.params, self.dataset, self.split,
                               [r for r in self.images if r.name in keep])

    def per_image(self) -> list[dict]:
        return [r.row() for r in self.images]

    def pooled(self) -> dict:
        """Object counts summed over all images, then turned into ratios."""
        n_true = sum(r.n_true for r in self.images)
        n_pred = sum(r.n_pred for r in self.images)
        tp = {t: sum(r.tp[t] for r in self.images) for t in DSB_THRESHOLDS}
        ap_t = {t: tp[t] / (n_true + n_pred - tp[t]) for t in DSB_THRESHOLDS}
        ious = [i for r in self.images for i in r.matched_ious]
        rows = self.per_image()
        return {
            "n_images": len(self.images),
            "n_true": n_true,
            "n_pred": n_pred,
            "precision": tp[0.5] / n_pred if n_pred else 0.0,
            "recall": tp[0.5] / n_true if n_true else 0.0,
            "f1": 2 * tp[0.5] / (n_true + n_pred) if n_true + n_pred else 0.0,
            "ap": float(np.mean(list(ap_t.values()))),
            "ap_by_threshold": {str(t): round(v, 4) for t, v in ap_t.items()},
            "mean_iou": float(np.mean(ious)) if ious else 0.0,
            "mean_dice": float(np.mean([2 * i / (1 + i) for i in ious])) if ious else 0.0,
            "splits": sum(r.splits for r in self.images),
            "merges": sum(r.merges for r in self.images),
            "mean_abs_count_error": float(np.mean([abs(r["count_error"]) for r in rows])),
            "mean_rel_count_error": float(np.mean(
                [r["count_error"] / r["n_true"] for r in rows if r["n_true"]])),
            "median_image_f1": float(np.median([r["f1"] for r in rows])),
            "worst_image_f1": float(min(r["f1"] for r in rows)),
            "mean_seconds_per_image": float(np.mean([r.seconds for r in self.images])),
        }


def run_benchmark(images: Iterable[AnnotatedImage], method: str = "classical-watershed",
                  params: BaseModel | dict | None = None,
                  transform=None) -> BenchmarkResult:
    """Run ``method`` on each image and score it against the annotation.

    ``transform`` optionally degrades the raw image first (for stress tests); it never
    touches the annotation.
    """
    m = get_method(method)
    p = params if isinstance(params, BaseModel) else m.Params.model_validate(params or {})
    images = list(images)
    result = BenchmarkResult(method, p.model_dump(), images[0].dataset if images else "",
                             images[0].split if images else "")
    for item in images:
        plane = item.image if transform is None else transform(item.image)
        t0 = time.perf_counter()
        pred = m.run(plane, p).labels
        scored = score_image(item.name, pred, item.labels)
        scored.seconds = time.perf_counter() - t0
        result.images.append(scored)
    return result
