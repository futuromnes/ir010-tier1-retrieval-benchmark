"""Audit the OpenAlex licence field against Crossref for a seeded random sample of the corpus.

    python src/audit_licence_crossref.py 150

For each sampled DOI, reads https://api.crossref.org/works/{doi} (public API, no key, about one
request a second) and looks at the "license" list the publisher deposited. Standard library only.
This is an audit of how reliable the OpenAlex field is. It does not change the corpus.
"""
import json
import random
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED = 2026121810
UA = "research-client/1.0 (academic retrieval benchmark; standard library urllib)"


def classify(licences):
    urls = [l.get("URL", "").lower() for l in licences or []]
    if not urls:
        return "no_licence_in_crossref"
    cc = [u for u in urls if "creativecommons.org" in u]
    if any(re.search(r"creativecommons\.org/licenses/by/\d", u) for u in cc):
        return "cc_by_confirmed"
    if cc:
        return "other_cc_licence"
    return "non_cc_licence_only"


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 150
    docs = [json.loads(l) for l in open(ROOT / "data" / "corpus.jsonl", encoding="utf-8")]
    sample = random.Random(SEED).sample(docs, n)
    rows = []
    for i, d in enumerate(sample):
        doi = d["doi"].replace("https://doi.org/", "")
        url = "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as resp:
                msg = json.load(resp)["message"]
            lic = msg.get("license") or []
            rows.append({"id": d["id"], "doi": doi, "result": classify(lic),
                         "crossref_licences": [{"URL": l.get("URL"), "content-version": l.get("content-version")} for l in lic],
                         "publisher": msg.get("publisher"), "journal_in_doaj": d.get("journal_in_doaj")})
        except Exception as e:  # recorded, not retried: a refusal is not worked around
            rows.append({"id": d["id"], "doi": doi, "result": "lookup_failed", "error": str(e)[:200]})
        if (i + 1) % 25 == 0:
            print(i + 1, flush=True)
        time.sleep(1.0)
    tally = {}
    for r in rows:
        tally[r["result"]] = tally.get(r["result"], 0) + 1
    out = {"seed": SEED, "n": n, "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "tally": tally, "rows": rows}
    (ROOT / "logs" / "licence_audit_crossref.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps(tally, indent=1))


if __name__ == "__main__":
    main()
