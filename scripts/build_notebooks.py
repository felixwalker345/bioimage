"""Build (and execute) the learning notebooks from source cells kept here.

Keeping the notebook source in a .py file makes diffs readable; the executed .ipynb is
written to notebooks/ so outputs are visible on GitHub.

Run:  uv run python scripts/build_notebooks.py
"""

from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]

md = nbformat.v4.new_markdown_cell
code = nbformat.v4.new_code_cell

NB01 = [
    md("""# 01 · Thresholding and seed detection

**Goal:** understand how BioImage decides which pixels are "nucleus" (the *foreground*) and where each nucleus is (its *seed*), and where this can go wrong.

**Data:** every image in this notebook is **synthetic**, made by `bioimage_engine.synthetic`. We use synthetic data here because we know the true answer exactly. Nothing in this notebook tells you how well the method works on real cells; that is Phase 5.

Concepts: intensity histogram · Otsu's method · Li and triangle thresholds · uneven illumination and background correction · distance transform · local maxima."""),
    code("""import numpy as np
import matplotlib.pyplot as plt
from skimage import filters

from bioimage_engine.synthetic import make_nuclei_image
from bioimage_engine.preprocess import preprocess, PreprocessParams
from bioimage_engine.detection import detect_nuclei, DetectionParams
from bioimage_engine.evaluate import score_detection

plt.rcParams.update({"figure.dpi": 110, "image.cmap": "gray"})
s = make_nuclei_image(shape=(256, 320), n_nuclei=25, seed=7)
image, truth = s.image, s.labels
print(image.dtype, image.shape, "min", image.min(), "max", image.max())
print("true nuclei:", truth.max())"""),
    code("""fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
ax[0].imshow(image); ax[0].set_title("Synthetic image (16-bit)"); ax[0].axis("off")
ax[1].hist(image.ravel(), bins=256, color="0.3"); ax[1].set_yscale("log")
ax[1].set_xlabel("intensity"); ax[1].set_ylabel("pixels (log scale)"); ax[1].set_title("Histogram")
plt.tight_layout()"""),
    md("""## 1. The histogram has two populations

Most pixels are dim background (the tall peak on the left); a minority are bright nucleus pixels (the long tail). A **global threshold** *t* simply says: pixels brighter than *t* are foreground.

The question is how to choose *t* automatically and reproducibly.

### Otsu's method (Otsu 1979)

Try every possible *t*. Each one splits the pixels into two classes, background (≤ *t*) and foreground (> *t*), with proportions $\\omega_0, \\omega_1$ and mean intensities $\\mu_0, \\mu_1$. Otsu picks the *t* that maximises the **between-class variance**

$$\\sigma_B^2(t) = \\omega_0(t)\\,\\omega_1(t)\\,\\big(\\mu_0(t) - \\mu_1(t)\\big)^2 .$$

Intuition: we want the two classes to be far apart (large $(\\mu_0-\\mu_1)^2$), but a split that puts only a handful of pixels in one class is penalised by the $\\omega_0\\omega_1$ term. Maximising between-class variance is equivalent to minimising the variance *within* each class.

Below is a direct, slow implementation so you can see every step, compared with scikit-image's."""),
    code("""def otsu_bruteforce(img, n_bins=256):
    counts, edges = np.histogram(img.ravel(), bins=n_bins)
    centres = (edges[:-1] + edges[1:]) / 2
    p = counts / counts.sum()                      # probability of each bin
    best_t, best_var, curve = None, -1, []
    for k in range(1, n_bins):                     # threshold between bin k-1 and bin k
        w0, w1 = p[:k].sum(), p[k:].sum()
        if w0 == 0 or w1 == 0:
            curve.append(0); continue
        mu0 = (p[:k] * centres[:k]).sum() / w0
        mu1 = (p[k:] * centres[k:]).sum() / w1
        var_b = w0 * w1 * (mu0 - mu1) ** 2
        curve.append(var_b)
        if var_b > best_var:
            best_var, best_t = var_b, centres[k - 1]
    return best_t, centres[:-1], np.array(curve)

t_mine, ts, curve = otsu_bruteforce(image)
t_skimage = filters.threshold_otsu(image)
print(f"brute force: {t_mine:.1f}   skimage: {t_skimage:.1f}")

plt.figure(figsize=(6, 3))
plt.plot(ts, curve); plt.axvline(t_mine, color="r", ls="--", label="maximum")
plt.xlabel("candidate threshold t"); plt.ylabel("between-class variance"); plt.legend()
plt.title("Otsu's criterion"); plt.tight_layout()"""),
    md("""## 2. Different methods, different thresholds

Other automatic methods optimise different criteria:

* **Li** (minimum cross-entropy) tends to give *lower* thresholds than Otsu, keeping dim edges and dim nuclei.
* **Triangle** draws a line from the histogram peak to its far end and picks the point furthest from it; designed for images where foreground is a small fraction of pixels.

None is "correct". Each embodies an assumption about the histogram. Look at what each one includes:"""),
    code("""methods = {"otsu": filters.threshold_otsu, "li": filters.threshold_li, "triangle": filters.threshold_triangle}
fig, ax = plt.subplots(1, 3, figsize=(12, 3.6))
for a, (name, fn) in zip(ax, methods.items()):
    t = fn(image)
    a.imshow(image > t); a.set_title(f"{name}: t = {t:.0f}, {np.mean(image > t):.1%} foreground"); a.axis("off")
plt.tight_layout()"""),
    md("""## 3. Uneven illumination breaks a global threshold

Real microscopes rarely illuminate the field evenly. Here the same kind of image is generated with a brightness gradient across it. One global threshold cannot suit both the bright and the dim side.

**Background correction** estimates the slowly varying background and subtracts it. BioImage uses the morphological **opening** with a disk larger than any nucleus: erosion (local minimum) followed by dilation (local maximum). Anything smaller than the disk, i.e. every nucleus, is removed, leaving the background."""),
    code("""uneven = make_nuclei_image(shape=(512, 640), n_nuclei=60, gradient=0.8, background=800, seed=1)
results = {}
for bg in ["none", "opening"]:
    processed, inter = preprocess(uneven.image, PreprocessParams(background=bg))
    det = detect_nuclei(processed)
    results[bg] = (processed, det, score_detection(det.seeds, uneven.labels))
    sc = results[bg][2]
    print(f"background={bg:8s} true={sc.n_true} seeds={sc.n_seeds} missed={sc.missed} "
          f"split={sc.split} recall={sc.recall:.2f}")

fig, ax = plt.subplots(1, 3, figsize=(13, 3.6))
ax[0].imshow(uneven.image); ax[0].set_title("Uneven illumination (synthetic)")
ax[1].imshow(results["none"][1].mask); ax[1].set_title("Otsu, no correction")
ax[2].imshow(results["opening"][1].mask); ax[2].set_title("Otsu after background subtraction")
for a in ax: a.axis("off")
plt.tight_layout()"""),
    md("""## 4. From foreground to seeds: the distance transform

The mask says *which* pixels are nuclear, but two touching nuclei form one connected blob. To count them we need one **seed** per nucleus.

The **Euclidean distance transform** replaces every foreground pixel by its distance to the nearest background pixel. Centres of round objects are furthest from the edge, so each nucleus becomes a "hill". Two touching nuclei give two hills joined by a saddle at the neck. **Local maxima** (hilltops) at least `min_seed_distance` apart become seeds."""),
    code("""processed, det = results["opening"][0], results["opening"][1]
crop = (slice(150, 350), slice(200, 450))
fig, ax = plt.subplots(1, 3, figsize=(13, 4))
ax[0].imshow(processed[crop]); ax[0].set_title("processed (crop)")
ax[1].imshow(det.seed_map[crop], cmap="magma"); ax[1].set_title("distance transform")
ax[2].imshow(det.mask[crop])
sel = (det.seeds[:, 0] >= 150) & (det.seeds[:, 0] < 350) & (det.seeds[:, 1] >= 200) & (det.seeds[:, 1] < 450)
ax[2].plot(det.seeds[sel, 1] - 200, det.seeds[sel, 0] - 150, "o", mfc="none", mec="gold", ms=8)
ax[2].set_title("mask + seeds")
for a in ax: a.axis("off")
plt.tight_layout()"""),
    md("""## 5. The key parameter: minimum seed distance

Too small, and an elongated nucleus with a slightly lumpy distance map gets two seeds (**over-splitting**). Too large, and two genuinely separate touching nuclei get one seed (**merging**). The sweep below makes the trade-off visible."""),
    code("""print("min_dist  seeds  hit  missed  split  recall  precision")
for d in [2, 4, 6, 8, 12, 16, 24]:
    det_d = detect_nuclei(processed, DetectionParams(min_seed_distance=d))
    sc = score_detection(det_d.seeds, uneven.labels)
    print(f"{d:8d} {sc.n_seeds:6d} {sc.hit:4d} {sc.missed:7d} {sc.split:6d} {sc.recall:7.2f} {sc.precision:10.2f}")"""),
    md("""## Exercises

1. **Write Otsu yourself, vectorised.** `otsu_bruteforce` loops over thresholds. Rewrite it with `np.cumsum` so there is no Python loop (hint: $\\omega_0(t)$ is a cumulative sum of `p`, and $\\omega_0\\mu_0$ is a cumulative sum of `p * centres`). The cell below checks your answer.
2. **Threshold scale.** Run detection on `results["opening"][0]` with `DetectionParams(threshold_scale=0.7)` and `1.4`. Which nuclei are lost first as the threshold rises, and why? (Hint: `signal_cv` in the generator.)
3. **Explain a failure.** In the sweep above, which `min_seed_distance` maximises recall without splits? Relate it to the generator's `radius_range=(8, 14)`.
4. **Think about real data.** Name two ways real nuclei differ from these ellipses that would hurt the distance-transform seed approach."""),
    code("""def otsu_vectorised(img, n_bins=256):
    # Exercise 1: replace this line with your implementation.
    return filters.threshold_otsu(img, nbins=n_bins)

bin_width = (image.max() - image.min()) / 256
assert abs(otsu_vectorised(image) - t_mine) <= bin_width, "not within one histogram bin"
print("✓ within one bin of the brute-force answer")"""),
    md("""## References

* Otsu N (1979) A threshold selection method from gray-level histograms. *IEEE Trans Syst Man Cybern* 9:62–66.
* Li CH, Tam PKS (1998) An iterative algorithm for minimum cross entropy thresholding. *Pattern Recognit Lett* 19:771–776.
* Zack GW, Rogers WE, Latt SA (1977) Automatic measurement of sister chromatid exchange frequency. *J Histochem Cytochem* 25:741–753 (triangle method).
* scikit-image user guide, "Thresholding" and "Watershed segmentation"."""),
]

