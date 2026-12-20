"""End-to-end test of score_run.run() on a TOY corpus, TOY questions and a TOY freeze, for every variant and index.

    .venv/bin/python src/retrieval/test_end_to_end_toy.py

Everything is made up in this file and written to a temporary folder: ten toy documents, three toy
questions in four versions, a toy target list, a toy FREEZE.md and a toy manifest. The real corpus, the real
questions and the repository's own FREEZE.md are not read or written. The model files are the real ones, so
this is also the test that each study system runs through the --set final path.
"""
import hashlib
import json
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from retrieval import score_run as S  # noqa: E402

DOCS = [
    ("Fixing a ripped kite", "A ripped kite can be patched with tape and thread so that it can be flown once more."),
    ("Rye bread on Tuesdays", "The bakery on the corner sells dark rye loaves every Tuesday morning."),
    ("Tide tables", "High water at the harbour comes about fifty minutes later each day."),
    ("Growing tomatoes on a balcony", "Tomato plants in pots need six hours of sun and water every evening in summer."),
    ("A slow train to the coast", "The old railway line takes three hours to reach the sea and stops at every village."),
    ("Tuning a guitar by ear", "Each string is matched to the fifth fret of the string above it, except the second."),
    ("पतंग की मरम्मत", "फटी हुई पतंग को गोंद और काग़ज़ से जोड़कर फिर उड़ाया जा सकता है।"),
    ("Keeping bees in a city", "Rooftop hives give honey in late summer if the bees find enough flowers nearby."),
    ("Mending a bicycle tyre", "A punctured inner tube is patched with a rubber patch and glue, then pumped up again."),
    ("Stars over the desert", "With no town lights, thousands of stars and the band of the galaxy can be seen."),
]
QUESTIONS = [   # (target document, versions). Written for this test.
    (0, {"en": "How do you mend a torn kite before flying it again?",
         "hinglish": "Torn kite ko dobara udane se pehle kaise repair karte hain?",
         "hi_rom": "Phati hui patang ko dobara udane se pehle kaise theek karte hain?",
         "hi_dev": "फटी हुई पतंग को दोबारा उड़ाने से पहले कैसे ठीक करते हैं?"}),
    (3, {"en": "How much sunlight do potted tomato plants need?",
         "hinglish": "Pot mein lage tomato plants ko kitni sunlight chahiye?",
         "hi_rom": "Gamle mein lage tamatar ke paudhon ko kitni dhoop chahiye?",
         "hi_dev": "गमले में लगे टमाटर के पौधों को कितनी धूप चाहिए?"}),
    (8, {"en": "What do you use to fix a flat bike tube?",
         "hinglish": "Cycle ki puncture tube fix karne ke liye kya use karte hain?",
         "hi_rom": "Cycle ki puncture tube theek karne ke liye kya lagate hain?",
         "hi_dev": "साइकिल की पंक्चर ट्यूब ठीक करने के लिए क्या लगाते हैं?"}),
]
ALL = ("BM25",) + S.DENSE


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest() if Path(p).stat().st_size < 10 ** 7 else S.sha256_file(p)


