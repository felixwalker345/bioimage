# Scientific methods

_Status: planned methods (Phase 0). Each section is filled in with exact definitions, parameters and tested limitations when the method is implemented._

## Scope
2D fluorescence images of nuclear stains (e.g. DAPI, Hoechst). Histology and brightfield are out of scope for v1.

## Analytical stages (kept separate)
- **Detection:** one marker (seed) per nucleus.
- **Segmentation:** pixel membership of each nucleus (label image).
- **Quantification:** measurements of segmented objects.
- **Interpretation:** biological meaning; left to the user, with stated caveats.

## Image input (implemented, Phase 1)
- Pixel values are kept exactly as stored (no rescaling or type conversion). Every image is held as a 5D array in OME order TCZYX.
- **Calibration.** Micrometres per pixel are taken from OME-XML `PhysicalSizeX/Y` (with unit conversion from nm/mm) or ImageJ metadata (`unit` + `XResolution`, where resolution = pixels per unit so size = 1 / resolution). Values outside 0.001–100 µm are rejected as implausible. Generic TIFF resolution tags are ignored because they normally hold a print resolution (e.g. 72 dpi). PNG and JPEG carry no calibration.
- **Unlabelled multipage TIFFs** are interpreted as z-stacks, with a visible warning.
- **JPEG** is accepted with a warning: lossy compression changes intensities, so intensity measurements from JPEG are unreliable.
- **Display.** The browser sees an 8-bit rendering: intensities in a window [low, high] are mapped linearly to 0–255 (`(I − low)/(high − low)`, clipped). Default window = 0.5th–99.5th percentile. This affects only what is seen, never measurements.

## Preprocessing (implemented, Phase 2)
All outputs stay in the input's intensity units (float64, no rescaling), so thresholds can be read against the original image.
- **Background subtraction (optional):** background B = opening(I, disk(r)) = dilation(erosion(I)); corrected = I − B (white top-hat). Requires r larger than the largest nucleus radius. Exact for linear backgrounds more than 2r from the image border; inaccurate near the border. Under a nucleus on a sloped background the estimate is within a few percent (tested).
- **Denoising:** Gaussian filter (σ px) or median filter (disk radius px). Default Gaussian σ = 1.

## Detection (implemented, Phase 2)
1. **Threshold** on the preprocessed image: Otsu (max between-class variance), Li (min cross-entropy), triangle, local (Gaussian-weighted neighbourhood mean − offset, block size px), or manual. Automatic global thresholds can be multiplied by `threshold_scale`.
2. **Mask clean-up:** binary opening (disk, radius px) → hole filling → removal of components with area < `min_area` px. Connectivity 1 (4-neighbour) for labelling.
3. **Seed map:** Euclidean distance transform of the mask (default) or the masked intensity; Gaussian-smoothed (σ = `seed_smoothing`).
4. **Seeds:** local maxima of the seed map at least `min_seed_distance` px apart (Chebyshev distance, scikit-image `peak_local_max`), restricted to each connected component. A component with no strict maximum gets one seed at its seed-map maximum, so every component has ≥ 1 seed.
5. **QC warnings:** foreground > 60 % of the image; no objects; objects touching the border; components containing > 1 seed.

Synthetic sanity checks (not real-data performance): with default settings, seed recall ≥ 0.95 on well-separated synthetic nuclei; on a synthetic illumination gradient (±40 %), background subtraction raised recall from ≈0.88–0.92 to ≈0.95–0.97 (`engine/tests/test_detection.py`, notebook 01).

**Detection limitations:** dim nuclei below a global threshold are missed; a `min_seed_distance` larger than the spacing of touching nuclei merges them; elongated or lobed nuclei can produce two distance maxima (over-splitting); the counts are candidates, not validated nucleus numbers.

## Segmentation (implemented, Phase 3)
**Marker-controlled watershed** (Beucher & Meyer 1993; scikit-image `watershed`). Markers: the detection seeds, label i at seed i. Landscape: −EDT(mask) (`distance`, default) or −Gaussian(processed, σ) (`intensity`). Flooding is restricted to the foreground mask, so segmentation only divides detected foreground, never adds to it. `compactness` > 0 gives the compact watershed (Neubert & Protzel 2014).

Output contract for every method: int32 label image, 0 = background, 1..N = nuclei; plus seeds, intermediates and warnings. Regions touching the image edge are listed (`border_labels`) and flagged, not removed. Regions smaller than `min_area` after splitting trigger a warning (possible over-split fragments).

**Limitations:** boundaries between touching nuclei follow the narrowest neck (distance) or darkest valley (intensity) and can be misplaced when neither exists; one seed in two nuclei gives a merged region; boundaries are ~1 px outside the true edge on blurred images, which strongly reduces IoU for small nuclei.

