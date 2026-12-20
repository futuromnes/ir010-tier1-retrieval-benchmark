"""Rebuild the corpus texts from the identifier list, for anyone who receives identifiers only.

    python src/rebuild_corpus_from_ids.py data/corpus_ids.txt rebuilt_corpus.jsonl

Reads each work from the OpenAlex API in batches of 50 (public API, at most one request a second),
rebuilds the abstract from abstract_inverted_index with the same cleaning as build_corpus.py, and
writes one JSON line per work. OpenAlex records can change, so the script prints how many titles and
abstracts differ from the checksums in data/corpus_text_sha256.tsv when that file is present.
Standard library only. Python 3.9.
"""
import hashlib
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_corpus import API, USER_AGENT, clean_text, rebuild_abstract  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def text_sha(title, text):
    return hashlib.sha256((title + "\n" + text).encode("utf-8")).hexdigest()


def main():
    ids = [l.split("\t")[0] for l in open(sys.argv[1]) if l.strip()]
    sums = {}
    p = ROOT / "data" / "corpus_text_sha256.tsv"
    if p.exists():
        sums = dict(l.rstrip("\n").split("\t") for l in open(p))
    changed = missing = 0
    with open(sys.argv[2], "w", encoding="utf-8") as out:
        for i in range(0, len(ids), 50):
            batch = ids[i:i + 50]
            q = urllib.parse.urlencode({"filter": "openalex:" + "|".join(batch), "per_page": 50,
                                        "select": "id,doi,title,publication_year,abstract_inverted_index"})
            req = urllib.request.Request(API + "?" + q, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as resp:
                got = {w["id"].rsplit("/", 1)[-1]: w for w in json.load(resp)["results"]}
            for wid in batch:
                w = got.get(wid)
                if not w:
                    missing += 1
                    continue
                title = clean_text(w.get("title") or "")
                text = clean_text(rebuild_abstract(w.get("abstract_inverted_index")))
                if sums and sums.get(wid) != text_sha(title, text):
                    changed += 1
                out.write(json.dumps({"id": wid, "title": title, "text": text, "year": w.get("publication_year"),
                                      "doi": w.get("doi")}, ensure_ascii=False) + "\n")
            time.sleep(1.1)
    print("works requested", len(ids), "missing", missing, "text differs from frozen checksum", changed)


if __name__ == "__main__":
    main()
