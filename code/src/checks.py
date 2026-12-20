"""Mechanical checks on questions. No retrieval system is used here. Standard library only.

Checks (protocol section 9):
  1. copy      no run of four or more consecutive words from the title or the abstract (all Roman-script versions)
  2. overlap   content-word overlap of the English question with title + abstract is at or under the cap
  3. script    Devanagari where required, Roman only where required
  4. length    word counts inside fixed limits
  5. mixing    measured share of words shared with the English version: Hinglish inside a band, Romanised
               Hindi lower by a margin. Revised in protocol v1.0 (after the round 1 critiques): the target
               document is no longer consulted
  7. source    words and numbers a non-English version took from the source that the English question does
               not use. Revised in protocol v1.0: numbers are counted, and HI-DEV is checked too
  6. duplicate near-duplicate English questions across the set (run over the whole set)
"""
import re
import unicodedata

STOP = set("""a an the of in on at to for from by with without and or but nor so than then that this these those
is are was were be been being am do does did done has have had having will would shall should can could may might must
it its their there here they them he she his her we our you your i me my who whom whose which what when where why how
as if not no yes also only more most less least very much many few some any all each both either neither such same other
into over under between among after before during about against per via within across up down out off again further
study studies trial trials patient patients participant participants group groups compared comparison versus vs
result results effect effects significant significantly associated association""".split())

LEN_LIMITS = {"en": (8, 40), "hi_dev": (6, 50), "hi_rom": (6, 50), "hinglish": (6, 50)}
HINGLISH_BAND = (0.25, 0.70)
MIXING_GAP_MIN = 0.10          # Hinglish English share minus Romanised Hindi English share
DUP_JACCARD = 0.60
EXTRA_SOURCE_WORDS_MAX = None   # set during calibration; None means measured but not enforced


def toks(text):
    """Lower-cased runs of letters, digits and combining marks."""
    out, cur = [], []
    for ch in text.lower():
        if unicodedata.category(ch)[0] in "LNM":
            cur.append(ch)
        elif cur:
            out.append("".join(cur))
            cur = []
    if cur:
        out.append("".join(cur))
    return out


def content(tokens):
    return [t for t in tokens if t not in STOP and not t.isdigit() and len(t) > 1]


def longest_shared_run(q_tokens, d_tokens):
    """Length of the longest run of consecutive tokens of q that appears in d."""
    best = 0
    grams = {}
    for n in range(1, 8):
        grams[n] = {tuple(d_tokens[i:i + n]) for i in range(len(d_tokens) - n + 1)}
    for i in range(len(q_tokens)):
        for n in range(best + 1, 8):
            if i + n <= len(q_tokens) and tuple(q_tokens[i:i + n]) in grams[n]:
                best = n
            else:
                break
    return best


def overlap(en_question, title, abstract):
    q = set(content(toks(en_question)))
    d = set(toks(title + " " + abstract))
    return len(q & d) / len(q) if q else 0.0


def script_shares(text):
    letters = [c for c in text if c.isalpha() or unicodedata.category(c)[0] == "M"]
    if not letters:
        return {"devanagari": 0.0, "latin": 0.0, "other": 0.0}
    dev = sum(1 for c in letters if "ऀ" <= c <= "ॿ")
    lat = sum(1 for c in letters if c.isascii())
    return {"devanagari": dev / len(letters), "latin": lat / len(letters),
            "other": (len(letters) - dev - lat) / len(letters)}


def english_share(text, en_question, title=None, abstract=None):
    """Share of the tokens of a Roman-script version that also occur in the English version of the question.
    A proxy for the share of English words. It does not look at the target document (title and abstract are
    accepted for older callers and ignored). Protocol v1.0 draft used the source as well; that was removed
    after the round 1 critiques because it let the target influence a language measure."""
    t = [x for x in toks(text) if not x.isdigit()]
    eng = set(toks(en_question))
    return sum(1 for x in t if x in eng) / len(t) if t else 0.0


