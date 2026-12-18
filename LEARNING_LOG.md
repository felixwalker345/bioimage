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
