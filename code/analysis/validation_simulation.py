"""Validation of the statistical procedures after the round 1 critiques. SIMULATED DATA ONLY.

No question, corpus text or retrieval result is read by this script.

Part A  False-positive rate and interval coverage for a paired mean difference in RR@10 when the true
        mean is zero but the distribution is not symmetric (the critiques' main statistical point).
        Tests: sign-flip, paired t, studentised bootstrap. Intervals: percentile, BCa, studentised.
Part B  Fixed sequence against Holm over four correlated language conditions.
Part C  Interaction: the draft's within-question permutation test against a joint sign-flip Wald test
        of three contrasts, when means are equal and variances are not.

Part D  Area-stratified resampling (15 areas, about 10 questions each) against unstratified resampling
        for the studentised bootstrap, with areas that differ in difficulty and in the true difference.

Part E  The bounded-difference (Hoeffding) interval on the Part A scenarios.

Run:  .venv/bin/python analysis/validation_simulation.py > analysis/validation_simulation_output.txt
"""
import json
import sys

import numpy as np
from scipy import stats

SEED = 20261229
N = 150
ALPHA = 0.05
Z = 1.959964
SD_E = 0.3
np.seterr(all="ignore")


# ---------- Part A ----------

def discrete(values, probs):
    v, p = np.array(values, float), np.array(probs, float)
    assert abs(p.sum() - 1) < 1e-12
    return lambda rng, shape: rng.choice(v, size=shape, p=p), float((v * p).sum())


def rr10(u):
    rank = np.where(u >= 0, 1.0, np.ceil(np.exp(-np.minimum(u, 0))))
    return np.where(rank <= 10, 1.0 / rank, 0.0)


def latent(mu, beta, sd_qs):
    def f(rng, shape):
        a = rng.standard_normal(shape)
        ug = mu + a + sd_qs * rng.standard_normal(shape) + SD_E * rng.standard_normal(shape)
        ub = mu + a + beta + sd_qs * rng.standard_normal(shape) + SD_E * rng.standard_normal(shape)
        return rr10(ub) - rr10(ug)
    truth = float(f(np.random.default_rng(7), 4000000).mean()) if beta else 0.0
    return f, truth


def part_a_scenarios():
    s = {}
    s["A1 symmetric, latent model, mean 0"] = latent(0.0, 0.0, 0.8)
    s["A2 skewed: +0.8 (p .20), -0.2 (p .80), mean 0"] = discrete([0.8, -0.2], [0.2, 0.8])
    s["A3 many zeros: 0 (p .70), +0.9 (p .03), -0.1 (p .27), mean 0"] = discrete([0, 0.9, -0.1], [0.70, 0.03, 0.27])
    s["A4 rare large: +1 (p .02), -0.05 (p .40), 0 (p .58), mean 0"] = discrete([1.0, -0.05, 0.0], [0.02, 0.40, 0.58])
    s["A5 rarer large: +1 (p .01), -0.025 (p .40), 0 (p .59), mean 0"] = discrete([1.0, -0.025, 0.0], [0.01, 0.40, 0.59])
    s["A6 adversarial (critique): +1/90 (p 90/91), -1 (p 1/91), mean 0"] = discrete([1 / 90, -1.0], [90 / 91, 1 / 91])
    s["A7 latent model, true difference > 0"] = latent(0.0, 0.25, 0.8)
    s["A8 skewed, true difference +0.05: +0.8 (p .25), -0.2 (p .75)"] = discrete([0.8, -0.2], [0.25, 0.75])
    return s


