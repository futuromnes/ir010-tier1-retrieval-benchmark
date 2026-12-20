#!/usr/bin/env python3
"""Writes a MADE-UP input set in the file formats of specification section 15.

    make_simulated_inputs.py <out_dir> [--docs 400] [--questions 46] [--seed S]
                             [--one-area-single] [--constant-diff] [--no-covariates]

No retrieval system is involved: ranks are drawn from a toy model and score
rows are built to give each target a chosen g (documents above) and m (ties).

Built in on purpose:
  - exact score ties, including ties across rank 10 in GEN-Q8 and BIO-Q8 for
    the same question and language;
  - BM25 targets with score 0, and BM25 queries matching fewer than ten documents;
  - HI-DEV: BIO-Q8 and GEN-Q8 have identical scores for every question (D = 0, V = 0);
  - uneven areas (15 areas, sizes 2 to 4); --one-area-single gives one area 1 question;
  - --constant-diff (default seed 4102): in HI-ROM the difference BIO-Q8 minus
    GEN-Q8 is the same nonzero constant within every area (V = 0, D not 0);
  - covariates.tsv is also written (not a section 15 file; made-up covariates for the
    exploratory analyses of section 8); --no-covariates leaves it out.
"""
import argparse
import gzip
import os

import numpy as np

LANGS = ["HINGLISH", "HI-ROM", "HI-DEV", "EN"]
VARIANTS = ["BM25", "E5", "BGE", "GEN-Q8", "GEN-BF16", "BIO-Q8", "BIO-BF16"]
INDEXES = ["TA", "A"]
SKILL = {"E5": 0.3, "BGE": 0.6, "GEN": 0.2, "BIO": 0.5}
PENALTY = {"HINGLISH": 0.6, "HI-ROM": 0.9, "HI-DEV": 0.5, "EN": 0.0}
BM25_MATCH = {"HINGLISH": (3, 60, 0.70), "HI-ROM": (0, 25, 0.40), "HI-DEV": (0, 8, 0.15), "EN": (30, 200, 0.95)}


