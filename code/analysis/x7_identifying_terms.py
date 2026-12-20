"""X7, identifying terms (specification section 8). Exploratory. Written and run on 20 December 2026,
after the run of record, as the specification requires ("computed after the freeze").

For each question version: the number of its distinct tokens that occur in the target (title plus
abstract) and in 8 or fewer corpus documents in all. Then the primary difference (BIO-Q8 minus GEN-Q8,
expected RR@10, index TA) for questions with none and for questions with one or more, per language,
by the unstratified method of section 8 with seed 20261234.

Details the specification leaves open. They were settled on 20 December 2026 after the primary and secondary
results had been seen, and before any X7 output existed. They are listed as a deviation in docs/10_results_report.md:
 1. Tokens are those of the keyword system (src/retrieval/bm25.py: lower case, runs of letters, digits, marks).
 2. A document "contains" a token if it is in its title or abstract. The count over the corpus includes the target.
 3. The random stream is used in this order: language (HINGLISH, HI-ROM, HI-DEV, EN); within a language the
    group with none, then the group with one or more. Each group is run on that language's column only,
    because group membership differs between the versions of a question.
"""
import json, sys, os
from pathlib import Path
import numpy as np
root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "analysis" / "py")); sys.path.insert(0, str(root / "src" / "retrieval"))
import analyse as A
from bm25 import tokenize

out_dir = root / "analysis" / "final"
LANGS = ["HINGLISH", "HI-ROM", "HI-DEV", "EN"]
KEY = {"HINGLISH": "hinglish", "HI-ROM": "hi_rom", "HI-DEV": "hi_dev", "EN": "en"}
qs = [json.loads(l) for l in open(root / "questions" / "frozen_candidate.jsonl")]
qids = [q["qid"] for q in qs]
df, doc_tokens = {}, {}
for l in open(root / "data" / "corpus.jsonl"):
    c = json.loads(l)
    toks = set(tokenize(c["title"] + ". " + c["text"]))
    doc_tokens[c["id"]] = toks
    for t in toks:
        df[t] = df.get(t, 0) + 1
assert len(doc_tokens) == 8952

count = np.zeros((len(qs), 4), dtype=int)
terms = {}
for i, q in enumerate(qs):
    tgt = doc_tokens[q["target_id"]]
    for l, L in enumerate(LANGS):
        hit = sorted(t for t in set(tokenize(q["question"][KEY[L]])) if t in tgt and df[t] <= 8)
        count[i, l] = len(hit)
        terms[(q["qid"], L)] = hit

# the primary per-question difference, from the reference implementation's per_query.tsv
rr = {}
with open(out_dir / "py" / "per_query.tsv") as f:
    head = f.readline().rstrip("\n").split("\t")
    c = {h: k for k, h in enumerate(head)}
    for line in f:
        p = line.rstrip("\n").split("\t")
        if p[c["index"]] == "TA" and p[c["variant"]] in ("BIO-Q8", "GEN-Q8"):
            rr[(p[c["variant"]], p[c["qid"]], p[c["language"]])] = float(p[c["rr10_expected"]])
d = np.array([[rr[("BIO-Q8", q, L)] - rr[("GEN-Q8", q, L)] for L in LANGS] for q in qids])

rng = A.SplitMix64(A.SEED_X["X7"])
res = {"label": "exploratory", "status": "ok", "seed": A.SEED_X["X7"], "rare_document_limit": 8, "by_language": {}}
for l, L in enumerate(LANGS):
    ent = {"count_distribution": {str(k): int((count[:, l] == k).sum()) for k in sorted(set(count[:, l].tolist()))}}
    for name, pos in (("none", [i for i in range(len(qs)) if count[i, l] == 0]),
                      ("one_or_more", [i for i in range(len(qs)) if count[i, l] >= 1])):
        X = d[:, [l]]
        if len(pos) < 2:
            if len(pos) == 1:
                rng.block(A.B_SPEC)
            r = {"status": "not computable: fewer than 2 questions", "n": len(pos)}
        else:
            e = A.Engine([np.array(pos, dtype=np.int64)], rng, A.B_SPEC)
            r = A.strip(e.run(X, test=False)[0])
        gen = float(np.mean([rr[("GEN-Q8", qids[i], L)] for i in pos])) if pos else None
        bio = float(np.mean([rr[("BIO-Q8", qids[i], L)] for i in pos])) if pos else None
        ent[name] = {"n": len(pos), "primary_difference": r, "mean_rr10_gen_q8": gen, "mean_rr10_bio_q8": bio}
    res["by_language"][L] = ent
(out_dir / "x7_results.json").write_text(json.dumps(A.clean(res), indent=1))
with open(out_dir / "x7_per_question.tsv", "w") as f:
    f.write("qid\tlanguage\tn_identifying_terms\tterms\n")
    for q in qids:
        for l, L in enumerate(LANGS):
            f.write("%s\t%s\t%d\t%s\n" % (q, L, len(terms[(q, L)]), " ".join(terms[(q, L)])))
for L in LANGS:
    e = res["by_language"][L]
    print(L, e["count_distribution"])
    for g in ("none", "one_or_more"):
        r = e[g]["primary_difference"]
        print("   ", g, e[g]["n"], r.get("estimate"), r.get("ci_lower"), r.get("ci_upper"), "GEN", e[g]["mean_rr10_gen_q8"], "BIO", e[g]["mean_rr10_bio_q8"])