def one_study(d, rng, truth, flips=2000, boots=999):
    n = d.size
    mean, sd = d.mean(), d.std(ddof=1)
    # sign-flip on the sum
    signs = rng.integers(0, 2, size=(flips, n)) * 2.0 - 1.0
    p_flip = (1 + np.sum(np.abs(signs @ d) >= abs(d.sum()) - 1e-12)) / (flips + 1)
    # t
    if sd == 0:
        p_t = 1.0 if mean == 0 else 0.0
    else:
        p_t = 2 * stats.t.sf(abs(mean) / (sd / np.sqrt(n)), n - 1)
    # bootstrap
    idx = rng.integers(0, n, size=(boots, n))
    bs = d[idx]
    bm = bs.mean(axis=1)
    bsd = bs.std(axis=1, ddof=1)
    srt = np.sort(bm)
    lo_i, hi_i = int(np.floor(0.025 * (boots + 1))) - 1, int(np.ceil(0.975 * (boots + 1))) - 1
    pct = (srt[lo_i], srt[hi_i])
    # studentised
    if sd == 0:
        stu = (mean, mean)
    else:
        ok = bsd > 0
        tstar = np.where(ok, (bm - mean) / (np.where(ok, bsd, 1) / np.sqrt(n)), np.where(bm > mean, np.inf, np.where(bm < mean, -np.inf, 0.0)))
        ts = np.sort(tstar)
        stu = (mean - ts[hi_i] * sd / np.sqrt(n), mean - ts[lo_i] * sd / np.sqrt(n))
    # BCa
    below = np.mean(bm < mean)
    if below in (0.0, 1.0) or sd == 0:
        bca = pct
    else:
        z0 = stats.norm.ppf(below)
        jk = (d.sum() - d) / (n - 1)
        num, den = np.sum((jk.mean() - jk) ** 3), 6 * np.sum((jk.mean() - jk) ** 2) ** 1.5
        a = num / den if den > 0 else 0.0
        ends = []
        for z in (-Z, Z):
            lev = stats.norm.cdf(z0 + (z0 + z) / (1 - a * (z0 + z)))
            ends.append(srt[min(boots - 1, max(0, int(np.ceil(lev * boots)) - 1))])
        bca = tuple(ends)
    cover = lambda iv: iv[0] <= truth <= iv[1]
    return (p_flip < ALPHA, p_t < ALPHA, not (stu[0] <= 0 <= stu[1]), cover(pct), cover(bca), cover(stu))


def part_a(rng, nsim, out):
    print("PART A. n = %d, %d simulated studies per row. Nominal: rejection 0.050 when the mean is 0, coverage 0.950." % (N, nsim))
    print("Monte Carlo standard error of a rate near 0.05 is about %.4f." % np.sqrt(0.05 * 0.95 / nsim))
    print("%-66s | reject: flip     t  boot-t | cover: pct   BCa boot-t" % "scenario")
    for name, (gen, truth) in part_a_scenarios().items():
        res = np.array([one_study(gen(rng, N), rng, truth) for _ in range(nsim)], float).mean(axis=0)
        out["A"].append({"scenario": name, "true_mean": truth, "reject_signflip": res[0], "reject_t": res[1],
                         "reject_boot_t": res[2], "cover_percentile": res[3], "cover_bca": res[4], "cover_boot_t": res[5]})
        print("%-66s |       %.3f %.3f  %.3f |      %.3f %.3f  %.3f" % ((name,) + tuple(res)))
    print()


# ---------- Parts B and C: four language conditions ----------

LANGS = ["HINGLISH", "HI-ROM", "HI-DEV", "EN"]          # the draft's fixed order


def four_lang(rng, nsim, mus, betas, sd_qs, sd_lang=0.6):
    """d[sim, question, language]. A question effect shared by languages, plus a language-specific one."""
    a = rng.standard_normal((nsim, N, 1))
    al = sd_lang * rng.standard_normal((nsim, N, 4))
    mu, be, sq = np.array(mus), np.array(betas), np.array(sd_qs)
    ug = mu + a + al + sq * rng.standard_normal((nsim, N, 4)) + SD_E * rng.standard_normal((nsim, N, 4))
    ub = mu + be + a + al + sq * rng.standard_normal((nsim, N, 4)) + SD_E * rng.standard_normal((nsim, N, 4))
    return rr10(ub) - rr10(ug)