NB02 = [
    md("""# 02 · Watershed segmentation and how to score it

**Goal:** understand how BioImage turns seeds into one region per nucleus, and how we measure whether those regions are right.

**Data:** all images here are **synthetic** (`bioimage_engine.synthetic`), so the true regions are known exactly. Real-data performance is measured in Phase 5.

Concepts: distance transform as a landscape · marker-controlled watershed · intersection over union (IoU) · matching, precision, recall, F1 · average precision over IoU thresholds · split and merge errors."""),
    code("""import numpy as np
import matplotlib.pyplot as plt
from scipy import ndimage as ndi
from skimage.draw import disk
from skimage.segmentation import watershed

from bioimage_engine.synthetic import make_nuclei_image
from bioimage_engine.methods import get_method, ClassicalWatershedParams
from bioimage_engine.segmentation import SegmentationParams
from bioimage_engine.detection import DetectionParams
from bioimage_engine.evaluate import iou_matrix, score_segmentation, average_precision
from bioimage_engine.overlay import labels_overlay_rgba

plt.rcParams.update({"figure.dpi": 110, "image.cmap": "gray"})"""),
    md("""## 1. Two touching nuclei, one blob

Thresholding gives a mask in which two touching nuclei are a single connected component. The distance transform has two peaks, one per nucleus, joined by a lower saddle at the neck."""),
    code("""mask = np.zeros((60, 100), bool)
for cx in (35, 60):
    rr, cc = disk((30, cx), 14); mask[rr, cc] = True
dist = ndi.distance_transform_edt(mask)

fig, ax = plt.subplots(1, 3, figsize=(13, 3.2))
ax[0].imshow(mask); ax[0].set_title("mask: 1 connected component")
ax[1].imshow(dist, cmap="magma"); ax[1].set_title("distance transform")
ax[2].plot(dist[30]); ax[2].set_title("profile along the middle row"); ax[2].set_xlabel("x (px)")
ax[2].set_ylabel("distance to background")
for a in ax[:2]: a.axis("off")
plt.tight_layout()"""),
    md("""## 2. Flooding from markers

Turn the distance map upside down (`-dist`): peaks become basins. Put one **marker** in each basin (our seeds) and let water rise. Each pixel is assigned to the marker whose water reaches it first; where two floods meet, a boundary forms. Because flooding is restricted to the mask, the background stays background.

This is the **marker-controlled watershed** (Beucher & Meyer 1993). Without markers, every tiny local minimum would start its own region, which is why the classical (marker-free) watershed over-segments noisy images."""),
    code("""markers = np.zeros_like(mask, dtype=int)
markers[30, 35], markers[30, 60] = 1, 2
labels = watershed(-dist, markers, mask=mask)

no_markers = watershed(-dist + np.random.default_rng(0).normal(0, 0.3, dist.shape), mask=mask)
fig, ax = plt.subplots(1, 2, figsize=(9, 3))
ax[0].imshow(labels_overlay_rgba(labels)); ax[0].set_title("2 markers -> 2 regions")
ax[1].imshow(labels_overlay_rgba(no_markers)); ax[1].set_title(f"no markers, slight noise -> {no_markers.max()} regions")
for a in ax: a.axis("off")
plt.tight_layout()"""),
    md("""## 3. Scoring a segmentation: IoU

For a predicted region *P* and a true region *T*:

$$\\mathrm{IoU}(P, T) = \\frac{|P \\cap T|}{|P \\cup T|}$$

IoU is 1 for a perfect match and 0 for no overlap. (The **Dice** coefficient, $2|P\\cap T|/(|P|+|T|)$, ranks the same way: Dice = 2·IoU/(1+IoU).)

A predicted object **matches** a true object when IoU > *t*. For *t* ≥ 0.5 a match is necessarily unique. Matches are true positives (TP); unmatched predictions are false positives (FP); unmatched true objects are false negatives (FN). Then precision = TP/(TP+FP), recall = TP/(TP+FN), F1 = 2TP/(2TP+FP+FN).

The 2018 Data Science Bowl scored TP/(TP+FP+FN), averaged over *t* = 0.50, 0.55, …, 0.95 (Caicedo et al. 2019). Raising *t* demands increasingly exact boundaries."""),
    code("""s = make_nuclei_image((512, 640), 60, seed=1)
method = get_method("classical-watershed")
res = method.run(s.image, ClassicalWatershedParams())
sc = score_segmentation(res.labels, s.labels, 0.5)
print(f"true={sc.n_true} predicted={sc.n_pred} TP={sc.tp} FP={sc.fp} FN={sc.fn}")
print(f"precision={sc.precision:.3f} recall={sc.recall:.3f} F1={sc.f1:.3f} mean matched IoU={sc.mean_matched_iou:.3f}")
print(f"splits={sc.splits} merges={sc.merges}   AP(0.5:0.95)={average_precision(res.labels, s.labels):.3f}")

ts = np.arange(0.5, 1.0, 0.05)
aps = [score_segmentation(res.labels, s.labels, t).dsb_ap for t in ts]
plt.figure(figsize=(5, 3)); plt.plot(ts, aps, "o-")
plt.xlabel("IoU threshold t"); plt.ylabel("TP / (TP+FP+FN)"); plt.ylim(0, 1.02)
plt.title("Score falls as boundaries must be more exact"); plt.tight_layout()"""),
    md("""### Why does the score fall above IoU ≈ 0.85?

Our ground truth is the ellipse *before* optical blurring; the image (and so the threshold) sees a blurred version, so boundaries are off by about a pixel. For a nucleus of radius 10 px, a 1-px boundary error already costs about 20 % IoU. Small objects are punished hardest. Keep this in mind when comparing methods: high-threshold scores depend on how the annotators drew boundaries as much as on the algorithm."""),
    code("""iou = iou_matrix(res.labels, s.labels)
best = iou.max(axis=1)
worst = np.argsort(best)[:4] + 1  # true labels with the poorest best match
fig, ax = plt.subplots(1, 4, figsize=(13, 3.2))
for a, lab in zip(ax, worst):
    rr, cc = np.nonzero(s.labels == lab)
    r0, r1, c0, c1 = max(rr.min()-15, 0), rr.max()+15, max(cc.min()-15, 0), cc.max()+15
    a.imshow(s.image[r0:r1, c0:c1])
    a.contour(s.labels[r0:r1, c0:c1] == lab, [0.5], colors="lime", linewidths=1)
    a.contour(res.labels[r0:r1, c0:c1], levels=np.arange(0.5, res.labels.max()), colors="magenta", linewidths=0.6)
    a.set_title(f"true #{lab}: best IoU {best[lab-1]:.2f}"); a.axis("off")
fig.suptitle("Worst cases. Green = truth, magenta = predicted boundaries"); plt.tight_layout()"""),
    md("""## 4. Shape or intensity landscape?

`landscape="distance"` splits along the narrowest neck (shape). `landscape="intensity"` splits along the darkest valley. In these synthetic images overlapping nuclei have *no* dark gap (brightness adds up where they overlap), so intensity splitting should do worse here. On real images with a visible dark line between nuclei, it can do better."""),
    code("""for landscape in ["distance", "intensity"]:
    f1s, aps_ = [], []
    for seed in range(3):
        si = make_nuclei_image((512, 640), 60, seed=seed)
        r = method.run(si.image, ClassicalWatershedParams(segmentation=SegmentationParams(landscape=landscape)))
        f1s.append(score_segmentation(r.labels, si.labels).f1); aps_.append(average_precision(r.labels, si.labels))
    print(f"{landscape:9s}  F1@0.5 = {np.mean(f1s):.3f}   AP = {np.mean(aps_):.3f}   (3 synthetic images)")"""),
    md("""## Exercises

1. **Write IoU yourself.** Complete `my_iou(a, b)` for two boolean masks. The cell checks it against `iou_matrix`.
2. **Elongated nuclei.** Generate `make_nuclei_image(..., max_eccentricity_ratio=3.0)`. Do you get more *splits*? Which parameter reduces them, and what does it cost?
3. **Compactness.** Try `SegmentationParams(compactness=0.01, 0.1, 1)`. Look at boundaries between touching nuclei with `labels_overlay_rgba`. What changes and why?
4. **Interpretation.** A colleague reports "F1 = 0.98" for a method. What else do you need to know before you believe it means good boundaries? (Hint: section 3.)"""),
    code("""def my_iou(a, b):
    # Exercise 1: replace this line with your own implementation using & and | on
    # boolean arrays (it currently borrows the engine's answer so the notebook runs).
    return iou_matrix(b.astype(int), a.astype(int))[0, 0]

a = s.labels == 5
b = res.labels == res.labels[tuple(np.argwhere(a).mean(axis=0).astype(int))]
assert abs(my_iou(a, b) - iou_matrix(b.astype(int), a.astype(int))[0, 0]) < 1e-12
print(f"✓ my_iou = {my_iou(a, b):.3f}")"""),
    md("""## References

* Beucher S, Meyer F (1993) The morphological approach to segmentation: the watershed transformation. In *Mathematical Morphology in Image Processing*, Marcel Dekker, pp. 433–481.
* Caicedo JC et al. (2019) Nucleus segmentation across imaging experiments: the 2018 Data Science Bowl. *Nat Methods* 16:1247–1253.
* Neubert P, Protzel P (2014) Compact watershed and preemptive SLIC. *ICPR 2014*, 996–1001.
* scikit-image gallery: "Watershed segmentation"."""),
]

