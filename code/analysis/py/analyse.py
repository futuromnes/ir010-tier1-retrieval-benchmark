#!/usr/bin/env python3
"""IR-010 Tier 1: reference statistical implementation (Python).

Written from docs/04_statistical_specification_v1.0.md, sections 3 to 9, 12, 13, 15.

    analyse.py <input_dir> <output_dir>

Reads the files of specification section 15 and writes per_query.tsv and
results.json. Key names are documented in results_schema.md.
"""
import gzip
import json
import math
import os
import sys
import time

import numpy as np
from scipy.special import ndtr, ndtri
from scipy.stats import rankdata

LANGS = ["HINGLISH", "HI-ROM", "HI-DEV", "EN"]
VARIANTS = ["BM25", "E5", "BGE", "GEN-Q8", "GEN-BF16", "BIO-Q8", "BIO-BF16"]
INDEXES = ["TA", "A"]
METRICS = ["rr10", "hit1", "hit5", "hit10", "rruncut"]
VERSIONS = ["expected", "identifier", "best", "worst"]
B_SPEC = 99999

SEED_BOOT = 20261220
SEED_SIGN_S2 = 20261227
SEED_SIGN_S10 = 20261221
SEED_X = {"X1": 20261230, "X2": 20261231, "X5": 20261232, "X6": 20261233, "X7": 20261234}

ST_OK = "ok"
ST_ZERO = "degenerate: V = 0 and D = 0"
ST_NC = "not computable: no variation within areas"
ST_NOVAR = "no variation"
LN40 = 3.688879454
NEAR = 1e-9

MASK = (1 << 64) - 1
GAMMA = 0x9E3779B97F4A7C15
MUL1 = 0xBF58476D1CE4E5B9
MUL2 = 0x94D049BB133111EB


class Fault(Exception):
    """An input fault in the sense of specification section 9."""


class NotRun(Exception):
    """A variant needed by an analysis has no score file."""


# ----------------------------------------------------------------------------
# Section 13: SplitMix64
# ----------------------------------------------------------------------------

class SplitMix64:
    def __init__(self, seed):
        self.state = seed & MASK

    def next(self):
        self.state = (self.state + GAMMA) & MASK
        z = self.state
        z = ((z ^ (z >> 30)) * MUL1) & MASK
        z = ((z ^ (z >> 27)) * MUL2) & MASK
        return z ^ (z >> 31)

    def block(self, k):
        """The next k outputs as a uint64 array (same values as k calls of next())."""
        ks = np.arange(1, k + 1, dtype=np.uint64)
        z = np.uint64(self.state) + ks * np.uint64(GAMMA)
        z = (z ^ (z >> np.uint64(30))) * np.uint64(MUL1)
        z = (z ^ (z >> np.uint64(27))) * np.uint64(MUL2)
        z = z ^ (z >> np.uint64(31))
        self.state = (self.state + k * GAMMA) & MASK
        return z


def check_splitmix():
    checks = {0: [16294208416658607535, 7960286522194355700, 487617019471545679],
              20261220: [12676541181996909684, 7850112793793514625, 6678593452372236451]}
    for seed, want in checks.items():
        r = SplitMix64(seed)
        got = [r.next() for _ in range(3)]
        r2 = SplitMix64(seed)
        got2 = [int(v) for v in r2.block(3)]
        if got != want or got2 != want or r.state != r2.state:
            raise SystemExit("ABORT: SplitMix64 check values of section 13 failed for seed %d" % seed)


