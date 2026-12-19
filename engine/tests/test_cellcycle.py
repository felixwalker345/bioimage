"""Cell-cycle staging on synthetic DNA-content populations with known phase fractions.
These test that the code recovers what was put in; they say nothing about real cells."""

import numpy as np
import pytest

from bioimage_engine.cellcycle import normalise_per_image, stage, usable_mask


def population(n, f_g1, f_s, f_g2, cv=0.06, g1=1000.0, seed=0):
    rng = np.random.default_rng(seed)
    k = rng.multinomial(n, [f_g1, f_s, f_g2])
    s_true = rng.uniform(g1, 2 * g1, k[1])
    x = np.concatenate([rng.normal(g1, cv * g1, k[0]),
                        s_true * (1 + rng.normal(0, cv, k[1])),
                        rng.normal(2 * g1, 2 * cv * g1, k[2])])
    truth = np.array(["G1"] * k[0] + ["S"] * k[1] + ["G2/M"] * k[2])
    return x, truth


def test_recovers_peaks_and_fractions_of_a_cycling_population():
    x, truth = population(3000, 0.55, 0.25, 0.20)
    r, phases = stage(x)
    assert r.ok, r.warnings
    assert r.g1_peak == pytest.approx(1000, rel=0.03)
    assert r.g2_g1_ratio == pytest.approx(2.0, abs=0.05)
    assert r.g1_cv == pytest.approx(0.06, abs=0.015)
    assert r.fractions["G1"] == pytest.approx(0.55, abs=0.05)
    assert r.fractions["S"] == pytest.approx(0.25, abs=0.05)
    assert r.fractions["G2/M"] == pytest.approx(0.20, abs=0.05)
    assert (phases == truth).mean() > 0.8


def test_g2_arrested_population_is_not_mistaken_for_g1():
    # the tallest peak is G2/M here; the G1 peak at half its position must still be found
    x, _ = population(3000, 0.25, 0.10, 0.65)
    r, _ = stage(x)
    assert r.g1_peak == pytest.approx(1000, rel=0.05)
    assert r.fractions["G2/M"] == pytest.approx(0.65, abs=0.06)


def test_outliers_are_set_aside_and_flags_excluded():
    x, _ = population(1000, 0.6, 0.2, 0.2)
    x = np.concatenate([x, [50, 80, 120, 6000, 7000]])  # debris and clumps
    r, phases = stage(x)
    assert r.counts["sub-G1"] >= 3 and r.counts[">4N"] >= 2
    use = usable_mask([False] * len(x), [""] * (len(x) - 1) + ["large"])
    r2, phases2 = stage(x, use)
    assert r2.n_excluded == 1 and phases2[-1] == ""


def test_warnings_for_too_few_nuclei_and_no_peaks():
    x, _ = population(80, 0.6, 0.2, 0.2)
    r, _ = stage(x)
    assert not r.ok and any("fewer than" in w for w in r.warnings)
    r, phases = stage(np.array([1.0, 2.0]))
    assert not r.fractions and (phases == "").all()


def test_per_image_normalisation_puts_g1_at_one():
    a, _ = population(800, 0.6, 0.2, 0.2, g1=1000, seed=1)
    b, _ = population(800, 0.6, 0.2, 0.2, g1=5000, seed=2)  # brighter exposure
    ids = np.array(["a"] * len(a) + ["b"] * len(b))
    rel = normalise_per_image(np.concatenate([a, b]), ids, np.ones(len(ids), bool))
    assert np.median(rel[ids == "a"]) == pytest.approx(np.median(rel[ids == "b"]), rel=0.1)
    r, _ = stage(rel)
    assert r.g1_peak == pytest.approx(1.0, rel=0.05)
