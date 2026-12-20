"""Score files for the 30 CALIBRATION questions, so that the statistics code can be exercised before the freeze.

    .venv/bin/python src/export_calibration_inputs.py

Writes into analysis/calibration_inputs/ in the format of statistical specification section 15:
  scores/BM25__TA.tsv.gz, scores/BM25__A.tsv.gz    real BM25 scores, from src/retrieval/score_run.py
  scores/{E5,BGE,GEN-Q8,GEN-BF16,BIO-Q8,BIO-BF16}__{TA,A}.tsv.gz
        STAND-INS: the scores of the calibration gauge model (multilingual-e5-small), copied under the
        names of the study systems. They are NOT results of any study system.
  gauge_original/GAUGE-E5-SMALL__{TA,A}.tsv.gz     the same gauge scores under their true name
  questions.tsv, corpus_ids.txt, logs/, README.md

Only calibration questions are read (protocol section 11 allows BM25 and multilingual-e5-small on them).
No study embedding model is loaded here.
"""
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from retrieval import score_run as S  # noqa: E402
from retrieval.ranks import summarise, target_rank  # noqa: E402

OUT = ROOT / "analysis" / "calibration_inputs"
QUESTIONS = ROOT / "calibration" / "v2" / "questions_draft.jsonl"
STAND_INS = ("E5", "BGE", "GEN-Q8", "GEN-BF16", "BIO-Q8", "BIO-BF16")
GAUGE_CACHE = {"TA": ROOT / "models" / "cache" / "e5_small_title_abstract.npy",
               "A": ROOT / "models" / "cache" / "e5_small_abstract_only.npy"}

README = """# Calibration inputs: for testing the statistics code only

**THE FILES NAMED E5, BGE, GEN-Q8, GEN-BF16, BIO-Q8 AND BIO-BF16 IN `scores/` ARE NOT RESULTS OF THOSE SYSTEMS.**

**THEY ARE ALL THE SAME SCORES: THOSE OF THE CALIBRATION GAUGE MODEL (multilingual-e5-small), COPIED UNDER
THE NAMES OF THE STUDY SYSTEMS AS STAND-INS, SO THAT THE STATISTICS CODE HAS FILES OF THE RIGHT NAMES AND
SHAPE TO READ. NO STUDY EMBEDDING SYSTEM HAS BEEN RUN ON ANY QUESTION. NOTHING HERE IS A STUDY RESULT AND
NOTHING HERE MAY BE REPORTED, QUOTED OR COMPARED AS ONE.**

Made by `src/export_calibration_inputs.py` on %(date)s.

- Questions: the 30 calibration questions of `calibration/v2/questions_draft.jsonl`, four language versions each,
  120 query lines per file. Calibration questions are never analysed with the final questions (protocol section 11).
- `scores/BM25__TA.tsv.gz`, `scores/BM25__A.tsv.gz`: real BM25 scores from `src/retrieval/score_run.py`
  (`'%%.9f'`). Run logs in `logs/`.
- `scores/<stand-in name>__TA.tsv.gz` and `__A.tsv.gz`: gauge scores (`'%%.6f'`). The six stand-in files of one index
  are byte-identical (SHA-256 below). Every difference between two stand-in "systems" is therefore exactly zero.
  Code that divides by the standard error of a difference must cope with that, or be tested on simulated data
  as well.
- `gauge_original/GAUGE-E5-SMALL__TA.tsv.gz`, `__A.tsv.gz`: the same gauge scores under their true name.
- Gauge model: `intfloat/multilingual-e5-small`, sentence-transformers, processor only. Query text `query: ` +
  question (NFC). Document text `passage: ` + title + `. ` + abstract for TA and `passage: ` + abstract for A.
  Document vectors come from `models/cache/` and were encoded in batches, not one text per call. The gauge is
  not a study system and does not follow the run-of-record rules.
- `questions.tsv`: qid, area_number (OpenAlex subfield number of the target), target_id. `corpus_ids.txt`: corpus order.
- Format: statistical specification v1.0, section 15. No header in score files. Lines ordered by question in
  sampling order, and within a question HINGLISH, HI-ROM, HI-DEV, EN.
- `near_neighbours.txt` and `near_neighbours_details.tsv` (if present) come from a test of
  `src/retrieval/near_neighbours.py` on the 30 CALIBRATION targets (3 qids). They let the statistics code
  exercise S9. They are not the study's near-neighbour list, which is made later from the frozen question list.

Only the ranks of calibration targets and summary figures may be read from these files (protocol section 11).
The columns of final and reserve targets are in every score file, because the search runs over the whole
corpus. Do not look up where a final or reserve target ranks.

SHA-256 of the files:

%(sums)s
"""