def draw_index(next_u, size):
    """One index from 0 to size - 1 by the rejection rule of section 13."""
    limit = size * ((1 << 64) // size)
    while True:
        u = next_u()
        if u < limit:
            return u % size


def draw_indices_slow(rng, nsamples, sizes):
    n = sum(sizes)
    out = np.empty((nsamples, n), dtype=np.int32)
    for s in range(nsamples):
        j = 0
        for size in sizes:
            for _ in range(size):
                out[s, j] = draw_index(rng.next, size)
                j += 1
    return out


def draw_indices(rng, nsamples, sizes, chunk=20000):
    """nsamples x sum(sizes) local indices; sample by sample, area by area,
    position by position, from one continuing stream. Vectorised; falls back
    to the scalar loop if any output would be rejected."""
    n = sum(sizes)
    pattern = np.concatenate([np.full(s, s, dtype=np.uint64) for s in sizes])
    lims = np.concatenate([np.full(s, s * ((1 << 64) // s), dtype=object) for s in sizes])
    check_cols = np.array([int(l) < (1 << 64) for l in lims])
    lim_u = np.array([int(l) if int(l) < (1 << 64) else 0 for l in lims], dtype=np.uint64)
    saved = rng.state
    out = np.empty((nsamples, n), dtype=np.int32)
    ok = True
    for start in range(0, nsamples, chunk):
        k = min(chunk, nsamples - start)
        u = rng.block(k * n).reshape(k, n)
        if check_cols.any() and (u[:, check_cols] >= lim_u[check_cols]).any():
            ok = False
            break
        out[start:start + k] = u % pattern
    if not ok:
        rng.state = saved
        out = draw_indices_slow(rng, nsamples, sizes)
    return out


def sign_matrix(seed, n, nvec):
    """nvec x n matrix of +1 / -1 (float64) by section 13."""
    rng = SplitMix64(seed)
    k = (n + 63) // 64
    u = rng.block(nvec * k).reshape(nvec, k)
    S = np.empty((nvec, n))
    one = np.uint64(1)
    for i in range(n):
        S[:, i] = ((u[:, i // 64] >> np.uint64(i % 64)) & one).astype(np.float64) * 2.0 - 1.0
    return S


# ----------------------------------------------------------------------------
# Sections 3 and 4: rank of the target, tie versions, per-query metrics
# ----------------------------------------------------------------------------

def rank_gmb(scores, ids_int, tcol):
    s = scores[tcol]
    g = int(np.count_nonzero(scores > s))
    eq = scores == s
    m = int(np.count_nonzero(eq)) - 1
    b = int(np.count_nonzero(eq & (ids_int < ids_int[tcol])))
    return g, m, b


def f_metric(name, r):
    if name == "rr10":
        return 1.0 / r if r <= 10 else 0.0
    if name == "rruncut":
        return 1.0 / r
    k = {"hit1": 1, "hit5": 5, "hit10": 10}[name]
    return 1.0 if r <= k else 0.0


def metric_versions(g, m, b, not_retrieved=False):
    """dict metric -> dict version -> value. Expected = mean of f over ranks
    g+1 .. g+m+1, summed in ascending rank order then divided by m+1."""
    out = {}
    for name in METRICS:
        if not_retrieved:
            out[name] = {v: 0.0 for v in VERSIONS}
            continue
        hi = g + m + 1
        if name == "rr10":
            tot = 0.0
            for r in range(g + 1, min(10, hi) + 1):
                tot += 1.0 / r
            exp = tot / (m + 1)
        elif name == "rruncut":
            tot = 0.0
            for r in range(g + 1, hi + 1):
                tot += 1.0 / r
            exp = tot / (m + 1)
        else:
            k = {"hit1": 1, "hit5": 5, "hit10": 10}[name]
            exp = max(0, min(k, hi) - g) / (m + 1)
        out[name] = {"expected": exp,
                     "identifier": f_metric(name, g + 1 + b),
                     "best": f_metric(name, g + 1),
                     "worst": f_metric(name, g + m + 1)}
    return out


# ----------------------------------------------------------------------------
# Section 1: estimand
# ----------------------------------------------------------------------------

def area_mean_var(v):
    """Area mean and sample variance (divisor n_h - 1). If every value of the
    area is identical the mean is that value and the variance is exactly 0."""
    nh = len(v)
    if np.all(v == v[0]):
        return float(v[0]), 0.0
    tot = 0.0
    for val in v.tolist():          # the sum in order (ruling 1), left to right
        tot += val
    mean = tot / nh
    ss = 0.0
    for val in v.tolist():
        ss += (val - mean) * (val - mean)
    return mean, ss / (nh - 1)


def MV(areas, x):
    """Estimate M(x) and variance V(x) of section 1. areas: list of index arrays."""
    H = len(areas)
    msum = 0.0
    vsum = 0.0
    for mem in areas:
        mean, s2 = area_mean_var(x[mem])
        msum += mean
        vsum += s2 / len(mem)
    return msum / H, vsum / (H * H)


def make_areas(positions, area_numbers, required=None):
    """positions: question positions (sampling order) kept in the analysis;
    area_numbers: their area numbers. Returns (areas, areas_used, numbers)."""
    groups = {}
    for p, a in zip(positions, area_numbers):
        groups.setdefault(a, []).append(p)
    req = set(required) if required is not None else set(groups)
    if any(len(groups.get(a, [])) < 2 for a in req):
        return [np.array(list(positions), dtype=np.int64)], False, None
    nums = sorted(groups)
    return [np.array(groups[a], dtype=np.int64) for a in nums], True, nums


def holm(ps):
    """ps in tie-break order. Returns (rank, adjusted p) lists."""
    m = len(ps)
    order = sorted(range(m), key=lambda i: (ps[i], i))
    rank = [0] * m
    adj = [0.0] * m
    run = 0.0
    for j, i in enumerate(order, start=1):
        run = max(run, min(1.0, (m + 1 - j) * ps[i]))
        rank[i] = j
        adj[i] = run
    return rank, adj


def apply_holm(items):
    """items: list of test dicts in tie-break order; adds the Holm keys."""
    rank, adj = holm([it["p_for_holm"] for it in items])
    for it, r, a in zip(items, rank, adj):
        it["holm_rank"] = r
        it["holm_adjusted_p"] = a
        it["holm_rejected"] = bool(a < 0.05)
        if it["status"] == ST_NC:
            it["outcome"] = "not computable, not rejected"
        else:
            it["outcome"] = "rejected" if a < 0.05 else "not rejected"


# ----------------------------------------------------------------------------
# Section 5.2: stratified studentised bootstrap
# ----------------------------------------------------------------------------

def mm(a, b):
    """Matrix product. Some BLAS builds raise spurious floating-point warnings
    in matmul; they are silenced and the result is checked to be finite."""
    with np.errstate(all="ignore"):
        r = a @ b
    if not np.all(np.isfinite(r)):
        raise FloatingPointError("non-finite matrix product")
    return r


def tstar_from(delta, vstar):
    """t* = (D* - D) / sqrt(V*), with the V* = 0 rule of step 2. In that rule
    D* and D are equal when they differ by 1e-9 or less (ruling 21)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        t = delta / np.sqrt(vstar)
    z = vstar == 0
    if z.any():
        dz = delta[z]
        t[z] = np.where(dz > NEAR, np.inf, np.where(dz < -NEAR, -np.inf, 0.0))
    return t


def _num(v):
    v = float(v)
    if v == math.inf:
        return "inf"
    if v == -math.inf:
        return "-inf"
    return v


class Engine:
    """Bootstrap samples for one set of areas, drawn once from one stream."""

    def __init__(self, areas, rng, B=B_SPEC):
        assert (B + 1) % 40 == 0
        self.areas = areas
        self.H = len(areas)
        self.B = B
        self.n = int(sum(len(a) for a in areas))
        sizes = [len(a) for a in areas]
        idx = draw_indices(rng, B, sizes)
        self.idx = []
        self.C = []
        off = 0
        rows = np.arange(B, dtype=np.int64)[:, None]
        for s in sizes:
            sub = np.ascontiguousarray(idx[:, off:off + s])
            off += s
            flat = (rows * s + sub).ravel()
            self.C.append(np.bincount(flat, minlength=B * s).reshape(B, s).astype(np.float64))
            self.idx.append(sub.astype(np.int16) if s < 32000 else sub)

    def MV(self, x):
        return MV(self.areas, x)

    def raw(self, X):
        """delta = D* - D and V* for every sample and column of X."""
        B, H = self.B, self.H
        q = X.shape[1]
        delta = np.zeros((B, q))
        vstar = np.zeros((B, q))
        for h, mem in enumerate(self.areas):
            xs = X[mem]
            nh = len(mem)
            means = np.empty(q)
            codes = np.zeros((nh, q))
            ycls = np.zeros((nh, q))
            for j in range(q):
                col = xs[:, j]
                means[j] = area_mean_var(col)[0]
                _, first, inv = np.unique(col, return_index=True, return_inverse=True)
                codes[:, j] = inv
                ycls[:len(first), j] = col[first] - means[j]
            Y = xs - means
            R = mm(self.C[h], np.hstack([Y, Y * Y, codes, codes * codes]))
            s1, s2, c1, c2 = R[:, :q], R[:, q:2 * q], R[:, 2 * q:3 * q], R[:, 3 * q:]
            const = (nh * c2) == (c1 * c1)      # exact: all drawn values identical
            ss = s2 - s1 * s1 / nh
            var = ss / (nh - 1)
            dh = s1 / nh
            if const.any():
                rr, cc = np.nonzero(const)
                cls = np.rint(c1[rr, cc] / nh).astype(np.int64)
                dh[rr, cc] = ycls[cls, cc]
                var[rr, cc] = 0.0
            susp = (~const) & (ss < 1e-9)
            if susp.any():                       # cancellation guard: recompute literally
                for r_, c_ in zip(*np.nonzero(susp)):
                    vals = xs[self.idx[h][r_], c_]
                    mu = vals.sum() / nh
                    var[r_, c_] = ((vals - mu) ** 2).sum() / (nh - 1)
            delta += dh / H
            vstar += var / (nh * H * H)
        # Rulings 1 and 2: where D* is within 1e-9 of D, D* - D is recomputed literally
        # (sum in the order drawn / n_h; area means added in area order / H; minus D),
        # so that "D* > D", "D* = D" and "D* below D" are the exact 64-bit comparisons.
        for j in range(q):
            col = X[:, j]
            if np.all(col == col[0]):
                continue                         # every sample then has D* = D exactly
            rows = np.nonzero(np.abs(delta[:, j]) <= NEAR)[0]
            if len(rows) == 0:
                continue
            D = self.MV(col)[0]
            acc = np.zeros(len(rows))
            for h, mem in enumerate(self.areas):
                vals = col[mem][self.idx[h][rows]]
                tot = np.zeros(len(rows))
                for k in range(vals.shape[1]):
                    tot = tot + vals[:, k]
                same = (vals == vals[:, :1]).all(axis=1)
                acc = acc + np.where(same, vals[:, 0], tot / len(mem))
            delta[rows, j] = acc / H - D
        return delta, vstar

    def run(self, X, test=True, keep=False, chunk=16):
        """One result dict per column of X (n_total x q, rows = all questions)."""
        X = np.asarray(X, dtype=np.float64)
        if X.ndim == 1:
            X = X[:, None]
        out = []
        for c0 in range(0, X.shape[1], chunk):
            Xc = X[:, c0:c0 + chunk]
            delta, vstar = self.raw(Xc)
            tstar = tstar_from(delta, vstar)
            for j in range(Xc.shape[1]):
                out.append(self._summarise(Xc[:, j], delta[:, j], vstar[:, j], tstar[:, j], test, keep))
        return out

    def _summarise(self, x, delta, vstar, tstar, test, keep):
        B = self.B
        D, V = self.MV(x)
        SE = math.sqrt(V)
        lo_pos = (B + 1) // 40
        hi_pos = (B + 1) - lo_pos
        res = {"status": ST_OK, "n": self.n, "estimate": D, "variance": V, "se": SE}
        zero_var = vstar == 0
        nzv = int(zero_var.sum()) if V != 0 else 0     # ruling 31: no bootstrap when V = 0
        if V == 0:
            res["status"] = ST_ZERO if D == 0 else ST_NC
            t = None
        else:
            t = D / SE
        if test:
            res["t"] = t
            if t is None:
                res.update({"n_ge": None, "n_le": None, "n_near_ties": None,
                            "p": 1.0 if D == 0 else None,
                            "p_mc_se": 0.0 if D == 0 else None, "p_for_holm": 1.0})
            else:
                n_ge = int((tstar >= t - NEAR).sum())      # ruling 30: within 1e-9 counts as equal
                n_le = int((tstar <= t + NEAR).sum())
                a = (1 + n_ge) / (B + 1)
                c = (1 + n_le) / (B + 1)
                p = min(1.0, 2 * min(a, c))
                near = int((np.abs(tstar - t) <= NEAR).sum())
                res.update({"n_ge": n_ge, "n_le": n_le, "n_near_ties": near, "p": p,
                            "p_mc_se": math.sqrt(p * (1 - p) / B), "p_for_holm": p})
        if t is None and not test:
            res["status"] = ST_NOVAR
            res["q_lo"] = None
            res["q_hi"] = None
            res["ci_lower"] = D
            res["ci_upper"] = D
        elif t is None:
            res["q_lo"] = None
            res["q_hi"] = None
            if D == 0:
                res["ci_lower"] = 0.0
                res["ci_upper"] = 0.0
            else:
                res["ci_lower"] = "not computable"
                res["ci_upper"] = "not computable"
        else:
            st = np.sort(tstar)
            q_lo = float(st[lo_pos - 1])
            q_hi = float(st[hi_pos - 1])
            res["q_lo"] = _num(q_lo)
            res["q_hi"] = _num(q_hi)
            res["ci_lower"] = "unbounded" if math.isinf(q_hi) else D - q_hi * SE
            res["ci_upper"] = "unbounded" if math.isinf(q_lo) else D - q_lo * SE
        res["n_zero_variance_samples"] = nzv
        if test:
            res["raw_values"] = ([float(v) for v in x[np.sort(np.concatenate(self.areas))]]
                                 if res["status"] == ST_NC else None)
        if keep:
            res["_sorted_delta"] = np.sort(delta)
            res["_n_below"] = int((delta < -NEAR).sum())
            res["_n_near_d"] = int((np.abs(delta) <= NEAR).sum())
        return res


def excludes_zero(lower, upper):
    """True / False for an interval; None if not computable."""
    if lower == "not computable" or upper == "not computable":
        return None
    if lower == "unbounded" or upper == "unbounded":
        return False
    return bool(lower > 0 or upper < 0)


# ----------------------------------------------------------------------------
# Section 5.5 tables
# ----------------------------------------------------------------------------

def tables_55(hB, hG, hB_best, hG_best, hB_worst, hG_worst, d, D):
    n = len(d)

    def table(a, b, whole):
        t = {"both": float((a * b).sum()), "bio_only": float((a * (1 - b)).sum()),
             "gen_only": float(((1 - a) * b).sum()), "neither": float(((1 - a) * (1 - b)).sum())}
        if whole:
            t = {k: int(round(v)) for k, v in t.items()}
        return t

    frac = ((hB > 0) & (hB < 1)) | ((hG > 0) & (hG < 1))
    exp = table(hB, hG, False)
    if D > 0:
        k = int((d <= -0.5).sum())
    elif D < 0:
        k = int((d >= 0.5).sum())
    else:
        k = None
    return {
        "n": n,
        "top_ten": {"expected": exp, "n_fractional": int(frac.sum()),
                    "best": table(hB_best, hG_best, True),
                    "worst": table(hB_worst, hG_worst, True)},
        "size_counts": {"below_minus_0.5": int((d < -0.5).sum()),
                        "minus_0.5_to_below_0": int(((d >= -0.5) & (d < 0)).sum()),
                        "exactly_0": int((d == 0).sum()),
                        "above_0_to_0.5": int(((d > 0) & (d <= 0.5)).sum()),
                        "above_0.5": int((d > 0.5).sum())},
        "found_vs_reordered": {"expected_exactly_one_in_top_ten": exp["bio_only"] + exp["gen_only"],
                               "n_both_in_top_ten_and_d_nonzero": int(((hB == 1) & (hG == 1) & (d != 0)).sum())},
        "rare_event": {"k": k, "n_at_or_above_0.5": int((d >= 0.5).sum()),
                       "n_at_or_below_minus_0.5": int((d <= -0.5).sum()),
                       "rough_guide_frequency": 3.0 / n},
    }


# ----------------------------------------------------------------------------
# Section 7 joint test, S10, S11
# ----------------------------------------------------------------------------

def joint_test(c, w, signs):
    """Sign-flip Wald test of section 7. c: n x 3, w: n, signs: nvec x n."""
    nvec = signs.shape[0]
    wc = w[:, None] * c
    cbar = wc.sum(axis=0)
    S0 = wc.T @ wc
    res = {"cbar": [float(v) for v in cbar], "S0": [[float(v) for v in row] for row in S0]}
    if not np.any(S0 != 0):
        res.update({"status": "S0 is the zero matrix", "eigenvalues": [0.0, 0.0, 0.0], "rank": 0,
                    "W": None, "n_ge": None, "n_near_ties": None, "p": 1.0})
        return res
    ev, U = np.linalg.eigh(S0)
    keep = ev >= 1e-10 * ev[-1]
    S0p = (U[:, keep] / ev[keep]) @ U[:, keep].T
    W = float(cbar @ S0p @ cbar)
    cb = mm(signs, wc)
    Wst = np.einsum("bi,ij,bj->b", cb, S0p, cb)
    n_ge = int((Wst >= W - 1e-12).sum())
    res.update({"status": ST_OK,
                "eigenvalues": [float(v) if k else 0.0 for v, k in zip(ev[::-1], keep[::-1])],
                "rank": int(keep.sum()), "W": W, "n_ge": n_ge,
                "n_near_ties": int((np.abs(Wst - W) <= NEAR).sum()),
                "p": (1 + n_ge) / (nvec + 1)})
    return res


def sign_flip(d, w, signs):
    nvec = signs.shape[0]
    wd = w * d
    T = float(wd.sum())
    Ts = mm(signs, wd)
    thr = abs(T) - 1e-12
    n_ge = int((np.abs(Ts) >= thr).sum())
    p = (1 + n_ge) / (nvec + 1)
    return {"T": T, "n_ge": n_ge, "n_near_ties": int((np.abs(np.abs(Ts) - abs(T)) <= NEAR).sum()),
            "p": p, "excludes_zero": bool(p < 0.05)}


def jackknife(areas, x):
    """J_i = estimate with question i left out, for every question of the design."""
    H = len(areas)
    means = [area_mean_var(x[mem])[0] for mem in areas]
    tot = sum(means)
    J = []
    for h, mem in enumerate(areas):
        v = x[mem]
        s = float(v.sum())
        for i in range(len(mem)):
            mh = (s - float(v[i])) / (len(mem) - 1)
            J.append((tot - means[h] + mh) / H)
    return np.array(J)


def percentile_and_bca(D, sorted_delta, n_below, n_near, areas, x):
    B = len(sorted_delta)
    lo_pos = (B + 1) // 40
    hi_pos = (B + 1) - lo_pos
    pl = D + float(sorted_delta[lo_pos - 1])
    pu = D + float(sorted_delta[hi_pos - 1])
    perc = {"status": ST_OK, "lower": pl, "upper": pu, "excludes_zero": excludes_zero(pl, pu)}
    bca = {"status": ST_OK, "n_below": n_below, "n_near_ties": n_near, "z0": None, "a": None,
           "level_lower": None, "level_upper": None, "pos_lower": None, "pos_upper": None,
           "lower": "not computable", "upper": "not computable", "excludes_zero": None}

    def fail(why):
        bca["status"] = "not computable: " + why
        return perc, bca

    if n_below == 0 or n_below == B:
        return fail("share of D* below D is 0 or 1")
    z0 = float(ndtri(n_below / B))
    bca["z0"] = z0
    J = jackknife(areas, x)
    dj = float(J.sum()) / len(J) - J
    den = float((dj ** 2).sum())
    if den == 0:
        return fail("jackknife denominator is 0")
    a = float((dj ** 3).sum()) / (6 * den ** 1.5)
    bca["a"] = a
    levels = []
    for z in (-1.959964, 1.959964):
        dd = 1 - a * (z0 + z)
        if dd <= 0:
            return fail("1 - a x (z0 + z) is 0 or negative")
        levels.append(float(ndtr(z0 + (z0 + z) / dd)))
    pos = [min(B, max(1, int(math.ceil(lv * B)))) for lv in levels]
    lo = D + float(sorted_delta[pos[0] - 1])
    hi = D + float(sorted_delta[pos[1] - 1])
    bca.update({"level_lower": levels[0], "level_upper": levels[1], "pos_lower": pos[0], "pos_upper": pos[1]})
    if lo > hi:
        return fail("lower end above upper end")
    bca.update({"lower": lo, "upper": hi, "excludes_zero": excludes_zero(lo, hi)})
    return perc, bca


def hoeffding(D, sum_w2):
    E = math.sqrt(2 * LN40 * sum_w2)
    lo = max(-1.0, D - E)
    hi = min(1.0, D + E)
    return {"lower": lo, "upper": hi, "p_h": min(1.0, 2 * math.exp(-D * D / (2 * sum_w2))),
            "excludes_zero": bool(lo > 0 or hi < 0)}


# ----------------------------------------------------------------------------
# Section 15: inputs
# ----------------------------------------------------------------------------

def read_lines(path):
    with open(path, encoding="utf-8", newline="") as f:
        data = f.read()
    if "\r" in data:
        raise Fault("%s: not Unix line ends" % path)
    lines = data.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def load_inputs(indir):
    ids = read_lines(os.path.join(indir, "corpus_ids.txt"))
    ids_int = []
    for s in ids:
        if len(s) < 2 or s[0] != "W" or not s[1:].isdigit() or not s[1:].isascii():
            raise Fault("corpus identifier not of the form W + digits: %r" % s)
        ids_int.append(int(s[1:]))
    if len(set(ids_int)) != len(ids_int):
        raise Fault("duplicate corpus identifiers")
    col = {s: i for i, s in enumerate(ids)}
    q = read_lines(os.path.join(indir, "questions.tsv"))
    if q[0].split("\t") != ["qid", "area_number", "target_id"]:
        raise Fault("questions.tsv header")
    qids, areas, tcols = [], [], []
    for line in q[1:]:
        f = line.split("\t")
        if len(f) != 3 or f[2] not in col:
            raise Fault("questions.tsv row: %r" % line)
        qids.append(f[0])
        areas.append(int(f[1]))
        tcols.append(col[f[2]])
    if len(set(qids)) != len(qids):
        raise Fault("duplicate qid")
    nn_path = os.path.join(indir, "near_neighbours.txt")
    nn = read_lines(nn_path) if os.path.exists(nn_path) else None
    if nn is not None and any(x not in set(qids) for x in nn):
        raise Fault("near_neighbours.txt names an unknown qid")
    return {"ids": ids, "ids_int": np.array(ids_int, dtype=np.int64), "qids": qids,
            "areas": areas, "tcols": tcols, "near": nn}


def load_scores(path, variant, inp):
    """Per-query arrays (n x 4, language order of LANGS) for one score file."""
    n = len(inp["qids"])
    N = len(inp["ids"])
    ids_int = inp["ids_int"]
    g = np.zeros((n, 4), dtype=np.int64)
    m = np.zeros((n, 4), dtype=np.int64)
    b = np.zeros((n, 4), dtype=np.int64)
    nr = np.zeros((n, 4), dtype=bool)
    met = {name: {v: np.zeros((n, 4)) for v in VERSIONS} for name in METRICS}
    negzero = 0
    row = 0
    with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
        for line in f:
            if line.endswith("\n"):
                line = line[:-1]
            if row >= 4 * n:
                raise Fault("%s: more than %d rows" % (path, 4 * n))
            i, l = divmod(row, 4)
            parts = line.split("\t")
            if len(parts) != N + 2:
                raise Fault("%s row %d: %d scores, expected %d" % (path, row + 1, len(parts) - 2, N))
            if parts[0] != inp["qids"][i] or parts[1] != LANGS[l]:
                raise Fault("%s row %d: expected %s %s" % (path, row + 1, inp["qids"][i], LANGS[l]))
            try:
                arr = np.array(parts[2:], dtype=np.float64)
            except ValueError:
                raise Fault("%s row %d: a score is not a number" % (path, row + 1))
            if not np.all(np.isfinite(arr)):
                raise Fault("%s row %d: a score is not finite" % (path, row + 1))
            negzero += int(np.count_nonzero((arr == 0) & np.signbit(arr)))
            gi, mi, bi = rank_gmb(arr, ids_int, inp["tcols"][i])
            flag = variant == "BM25" and arr[inp["tcols"][i]] == 0
            g[i, l], m[i, l], b[i, l], nr[i, l] = gi, mi, bi, flag
            mv = metric_versions(gi, mi, bi, flag)
            for name in METRICS:
                for v in VERSIONS:
                    met[name][v][i, l] = mv[name][v]
            row += 1
    if row != 4 * n:
        raise Fault("%s: %d rows, expected %d" % (path, row, 4 * n))
    return {"g": g, "m": m, "b": b, "nr": nr, "met": met, "negzero": negzero}


def load_covariates(indir, qids):
    path = os.path.join(indir, "covariates.tsv")
    if not os.path.exists(path):
        return None
    lines = read_lines(path)
    head = lines[0].split("\t")
    want = ["qid", "overlap_en", "doc_type", "year", "english_share_hinglish", "english_share_hi_rom", "e5_truncated"]
    if head != want:
        raise Fault("covariates.tsv header must be: " + " ".join(want))
    rows = {}
    for line in lines[1:]:
        f = line.split("\t")
        rows[f[0]] = f
    if set(rows) != set(qids) or len(lines) - 1 != len(qids):
        raise Fault("covariates.tsv must have exactly one row per qid")
    cov = {"overlap_en": [], "doc_type": [], "year": [], "english_share_hinglish": [],
           "english_share_hi_rom": [], "e5_truncated": []}
    for qid in qids:
        f = rows[qid]
        cov["overlap_en"].append(float(f[1]))
        cov["doc_type"].append(f[2])
        cov["year"].append(int(f[3]))
        cov["english_share_hinglish"].append(float(f[4]))
        cov["english_share_hi_rom"].append(float(f[5]))
        if f[6] not in ("0", "1"):
            raise Fault("covariates.tsv e5_truncated must be 0 or 1")
        cov["e5_truncated"].append(int(f[6]))
    return cov


# ----------------------------------------------------------------------------
# The analysis
# ----------------------------------------------------------------------------

def strip(res):
    return {k: v for k, v in res.items() if not k.startswith("_")}


def by_lang(results, langs=LANGS):
    return {L: strip(r) for L, r in zip(langs, results)}


def run_analysis(indir, outdir, B=B_SPEC, log=print):
    check_splitmix()
    t0 = time.time()
    inp = load_inputs(indir)
    qids = inp["qids"]
    n = len(qids)
    N = len(inp["ids"])
    notes = []

    data = {}
    not_run = []
    negzero = 0
    for index in INDEXES:
        for variant in VARIANTS:
            path = os.path.join(indir, "scores", "%s__%s.tsv.gz" % (variant, index))
            if not os.path.exists(path):
                not_run.append("%s__%s" % (variant, index))
                continue
            data[(variant, index)] = load_scores(path, variant, inp)
            negzero += data[(variant, index)]["negzero"]
    log("scores read: %.1f s" % (time.time() - t0))

    def met(variant, index, name, version="expected"):
        if (variant, index) not in data:
            raise NotRun("%s__%s" % (variant, index))
        return data[(variant, index)]["met"][name][version]

    def fld(variant, index, name):
        if (variant, index) not in data:
            raise NotRun("%s__%s" % (variant, index))
        return data[(variant, index)][name]

    def guarded(fn):
        try:
            return fn()
        except NotRun as e:
            return {"status": "not run", "missing": str(e)}

    # ---- per_query.tsv
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "per_query.tsv"), "w", encoding="utf-8", newline="\n") as f:
        head = ["qid", "language", "variant", "index", "g", "m", "b", "not_retrieved"]
        head += ["%s_%s" % (name, v) for name in METRICS for v in VERSIONS]
        f.write("\t".join(head) + "\n")
        for index in INDEXES:
            for variant in VARIANTS:
                if (variant, index) not in data:
                    continue
                dv = data[(variant, index)]
                for i in range(n):
                    for l, L in enumerate(LANGS):
                        row = [qids[i], L, variant, index, str(dv["g"][i, l]), str(dv["m"][i, l]),
                               str(dv["b"][i, l]), "1" if dv["nr"][i, l] else "0"]
                        row += ["%.12f" % dv["met"][name][v][i, l] for name in METRICS for v in VERSIONS]
                        f.write("\t".join(row) + "\n")

    # ---- design
    allpos = list(range(n))
    areas, areas_used, area_nums = make_areas(allpos, inp["areas"])
    H = len(areas)
    w = np.zeros(n)
    for mem in areas:
        w[mem] = 1.0 / (H * len(mem))
    sum_w2 = float((w * w).sum())
    design = {"n": n, "areas_used": areas_used, "H": H, "area_numbers": area_nums,
              "n_h": [len(a) for a in areas],
              "note": None if areas_used else
              "An area has fewer than 2 questions: all questions are treated as one area (H = 1)."}

    eng = Engine(areas, SplitMix64(SEED_BOOT), B)
    log("bootstrap samples drawn: %.1f s" % (time.time() - t0))

    def section5(xB, xG, keep=False):
        """xB, xG: n x 4. Test per language with Holm over the four."""
        res = eng.run(xB - xG, test=True, keep=keep)
        apply_holm(res)
        return res

    results = {"meta": {"specification": "IR-010 Tier 1 statistical specification v1.0",
                        "implementation": "python-reference", "B": B,
                        "language_order": LANGS, "variants": VARIANTS, "indexes": INDEXES},
               "inputs": {"n_questions": n, "n_documents": N, "not_run": not_run,
                          "negative_zero_scores": negzero,
                          "near_neighbour_set_size": None if inp["near"] is None else len(inp["near"]),
                          "covariates_present": None, "notes": notes},
               "design": design}
    if inp["near"] is not None and len(inp["near"]) != int(math.ceil(n / 10)):
        notes.append("near_neighbours.txt does not have ceil(n / 10) lines")
    if negzero:
        notes.append("score files contain negative zero; it is treated as equal to zero")

    # ---- primary
    prim_ok = ("BIO-Q8", "TA") in data and ("GEN-Q8", "TA") in data
    sec = {}
    if not prim_ok:
        results["primary"] = {"status": "not run", "missing": "BIO-Q8__TA or GEN-Q8__TA"}
        d = None
        prim = None
    else:
        d = met("BIO-Q8", "TA", "rr10") - met("GEN-Q8", "TA", "rr10")
        prim = section5(met("BIO-Q8", "TA", "rr10"), met("GEN-Q8", "TA", "rr10"), keep=True)
        tabs = {}
        for l, L in enumerate(LANGS):
            hv = {(f_, v): met(f_, "TA", "hit10", v)[:, l]
                  for f_ in ("BIO-Q8", "GEN-Q8") for v in ("expected", "best", "worst")}
            tabs[L] = tables_55(hv[("BIO-Q8", "expected")], hv[("GEN-Q8", "expected")],
                                hv[("BIO-Q8", "best")], hv[("GEN-Q8", "best")],
                                hv[("BIO-Q8", "worst")], hv[("GEN-Q8", "worst")],
                                d[:, l], prim[l]["estimate"])
        results["primary"] = {"status": ST_OK, "comparison": "BIO-Q8 minus GEN-Q8", "metric": "rr10",
                              "version": "expected", "index": "TA",
                              "by_language": by_lang(prim), "tables": tabs}
    log("primary: %.1f s" % (time.time() - t0))

    # ---- S1
    def s1():
        out = {}
        items = []
        for name in ("hit1", "hit5", "hit10"):
            r = eng.run(met("BIO-Q8", "TA", name) - met("GEN-Q8", "TA", name), test=True)
            items += r
            out[name] = r
        apply_holm(items)
        return {"status": ST_OK, "by_metric": {k: by_lang(v) for k, v in out.items()}}
    sec["S1"] = guarded(s1)

    # ---- S2
    def s2():
        c = np.stack([d[:, 2] - d[:, 3], d[:, 1] - d[:, 2], d[:, 0] - d[:, 1]], axis=1)
        signs = sign_matrix(SEED_SIGN_S2, n, B)
        joint = joint_test(c, w, signs)
        del signs
        r = eng.run(c, test=True)
        apply_holm(r)
        c4 = eng.run(d[:, 0] - d[:, 3], test=False)[0]
        return {"status": ST_OK, "joint": joint,
                "contrasts": {"c1": strip(r[0]), "c2": strip(r[1]), "c3": strip(r[2]), "c4": strip(c4)}}
    sec["S2"] = guarded(s2) if prim_ok else {"status": "not run", "missing": "primary"}

    # ---- S3
    def s3():
        out = {}
        items = []
        for other in ("BM25", "E5", "BGE"):
            try:
                r = eng.run(met("BIO-Q8", "TA", "rr10") - met(other, "TA", "rr10"), test=True)
                items += r
                out[other] = r
            except NotRun as e:
                if other in str(e):
                    out[other] = None
                else:
                    raise
        apply_holm(items)
        return {"status": ST_OK,
                "by_system": {k: ({"status": "not run"} if v is None else by_lang(v)) for k, v in out.items()}}
    sec["S3"] = guarded(s3)

    # ---- S4
    s4 = {}
    s4["a"] = guarded(lambda: {"status": ST_OK, "by_language": by_lang(
        section5(met("BIO-BF16", "TA", "rr10"), met("GEN-BF16", "TA", "rr10")))})
    s4b, s4c = {}, {}
    for fam in ("GEN", "BIO"):
        def fb(fam=fam):
            r = eng.run(met(fam + "-BF16", "TA", "rr10") - met(fam + "-Q8", "TA", "rr10"), test=False)
            return {"status": ST_OK, "by_language": by_lang(r)}

        def fc(fam=fam):
            g1 = fld(fam + "-BF16", "TA", "g")
            g0 = fld(fam + "-Q8", "TA", "g")
            out = {}
            for l, L in enumerate(LANGS):
                ad = np.sort(np.abs(g1[:, l] - g0[:, l]))
                med = float(ad[n // 2]) if n % 2 else (float(ad[n // 2 - 1]) + float(ad[n // 2])) / 2
                out[L] = {"n": n, "n_g_differs": int((ad != 0).sum()),
                          "n_top_ten_differs": int(((g1[:, l] < 10) != (g0[:, l] < 10)).sum()),
                          "abs_change_g_min": int(ad[0]), "abs_change_g_median": med,
                          "abs_change_g_max": int(ad[-1])}
            return {"status": ST_OK, "by_language": out}
        r = guarded(fb)
        s4b[fam] = r if r["status"] == ST_OK else {"status": "not computable", "missing": r["missing"]}
        r = guarded(fc)
        s4c[fam] = r if r["status"] == ST_OK else {"status": "not computable", "missing": r["missing"]}
    s4["b"] = s4b
    s4["c"] = s4c
    sec["S4"] = s4

    # ---- S5
    sec["S5"] = guarded(lambda: {"status": ST_OK, "by_language": by_lang(
        section5(met("BIO-Q8", "A", "rr10"), met("GEN-Q8", "A", "rr10")))})

    # ---- S6
    def s6():
        byv = {}
        for v in ("identifier", "best", "worst"):
            byv[v] = by_lang(section5(met("BIO-Q8", "TA", "rr10", v), met("GEN-Q8", "TA", "rr10", v)))
        lo = met("BIO-Q8", "TA", "rr10", "worst") - met("GEN-Q8", "TA", "rr10", "best")
        hi = met("BIO-Q8", "TA", "rr10", "best") - met("GEN-Q8", "TA", "rr10", "worst")
        bounds = {L: {"lower": MV(areas, lo[:, l])[0], "upper": MV(areas, hi[:, l])[0]}
                  for l, L in enumerate(LANGS)}
        return {"status": ST_OK, "by_version": byv, "bounds": bounds}
    sec["S6"] = guarded(s6)
    tc = {}
    for index in INDEXES:
        tc[index] = {}
        for variant in VARIANTS:
            if (variant, index) not in data:
                tc[index][variant] = {"status": "not run"}
                continue
            dv = data[(variant, index)]
            tc[index][variant] = {}
            for l, L in enumerate(LANGS):
                g_, m_, nr_ = dv["g"][:, l], dv["m"][:, l], dv["nr"][:, l]
                tie = (m_ > 0) & ~nr_
                top = tie & (g_ + 1 <= 10)
                tc[index][variant][L] = {
                    "n_not_retrieved": int(nr_.sum()),
                    "n_any_tie": int(tie.sum()),
                    "n_tie_touches_top_ten": int(top.sum()),
                    "n_tie_crosses_cutoff": int((top & (g_ + m_ + 1 > 10)).sum())}
    sec["S6"]["tie_counts"] = tc

    # ---- S7
    sec["S7"] = guarded(lambda: {"status": ST_OK, "by_language": by_lang(
        section5(met("BIO-Q8", "TA", "rruncut"), met("GEN-Q8", "TA", "rruncut")))})
    log("S1 to S7: %.1f s" % (time.time() - t0))

    # ---- S8
    s8abs, s8en = {}, {}
    names8 = [("mrr10", "rr10"), ("recall1", "hit1"), ("recall5", "hit5"), ("recall10", "hit10")]
    for variant in VARIANTS:
        if (variant, "TA") not in data:
            s8abs[variant] = {"status": "not run"}
            s8en[variant] = {"status": "not run"}
            continue
        s8abs[variant], s8en[variant] = {}, {}
        for label, name in names8:
            x = met(variant, "TA", name)
            s8abs[variant][label] = by_lang(eng.run(x, test=False))
            s8en[variant][label] = by_lang(eng.run(x[:, 3:4] - x[:, :3], test=False), LANGS[:3])
    sec["S8"] = {"absolute": s8abs, "en_minus": s8en}
    log("S8: %.1f s" % (time.time() - t0))

    # ---- S9
    def s9():
        if inp["near"] is None:
            return {"status": "not run", "missing": "near_neighbours.txt"}
        drop = set(inp["near"])
        keep_pos = [i for i in range(n) if qids[i] not in drop]
        want = int(math.ceil(n / 10))
        head = {"set_size": len(inp["near"]), "expected_set_size": want,
                "set_size_ok": len(inp["near"]) == want, "n_excluded": n - len(keep_pos),
                "excluded_qids": [qids[i] for i in range(n) if qids[i] in drop]}
        if len(keep_pos) < 2:
            return dict({"status": "not computable"}, **head)
        a9, used9, nums9 = make_areas(keep_pos, [inp["areas"][i] for i in keep_pos], required=set(inp["areas"]))
        if not areas_used:
            a9, used9, nums9 = [np.array(keep_pos, dtype=np.int64)], False, None
        e9 = Engine(a9, SplitMix64(SEED_BOOT), B)
        r = e9.run(d, test=False)
        return dict({"status": ST_OK}, **head,
                **{"design": {"n": len(keep_pos), "areas_used": used9, "H": len(a9),
                           "area_numbers": nums9, "n_h": [len(a) for a in a9]},
                   "by_language": by_lang(r)})
    sec["S9"] = guarded(s9) if prim_ok else {"status": "not run", "missing": "primary"}
    log("S9: %.1f s" % (time.time() - t0))

    # ---- S10, S11
    if prim_ok:
        s10 = {}
        for l, L in enumerate(LANGS):
            signs = sign_matrix(SEED_SIGN_S10 + l, n, B)
            sf = sign_flip(d[:, l], w, signs)
            del signs
            pr = prim[l]
            perc, bca = percentile_and_bca(pr["estimate"], pr["_sorted_delta"], pr["_n_below"],
                                           pr["_n_near_d"], areas, d[:, l])
            if pr["status"] != ST_OK:
                why = "not computable: the primary test has V = 0"
                perc = {"status": why, "lower": "not computable", "upper": "not computable", "excludes_zero": None}
                bca = {k: None for k in bca}
                bca.update({"status": why, "lower": "not computable", "upper": "not computable"})
            pe = excludes_zero(pr["ci_lower"], pr["ci_upper"])
            others = [sf["excludes_zero"], perc["excludes_zero"], bca["excludes_zero"]]
            dis = None if (pe is None or pr["status"] != ST_OK) else bool(
                any(o is not None and o != pe for o in others))
            s10[L] = {"sign_flip": sf, "percentile": perc, "bca": bca,
                      "primary_excludes_zero": pe, "any_disagreement": dis}
        sec["S10"] = {"status": ST_OK, "by_language": s10}
        sec["S11"] = {"status": ST_OK, "sum_w2": sum_w2, "half_width": math.sqrt(2 * LN40 * sum_w2),
                      "by_language": {L: hoeffding(prim[l]["estimate"], sum_w2) for l, L in enumerate(LANGS)}}
    else:
        sec["S10"] = {"status": "not run", "missing": "primary"}
        sec["S11"] = {"status": "not run", "missing": "primary"}
    results["secondary"] = sec
    log("S10, S11: %.1f s" % (time.time() - t0))

    # ---- Section 8
    del eng
    cov = load_covariates(indir, qids)
    results["inputs"]["covariates_present"] = cov is not None
    results["exploratory"] = exploratory(cov, data, inp, d, areas_used, B)
    log("exploratory: %.1f s" % (time.time() - t0))

    with open(os.path.join(outdir, "results.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(clean(results), f, indent=1, allow_nan=False)
        f.write("\n")
    log("done: %.1f s" % (time.time() - t0))
    return results


def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return [clean(v) for v in o.tolist()]
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    return o


# ----------------------------------------------------------------------------
# Section 8: exploratory (implemented once, here only)
# ----------------------------------------------------------------------------

def overlap_bands(values):
    """X1: three bands of question positions (lists; an empty band is [])."""
    n = len(values)
    order = sorted(range(n), key=lambda i: (values[i], i))
    cuts = []
    for c in (int(math.ceil(n / 3)), int(math.ceil(2 * n / 3))):
        while 0 < c < n and values[order[c]] == values[order[c - 1]]:
            c += 1
        cuts.append(c)
    c1, c2 = cuts[0], max(cuts)
    return [sorted(order[:c1]), sorted(order[c1:c2]), sorted(order[c2:])]


def exploratory(cov, data, inp, d, areas_used, B):
    qids = inp["qids"]
    n = len(qids)
    label = "exploratory"
    out = {"label": label}
    need_cov = "skipped: covariates.tsv is absent"
    need_prim = "skipped: the primary analysis was not run"

    def group_run(rng, pos, X):
        """Unstratified 5.2 on the questions pos (plain mean), interval only."""
        if len(pos) < 2:
            if len(pos) == 1:
                rng.block(B)   # one area of size 1 still uses its outputs
            return [{"status": "not computable: fewer than 2 questions", "n": len(pos),
                     "estimate": (float(X[pos[0], j]) if len(pos) == 1 else None)} for j in range(X.shape[1])]
        e = Engine([np.array(pos, dtype=np.int64)], rng, B)
        return e.run(X, test=False)

    def mean_rr(variant, pos, l):
        return float(data[(variant, "TA")]["met"]["rr10"]["expected"][pos, l].sum()) / len(pos)

    # X1
    if cov is None:
        out["X1"] = {"status": need_cov}
    elif d is None:
        out["X1"] = {"status": need_prim}
    else:
        bands = overlap_bands(cov["overlap_en"])
        rng = SplitMix64(SEED_X["X1"])
        x1 = {"status": ST_OK, "bands": [], "note": None}
        for name, pos in zip(("low", "middle", "high"), bands):
            if not pos:
                x1["note"] = "a band was empty and was dropped"
                continue
            vals = [cov["overlap_en"][i] for i in pos]
            x1["bands"].append({"band": name, "n": len(pos), "overlap_min": min(vals), "overlap_max": max(vals),
                                "primary_difference": by_lang(group_run(rng, pos, d))})
        out["X1"] = x1

    # X2
    if cov is None:
        out["X2"] = {"status": need_cov}
    else:
        std = ["trial", "systematic_review", "guideline"]
        types = [t for t in std if t in cov["doc_type"]] + sorted(set(cov["doc_type"]) - set(std))
        rng = SplitMix64(SEED_X["X2"])
        x2 = {"status": ST_OK, "by_doc_type": {}, "by_area": {}}
        for t in types:
            pos = [i for i in range(n) if cov["doc_type"][i] == t]
            ent = {"n": len(pos), "mrr10": {}}
            cols, labels = [], []
            for variant in VARIANTS:
                if (variant, "TA") in data:
                    cols.append(data[(variant, "TA")]["met"]["rr10"]["expected"])
                    labels.append(variant)
            if d is not None:
                cols.append(d)
                labels.append("primary_difference")
            res = group_run(rng, pos, np.hstack(cols))
            for k, lab in enumerate(labels):
                r = by_lang(res[4 * k:4 * k + 4])
                if lab == "primary_difference":
                    ent[lab] = r
                else:
                    ent["mrr10"][lab] = r
            x2["by_doc_type"][t] = ent
        for a in sorted(set(inp["areas"])):
            pos = [i for i in range(n) if inp["areas"][i] == a]
            ent = {"n_h": len(pos), "mrr10": {}}
            for variant in VARIANTS:
                if (variant, "TA") in data:
                    ent["mrr10"][variant] = {L: mean_rr(variant, pos, l) for l, L in enumerate(LANGS)}
            if d is not None:
                ent["primary_difference"] = {L: float(d[pos, l].sum()) / len(pos) for l, L in enumerate(LANGS)}
            x2["by_area"][str(a)] = ent
        out["X2"] = x2

    # X3
    if cov is None:
        out["X3"] = {"status": need_cov}
    elif d is None:
        out["X3"] = {"status": need_prim}
    else:
        x3 = {"status": ST_OK}
        for L, key, l in (("HINGLISH", "english_share_hinglish", 0), ("HI-ROM", "english_share_hi_rom", 1)):
            xs = np.array(cov[key])
            ys = d[:, l]
            if np.all(xs == xs[0]) or np.all(ys == ys[0]):
                x3[L] = {"n": n, "spearman": "not computable", "points": None}
            else:
                rx, ry = rankdata(xs, method="average"), rankdata(ys, method="average")
                x3[L] = {"n": n, "spearman": float(np.corrcoef(rx, ry)[0, 1]),
                         "points": [[qids[i], float(xs[i]), float(ys[i])] for i in range(n)]}
        out["X3"] = x3

    # X4
    if d is None:
        out["X4"] = {"status": need_prim}
    else:
        ad = np.abs(d[:, 0])
        thr = np.sort(ad)[::-1][min(20, n) - 1]
        sel = sorted([i for i in range(n) if ad[i] >= thr], key=lambda i: (-ad[i], i))
        out["X4"] = {"status": ST_OK, "note": "list only; the reading is done separately by an AI assistant, not a clinician",
                     "questions": [{"qid": qids[i], "d_hinglish": float(d[i, 0])} for i in sel]}

    # X5
    if cov is None:
        out["X5"] = {"status": need_cov}
    elif ("E5", "TA") not in data:
        out["X5"] = {"status": "skipped: E5 was not run"}
    else:
        rng = SplitMix64(SEED_X["X5"])
        x = data[("E5", "TA")]["met"]["rr10"]["expected"]
        x5 = {"status": ST_OK}
        for name, val in (("cut", 1), ("not_cut", 0)):
            pos = [i for i in range(n) if cov["e5_truncated"][i] == val]
            x5[name] = {"n": len(pos), "mean_rr10": by_lang(group_run(rng, pos, x)) if pos else None}
        out["X5"] = x5

    # X6
    if cov is None:
        out["X6"] = {"status": need_cov}
    elif d is None:
        out["X6"] = {"status": need_prim}
    else:
        rng = SplitMix64(SEED_X["X6"])
        x6 = {"status": ST_OK, "bands": [],
              "n_outside_2015_2025": int(sum(1 for y in cov["year"] if y < 2015 or y > 2025))}
        for name, lo, hi in (("2015-2020", 2015, 2020), ("2021-2023", 2021, 2023), ("2024-2025", 2024, 2025)):
            pos = [i for i in range(n) if lo <= cov["year"][i] <= hi]
            x6["bands"].append({"band": name, "n": len(pos),
                                "primary_difference": by_lang(group_run(rng, pos, d)) if pos else None})
        out["X6"] = x6

    out["X7"] = {"status": "skipped: computed separately after the freeze"}
    return out


def main(argv):
    if len(argv) != 3:
        raise SystemExit("usage: analyse.py <input_dir> <output_dir>")
    try:
        run_analysis(argv[1], argv[2])
    except Fault as e:
        raise SystemExit("FAULT (specification section 9): %s" % e)


if __name__ == "__main__":
    main(sys.argv)
