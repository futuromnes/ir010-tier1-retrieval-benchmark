"""Write the founder's review files from the drafted final questions. Standard library only.

    python src/make_review_files.py

Reads  questions/final_questions.jsonl  (one line per final question, sampling order)
Writes review/first_10_for_timing.md, review/all_150_for_review.md, review/review_sheet.csv
The first 10 are the first 10 in sampling order. They are not chosen.
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSIONS = [("en", "English"), ("hi_dev", "Hindi (Devanagari)"), ("hi_rom", "Romanised Hindi"), ("hinglish", "Hinglish")]


def block(n, q, d):
    doi = d["doi"]
    out = []
    out.append("## %d. %s" % (n, q["qid"]))
    out.append("")
    out.append("Area: %s. Type: %s. Year: %s." % (d["area"], d["doc_type"].replace("_", " "), d["year"]))
    if q.get("flags"):
        out.append("")
        out.append("**FLAGGED by the mechanical checks, needs your decision:** %s" % "; ".join(q["flags"]))
    if q["question"].get("unsuitable"):
        out.append("")
        out.append("**The drafting model marked this abstract as possibly unsuitable:** %s" % q["question"].get("unsuitable_reason", ""))
    out.append("")
    out.append("**Title.** %s" % d["title"])
    out.append("")
    out.append("**Abstract.** %s" % d["text"])
    out.append("")
    out.append("**Source.** [%s](%s). Journal: %s. OpenAlex record: [%s](%s)." % (doi, doi, d.get("journal") or "not recorded", d["id"], d["openalex_id"]))
    out.append("")
    out.append("**Licence.** CC BY according to the OpenAlex record. Not checked at the publisher's page. Private review copy.")
    out.append("")
    out.append("**Fact the question is about (drafter's note).** %s" % q["question"]["source_fact"])
    out.append("")
    out.append("**Expected answer (drafter's note).** %s" % q["question"]["answer"])
    out.append("")
    out.append("| Version | Question |")
    out.append("|---|---|")
    for key, label in VERSIONS:
        out.append("| %s | %s |" % (label, q["question"][key].replace("|", "/")))
    out.append("")
    out.append("**Your review** (circle or mark one)")
    out.append("")
    out.append("| Check | Answer |")
    out.append("|---|---|")
    out.append("| Can it be answered from this abstract? | Yes / No |")
    out.append("| Is it unambiguous? | Yes / No |")
    out.append("| Do the four versions mean the same? | Yes / No |")
    out.append("| Hindi (Devanagari) natural? | Yes / No |")
    out.append("| Romanised Hindi natural, as you would type it? | Yes / No |")
    out.append("| Hinglish natural, as you would type it? | Yes / No |")
    out.append("")
    out.append("**Your edits** (leave blank to keep the draft)")
    out.append("")
    out.append("| Version | Your wording |")
    out.append("|---|---|")
    for key, label in VERSIONS:
        out.append("| %s | &nbsp; |" % label)
    out.append("| Notes, or exclude (give rule E1 to E5) | &nbsp; |")
    out.append("")
    return "\n".join(out)


HEAD_10 = """# IR-010 Tier 1: first 10 questions for review

Private. 18 December 2026. For the founder only. Machine-drafted questions, not yet reviewed.

**Please time yourself: note the clock when you start question 1 and when you finish question 10, and write both times here. Start: ............ Finish: ............**

These are the first 10 final questions in sampling order. They were not chosen. No search system has been run on them.

For each question: read the abstract, read the four versions, answer the six checks, and rewrite any version that is wrong or that you would not type that way. Your Romanised Hindi and Hinglish spelling is the standard. Change spellings freely.

Rules the questions must keep after your edits: no four words in a row copied from the title or abstract; the question must still point to this abstract; all four versions must ask the same thing. A script checks the first rule again after your edits.

Your review covers language and fidelity to the source. It does not make the questions clinically validated.

To record your answers you can write on this file, or fill in `review/review_sheet.csv` (one row per question), which is the file your edits are merged from.

"""

HEAD_ALL = """# IR-010 Tier 1: all 150 questions for review

Private. 18 December 2026. For the founder only. Machine-drafted questions, not yet reviewed. Sampling order. No search system has been run on them.

Instructions are the same as in `first_10_for_timing.md`. Record answers in `review/review_sheet.csv`.

Questions marked FLAGGED failed a mechanical check twice and need your edit or an exclusion.

"""


def main():
    docs = {}
    for l in open(ROOT / "data" / "corpus.jsonl", encoding="utf-8"):
        d = json.loads(l)
        docs[d["id"]] = d
    qs = [json.loads(l) for l in open(ROOT / "questions" / "final_questions.jsonl", encoding="utf-8")]
    assert all(q["qid"].startswith("F") for q in qs)
    qs.sort(key=lambda q: q["qid"])
    (ROOT / "review").mkdir(exist_ok=True)
    with open(ROOT / "review" / "first_10_for_timing.md", "w", encoding="utf-8") as f:
        f.write(HEAD_10 + "\n".join(block(i + 1, q, docs[q["target_id"]]) for i, q in enumerate(qs[:10])))
    with open(ROOT / "review" / "all_150_for_review.md", "w", encoding="utf-8") as f:
        f.write(HEAD_ALL + "\n".join(block(i + 1, q, docs[q["target_id"]]) for i, q in enumerate(qs)))
    cols = ["order", "qid", "target_id", "doi", "area", "flags",
            "en_draft", "hi_dev_draft", "hi_rom_draft", "hinglish_draft",
            "answerable_Y_N", "unambiguous_Y_N", "same_meaning_Y_N",
            "hi_dev_natural_Y_N", "hi_rom_natural_Y_N", "hinglish_natural_Y_N",
            "en_edit", "hi_dev_edit", "hi_rom_edit", "hinglish_edit", "exclude_rule_E1_to_E5", "notes"]
    with open(ROOT / "review" / "review_sheet.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for i, q in enumerate(qs):
            d = docs[q["target_id"]]
            w.writerow([i + 1, q["qid"], q["target_id"], d["doi"], d["area"], "; ".join(q.get("flags") or []),
                        q["question"]["en"], q["question"]["hi_dev"], q["question"]["hi_rom"], q["question"]["hinglish"]]
                       + [""] * 12)
    print("wrote review files for", len(qs), "questions")


if __name__ == "__main__":
    main()