def gauge_scores(docs, flat):
    """multilingual-e5-small (the calibration gauge) on calibration questions. Returns {index: written rows}."""
    import numpy as np
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HOME"] = str(ROOT / "models" / "hf-cache")
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer("intfloat/multilingual-e5-small", device="cpu")
    Q = model.encode(["query: " + q for _a, _b, q in flat], normalize_embeddings=True).astype("float32")
    out = {}
    for index, cache in GAUGE_CACHE.items():
        if cache.exists():
            M = np.load(cache)
        else:       # documents only
            texts = [("passage: %s. %s" % (d["title"], d["text"])) if index == "TA" else "passage: " + d["text"]
                     for d in docs]
            M = model.encode(texts, batch_size=16, normalize_embeddings=True, show_progress_bar=False).astype("float32")
            np.save(cache, M)
        assert M.shape == (len(docs), 384) and M.dtype == np.float32
        Sx = S.dense_scores(Q, M)
        assert np.isfinite(Sx).all()
        out[index] = [[S.fmt_dense(x) for x in row] for row in Sx]
    return out


def summary_from_file(path, queries, ids, zero_rule):
    """Metrics of the calibration targets, read back from a written score file (calibration targets only)."""
    pos = {x: i for i, x in enumerate(ids)}
    target = {qid: t for qid, t, _ in queries}
    by_lang = {}
    for row in S.read_score_file(path):
        scores = [float(x) for x in row[2:]]
        by_lang.setdefault(row[1], []).append(target_rank(scores, ids, pos[target[row[0]]], zero_means_unretrieved=zero_rule))
    return {lang: {k: (round(v, 4) if isinstance(v, float) else v) for k, v in summarise(r).items()}
            for lang, r in by_lang.items()}


def main():
    S.check_calibration_request("BM25", QUESTIONS)
    for index in S.INDEXES:
        rc = S.main(["--variant", "BM25", "--index", index, "--set", "calibration",
                     "--queries", str(QUESTIONS), "--out", str(OUT)])
        if rc:
            return rc
    docs = S.load_corpus()
    ids = [d["id"] for d in docs]
    targets = json.loads((ROOT / "data" / "targets.json").read_text(encoding="utf-8"))
    queries = S.load_queries(QUESTIONS, "calibration", targets)
    flat = [(qid, code, qs[code]) for qid, _t, qs in queries for code, _k in S.LANGS]
    written = gauge_scores(docs, flat)
    (OUT / "gauge_original").mkdir(parents=True, exist_ok=True)
    for index in S.INDEXES:
        true_name = OUT / "gauge_original" / ("GAUGE-E5-SMALL__%s.tsv.gz" % index)
        S.write_score_file(true_name, [(a, b, w) for (a, b, _q), w in zip(flat, written[index])])
        S.check_score_file(true_name, len(flat))
        for name in STAND_INS:
            shutil.copyfile(true_name, OUT / "scores" / ("%s__%s.tsv.gz" % (name, index)))
    check = {"BM25__TA": summary_from_file(OUT / "scores" / "BM25__TA.tsv.gz", queries, ids, True),
             "BM25__A": summary_from_file(OUT / "scores" / "BM25__A.tsv.gz", queries, ids, True),
             "GAUGE__TA": summary_from_file(OUT / "gauge_original" / "GAUGE-E5-SMALL__TA.tsv.gz", queries, ids, False),
             "GAUGE__A": summary_from_file(OUT / "gauge_original" / "GAUGE-E5-SMALL__A.tsv.gz", queries, ids, False)}
    (OUT / "calibration_summary_check.json").write_text(json.dumps(check, indent=1), encoding="utf-8")
    files = sorted(p for p in OUT.rglob("*") if p.is_file() and p.name != "README.md" and "logs" not in p.parts)
    sums = "\n".join("    %s  %s" % (S.sha256_file(p), p.relative_to(OUT)) for p in files)
    import time
    (OUT / "README.md").write_text(README % {"date": time.strftime("%d %B %Y"), "sums": sums}, encoding="utf-8")
    print(json.dumps(check))
    return 0


if __name__ == "__main__":
    sys.exit(main())
