# Validation

_Status: Phase 5 done (2026-12-18). Classical watershed benchmarked on BBBC039 (real data). BBBC038/DSB generalisation and ML comparison are still to do (Phase 6)._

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

## How to reproduce
```
uv run python scripts/download_bbbc039.py          # ~70 MB, checksums verified
uv run python scripts/run_benchmark.py eval --split validation
uv run python scripts/run_benchmark.py tune        # ~14 min on 4 CPUs
uv run python scripts/run_benchmark.py eval --split test --params validation/results/tuned_params.json --name test_tuned
uv run python scripts/run_benchmark.py stress --params validation/results/tuned_params.json
```
Every run writes `validation/results/<name>.json` (pooled metrics, full parameters, library versions) and `<name>_per_image.csv`.

## Results: BBBC039 (real data)
**Data.** 200 fields of U2OS cells, Hoechst stain, 520 × 696 px, 12-bit; 23,617 expert-annotated nuclei. Official split: 100 training / 50 validation / 50 test images. Masks are map-coloured (touching nuclei have different colours), decoded by `datasets.decode_colour_mask` (tested).

**Protocol.** (1) Default parameters, fixed in Phase 2 before the data were seen, were scored. (2) A 192-setting grid (threshold method, seed spacing, seed smoothing, denoising, background correction, minimum area) was searched on the *training* split only, maximising pooled AP. (3) The best setting was frozen, checked on *validation*, then the *test* split was scored once for each of the two frozen settings. No parameter was changed after seeing test results.

**Metrics.** Pooled over all objects of a split. F1, precision, recall at IoU > 0.5; AP = mean over IoU 0.50–0.95 of TP/(TP+FP+FN); mean IoU and Dice of matched pairs; merge = a prediction containing at least half of each of ≥ 2 true nuclei; split = a true nucleus containing at least half of each of ≥ 2 predictions. (An earlier IoU ≥ 0.1 rule was replaced during Phase 5 because it missed large clumps; see below.)

| Split | Parameters | Precision | Recall | F1 | AP | Mean IoU | Splits | Merges | Mean abs. count error / image |
|---|---|---|---|---|---|---|---|---|---|
| training (100 img, 12,001 nuclei) | defaults | 0.911 | 0.853 | 0.881 | 0.609 | 0.892 | 383 | 358 | 9.8 |
| training | tuned | 0.936 | 0.845 | 0.888 | 0.625 | 0.896 | 162 | 457 | 13.1 |
| validation (50 img, 5,896) | defaults | 0.902 | 0.836 | 0.868 | 0.591 | 0.891 | 224 | 144 | 10.8 |
| validation | tuned | 0.934 | 0.832 | 0.880 | 0.613 | 0.895 | 91 | 191 | 14.5 |
| **test (50 img, 5,720)** | defaults | 0.924 | 0.861 | 0.891 | 0.621 | 0.892 | 181 | 169 | 8.1 |
| **test** | **tuned** | **0.948** | **0.853** | **0.898** | **0.637** | **0.895** | 72 | 221 | 11.4 |

Tuned = Otsu, no background correction, Gaussian σ 1, min seed distance 8 px, seed smoothing 2, min area 30 px (`validation/results/tuned_params.json`). The app's defaults are unchanged; the tuned setting is specific to this dataset (U2OS, 20× magnification).

**Reading the numbers.**
- About 9 in 10 nuclei are found and outlined well enough to overlap the annotation by more than half (F1 ≈ 0.89). Matched outlines are good (mean IoU ≈ 0.89, Dice ≈ 0.94).
- AP ≈ 0.62 is much lower than F1 because it also demands IoU up to 0.95; boundary placement, not detection, limits it at strict thresholds.
- Tuning helped only a little (test F1 0.891 → 0.898). Tuning trades splits for merges; it does not remove the underlying error. This suggests the classical method is near its ceiling on this data.
- Counting error is systematically negative (the method under-counts by ~10 per image of ~118), because misses outnumber false detections.

**Where the errors are** (tuned parameters; true nuclei not matched at IoU > 0.5):
| Failure | Validation (992 of 5,896) | Test (839 of 5,720) |
|---|---|---|
| Missed: less than 10 % of it covered by any prediction | 502 | 307 |
| Merged: inside a prediction that also contains another nucleus | 297 | 355 |
| Outline too poor (overlapped, IoU ≤ 0.5) | 152 | 142 |
| Split into pieces | 41 | 35 |

