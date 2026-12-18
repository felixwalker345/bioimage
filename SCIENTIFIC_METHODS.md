# Scientific methods

_Status: planned methods (Phase 0). Each section is filled in with exact definitions, parameters and tested limitations when the method is implemented._

## Scope
2D fluorescence images of nuclear stains (e.g. DAPI, Hoechst). Histology and brightfield are out of scope for v1.

## Analytical stages (kept separate)
- **Detection:** one marker (seed) per nucleus.
- **Segmentation:** pixel membership of each nucleus (label image).
- **Quantification:** measurements of segmented objects.
- **Interpretation:** biological meaning; left to the user, with stated caveats.

## Planned classical pipeline
1. Preprocessing: float conversion, optional background subtraction, Gaussian or median denoising.
2. Foreground: Otsu / Li / local threshold; morphological clean-up; minimum size.
3. Seeds: local maxima of the Euclidean distance transform (or smoothed intensity), with minimum separation from expected nucleus diameter.
4. Segmentation: marker-controlled watershed restricted to the foreground mask.
5. Post-processing: size filter; border-touching objects flagged, not silently removed.

## Planned measurements (units: px unless calibrated)
Shape: area, perimeter, centroid, bounding box, major/minor axis length, eccentricity, aspect ratio, solidity, extent, circularity = 4π·area / perimeter².
Intensity (raw image): mean, integrated, standard deviation. Integrated DNA-stain intensity is proportional to DNA content only under linear, unsaturated acquisition.
Population: count, mean/median/SD of each feature, distributions, nearest-neighbour distances; density only with calibration.

## Known limitations (to be verified)
- Pixel-grid perimeter estimates are biased; small objects can show circularity > 1.
- Distance-transform watershed over-splits elongated/irregular nuclei and under-splits tightly packed ones.
- Border-cut nuclei have wrong morphology.
