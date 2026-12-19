# Validation

_Status: Phase 6 done (2026-12-19). Classical watershed, StarDist and Cellpose-SAM benchmarked on BBBC039 (real data). Generalisation to other datasets (e.g. BBBC038 fluorescence subset) is not yet measured._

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

## Results: deep learning vs classical (Phase 6)
**Methods.** Classical watershed with the training-tuned parameters; StarDist `2D_versatile_fluo` and Cellpose-SAM `cpsam_v2` with their published weights and default thresholds (no training or tuning on BBBC039). Same images, same scoring code. CPU only (4 cores, no GPU).

**Contamination check.** StarDist was trained on a subset of DSB 2018, and Cellpose-SAM's training data include a nuclei set built partly from DSB. Every BBBC039 image was compared with every DSB 2018 image (stage 1 train/test, stage 2) after shrinking to 64 × 86 px and normalising: 43 of 200 BBBC039 images have an identical DSB image (correlation 1.0; the highest otherwise was 0.93), including 9 of the 50 test images (`validation/results/bbbc039_in_dsb2018.json`). **Headline numbers use the 41 test images that are in no DSB set.** Cellpose-SAM's full training data could not be checked image by image.

**Test split, 41 images not in DSB (4,708 nuclei):**
| Method | Precision | Recall | F1 | AP 0.5:0.95 | Mean IoU | Mean Dice | Splits | Merges | Mean abs. count error | Seconds / image (CPU) |
|---|---|---|---|---|---|---|---|---|---|---|
| Classical (tuned) | 0.947 | 0.850 | 0.896 | 0.633 | 0.894 | 0.941 | 62 | 182 | 11.8 | 0.09 |
| StarDist | **0.992** | 0.912 | 0.950 | 0.753 | 0.912 | 0.953 | **6** | **80** | 9.2 | 0.28 |
| Cellpose-SAM | 0.978 | **0.935** | **0.956** | **0.792** | **0.928** | **0.961** | 21 | 85 | **5.3** | 14.9 |

Validation split (41 images not in DSB) gives the same ranking: F1 0.883 / 0.955 / 0.964, AP 0.619 / 0.757 / 0.803. All 50 test images: F1 0.898 / 0.951 / 0.958 (contamination made little difference here).

**Paired comparison** (per image, 41 clean test images; 95 % interval from 5,000 bootstrap resamples of images, `paired_comparison_test_not_in_dsb.json`):
| Comparison | Difference in pooled F1 | 95 % interval | Images where the first is better |
|---|---|---|---|
| StarDist − classical | +0.054 | +0.045 to +0.064 | 40 of 41 (1 tie) |
| Cellpose-SAM − classical | +0.060 | +0.050 to +0.072 | 40 of 41 (1 tie) |
| Cellpose-SAM − StarDist | +0.006 | +0.003 to +0.010 | 30 of 41 (1 tie) |

On the hardest test image (`IXMtest_A12_s7`, small packed nuclei) F1 is 0.23 classical, 0.58 StarDist, 0.69 Cellpose-SAM.

**Measurement agreement** (matched nuclei, 41 clean test images; ratio predicted / annotated):
| Method | Matched | Area: median (middle 50 %) | Area within ±10 % | Integrated intensity: median | Within ±10 % |
|---|---|---|---|---|---|
| Classical | 4,002 | 0.958 (0.897–1.013) | 67 % | 0.974 | 81 % |
| StarDist | 4,295 | 1.040 (1.003–1.079) | 79 % | 1.023 | 92 % |
| Cellpose-SAM | 4,402 | 1.009 (0.974–1.042) | 86 % | 1.006 | 94 % |

The classical method draws outlines ~4 % too small and StarDist ~4 % too large (its 32-ray polygons slightly overshoot). Cellpose-SAM is nearly unbiased (+1 %) and the most consistent: 86 % of its areas are within 10 % of the expert's.