NB03 = [
    md("""# 03 · Measuring nuclei: what the numbers mean

**Goal:** know exactly how each measurement in BioImage's table is defined, where it is biased, and what it can and cannot tell you biologically.

**Data:** shapes drawn with known geometry, and **synthetic** nuclei images. The "cell-cycle" example in section 4 is a *simulation* constructed to illustrate an idea, not data.

Concepts: pixel-grid area and perimeter · Crofton perimeter · image moments and the equivalent ellipse · circularity, solidity, eccentricity · raw vs processed intensity · integrated intensity and DNA content · mean vs median · border effects."""),
    code("""import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
from skimage import measure
from skimage.draw import disk, ellipse

from bioimage_engine.measure import measure_nuclei, summarise, FEATURES
from bioimage_engine.synthetic import make_nuclei_image
from bioimage_engine.methods import get_method, ClassicalWatershedParams

plt.rcParams.update({"figure.dpi": 110, "image.cmap": "gray"})"""),
    md("""## 1. Measuring a circle on a pixel grid

Area is easy: count pixels. Perimeter is not: a digital boundary is a staircase. Counting boundary pixel edges (or 4-connected steps) overestimates diagonal edges. The **Crofton** estimate instead counts how many times straight lines in several directions cross the object, using Cauchy–Crofton's formula from integral geometry (perimeter ∝ average number of crossings). BioImage uses Crofton.

Below: discs of known radius r, measured both ways. Circularity = 4π·area/perimeter² should be 1."""),
    code("""rows = []
for r in [3, 5, 8, 12, 20, 40]:
    m = np.zeros((2 * r + 10, 2 * r + 10), int)
    rr, cc = disk((r + 5, r + 5), r + 0.5); m[rr, cc] = 1
    p = measure.regionprops(m)[0]
    R = r + 0.5
    rows.append({"radius": R, "area / πR²": p.area / (np.pi * R**2),
                 "edge-count perimeter / 2πR": p.perimeter / (2 * np.pi * R),
                 "Crofton perimeter / 2πR": p.perimeter_crofton / (2 * np.pi * R),
                 "circularity (edge count)": 4 * np.pi * p.area / p.perimeter**2,
                 "circularity (Crofton)": 4 * np.pi * p.area / p.perimeter_crofton**2})
pd.DataFrame(rows).round(3)"""),
    md("""**Read the table:** for nuclei bigger than ~8 px radius, Crofton circularity is within ~1–2 % of 1, while the edge-count version drifts to 0.92 for large discs. For tiny objects (r ≈ 3–5 px) *every* estimate is poor and circularity can exceed 1. That is why BioImage warns that shape features are unreliable for very small objects, and why imaging at sufficient magnification matters.

## 2. The equivalent ellipse

Major/minor axis, eccentricity and orientation come from the object's **second central moments**: the variances and covariance of its pixel coordinates. They define the ellipse with the same second moments. For an ellipse with semi-axes *a* > *b*, axis lengths are 2*a*, 2*b* and eccentricity is √(1 − b²/a²)."""),
    code("""for a, b in [(20, 20), (30, 20), (40, 20), (40, 10)]:
    m = np.zeros((120, 120), int); rr, cc = ellipse(60, 60, a, b); m[rr, cc] = 1
    row = measure_nuclei(m, np.ones_like(m, float)).iloc[0]
    print(f"a={a:2d} b={b:2d}  major={row.major_axis_length:5.1f} (true {2*a})  minor={row.minor_axis_length:5.1f} (true {2*b})  "
          f"ecc={row.eccentricity:.3f} (true {np.sqrt(1-(b/a)**2):.3f})  circ={row.circularity:.3f}  solidity={row.solidity:.3f}")"""),
    md("""Note how **circularity** falls as the ellipse elongates even though the outline is perfectly smooth. Circularity mixes elongation and boundary irregularity; **solidity** (area / convex-hull area) responds only to concavities such as lobes or notches; **eccentricity** and **aspect ratio** respond only to elongation. Use the one that matches your biological question.

## 3. Intensity: always from the raw image

Denoising, background subtraction and display stretching all change pixel values. BioImage therefore measures intensity on the **original** plane, inside the segmented region.

* **Mean intensity** ≈ stain concentration.
* **Integrated intensity** (sum) ≈ total amount of stain in the nucleus. It includes the background offset, so BioImage also reports a background-subtracted version: sum − area × (median intensity outside all nuclei).

For a stoichiometric DNA dye (DAPI, Hoechst), background-subtracted integrated intensity is proportional to DNA content, *provided* the detector is linear and not saturated and the illumination is even. This is how image cytometry estimates cell-cycle phase."""),
    md("""## 4. A simulated cell-cycle example

**This is a simulation, not data.** We build two synthetic populations: "G1-like" nuclei and "G2-like" nuclei with twice the DNA (integrated intensity ×2) and ~1.6× the area. If the assumptions hold, a histogram of integrated intensity should show two peaks with a ratio near 2, while mean intensity separates them much less well."""),
    code("""g1 = make_nuclei_image((512, 640), 45, radius_range=(8, 10), signal=1500, signal_cv=0.08, seed=11)
g2 = make_nuclei_image((512, 640), 25, radius_range=(10.1, 12.6), signal=1500 * 2 / 1.6, signal_cv=0.08, seed=12)
# combine the two images side by side (still synthetic)
img = np.hstack([g1.image, g2.image])
res = get_method("classical-watershed").run(img, ClassicalWatershedParams())
df = measure_nuclei(res.labels, img)
df = df[~df.touches_border]

fig, ax = plt.subplots(1, 3, figsize=(13, 3.3))
ax[0].hist(df.intensity_integrated_bgsub, bins=30, color="0.3"); ax[0].set_title("integrated intensity (bg-sub)")
ax[1].hist(df.intensity_mean, bins=30, color="0.3"); ax[1].set_title("mean intensity")
ax[2].scatter(df.area, df.intensity_integrated_bgsub, s=8); ax[2].set_xlabel("area (px²)"); ax[2].set_ylabel("integrated")
plt.tight_layout()
lo, hi = np.percentile(df.intensity_integrated_bgsub, [25, 85])
print(f"rough peak ratio (85th / 25th percentile): {hi / lo:.2f}  (simulation built with ratio 2)")"""),
    md("""## 5. Population statistics

The summary panel reports mean ± SD **and** median with interquartile range. Nuclear size distributions are often skewed (debris, mitotic cells, merged pairs), and the median is less influenced by a few extreme values. Shape statistics exclude nuclei touching the image border, whose shapes are cut off; counts and density include them."""),
    code("""s = make_nuclei_image((512, 640), 60, seed=3)
res = get_method("classical-watershed").run(s.image, ClassicalWatershedParams())
table = measure_nuclei(res.labels, s.image)
summ = summarise(table, s.image.shape)
a = summ["features"]["area"]
print(f"nuclei={summ['count']} (interior {summ['count_interior']}); area mean {a['mean']:.1f} ± {a['sd']:.1f} px², "
      f"median {a['median']:.1f} (IQR {a['q25']:.1f}–{a['q75']:.1f}); Clark–Evans R={summ['clark_evans_R']:.2f}")
table[["label", "area", "perimeter", "circularity", "solidity", "eccentricity", "intensity_mean"]].head()"""),
    md("""## Exercises

1. **Circularity by hand.** For nucleus 1 in the table above, compute 4π·area/perimeter² yourself and compare with the `circularity` column.
2. **Merged nuclei in the data.** Two touching round nuclei merged into one region: predict what happens to its area, solidity and circularity. Find such an object in an app result (Phase 3 notebook shows how merges arise) and check.
3. **Saturation.** Make an image with `make_nuclei_image(signal=60000)`. What does `saturated_fraction` show, and why would integrated intensity then underestimate DNA content?
4. **Units.** An image has 0.65 µm pixels. A nucleus has area 400 px² and perimeter 72 px. What are these in µm² and µm? (Area scales with the *square* of the pixel size.)"""),
    code("""row = table.iloc[0]
my_circularity = None  # Exercise 1: replace None with your calculation using row.area and row.perimeter
if my_circularity is not None:
    assert abs(my_circularity - row.circularity) < 1e-9
    print("✓ matches")
else:
    print("table value:", round(row.circularity, 4))"""),
    md("""## References

* Lehmann G, Legland D (2012) Efficient N-dimensional surface estimation using Crofton formula and run-length encoding. *Insight Journal*.
* Haralick RM, Shapiro LG (1992) *Computer and Robot Vision*, Vol. 1 (moments and shape descriptors).
* Roukos V, Pegoraro G, Voss TC, Misteli T (2015) Cell cycle staging of individual cells by fluorescence microscopy. *Nat Protoc* 10:334–348.
* Clark PJ, Evans FC (1954) Distance to nearest neighbor as a measure of spatial relationships in populations. *Ecology* 35:445–453."""),
]