## Evaluation metrics (implemented, Phase 3)
- IoU(P,T) = |P∩T| / |P∪T|, computed for all pairs from the pixel-overlap contingency table.
- Match: IoU > t (strict); for t ≥ 0.5 matches are unique. TP = matches, FP = unmatched predictions, FN = unmatched truths. Precision = TP/(TP+FP), recall = TP/(TP+FN), F1 = 2TP/(2TP+FP+FN).
- DSB 2018 score at t: TP/(TP+FP+FN); AP = mean over t = 0.50, 0.55, …, 0.95 (Caicedo et al. 2019).
- Split: a true nucleus containing at least half of each of ≥ 2 predictions. Merge: a prediction containing at least half of each of ≥ 2 true nuclei. (Containment, not IoU: a big clump has low IoU with each small nucleus inside it. Changed in Phase 5.)
- Dice of a matched pair = 2·IoU / (1 + IoU). Counting error per image = n_pred − n_true.
- Pooling (Phase 5): TP/FP/FN are summed over all images of a split before taking ratios; per-image values are kept alongside, so poor images stay visible.
- Benchmark protocol: parameters chosen on the training split only; the test split is scored once with parameters frozen (VALIDATION.md).

## Planned classical pipeline
1. Preprocessing: float conversion, optional background subtraction, Gaussian or median denoising.
2. Foreground: Otsu / Li / local threshold; morphological clean-up; minimum size.
3. Seeds: local maxima of the Euclidean distance transform (or smoothed intensity), with minimum separation from expected nucleus diameter.
4. Segmentation: marker-controlled watershed restricted to the foreground mask.
5. Post-processing: size filter; border-touching objects flagged, not silently removed.

## Measurements (implemented, Phase 4)
Implemented in `engine/src/bioimage_engine/measure.py`; the `FEATURES` dictionary there is the authoritative list of definitions and units (also shown as table-header tooltips in the app).

- **Area:** pixel count. **Perimeter:** Crofton estimate (scikit-image `perimeter_crofton`, 4 directions). Validated on digital discs: area within 2 % and perimeter within 2 % of the continuous values for radius ≥ 12 px.
- **Equivalent-ellipse features** from second central moments: major/minor axis length, orientation, eccentricity √(1−(b/a)²); aspect ratio = major/minor. Validated on ellipses to within 2–3 %.
- **Circularity** = 4π·area/perimeter² (1 for a circle; within 3 % of 1 for discs of radius ≥ 12 px; > 1 for radius ≈ 3 px). **Solidity** = area / convex-hull area. **Convexity** = convex-hull perimeter / perimeter. **Extent** = area / bounding-box area. **Feret max** = largest boundary-point distance.
- **Intensity** (raw plane only): mean, median, SD, max, integrated (sum), background-subtracted integrated = sum − area × B, where B = median raw intensity of all non-nucleus pixels. **Saturated fraction** = fraction of pixels at the dtype maximum (integer images).
- **Nearest-neighbour distance:** centroid to nearest other centroid (k-d tree).
- **Border flag:** nucleus touches the image edge.
- **Units:** px / px² always; additional `_um` / `_um2` columns only with isotropic calibration (|Δ| < 0.1 % between x and y).

**Population summary:** count (all), interior count, border count, saturated count; per feature n, mean, sample SD, median, quartiles, min, max — shape features over interior nuclei only, intensity and NND over all; density = count / image area (mm²) when calibrated; Clark–Evans R = mean NND / (0.5/√density), not edge-corrected, no significance test.

**Interpretation limits:** integrated DNA-stain intensity tracks DNA content only for stoichiometric dyes, linear unsaturated acquisition and even illumination; morphology of merged or over-split regions is meaningless; measurements describe this segmentation, which has not been validated on the user's images.

## Planned measurements (original plan, superseded by the section above)
Shape: area, perimeter, centroid, bounding box, major/minor axis length, eccentricity, aspect ratio, solidity, extent, circularity = 4π·area / perimeter².
Intensity (raw image): mean, integrated, standard deviation. Integrated DNA-stain intensity is proportional to DNA content only under linear, unsaturated acquisition.
Population: count, mean/median/SD of each feature, distributions, nearest-neighbour distances; density only with calibration.

## Quality-control flags (implemented, Phase 7)
Every nucleus gets a `qc_flags` value (empty, or several of): `small` (area < ¼ of the image's median nucleus area), `large` (> 2.5 × median), `irregular` (solidity < 0.85), `border` (touches the image edge), `saturated` (any pixel at the data type's maximum). Size flags need ≥ 5 nuclei in the image. Thresholds are relative to the image's own median so they adapt to magnification; they were chosen from the BBBC039 error analysis. Flags are prompts for human review, not errors: on BBBC039 validation images, flagged nuclei were wrong (no annotated match at IoU > 0.5) 4× more often than unflagged ones (VALIDATION.md).