**Robustness** (validation, 41 clean images; same degradations as in Phase 5):
| Condition | Classical F1 | StarDist F1 | Cellpose-SAM F1 |
|---|---|---|---|
| original | 0.883 | 0.955 | 0.964 |
| gaussian noise sd=10 | 0.874 | 0.955 | not run |
| gaussian noise sd=25 | 0.855 | 0.955 | not run |
| gaussian noise sd=50 | 0.834 | 0.953 | 0.964 |
| signal x0.5 + noise sd=10 | 0.862 | 0.955 | not run |
| signal x0.25 + noise sd=10 | 0.842 | 0.955 | 0.965 |
| blur sigma=1.5 | 0.879 | 0.953 | not run |
| blur sigma=3.0 | 0.853 | 0.945 | 0.958 |
| illumination ramp 2.0x median | 0.851 (with background subtraction: 0.842) | 0.953 | not run |
| illumination ramp 5.0x median | 0.557 (with background subtraction: 0.887) | 0.886 | 0.963 |

Cellpose-SAM was run on five conditions only (~10 min each on this CPU); "not run" cells were skipped, not failed. Raw values: `validation/results/stress_validation_*_not_in_dsb.csv`.

**Interpretation.**
- Both pretrained networks are clearly and consistently better than the classical method on this dataset: about half the missed nuclei, far fewer merges, and tighter outlines (AP +0.12 to +0.16). The gain is not an artefact of training-data overlap.
- Cellpose-SAM is slightly better than StarDist (F1 +0.006, AP +0.04), mainly by finding more nuclei, but is ~50 times slower on this CPU and its weights are non-commercial.
- StarDist is nearly insensitive to added noise and weak signal, because it normalises each image by percentiles and has learned what nuclei look like at many noise levels. The classical method's single threshold is not.
- Strong uneven illumination still hurts StarDist (F1 0.955 → 0.886); the classical method with background subtraction reaches the same level (0.887). Cellpose-SAM is unaffected by every degradation tested (F1 0.958–0.965), so for poor-quality images it is the safest choice.
- Nothing here shows how any of the three methods performs on other cell types or microscopes.

**Decision (D6, Felix, 2026-12-19):** StarDist is the default method in the app; the classical method stays for teaching and transparency, and Cellpose-SAM is available when the extra accuracy is worth ~15 s per image. *Superseded by D7 after the BBBC038 check below.*

## Generalisation: BBBC038 (second dataset, 2026-12-19)
**Question:** do the BBBC039 results hold on images from other labs, cell types, stains and magnifications?

**Data (real, expert/crowd annotations, CC0):** BBBC038 = 2018 Data Science Bowl. Used: the stage 1 test set (annotations in `stage1_solution.csv`) and the 106 scored ("Private") stage 2 test images (`stage2_solution_final.csv`; "Ignored" rows have no real annotation). Kept only fluorescence-like images: grey (channels equal) with nuclei brighter than background (`datasets.is_fluorescence`). Result: **53 + 84 = 137 images, 4,897 nuclei**, 8-bit, 256×256 to 1024×1024, median nucleus diameter 8.5–211 px per image (BBBC039: median 28.5 px). RLE decoding was checked visually against the images.

**Contamination:** StarDist `2D_versatile_fluo` was trained on a subset of the DSB stage 1 *training* set, which is not used here. Cellpose-SAM's training list includes "Cellpose Nuclei", which contains Data Science Bowl images; whether these test images are in it is not documented (Pachitariu et al. 2025 list datasets, not splits), so **Cellpose-SAM's scores may be optimistic**. No test image matched a BBBC039 image at the offsets checked (correlation < 0.31). The classical method's tuned parameters came from BBBC039 training images only.

**Protocol:** settings frozen from BBBC039 (classical app defaults and BBBC039-tuned; StarDist and Cellpose-SAM defaults); same matching (IoU > 0.5) and pooling as above. `scripts/run_benchmark.py generalise --method <m> --name <n>`; results `validation/results/bbbc038_*`.

