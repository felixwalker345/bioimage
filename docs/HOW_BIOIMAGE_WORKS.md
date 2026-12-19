# How BioImage works, on one page

A short guide to the whole method, for explaining BioImage to someone else. Details are in
SCIENTIFIC_METHODS.md, numbers in VALIDATION.md and hands-on practice in `notebooks/` and
`exercises/`.

## The four stages

BioImage keeps four questions apart, because a good answer to one does not guarantee the next.

1. **Detection: where are the nuclei?** One point per nucleus.
2. **Segmentation: which pixels belong to each nucleus?** A *label image*: 0 for background, 1..N for nuclei.
3. **Quantification: what are their sizes, shapes and intensities?** One row of measurements per nucleus.
4. **Interpretation: what might that mean biologically?** For example, cell-cycle phase from DNA content. This is always stated as an inference with its assumptions.

## Stage 1–2: three ways to segment

| Method | Idea | When it is right | When it fails |
|---|---|---|---|
| **Classical watershed** (notebooks 01–02) | Smooth the image. Choose a threshold (Otsu: the split that best separates the two intensity groups). Compute the distance from each foreground pixel to the background; its peaks are the nucleus centres (*seeds*). "Flood" outwards from the seeds; where two floods meet is the boundary between touching nuclei. | Well-separated, evenly stained nuclei of a known size. Every step can be inspected. | Dim nuclei below the threshold, tightly packed or very differently sized nuclei, uneven illumination without background correction. |
| **StarDist** (notebook 05) | A neural network predicts, for every pixel, how likely it is to be a nucleus centre and how far the edge is in 32 directions. The best star-shaped polygons are kept. | Fast (~0.3 s per image), very good on nuclei like those it was trained on. | Nuclei much bigger than in its training data (F1 0.80 on nuclei ≥ 40 px across in BBBC038). |
| **Cellpose-SAM** (default; notebook 05) | A network predicts, for every pixel, an arrow pointing to its object's centre. Pixels whose arrows lead to the same place form one nucleus. | Most accurate in our tests on both datasets, and robust to size, noise and blur. | Slow on a CPU (10–15 s per image). The model weights are for non-commercial use only. |

All three return the same kind of label image, so everything after segmentation is identical whichever method is used.

## Stage 3: measurements (notebook 03)

- **Size:** area, perimeter (Crofton estimate, which is less biased on a pixel grid), equivalent diameter, axis lengths from the best-fitting ellipse.
- **Shape:** circularity 4πA/P² (1 = circle), eccentricity, aspect ratio, solidity (area/convex hull: dents and lobes), extent.
- **Intensity:** mean and integrated (summed) intensity, with the background subtracted. The background is measured locally, in a ring around each nucleus.
- **Units:** pixels, unless the file states a pixel size or you enter one. Values are then also given in µm.
- **Quality-control flags:** border, small, large, irregular and saturated nuclei are marked. In the validation, flagged nuclei were wrong 3–4 times more often than unflagged ones.

## Stage 4: cell-cycle phase from DNA content (notebook 06)

A DNA stain's integrated intensity is roughly proportional to DNA content. G1 cells have 2N, G2/M cells 4N, and S-phase cells lie in between. BioImage fits a model to the histogram: a G1 peak, a G2/M peak at about twice its position, and a flat S band between them (in the style of Dean & Jett 1974). The weights of the three parts are the phase fractions. Using a model rather than fixed cut-offs matters: cut-offs under-counted S by up to 33 points on synthetic data. Warnings appear when the histogram does not support staging. G2 and M cannot be told apart, and two merged G1 nuclei look like one G2/M nucleus.

## How we know how well it works (notebooks 04–05, VALIDATION.md)

- **Ground truth:** expert outlines in BBBC039 (200 images of U2OS cells) and BBBC038 (137 fluorescence images from many labs).
- **Matching:** a predicted and a true nucleus match when their overlap (IoU) is above 0.5. Precision, recall and **F1** count matches; **AP over IoU 0.5–0.95** also rewards accurate outlines.
- **Fair testing:** parameters were tuned on the training images only, and the test images were used once. 9 of BBBC039's 50 test images are in StarDist's training data, so they were excluded from the deep-learning comparison.
- **Headline results:**

  | Method | F1 on BBBC039 (41 clean test images) | F1 on BBBC038 (different labs) |
  |---|---|---|
  | Classical | 0.90 | 0.66 |
  | StarDist | 0.95 | 0.84 |
  | Cellpose-SAM | 0.96 | 0.89 |

  Accuracy drops on images unlike the ones a method was tuned or trained on. Always check the outlines on your own images.

## Check yourself

You understand the core of BioImage if you can answer these without looking:

1. Why does a single global threshold miss dim nuclei, and which preprocessing step helps with uneven illumination?
2. What is a seed in the watershed, and why do seeds come from the distance transform rather than from intensity?
3. Why is F1 at IoU > 0.5 not enough to say that the outlines are accurate? What does AP over 0.5–0.95 add?
4. Why must parameters be tuned on training images and not test images?
5. Why is integrated intensity, not mean intensity, used for DNA content? Why is the background measured locally?
6. A G2/G1 ratio of 2.5 appears with a warning. Name two possible causes.
7. Why was StarDist's score on BBBC039 computed on 41 test images rather than all 50?
8. Cellpose-SAM is the default. What does that choice cost, and when would you pick StarDist instead?
