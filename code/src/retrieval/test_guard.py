"""Tests of the guards in score_run.py (protocol sections 11 and 14).

    .venv/bin/python src/retrieval/test_guard.py

No final or reserve question is read. The command-line cases name the final question file only to show
that the script exits before opening it. All other cases use toy files in a temporary folder.
"""
import hashlib
import json
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from retrieval import score_run as S  # noqa: E402

SCRIPT = str(ROOT / "src" / "retrieval" / "score_run.py")
TOY_ROW = {"qid": "F001", "target_id": "W1", "set": "final",
           "question": {"en": "toy", "hi_dev": "toy", "hi_rom": "toy", "hinglish": "toy"}}


def run_cli(*args):
    return subprocess.run([sys.executable, SCRIPT] + list(args), capture_output=True, text=True, cwd=str(ROOT))


def refused(fn, *a, **k):
    try:
        fn(*a, **k)
    except S.GuardError as e:
        return str(e)
    raise AssertionError("not refused")


def test_cli_refuses_final_now():
    assert not (ROOT / "FREEZE.md").exists(), "FREEZE.md exists; this test describes the state before the freeze"
    for variant in ("BM25", "E5", "BGE", "GEN-Q8", "GEN-BF16", "BIO-Q8", "BIO-BF16"):
        for qfile in ("questions/final_questions.jsonl", "questions/reserve_questions.jsonl"):
            with tempfile.TemporaryDirectory() as d:
                r = run_cli("--variant", variant, "--index", "TA", "--set", "final", "--queries", qfile, "--out", d)
                assert r.returncode == S.EXIT_GUARD, (variant, r.returncode, r.stderr)
                assert "REFUSED" in r.stderr and "FREEZE.md does not exist" in r.stderr, r.stderr
                assert list(Path(d).iterdir()) == [], "something was written"
    print("    message: " + r.stderr.strip())


def test_cli_refuses_final_file_as_calibration():
    for qfile in ("questions/final_questions.jsonl", "questions/reserve_questions.jsonl", "review/review_sheet.csv"):
        with tempfile.TemporaryDirectory() as d:
            r = run_cli("--variant", "BM25", "--index", "TA", "--set", "calibration", "--queries", qfile, "--out", d)
            assert r.returncode == S.EXIT_GUARD and "REFUSED" in r.stderr, r.stderr
            assert list(Path(d).iterdir()) == []


def test_cli_refuses_dense_systems_on_calibration():
    for variant in S.DENSE:
        with tempfile.TemporaryDirectory() as d:
            r = run_cli("--variant", variant, "--index", "TA", "--set", "calibration",
                        "--queries", "calibration/v2/questions_draft.jsonl", "--out", d)
            assert r.returncode == S.EXIT_GUARD and "not run on calibration questions" in r.stderr, r.stderr
            assert list(Path(d).iterdir()) == []


def test_cli_needs_a_set():
    with tempfile.TemporaryDirectory() as d:
        r = run_cli("--variant", "BM25", "--index", "TA", "--queries", "calibration/v2/questions_draft.jsonl", "--out", d)
        assert r.returncode == S.EXIT_GUARD and list(Path(d).iterdir()) == []