class ToyStudy:
    """Points score_run at toy files inside a temporary folder and puts everything back afterwards."""

    def __init__(self, folder):
        self.root = Path(folder)
        self.saved = {k: getattr(S, k) for k in ("N_DOCS", "CACHE_DIR", "CORPUS_PATH", "TARGETS_PATH", "FREEZE_ROOT")}
        (self.root / "data").mkdir()
        (self.root / "questions").mkdir()
        self.corpus = self.root / "data" / "corpus.jsonl"
        with open(self.corpus, "w", encoding="utf-8") as f:
            for i, (t, a) in enumerate(DOCS):
                f.write(json.dumps({"id": "W%d" % (9000 + i * 7), "title": t, "text": a, "subfield_id": str(2700 + i % 3)},
                                   ensure_ascii=False) + "\n")
        self.ids = ["W%d" % (9000 + i * 7) for i in range(len(DOCS))]
        final = [{"order": i + 1, "qid": "F%03d" % (i + 1), "target_id": self.ids[t]} for i, (t, _q) in enumerate(QUESTIONS)]
        self.targets = self.root / "data" / "targets.json"
        self.targets.write_text(json.dumps({"corpus_sha256": sha(self.corpus), "final": final, "reserve": [],
                                            "calibration": [{"order": 1, "qid": "C001", "target_id": self.ids[1]}]}))
        self.questions = self.root / "questions" / "toy_frozen.jsonl"
        with open(self.questions, "w", encoding="utf-8") as f:
            for t, (_d, q) in zip(final, QUESTIONS):
                f.write(json.dumps({"qid": t["qid"], "target_id": t["target_id"], "set": "final", "question": q},
                                   ensure_ascii=False) + "\n")
        S.N_DOCS, S.CACHE_DIR = len(DOCS), self.root / "cache"
        S.CORPUS_PATH, S.TARGETS_PATH, S.FREEZE_ROOT = self.corpus, self.targets, self.root
        self.out = self.root / "run"

    def freeze(self, approved=True):
        weights = [S.VARIANTS[v]["path"] for v in S.VARIANTS if S.VARIANTS[v]["kind"] == "gguf"]
        code = [ROOT / "src" / "retrieval" / "score_run.py", ROOT / "src" / "retrieval" / "bm25.py",
                ROOT / "models" / "weights_manifest.txt"]
        man = {"files": {"data/corpus.jsonl": sha(self.corpus), "data/targets.json": sha(self.targets),
                         "questions/toy_frozen.jsonl": sha(self.questions)},
               "weights": {str(p): S.sha256_file(p) for p in weights + code}}
        mp = self.root / "FREEZE_MANIFEST.json"
        mp.write_text(json.dumps(man, indent=1))
        text = "# Toy freeze record\n\nManifest file: FREEZE_MANIFEST.json\n\nManifest SHA-256: %s\n\n" % sha(mp)
        if approved:
            text += "FOUNDER APPROVAL: toy approval written by the test, not by the founder\n"
        (self.root / "FREEZE.md").write_text(text)

    def run(self, variant, index, *extra):
        return S.main(["--variant", variant, "--index", index, "--set", "final", "--queries", str(self.questions),
                       "--out", str(self.out)] + list(extra))

    def close(self):
        for k, v in self.saved.items():
            setattr(S, k, v)


