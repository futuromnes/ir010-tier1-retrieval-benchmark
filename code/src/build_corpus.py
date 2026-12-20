"""Build the fixed English corpus for the IR-010 Tier 1 known-item study.

Two steps, so the cleaning can be repeated without touching the network.

  python src/build_corpus.py fetch   # seeded samples from the OpenAlex API -> data/raw/
  python src/build_corpus.py clean   # filters and near-duplicate removal -> data/corpus.jsonl

No hand-picking. Every inclusion and exclusion is a rule in this file.
The OpenAlex database changes every day, so a later "fetch" with the same seeds may
return different works. The frozen record is data/corpus.jsonl and its checksum.
src/rebuild_corpus_from_ids.py rebuilds the texts from the identifier list.

Python 3.9. "fetch" uses the standard library only. "clean" needs numpy and scikit-learn.
"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
SEED = 20261218
USER_AGENT = "research-client/1.0 (academic retrieval benchmark; standard library urllib)"
API = "https://api.openalex.org/works"

# Fifteen clinical areas: OpenAlex subfields of the field Medicine (fields/27).
# Chosen before any abstract was read, from the list of subfields and their counts only.
AREAS = [
    ("2705", "Cardiology and Cardiovascular Medicine"),
    ("2730", "Oncology"),
    ("2712", "Endocrinology, Diabetes and Metabolism"),
    ("2725", "Infectious Diseases"),
    ("2740", "Pulmonary and Respiratory Medicine"),
    ("2738", "Psychiatry and Mental Health"),
    ("2728", "Clinical Neurology"),
    ("2731", "Ophthalmology"),
    ("2729", "Obstetrics and Gynecology"),
    ("2735", "Pediatrics, Perinatology and Child Health"),
    ("2715", "Gastroenterology"),
    ("2727", "Nephrology"),
    ("2745", "Rheumatology"),
    ("2708", "Dermatology"),
    ("2746", "Surgery"),
]

# Document types, how each is defined in the query, and how many are sampled per area.
TYPES = [
    ("rct", "study_designs.id:randomized-controlled-trial", 280),
    ("systematic_review", "study_designs.id:systematic-review", 240),
    ("guideline", 'title.search:(guideline OR guidelines OR "consensus statement" OR "position statement")', 100),
]
TYPE_PRIORITY = {"guideline": 0, "systematic_review": 1, "rct": 2}

BASE_FILTER = ("primary_topic.field.id:27,language:en,has_abstract:true,is_retracted:false,"
               "primary_location.license:cc-by,primary_location.version:publishedVersion,"
               "publication_year:2015-2025,type:article|review")
SELECT = ("id,doi,title,publication_year,type,language,is_retracted,primary_location,"
          "abstract_inverted_index,study_designs,primary_topic")

MIN_WORDS, MAX_WORDS = 80, 700
NEAR_DUP_JACCARD = 0.60
ANIMAL_TITLE = re.compile(r"\b(rat|rats|mice|mouse|murine|porcine|canine|bovine|zebrafish|veterinary|"
                          r"animal model|animal models|in vitro)\b", re.I)
PULLED_TITLE = re.compile(r"^\s*(retracted|retraction|withdrawn|expression of concern|correction|corrigendum|erratum)\b", re.I)
STOPWORDS = {"the", "of", "and", "in", "to", "a", "with", "for", "was", "were", "is", "that"}


def stratum_seed(area_index, type_index):
    return SEED + 10 * area_index + type_index


def get_json(url, tries=5):
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.load(resp), dict(resp.headers)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = int(e.headers.get("Retry-After", "2"))
                if wait > 120:
                    raise RuntimeError("daily budget spent; stopping politely (Retry-After %d s)" % wait)
                time.sleep(wait + 1)
            elif e.code >= 500:
                time.sleep(2 ** attempt)
            else:
                raise
    raise RuntimeError("gave up on %s" % url)


def fetch():
    RAW.mkdir(parents=True, exist_ok=True)
    log = []
    for ai, (sub, area) in enumerate(AREAS):
        for ti, (tname, tfilter, n) in enumerate(TYPES):
            seed = stratum_seed(ai, ti)
            pages = (n + 99) // 100
            for page in range(1, pages + 1):
                out = RAW / ("%s_%s_p%d.json" % (sub, tname, page))
                if out.exists():
                    continue
                flt = "%s,primary_topic.subfield.id:%s,%s" % (BASE_FILTER, sub, tfilter)
                q = urllib.parse.urlencode({"filter": flt, "sample": n, "seed": seed, "per_page": 100,
                                            "page": page, "select": SELECT})
                url = API + "?" + q
                data, headers = get_json(url)
                meta = {k: v for k, v in data.get("meta", {}).items() if k not in ("notice", "x_query")}
                out.write_text(json.dumps({"url": url, "fetched_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                           "area": area, "subfield": sub, "doc_type": tname, "seed": seed,
                                           "meta": meta, "results": data["results"]}, ensure_ascii=False))
                log.append({"file": out.name, "n": len(data["results"]), "meta": meta,
                            "remaining_usd": headers.get("x-ratelimit-remaining-usd")})
                print(out.name, len(data["results"]), meta.get("count"), headers.get("x-ratelimit-remaining-usd"), flush=True)
                time.sleep(1.1)  # at most one request a second; the keyless limit is 10 a second
    (ROOT / "logs" / "corpus_fetch_log.json").write_text(json.dumps(log, indent=1))


def rebuild_abstract(inv):
    if not inv:
        return ""
    pos = {}
    for word, places in inv.items():
        for p in places:
            pos[p] = word
    return " ".join(pos[i] for i in sorted(pos))


def clean_text(s):
    s = re.sub(r"<[^>]+>", " ", s or "")          # JATS or HTML tags
    s = s.replace(" ", " ")
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^(abstract|summary)\s*[:.]?\s*", "", s, flags=re.I)
    return s


def norm_title(t):
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def words(s):
    return re.findall(r"[a-z0-9]+", s.lower())


def looks_english(text):
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    ascii_share = sum(1 for c in letters if c.isascii()) / len(letters)
    w = words(text)
    stop_share = sum(1 for x in w if x in STOPWORDS) / max(len(w), 1)
    return ascii_share >= 0.97 and stop_share >= 0.10


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def clean():
    import numpy as np
    from sklearn.feature_extraction.text import CountVectorizer

    counts = {}
    rows = {}
    raw_files = sorted(RAW.glob("*.json"))
    n_raw = 0
    for f in raw_files:
        page = json.loads(f.read_text())
        for w in page["results"]:
            n_raw += 1
            wid = w["id"].rsplit("/", 1)[-1]
            rec = rows.get(wid)
            if rec is None:
                rec = rows[wid] = {"work": w, "area": page["area"], "subfield": page["subfield"], "strata": []}
            if page["doc_type"] not in rec["strata"]:
                rec["strata"].append(page["doc_type"])
    counts["01_records_returned_by_the_api"] = n_raw
    counts["02_unique_works_after_removing_same_id_drawn_in_two_strata"] = len(rows)

    removed = {"no_abstract_or_title": 0, "abstract_shorter_than_%d_words" % MIN_WORDS: 0,
               "abstract_longer_than_%d_words" % MAX_WORDS: 0, "not_english": 0,
               "retracted_or_notice": 0, "licence_not_cc_by": 0, "no_doi": 0, "animal_or_in_vitro_title": 0}
    docs = []
    for wid in sorted(rows, key=lambda x: int(x[1:])):
        rec = rows[wid]
        w = rec["work"]
        title = clean_text(w.get("title") or "")
        abstract = clean_text(rebuild_abstract(w.get("abstract_inverted_index")))
        loc = w.get("primary_location") or {}
        if not title or not abstract:
            removed["no_abstract_or_title"] += 1
            continue
        nw = len(abstract.split())
        if nw < MIN_WORDS:
            removed["abstract_shorter_than_%d_words" % MIN_WORDS] += 1
            continue
        if nw > MAX_WORDS:
            removed["abstract_longer_than_%d_words" % MAX_WORDS] += 1
            continue
        if w.get("language") != "en" or not looks_english(abstract) or not looks_english(title + " the of"):
            removed["not_english"] += 1
            continue
        if w.get("is_retracted") or PULLED_TITLE.search(title):
            removed["retracted_or_notice"] += 1
            continue
        if loc.get("license") != "cc-by":
            removed["licence_not_cc_by"] += 1
            continue
        if not w.get("doi"):
            removed["no_doi"] += 1
            continue
        if ANIMAL_TITLE.search(title):
            removed["animal_or_in_vitro_title"] += 1
            continue
        strata = sorted(rec["strata"], key=TYPE_PRIORITY.get)
        src = loc.get("source") or {}
        docs.append({
            "id": wid,
            "title": title,
            "text": abstract,
            "year": w.get("publication_year"),
            "doc_type": strata[0],
            "doc_type_all_strata": strata,
            "openalex_type": w.get("type"),
            "study_designs": [d["display_name"] for d in (w.get("study_designs") or [])],
            "area": rec["area"],
            "subfield_id": rec["subfield"],
            "doi": w["doi"],
            "openalex_id": w["id"],
            "journal": src.get("display_name"),
            "journal_in_doaj": src.get("is_in_doaj"),
            "licence": "CC BY (OpenAlex primary_location.license = cc-by, publishedVersion; not checked at the publisher)",
            "licence_url": "https://creativecommons.org/licenses/by/4.0/ (version not recorded by OpenAlex)",
            "source": "OpenAlex API (metadata CC0); abstract rebuilt from abstract_inverted_index",
        })
    counts["03_removed_by_rule"] = removed
    counts["04_left_before_duplicate_removal"] = len(docs)

    # Near-duplicates, rule 1: same normalised title. Keep the lowest OpenAlex number.
    seen, keep, dup_title = {}, [], []
    for d in docs:
        key = norm_title(d["title"])
        if key in seen:
            dup_title.append((d["id"], seen[key]))
        else:
            seen[key] = d["id"]
            keep.append(d)
    docs = keep
    counts["05_removed_same_normalised_title"] = len(dup_title)

    # Near-duplicates, rule 2: Jaccard similarity of the abstract word sets at or above the threshold.
    vec = CountVectorizer(binary=True, token_pattern=r"[a-z0-9]+", lowercase=True, dtype=np.float32)
    X = vec.fit_transform([d["text"] for d in docs]).tocsr()
    sizes = np.asarray(X.sum(axis=1)).ravel()
    pairs, band = [], {"0.40-0.49": 0, "0.50-0.59": 0}
    step = 500
    for start in range(0, X.shape[0], step):
        inter = (X[start:start + step] @ X.T).toarray()
        union = sizes[start:start + step, None] + sizes[None, :] - inter
        jac = inter / union
        for i, j in zip(*np.where(jac >= 0.40)):
            gi = start + int(i)
            if int(j) <= gi:
                continue
            v = float(jac[i, j])
            if v >= NEAR_DUP_JACCARD:
                pairs.append((gi, int(j), round(v, 3)))
            elif v >= 0.50:
                band["0.50-0.59"] += 1
            else:
                band["0.40-0.49"] += 1
    drop = set()
    for i, j, v in sorted(pairs):
        if i in drop or j in drop:
            continue
        drop.add(j)  # j is later in the sorted order, so the lower OpenAlex number is kept
    dup_log = [{"kept": docs[i]["id"], "removed_or_linked": docs[j]["id"], "jaccard": v,
                "kept_title": docs[i]["title"][:120], "other_title": docs[j]["title"][:120]} for i, j, v in sorted(pairs)]
    docs = [d for k, d in enumerate(docs) if k not in drop]
    counts["06_near_duplicate_pairs_abstract_jaccard_ge_%.2f" % NEAR_DUP_JACCARD] = len(pairs)
    counts["07_removed_as_near_duplicate_abstract"] = len(drop)
    counts["08_pairs_left_in_corpus_below_threshold"] = band
    counts["09_final_corpus_size"] = len(docs)
    by_area, by_type = {}, {}
    for d in docs:
        by_area[d["area"]] = by_area.get(d["area"], 0) + 1
        by_type[d["doc_type"]] = by_type.get(d["doc_type"], 0) + 1
    counts["10_by_area"] = by_area
    counts["11_by_doc_type"] = by_type
    counts["12_by_year"] = {str(y): sum(1 for d in docs if d["year"] == y) for y in sorted({d["year"] for d in docs})}
    counts["13_journal_in_doaj"] = sum(1 for d in docs if d["journal_in_doaj"])

    out = ROOT / "data" / "corpus.jsonl"
    with open(out, "w", encoding="utf-8") as f:
        for d in docs:
            f.write(json.dumps(d, ensure_ascii=False, sort_keys=True) + "\n")
    ids = ROOT / "data" / "corpus_ids.txt"
    ids.write_text("".join("%s\t%s\n" % (d["id"], d["doi"]) for d in docs))
    (ROOT / "logs" / "corpus_duplicates_removed.json").write_text(
        json.dumps({"same_title": dup_title, "abstract_pairs": dup_log}, indent=1, ensure_ascii=False))
    raw_sums = {f.name: sha256_file(f) for f in raw_files}
    (ROOT / "data" / "raw_pages_sha256.json").write_text(json.dumps(raw_sums, indent=1, sort_keys=True))
    manifest = {
        "frozen": "see git log for the dated commit",
        "seed": SEED, "base_filter": BASE_FILTER, "areas": AREAS,
        "types": [{"name": t, "filter": f, "sampled_per_area": n} for t, f, n in TYPES],
        "rules": {"min_words": MIN_WORDS, "max_words": MAX_WORDS, "near_dup_jaccard": NEAR_DUP_JACCARD},
        "files": {"data/corpus.jsonl": {"rows": len(docs), "bytes": out.stat().st_size, "sha256": sha256_file(out)},
                  "data/corpus_ids.txt": {"rows": len(docs), "bytes": ids.stat().st_size, "sha256": sha256_file(ids)},
                  "data/raw_pages_sha256.json": {"sha256": sha256_file(ROOT / "data" / "raw_pages_sha256.json")}},
        "counts": counts,
    }
    (ROOT / "data" / "corpus_manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False))
    print(json.dumps(counts, indent=1))
    print("corpus sha256", manifest["files"]["data/corpus.jsonl"]["sha256"])


if __name__ == "__main__":
    {"fetch": fetch, "clean": clean}[sys.argv[1]]()