| Method | F1 stage 1 test | F1 stage 2 | **F1 all 137** | Merges | Splits | s / image | (BBBC039 clean test F1) |
|---|---|---|---|---|---|---|---|
| Classical, app defaults | 0.572 | 0.784 | **0.659** | 361 | 173 | 0.05 | 0.891 |
| Classical, BBBC039-tuned | 0.551 | 0.794 | **0.650** | 411 | 116 | 0.05 | 0.896 |
| StarDist | 0.835 | 0.858 | **0.844** | 121 | 127 | 0.15 | 0.950 |
| Cellpose-SAM | 0.859 | 0.945 | **0.891** | 91 | 75 | 9.4 | 0.956 |

Paired bootstrap over images (2,000 resamples, pooled F1 difference, 95 % interval): StarDist − classical +0.186 [+0.135, +0.232], StarDist higher on 89/137 images; Cellpose-SAM − StarDist +0.047 [+0.028, +0.070], higher on 80/137; Cellpose-SAM − classical +0.233 [+0.187, +0.275].

**By nucleus size** (median annotated nucleus area per image, as an equivalent diameter):

| Median diameter | Images | Nuclei | Classical | StarDist | Cellpose-SAM |
|---|---|---|---|---|---|
| < 15 px | 27 | 1,011 | 0.668 | 0.864 | 0.880 |
| 15–25 px | 30 | 2,426 | 0.576 | 0.826 | 0.859 |
| 25–40 px (BBBC039-like) | 30 | 756 | 0.761 | 0.923 | 0.936 |
| ≥ 40 px | 50 | 704 | 0.770 | 0.798 | 0.966 |

![F1 by nucleus size on BBBC038](docs/figures/bbbc038_f1_by_nucleus_size.png)

Per-image F1 (faint points) and pooled F1 (bars) by nucleus-size group. Classical uses the app defaults.

**StarDist and scale.** Resizing each image so nuclei are ~28 px across (`predict_instances(scale=…)`) using the *annotated* size raised StarDist on the ≥ 40 px group from 0.798 to 0.911 and left the others about unchanged (all 137: 0.844 → 0.849; `validation/results/bbbc038_stardist_rescale_oracle.json`, `scripts/experiment_stardist_rescale.py`). A practical version that estimated the size from a first StarDist pass and re-ran when it exceeded 40 px did **not** help (≥ 40 px: 0.779; BBBC039 unchanged at 0.950; `stardist_rescale_auto.json`). So a user-entered expected nucleus diameter could help StarDist; automatic estimation needs more work.

**Conclusions**
- All methods are worse on BBBC038 than on BBBC039. **A benchmark on one dataset overstates accuracy on new images**; the BBBC039 numbers should not be quoted as general performance.
- The ranking holds: Cellpose-SAM ≥ StarDist ≫ classical. The gap between the two networks widens (0.006 → 0.047), mostly on images of large nuclei, where StarDist's fixed scale hurts and Cellpose-SAM (trained to be size-invariant) does not. Contamination may flatter Cellpose-SAM.
- The classical method's failure is dominated by merges in crowded images of small nuclei; tuning on BBBC039 did not transfer (0.659 → 0.650).
**Decision (D7, Felix, 2026-12-19):** Cellpose-SAM becomes the app's default method (StarDist, then classical, if it is not installed), accepting its speed (~10–15 s per image on CPU) and non-commercial weights.

- Stage 1 test scores are lower for every method and AP is low (0.19–0.41) even when F1 is reasonable, consistent with coarser annotations in that set; this was not investigated further.

## Cell-cycle staging from DNA content (Phase 8, 2026-12-19)

