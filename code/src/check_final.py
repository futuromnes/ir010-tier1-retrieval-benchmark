"""Mechanical checks on the final and reserve questions. NO retrieval system is imported or run here.

    python src/check_final.py            # checks the latest draft of every question, writes reports
    python src/check_final.py --build    # also writes questions/final_questions.jsonl and reserve_questions.jsonl

Draft files: questions/raw/questions_draft.jsonl, questions/raw/questions_redraft1.jsonl (and the same
under questions/raw_reserve). A redraft replaces the first draft of the same qid. Standard library only.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import checks  # noqa: E402  (text checks only)


def load(folder):
    first, second = {}, {}
    p = ROOT / folder / "questions_draft.jsonl"
    if p.exists():
        for l in open(p, encoding="utf-8"):
            r = json.loads(l)
            first[r["qid"]] = r
    p = ROOT / folder / "questions_redraft1.jsonl"
    if p.exists():
        for l in open(p, encoding="utf-8"):
            r = json.loads(l)
            second[r["qid"]] = r
    return first, second


def run(folder, label, params, docs, build):
    first, second = load(folder)
    rows, report = [], {"set": label, "drafted": len(first), "redrafted": len(second), "first_pass_failures": {},
                        "still_failing_after_redraft": {}, "not_parsed": []}
    for qid in sorted(first):
        r1 = first[qid]
        d = docs[r1["target_id"]]
        f1 = ["not_parsed"] if not r1["ok"] else checks.check_one(r1["question"], d["title"], d["text"], params["overlap_cap"])[0]
        if f1:
            report["first_pass_failures"][qid] = f1
        use, fails, measures = r1, f1, None
        if qid in second:
            r2 = second[qid]
            f2 = ["not_parsed"] if not r2["ok"] else checks.check_one(r2["question"], d["title"], d["text"], params["overlap_cap"])[0]
            if r2["ok"] and (not f2 or not r1["ok"] or len(f2) <= len(f1)):
                use, fails = r2, f2
        if use["ok"]:
            fails, measures = checks.check_one(use["question"], d["title"], d["text"], params["overlap_cap"])
        if fails and qid in second:
            report["still_failing_after_redraft"][qid] = fails
        rows.append({"qid": qid, "target_id": use["target_id"], "area": use["area"], "set": label,
                     "draft_used": use["tag"], "prompt_sha256": use["prompt_sha256"], "model": use["model"],
                     "question": use["question"], "flags": fails, "measures": measures,
                     "first_draft_failures": f1})
    usable = [(r["qid"], r["question"]["en"]) for r in rows if r["question"]]
    dups = checks.near_duplicates(usable)
    report["near_duplicate_pairs"] = dups
    for a, b, j in dups:                       # the later question in sampling order is flagged
        for r in rows:
            if r["qid"] == max(a, b):
                r["flags"] = list(r["flags"]) + ["near_duplicate_of:%s:%.2f" % (min(a, b), j)]
    types = {}
    for fl in report["first_pass_failures"].values():
        for f in fl:
            k = ":".join(f.split(":")[:2])
            types[k] = types.get(k, 0) + 1
    report["first_pass_failure_types"] = types
    report["first_pass_failed_count"] = len(report["first_pass_failures"])
    report["flagged_for_founder_count"] = sum(1 for r in rows if r["flags"])
    report["flagged_for_founder"] = {r["qid"]: r["flags"] for r in rows if r["flags"]}
    report["marked_unsuitable_by_drafter"] = {r["qid"]: r["question"]["unsuitable_reason"] for r in rows
                                              if r["question"] and r["question"]["unsuitable"]}
    ms = [r["measures"] for r in rows if r["measures"]]
    if ms:
        ov = sorted(m["overlap_en"] for m in ms)
        report["overlap_en"] = {"min": ov[0], "median": ov[len(ov) // 2], "max": ov[-1]}
        report["english_share_hinglish_median"] = sorted(m["english_share_hinglish"] for m in ms)[len(ms) // 2]
        report["english_share_hi_rom_median"] = sorted(m["english_share_hi_rom"] for m in ms)[len(ms) // 2]
        report["words_en_median"] = sorted(m["words_en"] for m in ms)[len(ms) // 2]
    (ROOT / "questions").mkdir(exist_ok=True)
    (ROOT / "questions" / ("mechanical_check_report_%s.json" % label)).write_text(json.dumps(report, indent=1, ensure_ascii=False))
    if build:
        with open(ROOT / "questions" / ("%s_questions.jsonl" % label), "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return report


def recheck(label, params, docs):
    """Recompute flags on the existing question file with the current checks. The draft already chosen for each
    question is kept. Used after the round 1 critiques changed checks 5 and 7. No retrieval."""
    path = ROOT / "questions" / ("%s_questions.jsonl" % label)
    rows = [json.loads(l) for l in open(path, encoding="utf-8")]
    changed = {}
    for r in rows:
        d = docs[r["target_id"]]
        fails, measures = checks.check_one(r["question"], d["title"], d["text"], params["overlap_cap"])
        old = [f for f in r["flags"] if not f.startswith("near_duplicate_of")]
        if "flags_before_v1_0_checks" not in r:
            r["flags_before_v1_0_checks"] = r["flags"]
        if sorted(":".join(f.split(":")[:2]) for f in old) != sorted(":".join(f.split(":")[:2]) for f in fails):
            changed[r["qid"]] = {"before": old, "after": fails}
        r["flags"], r["measures"] = fails, measures
    for a, b, j in checks.near_duplicates([(r["qid"], r["question"]["en"]) for r in rows]):
        for r in rows:
            if r["qid"] == max(a, b):
                r["flags"] = list(r["flags"]) + ["near_duplicate_of:%s:%.2f" % (min(a, b), j)]
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    ms = [r["measures"] for r in rows]
    med = lambda k: sorted(m[k] for m in ms)[len(ms) // 2]
    report = {"set": label, "checks": "protocol v1.0 (after round 1 critiques)", "questions": len(rows),
              "flagged_for_founder_count": sum(1 for r in rows if r["flags"]),
              "flagged_for_founder": {r["qid"]: r["flags"] for r in rows if r["flags"]},
              "flags_changed_by_the_revised_checks": changed,
              "english_share_hinglish_median": med("english_share_hinglish"),
              "english_share_hi_rom_median": med("english_share_hi_rom"),
              "source_terms_mean_by_version": {v: round(sum(m["source_terms_" + v] for m in ms) / len(ms), 2)
                                               for v in ("en", "hi_dev", "hi_rom", "hinglish")}}
    (ROOT / "questions" / ("mechanical_check_report_%s_v1.0_checks.json" % label)).write_text(
        json.dumps(report, indent=1, ensure_ascii=False))
    return report


def main():
    build = "--build" in sys.argv
    params = json.loads((ROOT / "drafting" / "frozen_check_parameters.json").read_text())
    checks.EXTRA_SOURCE_WORDS_MAX = params["extra_source_words_max"]
    checks.HINGLISH_BAND = tuple(params["hinglish_band"])
    checks.MIXING_GAP_MIN = params["mixing_gap_min"]
    docs = {}
    for l in open(ROOT / "data" / "corpus.jsonl", encoding="utf-8"):
        d = json.loads(l)
        docs[d["id"]] = d
    if "--recheck" in sys.argv:
        for label in ("final", "reserve"):
            rep = recheck(label, params, docs)
            print(label, "flagged", rep["flagged_for_founder_count"], sorted(rep["flagged_for_founder"]),
                  "changed", rep["flags_changed_by_the_revised_checks"], rep["source_terms_mean_by_version"])
        return
    for folder, label in (("questions/raw", "final"), ("questions/raw_reserve", "reserve")):
        rep = run(folder, label, params, docs, build)
        print(label, "drafted", rep["drafted"], "first-pass failures", rep["first_pass_failed_count"],
              rep["first_pass_failure_types"], "redrafted", rep["redrafted"],
              "flagged for founder", rep["flagged_for_founder_count"], "near-dup pairs", len(rep["near_duplicate_pairs"]))
        print("  to redraft:", ",".join(sorted(rep["first_pass_failures"])))


if __name__ == "__main__":
    main()
