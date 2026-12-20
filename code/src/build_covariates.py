"""Write covariates.tsv for the exploratory analyses of specification section 8.

Written on 20 December 2026, after the run of record, because no builder existed. Every value was
fixed before the run: it comes from the frozen question file, the frozen corpus, or the token counts
that the E5 run log recorded for documents. No score and no ranking is read.

  overlap_en, english_share_hinglish, english_share_hi_rom: measures stored with each frozen question
  doc_type: the corpus label of the target (rct is written as trial)
  year: the corpus year of the target
  e5_truncated: 1 if the target, with its title, is over the 512-token limit of multilingual-e5-base
                (list recorded in run_of_record/logs/E5__TA.runlog.json), else 0
"""
import json, sys
from pathlib import Path
root = Path(__file__).resolve().parent.parent
out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "run_of_record"
qs = [json.loads(l) for l in open(root / "questions" / "frozen_candidate.jsonl")]
corp = {}
for l in open(root / "data" / "corpus.jsonl"):
    c = json.loads(l)
    corp[c["id"]] = c
cut = set(json.load(open(root / "run_of_record" / "logs" / "E5__TA.runlog.json"))["token_limits"]["targets_over_limit_ids"])
names = {"rct": "trial", "systematic_review": "systematic_review", "guideline": "guideline"}
rows = ["qid\toverlap_en\tdoc_type\tyear\tenglish_share_hinglish\tenglish_share_hi_rom\te5_truncated"]
for q in qs:
    t = corp[q["target_id"]]
    m = q["measures_after"]
    rows.append("\t".join([q["qid"], repr(float(m["overlap_en"])), names[t["doc_type"]], str(int(t["year"])),
                           repr(float(m["english_share_hinglish"])), repr(float(m["english_share_hi_rom"])),
                           "1" if q["target_id"] in cut else "0"]))
(out_dir / "covariates.tsv").write_text("\n".join(rows) + "\n")
print(len(rows) - 1, "questions;", sum(r.endswith("\t1") for r in rows), "targets cut for E5")