def t_p(d):
    m, s = d.mean(axis=1), d.std(axis=1, ddof=1)
    return 2 * stats.t.sf(np.abs(m) / (s / np.sqrt(d.shape[1]) + 1e-300), d.shape[1] - 1)


def part_b(rng, nsim, out):
    print("PART B. Fixed sequence (HINGLISH, HI-ROM, HI-DEV, EN) against Holm. %d studies per row. Paired t p-values" % nsim)
    print("(Part A shows the t and sign-flip tests reject at nearly the same rate). Share of studies with a formal rejection.")
    mus = [0.0, -1.6, -0.3, 0.3]          # general model: Hinglish middling, Romanised Hindi near floor, English easiest
    sq = [0.8, 0.8, 0.8, 0.8]
    cases = {
        "B0 no true difference anywhere": [0, 0, 0, 0],
        "B1 same latent benefit in all four": [0.3, 0.3, 0.3, 0.3],
        "B2 benefit in HI-DEV and EN only": [0, 0, 0.35, 0.35],
        "B3 benefit in HINGLISH only": [0.35, 0, 0, 0],
        "B4 benefit in all but HINGLISH": [0, 0.35, 0.35, 0.35],
    }
    print("%-38s | rule   | HINGLISH HI-ROM HI-DEV     EN | any false rejection" % "case")
    for name, betas in cases.items():
        d = four_lang(rng, nsim, mus, betas, sq)
        p = np.stack([t_p(d[:, :, j]) for j in range(4)], axis=1)
        sig = p < ALPHA
        fixed = np.cumprod(sig, axis=1).astype(bool)
        order = np.argsort(p, axis=1)
        ps = np.take_along_axis(p, order, axis=1)
        step = np.cumprod(ps < ALPHA / (4 - np.arange(4)), axis=1).astype(bool)
        holm = np.zeros_like(step)
        np.put_along_axis(holm, order, step, axis=1)
        null = np.array(betas) == 0
        for rule, r in (("fixed", fixed), ("Holm", holm)):
            fw = float(r[:, null].any(axis=1).mean()) if null.any() else float("nan")
            out["B"].append({"case": name, "rule": rule, "reject": dict(zip(LANGS, map(float, r.mean(axis=0)))), "fwer": fw})
            print("%-38s | %-6s |    %.3f  %.3f  %.3f  %.3f | %s" % ((name, rule) + tuple(r.mean(axis=0)) + ("%.3f" % fw if null.any() else "n/a",)))
    print()


def perm_q_p(d, rng, reps=1000):
    """Draft test: permute the four differences within each question; Q = sum of squared deviations of the four means."""
    q = lambda x: ((x.mean(axis=-2) - x.mean(axis=(-2, -1))[..., None]) ** 2).sum(axis=-1)
    obs = q(d)
    keys = rng.random((reps,) + d.shape)
    perm = np.take_along_axis(np.broadcast_to(d, keys.shape), np.argsort(keys, axis=-1), axis=-1)
    return (1 + np.sum(q(perm) >= obs - 1e-12)) / (reps + 1)


def wald_flip_p(d, rng, reps=1000):
    """Revised test: three contrasts per question; W = cbar' S0^+ cbar with S0 about zero; whole-vector sign flips."""
    c = np.stack([d[:, 2] - d[:, 3], d[:, 1] - d[:, 2], d[:, 0] - d[:, 1]], axis=1)   # HI-DEV-EN, HI-ROM-HI-DEV, HINGLISH-HI-ROM
    s0 = c.T @ c / c.shape[0]
    if not np.any(s0):
        return 1.0
    inv = np.linalg.pinv(s0, rcond=1e-10, hermitian=True)
    w = lambda cb: np.einsum("...i,ij,...j->...", cb, inv, cb)
    signs = rng.integers(0, 2, size=(reps, c.shape[0])) * 2.0 - 1.0
    return (1 + np.sum(w(signs @ c / c.shape[0]) >= w(c.mean(axis=0)) - 1e-12)) / (reps + 1)


