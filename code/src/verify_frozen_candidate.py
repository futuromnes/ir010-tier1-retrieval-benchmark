"""Independent recheck of questions/frozen_candidate.jsonl before the freeze. Standard library only.

    python src/verify_frozen_candidate.py

It does not reuse the merge. It reads the candidate file, the original drafts, the founder's review sheet and
the corpus, and confirms:
  A. each kept question is a final question, in sampling order, with the sampled target and area
  B. the original draft text stored with each kept question equals questions/final_questions.jsonl
  C. the text kept for each version equals the founder's edit where he made one, and the draft where he did not
  D. all six of the founder's judgements are Y and no exclusion rule is set
  E. checks 1 to 5 and 7 pass on the text kept (check 6, near duplicates, is run across the whole set)
Writes questions/mechanical_check_report_frozen_candidate.json. No retrieval system is imported or run.
"""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import checks  # noqa: E402

VERSIONS = ("en", "hi_dev", "hi_rom", "hinglish")
CHECK_OF = {"copy": 1, "overlap": 2, "script": 3, "length": 4, "mixing": 5, "extra_source_words": 7, "form": "form"}


def jl(p):
    return [json.loads(l) for l in open(ROOT / p, encoding="utf-8")]


def main():
    params = json.loads((ROOT / "drafting/frozen_check_parameters.json").read_text())
    checks.EXTRA_SOURCE_WORDS_MAX = params["extra_source_words_max"]
    checks.HINGLISH_BAND = tuple(params["hinglish_band"])
    checks.MIXING_GAP_MIN = params["mixing_gap_min"]
    docs = {}
    for d in jl("data/corpus.jsonl"):
        docs[d["id"]] = d
    final = jl("questions/final_questions.jsonl")
    kept = jl("questions/frozen_candidate.jsonl")
    sheet = {r["qid"]: r for r in csv.DictReader(open(ROOT / "review/review_sheet.csv", encoding="utf-8-sig"))}
    problems, per_check, edited = [], Counter(), Counter()
    by_qid = {q["qid"]: q for q in final}
    order = [q["qid"] for q in final if q["qid"] in {k["qid"] for k in kept}]
    if [k["qid"] for k in kept] != order:
        problems.append("A: kept questions are not in sampling order")
    for k in kept:
        q, row = by_qid.get(k["qid"]), sheet.get(k["qid"])
        if q is None or row is None:
            problems.append("A: %s is not a reviewed final question" % k["qid"])
            continue
        if (k["target_id"], k["area"]) != (q["target_id"], q["area"]) or row["target_id"] != q["target_id"]:
            problems.append("A: %s target or area differs" % k["qid"])
        if k["question_draft"] != q["question"]:
            problems.append("B: %s stored draft differs from the original" % k["qid"])
        for v in VERSIONS:
            edit = (row.get(v + "_edit") or "").strip()
            want = edit if edit else q["question"][v]
            if k["question"][v] != want:
                problems.append("C: %s %s kept text is neither the edit nor the draft" % (k["qid"], v))
            if k["question"][v] != q["question"][v]:
                edited[v] += 1
        if any((row.get(j) or "").strip().upper() != "Y" for j in k["judgements"]) or len(k["judgements"]) != 6:
            problems.append("D: %s has a judgement that is not Y" % k["qid"])
        if (row.get("exclude_rule_E1_to_E5") or "").strip():
            problems.append("D: %s has an exclusion rule but was kept" % k["qid"])
        d = docs[k["target_id"]]
        fails, _ = checks.check_one(k["question"], d["title"], d["text"], params["overlap_cap"])
        for f in fails:
            per_check[str(CHECK_OF[f.split(":")[0]])] += 1
            problems.append("E: %s fails %s" % (k["qid"], f))
    dups = checks.near_duplicates([(k["qid"], k["question"]["en"]) for k in kept])
    for a, b, j in dups:
        problems.append("E: check 6, %s and %s are near duplicates (%.2f)" % (a, b, j))
    areas = Counter(k["area"] for k in kept)
    rep = {"file": "questions/frozen_candidate.jsonl", "questions": len(kept), "areas": len(areas),
           "questions_per_area": dict(areas), "queries_per_condition": {v: len(kept) for v in VERSIONS},
           "queries_total": len(kept) * len(VERSIONS),
           "versions_whose_kept_text_differs_from_the_draft": dict(edited),
           "questions_with_any_edit": sum(1 for k in kept if k["question"] != by_qid[k["qid"]]["question"]),
           "failures_by_check": {str(c): per_check.get(str(c), 0) for c in (1, 2, 3, 4, 5, 7, "form")},
           "check_6_near_duplicate_pairs": len(dups), "problems": problems}
    (ROOT / "questions/mechanical_check_report_frozen_candidate.json").write_text(
        json.dumps(rep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
