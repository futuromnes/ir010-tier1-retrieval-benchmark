"""Reference cases for the scoring code (specification section 2; fault 7 of section 9).

    .venv/bin/python src/retrieval/test_reference_cases.py            # all cases
    .venv/bin/python src/retrieval/test_reference_cases.py bm25       # BM25 and tokeniser cases only

Every text in this file was written for this file. No question and no corpus document is read.
The dense systems are run on these toy sentences only.
"""
import gzip
import math
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from retrieval import score_run as S  # noqa: E402
from retrieval.bm25 import tokenize  # noqa: E402
from retrieval.ranks import expected_hit_at, expected_rr_at, hit_at, rr_at, target_rank  # noqa: E402

# ---------------------------------------------------------------- the ten-document toy corpus

TOY = [  # (title, abstract)
    ("Red kite", "the kite flew over the hill"),
    ("Hill walk", "we walk the hill at dawn"),
    ("HbA1c result", "HbA1c was 5.2 at follow-up"),
    ("Dawn song", "birds sing at dawn dawn dawn"),
    ("Kite repair", "repair the kite string and the kite tail"),
    ("किताब", "यह किताब नई है"),
    ("Tea", "green tea and black tea"),
    ("River", "the river is wide"),
    ("String theory", "a string of beads"),
    ("Empty hill", "no one walks here"),
]
# The same documents tokenised BY HAND (not by the tokeniser under test). Title tokens, then abstract tokens.
HAND_TITLE = [["red", "kite"], ["hill", "walk"], ["hba1c", "result"], ["dawn", "song"], ["kite", "repair"],
              ["किताब"], ["tea"], ["river"], ["string", "theory"], ["empty", "hill"]]
HAND_ABSTRACT = [["the", "kite", "flew", "over", "the", "hill"], ["we", "walk", "the", "hill", "at", "dawn"],
                 ["hba1c", "was", "5", "2", "at", "follow", "up"], ["birds", "sing", "at", "dawn", "dawn", "dawn"],
                 ["repair", "the", "kite", "string", "and", "the", "kite", "tail"], ["यह", "किताब", "नई", "है"],
                 ["green", "tea", "and", "black", "tea"], ["the", "river", "is", "wide"],
                 ["a", "string", "of", "beads"], ["no", "one", "walks", "here"]]
QUERIES = ["kite", "Kite kite HILL", "HbA1c 5.2 follow-up", "किताब", "zebra", "dawn hill the", "river"]
HAND_QUERIES = [["kite"], ["hill", "kite"], ["2", "5", "follow", "hba1c", "up"], ["किताब"], ["zebra"],
                ["dawn", "hill", "the"], ["river"]]            # distinct terms, each once


def independent_bm25(docs_tokens, query_terms, k1=1.5, b=0.75):
    """Plain arithmetic from the formula in specification section 2. Shares no code with src/retrieval/bm25.py."""
    n = len(docs_tokens)
    avglen = sum(len(d) for d in docs_tokens) / n
    out = []
    for d in docs_tokens:
        total = 0.0
        for t in sorted(query_terms):
            tf = d.count(t)
            if tf == 0:
                continue
            df = sum(1 for other in docs_tokens if t in other)
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            total += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * len(d) / avglen))
        out.append("%.9f" % total)
    return out


def written(index):
    texts = [S.doc_text("BM25", index, t, a) for t, a in TOY]
    rows, _ = S.bm25_written_scores(texts, [S.query_text("BM25", q) for q in QUERIES])
    return rows


