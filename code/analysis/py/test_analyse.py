#!/usr/bin/env python3
"""Plain-assert tests for analyse.py. Run: .venv/bin/python analysis/py/test_analyse.py
All data here are made up."""
import gzip
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import analyse as A  # noqa: E402
import compare_outputs as CMP  # noqa: E402


def close(a, b, tol=1e-12):
    return abs(a - b) <= tol


def test_splitmix():
    r = A.SplitMix64(0)
    assert [r.next() for _ in range(3)] == [16294208416658607535, 7960286522194355700, 487617019471545679]
    r = A.SplitMix64(20261220)
    assert [r.next() for _ in range(3)] == [12676541181996909684, 7850112793793514625, 6678593452372236451]
    A.check_splitmix()
    # vectorised block = scalar stream, and the state carries on
    r1, r2 = A.SplitMix64(12345), A.SplitMix64(12345)
    blk = [int(v) for v in r1.block(500)] + [int(v) for v in r1.block(7)]
    assert blk == [r2.next() for _ in range(507)] and r1.state == r2.state
    # index draws: vectorised = scalar, uneven areas, stream continues
    r1, r2 = A.SplitMix64(20261220), A.SplitMix64(20261220)
    sizes = [3, 4, 2, 7, 1]
    assert np.array_equal(A.draw_indices(r1, 300, sizes, chunk=64), A.draw_indices_slow(r2, 300, sizes))
    assert r1.state == r2.state
    # first draws by hand: u mod n_h
    r = A.SplitMix64(20261220)
    got = A.draw_indices(r, 1, [3])[0]
    assert list(got) == [12676541181996909684 % 3, 7850112793793514625 % 3, 6678593452372236451 % 3]
    # rejection: for size 3, limit = 3 * floor(2^64 / 3) = 2^64 - 1; the value 2^64 - 1 is discarded
    feed = iter([(1 << 64) - 1, 5])
    assert A.draw_index(lambda: next(feed), 3) == 2
    feed = iter([(1 << 64) - 2])
    assert A.draw_index(lambda: next(feed), 3) == ((1 << 64) - 2) % 3
    # sign vectors: bit (i-1) mod 64 of output floor((i-1)/64)+1; bit 1 = +1
    S = A.sign_matrix(0, 70, 2)
    r = A.SplitMix64(0)
    o = [r.next() for _ in range(4)]
    for v in range(2):
        for i in range(70):
            bit = (o[2 * v + i // 64] >> (i % 64)) & 1
            assert S[v, i] == (1.0 if bit else -1.0)


def test_gmb():
    # identifiers: W9 < W10 as numbers, but "W10" < "W9" as text
    ids = np.array([9, 10, 100, 5, 77, 2000000000], dtype=np.int64)
    sc = np.array([0.5, 0.5, 0.9, 0.5, 0.1, 0.5])
    assert A.rank_gmb(sc, ids, 1) == (1, 3, 2)      # target W10: ties W9, W5, W2000000000; smaller: W9, W5
    assert A.rank_gmb(sc, ids, 0) == (1, 3, 1)      # target W9: smaller is W5 only
    assert A.rank_gmb(sc, ids, 2) == (0, 0, 0)
    assert A.rank_gmb(sc, ids, 4) == (5, 0, 0)
    # written forms: 0.123456 and 0.123457 differ, equal text is equal
    sc = np.array([float("0.123456"), float("0.123457"), float("0.123456")])
    assert A.rank_gmb(sc, np.array([3, 2, 1]), 0) == (1, 1, 1)


def test_tie_versions():
    # the specification's example: tie across ranks 10 and 11
    v = A.metric_versions(9, 1, 0)
    assert close(v["rr10"]["expected"], 0.05) and v["hit10"]["expected"] == 0.5
    assert v["rr10"]["best"] == 0.1 and v["rr10"]["worst"] == 0.0
    assert v["rr10"]["identifier"] == 0.1 and v["hit10"]["identifier"] == 1.0
    v = A.metric_versions(9, 1, 1)
    assert v["rr10"]["identifier"] == 0.0 and v["hit10"]["identifier"] == 0.0
    assert close(v["rruncut"]["expected"], (1 / 10 + 1 / 11) / 2)
    assert close(v["rruncut"]["identifier"], 1 / 11) and close(v["rruncut"]["worst"], 1 / 11)
    # no tie, rank 3
    v = A.metric_versions(2, 0, 0)
    for ver in A.VERSIONS:
        assert close(v["rr10"][ver], 1 / 3) and v["hit1"][ver] == 0 and v["hit5"][ver] == 1 and v["hit10"][ver] == 1
        assert close(v["rruncut"][ver], 1 / 3)
    # three-way tie at ranks 1, 2, 3: mean of the metric, not the metric at the mean rank
    v = A.metric_versions(0, 2, 1)
    assert close(v["rr10"]["expected"], (1 + 1 / 2 + 1 / 3) / 3)
    assert close(v["hit1"]["expected"], 1 / 3) and v["hit5"]["expected"] == 1
    assert v["rr10"]["identifier"] == 0.5 and v["rr10"]["best"] == 1 and close(v["rr10"]["worst"], 1 / 3)
    assert v["hit1"]["identifier"] == 0 and v["hit1"]["best"] == 1 and v["hit1"]["worst"] == 0
    # tie over ranks 4..7 crosses the cutoff of 5
    v = A.metric_versions(3, 3, 2)
    assert v["hit5"]["expected"] == 0.5 and v["hit5"]["identifier"] == 0 and v["hit10"]["expected"] == 1
    # rank 11 with no tie, rank 12
    assert A.metric_versions(10, 0, 0)["rr10"]["expected"] == 0
    v = A.metric_versions(8, 3, 0)                    # ranks 9..12
    assert close(v["rr10"]["expected"], (1 / 9 + 1 / 10) / 4) and v["hit10"]["expected"] == 0.5
    # not retrieved: everything 0 under every rule
    v = A.metric_versions(3, 396, 100, True)
    assert all(v[m_][ver] == 0 for m_ in A.METRICS for ver in A.VERSIONS)


def write_tiny(folder, variant_rows, n_docs=5):
    """Tiny input set: one question (target W30) so each file has 4 rows."""
    os.makedirs(os.path.join(folder, "scores"), exist_ok=True)
    ids = ["W10", "W20", "W30", "W4", "W50"][:n_docs]
    open(os.path.join(folder, "corpus_ids.txt"), "w").write("\n".join(ids) + "\n")
    open(os.path.join(folder, "questions.tsv"), "w").write("qid\tarea_number\ttarget_id\nQ1\t2700\tW30\n")
    for variant, rows in variant_rows.items():
        with gzip.open(os.path.join(folder, "scores", variant + "__TA.tsv.gz"), "wt") as f:
            for L, row in zip(A.LANGS, rows):
                f.write("Q1\t" + L + "\t" + "\t".join(row) + "\n")


def test_bm25_zero_rule():
    tmp = tempfile.mkdtemp()
    try:
        bm = [["1.500000000", "0.000000000", "0.000000000", "0.000000000", "0.000000000"],   # target 0: not retrieved
              ["1.500000000", "0.000000000", "0.250000000", "0.000000000", "0.000000000"],   # retrieved, rank 2
              ["0.000000000"] * 5,                                                           # nothing matches
              ["0.000000000", "0.000000000", "2.000000000", "0.000000000", "0.000000000"]]   # rank 1
        dn = [["0.100000", "0.000000", "0.000000", "0.000000", "-0.200000"]] * 4            # dense score 0: no rule
        write_tiny(tmp, {"BM25": bm, "E5": dn})
        inp = A.load_inputs(tmp)
        r = A.load_scores(os.path.join(tmp, "scores", "BM25__TA.tsv.gz"), "BM25", inp)
        assert list(r["nr"][0]) == [True, False, True, False]
        assert (r["g"][0, 0], r["m"][0, 0], r["b"][0, 0]) == (1, 3, 2)      # stored all the same; W20, W4 smaller
        assert (r["g"][0, 2], r["m"][0, 2], r["b"][0, 2]) == (0, 4, 3)
        for name in A.METRICS:
            for ver in A.VERSIONS:
                assert r["met"][name][ver][0, 0] == 0 and r["met"][name][ver][0, 2] == 0
        assert r["met"]["rr10"]["expected"][0, 1] == 0.5 and r["met"]["rr10"]["expected"][0, 3] == 1.0
        r = A.load_scores(os.path.join(tmp, "scores", "E5__TA.tsv.gz"), "E5", inp)
        assert not r["nr"].any()
        assert (r["g"][0, 0], r["m"][0, 0], r["b"][0, 0]) == (1, 2, 2)
        assert close(r["met"]["rr10"]["expected"][0, 0], (1 / 2 + 1 / 3 + 1 / 4) / 3)
        # fault: wrong number of scores in a row
        write_tiny(tmp, {"BGE": [["0.1", "0.2", "0.3", "0.4"]] * 4})
        try:
            A.load_scores(os.path.join(tmp, "scores", "BGE__TA.tsv.gz"), "BGE", inp)
            raise AssertionError("fault not raised")
        except A.Fault:
            pass
    finally:
        shutil.rmtree(tmp)


def test_estimand():
    x = np.array([1.0, 2.0, 3.0, 2.0, 5.0])
    areas = [np.array([0, 2]), np.array([1, 3, 4])]
    M, V = A.MV(areas, x)                 # area means 2 and 3; s^2 = 2 and 3
    assert close(M, 2.5) and close(V, (2 / 2 + 3 / 3) / 4)
    # areas in ascending area number; any area below 2 questions -> one area
    ar, used, nums = A.make_areas([0, 1, 2, 3, 4], [2710, 2705, 2710, 2705, 2705])
    assert used and nums == [2705, 2710] and [list(a) for a in ar] == [[1, 3, 4], [0, 2]]
    ar, used, nums = A.make_areas([0, 1, 2, 3, 4], [2710, 2705, 2711, 2705, 2710])
    assert not used and nums is None and [list(a) for a in ar] == [[0, 1, 2, 3, 4]]
    M, V = A.MV(ar, x)
    assert close(M, 2.6) and close(V, np.var(x, ddof=1) / 5)


def test_holm():
    # ties, and a non-computable member carried with p = 1
    rank, adj = A.holm([0.01, 0.01, 0.04, 1.0])
    assert rank == [1, 2, 3, 4]
    assert close(adj[0], 0.04) and close(adj[1], 0.04) and close(adj[2], 0.08) and adj[3] == 1.0
    rank, adj = A.holm([1.0, 0.03, 0.004, 0.03])       # equal p: earlier in the fixed order first
    assert rank == [4, 2, 1, 3]
    assert close(adj[2], 0.016) and close(adj[1], 0.09) and close(adj[3], 0.09) and adj[0] == 1.0
    rank, adj = A.holm([0.02, 0.013, 0.5, 0.012])      # monotone: 0.048, then max(0.048, 0.039), ...
    assert close(adj[3], 0.048) and close(adj[1], 0.048) and close(adj[0], 0.048) and close(adj[2], 0.5)
    items = [{"p_for_holm": 0.01, "status": A.ST_OK}, {"p_for_holm": 1.0, "status": A.ST_NC},
             {"p_for_holm": 0.012, "status": A.ST_OK}, {"p_for_holm": 1.0, "status": A.ST_ZERO}]
    A.apply_holm(items)
    assert [it["outcome"] for it in items] == ["rejected", "not computable, not rejected", "rejected", "not rejected"]
    assert close(items[0]["holm_adjusted_p"], 0.04) and close(items[2]["holm_adjusted_p"], 0.04)   # family stays four
    assert [it["holm_rank"] for it in items] == [1, 3, 2, 4]
    # twelve members
    rank, adj = A.holm([0.004] + [0.5] * 11)
    assert close(adj[0], 0.048)


def brute(eng, x):
    """Literal section 5.2 step 2 from the stored draws, one sample at a time."""
    D, _ = eng.MV(x)
    out = []
    for s in range(eng.B):
        msum, vsum = 0.0, 0.0
        for h, mem in enumerate(eng.areas):
            vals = x[mem][eng.idx[h][s]]
            mean, s2 = A.area_mean_var(vals)
            msum += mean
            vsum += s2 / len(mem)
        out.append((msum / eng.H - D, vsum / eng.H ** 2))
    return np.array(out)


def test_bootstrap_engine():
    rng = np.random.default_rng(7)
    areas = [np.array([0, 3, 5]), np.array([1, 2]), np.array([4, 6, 7, 8])]
    vals = np.array([0.0, 0.0, 0.5, -0.5, 1 / 3, 0.1, -1 / 7, 1.0, 0.25])
    X = np.stack([vals[rng.integers(0, len(vals), size=9)] for _ in range(5)], axis=1)
    X[:, 4] = np.where(np.arange(9) % 2 == 0, 1 / 3, 0.0)
    eng = A.Engine(areas, A.SplitMix64(A.SEED_BOOT), B=1999)
    delta, vstar = eng.raw(X)
    nzero = 0
    for j in range(X.shape[1]):
        ref = brute(eng, X[:, j])
        assert np.max(np.abs(delta[:, j] - ref[:, 0])) < 1e-14
        nearz = np.abs(ref[:, 0]) <= 1e-9                           # rulings 1, 2: literal values there
        assert np.array_equal(delta[nearz, j], ref[nearz, 0])
        assert int((delta[:, j] < 0).sum()) == int((ref[:, 0] < 0).sum())
        assert np.max(np.abs(vstar[:, j] - ref[:, 1])) < 1e-14
        assert np.array_equal(vstar[:, j] == 0, ref[:, 1] == 0)      # V* = 0 found exactly
        nzero += int((ref[:, 1] == 0).sum())
    assert nzero > 0
    # V* = 0 rule
    t = A.tstar_from(np.array([0.2, -0.2, 0.0, 0.3]), np.array([0.0, 0.0, 0.0, 0.09]))
    assert t[0] == math.inf and t[1] == -math.inf and t[2] == 0.0 and close(t[3], 1.0)
    # ruling 21: with V* = 0, D* within 1e-9 of D counts as equal
    t = A.tstar_from(np.array([5e-10, -5e-10, 2e-9, -2e-9]), np.zeros(4))
    assert t[0] == 0.0 and t[1] == 0.0 and t[2] == math.inf and t[3] == -math.inf
    # p-value, interval and counts against the definitions
    res = eng.run(X, test=True)
    for j in range(X.shape[1]):
        ref = brute(eng, X[:, j])
        ts = np.sort(A.tstar_from(ref[:, 0].copy(), ref[:, 1].copy()))
        r = res[j]
        D, V = A.MV(areas, X[:, j])
        assert r["estimate"] == D and r["variance"] == V and close(r["t"], D / math.sqrt(V))
        assert r["n_ge"] == int((ts >= r["t"] - 1e-9).sum()) and r["n_le"] == int((ts <= r["t"] + 1e-9).sum())   # ruling 30
        assert r["n_near_ties"] == int((np.abs(ts - r["t"]) <= 1e-9).sum())
        assert r["n_ge"] + r["n_le"] == 1999 + r["n_near_ties"]
        p = min(1.0, 2 * min((1 + r["n_ge"]) / 2000, (1 + r["n_le"]) / 2000))
        assert close(r["p"], p) and close(r["p_mc_se"], math.sqrt(p * (1 - p) / 1999))
        q_lo, q_hi = ts[50 - 1], ts[1950 - 1]            # 2.5% and 97.5% positions of B + 1 = 2000
        if math.isinf(q_hi):
            assert r["ci_lower"] == "unbounded"
        else:
            assert close(r["ci_lower"], D - q_hi * math.sqrt(V), 1e-12)
        if math.isinf(q_lo):
            assert r["ci_upper"] == "unbounded"
        else:
            assert close(r["ci_upper"], D - q_lo * math.sqrt(V), 1e-12)
    assert (99999 + 1) // 40 == 2500 and 100000 - 2500 == 97500


def test_degenerate():
    areas = [np.array([0, 1, 2]), np.array([3, 4])]
    eng = A.Engine(areas, A.SplitMix64(A.SEED_BOOT), B=399)
    # V = 0 and D = 0: all zero
    r = eng.run(np.zeros(5), test=True)[0]
    assert r["status"] == A.ST_ZERO and r["p"] == 1.0 and r["p_for_holm"] == 1.0
    assert r["n_zero_variance_samples"] == 0                 # ruling 31
    assert r["ci_lower"] == 0.0 and r["ci_upper"] == 0.0 and r["t"] is None
    # V = 0 and D = 0: constants that cancel between areas
    r = eng.run(np.array([0.5, 0.5, 0.5, -0.5, -0.5]), test=True)[0]
    assert r["status"] == A.ST_ZERO and r["p"] == 1.0 and r["ci_lower"] == 0.0
    # V = 0 and D not 0: not computable, p = 1 for Holm, raw differences listed
    r = eng.run(np.array([0.5, 0.5, 0.5, 0.25, 0.25]), test=True)[0]
    assert r["status"] == A.ST_NC and close(r["estimate"], 0.375) and r["variance"] == 0.0
    assert r["p"] is None and r["p_for_holm"] == 1.0
    assert r["ci_lower"] == "not computable" and r["ci_upper"] == "not computable"
    assert r["raw_values"] == [0.5, 0.5, 0.5, 0.25, 0.25]
    # interval-only analysis with V = 0 (ruling 11): estimate to estimate, "no variation"
    r = eng.run(np.array([0.5, 0.5, 0.5, 0.25, 0.25]), test=False)[0]
    assert r["status"] == A.ST_NOVAR and r["ci_lower"] == r["estimate"] == r["ci_upper"] and close(r["estimate"], 0.375)
    assert "raw_values" not in r and "p" not in r and "t" not in r and r["n_zero_variance_samples"] == 0
    r = eng.run(np.zeros(5), test=False)[0]
    assert r["status"] == A.ST_NOVAR and r["ci_lower"] == 0.0 and r["ci_upper"] == 0.0
    # 1/3 repeated: the variance must still be exactly 0
    r = eng.run(np.array([1 / 3, 1 / 3, 1 / 3, 0.1, 0.1]), test=True)[0]
    assert r["status"] == A.ST_NC and r["variance"] == 0.0
    # ordinary case is unaffected
    r = eng.run(np.array([0.5, 0.0, 0.25, 0.25, -0.1]), test=True)[0]
    assert r["status"] == A.ST_OK and r["raw_values"] is None and 0 < r["p"] <= 1
    # unbounded end: many samples have V* = 0
    eng2 = A.Engine([np.array([0, 1])], A.SplitMix64(1), B=399)
    r = eng2.run(np.array([0.0, 1.0]), test=True)[0]       # half of all samples draw one value twice
    assert r["n_zero_variance_samples"] > 100
    assert r["ci_lower"] == "unbounded" and r["ci_upper"] == "unbounded" and r["q_lo"] == "-inf" and r["q_hi"] == "inf"
    assert A.excludes_zero("unbounded", -0.1) is False and A.excludes_zero(0.1, "unbounded") is False
    assert A.excludes_zero(0.1, 0.2) is True and A.excludes_zero(-0.3, -0.1) is True
    assert A.excludes_zero(0.0, 0.2) is False and A.excludes_zero("not computable", "not computable") is None


def test_tables():
    hB = np.array([1.0, 0.5, 0.0, 1.0, 0.5, 1.0])
    hG = np.array([1.0, 0.5, 0.0, 0.0, 1.0, 1.0])
    one = lambda h: np.where(h > 0, 1.0, 0.0)             # best case
    zero = lambda h: np.where(h == 1, 1.0, 0.0)           # worst case
    d = np.array([0.5, -0.5, 0.0, 0.2, -0.7, 0.9])
    t = A.tables_55(hB, hG, one(hB), one(hG), zero(hB), zero(hG), d, 0.05)
    e = t["top_ten"]["expected"]
    assert close(e["both"], 1 + 0.25 + 0 + 0 + 0.5 + 1) and close(e["bio_only"], 0.25 + 1)
    assert close(e["gen_only"], 0.25 + 0.5) and close(e["neither"], 0.25 + 1)
    assert close(e["both"] + e["bio_only"] + e["gen_only"] + e["neither"], 6)        # sums to n
    assert t["top_ten"]["n_fractional"] == 2
    assert t["top_ten"]["best"] == {"both": 4, "bio_only": 1, "gen_only": 0, "neither": 1}
    assert t["top_ten"]["worst"] == {"both": 2, "bio_only": 1, "gen_only": 1, "neither": 2}
    assert t["size_counts"] == {"below_minus_0.5": 1, "minus_0.5_to_below_0": 1, "exactly_0": 1,
                                "above_0_to_0.5": 2, "above_0.5": 1}
    assert close(t["found_vs_reordered"]["expected_exactly_one_in_top_ten"], 2.0)
    assert t["found_vs_reordered"]["n_both_in_top_ten_and_d_nonzero"] == 2
    assert t["rare_event"]["k"] == 2                       # D > 0: differences of -0.5 or below
    assert t["rare_event"]["n_at_or_above_0.5"] == 2 and t["rare_event"]["n_at_or_below_minus_0.5"] == 2
    assert A.tables_55(hB, hG, one(hB), one(hG), zero(hB), zero(hG), d, -0.05)["rare_event"]["k"] == 2
    assert A.tables_55(hB, hG, one(hB), one(hG), zero(hB), zero(hG), d, 0.0)["rare_event"]["k"] is None


def test_hoeffding():
    sum_w2 = 150 * (1 / (15 * 10)) ** 2
    E = math.sqrt(2 * 3.688879454 * sum_w2)            # ln(40) is the constant written in S11
    assert "%.6f" % E == "0.221777" and A.LN40 == 3.688879454
    assert abs(math.log(40.0) - 3.688879454) < 1e-9
    r = A.hoeffding(0.1, sum_w2)
    assert close(r["lower"], 0.1 - E) and close(r["upper"], 0.1 + E) and not r["excludes_zero"]
    assert close(r["p_h"], min(1.0, 2 * math.exp(-0.01 / (2 * sum_w2))))
    r = A.hoeffding(0.9, sum_w2)
    assert r["upper"] == 1.0 and r["excludes_zero"]        # cut to the range -1 to 1
    assert A.hoeffding(-0.95, sum_w2)["lower"] == -1.0
    r = A.hoeffding(1.0, 0.5)                              # cut interval is -1 to 1 wide: tested after cutting
    assert r["upper"] == 1.0 and r["excludes_zero"] == (r["lower"] > 0)


def test_interaction():
    n = 12
    rng = np.random.default_rng(3)
    w = np.full(n, 1 / n)
    signs = A.sign_matrix(A.SEED_SIGN_S2, n, 999)
    # rank-deficient S0: third contrast identically 0 -> W is the 2 x 2 problem
    c = np.zeros((n, 3))
    c[:, 0] = rng.choice([-0.5, 0.0, 0.25, 1.0], size=n)
    c[:, 1] = rng.choice([-0.25, 0.0, 0.5], size=n)
    r = A.joint_test(c, w, signs)
    c2 = c[:, :2]
    cbar = (w[:, None] * c2).sum(0)
    S = (w[:, None] * c2).T @ (w[:, None] * c2)
    W2 = float(cbar @ np.linalg.inv(S) @ cbar)
    assert r["rank"] == 2 and r["eigenvalues"][2] == 0.0 and abs(r["W"] - W2) < 1e-9 * max(1, W2)
    Ws = np.array([float(v @ np.linalg.inv(S) @ v) for v in A.mm(signs, w[:, None] * c2)])
    assert r["n_ge"] == int((Ws >= W2 - 1e-12).sum()) and close(r["p"], (1 + r["n_ge"]) / 1000)
    # rank 1: c2 = -c1, c3 = 2 c1  -> W = cbar1^2 / sum(w^2 c1^2)
    c = np.stack([c[:, 0], -c[:, 0], 2 * c[:, 0]], axis=1)
    r = A.joint_test(c, w, signs)
    W1 = float((w * c[:, 0]).sum() ** 2 / ((w * c[:, 0]) ** 2).sum())
    assert r["rank"] == 1 and abs(r["W"] - W1) < 1e-9 * max(1, W1)
    # full rank agrees with the plain inverse
    c = rng.normal(size=(n, 3))
    r = A.joint_test(c, w, signs)
    wc = w[:, None] * c
    assert r["rank"] == 3 and abs(r["W"] - float(wc.sum(0) @ np.linalg.inv(wc.T @ wc) @ wc.sum(0))) < 1e-9
    assert close(sum(r["eigenvalues"]), float(np.trace(wc.T @ wc)), 1e-12)
    # zero matrix
    r = A.joint_test(np.zeros((n, 3)), w, signs)
    assert r["p"] == 1.0 and r["rank"] == 0 and r["W"] is None and r["eigenvalues"] == [0.0, 0.0, 0.0]
    # sign-flip statistic of S10(a)
    d = np.array([0.5, 0, 0, -0.25, 0, 0, 1.0, 0, 0, 0, 0, 0.1])
    sf = A.sign_flip(d, w, signs)
    Ts = np.array([float((w * s * d).sum()) for s in signs])
    assert close(sf["T"], float((w * d).sum()))
    assert abs(sf["n_ge"] - int((np.abs(Ts) >= abs(sf["T"]) - 1e-12).sum())) <= sf["n_near_ties"]


def test_bca_and_jackknife():
    areas = [np.array([0, 1, 2]), np.array([3, 4])]
    x = np.array([1.0, 2.0, 6.0, 0.0, 4.0])
    J = A.jackknife(areas, x)             # area means 3 and 2
    assert np.allclose(J, [(4 + 2) / 2, (3.5 + 2) / 2, (1.5 + 2) / 2, (3 + 4) / 2, (3 + 0) / 2])
    sd = np.linspace(-1, 1, 399)
    perc, bca = A.percentile_and_bca(0.3, sd, 199, 0, areas, x)
    assert close(perc["lower"], 0.3 + sd[9]) and close(perc["upper"], 0.3 + sd[389])
    assert bca["status"] == A.ST_OK and bca["lower"] <= bca["upper"] and 1 <= bca["pos_lower"] <= bca["pos_upper"] <= 399
    dj = J.mean() - J
    assert close(bca["a"], (dj ** 3).sum() / (6 * (dj ** 2).sum() ** 1.5))
    assert A.percentile_and_bca(0.3, sd, 0, 0, areas, x)[1]["status"].startswith("not computable")
    assert A.percentile_and_bca(0.3, sd, 399, 0, areas, x)[1]["status"].startswith("not computable")
    assert A.percentile_and_bca(0.3, sd, 199, 0, areas, np.ones(5))[1]["status"].startswith("not computable")


def test_overlap_bands():
    b = A.overlap_bands([0.1, 0.2, 0.2, 0.2, 0.3, 0.4])       # cut after 2 moves to after 4
    assert b == [[0, 1, 2, 3], [], [4, 5]]
    assert A.overlap_bands([0.1, 0.2, 0.3, 0.4, 0.5, 0.6]) == [[0, 1], [2, 3], [4, 5]]
    assert A.overlap_bands([0.5] * 6) == [[0, 1, 2, 3, 4, 5], [], []]


def test_end_to_end():
    tmp = tempfile.mkdtemp()
    try:
        gen = os.path.join(HERE, "make_simulated_inputs.py")
        for name, extra in (("a", []), ("b", ["--one-area-single", "--no-covariates"]), ("c", ["--constant-diff"])):
            subprocess.check_call([sys.executable, gen, os.path.join(tmp, "in_" + name), "--docs", "250",
                                   "--questions", "46"] + extra, stdout=subprocess.DEVNULL)
            res = A.run_analysis(os.path.join(tmp, "in_" + name), os.path.join(tmp, "out_" + name), B=1999,
                                 log=lambda *a: None)
            rows = open(os.path.join(tmp, "out_" + name, "per_query.tsv")).read().split("\n")
            assert len(rows) == 1 + 46 * 4 * 7 * 2 + 1 and len(rows[0].split("\t")) == 28
            json.load(open(os.path.join(tmp, "out_" + name, "results.json")))
            p = res["primary"]
            assert p["by_language"]["HI-DEV"]["status"] == A.ST_ZERO            # identical score files
            for L in A.LANGS:
                e = p["tables"][L]["top_ten"]["expected"]
                assert close(sum(e.values()), 46, 1e-9)
                assert sum(p["tables"][L]["size_counts"].values()) == 46
            assert p["tables"]["HINGLISH"]["top_ten"]["n_fractional"] >= 1       # tie across the cutoff in both files
            tc = res["secondary"]["S6"]["tie_counts"]["TA"]
            assert tc["BM25"]["HI-DEV"]["n_not_retrieved"] > 0
            assert tc["GEN-Q8"]["HINGLISH"]["n_tie_crosses_cutoff"] >= 1 and tc["BIO-Q8"]["HINGLISH"]["n_tie_crosses_cutoff"] >= 1
            assert sorted(tc["E5"]["EN"]) == ["n_any_tie", "n_not_retrieved", "n_tie_crosses_cutoff", "n_tie_touches_top_ten"]
            for v in tc.values():
                for c in v.values():
                    assert c["n_any_tie"] >= c["n_tie_touches_top_ten"] >= c["n_tie_crosses_cutoff"]
            assert res["secondary"]["S9"]["set_size_ok"] is True
            if name == "a":
                assert res["design"]["areas_used"] and res["design"]["H"] == 15
                assert res["exploratory"]["X1"]["status"] == A.ST_OK
            if name == "b":
                assert not res["design"]["areas_used"] and res["design"]["H"] == 1 and res["design"]["n_h"] == [46]
                assert res["exploratory"]["X1"]["status"].startswith("skipped")
            if name == "c":
                r = p["by_language"]["HI-ROM"]
                assert r["status"] == A.ST_NC and r["outcome"] == "not computable, not rejected"
                assert r["p_for_holm"] == 1.0 and len(r["raw_values"]) == 46
                assert all(v["holm_rank"] in (1, 2, 3, 4) for v in p["by_language"].values())
                s10 = res["secondary"]["S10"]["by_language"]["HI-ROM"]       # ruling 15
                assert s10["percentile"]["lower"] == "not computable" and s10["bca"]["upper"] == "not computable"
                assert s10["sign_flip"]["p"] is not None and s10["any_disagreement"] is None
                assert s10["primary_excludes_zero"] is None
            z10 = res["secondary"]["S10"]["by_language"]["HI-DEV"]          # ruling 22: V = 0 and D = 0
            assert z10["percentile"]["lower"] == "not computable" and z10["bca"]["lower"] == "not computable"
            assert z10["any_disagreement"] is None and z10["sign_flip"]["p"] == 1.0
            assert res["exploratory"]["X7"]["status"] == "skipped: computed separately after the freeze"
        # compare_outputs: a run agrees with itself; a perturbed copy does not
        assert CMP.compare(os.path.join(tmp, "out_a"), os.path.join(tmp, "out_a"), out=lambda *a: None) == 0
        os.makedirs(os.path.join(tmp, "out_x"))
        shutil.copy(os.path.join(tmp, "out_a", "per_query.tsv"), os.path.join(tmp, "out_x", "per_query.tsv"))
        r = json.load(open(os.path.join(tmp, "out_a", "results.json")))
        r["primary"]["by_language"]["EN"]["estimate"] += 2e-9
        r["secondary"]["S2"]["joint"]["W"] *= 1 + 1e-4
        r["secondary"]["S1"]["by_metric"]["hit5"]["EN"]["n_ge"] += 1
        json.dump(r, open(os.path.join(tmp, "out_x", "results.json"), "w"))
        assert CMP.compare(os.path.join(tmp, "out_a"), os.path.join(tmp, "out_x"), out=lambda *a: None) >= 3
        r = json.load(open(os.path.join(tmp, "out_a", "results.json")))
        r["primary"]["by_language"]["EN"]["estimate"] += 1e-11          # inside 9 decimal places
        r["secondary"]["S2"]["joint"]["W"] *= 1 + 1e-9                  # inside 6 significant figures
        r["exploratory"] = {}                                           # not compared
        json.dump(r, open(os.path.join(tmp, "out_x", "results.json"), "w"))
        assert CMP.compare(os.path.join(tmp, "out_a"), os.path.join(tmp, "out_x"), out=lambda *a: None) == 0
        lines = open(os.path.join(tmp, "out_a", "per_query.tsv")).read().split("\n")
        f = lines[5].split("\t")
        f[4] = str(int(f[4]) + 1)
        lines[5] = "\t".join(f)
        open(os.path.join(tmp, "out_x", "per_query.tsv"), "w").write("\n".join(lines))
        assert CMP.compare(os.path.join(tmp, "out_a"), os.path.join(tmp, "out_x"), out=lambda *a: None) == 1
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
        print("ok  " + t.__name__)
    print("ALL %d TESTS PASSED" % len(tests))
