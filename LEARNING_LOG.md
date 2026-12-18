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
