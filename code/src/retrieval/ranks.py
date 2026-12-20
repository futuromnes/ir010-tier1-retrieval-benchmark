"""Target rank, tie handling and metrics. Standard library only.

One relevant document (the target) per query. Scores: higher is better.

Definitions (protocol section 7 and statistical specification section 3):
  g = number of documents with a score strictly greater than the target's score
  m = number of OTHER documents with a score exactly equal to the target's score
  b = number of those m documents whose identifier sorts before the target's identifier
      (identifiers are OpenAlex work numbers, compared as integers, ascending)
  deterministic rank  r = g + 1 + b            (primary)
  tie block           ranks g + 1 ... g + m + 1, each equally likely under random tie-breaking
  BM25 only: if the target's score is 0 (it shares no term with the query) it is NOT RETRIEVED:
      reciprocal rank 0 and every Recall@k 0, under both the primary rule and the sensitivity rule.
"""


def id_key(doc_id):
    return int(doc_id[1:])


def target_rank(scores, ids, target_index, zero_means_unretrieved=False):
    """Return dict with g, m, b, rank (None if not retrieved)."""
    s = scores[target_index]
    if zero_means_unretrieved and s == 0.0:
        return {"g": None, "m": None, "b": None, "rank": None, "score": s}
    tkey = id_key(ids[target_index])
    g = m = b = 0
    for i, x in enumerate(scores):
        if x > s:
            g += 1
        elif x == s and i != target_index:
            m += 1
            if id_key(ids[i]) < tkey:
                b += 1
    return {"g": g, "m": m, "b": b, "rank": g + 1 + b, "score": s}


def rr_at(rank, cutoff=10):
    """Reciprocal rank with a cutoff. Rank beyond the cutoff, or not retrieved, scores 0."""
    return 1.0 / rank if rank is not None and rank <= cutoff else 0.0


def hit_at(rank, k):
    return 1.0 if rank is not None and rank <= k else 0.0


def expected_rr_at(g, m, cutoff=10):
    """Mean of rr_at over the tie block g+1 .. g+m+1 (random tie-breaking). g None means not retrieved."""
    if g is None:
        return 0.0
    return sum(rr_at(r, cutoff) for r in range(g + 1, g + m + 2)) / (m + 1)


def expected_hit_at(g, m, k):
    if g is None:
        return 0.0
    return sum(hit_at(r, k) for r in range(g + 1, g + m + 2)) / (m + 1)


def summarise(rank_rows, cutoff=10):
    """rank_rows: list of dicts from target_rank. Returns the metric block."""
    n = len(rank_rows)
    out = {"queries": n,
           "mrr@%d" % cutoff: sum(rr_at(r["rank"], cutoff) for r in rank_rows) / n,
           "mrr_uncut": sum(rr_at(r["rank"], 10 ** 9) for r in rank_rows) / n,
           "mrr@%d_expected_ties" % cutoff: sum(expected_rr_at(r["g"], r["m"], cutoff) for r in rank_rows) / n,
           "not_retrieved": sum(1 for r in rank_rows if r["rank"] is None),
           "targets_with_a_tie": sum(1 for r in rank_rows if r["m"])}
    for k in (1, 5, 10):
        out["recall@%d" % k] = sum(hit_at(r["rank"], k) for r in rank_rows) / n
    return out