def area_sizes(n, single):
    sizes = [n // 15] * 15
    for i in range(n % 15):
        sizes[i] += 1
    if min(sizes) >= 3:
        sizes[4] -= 1
        sizes[2] += 1
        sizes[10] -= 1
        sizes[7] += 1
    if single:
        sizes[12] += sizes[4] - 1
        sizes[4] = 1
    return sizes


def dense_row(rng, N, tcol, g, m):
    """Integer scores in units of 1e-6: g documents above the target, m tied."""
    g = max(0, min(g, N - 1 - m))
    s = int(rng.integers(450000, 650000))
    others = rng.permutation(np.delete(np.arange(N), tcol))
    vals = np.empty(N, dtype=np.int64)
    vals[tcol] = s
    vals[others[:g]] = s + rng.integers(1, 300000, size=g)
    vals[others[g:g + m]] = s
    rest = others[g + m:]
    vals[rest] = s - rng.integers(1, 400000, size=len(rest))
    return vals


def bm25_row(rng, N, tcol, nmatch, matched, g, m):
    """Integer scores in units of 1e-9. nmatch documents have a positive score."""
    vals = np.zeros(N, dtype=np.int64)
    others = rng.permutation(np.delete(np.arange(N), tcol))
    if not matched or nmatch == 0:
        k = min(nmatch, N - 1)
        vals[others[:k]] = rng.integers(10 ** 8, 3 * 10 ** 10, size=k)
        return vals
    m = min(m, nmatch - 1)
    g = max(0, min(g, nmatch - 1 - m))
    s = int(rng.integers(5 * 10 ** 9, 10 ** 10))
    vals[tcol] = s
    vals[others[:g]] = s + rng.integers(1, 2 * 10 ** 10, size=g)
    vals[others[g:g + m]] = s
    k = nmatch - 1 - g - m
    vals[others[g + m:g + m + k]] = s - rng.integers(1, s - 1, size=k)
    return vals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir")
    ap.add_argument("--docs", type=int, default=400)
    ap.add_argument("--questions", type=int, default=46)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--one-area-single", action="store_true")
    ap.add_argument("--constant-diff", action="store_true")
    ap.add_argument("--no-covariates", action="store_true")
    a = ap.parse_args()
    seed = a.seed if a.seed is not None else (4102 if a.constant_diff else 4101)
    rng = np.random.default_rng(seed)
    N, n = a.docs, a.questions
    assert n >= 30 and N >= 2 * n and N >= 250

    # corpus identifiers: W + digits, of varying length so that text order differs from number order
    pool = set()
    while len(pool) < N:
        lo, hi = (1000, 10 ** 7) if rng.random() < 0.5 else (2 * 10 ** 9, 44 * 10 ** 8)
        pool.add(int(rng.integers(lo, hi)))
    ids = [int(v) for v in rng.permutation(sorted(pool))]
    sizes = area_sizes(n, a.one_area_single)
    area_numbers = sorted(int(v) for v in rng.choice(np.arange(2700, 2750), size=15, replace=False))
    q_area_idx = np.repeat(np.arange(15), sizes)
    q_area_idx = [int(v) for v in rng.permutation(q_area_idx)]
    tcols = [int(v) for v in rng.choice(N, size=n, replace=False)]
    qids = ["Q%03d" % (i + 1) for i in range(n)]

    os.makedirs(os.path.join(a.out_dir, "scores"), exist_ok=True)
    with open(os.path.join(a.out_dir, "corpus_ids.txt"), "w", encoding="utf-8", newline="\n") as f:
        for v in ids:
            f.write("W%d\n" % v)
    with open(os.path.join(a.out_dir, "questions.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("qid\tarea_number\ttarget_id\n")
        for i in range(n):
            f.write("%s\t%d\tW%d\n" % (qids[i], area_numbers[q_area_idx[i]], ids[tcols[i]]))
    big = [h for h in range(15) if sizes[h] >= 3]
    nn = []
    for h in [int(v) for v in rng.permutation(big)]:
        if len(nn) < -(-n // 10):
            nn.append([i for i in range(n) if q_area_idx[i] == h][0])
    with open(os.path.join(a.out_dir, "near_neighbours.txt"), "w", encoding="utf-8", newline="\n") as f:
        for i in nn:
            f.write(qids[i] + "\n")
    if not a.no_covariates:
        with open(os.path.join(a.out_dir, "covariates.tsv"), "w", encoding="utf-8", newline="\n") as f:
            f.write("qid\toverlap_en\tdoc_type\tyear\tenglish_share_hinglish\tenglish_share_hi_rom\te5_truncated\n")
            for i in range(n):
                f.write("%s\t%.2f\t%s\t%d\t%.3f\t%.3f\t%d\n" % (
                    qids[i], int(rng.integers(2, 9)) / 10.0,
                    ["trial", "systematic_review", "guideline"][int(rng.choice(3, p=[0.5, 0.35, 0.15]))],
                    int(rng.integers(2015, 2026)), rng.uniform(0.2, 0.7), rng.uniform(0.0, 0.3),
                    int(rng.random() < 0.3)))

    # toy rank model
    diff = rng.normal(size=n)
    noise = {(fam, index): rng.normal(size=(n, 4)) for fam in ("BM25", "E5", "BGE", "GEN", "BIO") for index in INDEXES}

    def toy_g(fam, index, i, l):
        z = diff[i] + PENALTY[LANGS[l]] - SKILL.get(fam, 0.4) + 0.8 * noise[(fam, index)][i, l]
        z += 0.2 if index == "A" else 0.0
        r = 1 if z <= 0 else int(np.ceil(np.exp(1.6 * z)))
        return min(r, N - 5) - 1

    def toy_m():
        return int(rng.integers(1, 4)) if rng.random() < 0.12 else 0

    # forced (g, m): (variant, question position, language) -> (g, m), both indexes
    forced = {}
    for suffix in ("Q8", "BF16"):
        forced[("GEN-" + suffix, 5, 0)] = (8, 3)     # ranks 9 to 12: tie across the cutoff
        forced[("BIO-" + suffix, 5, 0)] = (9, 1)     # ranks 10 and 11: tie across the cutoff
    forced[("BIO-Q8", 7, 3)] = (0, 2)                # tie at rank 1
    forced[("GEN-Q8", 8, 1)] = (9, 4)                # one file only crosses the cutoff
    forced[("BIO-Q8", 9, 0)] = (3, 2)                # tie inside the top ten
    forced[("GEN-Q8", 10, 3)] = (20, 5)              # tie beyond the cutoff
    forced[("E5", 11, 3)] = (9, 1)
    forced[("BGE", 12, 0)] = (4, 9)
    # forced BM25: (question position, language) -> (nmatch, matched, g, m)
    forced_bm25 = {(0, 3): (6, True, 2, 0),          # fewer than ten matches, target retrieved
                   (1, 0): (4, False, 0, 0),         # fewer than ten matches, target score 0
                   (2, 2): (0, False, 0, 0),         # nothing matches at all
                   (3, 3): (8, True, 5, 2),          # tie among few matches
                   (4, 1): (40, True, 9, 3)}         # BM25 tie across the cutoff

    for index in INDEXES:
        rows = {}
        q8g = {}
        for variant in VARIANTS:
            fam = variant.split("-")[0]
            for i in range(n):
                for l, L in enumerate(LANGS):
                    if variant == "BM25":
                        lo, hi, pm = BM25_MATCH[L]
                        nmatch = int(rng.integers(lo, min(hi, N // 2) + 1))
                        matched = bool(rng.random() < pm)
                        g, m = toy_g(fam, index, i, l), toy_m()
                        if (i, l) in forced_bm25:
                            nmatch, matched, g, m = forced_bm25[(i, l)]
                        rows[(variant, i, l)] = bm25_row(rng, N, tcols[i], nmatch, matched, g, m)
                        continue
                    if variant.endswith("BF16"):
                        g = q8g[(fam, i, l)]
                        if rng.random() < 0.2:
                            g = max(0, g + int(rng.integers(-2, 3)))
                    else:
                        g = toy_g(fam, index, i, l)
                        q8g[(fam, i, l)] = g
                    m = toy_m()
                    if (variant, i, l) in forced:
                        g, m = forced[(variant, i, l)]
                    if a.constant_diff and variant in ("GEN-Q8", "BIO-Q8") and l == 1:
                        even = q_area_idx[i] % 2 == 0
                        g = (0 if even else 1) if variant == "BIO-Q8" else (1 if even else 3)
                        m = 0
                    rows[(variant, i, l)] = dense_row(rng, N, tcols[i], g, m)
        for i in range(n):                           # identical scores in HI-DEV
            rows[("BIO-Q8", i, 2)] = rows[("GEN-Q8", i, 2)]
        for variant in VARIANTS:
            fmt, unit = ("%.9f", 1e9) if variant == "BM25" else ("%.6f", 1e6)
            path = os.path.join(a.out_dir, "scores", "%s__%s.tsv.gz" % (variant, index))
            with gzip.GzipFile(path, "wb", compresslevel=4, mtime=0) as gz:
                for i in range(n):
                    for l, L in enumerate(LANGS):
                        vals = rows[(variant, i, l)] / unit
                        line = qids[i] + "\t" + L + "\t" + "\t".join([fmt % v for v in vals]) + "\n"
                        gz.write(line.encode("utf-8"))
    print("wrote %s: %d documents, %d questions, area sizes %s, seed %d" % (a.out_dir, N, n, sizes, seed))


if __name__ == "__main__":
    main()