def part_c(rng, nsim, out):
    print("PART C. Interaction tests. %d studies per row. Share rejecting at 0.05." % nsim)
    print("%-64s | draft permutation | joint sign-flip Wald" % "case")
    skew, _ = discrete([0.8, -0.2], [0.2, 0.8])
    cases = [
        ("C1 equal means (all 0), same spread in every language", ([0, 0, 0, 0], [0, 0, 0, 0], [0.8] * 4), None),
        ("C2 equal means (all 0), very different spread and zeros", ([0.0, -2.2, -0.3, 0.8], [0, 0, 0, 0], [1.2, 0.8, 0.8, 0.3]), None),
        ("C3 equal means (all 0), one language skewed (A2), others symmetric", ([0.0, -1.6, -0.3, 0.3], [0, 0, 0, 0], [0.8] * 4), "skew"),
        ("C4 unequal means: benefit in HI-DEV and EN only", ([0.0, -1.6, -0.3, 0.3], [0, 0, 0.35, 0.35], [0.8] * 4), None),
        ("C5 unequal means: benefit in HINGLISH only", ([0.0, -1.6, -0.3, 0.3], [0.35, 0, 0, 0], [0.8] * 4), None),
    ]
    for name, (mus, betas, sq), mod in cases:
        d = four_lang(rng, nsim, mus, betas, sq)
        if mod == "skew":
            d[:, :, 0] = skew(rng, (nsim, N))
        r1 = float(np.mean([perm_q_p(d[k], rng) < ALPHA for k in range(nsim)]))
        r2 = float(np.mean([wald_flip_p(d[k], rng) < ALPHA for k in range(nsim)]))
        out["C"].append({"case": name, "reject_draft_permutation": r1, "reject_joint_signflip_wald": r2})
        print("%-64s |             %.3f |                %.3f" % (name, r1, r2))
    print()

# ---------- Part D: stratified studentised bootstrap ----------

def strat_boot_t(groups, rng, boots=999):
    """groups: list of 1-D arrays, one per area. Estimate = mean of area means. Returns (estimate, lo, hi)."""
    h = len(groups)
    means = np.array([g.mean() for g in groups])
    var = sum(g.var(ddof=1) / g.size for g in groups) / h ** 2
    est, se = means.mean(), np.sqrt(var)
    bm, bv = np.zeros(boots), np.zeros(boots)
    for g in groups:
        x = g[rng.integers(0, g.size, size=(boots, g.size))]
        bm += x.mean(axis=1) / h
        bv += x.var(axis=1, ddof=1) / g.size / h ** 2
    bse = np.sqrt(bv)
    if se == 0:
        return est, est, est
    ok = bse > 0
    t = np.where(ok, (bm - est) / np.where(ok, bse, 1), np.where(bm > est, np.inf, np.where(bm < est, -np.inf, 0.0)))
    ts = np.sort(t)
    lo_i, hi_i = int(np.floor(0.025 * (boots + 1))) - 1, int(np.ceil(0.975 * (boots + 1))) - 1
    return est, est - ts[hi_i] * se, est - ts[lo_i] * se


def unstrat_boot_t(d, rng, boots=999):
    return strat_boot_t([d], rng, boots)


