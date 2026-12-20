"""Sample-size note by simulation for the Tier 1 known-item study. SIMULATED DATA ONLY.

Adapted from /Users/pankajupadhyay/Research/ir010-retrieval-substudy/analysis/power_simulation.py
(same latent model). Changes: the outcome is the reciprocal rank with a cutoff of 10 (rank beyond 10
scores 0), n is fixed at 150, and the output is the smallest true difference in MRR@10 that is
detected with 80% probability.

Latent model, one question q and two systems (general g, biomedical b):
    u_g = mu + a_q + sd_qs * e1 + sd_e * e2
    u_b = mu + a_q + beta + sd_qs * e3 + sd_e * e4        a_q, e* ~ N(0, 1), independent
    rank = 1 if u >= 0, else ceil(exp(-u));  RR@10 = 1 / rank if rank <= 10, else 0
    d_q = RR@10_b - RR@10_g
mu sets the general system's MRR@10. sd_qs sets how alike the two systems are on a question
(small sd_qs = systems agree = smaller variance of d). beta is the true latent benefit.

Test in the main loop: two-sided paired t-test at 5% on d (fast). A separate check compares it with
the planned sign-flip randomisation test on a subset. Seed fixed.

Run:  .venv/bin/python analysis/sample_size_simulation.py > analysis/sample_size_simulation_output.txt
"""
import json
import sys

import numpy as np
from scipy import stats

SEED = 20261218
N = 150
NSIM = 4000
ALPHA = 0.05
SD_E = 0.3
BETAS = [0.0, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.5, 0.6, 0.8]


def rr10(u):
    rank = np.where(u >= 0, 1.0, np.ceil(np.exp(-np.minimum(u, 0))))
    return np.where(rank <= 10, 1.0 / rank, 0.0)


def draw(rng, mu, beta, sd_qs, shape):
    a = rng.standard_normal(shape)
    ug = mu + a + sd_qs * rng.standard_normal(shape) + SD_E * rng.standard_normal(shape)
    ub = mu + a + beta + sd_qs * rng.standard_normal(shape) + SD_E * rng.standard_normal(shape)
    return rr10(ug), rr10(ub)


def mu_for_mrr(rng, target, sd_qs):
    lo, hi = -6.0, 4.0
    for _ in range(40):
        mid = (lo + hi) / 2
        g, _ = draw(np.random.default_rng(1), mid, 0.0, sd_qs, 200000)
        if g.mean() < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def signflip_p(d, rng, flips=2000):
    obs = abs(d.sum())
    signs = rng.choice([-1.0, 1.0], size=(flips, d.size))
    with np.errstate(all="ignore"):  # numpy 2.0 on Apple Silicon prints spurious matmul warnings
        sums = signs @ d
    return (1 + np.sum(np.abs(sums) >= obs - 1e-12)) / (flips + 1)


def main():
    rng = np.random.default_rng(SEED)
    out = {"seed": SEED, "n": N, "nsim": NSIM, "alpha": ALPHA, "rows": [], "mdd": [], "signflip_check": []}
    print("Tier 1 sample-size simulation. SIMULATED DATA ONLY. seed=%d n=%d studies per cell=%d alpha=%.2f two-sided"
          % (SEED, N, NSIM, ALPHA))
    print("numpy %s, python %s" % (np.__version__, sys.version.split()[0]))
    print()
    print("TABLE 1. Power of the paired test on RR@10 differences at n = 150.")
    print("general_MRR@10 sd_qs corr_RR  beta | true_diff_MRR@10  sd_of_d  share_d_nonzero | power")
    for target in (0.30, 0.50, 0.70):
        for sd_qs in (0.5, 0.8):
            mu = mu_for_mrr(rng, target, sd_qs)
            curve = []
            for beta in BETAS:
                g, b = draw(rng, mu, beta, sd_qs, 400000)
                d = b - g
                truth, sd_d, nz = float(d.mean()), float(d.std()), float((d != 0).mean())
                corr = float(np.corrcoef(g, b)[0, 1])
                g, b = draw(rng, mu, beta, sd_qs, (NSIM, N))
                dd = b - g
                t = dd.mean(axis=1) / (dd.std(axis=1, ddof=1) / np.sqrt(N) + 1e-300)
                p = 2 * stats.t.sf(np.abs(t), N - 1)
                power = float((p < ALPHA).mean())
                curve.append((truth, power))
                out["rows"].append({"general_mrr10": target, "sd_qs": sd_qs, "corr_rr": corr, "beta": beta,
                                    "true_diff": truth, "sd_d": sd_d, "share_nonzero": nz, "power": power})
                print("%14.2f %5.1f %7.2f %5.2f | %16.3f %8.3f %16.2f | %.2f"
                      % (target, sd_qs, corr, beta, truth, sd_d, nz, power))
            mdd = None
            for (t0, p0), (t1, p1) in zip(curve, curve[1:]):
                if p0 < 0.80 <= p1:
                    mdd = t0 + (0.80 - p0) * (t1 - t0) / (p1 - p0)
                    break
            out["mdd"].append({"general_mrr10": target, "sd_qs": sd_qs, "difference_detected_with_80pct_power": mdd})
    print()
    print("TABLE 2. Smallest true difference in MRR@10 detected with 80% power at n = 150 (linear interpolation).")
    print("general_MRR@10 sd_qs | detectable difference in MRR@10")
    for r in out["mdd"]:
        print("%14.2f %5.1f | %s" % (r["general_mrr10"], r["sd_qs"],
                                     "%.3f" % r["difference_detected_with_80pct_power"]
                                     if r["difference_detected_with_80pct_power"] is not None else "not reached in grid"))
    print()
    print("TABLE 3. Check: paired t-test against the planned sign-flip test (2,000 flips), 500 studies per row.")
    print("general_MRR@10 sd_qs beta | reject_t reject_signflip")
    for target, sd_qs, beta in ((0.50, 0.5, 0.0), (0.50, 0.8, 0.0), (0.30, 0.8, 0.0), (0.50, 0.5, 0.25), (0.50, 0.8, 0.35)):
        mu = mu_for_mrr(rng, target, sd_qs)
        g, b = draw(rng, mu, beta, sd_qs, (500, N))
        dd = b - g
        t = dd.mean(axis=1) / (dd.std(axis=1, ddof=1) / np.sqrt(N) + 1e-300)
        rt = float((2 * stats.t.sf(np.abs(t), N - 1) < ALPHA).mean())
        rs = float(np.mean([signflip_p(row, rng) < ALPHA for row in dd]))
        out["signflip_check"].append({"general_mrr10": target, "sd_qs": sd_qs, "beta": beta, "reject_t": rt, "reject_signflip": rs})
        print("%14.2f %5.1f %4.2f | %8.3f %15.3f" % (target, sd_qs, beta, rt, rs))
    with open("analysis/sample_size_simulation_results.json", "w") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
