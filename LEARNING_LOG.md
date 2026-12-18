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
