"""Write docs/11_results_tables.md from analysis/final/py/results.json and analysis/final/x7_results.json.
Every number in the tables is copied from those files by this program; none is typed by hand."""
import json
from pathlib import Path
root = Path(__file__).resolve().parent.parent
R = json.load(open(root / "analysis/final/py/results.json"))
X7 = json.load(open(root / "analysis/final/x7_results.json"))
S, E = R["secondary"], R["exploratory"]
LANGS = ["HINGLISH", "HI-ROM", "HI-DEV", "EN"]
LN = {"HINGLISH": "Hinglish", "HI-ROM": "Romanised Hindi", "HI-DEV": "Hindi (Devanagari)", "EN": "English"}
VARS = ["BM25", "E5", "BGE", "GEN-Q8", "GEN-BF16", "BIO-Q8", "BIO-BF16"]
AREAS = {}
for l in open(root / "questions/frozen_candidate.jsonl"):
    q = json.loads(l)
for l in open(root / "run_of_record/questions.tsv").read().split("\n")[1:]:
    if l: AREAS.setdefault(l.split("\t")[1], [])
names = {}
qa = {json.loads(l)["qid"]: json.loads(l)["area"] for l in open(root / "questions/frozen_candidate.jsonl")}
for l in open(root / "run_of_record/questions.tsv").read().split("\n")[1:]:
    if l:
        p = l.split("\t"); names[p[1]] = qa[p[0]]

def n(x, d=3):
    if x is None: return "n/a"
    if isinstance(x, str): return x
    return ("%+." + str(d) + "f") % x
def u(x, d=3):
    if x is None: return "n/a"
    if isinstance(x, str): return x
    return ("%." + str(d) + "f") % x
def ci(t, signed=True):
    f = n if signed else u
    return "%s to %s" % (f(t["ci_lower"]), f(t["ci_upper"]))
def p(x):
    return "n/a" if x is None else ("%.5f" % x)
out = []
def T(title, head, rows, note=None):
    out.append("\n### " + title + "\n")
    if note: out.append(note + "\n")
    out.append("| " + " | ".join(head) + " |")
    out.append("|" + "|".join(["---"] * len(head)) + "|")
    for r in rows: out.append("| " + " | ".join(str(c) for c in r) + " |")

out.append("# IR-010 Tier 1: result tables\n")
out.append("20 December 2026. Private until the founder's review. Written by `analysis/make_report_tables.py` from the output of the reference statistical program; the second program gave the same values (0 disagreements). 150 questions, 10 in each of 15 clinical areas, each area with equal weight. Intervals are 95%. \"unbounded\" means that end of the interval could not be bounded by the method. BIO is the biomedical Gemma file, GEN the general one; Q8 and BF16 are the two quantisations.\n")

pr = R["primary"]["by_language"]; s11 = S["S11"]["by_language"]
T("Table 1. Primary comparison: BIO-Q8 minus GEN-Q8, reciprocal rank at 10, title plus abstract index",
  ["Condition", "Difference", "95% interval", "p", "Holm-adjusted p", "Formal outcome", "Bounded-difference interval"],
  [[LN[L], n(pr[L]["estimate"]), ci(pr[L]), p(pr[L]["p"]), p(pr[L]["holm_adjusted_p"]), pr[L]["outcome"],
    "%s to %s" % (n(s11[L]["lower"]), n(s11[L]["upper"]))] for L in LANGS],
  "A positive difference favours the biomedical file. The bounded-difference interval is the conservative companion (S11); it includes zero in all four conditions.")

tb = R["primary"]["tables"]
T("Table 2. Primary comparison: where the differences come from",
  ["Condition", "Both in top ten", "BIO only", "GEN only", "Neither", "d below -0.5", "-0.5 to below 0", "exactly 0", "above 0 to 0.5", "above 0.5"],
  [[LN[L]] + [int(tb[L]["top_ten"]["expected"][k]) for k in ("both", "bio_only", "gen_only", "neither")] +
   [tb[L]["size_counts"][k] for k in ("below_minus_0.5", "minus_0.5_to_below_0", "exactly_0", "above_0_to_0.5", "above_0.5")] for L in LANGS],
  "Counts of questions out of 150. d is the per-question difference.")

ab = S["S8"]["absolute"]
for key, lab in (("mrr10", "Mean reciprocal rank at 10"), ("recall1", "Target ranked first (share of questions)"), ("recall5", "Target in the top 5"), ("recall10", "Target in the top 10")):
    T("Table 3%s. %s, all systems, title plus abstract index" % ({"mrr10": "a", "recall1": "b", "recall5": "c", "recall10": "d"}[key], lab),
      ["System"] + [LN[L] for L in LANGS],
      [[v] + ["%s (%s)" % (u(ab[v][key][L]["estimate"]), ci(ab[v][key][L], False)) for L in LANGS] for v in VARS])

