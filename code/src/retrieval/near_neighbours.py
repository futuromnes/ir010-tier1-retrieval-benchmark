"""Near-neighbour list for sensitivity analysis S9 (statistical specification, section 6, S9).

    python src/retrieval/near_neighbours.py --questions <questions.tsv of the frozen question list> --out <file>

Uses documents only: the document vectors of the calibration gauge model (multilingual-e5-small,
"passage: " + title + ". " + abstract, L2-normalised) in models/cache, and the target identifier of each
question. No question text is read and no question is searched.

For each target: the largest dot product with any OTHER corpus document. Targets are sorted by that value,
largest first, ties by sampling order (the order of the lines of the question list). The first ceil(n / 10)
are the near-neighbour set. The output has their qids, one per line, in that sorted order.

Input: a tab-separated file with a header line and the columns qid and target_id (the questions.tsv of
specification section 15), one line per frozen question in sampling order.

The final near_neighbours.txt must be made only from the frozen question list, after exclusions are applied.
The script therefore refuses a list that is not all-calibration unless --frozen-list is given.
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_VECTORS = ROOT / "models" / "cache" / "e5_small_title_abstract.npy"


def read_question_list(path):
    lines = Path(path).read_text(encoding="utf-8").split("\n")
    header = lines[0].split("\t")
    qi, ti = header.index("qid"), header.index("target_id")
    out = []
    for line in lines[1:]:
        if line:
            f = line.split("\t")
            out.append((f[qi], f[ti]))
    if len({q for q, _ in out}) != len(out):
        raise SystemExit("repeated qid in %s" % path)
    return out


def largest_other_dot(M, row):
    """Largest dot product of document `row` with any other document, and that document's row. float32."""
    import numpy as np
    with np.errstate(all="ignore"):
        sims = M @ M[row]
    sims[row] = -np.inf
    j = int(np.argmax(sims))
    return sims[j], j


def near_neighbour_set(questions, ids, M):
    """questions: [(qid, target_id)] in sampling order. Returns (list of qids in the set, all rows sorted)."""
    pos = {x: i for i, x in enumerate(ids)}
    rows = []
    for order, (qid, target) in enumerate(questions):
        value, j = largest_other_dot(M, pos[target])
        rows.append({"qid": qid, "target_id": target, "order": order, "largest_dot": value, "nearest_id": ids[j]})
    rows.sort(key=lambda r: (-float(r["largest_dot"]), r["order"]))
    k = math.ceil(len(rows) / 10)
    return [r["qid"] for r in rows[:k]], rows


def main(argv=None):
    import numpy as np
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--questions", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--details", help="optional TSV with every target, its value and its nearest document")
    ap.add_argument("--vectors", default=str(DEFAULT_VECTORS))
    ap.add_argument("--frozen-list", action="store_true",
                    help="state that --questions is the frozen question list (needed for any non-calibration list)")
    args = ap.parse_args(argv)
    questions = read_question_list(args.questions)
    calibration_only = all(q.startswith("C") for q, _ in questions)
    if not calibration_only and not args.frozen_list:
        print("REFUSED: the list holds final or reserve qids. Give --frozen-list only when it is the frozen "
              "question list, after exclusions.", file=sys.stderr)
        return 3
    inside = ROOT / "analysis" / "calibration_inputs"
    if calibration_only and inside.resolve() not in Path(args.out).resolve().parents:
        print("REFUSED: a list made from calibration targets is a test and is written only inside %s." % inside,
              file=sys.stderr)
        return 3
    # data/corpus_ids.txt has two columns (identifier, DOI); only the identifier is used
    ids = [l.split("\t")[0] for l in (ROOT / "data" / "corpus_ids.txt").read_text(encoding="utf-8").split("\n") if l]
    corpus_ids = [json.loads(l)["id"] for l in open(ROOT / "data" / "corpus.jsonl", encoding="utf-8")]
    M = np.load(args.vectors)
    if ids != corpus_ids or M.shape[0] != len(ids) or M.dtype != np.float32:
        print("the vectors or data/corpus_ids.txt do not match the corpus", file=sys.stderr)
        return 2
    norms = np.sqrt((M.astype(np.float64) ** 2).sum(axis=1))
    if not np.isfinite(M).all() or abs(norms - 1).max() > 1e-4:
        print("the document vectors are not finite unit vectors", file=sys.stderr)
        return 2
    chosen, rows = near_neighbour_set(questions, ids, M)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_bytes(("".join(q + "\n" for q in chosen)).encode("utf-8"))
    if args.details:
        with open(args.details, "w", encoding="utf-8", newline="\n") as f:
            f.write("position\tqid\ttarget_id\tlargest_dot\tnearest_id\tin_set\n")
            for i, r in enumerate(rows):
                f.write("%d\t%s\t%s\t%.8f\t%s\t%d\n" % (i + 1, r["qid"], r["target_id"], float(r["largest_dot"]),
                                                       r["nearest_id"], int(i < len(chosen))))
    print(json.dumps({"questions": len(questions), "set_size": len(chosen), "out": str(args.out),
                      "vectors": str(args.vectors),
                      "vectors_sha256": hashlib.sha256(Path(args.vectors).read_bytes()).hexdigest(),
                      "calibration_test": calibration_only}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
