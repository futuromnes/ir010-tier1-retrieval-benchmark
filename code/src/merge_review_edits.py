"""Merge the founder's review into the question set, under protocol v1.0 sections 9 and 10.

    python src/merge_review_edits.py              # report only: what is done, what is missing, what fails
    python src/merge_review_edits.py --finalise   # also write the candidate frozen set, if nothing is missing

Reads   questions/final_questions.jsonl, questions/reserve_questions.jsonl
        review/review_sheet.csv, and review/reserve_review_sheet.csv if a reserve is needed
Writes  review/merge_report.json                 always
        review/reserve_review_sheet.csv          created (once) with the reserves that are needed, for the founder
        questions/edit_log.jsonl                 every edit, text and every check measure before and after
        questions/exclusions.csv                 every exclusion with its rule and reason
        with --finalise, and only if complete:
        questions/frozen_candidate.jsonl         the questions kept, in sampling order
        questions/questions.tsv                  qid, area_number, target_id  (statistical specification, section 15)

Rules applied (protocol v1.0):
  - all seven mechanical checks must pass on the text kept; a question that still fails is excluded under E4
  - an excluded final question is replaced only by the reserve of the same clinical area, which must itself be
    reviewed and pass; otherwise the area has one question fewer
  - an edit that raises the English overlap or adds a source term to any version is marked

No retrieval system is used or imported. Standard library only.
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import checks  # noqa: E402

VERSIONS = ("en", "hi_dev", "hi_rom", "hinglish")
JUDGEMENTS = ("answerable_Y_N", "unambiguous_Y_N", "same_meaning_Y_N", "hi_dev_natural_Y_N", "hi_rom_natural_Y_N",
              "hinglish_natural_Y_N")
RULES = ("E1", "E2", "E3", "E4", "E5")
KEEP = ("overlap_en", "run_en", "run_hi_rom", "run_hinglish", "english_share_hinglish", "english_share_hi_rom",
        "source_terms_en", "source_terms_hi_dev", "source_terms_hi_rom", "source_terms_hinglish",
        "extra_source_words_hinglish", "extra_source_words_hi_rom", "extra_source_words_hi_dev")


def load_jsonl(path):
    return [json.loads(l) for l in open(path, encoding="utf-8")]


def load_sheet(path):
    if not path.exists():
        return {}
    return {r["qid"]: r for r in csv.DictReader(open(path, encoding="utf-8-sig"))}


def review_one(q, row, doc, cap):
    """Returns a dict describing the state of one question after the founder's row is applied."""
    out = {"qid": q["qid"], "target_id": q["target_id"], "area": q["area"], "set": q["set"]}
    if row is None:
        out.update(status="not_reviewed", missing=list(JUDGEMENTS))
        return out
    judg = {k: (row.get(k) or "").strip().upper() for k in JUDGEMENTS}
    rule = (row.get("exclude_rule_E1_to_E5") or "").strip().upper()
    notes = (row.get("notes") or "").strip()
    new = dict(q["question"])
    edited = []
    for v in VERSIONS:
        e = (row.get(v + "_edit") or "").strip()
        if e and e != q["question"][v]:
            new[v] = e
            edited.append(v)
    f0, m0 = checks.check_one(q["question"], doc["title"], doc["text"], cap)
    f1, m1 = checks.check_one(new, doc["title"], doc["text"], cap)
    out.update(judgements=judg, edited_versions=edited, question=new, question_draft=q["question"],
               fails_before=f0, fails_after=f1, measures_before={k: m0[k] for k in KEEP},
               measures_after={k: m1[k] for k in KEEP}, notes=notes)
    marks = []
    if edited:
        if m1["overlap_en"] > m0["overlap_en"] + 1e-9:
            marks.append("raises_english_overlap")
        for v in VERSIONS:
            if m1["source_terms_" + v] > m0["source_terms_" + v]:
                marks.append("adds_source_term:" + v)
    out["edit_marks"] = marks
    if rule:
        if rule not in RULES:
            out.update(status="bad_exclusion_rule", missing=["exclude_rule_E1_to_E5 must be one of E1 to E5"])
        elif not notes:
            out.update(status="exclusion_needs_reason", missing=["notes: one-line reason for the exclusion"])
        else:
            out.update(status="excluded", rule=rule, reason=notes)
        return out
    missing = [k for k in JUDGEMENTS if judg[k] not in ("Y", "N")]
    if missing:
        out.update(status="review_incomplete", missing=missing)
    elif "N" in judg.values():
        out.update(status="judged_no_without_exclusion",
                   missing=["a judgement is N: edit until it is Y, or exclude under E3 or E5 with a reason"])
    elif f1:
        out.update(status="fails_checks", missing=["edit so that every check passes, or it is excluded under E4"])
    else:
        out.update(status="kept")
    return out


