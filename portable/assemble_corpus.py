#!/usr/bin/env python3
"""Post-freeze convenience file (20 December 2026). Not part of the frozen protocol. Changes no number.

Turns the output of the frozen rebuild script into a corpus file in the exact form of the frozen corpus,
and says whether it is the frozen corpus.

    python portable/assemble_corpus.py REBUILT.jsonl OUT_CORPUS.jsonl

REBUILT.jsonl is what `code/src/rebuild_corpus_from_ids.py` writes (id, title, text, year, doi).
This program adds the other fields of each record from `portable/corpus_metadata_full.jsonl.gz`
(every field of the frozen corpus except the abstract text), writes the lines in the frozen order and
serialisation, and then reports:

  1. for every document, whether SHA-256(title, line break, text) equals `corpus/corpus_text_sha256.tsv`;
  2. whether the whole file has the frozen checksum
     cee14acc9a9949942f337677115759c489295f532ee99e5e02fda24d453ae8d5.

If 2 holds, the file is byte for byte the frozen corpus and the frozen run guard accepts it.
If it does not, the list of differing documents is written beside the output. Nothing is repaired:
the titles in the metadata file are NOT used to overwrite a rebuilt title, so that a changed OpenAlex
record shows up as a difference. Standard library only.
"""
import gzip
import hashlib
import json
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parent.parent
FROZEN_SHA = "cee14acc9a9949942f337677115759c489295f532ee99e5e02fda24d453ae8d5"


def main():
    rebuilt_path, out_path = sys.argv[1], sys.argv[2]
    rebuilt = {}
    for line in open(rebuilt_path, encoding="utf-8"):
        d = json.loads(line)
        rebuilt[d["id"]] = d
    sums = dict(l.rstrip("\n").split("\t") for l in open(PACK / "corpus" / "corpus_text_sha256.tsv", encoding="utf-8"))
    missing, differ = [], []
    h = hashlib.sha256()
    n = 0
    with gzip.open(PACK / "portable" / "corpus_metadata_full.jsonl.gz", "rt", encoding="utf-8") as meta, \
            open(out_path, "w", encoding="utf-8", newline="\n") as out:
        for line in meta:
            m = json.loads(line)
            r = rebuilt.get(m["id"])
            if r is None:
                missing.append(m["id"])
                continue
            text_sha = hashlib.sha256((r["title"] + "\n" + r["text"]).encode("utf-8")).hexdigest()
            if text_sha != sums.get(m["id"]):
                differ.append(m["id"])
            m["title"] = r["title"]
            m["text"] = r["text"]
            s = json.dumps(m, ensure_ascii=False, sort_keys=True) + "\n"
            out.write(s)
            h.update(s.encode("utf-8"))
            n += 1
    print("documents written: %d of %d" % (n, len(sums)))
    print("missing from the rebuilt file: %d" % len(missing))
    print("title or text differs from the frozen per-document checksum: %d" % len(differ))
    whole = h.hexdigest()
    print("SHA-256 of the assembled corpus: %s" % whole)
    if whole == FROZEN_SHA:
        print("RESULT: this file is byte for byte the frozen corpus.")
        return 0
    report = out_path + ".differences.txt"
    with open(report, "w", encoding="utf-8") as f:
        f.write("missing\t" + "\t".join(missing) + "\n")
        f.write("differs\t" + "\t".join(differ) + "\n")
    print("RESULT: this file is NOT the frozen corpus. Identifiers are listed in %s. "
          "Read corpus/REBUILD.md, section 'OpenAlex records can change'." % report)
    return 1


if __name__ == "__main__":
    sys.exit(main())