def sha_text(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_freeze_check_step_by_step():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        q = root / "toy_questions.jsonl"
        missing = root / "does_not_exist.jsonl"
        man = root / "FREEZE_MANIFEST.json"
        freeze = root / "FREEZE.md"

        def write_freeze(approval="FOUNDER APPROVAL: approved, toy", manifest="Manifest file: FREEZE_MANIFEST.json",
                         digest=None):
            parts = ["# Freeze record (toy)", manifest,
                     "Manifest SHA-256: %s" % (digest if digest is not None else (sha_text(man) if man.exists() else "")),
                     "Founder's approval: NOT YET GIVEN. It must be on a line that begins with the two words "
                     "FOUNDER APPROVAL followed by a colon.", approval]
            freeze.write_text("\n\n".join(x for x in parts if x) + "\n", encoding="utf-8")

        # no FREEZE.md: refused before the question file is even looked for
        assert "FREEZE.md does not exist" in refused(S.check_freeze, root, missing)
        q.write_text(json.dumps(TOY_ROW) + "\n", encoding="utf-8")
        digest = sha_text(q)
        # the template that src/freeze.py writes, with no approval line: refused
        write_freeze(approval="")
        assert "FOUNDER APPROVAL:" in refused(S.check_freeze, root, missing)
        write_freeze(approval="FOUNDER APPROVAL:")                                        # an empty line is not approval
        assert "FOUNDER APPROVAL:" in refused(S.check_freeze, root, missing)
        write_freeze(approval="  FOUNDER APPROVAL: yes")                                  # must START the line
        assert "FOUNDER APPROVAL:" in refused(S.check_freeze, root, missing)
        write_freeze(manifest="")
        assert "must name the freeze manifest" in refused(S.check_freeze, root, missing)
        write_freeze()
        assert "does not exist" in refused(S.check_freeze, root, q)                      # manifest file missing
        man.write_text(json.dumps({"files": {"other_file.jsonl": digest}, "weights": {}}), encoding="utf-8")
        write_freeze(digest="0" * 64)
        assert "Manifest SHA-256" in refused(S.check_freeze, root, q)                    # manifest changed after FREEZE.md
        write_freeze()
        assert "not listed" in refused(S.check_freeze, root, q)
        man.write_text(json.dumps({"files": {"toy_questions.jsonl": "0" * 64}, "weights": {}}), encoding="utf-8")
        write_freeze()
        assert "checksum mismatch" in refused(S.check_freeze, root, q)
        other = root / "other.bin"
        other.write_bytes(b"x")
        man.write_text(json.dumps({"files": {"toy_questions.jsonl": digest}, "weights": {}}), encoding="utf-8")
        write_freeze()
        ok = S.check_freeze(root, q)                                                     # everything in order: passes
        assert ok["files_verified"][str(q.resolve())] == digest and ok["manifest_sha256"] == sha_text(man)
        assert "not listed" in refused(S.check_freeze, root, q, [other])                 # every input must be listed
        man.write_text(json.dumps({"files": {"toy_questions.jsonl": digest},
                                   "weights": {str(other): sha_text(other)}}), encoding="utf-8")
        write_freeze()
        assert len(S.check_freeze(root, q, [other])["files_verified"]) == 2              # absolute weight paths
        other.write_bytes(b"y")
        assert "checksum mismatch" in refused(S.check_freeze, root, q, [other])
        other.write_bytes(b"x")
        q.write_text(json.dumps(TOY_ROW) + "\n\n", encoding="utf-8")                     # the file changed after the freeze
        assert "checksum mismatch" in refused(S.check_freeze, root, q)
        man.write_text("%s  toy_questions.jsonl\n" % sha_text(q), encoding="utf-8")      # plain-line manifest also read
        write_freeze()
        assert S.check_freeze(root, q)["files_verified"]


def test_final_file_order_is_kept_and_checked():
    targets = json.loads((ROOT / "data" / "targets.json").read_text(encoding="utf-8"))  # identifiers only, no question
    f = targets["final"]
    res = targets["reserve"][0]

    def row(t, **extra):
        return dict(TOY_ROW, qid=t["qid"], target_id=t["target_id"], **extra)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "toy_frozen.jsonl"

        def put(rows):
            p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        put([row(f[0]), row(res, set="reserve", replaces=f[1]["qid"]), row(f[2])])      # a reserve in the excluded slot
        assert [q[0] for q in S.load_queries(p, "final", targets)] == [f[0]["qid"], res["qid"], f[2]["qid"]]
        put([row(f[2]), row(f[0])])
        assert "sampling order" in refused(S.load_queries, p, "final", targets)
        put([row(f[0]), row(res, set="reserve")])
        assert "replaces" in refused(S.load_queries, p, "final", targets)
        put([row(f[0]), row(f[0])])
        assert "repeated" in refused(S.load_queries, p, "final", targets)
        put([row(targets["calibration"][0])])
        assert "unknown" in refused(S.load_queries, p, "final", targets)
        put([dict(row(f[0]), target_id=f[1]["target_id"])])
        assert "differs" in refused(S.load_queries, p, "final", targets)


def test_calibration_guards():
    for v in S.DENSE:
        assert "not run on calibration" in refused(S.check_calibration_request, v, ROOT / "calibration/v2/questions_draft.jsonl")
    for p in ("questions/final_questions.jsonl", "questions/reserve_questions.jsonl", "questions/raw/x.jsonl",
              "review/all_150_for_review.md", "calibration/../questions/final_questions.jsonl"):
        assert "REFUSED" in refused(S.check_calibration_request, "BM25", ROOT / p)
    S.check_calibration_request("BM25", ROOT / "calibration/v2/questions_draft.jsonl")   # allowed
    targets = json.loads((ROOT / "data" / "targets.json").read_text(encoding="utf-8"))  # identifiers only, no question
    cal = targets["calibration"][0]
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "toy.jsonl"
        good = dict(TOY_ROW, qid=cal["qid"], target_id=cal["target_id"], set="calibration")
        p.write_text(json.dumps(good) + "\n", encoding="utf-8")
        assert [q[0] for q in S.load_queries(p, "calibration", targets)] == [cal["qid"]]
        for bad in (dict(good, qid=targets["final"][0]["qid"]), dict(good, set="final"),
                    dict(good, qid=targets["reserve"][0]["qid"]), dict(good, qid="C999")):
            p.write_text(json.dumps(good) + "\n" + json.dumps(bad) + "\n", encoding="utf-8")
            assert "not a calibration question" in refused(S.load_queries, p, "calibration", targets)
        p.write_text(json.dumps(dict(good, target_id=targets["final"][0]["target_id"])) + "\n", encoding="utf-8")
        assert "differs" in refused(S.load_queries, p, "calibration", targets)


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
    print("%d guard tests, %d failed" % (len(tests), failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