NB04 = [
    md("""# 04 · Validation: is the segmentation actually right?

**Goal:** measure how well BioImage's classical method segments *real* nuclei, using expert annotations, and learn to read segmentation metrics critically.

**Data:** **real** images from BBBC039 (U2OS cells, Hoechst stain, Broad Bioimage Benchmark Collection, CC0) with expert outlines of every nucleus. Download them first with `uv run python scripts/download_bbbc039.py`.

Concepts: ground truth · object matching by IoU · precision, recall, F1 · average precision over IoU thresholds · train/validation/test splits · error analysis · measurement bias."""),
    code("""from pathlib import Path
import json
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd

from bioimage_engine.datasets import load_bbbc039
from bioimage_engine.methods import get_method
from bioimage_engine.evaluate import iou_matrix, DSB_THRESHOLDS
from bioimage_engine.benchmark import score_image, run_benchmark
from bioimage_engine.overlay import label_colors

plt.rcParams.update({"figure.dpi": 110, "image.cmap": "gray"})
ROOT = Path("..")
DATA = ROOT / "data/benchmarks/BBBC039"
assert DATA.exists(), "Run: uv run python scripts/download_bbbc039.py"
val = list(load_bbbc039(DATA, "validation"))
print(len(val), "validation images;", sum(int(v.labels.max() > 0) for v in val), "with nuclei")"""),
    md("""## 1. One image, prediction vs annotation

The annotation is our reference. It is not perfect truth: annotators make choices about dim edges and tiny objects. But it is independent of our method, which is what matters."""),
    code("""method = get_method("classical-watershed")
params = method.Params.model_validate(json.loads((ROOT / "validation/results/tuned_params.json").read_text()))
item = val[3]
pred = method.run(item.image, params).labels
from skimage.segmentation import find_boundaries
fig, ax = plt.subplots(1, 2, figsize=(11, 4.5))
lo, hi = np.percentile(item.image, [1, 99.5])
for a, lab, title in [(ax[0], item.labels, "expert annotation"), (ax[1], pred, "BioImage prediction")]:
    a.imshow(item.image, vmin=lo, vmax=hi)
    a.contour(find_boundaries(lab), levels=[0.5], colors="yellow", linewidths=0.5)
    a.set_title(f"{title}: {len(np.unique(lab)) - 1} nuclei"); a.axis("off")
plt.tight_layout()"""),
    md("""## 2. Matching objects with IoU

For every (annotated, predicted) pair, IoU = overlap / union. A prediction is a **true positive** if it overlaps one annotated nucleus with IoU > 0.5. Above 0.5, each object can match at most one other, so matching is unambiguous.

* unmatched predictions → **false positives**
* unmatched annotations → **false negatives**"""),
    code("""iou = iou_matrix(pred, item.labels)
best = iou.max(axis=1)  # best IoU for each annotated nucleus
plt.figure(figsize=(6, 3))
plt.hist(best, bins=40); plt.axvline(0.5, color="r", ls="--")
plt.xlabel("best IoU for each annotated nucleus"); plt.ylabel("count")
r = score_image(item.name, pred, item.labels).row()
print({k: round(v, 3) if isinstance(v, float) else v for k, v in r.items()})"""),
    md("""Most nuclei sit at IoU 0.85–0.95; a group sits near 0 (missed); a few are in between (merged with a neighbour, or poorly outlined).

## 3. F1 vs average precision

F1 at IoU 0.5 asks *"did you find the nucleus?"*. The Data Science Bowl **AP** asks the same at ten thresholds from 0.50 to 0.95 and averages TP/(TP+FP+FN), so it also asks *"is the outline exact?"*. Watch the score fall as the threshold rises:"""),
    code("""res = score_image(item.name, pred, item.labels)
scores = [res.tp[t] / (res.n_true + res.n_pred - res.tp[t]) for t in DSB_THRESHOLDS]
plt.figure(figsize=(6, 3)); plt.plot(DSB_THRESHOLDS, scores, "o-")
plt.xlabel("IoU threshold"); plt.ylabel("TP / (TP+FP+FN)"); plt.ylim(0, 1)
print("AP =", round(float(np.mean(scores)), 3))"""),
    md("""**Exercise 1.** Using `res.tp`, `res.n_true` and `res.n_pred`, compute the AP yourself, without `np.mean(scores)`."""),
    code("""my_ap = None  # Exercise 1
if my_ap is not None:
    assert abs(my_ap - np.mean(scores)) < 1e-9; print("✓ matches")"""),
    md("""## 4. Why tuning happens on the training split only

The method has parameters. If we tried many settings and reported the best score *on the same images*, the score would be optimistic: we would partly be fitting the noise in those images. So BBBC039's official split is used like this:

1. try 192 settings on **training** images, pick the best;
2. check it on **validation** images;
3. score the **test** images once, with nothing changed afterwards.

The stored results (produced by `scripts/run_benchmark.py`):"""),
    code("""rows = []
for name in ["training_defaults", "validation_defaults", "validation_tuned", "test_defaults", "test_tuned"]:
    d = json.loads((ROOT / f"validation/results/{name}.json").read_text())
    p = d["pooled"]
    rows.append({"run": name, "nuclei": p["n_true"], "precision": p["precision"], "recall": p["recall"],
                 "F1": p["f1"], "AP": p["ap"], "mean IoU": p["mean_iou"], "splits": p["splits"], "merges": p["merges"]})
pd.DataFrame(rows).round(3)"""),
    md("""Tuning helped a little (test F1 0.891 → 0.898). Note that it traded splits for merges: the remaining errors moved, they did not disappear.

## 5. Per-image view: the worst images matter

Pooled numbers can hide images where the method fails badly."""),
    code("""per = pd.read_csv(ROOT / "validation/results/test_tuned_per_image.csv")
plt.figure(figsize=(6, 3)); plt.scatter(per.n_true, per.f1, s=12)
plt.xlabel("annotated nuclei in image"); plt.ylabel("F1")
per.sort_values("f1").head(5)[["image", "n_true", "n_pred", "f1", "ap", "merges", "splits"]]"""),
    md("""## 6. Do the measurements agree?

Matching says *which* nuclei were found. A separate question is whether measurements taken from our outlines agree with those from the expert outlines. Here: area of each matched pair."""),
    code("""ratios = []
for it in val[:20]:
    p_ = method.run(it.image, params).labels
    m = iou_matrix(p_, it.labels)
    at = np.bincount(it.labels.ravel(), minlength=m.shape[0] + 1)[1:]
    ap_ = np.bincount(p_.ravel(), minlength=m.shape[1] + 1)[1:]
    t, q = np.nonzero(m > 0.5)
    ratios += list(ap_[q] / at[t])
ratios = np.array(ratios)
plt.figure(figsize=(6, 3)); plt.hist(ratios, bins=60, range=(0.6, 1.4)); plt.axvline(1, color="r")
plt.xlabel("predicted area / annotated area")
print(f"median {np.median(ratios):.3f}; within ±10 %: {np.mean(abs(ratios - 1) <= 0.1):.0%}")"""),
    md("""Our areas are a few percent too small: the global threshold cuts off the dim rim that annotators include. A *consistent* bias like this matters less when comparing conditions analysed the same way, and more when reporting absolute sizes.

## Questions

1. Precision is higher than recall. In plain words, what kind of mistake does the method make more often?
2. Why is AP so much lower than F1, even though matched outlines have IoU ≈ 0.9?
3. Rescaling an image's contrast (multiplying every pixel by 0.5) does not change our results at all. Why? (Hint: what happens to Otsu's threshold?)
4. A paper reports "95 % accuracy" for a nucleus segmenter. Which questions from this notebook would you ask before believing it?

## References

* Caicedo JC et al. (2019) Evaluation of deep learning strategies for nucleus segmentation in fluorescence images. *Cytometry A* 95:952–965 (BBBC039, AP metric).
* Ljosa V, Sokolnicki KL, Carpenter AE (2012) Annotated high-throughput microscopy image sets for validation. *Nat Methods* 9:637.
* Caicedo JC et al. (2019) Nucleus segmentation across imaging experiments: the 2018 Data Science Bowl. *Nat Methods* 16:1247–1253."""),
]

