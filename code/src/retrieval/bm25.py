"""Okapi BM25 in pure Python. No stemming, no stop words. Deterministic.

Changes from the harness version (retrieval_eval/bm25.py):
1. Tokeniser keeps Unicode combining marks inside a word, so Devanagari words are not split at vowel signs.
2. Query terms are summed in sorted order, so the floating point sum never depends on set ordering.
3. Scores are rounded to 9 decimal places before ranking, so "tied" has one exact meaning.
4. score_all() returns the score of every document, so the target's rank and its ties can be counted
   over the whole corpus. A document that shares no term with the query has score 0.0.
5. The text fields that are indexed are chosen by the caller.
"""
import math
import unicodedata
from collections import Counter

K1, B = 1.5, 0.75
ROUND = 9


def tokenize(text):
    """Lower-case, then maximal runs of letters, digits and combining marks (Unicode L*, N*, M*)."""
    out, cur = [], []
    for ch in text.lower():
        cat = unicodedata.category(ch)[0]
        if cat in "LNM":
            cur.append(ch)
        elif cur:
            out.append("".join(cur))
            cur = []
    if cur:
        out.append("".join(cur))
    return out


class BM25:
    name = "bm25"

    def __init__(self, k1=K1, b=B):
        self.k1, self.b = k1, b

    def index(self, texts):
        """texts: list of strings, one per document, in corpus order."""
        self.n = len(texts)
        self.postings, self.lengths = {}, []
        for i, t in enumerate(texts):
            toks = tokenize(t)
            self.lengths.append(len(toks))
            for term, tf in Counter(toks).items():
                self.postings.setdefault(term, []).append((i, tf))
        self.avg = sum(self.lengths) / max(self.n, 1)
        self.idf = {t: math.log(1 + (self.n - len(p) + 0.5) / (len(p) + 0.5)) for t, p in self.postings.items()}

    def score_all(self, query):
        """Return a list of n scores. Each distinct query term counts once."""
        scores = [0.0] * self.n
        for term in sorted(set(tokenize(query))):
            idf = self.idf.get(term)
            if idf is None:
                continue
            for i, tf in self.postings[term]:
                norm = tf + self.k1 * (1 - self.b + self.b * self.lengths[i] / self.avg)
                scores[i] += idf * tf * (self.k1 + 1) / norm
        return [round(s, ROUND) for s in scores]
