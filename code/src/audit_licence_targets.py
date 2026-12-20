"""Check the licence Crossref holds for every final and reserve TARGET (165 works). Public API, no key, one request
a second, DOIs only. Reads target identifiers, not questions. Does not change the corpus or the targets.

    python src/audit_licence_targets.py        -> logs/licence_audit_targets.json
"""
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from audit_licence_crossref import UA, classify  # noqa: E402

t = json.loads((ROOT / "data" / "targets.json").read_text())
want = {x["target_id"]: x["qid"] for x in t["final"] + t["reserve"]}
docs = {}
for l in open(ROOT / "data" / "corpus.jsonl", encoding="utf-8"):
    d = json.loads(l)
    if d["id"] in want:
        docs[d["id"]] = d
rows = []
for tid, qid in want.items():
    doi = docs[tid]["doi"].replace("https://doi.org/", "")
    try:
        req = urllib.request.Request("https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/"), headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=40) as resp:
            msg = json.load(resp)["message"]
        lic = msg.get("license") or []
        rows.append({"qid": qid, "id": tid, "doi": doi, "result": classify(lic), "publisher": msg.get("publisher"),
                     "crossref_licences": [l.get("URL") for l in lic]})
    except Exception as e:  # recorded, not retried
        rows.append({"qid": qid, "id": tid, "doi": doi, "result": "lookup_failed", "error": str(e)[:200]})
    time.sleep(1.0)
tally = {}
for r in rows:
    tally[r["result"]] = tally.get(r["result"], 0) + 1
(ROOT / "logs" / "licence_audit_targets.json").write_text(json.dumps(
    {"date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "n": len(rows), "tally": tally, "rows": rows}, indent=1))
print(json.dumps(tally))