def part_d(rng, nsim, out):
    print("PART D. Studentised bootstrap: stratified by area against unstratified. %d studies per row." % nsim)
    print("Rejection = interval excludes 0. Coverage is of the true equal-area-weighted mean.")
    print("%-70s | stratified: reject cover | unstratified: reject cover" % "case")
    skew3, _ = discrete([0, 0.9, -0.1], [0.70, 0.03, 0.27])
    skew4, _ = discrete([1.0, -0.05, 0.0], [0.02, 0.40, 0.58])
    area_mu = np.linspace(-1.2, 1.2, 15)
    def lat(beta_by_area, sizes):
        def gen():
            gs = []
            for h, nh in enumerate(sizes):
                f, _ = latent_fast(area_mu[h], beta_by_area[h], 0.8)
                gs.append(f(rng, nh))
            return gs
        return gen
    def truth_lat(beta_by_area):
        r = np.random.default_rng(11)
        return float(np.mean([latent_fast(area_mu[h], beta_by_area[h], 0.8)[0](r, 400000).mean() for h in range(15)]))
    ten = [10] * 15
    uneven = [10] * 9 + [9] * 3 + [8] * 2 + [7]
    cases = [
        ("D1 areas differ in difficulty, no difference anywhere, 10 per area", lat([0] * 15, ten), 0.0),
        ("D2 same, uneven areas (7 to 10 per area)", lat([0] * 15, uneven), 0.0),
        ("D3 true benefit in 5 of 15 areas, 10 per area", lat([0.6] * 5 + [0] * 10, ten), truth_lat([0.6] * 5 + [0] * 10)),
        ("D4 many zeros (A3), mean 0, 10 per area", lambda: [skew3(rng, 10) for _ in range(15)], 0.0),
        ("D5 rare large (A4), mean 0, 10 per area", lambda: [skew4(rng, 10) for _ in range(15)], 0.0),
    ]
    for name, gen, truth in cases:
        r = np.zeros(4)
        for _ in range(nsim):
            gs = gen()
            _, lo, hi = strat_boot_t(gs, rng)
            _, lo2, hi2 = unstrat_boot_t(np.concatenate(gs), rng)
            r += [not (lo <= 0 <= hi), lo <= truth <= hi, not (lo2 <= 0 <= hi2), lo2 <= truth <= hi2]
        r /= nsim
        out["D"].append({"case": name, "true_mean": truth, "strat_reject": r[0], "strat_cover": r[1], "unstrat_reject": r[2], "unstrat_cover": r[3]})
        print("%-70s |              %.3f %.3f |                %.3f %.3f" % ((name,) + tuple(r)))
    print()


def latent_fast(mu, beta, sd_qs):
    def f(rng, shape):
        a = rng.standard_normal(shape)
        ug = mu + a + sd_qs * rng.standard_normal(shape) + SD_E * rng.standard_normal(shape)
        ub = mu + a + beta + sd_qs * rng.standard_normal(shape) + SD_E * rng.standard_normal(shape)
        return rr10(ub) - rr10(ug)
    return f, None

# ---------- Part E: bounded-difference (Hoeffding) interval ----------

def part_e(rng, nsim, out):
    half = float(np.sqrt(2 * np.log(40) / N))
    print("PART E. Bounded-difference (Hoeffding) 95%% interval, half-width %.4f at n = %d. %d studies per row." % (half, N, nsim))
    print("%-66s | excludes 0 | covers the true mean" % "scenario")
    for name, (gen, truth) in part_a_scenarios().items():
        m = gen(rng, (nsim, N)).mean(axis=1)
        r, c = float((np.abs(m) > half).mean()), float((np.abs(m - truth) <= half).mean())
        out["E"].append({"scenario": name, "true_mean": truth, "excludes_zero": r, "covers": c})
        print("%-66s |      %.3f |               %.3f" % (name, r, c))
    print()


def main():
    rng = np.random.default_rng(SEED)
    out = {"seed": SEED, "n": N, "A": [], "B": [], "C": [], "D": [], "E": []}
    print("Tier 1 validation simulation. SIMULATED DATA ONLY. seed=%d numpy %s python %s" % (SEED, np.__version__, sys.version.split()[0]))
    print()
    part_a(rng, 4000, out)
    part_b(rng, 20000, out)
    part_c(rng, 2000, out)
    part_d(rng, 4000, out)
    part_e(rng, 20000, out)
    with open("analysis/validation_simulation_results.json", "w") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