NB05 = [
    md("""# 05 · Deep learning vs the classical pipeline

**Goal:** understand what pretrained deep-learning segmenters do differently, compare them fairly with our classical method on real data, and judge whether the gain is worth the cost.

**Data:** **real** BBBC039 images (U2OS, Hoechst) with expert annotations. Needs `uv sync --extra ml` (PyTorch, TensorFlow, Cellpose, StarDist) and `scripts/download_bbbc039.py`.

Concepts: convolutional networks · pretrained models and generalisation · star-convex polygons (StarDist) · flow fields (Cellpose) · training/test contamination · cost of a method (time, size, licence)."""),
    md("""## 1. Two ideas for "where is each nucleus?"

The classical pipeline decides *foreground* with one threshold, then puts *seeds* at peaks of the distance transform. Every rule was written by a person.

A neural network learns the rules from annotated examples. Both models here output something richer than "nucleus or not" for every pixel, so that touching nuclei can be separated:

* **StarDist** predicts, at every pixel, (a) the probability that it is near the centre of a nucleus and (b) the distance to the nucleus edge along 32 directions. Each pixel thus proposes a *star-convex polygon* (a shape you can see entirely from its centre). Overlapping proposals are pruned (non-maximum suppression). Good fit for nuclei, which are mostly star-convex.
* **Cellpose** predicts a *flow field*: at every pixel, an arrow pointing towards the centre of its object. Pixels whose arrows lead to the same point form one object. This works for irregular shapes too.

Neither network was trained by us: we use the published weights with default settings. That is a test of **generalisation**."""),
    code("""from pathlib import Path
import json, time
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
from skimage.segmentation import find_boundaries

from bioimage_engine.datasets import load_bbbc039
from bioimage_engine.methods import get_method
from bioimage_engine.benchmark import score_image

plt.rcParams.update({"figure.dpi": 110, "image.cmap": "gray"})
ROOT = Path("..")
RES = ROOT / "validation/results"
overlap = json.loads((RES / "bbbc039_in_dsb2018.json").read_text())
clean_test = [k for k, v in overlap.items() if v["split"] == "test" and not v["dsb_match"]]
print(len(clean_test), "of 50 test images are NOT in the Data Science Bowl 2018 data")"""),
    md("""## 2. A fair test: was the model trained on our test images?

StarDist's published model was trained on a subset of the 2018 Data Science Bowl images, and BBBC039 comes from the same image collection. Comparing every BBBC039 image (shrunk and normalised) with every DSB image found **9 of the 50 test images present in DSB** (correlation 1.0; the highest for any other image was 0.93). A model scored on images it was trained on looks better than it is. So the headline numbers below use only the **41 test images that are not in DSB**.

(Cellpose-SAM's training sets include a "Cellpose nuclei" set built partly from DSB, so the same exclusion is the safest choice for it too. Its full training data could not be checked image by image.)"""),
    code("""rows = []
for run, label in [("test_defaults", "classical (defaults)"), ("test_tuned", "classical (tuned on training)"),
                   ("test_stardist", "StarDist 2D_versatile_fluo"), ("test_cellpose", "Cellpose-SAM cpsam_v2")]:
    f = RES / f"{run}.json"
    if not f.exists():
        continue
    p = json.loads(f.read_text())["pooled_not_in_dsb2018"]
    rows.append({"method": label, "precision": p["precision"], "recall": p["recall"], "F1": p["f1"],
                 "AP 0.5:0.95": p["ap"], "mean IoU": p["mean_iou"], "merges": p["merges"], "splits": p["splits"],
                 "s / image (CPU)": p["mean_seconds_per_image"]})
table = pd.DataFrame(rows).set_index("method").round(3)
table"""),
    md("""## 3. Seeing the difference

The same test image, segmented three ways. Yellow = predicted outlines. Look at touching nuclei and dim nuclei."""),
    code("""test = {i.name: i for i in load_bbbc039(ROOT / "data/benchmarks/BBBC039", "test")}
per = pd.read_csv(RES / "test_tuned_per_image.csv").set_index("image")
name = per.loc[clean_test].sort_values("merges").index[-1]  # a crowded image
item = test[name]
tuned = json.loads((RES / "tuned_params.json").read_text())
fig, axes = plt.subplots(1, 4, figsize=(16, 4.2))
lo, hi = np.percentile(item.image, [1, 99.5])
crop = (slice(100, 360), slice(150, 500))
panels = [("annotation", item.labels)]
for method, params in [("classical-watershed", tuned), ("stardist", {}), ("cellpose", {})]:
    m = get_method(method)
    lab = m.run(item.image, m.Params.model_validate(params)).labels
    f1 = score_image(name, lab, item.labels).row()["f1"]
    panels.append((f"{method}: F1 {f1:.2f}", lab))  # timings: see the table above
for ax, (title, lab) in zip(axes, panels):
    ax.imshow(item.image[crop], vmin=lo, vmax=hi)
    ax.contour(find_boundaries(lab[crop]), levels=[0.5], colors="yellow", linewidths=0.6)
    ax.set_title(title, fontsize=9); ax.axis("off")
plt.tight_layout()"""),
    md("""## 4. Is it worth it?

Accuracy is only one column. Before adopting a method, a scientist should also ask:

* **Cost:** the deep-learning install is several GB (PyTorch, TensorFlow), and Cellpose-SAM takes ~16 s per image on this CPU versus well under a second for the classical method. A GPU would make it fast, but we have none.
* **Licence:** StarDist's code and model are BSD-3. Cellpose's code is BSD-3, but its model weights were trained on data that includes non-commercial (CC-BY-NC) datasets. Fine for learning and academic research; not for commercial use without checking.
* **Transparency:** every step of the classical method can be inspected and explained. A network's decision cannot be traced in the same way, so validation against annotations (as here) is the only way to trust it.
* **Generalisation:** these results are for one cell line and one microscope. A pretrained model is more likely than our hand-tuned rules to cope with new images, because it has seen many kinds, but that too must be checked on each new dataset.

"""),
    md("""## 6. Does it hold on other images? (BBBC038)

BBBC039 is one cell line on one microscope. **BBBC038** (the 2018 Data Science Bowl) has nuclei from many labs, stains and magnifications. We scored all three methods, with settings frozen from BBBC039, on its 137 annotated fluorescence test images (`scripts/run_benchmark.py generalise`). StarDist was trained on part of the Data Science Bowl *training* set, which is not used here. Cellpose-SAM's training data includes a nuclei collection that contains Data Science Bowl images; whether these test images are among them is not documented, so its scores may be optimistic.

The cell below reads the saved per-image results (no deep-learning install needed) and groups images by the median size of their nuclei."""),
    code("""import pandas as pd
R = Path("../validation/results")
rows = []
for part in ("stage1_test", "stage2"):
    for m in ("defaults", "stardist", "cellpose"):
        t = pd.read_csv(R / f"bbbc038_{part}_{m}_per_image.csv")
        t["method"] = m
        rows.append(t)
df = pd.concat(rows)
df["diameter_px"] = 2 * np.sqrt(df["gt_median_area_px"] / np.pi)
df["size"] = pd.cut(df["diameter_px"], [0, 15, 25, 40, 1e9], labels=["<15", "15-25", "25-40", ">=40"], right=False)

def pooled_f1(g):  # sum counts over images first, then take the ratio
    return 2 * g.tp.sum() / (2 * g.tp.sum() + g.fp.sum() + g.fn.sum())

print("All 137 images:", df.groupby("method").apply(pooled_f1, include_groups=False).round(3).to_dict())
df.groupby(["size", "method"], observed=True).apply(pooled_f1, include_groups=False).unstack().round(3)"""),
    md("""![F1 by nucleus size](../docs/figures/bbbc038_f1_by_nucleus_size.png)

What to notice:

* Every method is worse than on BBBC039 (classical 0.90 → 0.66, StarDist 0.95 → 0.84, Cellpose-SAM 0.96 → 0.89). A number from one dataset is not a property of the method.
* **Scale matters.** The classical method's minimum seed distance and StarDist's learned "typical nucleus" both assume a size. On images of large nuclei (≥ 40 px across) StarDist falls to 0.80; resizing those images so nuclei are ~28 px across raised it to 0.91 when the true size was known, but estimating the size from a first StarDist pass did not work (0.78). Cellpose-SAM was trained to be size-independent and stays at 0.97.
* Crowded images of small nuclei (15–25 px) are hardest for everyone; the classical method merges many of them.

"""),
    md("""## Questions

1. Why would scoring StarDist on all 50 test images have been unfair, and in which direction would it have biased the result?
2. StarDist assumes star-convex objects. Draw (on paper) a nucleus shape that breaks this assumption. What would StarDist do with it?
3. The classical method has worse recall than precision. Which of its steps would you change first to find more nuclei, and why?
4. If you had 10,000 images to analyse on a laptop with no GPU, which method would you choose, and what would you check first?

## References

* Schmidt U, Weigert M, Broaddus C, Myers G (2018) Cell detection with star-convex polygons. *MICCAI 2018*, LNCS 11071:265–273.
* Stringer C, Wang T, Michaelos M, Pachitariu M (2021) Cellpose: a generalist algorithm for cellular segmentation. *Nat Methods* 18:100–106.
* Pachitariu M, Rariden M, Stringer C (2025) Cellpose-SAM: superhuman generalization for cellular segmentation. *bioRxiv* 10.1101/2025.04.28.651001.
* Caicedo JC et al. (2019) Nucleus segmentation across imaging experiments: the 2018 Data Science Bowl. *Nat Methods* 16:1247–1253."""),
]