## Calibration entered by the user (Phase 7)
An isotropic pixel size can be entered when the file has none. It is labelled "entered by user"; the file's own value is kept; each analysis records the calibration it used.

## Deep-learning methods (implemented, Phase 6; optional)
Both are used with their published weights and default thresholds; nothing is trained or tuned here.
- **StarDist** `2D_versatile_fluo` (Schmidt et al. 2018). Input normalised to the 1st–99.8th percentiles. A U-Net predicts, per pixel, object probability and distances to the boundary along 32 rays; the polygons are pruned by non-maximum suppression (probability threshold 0.479, NMS 0.3, as shipped). Assumes star-convex objects. Trained on a subset of DSB 2018 (which contains 43 of the 200 BBBC039 images).
- **Cellpose-SAM** `cpsam_v2` (Pachitariu et al. 2025). A transformer (SAM image encoder) predicts a cell probability and a flow field pointing to each object's centre; pixels are grouped by following the flows (flow threshold 0.4, cell-probability threshold 0, minimum size 15 px). No diameter needed. Code BSD-3; weights trained on data including CC-BY-NC sets (non-commercial).
- Both return a label image, so measurement, QC, overlays and export are identical across methods. They produce no seeds or intermediate layers; object centroids are reported as seeds.

## Cell-cycle staging from DNA content (implemented, Phase 8)
Module `bioimage_engine.cellcycle`; principle as in DNA-content flow cytometry (Krishan 1975; Darzynkiewicz 2010) applied to images (Roukos et al. 2015).
- **Quantity:** `intensity_integrated_localbg` = sum over the nucleus of (pixel − local background), where the local background is the median of a ring 2–8 px outside the nucleus, excluding pixels within 2 px of any nucleus (global median if < 20 ring pixels). Before 2026-12-19 the global median (`intensity_integrated_bgsub`) was used; old analyses still fall back to it. Proportional to DNA content only if the stain is stoichiometric, illumination even and pixels unsaturated.
- **Nuclei used:** interior (not touching the border) and without QC flags. Fewer than 200 → warning.
- **G1 peak:** maximum of a Gaussian KDE (bandwidth 0.06 × SD). Values are first divided by their median. If another peak at least 25 % as tall as the tallest lies at 0.4–0.6 × its position, that one is G1 (protects against G2-arrested populations). G2/M is searched at 1.6–2.4 × G1. G1 SD is taken from the left half-width at half maximum (S-phase cells do not reach the left flank).
- **Outliers:** sub-G1 below G1 − 4 SD; > 4N above G2 + 4 SD·ratio. Counted and reported, not fitted.
- **Model (Dean & Jett 1974 style):** density = w₁·N(g, (c g)²) + w₂·N(r g, (c r g)²) + w_S·[Uniform(g, r g) blurred by CV c], S integrated over 64 steps. Parameters (w via softmax, r ∈ [1.5, 2.5], c ∈ [0.01, 0.40], g) fitted by maximum likelihood (Nelder–Mead), started from the KDE estimates. Phase fractions = fitted weights rescaled to the nuclei inside the outlier limits; each nucleus gets the phase with the largest posterior probability.
- **Warnings:** n < 200 (staging refused below 30); no peak; no G2/M peak (gate put at 2 × G1); G1 width not measurable; fit did not converge; ratio outside 1.75–2.25; G1 CV > 0.15.
- **Batch:** each image's values are divided by that image's G1 peak before pooling (exposure differs between images; on BBBC039 by up to 16×).
- **Limitations:** G2 vs M not separable; merged G1 pairs look like G2/M; flat-S approximation; per-nucleus calls are uncertain where components overlap; no direct phase marker.

## Known limitations
Measured on BBBC039 (Phase 5, VALIDATION.md):
- A single global threshold misses dim nuclei and under-estimates area by ~4 % (median) because it cuts off the dim rim.
- Objects under `min_area` (default 30 px) are removed by design; some annotated small objects are therefore always missed.
- Merging of touching nuclei is the main segmentation error after misses; blur makes it worse.
- Without background subtraction, uneven illumination sharply reduces recall.

Earlier, not yet quantified on real data:
- Pixel-grid perimeter estimates are biased; small objects can show circularity > 1.
- Distance-transform watershed over-splits elongated/irregular nuclei and under-splits tightly packed ones.
- Border-cut nuclei have wrong morphology.
