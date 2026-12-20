#!/usr/bin/env python3
"""Compares the outputs of two implementations under the agreement rules of
specification section 12.

    compare_outputs.py <dirA> <dirB>      (dirA = reference implementation)

Prints every disagreement. Exit code 1 on any disagreement, 0 otherwise.

Rules:
  per_query.tsv   g, m, b, not_retrieved: exact. Metrics: 9 decimal places.
  results.json    sections design, primary, secondary (sections 3 to 7 of the
                  specification). meta, inputs and exploratory are not compared.
                  Text, true/false, null and structure: exact.
                  Keys "note" and "missing" hold free text and are not compared.
                  Numbers: 9 decimal places (so whole-number counts are exact).
                  eigenvalues and W: 6 significant figures.
                  n_ge, n_le, n_below: exact, except that a difference no larger
                  than the reference's n_near_ties in the same object is LISTED
                  and the reference count stands (not a disagreement). P-values
                  and Holm results in the same analysis that then differ are
                  listed as following from it.
"Equal to 9 decimal places" is applied as |a - b| < 5e-10; "6 significant
figures" as |a - b| <= half a unit of the sixth significant figure of the
reference value.
"""
import json
import math
import os
import sys

TOL9 = 5e-10
SIX_SF = {"eigenvalues", "W"}
NEAR_COUNTS = {"n_ge", "n_le", "n_below"}
FOLLOWS = {"p", "p_mc_se", "p_for_holm", "holm_rank", "holm_adjusted_p", "holm_rejected", "outcome",
           "excludes_zero", "any_disagreement", "z0", "level_lower", "level_upper", "pos_lower",
           "pos_upper", "lower", "upper", "status"}
COMPARED = ["design", "primary", "secondary"]
FREE_TEXT = {"note", "missing"}       # free text, not compared


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def same_number(a, b, key):
    if key in SIX_SF:
        if a == b:
            return True
        if a == 0 or b == 0:
            return False
        return abs(a - b) <= 0.5 * 10 ** (math.floor(math.log10(abs(a))) - 5)
    return abs(a - b) < TOL9


class Cmp:
    def __init__(self):
        self.diffs = []       # (path, key, text)
        self.near = []        # (path, text)

    def walk(self, a, b, path, key):
        if isinstance(a, dict) and isinstance(b, dict):
            for k in sorted(set(a) | set(b)):
                if k not in a:
                    self.diffs.append((path + [k], k, "key missing in A"))
                elif k not in b:
                    self.diffs.append((path + [k], k, "key missing in B"))
                elif k in NEAR_COUNTS and is_num(a[k]) and is_num(b[k]) and a[k] != b[k] \
                        and is_num(a.get("n_near_ties")) and abs(a[k] - b[k]) <= a["n_near_ties"]:
                    self.near.append((path + [k], "A=%r B=%r, reference n_near_ties=%r" % (a[k], b[k], a["n_near_ties"])))
                elif k in FREE_TEXT:
                    continue
                elif k == "n_near_ties":
                    if a[k] != b[k]:
                        self.near.append((path + [k], "A=%r B=%r (listing only)" % (a[k], b[k])))
                else:
                    self.walk(a[k], b[k], path + [k], k)
        elif isinstance(a, list) and isinstance(b, list):
            if len(a) != len(b):
                self.diffs.append((path, key, "list lengths %d and %d" % (len(a), len(b))))
            else:
                for i, (x, y) in enumerate(zip(a, b)):
                    self.walk(x, y, path + [str(i)], key)
        elif is_num(a) and is_num(b):
            if not same_number(a, b, key):
                self.diffs.append((path, key, "A=%r B=%r diff=%.3g" % (a, b, abs(a - b))))
        elif type(a) != type(b) or a != b:
            self.diffs.append((path, key, "A=%r B=%r" % (a, b)))


def family(path):
    return ".".join(path[:3] if path[:2] == ["secondary", "S4"] else path[:2] if path[0] == "secondary" else path[:1])


def compare_per_query(pa, pb, out):
    nd = 0

    def load(p):
        lines = open(p, encoding="utf-8").read().split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        return lines[0].split("\t"), {tuple(l.split("\t")[:4]): l.split("\t")[4:] for l in lines[1:]}

    ha, ra = load(pa)
    hb, rb = load(pb)
    if ha != hb:
        out("DISAGREE per_query.tsv header: A=%r B=%r" % (ha, hb))
        return 1
    for k in sorted(set(ra) | set(rb)):
        if k not in ra or k not in rb:
            out("DISAGREE per_query.tsv row %s: missing in %s" % (" ".join(k), "A" if k not in ra else "B"))
            nd += 1
            continue
        for j, name in enumerate(ha[4:]):
            x, y = ra[k][j], rb[k][j]
            if j < 4:
                bad = int(x) != int(y)
            else:
                bad = not abs(float(x) - float(y)) < TOL9
            if bad:
                out("DISAGREE per_query.tsv %s %s: A=%s B=%s" % (" ".join(k), name, x, y))
                nd += 1
    return nd


def compare(dir_a, dir_b, out=print):
    nd = compare_per_query(os.path.join(dir_a, "per_query.tsv"), os.path.join(dir_b, "per_query.tsv"), out)
    ra = json.load(open(os.path.join(dir_a, "results.json"), encoding="utf-8"))
    rb = json.load(open(os.path.join(dir_b, "results.json"), encoding="utf-8"))
    c = Cmp()
    for sec in COMPARED:
        if sec not in ra or sec not in rb:
            c.diffs.append(([sec], sec, "section missing"))
        else:
            c.walk(ra[sec], rb[sec], [sec], sec)
    near_fams = {family(p) for p, t in c.near if p[-1] in NEAR_COUNTS}
    for p, t in c.near:
        out("NEAR-TIE (listed; reference count stands) %s: %s" % (".".join(p), t))
    for p, key, t in c.diffs:
        if key in FOLLOWS and family(p) in near_fams:
            out("FOLLOWS FROM NEAR-TIE (reference value stands) %s: %s" % (".".join(p), t))
        else:
            out("DISAGREE results.json %s: %s" % (".".join(p), t))
            nd += 1
    out("%d disagreement(s); %d near-tie listing(s)" % (nd, len(c.near)))
    return nd


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: compare_outputs.py <dirA> <dirB>")
    sys.exit(1 if compare(sys.argv[1], sys.argv[2]) else 0)
