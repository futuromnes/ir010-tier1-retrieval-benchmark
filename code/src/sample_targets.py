"""Draw the final, reserve and calibration targets from the frozen corpus. Standard library only.

Run once, after the corpus is frozen and before any question exists:
    python src/sample_targets.py

Design: 15 clinical areas. In each area 13 documents are drawn without replacement with a fixed seed:
the first 10 are FINAL targets, the next 1 is a RESERVE target, the last 2 are CALIBRATION targets.
Totals: 150 final, 15 reserve, 30 calibration. The three sets are disjoint by construction.
The final list is then put in one seeded random order (the "sampling order"). The reserve list too.
"""
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED_DRAW = 2026121901      # the draw inside each area uses SEED_DRAW + area index
SEED_ORDER_FINAL = 2026121902
SEED_ORDER_RESERVE = 2026121903
SEED_ORDER_CALIBRATION = 2026121904
N_FINAL, N_RESERVE, N_CALIB = 10, 1, 2


def main():
    corpus_path = ROOT / "data" / "corpus.jsonl"
    docs = [json.loads(l) for l in open(corpus_path, encoding="utf-8")]
    areas = sorted({d["area"] for d in docs})
    assert len(areas) == 15, areas
    final, reserve, calib = [], [], []
    for ai, area in enumerate(areas):
        ids = sorted((d["id"] for d in docs if d["area"] == area), key=lambda x: int(x[1:]))
        picked = random.Random(SEED_DRAW + ai).sample(ids, N_FINAL + N_RESERVE + N_CALIB)
        final += [(x, area) for x in picked[:N_FINAL]]
        reserve += [(x, area) for x in picked[N_FINAL:N_FINAL + N_RESERVE]]
        calib += [(x, area) for x in picked[N_FINAL + N_RESERVE:]]
    random.Random(SEED_ORDER_FINAL).shuffle(final)
    random.Random(SEED_ORDER_RESERVE).shuffle(reserve)
    random.Random(SEED_ORDER_CALIBRATION).shuffle(calib)
    all_ids = [x for x, _ in final + reserve + calib]
    assert len(set(all_ids)) == len(all_ids) == 195
    by_id = {d["id"]: d for d in docs}

    def rows(lst, prefix):
        return [{"order": i + 1, "qid": "%s%03d" % (prefix, i + 1), "target_id": x, "area": a,
                 "doc_type": by_id[x]["doc_type"], "year": by_id[x]["year"]} for i, (x, a) in enumerate(lst)]

    out = {
        "corpus_sha256": hashlib.sha256(open(corpus_path, "rb").read()).hexdigest(),
        "seeds": {"draw_within_area_base": SEED_DRAW, "order_final": SEED_ORDER_FINAL,
                  "order_reserve": SEED_ORDER_RESERVE, "order_calibration": SEED_ORDER_CALIBRATION},
        "rule": "areas sorted by name; ids sorted by OpenAlex number; random.Random(seed + area index).sample(ids, 13); "
                "first 10 final, next 1 reserve, last 2 calibration; each list then shuffled once with its own seed",
        "python_random": "Python 3.9 random module (Mersenne Twister)",
        "final": rows(final, "F"), "reserve": rows(reserve, "R"), "calibration": rows(calib, "C"),
    }
    p = ROOT / "data" / "targets.json"
    p.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print("final", len(final), "reserve", len(reserve), "calibration", len(calib))
    for name in ("final", "reserve", "calibration"):
        t = {}
        for r in out[name]:
            t[r["doc_type"]] = t.get(r["doc_type"], 0) + 1
        print(name, "by doc type", t)
    print("targets.json sha256", hashlib.sha256(p.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