def source_terms(text, d_set):
    """Distinct tokens of a question version that occur in the source: content words and numbers."""
    return sorted(t for t in set(toks(text)) if t in d_set and (t.isdigit() or (t not in STOP and len(t) > 1)))


def check_one(q, title, abstract, cap):
    """q: dict with en, hi_dev, hi_rom, hinglish. Returns (list of failures, measures)."""
    fails, m = [], {}
    d_tokens = toks(title + " . " + abstract)
    t_tokens, a_tokens = toks(title), toks(abstract)
    for v in ("en", "hi_rom", "hinglish"):
        run = max(longest_shared_run(toks(q[v]), t_tokens), longest_shared_run(toks(q[v]), a_tokens))
        m["run_" + v] = run
        if run >= 4:
            fails.append("copy:%s:%d" % (v, run))
    m["overlap_en"] = round(overlap(q["en"], title, abstract), 3)
    if cap is not None and m["overlap_en"] > cap + 1e-9:
        fails.append("overlap:%.2f" % m["overlap_en"])
    s = script_shares(q["hi_dev"])
    m["hi_dev_devanagari_share"] = round(s["devanagari"], 3)
    if s["devanagari"] < 0.60 or s["other"] > 0:
        fails.append("script:hi_dev")
    for v in ("en", "hi_rom", "hinglish"):
        s = script_shares(q[v])
        if s["devanagari"] > 0 or s["other"] > 0:
            fails.append("script:%s" % v)
    for v, (lo, hi) in LEN_LIMITS.items():
        n = len(q[v].split())
        m["words_" + v] = n
        if not lo <= n <= hi:
            fails.append("length:%s:%d" % (v, n))
    m["english_share_hinglish"] = round(english_share(q["hinglish"], q["en"], title, abstract), 3)
    m["english_share_hi_rom"] = round(english_share(q["hi_rom"], q["en"], title, abstract), 3)
    if not HINGLISH_BAND[0] <= m["english_share_hinglish"] <= HINGLISH_BAND[1]:
        fails.append("mixing:hinglish:%.2f" % m["english_share_hinglish"])
    if m["english_share_hinglish"] - m["english_share_hi_rom"] < MIXING_GAP_MIN - 1e-9:
        fails.append("mixing:gap:%.2f" % (m["english_share_hinglish"] - m["english_share_hi_rom"]))
    # Words of the Roman-script versions that occur in the source but not in the English question.
    # These are terms the version took from the abstract and not from the English wording.
    d_set, en_set = set(d_tokens), set(toks(q["en"]))
    for v in ("en", "hi_dev", "hi_rom", "hinglish"):
        m["source_terms_" + v] = len(source_terms(q[v], d_set))
    for v in ("hinglish", "hi_rom", "hi_dev"):
        extra = [t for t in source_terms(q[v], d_set) if t not in en_set]
        m["extra_source_words_" + v] = len(extra)
        m["extra_source_words_list_" + v] = extra
        if EXTRA_SOURCE_WORDS_MAX is not None and len(extra) > EXTRA_SOURCE_WORDS_MAX.get(v, 2):
            fails.append("extra_source_words:%s:%d" % (v, len(extra)))
    if not q["en"].strip().endswith("?"):
        fails.append("form:en_not_a_question")
    return fails, m


def near_duplicates(questions):
    """questions: list of (qid, english text). Returns pairs with content-word Jaccard >= DUP_JACCARD."""
    sets = [(qid, set(content(toks(t)))) for qid, t in questions]
    out = []
    for i in range(len(sets)):
        for j in range(i + 1, len(sets)):
            a, b = sets[i][1], sets[j][1]
            if a and b:
                jac = len(a & b) / len(a | b)
                if jac >= DUP_JACCARD:
                    out.append((sets[i][0], sets[j][0], round(jac, 3)))
    return out
