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


def build(name: str, cells: list) -> Path:
    nb = nbformat.v4.new_notebook(cells=cells)
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    NotebookClient(nb, timeout=300, kernel_name="python3",
                   resources={"metadata": {"path": str(ROOT / "notebooks")}}).execute()
    out = ROOT / "notebooks" / name
    nbformat.write(nb, out)
    return out


if __name__ == "__main__":
    print("wrote", build("01_thresholding_and_seeds.ipynb", NB01))
