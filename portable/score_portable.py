#!/usr/bin/env python3
"""Post-freeze convenience file (20 December 2026). Not part of the frozen protocol. Changes no number.

Lets the frozen scoring program run on a machine other than the author's, without editing any frozen file.

Why it is needed. Two frozen files name model weights by their location on the author's machine:
`src/retrieval/score_run.py` (the folder of the two biomedical files) and `FREEZE_MANIFEST.json` (six
absolute weight paths). The manifest cannot be changed, because its checksum is what was time stamped.

What this wrapper does. It imports the frozen `score_run` module unchanged and, in memory only:
  1. points the biomedical folder at IR010_BIOMED_DIR (default: <work>/models/embeddinggemma-biomed-gguf);
  2. when the frozen guard reads the freeze manifest or `models/weights_manifest.txt`, translates the
     author's two folder prefixes to this machine's folders. Every checksum is still the frozen one and
     is still checked. FREEZE.md, the approval line and the manifest's own checksum are checked as before.
It then calls the frozen program with the arguments given. It weakens no check: a weight file, corpus
file, question file or code file that differs from the freeze is still refused.

Use, from the working layout made by `sh portable/restore_layout.sh /path/to/work`:

    cd /path/to/work
    IR010_BIOMED_DIR=/where/the/biomedical/gguf/files/are \
      python /path/to/pack/portable/score_portable.py --guard-only
    ... python /path/to/pack/portable/score_portable.py --variant BM25 --index TA --set final \
          --queries questions/frozen_candidate.jsonl --out my_run

`--guard-only` runs the frozen guard for all seven variants and reports, without scoring anything.
Set IR010_WORK to the working layout if it is not the current folder.

Status: the guard path was exercised once on the author's machine from a copied layout (see
REPRODUCTION_TEST.md). Scoring through this wrapper has not been run by anyone. A score run made this
way is a replication. Its outputs must go to a new folder and are not the run of record.
"""
import os
import sys
from pathlib import Path

AUTHOR_ROOT = "/Users/pankajupadhyay/Research/ir010-retrieval-tier1"
AUTHOR_BIOMED = "/Users/pankajupadhyay/Research/embeddinggemma-biomed-eval/models"

WORK = Path(os.environ.get("IR010_WORK", os.getcwd())).resolve()
BIOMED = Path(os.environ.get("IR010_BIOMED_DIR", str(WORK / "models" / "embeddinggemma-biomed-gguf"))).resolve()
sys.path.insert(0, str(WORK / "src" / "retrieval"))
sys.path.insert(0, str(WORK / "src"))

import score_run as S  # noqa: E402  the frozen file, imported unchanged

if Path(S.__file__).resolve().parent != (WORK / "src" / "retrieval").resolve():
    sys.exit("score_run was not loaded from %s" % (WORK / "src" / "retrieval"))


def translate(path):
    """Map a path on the author's machine to this machine. Other paths are returned as they are."""
    p = str(path)
    if p.startswith(AUTHOR_BIOMED):
        return str(BIOMED) + p[len(AUTHOR_BIOMED):]
    if p.startswith(AUTHOR_ROOT):
        return str(WORK) + p[len(AUTHOR_ROOT):]
    return p


# 1. the biomedical folder
S.BIO_DIR = BIOMED
for name in ("BIO-Q8", "BIO-BF16"):
    S.VARIANTS[name]["path"] = BIOMED / Path(S.VARIANTS[name]["path"]).name

# 2. path translation inside the two frozen readers. The checksums are untouched.
_frozen_parse = S.parse_freeze_manifest
_frozen_read = S.read_manifest


def parse_freeze_manifest(mpath, root):
    import json
    listed = {}
    man = json.loads(Path(mpath).read_text(encoding="utf-8"))
    for section in ("files", "weights"):
        for p, digest in (man.get(section) or {}).items():
            q = Path(translate(p))
            listed[str((q if q.is_absolute() else Path(root) / q).resolve())] = str(digest).lower()
    return listed


def read_manifest(path):
    out = {}
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2 or len(parts[0]) != 64:
            continue
        p = parts[-1]
        if p.startswith("../embeddinggemma-biomed-eval/models/"):      # the frozen list's relative form
            q = BIOMED / Path(p).name
        else:
            q = Path(p) if Path(p).is_absolute() else S.ROOT / p
        out[str(q.resolve())] = parts[0].lower()
    return out


S.parse_freeze_manifest = parse_freeze_manifest
S.read_manifest = read_manifest


def guard_only():
    q = S.ROOT / "questions" / "frozen_candidate.jsonl"
    ok = True
    for variant, spec in S.VARIANTS.items():
        inputs = [S.CORPUS_PATH, S.TARGETS_PATH, S.ROOT / "models" / "weights_manifest.txt",
                  Path(S.__file__).resolve(), S.ROOT / "src" / "retrieval" / "bm25.py"]
        if spec["kind"] == "gguf":
            inputs.append(spec["path"])
        try:
            got = S.check_freeze(S.FREEZE_ROOT, q, inputs)
            print("%-9s guard accepts: %d files verified against the freeze manifest %s"
                  % (variant, len(got["files_verified"]), got["manifest_sha256"][:12]))
        except S.GuardError as e:
            ok = False
            print("%-9s guard refuses: %s" % (variant, e))
        except FileNotFoundError as e:
            ok = False
            print("%-9s a file is missing: %s" % (variant, e))
    return 0 if ok else 2


if __name__ == "__main__":
    print("portable wrapper: work folder %s; biomedical folder %s" % (WORK, BIOMED), file=sys.stderr)
    if "--guard-only" in sys.argv[1:]:
        sys.exit(guard_only())
    sys.exit(S.main())