def test_bm25_toy_corpus_title_abstract():
    hand = [t + a for t, a in zip(HAND_TITLE, HAND_ABSTRACT)]
    assert sum(len(d) for d in hand) == 71                       # counted by hand: average length 7.1
    rows = written("TA")
    for qi, terms in enumerate(HAND_QUERIES):
        assert rows[qi] == independent_bm25(hand, terms), "query %d" % qi
    # Values worked by hand (checked with bc, 15 digits):
    #   "river": in 1 of 10 documents. idf = ln(1 + 9.5/1.5) = ln(22/3) = 1.992430165
    #            document 7 has tf 2, length 5: 1.992430165 x 2 x 2.5 / (2 + 1.5 x (0.25 + 0.75 x 5/7.1)) = 3.145359460
    assert rows[6][7] == "3.145359460"
    #   "kite": in 2 of 10. idf = ln(1 + 8.5/2.5) = 1.481604541
    #            document 0: tf 2, length 8 -> 2.033715271 ; document 4: tf 3, length 10 -> 2.240552128
    assert rows[0][0] == "2.033715271" and rows[0][4] == "2.240552128"
    #   "hill": in 3 of 10 (documents 0, 1, 9). idf = ln(1 + 7.5/3.5) = 1.145132304. Document 9: tf 1, length 6
    #   "Kite kite HILL": each term once, whatever its count in the query. Document 0: 2.033715271 + 1.083336357
    assert rows[1][0] == "3.117051628"
    assert rows[1][9] == "1.230952212"
    assert [i for i, s in enumerate(rows[0]) if s != "0.000000000"] == [0, 4]


def test_bm25_abstract_only_statistics_recomputed():
    assert sum(len(d) for d in HAND_ABSTRACT) == 54              # average length 5.4, not 7.1
    rows = written("A")
    for qi, terms in enumerate(HAND_QUERIES):
        assert rows[qi] == independent_bm25(HAND_ABSTRACT, terms), "query %d" % qi
    # "river" without the title: tf 1, length 4, average 5.4: 1.992430165 x 2.5 / (1 + 1.5 x (0.25 + 0.75 x 4/5.4))
    assert rows[6][7] == "2.255581319"
    # "hill" stands only in the TITLE of document 9: it scores in index TA and is 0 in index A,
    # and the document frequency of "hill" falls from 3 to 2, which changes the score of document 1
    ta = written("TA")
    assert ta[1][9] != "0.000000000" and rows[1][9] == "0.000000000"
    assert ta[5][1] != rows[5][1]
    assert rows != ta


def test_bm25_zero_score_rule():
    rows = written("TA")
    assert rows[4] == ["0.000000000"] * 10                       # "zebra" matches nothing
    # "kite" matches 2 documents. Document 7 shares no term: written score 0, so it is not retrieved,
    # although 8 documents tie at 0 and ranks 3 to 10 would otherwise be shared out.
    scores = [float(x) for x in rows[0]]
    ids = ["W%d" % (100 + i) for i in range(10)]
    r = target_rank(scores, ids, 7, zero_means_unretrieved=True)
    assert r["rank"] is None
    assert rr_at(r["rank"]) == 0.0 and hit_at(r["rank"], 10) == 0.0
    assert expected_rr_at(r["g"], r["m"]) == 0.0 and expected_hit_at(r["g"], r["m"], 10) == 0.0
    r4 = target_rank(scores, ids, 4, zero_means_unretrieved=True)
    assert (r4["g"], r4["m"], r4["rank"]) == (0, 0, 1)
    assert all(s == "0.000000000" or float(s) > 0 for row in rows for s in row)


def test_tokenisation_appendix_a():
    assert tokenize("HbA1c") == ["hba1c"]
    assert tokenize("5.2") == ["5", "2"]
    assert tokenize("follow-up") == ["follow", "up"]
    for word in ("किताब", "स्वास्थ्य", "ज़िंदगी", "हूँ"):          # vowel signs, virama, nukta, candrabindu
        assert tokenize(word) == [word], word
    assert tokenize("यह किताब नई है।") == ["यह", "किताब", "नई", "है"]
    assert tokenize("don't stop") == ["don", "t", "stop"]
    assert [tokenize(" ".join(t)) for t in HAND_ABSTRACT] == HAND_ABSTRACT


def test_nfc_on_queries_and_bm25_documents():
    decomposed = "café"                                    # e followed by a combining acute accent
    assert S.query_text("BM25", decomposed) == "café"
    assert tokenize(S.doc_text("BM25", "A", "", decomposed)) == tokenize(S.query_text("BM25", "café"))
    for v in S.DENSE:
        assert S.query_text(v, decomposed).endswith("café")