em = S["S8"]["en_minus"]
T("Table 4. Mean reciprocal rank at 10: English minus each other condition, within a system",
  ["System", "English minus Hinglish", "English minus Romanised Hindi", "English minus Hindi (Devanagari)"],
  [[v] + ["%s (%s)" % (n(em[v]["mrr10"][L]["estimate"]), ci(em[v]["mrr10"][L])) for L in LANGS[:3]] for v in VARS],
  "The conditions are constructed versions of the same questions. These are not measured effects of language, script or mixing.")

s3 = S["S3"]["by_system"]
T("Table 5. Secondary (S3): BIO-Q8 minus each other system, reciprocal rank at 10",
  ["Other system", "Condition", "Difference", "95% interval", "p (secondary)", "Holm-adjusted p over the 12"],
  [[v, LN[L], n(s3[v][L]["estimate"]), ci(s3[v][L]), p(s3[v][L]["p"]), p(s3[v][L]["holm_adjusted_p"])] for v in ("BM25", "E5", "BGE") for L in LANGS],
  "The smallest p-value the method can give is 0.00002.")

s1 = S["S1"]["by_metric"]
T("Table 6. Secondary (S1): BIO-Q8 minus GEN-Q8, share of questions with the target at rank 1, in the top 5, in the top 10",
  ["Cutoff", "Condition", "Difference", "95% interval", "p (secondary)", "Holm-adjusted p over the 12"],
  [[{"hit1": "1", "hit5": "5", "hit10": "10"}[m], LN[L], n(s1[m][L]["estimate"]), ci(s1[m][L]), p(s1[m][L]["p"]), p(s1[m][L]["holm_adjusted_p"])] for m in ("hit1", "hit5", "hit10") for L in LANGS])

j = S["S2"]["joint"]; c = S["S2"]["contrasts"]
T("Table 7. Secondary (S2): is the difference the same in the four conditions? Secondary; approximate unless the differences are symmetric",
  ["Quantity", "Estimate", "95% interval", "p (secondary)", "Holm-adjusted p over the three"],
  [["Joint test of the three contrasts", "W = %.3f" % j["W"], "n/a", p(j["p"]), "n/a"],
   ["Hindi (Devanagari) minus English", n(c["c1"]["estimate"]), ci(c["c1"]), p(c["c1"]["p"]), p(c["c1"]["holm_adjusted_p"])],
   ["Romanised Hindi minus Hindi (Devanagari)", n(c["c2"]["estimate"]), ci(c["c2"]), p(c["c2"]["p"]), p(c["c2"]["holm_adjusted_p"])],
   ["Hinglish minus Romanised Hindi", n(c["c3"]["estimate"]), ci(c["c3"]), p(c["c3"]["p"]), p(c["c3"]["holm_adjusted_p"])],
   ["Hinglish minus English (no test)", n(c["c4"]["estimate"]), ci(c["c4"]), "n/a", "n/a"]],
  "Each row is a difference of the primary difference between two conditions.")

rows = []
for lab, src in (("Primary: Q8, title plus abstract", pr), ("S4a: BF16 quantisation", S["S4"]["a"]["by_language"]), ("S5: abstract-only index", S["S5"]["by_language"]),
                 ("S7: reciprocal rank without the cutoff", S["S7"]["by_language"])):
    for L in LANGS:
        rows.append([lab, LN[L], n(src[L]["estimate"]), ci(src[L]), p(src[L]["p"]), p(src[L]["holm_adjusted_p"])])
s9 = S["S9"]["by_language"]
for L in LANGS:
    rows.append(["S9: 15 near-neighbour questions left out (n = 135)", LN[L], n(s9[L]["estimate"]), ci(s9[L]), "no test", "no test"])
T("Table 8. The primary comparison repeated under other settings", ["Setting", "Condition", "Difference", "95% interval", "p", "Holm-adjusted p over four"], rows)

s10 = S["S10"]["by_language"]
T("Table 9. Method sensitivity for the primary comparison (S10, S11)",
  ["Condition", "Primary interval", "Sign-flip p", "Percentile interval", "BCa interval", "Bounded-difference interval", "Do the first four agree on whether zero is excluded?"],
  [[LN[L], ci(pr[L]), p(s10[L]["sign_flip"]["p"]), "%s to %s" % (n(s10[L]["percentile"]["lower"]), n(s10[L]["percentile"]["upper"])),
    "%s to %s" % (n(s10[L]["bca"]["lower"]), n(s10[L]["bca"]["upper"])), "%s to %s" % (n(s11[L]["lower"]), n(s11[L]["upper"])),
    "yes: " + ("zero excluded" if s10[L]["primary_excludes_zero"] else "zero included") if not s10[L]["any_disagreement"] else "NO"] for L in LANGS],
  "None of these intervals is adjusted for the four conditions. The formal outcome is the Holm decision of Table 1.")

q = S["S4"]
rows = []
for f in ("GEN", "BIO"):
    for L in LANGS:
        b = q["b"][f]["by_language"][L]; cc = q["c"][f]["by_language"][L]
        rows.append([f, LN[L], n(b["estimate"], 4), ci(b), cc["n_g_differs"], cc["n_top_ten_differs"], cc["abs_change_g_max"]])