def test_toy_run_of_every_variant_and_index():
    import numpy as np
    assert not (ROOT / "FREEZE.md").exists()
    with tempfile.TemporaryDirectory() as d:
        toy = ToyStudy(d)
        try:
            # before the toy freeze, and with a toy FREEZE.md that lacks the approval line: refused, nothing written
            assert toy.run("BM25", "TA") == S.EXIT_GUARD and not toy.out.exists()
            toy.freeze(approved=False)
            for v in ALL:
                assert toy.run(v, "TA") == S.EXIT_GUARD and not toy.out.exists(), v
            toy.freeze(approved=True)
            n_lines = len(QUESTIONS) * 4
            summary = []
            for v in ALL:
                for index in S.INDEXES:
                    assert toy.run(v, index) == 0, (v, index)
                    path = toy.out / "scores" / ("%s__%s.tsv.gz" % (v, index))
                    log = json.loads((toy.out / "logs" / ("%s__%s.runlog.json" % (v, index))).read_text())
                    rows = S.read_score_file(path)
                    # shape, order of lines, written form
                    assert len(rows) == n_lines and all(len(r) == len(DOCS) + 2 for r in rows)
                    assert [r[0] for r in rows] == [q for q in ("F001", "F002", "F003") for _ in range(4)]
                    assert [r[1] for r in rows] == ["HINGLISH", "HI-ROM", "HI-DEV", "EN"] * 3
                    places = 9 if v == "BM25" else 6
                    assert all(len(s.split(".")[1]) == places for r in rows for s in r[2:])
                    # run log: status, checksums, counts, fault checks
                    assert log["status"] == "clean" and log["faults"] == []
                    assert log["output"]["sha256"] == S.sha256_file(path)
                    assert log["score_file_check"] == {"lines": n_lines, "scores": n_lines * len(DOCS),
                                                       "expected_scores": n_lines * len(DOCS),
                                                       "scores_written_as_negative_zero":
                                                           log["score_file_check"]["scores_written_as_negative_zero"]}
                    assert len(log["query_tokens"]) == n_lines and all(q["tokens"] > 0 for q in log["query_tokens"])
                    assert log["token_limits"]["queries_over_limit"] == 0 and log["token_limits"]["documents_over_limit"] == 0
                    assert log["freeze"]["approval_line"].startswith("FOUNDER APPROVAL:")
                    assert log["software"]["packages"]["numpy"] and log["machine"]["processor"]
                    assert log["inputs"]["queries"]["sha256"] == sha(toy.questions)
                    if v != "BM25":
                        vc = log["vector_checks"]
                        assert vc["document_vectors"] == len(DOCS) and vc["query_vectors"] == n_lines
                        assert vc["documents_not_finite"] == 0 and vc["documents_zero_length"] == 0
                        assert vc["dimension"] == S.VARIANTS[v]["dim"] and vc["dtype"] == "float32"
                        assert log["token_limits"]["limit"] == S.VARIANTS[v]["limit"]
                        assert any(f["in_weights_manifest"] for f in log["model"]["files"])
                        assert log["document_vectors"]["from_cache"] is False
                        assert all(-1.000001 <= float(s) <= 1.000001 for r in rows for s in r[2:])
                    # the English question finds its target among the ten toy documents (sanity of the wiring:
                    # query lines, document columns and target columns are not shuffled)
                    hits = 0
                    for qi, (target, _q) in enumerate(QUESTIONS):
                        en = [float(s) for s in rows[qi * 4 + 3][2:]]
                        hits += int(max(range(len(DOCS)), key=lambda j: en[j]) == target)
                    assert hits == 3, (v, index, hits)
                    summary.append("%s/%s" % (v, index))
                    # a second run is refused: the systems are run once
                    first = path.read_bytes()
                    assert toy.run(v, index) == S.EXIT_GUARD and path.read_bytes() == first
                    # a rerun after a named fault keeps the void output, uses the document cache, gives the same bytes
                    assert toy.run(v, index, "--rerun-after-fault", "toy fault, test only") == 0
                    assert path.read_bytes() == first, "%s %s: a rerun gave different bytes" % (v, index)
                    log2 = json.loads((toy.out / "logs" / ("%s__%s.runlog.json" % (v, index))).read_text())
                    assert len(list((toy.out / "void").glob("*/%s__%s.tsv.gz" % (v, index)))) == 1
                    if v != "BM25":
                        assert log2["document_vectors"]["from_cache"] is True
                        M = np.load(S.cache_paths(v, index, sha(toy.corpus))[0])
                        assert M.shape == (len(DOCS), S.VARIANTS[v]["dim"]) and M.dtype == np.float32
            # the stored files of specification section 15
            assert (toy.out / "corpus_ids.txt").read_text() == "".join(i + "\n" for i in toy.ids)
            q = (toy.out / "questions.tsv").read_text().split("\n")
            assert q[0] == "qid\tarea_number\ttarget_id" and q[1] == "F001\t2700\t%s" % toy.ids[0] and len(q) == 5
            # index TA and index A differ for every system
            for v in ALL:
                a = (toy.out / "scores" / ("%s__TA.tsv.gz" % v)).read_bytes()
                b = (toy.out / "scores" / ("%s__A.tsv.gz" % v)).read_bytes()
                assert a != b, v
            # the general and the biomedical file give different score files; so do the two quantisations
            def f(v):
                return (toy.out / "scores" / ("%s__TA.tsv.gz" % v)).read_bytes()
            assert len({f(v) for v in ALL}) == len(ALL)
            # a question file changed after the freeze is refused (fault 6)
            toy.questions.write_text(toy.questions.read_text() + "\n")
            assert toy.run("BM25", "TA", "--rerun-after-fault", "x") == S.EXIT_GUARD
            print("    clean toy runs: " + " ".join(summary))
        finally:
            toy.close()
    assert S.N_DOCS == 8952 and S.FREEZE_ROOT == ROOT


def test_docs_only_builds_cache_and_reads_no_question():
    with tempfile.TemporaryDirectory() as d:
        toy = ToyStudy(d)
        try:
            toy.questions.unlink()                                   # no question file exists at all
            assert S.main(["--variant", "GEN-Q8", "--index", "A", "--docs-only"]) == 0
            npy, meta = S.cache_paths("GEN-Q8", "A", sha(toy.corpus))
            info = json.loads(meta.read_text())
            assert npy.exists() and len(info["token_counts"]) == len(DOCS) and info["npy_sha256"] == S.sha256_file(npy)
            assert info["key"]["doc_format_example"] == "title: none | text: <abstract>"
            log = json.loads((S.CACHE_DIR / ("docvec__GEN-Q8__A__%s.buildlog.json" % sha(toy.corpus)[:16])).read_text())
            assert log["status"] == "document vectors ready" and "queries" not in log["inputs"]
        finally:
            toy.close()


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
    print("%d end-to-end toy tests, %d failed" % (len(tests), failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
