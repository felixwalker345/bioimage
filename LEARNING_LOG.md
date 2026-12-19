# Learning log

## 2026-12-18 — Phase 0
**Concepts introduced**
- The four analytical stages: detection, segmentation, quantification, interpretation.
- The classical nucleus pipeline (threshold → seeds → marker-controlled watershed) and why touching nuclei are the hard part.
- Object-level evaluation: IoU matching, precision/recall/F1, why pixel accuracy misleads.
- Display data vs analysis data (8-bit rendering vs 16-bit measurement).

**Resources**
- Caicedo et al. 2019, *Nature Methods* 16:1247 (Data Science Bowl 2018).
- scikit-image user guide: segmentation and `regionprops`.
- CellProfiler `IdentifyPrimaryObjects` documentation.

## 2026-12-18 — Phase 1: getting images in correctly
**Concepts introduced**
- **Bit depth.** An 8-bit pixel holds 0–255, a 16-bit pixel 0–65535. Scientific cameras are often 12-bit, stored in 16-bit containers, so the top values are never used. That is why "Full 16-bit" display looks dark.
- **Display vs data.** Screens show 8 bits, so we stretch an intensity window onto 0–255 for viewing only. Measuring on the stretched image would make results depend on a display setting.
- **Percentile contrast.** Using the 0.5th–99.5th percentiles instead of min/max stops a single hot pixel from compressing everything else into darkness.
- **Calibration.** Microns per pixel come from acquisition metadata (OME-XML, ImageJ). A TIFF "resolution" of 72 dpi is a printing convention, not a microscope property; trusting it would give areas off by orders of magnitude.
- **Axes (TCZYX).** Microscopy images are up to 5D: time, channel, z, y, x. Normalising to one order removes a whole class of bugs.
- **Lossy compression.** JPEG changes pixel values to save space; fine for photos, bad for intensity measurement.
- **Synthetic data with ground truth.** Generating images where the right answer is known exactly lets us test code; it does not tell us how well methods work on real cells.

**Try it**
- Open `data/samples/synthetic_nuclei_2ch.ome.tif`, switch between the three contrast modes and note the value range in the metadata panel.
- Read `engine/src/bioimage_engine/io.py`, function `_imagej_calibration`: why is the pixel size `den / num`?