def test_formats_of_protocol_section_6():
    q, t, a = "Q", "T", "A"
    assert S.query_text("BM25", q) == "Q" and S.doc_text("BM25", "TA", t, a) == "T A" and S.doc_text("BM25", "A", t, a) == "A"
    assert S.query_text("E5", q) == "query: Q"
    assert S.doc_text("E5", "TA", t, a) == "passage: T. A" and S.doc_text("E5", "A", t, a) == "passage: A"
    assert S.query_text("BGE", q) == "Q" and S.doc_text("BGE", "TA", t, a) == "T. A" and S.doc_text("BGE", "A", t, a) == "A"
    for v in ("GEN-Q8", "GEN-BF16", "BIO-Q8", "BIO-BF16"):
        assert S.query_text(v, q) == "task: search result | query: Q"
        assert S.doc_text(v, "TA", t, a) == "title: T | text: A"
        assert S.doc_text(v, "A", t, a) == "title: none | text: A"
    assert S.fmt_bm25(1 / 3) == "0.333333333" and S.fmt_dense(1 / 3) == "0.333333" and S.fmt_dense(1.0) == "1.000000"


def test_score_file_format():
    rows = [("C001", code, written("TA")[i]) for i, (code, _k) in enumerate(S.LANGS)]
    with tempfile.TemporaryDirectory() as d:
        p = S.write_score_file(Path(d) / "scores" / "BM25__TA.tsv.gz", rows)
        first = p.read_bytes()
        assert S.read_score_file(p) == [[a, b] + c for a, b, c in rows]
        assert S.check_score_file(p, 4, n_docs=10)["scores"] == 40
        raw = gzip.open(p, "rb").read()
        assert b"\r" not in raw and raw.endswith(b"\n") and raw.count(b"\n") == 4
        assert [l.split(b"\t")[1] for l in raw.splitlines()] == [b"HINGLISH", b"HI-ROM", b"HI-DEV", b"EN"]
        S.write_score_file(p, rows)
        assert p.read_bytes() == first                           # same scores, same bytes
        for bad_n in (3, 5):
            try:
                S.check_score_file(p, bad_n, n_docs=10)
            except S.Fault:
                continue
            raise AssertionError("a wrong row count was not reported as a fault")


def test_fault_checks_on_vectors():
    import numpy as np
    for bad in (np.zeros(4, dtype=np.float32), np.array([1, np.nan, 0, 0], dtype=np.float32),
                np.array([1, np.inf, 0, 0], dtype=np.float32)):
        try:
            S.unit(bad)
        except S.Fault:
            continue
        raise AssertionError("a zero or non-finite vector was not reported as a fault")
    u, length = S.unit(np.array([3, 4, 0, 0], dtype=np.float32))
    assert u.dtype == np.float32 and length == 5.0 and S.fmt_dense(S.dense_scores(u[None], u[None])[0, 0]) == "1.000000"


# ---------------------------------------------------------------- dense systems: toy sentences only

TOY_QUERY = "How do you mend a torn kite before flying it again?"
TOY_DOCS = [("Fixing a ripped kite", "A ripped kite can be patched with tape and thread so that it can be flown once more."),
            ("Rye bread on Tuesdays", "The bakery on the corner sells dark rye loaves every Tuesday morning."),
            ("Tide tables", "High water at the harbour comes about fifty minutes later each day.")]
TOY_SELF = "The orange cat sleeps on the warm windowsill every afternoon."
_ENC = {}


def enc(variant):
    if variant not in _ENC:
        _ENC[variant] = S.make_encoder(variant)
    return _ENC[variant]


def toy_scores(e, variant, index="TA"):
    M, _, _ = S.encode_many(e, [S.doc_text(variant, index, t, a) for t, a in TOY_DOCS])
    Q, _, ntok = S.encode_many(e, [S.query_text(variant, TOY_QUERY)])
    return [S.fmt_dense(x) for x in S.dense_scores(Q, M)[0]], ntok[0]


