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
