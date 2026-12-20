"""Tests of near_neighbours.py (specification section 6, S9). Documents and target identifiers only.

    .venv/bin/python src/retrieval/test_near_neighbours.py

Part 1 uses made-up vectors with a known answer. Part 2 runs the script on the 30 CALIBRATION targets and
checks the result against a separate computation. No final or reserve identifier is used.
"""
import json
import math
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from retrieval import near_neighbours as NN  # noqa: E402

CAL = ROOT / "analysis" / "calibration_inputs"


def test_toy_vectors_known_answer():
    import numpy as np
    deg = [0, 10, 100, 100, 200, 260, 265, 30, 150, 320, 325, 80]         # unit vectors in the plane, by angle
    M = np.array([[math.cos(math.radians(a)), math.sin(math.radians(a))] for a in deg], dtype=np.float32)
    ids = ["W%d" % (i + 1) for i in range(len(deg))]
    # Eleven questions, so the set has ceil(11 / 10) = 2 members.
    # W3 and W4 are the same vector: each has largest dot 1 with the other. The tie goes to the earlier line.
    order = ["W1", "W4", "W5", "W3", "W6", "W7", "W8", "W9", "W10", "W11", "W12"]
    questions = [("Q%02d" % (i + 1), t) for i, t in enumerate(order)]
    chosen, rows = NN.near_neighbour_set(questions, ids, M)
    assert chosen == ["Q02", "Q04"], chosen                               # W4 (line 2) before W3 (line 4)
    nxt = [r["qid"] for r in rows[2:6]]                                   # then the two 5-degree pairs
    assert sorted(nxt) == ["Q05", "Q06", "Q09", "Q10"]
    assert nxt.index("Q05") < nxt.index("Q06") and nxt.index("Q09") < nxt.index("Q10")   # within a pair: earlier line first
    assert rows[0]["nearest_id"] == "W3" and rows[1]["nearest_id"] == "W4"
    # the target itself is never its own neighbour: W1's nearest is W2 at 10 degrees
    w1 = [r for r in rows if r["target_id"] == "W1"][0]
    assert w1["nearest_id"] == "W2" and abs(float(w1["largest_dot"]) - math.cos(math.radians(10))) < 1e-6
    assert len(NN.near_neighbour_set(questions[:10], ids, M)[0]) == 1    # ceil(10 / 10)
    assert len(NN.near_neighbour_set(questions[:1], ids, M)[0]) == 1     # ceil(1 / 10)


def test_calibration_targets_against_separate_computation():
    import numpy as np
    qfile = CAL / "questions.tsv"
    assert qfile.exists(), "run src/export_calibration_inputs.py first"
    out, details = CAL / "near_neighbours.txt", CAL / "near_neighbours_details.tsv"
    r = subprocess.run([sys.executable, str(ROOT / "src" / "retrieval" / "near_neighbours.py"), "--questions", str(qfile),
                        "--out", str(out), "--details", str(details)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    chosen = out.read_text(encoding="utf-8").split()
    questions = NN.read_question_list(qfile)
    assert len(questions) == 30 and all(q.startswith("C") for q, _ in questions)
    assert len(chosen) == 3 and len(set(chosen)) == 3                    # ceil(30 / 10)
    # separate computation: whole similarity block in 64-bit, no shared code
    ids = [json.loads(l)["id"] for l in open(ROOT / "data" / "corpus.jsonl", encoding="utf-8")]
    pos = {x: i for i, x in enumerate(ids)}
    M = np.load(NN.DEFAULT_VECTORS).astype(np.float64)
    tcols = [pos[t] for _q, t in questions]
    with np.errstate(all="ignore"):
        sims = M[tcols] @ M.T
    sims[np.arange(len(tcols)), tcols] = -2.0
    best = sims.max(axis=1)
    expect = [questions[i][0] for i in sorted(range(len(questions)), key=lambda i: (-best[i], i))][:3]
    gaps = sorted(best, reverse=True)
    assert min(a - b for a, b in zip(gaps, gaps[1:])) > 1e-6, "values too close for a 32-bit against 64-bit comparison"
    assert chosen == expect, (chosen, expect)
    lines = details.read_text(encoding="utf-8").split("\n")
    assert lines[0].split("\t")[:4] == ["position", "qid", "target_id", "largest_dot"] and len(lines) == 32
    vals = [float(l.split("\t")[3]) for l in lines[1:31]]
    assert vals == sorted(vals, reverse=True) and all(0 < v < 1.0000001 for v in vals)
    print("    calibration test set: %s ; largest dot products %.4f to %.4f" % (" ".join(chosen), vals[0], vals[-1]))


def test_refusals():
    with tempfile.TemporaryDirectory() as d:
        q = Path(d) / "toy.tsv"
        q.write_text("qid\tarea_number\ttarget_id\nF001\t2730\tW1\n", encoding="utf-8")     # toy identifiers
        r = subprocess.run([sys.executable, str(ROOT / "src" / "retrieval" / "near_neighbours.py"), "--questions", str(q),
                            "--out", str(Path(d) / "near_neighbours.txt")], capture_output=True, text=True)
        assert r.returncode == 3 and "REFUSED" in r.stderr and not (Path(d) / "near_neighbours.txt").exists()
        study = ROOT / "analysis" / "near_neighbours.txt"
        before = study.read_bytes() if study.exists() else None
        r = subprocess.run([sys.executable, str(ROOT / "src" / "retrieval" / "near_neighbours.py"),
                            "--questions", str(CAL / "questions.tsv"), "--out", str(study)],
                           capture_output=True, text=True)
        assert r.returncode == 3 and "REFUSED" in r.stderr
        # Until 20 December 2026 this line required that the study's file did not exist yet. It now exists (made from
        # the frozen question list), so the test requires that a refused call neither creates nor changes it.
        after = study.read_bytes() if study.exists() else None
        assert before == after, "a refused call must not create or change the study's near_neighbours.txt"


def main():
    tests = [(n, f) for n, f in globals().items() if n.startswith("test_") and callable(f)]
    failed = 0
    for name, f in tests:
        try:
            f()
            print("PASS  " + name, flush=True)
        except Exception:
            failed += 1
            print("FAIL  " + name, flush=True)
            traceback.print_exc()
    print("%d near-neighbour tests, %d failed" % (len(tests), failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
