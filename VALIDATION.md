# Validation

_Status: methodology planned (Phase 0). No results yet; none will be reported until produced by the benchmark runner._

## Datasets
| Dataset | Type | Licence | Role |
|---|---|---|---|
| BBBC039 (U2OS, Hoechst, 200 images, ~23k nuclei) | Real, expert-annotated | CC0 | Primary benchmark, official test split |
| BBBC038 / DSB 2018 stage 1 train, fluorescence subset | Real, annotated (known label errors) | CC0 | Generalisation |
| In-repo synthetic images | Synthetic, exact ground truth | — | Unit tests only; never reported as real performance |

## Metrics
Objects matched one-to-one by IoU. Reported: precision, recall, F1 at IoU 0.5; average precision over IoU 0.5–0.95 (DSB 2018 definition, Caicedo et al. 2019); split and merge counts; mean IoU/Dice of matched pairs; counting error. Pixel accuracy is not used as a headline metric.

## Conditions to test
Low contrast, added noise, touching nuclei, irregular morphology, staining intensity, nucleus size, image quality.

## Results
No real-data results yet.

### Synthetic sanity checks (Phase 2, detection only)
These use `bioimage_engine.synthetic` images with exact ground truth. They test that the code does what it should; they say nothing about performance on real microscopy.

Detection scoring (`evaluate.score_detection`): a true nucleus is *hit* if it contains exactly one seed, *split* if ≥ 2, *missed* if 0; seeds on background are false positives. Precision = (hit + split) / seeds; recall = (hit + split) / true nuclei.

| Scenario (512×640, 60 nuclei, seeds 0–2) | Recall | Splits | Background seeds |
|---|---|---|---|
| Touching allowed, even illumination, defaults | 0.97–1.00 | 0 | 0 |
| ±40 % illumination gradient, no correction | 0.88–0.92 | 0 | 0 |
| Same, opening background subtraction | 0.95–0.97 | 0 | 0 |
| Same, local threshold (offset −50) | 0.97–1.00 | 0 | 0 |


### Synthetic sanity checks (Phase 3, segmentation)
`classical-watershed`, default parameters, 512×640 synthetic images with 60 nuclei (touching allowed), seeds 0–4. Ground truth = ellipses before blurring.

| Metric | Value |
|---|---|
| F1 at IoU > 0.5 | 0.98–1.00 |
| Mean IoU of matched nuclei | 0.93 |
| Matched nuclei with IoU ≥ 0.8 | 93–97 % |
| AP (DSB, IoU 0.5:0.95) | 0.82–0.86 |
| Intensity landscape instead of distance (seeds 0–2) | F1 0.95, AP 0.73 (worse: synthetic overlaps have no dark gap) |

Interpretation: on clean synthetic data, detection-level performance is high, and boundary accuracy is limited mostly by blur (~1 px boundary offset). These numbers are not evidence of performance on real images.