NB06 = [
    md("""# 06 · Cell-cycle staging from DNA content

**Goal:** turn one number per nucleus, its integrated DNA-stain intensity, into an estimate of how many cells are in G1, S and G2/M, and learn how far that estimate can be trusted.

**Data:** **synthetic** populations (made here, with known answers) and **real** BBBC039 nuclei (U2OS, Hoechst). The real per-nucleus tables are made by `scripts/export_dna_content.py`.

Concepts: DNA content (2N, 4N) · integrated intensity · histograms and kernel density estimates · gating · mixture models and maximum likelihood · posterior probability · why per-image normalisation is needed."""),
    md("""## 1. Why intensity tells you the cell-cycle phase

Hoechst and DAPI bind DNA. If the stain is applied the same way to every cell and the camera is not saturated, the **total** light from a nucleus (sum of its background-subtracted pixel values, the *integrated intensity*) is roughly proportional to how much DNA it holds. Mean intensity would not work: a G2 nucleus is also bigger, so its mean barely changes.

* **G1:** one copy of the genome, 2N.
* **S:** DNA is being copied, anywhere between 2N and 4N.
* **G2 and M:** two copies, 4N, so about **twice** the G1 value.

Flow cytometrists have used this since the 1970s (Krishan 1975). Imaging does the same from pictures (Roukos et al. 2015), with extra error sources: segmentation, uneven illumination, out-of-focus light."""),
    code("""from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from bioimage_engine.cellcycle import stage, usable_mask, normalise_per_image, model_curves, PHASES

plt.rcParams.update({"figure.dpi": 110})
ROOT = Path("..")
RES = ROOT / "validation/results"
rng = np.random.default_rng(1)

def population(n, f_g1, f_s, f_g2, cv=0.08, g1=1000.0):
    \"\"\"Synthetic DNA contents with known phases. Not real cells.\"\"\"
    k = rng.multinomial(n, [f_g1, f_s, f_g2])
    x = np.concatenate([rng.normal(g1, cv * g1, k[0]),
                        rng.uniform(g1, 2 * g1, k[1]) * (1 + rng.normal(0, cv, k[1])),
                        rng.normal(2 * g1, 2 * cv * g1, k[2])])
    return x, np.array(["G1"] * k[0] + ["S"] * k[1] + ["G2/M"] * k[2])

x, truth = population(2000, 0.55, 0.25, 0.20)
fig, ax = plt.subplots(figsize=(6, 3))
for ph in ["G1", "S", "G2/M"]:
    ax.hist(x[truth == ph], bins=80, range=(0, 3000), alpha=0.6, label=ph)
ax.set_xlabel("integrated DNA-stain intensity (synthetic units)"); ax.set_ylabel("nuclei"); ax.legend()
ax.set_title("Synthetic population: 55 % G1, 25 % S, 20 % G2/M");"""),
    md("""## 2. Gates versus a model

The simplest approach is **gating**: call everything within 2 SD of the G1 peak "G1", within 2 SD of the G2 peak "G2/M", and the rest "S". Look at the plot above: S-phase cells overlap both peaks, so gates count early-S cells as G1 and late-S cells as G2/M. S is under-counted.

A **mixture model** instead describes the whole histogram as a sum of three shapes, in the spirit of Dean & Jett (1974):

* G1: a Gaussian at position $g$ with width $\\\\text{CV}\\\\cdot g$;
* G2/M: a Gaussian at $r\\\\cdot g$ (expect $r \\\\approx 2$) with the same CV;
* S: a flat band between $g$ and $r g$, blurred by the same CV.

The weights of the three shapes are found by **maximum likelihood**: choose the parameters that make the observed values most probable. Those weights are the phase fractions. Each nucleus then gets the phase with the highest **posterior probability**, which is still only a best guess where shapes overlap."""),
    code("""res, phases = stage(x)
print("fitted G2/G1 ratio %.2f, G1 CV %.3f" % (res.g2_g1_ratio, res.g1_cv))
print("model fractions:", {k: round(v, 3) for k, v in res.fractions.items()})
print("per-nucleus agreement with the truth: %.0f %%" % (100 * (phases == truth).mean()))

for name in ["gates", "mixture_model"]:
    d = pd.read_csv(RES / f"cellcycle/synthetic_{name}.csv")
    print(f"\\n{name}: mean bias in the S fraction (estimated - true), by population and CV")
    print(d.groupby(["pop", "cv"]).bias_S.mean().unstack().round(3))"""),
    md("""The table comes from many synthetic populations (n = 100, 300, 2000; CV 5–12 %). Gates under-count S by up to 33 percentage points in an S-rich population; the model's bias stays within about 1 point. The model's *random* error (spread across repeats) is still 2–12 points, larger for small n and wide peaks. **Report fractions with that uncertainty in mind.**"""),
    md("""## 3. Real nuclei: BBBC039

BBBC039 images were taken with different exposures, so one image's G1 peak can be 16 times brighter than another's. Pooling raw values would smear the peaks. So each image is divided by **its own** G1 peak first (`normalise_per_image`), making G1 = 1 and G2/M ≈ 2 in every image.

Nuclei that touch the border (cut off) or carry a QC flag (tiny, irregular, saturated...) are left out: they would add false low or high values.

**Which background?** These tables use one background value per image (`intensity_integrated_bgsub`). The app now subtracts a *local* background measured in a ring around each nucleus (`intensity_integrated_localbg`). On BBBC039 the two give almost the same answer because the background is flat; with uneven illumination only the local one still works (VALIDATION.md, "Local background")."""),
    code("""def pooled(source):
    d = pd.read_csv(RES / f"dna_content/bbbc039_{source}.csv")
    use = usable_mask(d.touches_border.values, d.qc_flags.fillna("").values)
    rel = normalise_per_image(d.intensity_integrated_bgsub.values, d.image.values, use)
    r, ph = stage(rel[use])
    return d, rel, use, r

d, rel, use, r = pooled("annotation")
print(f"{use.sum()} usable annotated nuclei from {d.image.nunique()} images")
print("ratio %.3f, CV %.3f, warnings: %s" % (r.g2_g1_ratio, r.g1_cv, r.warnings or "none"))
curves = model_curves(r)
bins = np.linspace(0, 3.5, 120)
fig, ax = plt.subplots(figsize=(6, 3))
ax.hist(rel[use], bins=bins, color="0.75", label="annotated nuclei")
scale = use.sum() * (bins[1] - bins[0])
for ph in ["G1", "S", "G2/M"]:
    ax.plot(curves["x"], np.array(curves[ph]) * scale, label="model " + ph)
ax.set_xlabel("relative DNA content (G1 = 1)"); ax.set_ylabel("nuclei"); ax.legend(fontsize=8)
ax.set_title("BBBC039: G2/M peak sits at about twice G1");"""),
    md("""The G2/G1 ratio of about 2.0 is a check that the stain and the measurement behave as expected: nothing forced it to be 2.

### Does the segmentation method change the answer?

Expert outlines are the reference. Each method's own outlines give its own estimate. A good segmenter should give similar fractions; one that merges touching nuclei will invent "G2/M" cells (two G1 nuclei added together look like 4N)."""),
    code("""files = {"annotation": "annotation", "classical": "classical-watershed",
         "stardist": "stardist", "cellpose": "cellpose_test"}
test_images = set(pd.read_csv(RES / "dna_content/bbbc039_cellpose_test.csv").image)
rows = []
for name, f in files.items():
    dd = pd.read_csv(RES / f"dna_content/bbbc039_{f}.csv")
    dd = dd[dd.image.isin(test_images)].reset_index(drop=True)   # same 50 test images for all
    uu = usable_mask(dd.touches_border.values, dd.qc_flags.fillna("").values)
    rr, _ = stage(normalise_per_image(dd.intensity_integrated_bgsub.values, dd.image.values, uu)[uu])
    rows.append({"source": name, "images": dd.image.nunique(), "nuclei used": int(uu.sum()),
                 "G2/G1": rr.g2_g1_ratio, "G1 CV": rr.g1_cv,
                 **{p: rr.fractions.get(p) for p in PHASES}, "warnings": "; ".join(rr.warnings) or "none"})
pd.DataFrame(rows).set_index("source").round(3)"""),
    md("""All four rows use the same 50 test images (Cellpose-SAM takes about 15 s per image, so it was run on the test split only). Cellpose-SAM and StarDist give fractions close to the annotation's; the classical method moves cells from S to G2/M and widens the G1 peak. VALIDATION.md also compares the fractions image by image.

## 4. What this can and cannot tell you

* It measures **DNA content**, not phase directly. G2 and M look the same; a G2 nucleus and two merged G1 nuclei can look the same.
* It assumes a **stoichiometric stain**, even illumination and unsaturated pixels. Background correction matters.
* The flat-S assumption is an approximation; real S-phase distributions are not perfectly even.
* The fractions are population estimates with real uncertainty (section 2); a single nucleus's label is a best guess.
* It is not a substitute for a direct marker (EdU for S phase, phospho-histone H3 for mitosis) when the answer matters.

## Exercises

1. Generate a population with CV = 0.15. What warnings does `stage` give, and why does a wide G1 peak make staging unreliable?
2. Make a population where 20 % of "G1" nuclei are accidentally merged in pairs (add two G1 values). How do the fractions change? Which QC flag in BioImage is meant to catch this?
3. Skip `normalise_per_image` and stage the raw annotated values. What happens to the histogram?
4. Why is integrated intensity used rather than mean intensity? Check it: plot both against area for the annotated nuclei.

## References

* Dean PN, Jett JH (1974) Mathematical analysis of DNA distributions derived from flow microfluorometry. *J Cell Biol* 60:523–527. doi:10.1083/jcb.60.2.523.
* Krishan A (1975) Rapid flow cytofluorometric analysis of mammalian cell cycle by propidium iodide staining. *J Cell Biol* 66:188–193. doi:10.1083/jcb.66.1.188.
* Darzynkiewicz Z (2010) Critical aspects in analysis of cellular DNA content. *Curr Protoc Cytom* Chapter 7: Unit 7.2. doi:10.1002/0471142956.cy0702s52.
* Roukos V, Pegoraro G, Voss TC, Misteli T (2015) Cell cycle staging of individual cells by fluorescence microscopy. *Nat Protoc* 10:334–348. doi:10.1038/nprot.2015.016."""),
]


def build(name: str, cells: list) -> Path:
    nb = nbformat.v4.new_notebook(cells=cells)
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    NotebookClient(nb, timeout=300, kernel_name="python3",
                   resources={"metadata": {"path": str(ROOT / "notebooks")}}).execute()
    out = ROOT / "notebooks" / name
    nbformat.write(nb, out)
    return out


if __name__ == "__main__":
    import sys

    wanted = sys.argv[1:] or ["01", "02", "03", "04", "05", "06"]
    books = {"01": ("01_thresholding_and_seeds.ipynb", NB01),
             "02": ("02_watershed_and_scoring.ipynb", NB02),
             "03": ("03_measuring_nuclei.ipynb", NB03),
             "04": ("04_validation.ipynb", NB04),
             "05": ("05_deep_learning_comparison.ipynb", NB05),
             "06": ("06_cell_cycle.ipynb", NB06)}
    for key in wanted:
        print("wrote", build(*books[key]))