T("Table 10. Quantisation (S4b, S4c): BF16 minus Q8 within each file",
  ["File", "Condition", "Difference in reciprocal rank at 10", "95% interval", "Questions whose target rank changed", "Questions that moved across the top ten", "Largest change in the number of documents above the target"], rows)

tc = S["S6"]["tie_counts"]; rows = []
for i in ("TA", "A"):
    for v in VARS:
        for L in LANGS:
            x = tc[i][v][L]
            if x["n_not_retrieved"] or x["n_any_tie"]:
                rows.append([{"TA": "title plus abstract", "A": "abstract only"}[i], v, LN[L], x["n_not_retrieved"], x["n_any_tie"], x["n_tie_touches_top_ten"], x["n_tie_crosses_cutoff"]])
T("Table 11. Ties and targets not retrieved (S6). Rows with all zeros are left out",
  ["Index", "System", "Condition", "Target not retrieved (score 0)", "Target tied with another document", "Tie touches the top ten", "Tie crosses the cutoff"], rows,
  "No tie crossed the cutoff of ten, so the four tie rules give the same primary result to every decimal place.")

out.append("\n## Exploratory tables\n\nExploratory. Estimates and intervals only. Plain means over the subgroup, not area-weighted. No p-value supports any claim here.\n")
T("Table X1. Primary difference by how many words the English question shares with its target (overlap bands)",
  ["Band", "n", "Overlap range"] + [LN[L] for L in LANGS],
  [[b["band"], b["n"], "%.3f to %.3f" % (b["overlap_min"], b["overlap_max"])] + ["%s (%s)" % (n(b["primary_difference"][L]["estimate"]), ci(b["primary_difference"][L])) for L in LANGS] for b in E["X1"]["bands"]])
dt = E["X2"]["by_doc_type"]
T("Table X2a. Primary difference by document type of the target",
  ["Document type", "n"] + [LN[L] for L in LANGS],
  [[t.replace("_", " "), dt[t]["n"]] + ["%s (%s)" % (n(dt[t]["primary_difference"][L]["estimate"]), ci(dt[t]["primary_difference"][L])) for L in LANGS] for t in dt])
T("Table X2b. Mean reciprocal rank at 10 by document type, GEN-Q8 and BIO-Q8",
  ["Document type", "System"] + [LN[L] for L in LANGS],
  [[t.replace("_", " "), v] + [u(dt[t]["mrr10"][v][L]["estimate"]) for L in LANGS] for t in dt for v in ("GEN-Q8", "BIO-Q8")])
ar = E["X2"]["by_area"]
T("Table X2c. Primary difference by clinical area (10 questions each; description only, no intervals)",
  ["Area"] + [LN[L] for L in LANGS] + ["GEN-Q8 MRR@10, Romanised Hindi", "BIO-Q8 MRR@10, Romanised Hindi"],
  [[names.get(a, a)] + [n(ar[a]["primary_difference"][L]) for L in LANGS] + [u(ar[a]["mrr10"]["GEN-Q8"]["HI-ROM"]), u(ar[a]["mrr10"]["BIO-Q8"]["HI-ROM"])] for a in ar])
T("Table X3. Rank correlation between the primary difference and the share of English words in the question version",
  ["Condition", "n", "Spearman correlation"], [[LN[L], E["X3"][L]["n"], n(E["X3"][L]["spearman"])] for L in ("HINGLISH", "HI-ROM")])
x5 = E["X5"]
T("Table X5. multilingual-e5-base: mean reciprocal rank at 10 for targets cut at 512 tokens and not cut",
  ["Group", "n"] + [LN[L] for L in LANGS],
  [[lab, x5[k]["n"]] + ["%s (%s)" % (u(x5[k]["mean_rr10"][L]["estimate"]), ci(x5[k]["mean_rr10"][L], False)) for L in LANGS] for k, lab in (("cut", "cut"), ("not_cut", "not cut"))])
T("Table X6. Primary difference by publication year of the target",
  ["Years", "n"] + [LN[L] for L in LANGS],
  [[b["band"], b["n"]] + ["%s (%s)" % (n(b["primary_difference"][L]["estimate"]), ci(b["primary_difference"][L])) for L in LANGS] for b in E["X6"]["bands"]])
rows = []
for L in LANGS:
    e = X7["by_language"][L]
    for g, lab in (("none", "none"), ("one_or_more", "one or more")):
        r = e[g]["primary_difference"]
        rows.append([LN[L], lab, e[g]["n"], n(r.get("estimate")) if r.get("estimate") is not None else "not computable",
                     ci(r) if r.get("ci_lower") is not None else "not computable", u(e[g]["mean_rr10_gen_q8"]), u(e[g]["mean_rr10_bio_q8"])])
T("Table X7. Identifying terms: primary difference for questions with and without a rare term shared with the target",
  ["Condition", "Rare shared terms", "n", "Primary difference", "95% interval", "GEN-Q8 MRR@10", "BIO-Q8 MRR@10"], rows,
  "A rare term is a token of the question version that is in the target and in 8 or fewer of the 8,952 documents. Computed after the freeze, as specified.")
(root / "docs/11_results_tables.md").write_text("\n".join(out) + "\n")
print(len(out), "lines")
