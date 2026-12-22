"""Cell-cycle staging from DNA content (Phase 8).

Idea: a DNA stain such as Hoechst or DAPI binds DNA roughly in proportion to its
amount, so a nucleus's *integrated* (summed, background-subtracted) intensity is a
relative measure of its DNA content. In a growing population, cells in G1 have one
copy of the genome (2N), cells in G2 or mitosis two copies (4N), and cells in S phase
are in between. A histogram of DNA content therefore shows a G1 peak, a G2/M peak at
about twice its position, and S-phase cells between them. This is the same principle
as DNA-content flow cytometry (Krishan 1975; Darzynkiewicz 2010), applied to
images (Roukos et al. 2015).

What this module does, in order:
1. keeps nuclei that are fit for it (not cut by the border, no QC flag);
2. finds the G1 peak (and checks it is not really a G2 peak) with a kernel density
   estimate, and the G2/M peak near twice the G1 position;
3. estimates the G1 peak's width from its left flank, which S-phase cells do not reach;
4. counts nuclei far below G1 (sub-G1: fragments, apoptotic cells, poor segmentation)
   or far above G2/M (> 4N: polyploid cells, merged nuclei) and sets them aside;
5. fits a mixture model to the rest by maximum likelihood, in the spirit of the
   Dean-Jett model used for flow cytometry (Dean & Jett 1974): a Gaussian G1 peak, a
   Gaussian G2/M peak at r times its position with the same CV, and S-phase cells
   spread evenly in DNA content between the two peaks, blurred by the same CV. The
   fitted weights are the phase fractions; each nucleus is assigned the phase with the
   highest posterior probability;
6. warns whenever the histogram does not support staging (too few nuclei, no G2
   peak, peaks too wide, ratio far from 2).

Why a model and not just gates: simple gates (G1 = peak +- 2 SD and so on) count the
S-phase cells that fall inside the G1 or G2/M gates as G1 or G2/M. On synthetic
populations with a G1 CV of 8 %, gates under-estimated S by about 12 percentage points
(25 % true); the model removes most of that bias (VALIDATION.md). Per-nucleus calls
remain uncertain where the components overlap.

What it does *not* do: it cannot tell G2 from M, or a G2 nucleus from two merged G1
nuclei (the segmentation's QC flags remove some merges). The even-S assumption is an
approximation. Results are only as good as the stain's stoichiometry, an even
illumination, unsaturated pixels and whole-nucleus segmentation.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
from scipy.optimize import minimize
from scipy.signal import find_peaks
from scipy.stats import gaussian_kde

PHASES = ("sub-G1", "G1", "S", "G2/M", ">4N")
MIN_NUCLEI = 200  # below this, fractions are too uncertain to report without a warning
KDE_BANDWIDTH = 0.06  # scipy bw_method (relative to the SD); chosen on BBBC039 training images
GATE_SD = 2.0  # for the display gates of G1 and G2/M
OUTLIER_SD = 4.0  # sub-G1 below G1 - 4 SD, > 4N above G2 + 4 SD


@dataclass
class CellCycleResult:
    n_used: int
    n_excluded: int
    g1_peak: float | None = None
    g2_peak: float | None = None
    g2_g1_ratio: float | None = None
    g1_cv: float | None = None  # SD / mean of the G1 peak
    gates: dict[str, tuple[float, float]] = field(default_factory=dict)
    fractions: dict[str, float] = field(default_factory=dict)  # from the model fit
    counts: dict[str, int] = field(default_factory=dict)  # per-nucleus assignments
    model: dict[str, float] = field(default_factory=dict)  # fitted parameters
    warnings: list[str] = field(default_factory=list)
    ok: bool = False  # True only if no warning says staging is unreliable

    def to_dict(self) -> dict:
        return asdict(self)


def usable_mask(touches_border, qc_flags) -> np.ndarray:
    """Nuclei fit for DNA-content analysis: not cut by the image border and without
    QC flags (small = fragments or debris; large and irregular = possible merges;
    saturated = intensity no longer proportional to DNA)."""
    border = np.asarray(touches_border, bool)
    flags = np.asarray(["" if f is None or (isinstance(f, float) and np.isnan(f)) else str(f)
                        for f in qc_flags])
    return ~border & (flags == "")


def _kde(x: np.ndarray, grid: np.ndarray) -> np.ndarray:
    return gaussian_kde(x, bw_method=KDE_BANDWIDTH)(grid)


def _left_sd(grid: np.ndarray, dens: np.ndarray, peak_i: int) -> float:
    """SD of a peak from its left half-width at half maximum (HWHM / 1.1774)."""
    half = dens[peak_i] / 2
    i = peak_i
    while i > 0 and dens[i] > half:
        i -= 1
    if i == 0:
        return float("nan")
    # linear interpolation between grid[i] (below half) and grid[i+1] (above)
    x_half = grid[i] + (half - dens[i]) * (grid[i + 1] - grid[i]) / (dens[i + 1] - dens[i])
    return float((grid[peak_i] - x_half) / np.sqrt(2 * np.log(2)))


def stage(dna: np.ndarray, usable: np.ndarray | None = None) -> tuple[CellCycleResult, np.ndarray]:
    """Stage nuclei by DNA content.

    ``dna``: background-subtracted integrated intensity per nucleus (any linear unit).
    ``usable``: boolean mask of nuclei to use (see ``usable_mask``); others get "".
    Returns the summary and an array of phase names ("" for nuclei not used or when
    staging was not possible).
    """
    dna = np.asarray(dna, float)
    usable = np.ones(len(dna), bool) if usable is None else np.asarray(usable, bool)
    usable &= np.isfinite(dna) & (dna > 0)
    x = dna[usable]
    res = CellCycleResult(n_used=int(len(x)), n_excluded=int(len(dna) - len(x)))
    phases = np.full(len(dna), "", dtype=object)
    if len(x) < 30:
        res.warnings.append(f"Only {len(x)} usable nuclei: too few to find DNA-content peaks.")
        return res, phases
    if len(x) < MIN_NUCLEI:
        res.warnings.append(f"Only {len(x)} usable nuclei (fewer than {MIN_NUCLEI}): "
                            "phase fractions are rough; pool images with the same settings.")

    scale = np.median(x)
    xs = x / scale
    grid = np.linspace(0, min(np.quantile(xs, 0.995) * 1.2, 6), 1200)
    dens = _kde(xs, grid)
    peaks, _ = find_peaks(dens, prominence=0.05 * dens.max())
    if len(peaks) == 0:
        res.warnings.append("No peak in the DNA-content histogram.")
        return res, phases
    main = peaks[np.argmax(dens[peaks])]
    # the tallest peak is usually G1; if a clear peak sits near half of it, that is G1
    half = [p for p in peaks if 0.4 * grid[main] <= grid[p] <= 0.6 * grid[main]
            and dens[p] >= 0.25 * dens[main]]
    g1_i = half[0] if half else main
    g1 = grid[g1_i]
    g2_candidates = [p for p in peaks if 1.6 * g1 <= grid[p] <= 2.4 * g1]
    if g2_candidates:
        g2_i = max(g2_candidates, key=lambda p: dens[p])
        g2 = grid[g2_i]
    else:
        g2 = 2 * g1
        res.warnings.append("No G2/M peak found near twice the G1 position; G2/M gate placed "
                            "at 2x G1 (few G2/M cells, or the histogram is too noisy).")
    sd = _left_sd(grid, dens, g1_i)
    if not np.isfinite(sd) or sd <= 0:
        res.warnings.append("Could not measure the width of the G1 peak.")
        return res, phases
    ratio = g2 / g1
    cv = sd / g1
    # 4. set aside nuclei far outside both peaks
    lo_cut, hi_cut = g1 - OUTLIER_SD * sd, g2 + OUTLIER_SD * sd * ratio
    inside = (xs >= lo_cut) & (xs <= hi_cut)
    # 5. mixture model on the rest
    fit = fit_mixture(xs[inside], g1, ratio, cv)
    if fit is None:
        res.warnings.append("The mixture model did not converge.")
        return res, phases
    g1, ratio, cv = fit["g1"], fit["ratio"], fit["cv"]
    g2, sd = g1 * ratio, cv * g1
    res.g1_peak, res.g2_peak = float(g1 * scale), float(g2 * scale)
    res.g2_g1_ratio, res.g1_cv = float(ratio), float(cv)
    res.model = {"g1": float(g1 * scale), "ratio": float(ratio), "cv": float(cv),
                 "w_g1": fit["w"][0], "w_s": fit["w"][1], "w_g2": fit["w"][2]}
    staged = np.where(xs < lo_cut, "sub-G1", np.where(xs > hi_cut, ">4N", "")).astype(object)
    post = _posteriors(xs[inside], fit)
    staged[inside] = np.array(["G1", "S", "G2/M"])[np.argmax(post, axis=0)]
    phases[np.flatnonzero(usable)] = staged
    n_in = inside.sum()
    res.counts = {p: int((staged == p).sum()) for p in PHASES}
    res.fractions = {"sub-G1": float((xs < lo_cut).mean()),
                     "G1": float(fit["w"][0] * n_in / len(xs)),
                     "S": float(fit["w"][1] * n_in / len(xs)),
                     "G2/M": float(fit["w"][2] * n_in / len(xs)),
                     ">4N": float((xs > hi_cut).mean())}
    res.gates = {"sub-G1": (0.0, float(lo_cut * scale)),
                 "G1": (float((g1 - GATE_SD * sd) * scale), float((g1 + GATE_SD * sd) * scale)),
                 "G2/M": (float((g2 - GATE_SD * sd * ratio) * scale),
                          float((g2 + GATE_SD * sd * ratio) * scale)),
                 ">4N": (float(hi_cut * scale), float("inf"))}
    if not 1.75 <= ratio <= 2.25:
        res.warnings.append(f"Fitted G2/G1 ratio is {ratio:.2f}, not about 2: intensity may "
                            "not be proportional to DNA content (saturation, uneven "
                            "illumination, poor segmentation), or the peaks were misidentified.")
    if cv > 0.15:
        res.warnings.append(f"G1 peak is wide (CV {cv:.0%}): S phase cannot be separated "
                            "reliably from G1 and G2/M.")
    res.ok = not res.warnings
    return res, phases


_S_STEPS = 64


def _components(x: np.ndarray, g1: float, ratio: float, cv: float) -> np.ndarray:
    """Densities (3 x n) of the G1, S and G2/M components at x."""
    def normal(x, mu, sd):
        return np.exp(-0.5 * ((x - mu) / sd) ** 2) / (sd * np.sqrt(2 * np.pi))
    g2 = g1 * ratio
    t = g1 + (g2 - g1) * (np.arange(_S_STEPS) + 0.5) / _S_STEPS  # DNA content of S cells
    s_dens = normal(x[None, :], t[:, None], cv * t[:, None]).mean(axis=0)
    return np.vstack([normal(x, g1, cv * g1), s_dens, normal(x, g2, cv * g2)])


def _posteriors(x: np.ndarray, fit: dict) -> np.ndarray:
    comp = _components(x, fit["g1"], fit["ratio"], fit["cv"]) * np.asarray(fit["w"])[:, None]
    return comp / np.maximum(comp.sum(axis=0), 1e-300)


def fit_mixture(x: np.ndarray, g1: float, ratio: float, cv: float) -> dict | None:
    """Maximum-likelihood fit of the G1 / S / G2-M model (see module docstring).
    Parameters: G1 position, G2/G1 ratio (1.5-2.5), CV (1-40 %), and three weights
    (softmax, so they stay positive and sum to 1)."""
    def unpack(p):
        w = np.exp(p[3:] - p[3:].max())
        return p[0], 1.5 + 1.0 / (1 + np.exp(-p[1])), 0.01 + 0.39 / (1 + np.exp(-p[2])), w / w.sum()

    def nll(p):
        a, r, c, w = unpack(p)
        dens = (_components(x, a, r, c) * w[:, None]).sum(axis=0)
        return -np.sum(np.log(np.maximum(dens, 1e-300)))

    def logit(v, lo, span):
        q = np.clip((v - lo) / span, 1e-3, 1 - 1e-3)
        return np.log(q / (1 - q))

    p0 = np.array([g1, logit(ratio, 1.5, 1.0), logit(cv, 0.01, 0.39), 0.0, -0.5, -0.5])
    best = minimize(nll, p0, method="Nelder-Mead",
                    options={"maxiter": 4000, "xatol": 1e-4, "fatol": 1e-4})
    if not np.isfinite(best.fun):
        return None
    a, r, c, w = unpack(best.x)
    return {"g1": float(a), "ratio": float(r), "cv": float(c), "w": [float(v) for v in w],
            "converged": bool(best.success)}


def normalise_per_image(dna: np.ndarray, image_ids: np.ndarray, usable: np.ndarray) -> np.ndarray:
    """Divide each image's DNA content by that image's G1 peak, so images taken with
    different exposure can be pooled; images whose G1 peak cannot be found get NaN.
    In the result, G1 is 1.0 and G2/M about 2.0 ("relative DNA content, G1 = 1")."""
    dna = np.asarray(dna, float)
    image_ids = np.asarray(image_ids)
    out = np.full(len(dna), np.nan)
    for img in np.unique(image_ids):
        sel = image_ids == img
        r, _ = stage(dna[sel], usable[sel])
        if r.g1_peak:
            out[sel] = dna[sel] / r.g1_peak
    return out


def model_curves(result: CellCycleResult, n_points: int = 300) -> dict[str, list[float]]:
    """The fitted G1, S and G2/M densities, in the same units as the DNA content, scaled
    so that their sum integrates to the fraction of nuclei inside the fitted range.
    Multiply by (number of usable nuclei x histogram bin width) to overlay on counts."""
    if not result.model:
        return {}
    m = result.model
    g1, ratio, cv = m["g1"], m["ratio"], m["cv"]
    x = np.linspace(0, g1 * ratio * (1 + 5 * cv) + g1 * 0.5, n_points)
    inside = 1.0 - result.fractions["sub-G1"] - result.fractions[">4N"]
    comp = _components(x / g1, 1.0, ratio, cv) / g1  # densities in the original unit
    w = np.array([m["w_g1"], m["w_s"], m["w_g2"]])[:, None] * inside
    curves = comp * w
    return {"x": x.tolist(), "G1": curves[0].tolist(), "S": curves[1].tolist(),
            "G2/M": curves[2].tolist()}
