"""Independent fault check of the run of record (specification section 9, items 1, 3, 5).
Reads each score file and counts rows, columns, non-finite values and duplicate keys.
It reads no ranking and computes no result."""
import gzip, json, math, sys, hashlib
from pathlib import Path
root = Path(__file__).resolve().parent
ids = [l for l in (root / "corpus_ids.txt").read_text().split("\n") if l]
qs = [l.split("\t") for l in (root / "questions.tsv").read_text().split("\n")[1:] if l]
ND = len(ids)
out = {"documents": ND, "questions": len(qs), "files": {}}
bad = 0
for v in ["BM25", "E5", "BGE", "GEN-Q8", "BIO-Q8", "GEN-BF16", "BIO-BF16"]:
    for i in ["TA", "A"]:
        p = root / "scores" / f"{v}__{i}.tsv.gz"
        rows = 0; nonfinite = 0; wrongcols = 0; keys = set(); conds = {}; qids = set()
        with gzip.open(p, "rt") as f:
            for line in f:
                parts = line.rstrip("\n").split("\t")
                rows += 1
                keys.add((parts[0], parts[1])); qids.add(parts[0])
                conds[parts[1]] = conds.get(parts[1], 0) + 1
                vals = parts[2:]
                if len(vals) != ND: wrongcols += 1
                for x in vals:
                    try:
                        if not math.isfinite(float(x)): nonfinite += 1
                    except ValueError:
                        nonfinite += 1
        rec = {"rows": rows, "distinct_keys": len(keys), "distinct_questions": len(qids),
               "rows_per_condition": conds, "rows_with_wrong_column_count": wrongcols,
               "non_finite_values": nonfinite,
               "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
        rec["pass"] = (rows == 600 and len(keys) == 600 and len(qids) == 150 and wrongcols == 0
                       and nonfinite == 0 and all(c == 150 for c in conds.values()) and len(conds) == 4)
        bad += 0 if rec["pass"] else 1
        out["files"][f"{v}__{i}"] = rec
        print(f"{v}__{i}", rec["pass"], rows, wrongcols, nonfinite, conds, flush=True)
out["files_failing"] = bad
(root / "logs" / "fault_check_after_run.json").write_text(json.dumps(out, indent=1))
sys.exit(1 if bad else 0)