def main():
    finalise = "--finalise" in sys.argv
    params = json.loads((ROOT / "drafting" / "frozen_check_parameters.json").read_text())
    checks.EXTRA_SOURCE_WORDS_MAX = params["extra_source_words_max"]
    checks.HINGLISH_BAND = tuple(params["hinglish_band"])
    checks.MIXING_GAP_MIN = params["mixing_gap_min"]
    cap = params["overlap_cap"]
    docs = {}
    for l in open(ROOT / "data" / "corpus.jsonl", encoding="utf-8"):
        d = json.loads(l)
        docs[d["id"]] = d
    final = load_jsonl(ROOT / "questions" / "final_questions.jsonl")
    reserve = {q["area"]: q for q in load_jsonl(ROOT / "questions" / "reserve_questions.jsonl")}
    sheet = load_sheet(ROOT / "review" / "review_sheet.csv")
    rsheet_path = ROOT / "review" / "reserve_review_sheet.csv"
    rsheet = load_sheet(rsheet_path)

    states = [review_one(q, sheet.get(q["qid"]), docs[q["target_id"]], cap) for q in final]
    if finalise:                       # a question still failing a check at this point is excluded under E4
        for s in states:
            if s["status"] == "fails_checks":
                s.update(status="excluded", rule="E4", reason="fails: " + "; ".join(s["fails_after"]))

    kept, exclusions, pending, reserves_needed, used_areas = [], [], [], [], set()
    for s in states:
        if s["status"] == "kept":
            kept.append(s)
        elif s["status"] == "excluded":
            exclusions.append(s)
            r = reserve.get(s["area"])
            if r is None or s["area"] in used_areas:
                s["replacement"] = "none: the area's reserve is already used"
                continue
            used_areas.add(s["area"])
            rs = review_one(r, rsheet.get(r["qid"]), docs[r["target_id"]], cap)
            if finalise and rs["status"] == "fails_checks":
                rs.update(status="excluded", rule="E4", reason="fails: " + "; ".join(rs["fails_after"]))
            if rs["status"] == "kept":
                rs.update(replaces=s["qid"])
                kept.append(rs)
                s["replacement"] = r["qid"]
            elif rs["status"] == "excluded":
                rs["replacement"] = ""
                exclusions.append(rs)
                s["replacement"] = "none: the reserve %s was also excluded" % r["qid"]
            else:
                reserves_needed.append(r)
                pending.append(rs)
                s["replacement"] = "awaiting review of reserve %s" % r["qid"]
        else:
            pending.append(s)

    dups = checks.near_duplicates([(k["qid"], k["question"]["en"]) for k in kept])
    for a, b, j in dups:               # the later one in sampling order must be edited
        pending.append({"qid": max(a, b), "status": "near_duplicate", "missing": ["too close to %s (%.2f)" % (min(a, b), j)]})

    if reserves_needed:
        have = set(rsheet)
        cols = list(next(iter(sheet.values())).keys())
        rows = list(rsheet.values())
        for r in reserves_needed:
            if r["qid"] not in have:
                d = docs[r["target_id"]]
                rows.append({**{c: "" for c in cols}, "qid": r["qid"], "target_id": r["target_id"], "doi": d["doi"],
                             "area": r["area"], "flags": "; ".join(r.get("flags", [])),
                             **{v + "_draft": r["question"][v] for v in VERSIONS}})
        with open(rsheet_path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)

    with open(ROOT / "questions" / "edit_log.jsonl", "w", encoding="utf-8") as f:
        for s in states + [k for k in kept if k["set"] == "reserve"]:
            if s.get("edited_versions"):
                f.write(json.dumps({k: s[k] for k in ("qid", "edited_versions", "question_draft", "question", "notes",
                                                      "measures_before", "measures_after", "fails_before",
                                                      "fails_after", "edit_marks")}, ensure_ascii=False) + "\n")
    with open(ROOT / "questions" / "exclusions.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["qid", "set", "area", "doc_type", "rule", "reason", "replacement"])
        for s in exclusions:
            w.writerow([s["qid"], s["set"], s["area"], docs[s["target_id"]]["doc_type"], s["rule"], s["reason"],
                        s.get("replacement", "")])

    area_counts = {}
    for k in kept:
        area_counts[k["area"]] = area_counts.get(k["area"], 0) + 1
    report = {
        "reviewed_rows": sum(1 for s in states if s["status"] != "not_reviewed"
                             and not (s["status"] == "review_incomplete" and len(s["missing"]) == len(JUDGEMENTS))),
        "final_questions": len(final), "kept": len(kept),
        "excluded": [(s["qid"], s["rule"], s.get("replacement", "")) for s in exclusions],
        "pending": {s["qid"]: {"status": s["status"], "needs": s.get("missing", [])} for s in pending},
        "edited": sum(1 for s in states if s.get("edited_versions")),
        "edits_marked": {s["qid"]: s["edit_marks"] for s in states if s.get("edit_marks")},
        "questions_per_area": area_counts, "ready_to_finalise": not pending,
    }
    (ROOT / "review" / "merge_report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print(json.dumps({**report, "pending": len(pending), "edits_marked": len(report["edits_marked"])}, indent=1))

    if finalise:
        if pending:
            print("NOT FINALISED: %d questions still need the founder. See review/merge_report.json." % len(pending))
            sys.exit(1)
        order = {q["qid"]: i for i, q in enumerate(final)}
        kept.sort(key=lambda k: order[k.get("replaces", k["qid"])])      # a reserve takes the excluded question's place
        with open(ROOT / "questions" / "frozen_candidate.jsonl", "w", encoding="utf-8") as f:
            for k in kept:
                rec = {x: k[x] for x in ("qid", "target_id", "area", "set", "question", "question_draft",
                                         "edited_versions", "judgements", "measures_after")}
                if "replaces" in k:
                    rec["replaces"] = k["replaces"]
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        with open(ROOT / "questions" / "questions.tsv", "w", encoding="utf-8") as f:
            f.write("qid\tarea_number\ttarget_id\n")
            for k in kept:
                f.write("%s\t%s\t%s\n" % (k["qid"], docs[k["target_id"]]["subfield_id"], k["target_id"]))
        print("Candidate frozen set written: %d questions." % len(kept))


if __name__ == "__main__":
    main()
