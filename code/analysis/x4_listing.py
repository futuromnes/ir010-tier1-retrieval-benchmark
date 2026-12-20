"""X4: for the questions with the largest absolute primary difference in HINGLISH, list what each of the two
Gemma files ranked above the target (index TA). A listing for the reading; it computes no estimate."""
import json, gzip, sys
from pathlib import Path
import numpy as np
root = Path(__file__).resolve().parent.parent
res = json.load(open(root / "analysis/final/py/results.json"))
sel = [x["qid"] for x in res["exploratory"]["X4"]["questions"]]
dval = {x["qid"]: x["d_hinglish"] for x in res["exploratory"]["X4"]["questions"]}
ids = [l for l in open(root / "run_of_record/corpus_ids.txt").read().split("\n") if l]
pos = {d: i for i, d in enumerate(ids)}
corp = {}
for l in open(root / "data/corpus.jsonl"):
    c = json.loads(l); corp[c["id"]] = c
qs = {json.loads(l)["qid"]: json.loads(l) for l in open(root / "questions/frozen_candidate.jsonl")}
rows = {}
for v in ("BIO-Q8", "GEN-Q8"):
    with gzip.open(root / f"run_of_record/scores/{v}__TA.tsv.gz", "rt") as f:
        for line in f:
            if line[:4] in sel and line[5:14] == "HINGLISH\t":
                p = line.rstrip("\n").split("\t")
                rows[(v, p[0])] = np.array(p[2:], dtype=float)
out = []
for q in sel:
    Q = qs[q]; t = Q["target_id"]
    rec = {"qid": q, "d_hinglish": dval[q], "hinglish": Q["question"]["hinglish"], "en": Q["question"]["en"],
           "answer": Q["question"]["answer"], "target_title": corp[t]["title"], "area": Q["area"], "above": {}}
    for v in ("BIO-Q8", "GEN-Q8"):
        s = rows[(v, q)]; ts = s[pos[t]]
        above = [i for i in np.argsort(-s, kind="stable") if s[i] > ts]
        rec["above"][v] = {"n_above": len(above), "first": [{"id": ids[i], "title": corp[ids[i]]["title"],
                            "abstract_start": corp[ids[i]]["text"][:int(sys.argv[1]) if len(sys.argv) > 1 else 300]} for i in above[:5]]}
    out.append(rec)
(root / "analysis/final/x4_listing.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
for r in out:
    print("###", r["qid"], "d=%.3f" % r["d_hinglish"], "|", r["area"])
    print("Q:", r["en"]); print("A:", r["answer"][:150]); print("T:", r["target_title"][:140])
    for v in ("BIO-Q8", "GEN-Q8"):
        a = r["above"][v]; print("  %s above=%d" % (v, a["n_above"]))
        for x in a["first"][:3]: print("     -", x["title"][:120], "//", x["abstract_start"][:130].replace("\n", " "))