def dense_case(variant):
    import numpy as np
    e = enc(variant)
    files = S.verify_weights(e.model_files())                    # weight file listed in the manifest, checksum equal
    assert any(f["in_weights_manifest"] for f in files)
    # 1. a text scores 1.000000 against itself (as a query, and as a document of each index)
    for text in (S.query_text(variant, TOY_SELF), S.doc_text(variant, "TA", "A cat", TOY_SELF),
                 S.doc_text(variant, "A", "A cat", TOY_SELF)):
        A, _, _ = S.encode_many(e, [text])
        B, _, _ = S.encode_many(e, [text])
        assert A.shape == (1, S.VARIANTS[variant]["dim"]) and A.dtype == np.float32
        assert S.fmt_dense(S.dense_scores(A, B)[0, 0]) == "1.000000", variant
    # 2. a paraphrase outscores unrelated sentences, in both indexes
    for index in S.INDEXES:
        s, ntok = toy_scores(e, variant, index)
        assert float(s[0]) > float(s[1]) and float(s[0]) > float(s[2]), (variant, index, s)
        assert 0 < ntok < 60
    # 3. determinism: the same texts again, and again with a freshly loaded model, give identical written scores
    first, _ = toy_scores(e, variant)
    again, _ = toy_scores(e, variant)
    fresh, _ = toy_scores(S.make_encoder(variant), variant)
    assert first == again == fresh, (variant, first, again, fresh)
    # 4. an input over the limit is counted and cut at the right-hand end: text after the cut changes nothing
    limit = e.limit
    long_a = " ".join([TOY_SELF] * (limit // 4)) + " " + "Kites and bread and tides. " * 40
    long_b = " ".join([TOY_SELF] * (limit // 4)) + " " + "Completely different closing words here. " * 40
    va, na = e.encode(long_a)
    vb, nb = e.encode(long_b)
    assert e.count_tokens(" ".join([TOY_SELF] * (limit // 4))) > limit and na > limit and nb > limit
    assert (va == vb).all(), "%s: text beyond the token limit changed the vector" % variant
    short, ns = e.encode(TOY_SELF)
    assert ns < limit and not (short == va).all()
    return first


def test_dense_E5():
    dense_case("E5")


def test_dense_BGE():
    dense_case("BGE")


def test_dense_GEN_Q8():
    dense_case("GEN-Q8")


def test_dense_GEN_BF16():
    dense_case("GEN-BF16")


def test_dense_BIO_Q8():
    dense_case("BIO-Q8")


def test_dense_BIO_BF16():
    dense_case("BIO-BF16")


def test_gemma_files_differ_and_use_full_768():
    import numpy as np
    text = S.doc_text("GEN-Q8", "TA", "A cat", TOY_SELF)
    vec = {}
    for v in ("GEN-Q8", "GEN-BF16", "BIO-Q8", "BIO-BF16"):
        raw, _ = enc(v).encode(text)
        assert raw.shape == (768,) and np.abs(raw[512:]).max() > 0      # all 768 output values are read
        vec[v], _ = S.unit(raw)
        assert enc(v).settings["n_gpu_layers"] == 0 and enc(v).settings["pooling_type_from_file"] == 1
    cos = {a + " x " + b: float(np.dot(vec[a], vec[b])) for a in vec for b in vec if a < b}
    for q in ("Q8", "BF16"):                                    # the general and the biomedical file are different files
        assert not (vec["GEN-" + q] == vec["BIO-" + q]).all()
        assert S.fmt_dense(cos["BIO-%s x GEN-%s" % (q, q)]) != "1.000000"
    for fam in ("GEN", "BIO"):                                  # the two quantisations of one model agree closely
        assert not (vec[fam + "-Q8"] == vec[fam + "-BF16"]).all()
        assert cos["%s-BF16 x %s-Q8" % (fam, fam)] > 0.95
    print("    cosine between files on one toy text: " + ", ".join("%s %.6f" % kv for kv in sorted(cos.items())))


def test_no_gpu_and_one_text_per_call_settings():
    for v in ("E5", "BGE"):
        s = enc(v).settings
        assert s["device"] == "cpu" and s["texts_per_call"] == 1 and s["truncation_side"] == "right"
        assert str(next(enc(v).model.parameters()).device) == "cpu"
        assert str(next(enc(v).model.parameters()).dtype) == "torch.float32"
    assert enc("E5").settings["pooling"] == "mean" and enc("E5").limit == 512
    assert enc("BGE").settings["pooling"] == "cls" and enc("BGE").limit == 2048


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    tests = [(n, f) for n, f in globals().items() if n.startswith("test_") and callable(f)]
    if only == "bm25":
        tests = [(n, f) for n, f in tests if "dense" not in n and "gemma" not in n and "gpu" not in n]
    failed = 0
    for name, f in tests:
        try:
            f()
            print("PASS  " + name, flush=True)
        except Exception:
            failed += 1
            print("FAIL  " + name, flush=True)
            traceback.print_exc()
    print("%d reference cases, %d failed" % (len(tests), failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
