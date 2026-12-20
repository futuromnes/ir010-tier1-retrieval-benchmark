#!/usr/bin/env python3
"""Post-freeze convenience file (20 December 2026). Not part of the frozen protocol. Changes no number.

Compares freshly produced outputs of the two statistical programs with the outputs released in this pack.

    python portable/compare_with_released.py REPRODUCED_FOLDER analysis_outputs/final

per_query.tsv is compared byte for byte. results.json is compared value by value: every key, every
string, every whole number exactly, and every other number both exactly and within 1e-9. The key
"meta" holds run times and dates and is reported apart. Standard library only.
"""
import hashlib
import json
import sys


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def walk(a, b, path, out):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out["missing"].append(path + "/" + k)
            else:
                walk(a[k], b[k], path + "/" + k, out)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out["different"].append((path, "list length %d against %d" % (len(a), len(b))))
        else:
            for i, (x, y) in enumerate(zip(a, b)):
                walk(x, y, "%s[%d]" % (path, i), out)
    else:
        out["leaves"] += 1
        if a == b and type(a) is type(b):
            out["exact"] += 1
        elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) \
                and abs(a - b) <= 1e-9:
            out["within_1e-9"].append((path, a, b))
        else:
            out["different"].append((path, a, b))


def main():
    new, old = sys.argv[1], sys.argv[2]
    ok = True
    for prog in ("py", "js"):
        a, b = "%s/%s/per_query.tsv" % (new, prog), "%s/%s/per_query.tsv" % (old, prog)
        same = sha(a) == sha(b)
        ok &= same
        print("%s per_query.tsv: %s (SHA-256 %s)" % (prog, "identical byte for byte" if same else "DIFFERENT", sha(a)))
        ra = json.load(open("%s/%s/results.json" % (new, prog)))
        rb = json.load(open("%s/%s/results.json" % (old, prog)))
        whole_same = sha("%s/%s/results.json" % (new, prog)) == sha("%s/%s/results.json" % (old, prog))
        meta_a, meta_b = ra.pop("meta", None), rb.pop("meta", None)
        out = {"missing": [], "different": [], "within_1e-9": [], "leaves": 0, "exact": 0}
        walk(ra, rb, "", out)
        print("%s results.json: %d values compared outside 'meta'; %d exactly equal; %d equal within 1e-9 only; "
              "%d different; %d keys present on one side only; whole file identical byte for byte: %s"
              % (prog, out["leaves"], out["exact"], len(out["within_1e-9"]), len(out["different"]),
                 len(out["missing"]), "yes" if whole_same else "no"))
        if meta_a != meta_b:
            mo = {"missing": [], "different": [], "within_1e-9": [], "leaves": 0, "exact": 0}
            walk(meta_a, meta_b, "/meta", mo)
            print("   'meta' differs in: %s" % ", ".join(sorted({d[0] for d in mo["different"]} | set(mo["missing"]))))
        for d in out["different"][:20]:
            print("   DIFFERENT", d)
        for d in out["missing"][:20]:
            print("   ONE SIDE ONLY", d)
        ok &= not out["different"] and not out["missing"]
    print("RESULT:", "the released statistical outputs are reproduced" if ok else "NOT REPRODUCED, see the lines above")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
