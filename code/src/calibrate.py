"""Calibration only. Runs BM25 and multilingual-e5-small on CALIBRATION questions against the frozen corpus.

    python src/calibrate.py calibration/v1 [cap]

This script refuses any question whose qid does not start with "C". It must never be given final or
reserve questions. multilingual-e5-small is not one of the five study systems.
Document vectors for e5-small are cached in models/cache (not in git).
"""
import json
import os
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from retrieval.bm25 import BM25  # noqa: E402
from retrieval.ranks import summarise, target_rank  # noqa: E402
import checks  # noqa: E402

LANGS = ("en", "hi_dev", "hi_rom", "hinglish")


def e5_small(docs, queries_by_lang):
    import numpy as np
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HOME"] = str(ROOT / "models" / "hf-cache")
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    from sentence_transformers import SentenceTransformer
    import torch
    device = os.environ.get("EVAL_DEVICE", "cpu")   # MPS ran out of memory on the first try; CPU is the default
    model = SentenceTransformer("intfloat/multilingual-e5-small", device=device)
    cache = ROOT / "models" / "cache" / "e5_small_title_abstract.npy"
    if cache.exists():
        M = np.load(cache)
    else:
        cache.parent.mkdir(parents=True, exist_ok=True)
        M = model.encode(["passage: %s. %s" % (d["title"], d["text"]) for d in docs], batch_size=16,
                         normalize_embeddings=True, show_progress_bar=False).astype("float32")
        np.save(cache, M)
    out = {}
    for lang, qs in queries_by_lang.items():
        Q = model.encode(["query: " + q for q in qs], normalize_embeddings=True).astype("float32")
        with np.errstate(all="ignore"):
            out[lang] = (Q @ M.T)
    return out


def main():
    folder = ROOT / sys.argv[1]
    cap = float(sys.argv[2]) if len(sys.argv) > 2 else None
    if len(sys.argv) > 3:   # enforce the source-word check with this maximum for both Roman-script versions
        checks.EXTRA_SOURCE_WORDS_MAX = {"hinglish": int(sys.argv[3]), "hi_rom": int(sys.argv[3])}
    docs = [json.loads(l) for l in open(ROOT / "data" / "corpus.jsonl", encoding="utf-8")]
    ids = [d["id"] for d in docs]
    pos = {x: i for i, x in enumerate(ids)}
    rows = []
    for name in sorted(folder.glob("questions_*.jsonl")):
        for l in open(name, encoding="utf-8"):
            r = json.loads(l)
            assert r["qid"].startswith("C") and r["set"] == "calibration", "calibration questions only"
            rows.append(r)
    latest = {}
    for r in rows:                      # a redraft replaces the earlier draft of the same qid
        latest[r["qid"]] = r
    rows = [latest[k] for k in sorted(latest)]
    usable = [r for r in rows if r["ok"]]

    bm = BM25()
    bm.index([d["title"] + " " + d["text"] for d in docs])
    report = {"folder": sys.argv[1], "n": len(usable), "not_parsed": len(rows) - len(usable), "cap_applied": cap}
    per_q = {r["qid"]: {"target_id": r["target_id"]} for r in usable}

    report["bm25_title_abstract"] = {}
    for lang in LANGS:
        rk = []
        for r in usable:
            tr = target_rank(bm.score_all(r["question"][lang]), ids, pos[r["target_id"]], zero_means_unretrieved=True)
            rk.append(tr)
            per_q[r["qid"]]["bm25_rank_" + lang] = tr["rank"]
        report["bm25_title_abstract"][lang] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in summarise(rk).items()}

    scores = e5_small(docs, {lang: [r["question"][lang] for r in usable] for lang in LANGS})
    report["e5_small_title_abstract"] = {}
    for lang in LANGS:
        rk = []
        for j, r in enumerate(usable):
            tr = target_rank([float(x) for x in scores[lang][j]], ids, pos[r["target_id"]])
            rk.append(tr)
            per_q[r["qid"]]["e5s_rank_" + lang] = tr["rank"]
        report["e5_small_title_abstract"][lang] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in summarise(rk).items()}

    by_id = {d["id"]: d for d in docs}
    fail_count, fail_types, measures = 0, {}, []
    for r in usable:
        d = by_id[r["target_id"]]
        fails, m = checks.check_one(r["question"], d["title"], d["text"], cap)
        per_q[r["qid"]].update(m)
        per_q[r["qid"]]["fails"] = fails
        per_q[r["qid"]]["unsuitable"] = r["question"]["unsuitable"]
        measures.append(m)
        if fails:
            fail_count += 1
        for f in fails:
            key = ":".join(f.split(":")[:2])
            fail_types[key] = fail_types.get(key, 0) + 1
    dups = checks.near_duplicates([(r["qid"], r["question"]["en"]) for r in usable])
    ov = sorted(m["overlap_en"] for m in measures)
    report["mechanical"] = {
        "questions_failing_any_check": fail_count, "failure_types": fail_types, "near_duplicate_pairs": dups,
        "overlap_en": {"min": ov[0], "median": statistics.median(ov), "p80": ov[int(0.8 * len(ov)) - 1],
                       "p90": ov[int(0.9 * len(ov)) - 1], "max": ov[-1], "all": ov},
        "english_share_hinglish_median": statistics.median(m["english_share_hinglish"] for m in measures),
        "english_share_hi_rom_median": statistics.median(m["english_share_hi_rom"] for m in measures),
        "extra_source_words_hinglish": sorted(m["extra_source_words_hinglish"] for m in measures),
        "extra_source_words_hi_rom": sorted(m["extra_source_words_hi_rom"] for m in measures),
        "english_share_gap_min": min(round(m["english_share_hinglish"] - m["english_share_hi_rom"], 3) for m in measures),
        "flagged_unsuitable_by_drafter": sum(1 for r in usable if r["question"]["unsuitable"]),
    }
    b = report["bm25_title_abstract"]["en"]
    e = report["e5_small_title_abstract"]["en"]
    report["band"] = {
        "bm25_en_mrr10_in_0.30_0.75": 0.30 <= b["mrr@10"] <= 0.75,
        "bm25_en_recall1_le_0.70": b["recall@1"] <= 0.70,
        "bm25_en_recall10_ge_0.40": b["recall@10"] >= 0.40,
        "e5small_en_recall10_ge_0.50": e["recall@10"] >= 0.50,
        "mechanical_failures_le_6": fail_count <= 6,
    }
    report["band"]["all_met"] = all(report["band"].values())
    (folder / "calibration_report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    (folder / "calibration_per_question.json").write_text(json.dumps(per_q, indent=1, ensure_ascii=False))
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