**Question:** do the G1 / S / G2/M fractions estimated from integrated Hoechst intensity agree with the truth (synthetic data) and with the fractions from expert outlines (real data)? There is **no ground-truth cell-cycle phase** for BBBC039 (no EdU or phospho-H3 channel), so on real images we can only check (a) that the histogram behaves as DNA content should and (b) that segmentation does not change the answer.

### Synthetic populations (known fractions)
Three populations (cycling 55/25/20 %, S-rich, G2-arrested), G1 CV 5, 8 and 12 %, n = 100, 300 and 2000, repeated. Mean bias in the S fraction (estimated − true), from `validation/results/cellcycle/synthetic_*.csv`:

| Population | CV | Gates (± 2 SD) | Mixture model |
|---|---|---|---|
| cycling | 0.05 / 0.08 / 0.12 | −0.075 / −0.117 / −0.151 | +0.003 / −0.001 / −0.011 |
| S-rich | 0.05 / 0.08 / 0.12 | −0.153 / −0.230 / −0.325 | +0.001 / −0.009 / −0.006 |
| G2 arrest | 0.05 / 0.08 / 0.12 | −0.034 / −0.024 / +0.008 | +0.003 / 0.000 / +0.014 |

The model removes the systematic under-count of S that gates have. Its random error (SD of the S fraction across repeats) is 0.02–0.12, larger at small n and wide peaks, so **fractions from a few hundred nuclei are uncertain by several percentage points**. Per-nucleus phase calls agree with the truth for 71–94 % of nuclei (lower when peaks are wide). These tests show the code recovers what was put in; they say nothing about real cells.

### Real nuclei: BBBC039 (U2OS, Hoechst)
All BBBC039 images with annotations (197), interior and unflagged nuclei, each image normalised by its own G1 peak (exposures differ by up to 16× between images): 18 005 nuclei, fitted G2/G1 ratio **2.02**, G1 CV 0.105, G1 0.573, S 0.241, G2/M 0.143, sub-G1 0.031, > 4N 0.013, no warnings (notebook 06). The ratio of about 2 was not imposed by the method; it supports the use of integrated intensity as DNA content here.

**Does the segmentation method change the answer?** Same 50 test images for every source (`scripts/compare_cellcycle_sources.py`, `validation/results/cellcycle/bbbc039_test_*.csv`):

| Nuclei from | Used | G2/G1 | G1 CV | sub-G1 | G1 | S | G2/M | > 4N | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| Annotation | 4 405 | 2.014 | 0.112 | 0.030 | 0.587 | 0.228 | 0.140 | 0.015 | none |
| Classical | 4 451 | 2.087 | 0.157 | 0.045 | 0.565 | 0.176 | 0.190 | 0.024 | wide G1 peak |
| StarDist | 4 369 | 2.016 | 0.101 | 0.021 | 0.576 | 0.262 | 0.127 | 0.015 | none |
| Cellpose-SAM | 4 388 | 2.023 | 0.100 | 0.022 | 0.582 | 0.248 | 0.131 | 0.017 | none |

Per-image phase fractions compared with those from annotations (50 images; mean absolute difference, Pearson r):

| Method | G1 | S | G2/M |
|---|---|---|---|
| Classical | 0.055, r 0.86 | 0.056, r 0.80 | 0.054, r 0.73 |
| StarDist | 0.027, r 0.96 | 0.036, r 0.85 | 0.019, r 0.94 |
| Cellpose-SAM | 0.016, r 0.99 | 0.021, r 0.97 | 0.011, r 0.97 |

Cellpose-SAM (the default) reproduces the annotation-based fractions most closely. The classical method shifts cells from S into G2/M (merged nuclei add up to 4N) and widens the G1 peak, which triggers the app's warning. StarDist slightly over-counts S, consistent with its outlines being ~4 % larger (more background included).

### Not established
- Whether the fractions are *biologically* right: that needs a direct phase marker (EdU, phospho-histone H3) on the same cells.
- Other cell lines, stains (DAPI, propidium iodide), magnifications and uneven illumination.
- Small samples: a single image here has ~90 usable nuclei, below the 200 at which the app stops warning.