## 2026-12-18 — Phase 2: finding nuclei
**Notebook:** `notebooks/01_thresholding_and_seeds.ipynb` (with 4 exercises; exercise 1 is to vectorise Otsu's method yourself).

**Concepts introduced**
- **Histogram and global thresholding.** Background and nuclei form two intensity populations; a threshold splits them.
- **Otsu's method.** Choose the threshold maximising between-class variance ω₀ω₁(μ₀−μ₁)². Li and triangle optimise other criteria; each assumes something about the histogram.
- **Uneven illumination and background subtraction.** Morphological opening (erosion then dilation) with a disk larger than a nucleus estimates the background; subtracting it is the white top-hat.
- **Convolution-based smoothing.** Gaussian and median filters trade noise for detail.
- **Morphological clean-up.** Opening removes specks and thin bridges; hole filling; minimum-area filtering.
- **Distance transform and local maxima.** Centres of convex objects are furthest from the edge; hilltops become seeds, one per nucleus.
- **Detection metrics.** Hits, misses, splits and false seeds; precision and recall.
- **Provenance.** Every run stores the image hash, every parameter and software versions so it can be reproduced.

**Try it**
- In the app, open the synthetic OME-TIFF, run detection, then switch the image layer to "Distance map" and find the pair of touching nuclei that received a single seed. Lower "Min. seed distance" and run again.

## 2026-12-18 — Phase 3: separating touching nuclei
**Notebook:** `notebooks/02_watershed_and_scoring.ipynb` (exercise 1: write IoU yourself).

**Concepts introduced**
- **Watershed.** Treat an image as a landscape and flood it from markers; boundaries form where floods meet. Markers (our seeds) prevent the over-segmentation of marker-free watershed.
- **Choice of landscape.** Negated distance transform splits at narrow necks (shape); negated intensity splits along dark valleys.
- **Segmentation vs detection.** Detection finds *where*; segmentation decides *which pixels*. Good detection (F1 ≈ 1) can coexist with imperfect boundaries (AP ≈ 0.85).
- **IoU, Dice, matching.** Objects match when IoU > t; precision, recall, F1 at t; the DSB average over t = 0.5–0.95 rewards boundary accuracy.
- **Split and merge errors.** The two characteristic watershed failures.
- **Why small objects score badly at high IoU.** A 1-px boundary offset on a 10-px-radius nucleus costs ~20 % IoU.
- **Software design: a common method interface.** Every method returns a label image, so Cellpose or StarDist can be added later without changing the UI.

**Try it**
- In the app, set Overlay to "Outlines", find a merged pair (one outline round two nuclei), click it, then reduce "Min. seed distance" or try "Split by intensity" and compare.

## 2026-12-18 — Phase 4: turning regions into numbers
**Notebook:** `notebooks/03_measuring_nuclei.ipynb` (exercise 1: compute circularity yourself).

**Concepts introduced**
- **Digital geometry.** Area is a pixel count; perimeter on a pixel grid needs an estimator. The Crofton estimate (integral geometry) is far less biased than counting boundary steps; small objects are unreliable whatever you do.
- **Image moments.** Second central moments define the equivalent ellipse → major/minor axes, eccentricity, orientation.
- **Choosing shape descriptors.** Circularity mixes elongation and irregularity; solidity isolates concavity; eccentricity/aspect ratio isolate elongation.
- **Raw vs processed intensity.** Measure on the original data; denoising and display stretching change values.
- **Integrated intensity and DNA content.** With a stoichiometric dye and linear, unsaturated acquisition, background-subtracted integrated intensity ∝ DNA content (image cytometry, cell-cycle staging).
- **Robust statistics.** Median and IQR alongside mean ± SD for skewed distributions.
- **Border effects and spatial statistics.** Excluding cut-off nuclei from shape statistics; nearest-neighbour distance and the Clark–Evans index (and its edge bias).
- **Units.** Areas scale with the square of the pixel size.

**Try it**
- Run segmentation on the synthetic OME-TIFF, open Charts, plot area against integrated intensity, click the outlier point and look at that nucleus in the viewer. Is it one nucleus or two?

## 2026-12-18 — Phase 5: is it actually right?
**Notebook:** `notebooks/04_validation.ipynb` (exercise: compute AP for one image yourself).

**Concepts introduced**
- **Ground truth and its limits.** Expert annotations are the reference, not the truth; annotators disagree, especially on dim edges and tiny objects.
- **Object matching.** A predicted nucleus counts as correct only if it overlaps one annotated nucleus by IoU > 0.5. Precision, recall and F1 are then counts of objects, not pixels.
- **Strict metrics.** AP averaged over IoU 0.5–0.95 rewards boundary accuracy; F1 at 0.5 rewards finding nuclei. Report both.
- **Pooled vs per-image scores**, and why the worst image matters.
- **Train / validation / test splits.** Parameters are chosen on training data only; the test split is scored once, with parameters frozen. Otherwise the score is optimistic (overfitting by parameter tuning).
- **Error analysis.** Classify failures (missed, merged, split, poor outline) before trying to fix them.
- **Robustness testing.** Degrade real images on purpose (noise, blur, uneven light) to find where a method breaks. Some apparent tests are no tests: Otsu is unaffected by rescaling contrast.
- **Metrics can be wrong too.** The first merge rule (IoU ≥ 0.1) missed big clumps of small nuclei, found only by looking at the worst image. Always inspect failures by eye; a metric is code and can have bugs.
- **Hidden assumptions.** The seed spacing encodes an expected nucleus size; when nuclei are much smaller, the method merges them.
- **Measurement bias.** Even correctly matched nuclei can be measured systematically too small. Consistent bias matters less for comparisons than for absolute values.

**Try it**
- Open `validation/results/test_tuned_per_image.csv`, find the image with the lowest F1, load `data/benchmarks/BBBC039/images/<name>.tif` in the app and see why.

## 2026-12-19 — Phase 6: deep learning vs classical
**Notebook:** `notebooks/05_deep_learning_comparison.ipynb`

**Concepts introduced**
- **Learned vs hand-written rules.** A network learns what a nucleus looks like from annotated examples instead of a threshold and a distance rule.
- **Richer outputs separate touching objects.** StarDist predicts star-convex polygons (centre probability + 32 ray distances); Cellpose predicts flows pointing to each object's centre.
- **Pretrained models and generalisation.** Using published weights without retraining tests how well a model transfers to new images.
- **Training/test contamination.** 43 of the 200 BBBC039 images are also in the DSB 2018 data used to train StarDist. Scores must exclude them; checking this needed only image correlation.
- **Paired comparison.** Comparing methods image by image (and bootstrapping over images) shows whether a difference is consistent, not just whether the averages differ.
- **The full cost of a method:** install size, CPU time, licence of the weights, and explainability, alongside accuracy.

## 2026-12-19 — Phase 7: from a tool to a workflow
**Concepts introduced**
- **Batch analysis and comparability.** The same method and parameters must be applied to every image you compare; the batch records them once in `job.json`.
- **Asynchronous jobs.** A slow computation runs in the background; the browser polls for progress instead of waiting on one long request.
- **Quality control as triage.** Simple rules (size relative to the image median, solidity) cannot say a nucleus is wrong, but they concentrate errors 3–4×, so a human can review a few percent of nuclei instead of all.
- **Calibration provenance.** A user-entered pixel size is labelled as such and recorded with each analysis; physical units are only as good as the calibration behind them.

**Try it**
- Load several images, run a batch with the classical method, then again with StarDist, and compare the per-image counts. Open the image where they differ most.

## 2026-12-19 — Phase 7 polish: seeing differences, and measuring before optimising
**Concepts introduced**
- **Show the distribution, not just the mean.** The batch comparison plots every nucleus (a strip plot) with a median bar. Two images can share a median yet differ in spread or have a tail of large (possibly merged) nuclei; a bar chart of means hides that.
- **Edge effects.** Nuclei cut by the image border look smaller and less round than they are, so they are left out of size and shape comparisons by default.
- **Profile, then optimise.** Profiling an 8.7-megapixel image showed the time went to measurement (~40 %), file compression (~30 %) and segmentation (~25 %), not to where one might guess. Two one-line changes (faster compression settings) removed ~2.5 s; the measurement loop was left alone because it is already reasonable and rewriting it would make the code harder to follow.
- **Tiling.** Deep-learning models can process a large image in overlapping tiles and stitch the results. For StarDist this gave identical labels with a tenth of the memory.

**Try it**
- Run a batch, open "Compare images", and switch between `area` and `solidity`. Tick "Include nuclei touching the image border" and see how the low tail of the area distribution changes.
- Use Python's `cProfile` on `measure_nuclei` for one of the BBBC039 images and find which `regionprops` property costs most.

## 2026-12-19 — Generalisation: one dataset is not enough
**Concepts introduced**
- **Domain shift.** A method tuned or validated on one kind of image (one cell line, microscope, magnification) usually does worse on others. Our classical method fell from F1 0.90 to 0.66, StarDist from 0.95 to 0.84.
- **Scale as a hidden assumption.** Seed spacing in the classical method and the receptive field of a network both assume a nucleus size. Grouping results by nucleus size exposed this; rescaling the image is the usual fix, but it needs a good size estimate.
- **Training-data contamination, again.** A model may have seen the test images during training; when the training list is not documented to the split level, say that the score may be optimistic.
- **Paired comparison.** Comparing two methods on the same images (bootstrap over images) gives a tighter, fairer interval than comparing two separate averages.

**Try it**
- Notebook 05, section 6: find the size group where StarDist and Cellpose-SAM differ most, open one of those images, and look at what StarDist does to a large nucleus.


## 2026-12-19 — Phase 8: cell-cycle staging from DNA content
**Concepts introduced**
- **DNA content as a measurement.** Integrated (summed, background-subtracted) intensity of a DNA stain is proportional to DNA amount: G1 = 2N, G2/M = 4N, S between. Mean intensity does not work because G2 nuclei are larger.
- **Kernel density estimate.** A smooth histogram used to find peaks without depending on bin edges.
- **Gating vs mixture models.** Gates (peak ± 2 SD) misassign the S-phase cells that overlap the peaks and under-count S by up to 33 percentage points on synthetic data. A mixture model fitted by **maximum likelihood** describes the whole histogram and removes most of that bias.
- **Posterior probability.** For each nucleus, the share of the model density at its value that comes from each phase; the largest one gives its label, which is a best guess, not a certainty.
- **Normalisation per image.** Exposure differs between images, so each image is scaled to its own G1 peak before pooling.
- **Built-in checks.** A G2/G1 ratio near 2.0 is a test the data could fail; it is not forced by the method.

**Try it**
- Notebook 06: change the CV of the synthetic population and watch the warnings; skip per-image normalisation and look at what happens to the real histogram.

## 2026-12-19 — Local background: measuring against the right zero
**Concepts introduced**
- **Additive vs multiplicative errors.** Uneven illumination often adds a smooth offset (haze, stray light). Subtracting one number per image leaves that offset in every nucleus, in proportion to its area, so big nuclei in bright regions look like they have more DNA.
- **Local estimation.** Measuring background in a ring right around each nucleus follows the offset. Excluding a margin around every nucleus keeps their blurred edges out of the ring; using the median keeps small bright specks from dominating.
- **Robustness test by perturbation.** Adding a known artificial ramp and checking that the answer does not change is a cheap way to test a method when no ground truth exists for the real images.

**Try it**
- Run `scripts/experiment_local_background.py`, then change the ring width (inner/outer in `measure.local_background`) and see whether G1 CV moves.