- **Missed nuclei are mostly small or dim.** Half (validation) to three quarters (test) of the missed objects are under 100 px, against ~630 px for a typical nucleus; 140 and 102 of them touch the image border. The `min_area` filter (30 px) removes the smallest by design. The larger missed nuclei are dim: median background-subtracted intensity 303 vs 469 for matched nuclei (validation). One global Otsu threshold cuts them off. Whether the small annotated objects are micronuclei, debris or fragments was not checked by eye.
- **Merges are the biggest single error on the test split.** The worst test image (`IXMtest_A12_s7`, F1 0.23) shows why: its nuclei are unusually small (median 131 px) and tightly packed, so with an 8 px minimum seed distance 11 predictions each swallow several nuclei (54 nuclei in total). Other threshold methods did not help (F1 0.20–0.24), so this is a seeding problem, not a threshold problem: the expected nucleus size is a hidden assumption of the method.
- **A metric flaw found on the way.** The first merge rule (a prediction overlapping ≥ 2 true nuclei with IoU ≥ 0.1) counted only 7 merges in that image, because a large clump has a low IoU with each small nucleus inside it. It was replaced by the containment rule above (tested in `test_clump_of_many_small_nuclei_counts_as_merge`), and all results were recomputed. F1, AP and IoU do not depend on this rule.

### Stress tests (validation split, tuned parameters, synthetic degradations of real images)
The images are real; the degradations are added in software, so these test robustness, not performance on genuinely poor acquisitions.

| Condition | F1 | AP | Mean IoU | Merges |
|---|---|---|---|---|
| Original | 0.880 | 0.613 | 0.895 | 191 |
| Gaussian noise σ = 10 / 25 / 50 (12-bit units) | 0.872 / 0.857 / 0.841 | 0.608 / 0.588 / 0.567 | 0.89 | 188–195 |
| Signal × 0.5 / × 0.25, plus noise σ = 10 | 0.863 / 0.846 | 0.596 / 0.574 | 0.89 | 190 |
| Blur σ = 1.5 / 3 px | 0.875 / 0.847 | 0.579 / 0.508 | 0.878 / 0.851 | 225 / 304 |
| Illumination ramp, 0→2× median, no correction | 0.847 | 0.499 | 0.849 | 213 |
| Illumination ramp, 0→5× median, no correction | **0.544** | 0.237 | 0.814 | 405 |
| Same 5× ramp, opening background subtraction | 0.884 | 0.615 | 0.893 | 174 |

- Noise and weak signal mostly add false detections (precision falls from 0.93 to 0.85); recall barely moves.
- Pure linear contrast scaling has *no* effect, because Otsu's threshold scales with the image. That is why low contrast is modelled as weaker signal over a fixed noise floor.
- Blur merges neighbours (merges 191 → 304) and worsens boundaries.
- Uneven illumination is the most damaging condition, and background subtraction fixes it completely. On evenly lit images, background subtraction costs a little (F1 0.880 → 0.870). So: switch it on when illumination is uneven.

### Not yet established
- Performance on other cell types, magnifications, stains or microscopes (BBBC039 is one cell line, one setup). BBBC038/DSB generalisation is planned for Phase 6.
- Performance on histology (H&E), brightfield, or 3D data: out of scope for v1.
- Whether the small annotated objects that are missed matter biologically.
- Agreement of shape measurements other than area (perimeter, circularity…) with the annotations.

### Do the measurements agree with the annotations? (test split, tuned)
For the 4,881 matched nuclei, the measurement from the predicted outline was divided by the same measurement from the expert outline:

| Measurement | Median ratio (pred / true) | Middle 50 % | Within ±10 % |
|---|---|---|---|
| Area | 0.959 | 0.901–1.014 | 68 % |
| Integrated intensity (raw) | 0.975 | 0.932–1.010 | 81 % |

The method under-estimates area by ~4 % on a typical nucleus: the Otsu threshold cuts off the dim rim that annotators include. Intensity is less affected because the rim is dim. This bias is consistent across images, so comparisons *between* conditions analysed with the same settings are safer than absolute areas.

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
