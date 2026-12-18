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
None yet.