## Local background for intensity (Phase 8, 2026-12-19)

**Change:** each nucleus's background is now the median of a ring 2–8 px outside it (pixels within 2 px of any nucleus excluded; global median if fewer than 20 ring pixels). `intensity_integrated_localbg` replaces `intensity_integrated_bgsub` as the DNA-content measure for cell-cycle staging. Script: `scripts/experiment_local_background.py`; results in `validation/results/cellcycle/local_background_ramp.csv` and `background_unevenness_bbbc039.csv`.

**Test:** BBBC039, all annotated images (197), expert outlines, pooled and per-image normalised as in the cell-cycle section. Conditions: original images, and an additive illumination ramp rising from 0 to 2× or 5× the image median across the width (the Phase 5 stress test).

| Ramp | Background | G2/G1 | G1 CV | G1 | S | G2/M | Same phase call as original | Warnings |
|---|---|---|---|---|---|---|---|---|
| none | global | 2.020 | 0.105 | 0.573 | 0.241 | 0.143 | — | none |
| none | local | 2.038 | 0.101 | 0.565 | 0.253 | 0.139 | — | none |
| 2× | global | 2.500 | 0.249 | 0.448 | 0.505 | 0.034 | 61 % | no G2 peak, ratio, wide G1 |
| 2× | local | 2.032 | 0.102 | 0.566 | 0.251 | 0.141 | 99 % | none |
| 5× | global | 2.456 | 0.400 | 0.540 | 0.000 | 0.453 | 55 % | no G2 peak, ratio, wide G1 |
| 5× | local | 2.038 | 0.105 | 0.568 | 0.249 | 0.141 | 98 % | none |

On the original images the local background changes little (G1 CV 0.105 → 0.101; 97 % of nuclei get the same phase call either way), because BBBC039's background is nearly flat. Under uneven illumination the global background makes staging fail (and the app's warnings fire); the local background keeps the result essentially unchanged.

**Unevenness score** (`background_unevenness` in the summary): (95th − 5th percentile of the nuclei's local backgrounds) / median nuclear signal above local background. On the 197 original images: median 0.065, 99th percentile 0.146. The app warns above 0.25: 1 of 197 original images, 195 of 197 with the 2× ramp, 197 of 197 with the 5× ramp. The one original image above 0.25 has a flat background (column medians 171–189); its score is raised by bright objects that the annotation does not include and that fall inside some rings. **Limitation:** an unsegmented bright object next to a nucleus inflates that nucleus's local background (and so lowers its DNA content); the median only resists this while the object covers less than half of the ring.

## Do QC flags point at real errors? (Phase 7)
Validation split, 41 images not in DSB. A predicted nucleus counts as an error if no annotated nucleus matches it at IoU > 0.5 (`qc_flags_validation_not_in_dsb.json`).

| Method | Nuclei | Flagged | Error rate, flagged | Error rate, not flagged | Error rate by flag |
|---|---|---|---|---|---|
| Classical (tuned) | 4,242 | 18 % | 16.3 % | 4.0 % | irregular 64 % (n=100), large 38 % (n=40), small 29 % (n=175), border 6 % (n=633) |
| StarDist | 4,446 | 18 % | 2.5 % | 0.8 % | irregular 17 % (n=18), small 10 % (n=161), large 8 % (n=12), border 1.5 % (n=732) |

Flags enrich for errors about 3–4×, and `irregular` most strongly. Most flags are `border`, which marks incomplete shapes rather than wrong segmentations; it is informative for shape statistics, not for finding errors. Reviewing the ~2–4 % of nuclei flagged small, large or irregular is a cheap way to catch many of the classical method's mistakes.

### Not yet established
- Performance on other fluorescence images: now measured on BBBC038 (137 images; see above). Still untested: 16-bit images from other labs, very dense tissue sections, images with no annotations of our own.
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
