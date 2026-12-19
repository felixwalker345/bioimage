# Exercises: write the core methods yourself

Six small functions, each one an idea BioImage is built on. Every function in
`my_bioimage.py` starts as a stub that raises `NotImplementedError`. Replace the body,
then run the tests:

```bash
uv run pytest exercises -v
```

A test **skips** while its function is still a stub, **fails** if your answer disagrees
with BioImage's own implementation, and **passes** when it agrees. Use NumPy (and SciPy
where the docstring says so); do not call scikit-image for the thing you are writing.

| # | Function | Concept | Notebook | Engine code to compare with afterwards |
|---|---|---|---|---|
| 1 | `otsu_threshold` | thresholding by maximising between-class variance | 01 | `detection.py` (uses `skimage.filters.threshold_otsu`) |
| 2 | `iou` | overlap of two masks | 02 | `evaluate.iou_matrix` |
| 3 | `f1_at_iou` | detection score from object matching | 02, 04 | `evaluate.score_segmentation` |
| 4 | `circularity` | a shape measure from area and perimeter | 03 | `measure.measure_nuclei` |
| 5 | `integrated_intensity_localbg` | DNA content with a local background | 06 | `measure.local_background` |
| 6 | `g1_g2_peaks` | finding the G1 and G2/M peaks in DNA content | 06 | `cellcycle.stage` |

Order: they get harder from 1 to 6. Each docstring says what to return and gives a hint.
If you are stuck, the engine module in the last column is the reference answer, but try
for 20 minutes first.

The tests use only synthetic images made inside the tests, so they run without any
downloaded data.
