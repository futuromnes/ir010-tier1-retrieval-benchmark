"""Freeze manifest for the Tier 1 study (protocol v1.0, section 14). Standard library only. No network.

    python src/freeze.py build     # checks preconditions, writes FREEZE_MANIFEST.json, lock file, FREEZE.md template
    python src/freeze.py verify    # recomputes every checksum in FREEZE_MANIFEST.json and reports any change

The manifest lists SHA-256 checksums only. The outside timestamp is a separate step run by hand:
    .venv/bin/ots stamp FREEZE_MANIFEST.json
That command hashes the file on this machine and sends only the hash to public calendar servers.

This script never writes the founder's approval. FREEZE.md is created without it. The run script refuses to
start until the founder's own approval line has been added.
"""
import glob
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIOMED = Path("/Users/pankajupadhyay/Research/embeddinggemma-biomed-eval/models")
REQUIRED = [
    "data/corpus.jsonl", "data/corpus_ids.txt", "data/targets.json",
    "questions/frozen_candidate.jsonl", "questions/questions.tsv", "questions/edit_log.jsonl",
    "questions/exclusions.csv", "review/merge_report.json", "analysis/near_neighbours.txt",
    # Added on 20 December 2026, before the first build: the audit trail of the founder's review.
    "questions/final_questions.jsonl", "questions/reserve_questions.jsonl", "review/review_sheet.csv",
    "review/review_audit_log.jsonl", "review/review_record_2026-12-20.md",
    "questions/mechanical_check_report_frozen_candidate.json",
    "analysis/agreement_report.md", "drafting/prompt_FROZEN.md", "drafting/frozen_check_parameters.json",
    "docs/03_protocol_tier1_v1.0.md", "docs/04_statistical_specification_v1.0.md",
    "docs/05_round1_review_consolidated.md", "docs/06_change_log_v1.0.md", "docs/07_founder_decisions.md",
    "docs/08_execution_checklist.md", "docs/01_licences_and_terms.md", "docs/02_corpus.md",
    "assignments/round1_protocol_critique/review_log.jsonl", "models/weights_manifest.txt", "requirements.lock",
]
PATTERNS = ["src/*.py", "src/retrieval/*.py", "analysis/py/*.py", "analysis/py/*.md", "analysis/js/*.mjs",
            "analysis/*.py", "assignments/round1_protocol_critique/replies/*"]
WEIGHTS = [ROOT / "models/embeddinggemma-2-gguf/embeddinggemma-2-Q8_0.gguf",
           ROOT / "models/embeddinggemma-2-gguf/embeddinggemma-2-BF16.gguf",
           BIOMED / "embeddinggemma-biomed-Q8_0.gguf", BIOMED / "embeddinggemma-biomed-BF16.gguf",
           ROOT / "models/hf-cache/hub/models--intfloat--multilingual-e5-base/snapshots/d128750597153bb5987e10b1c3493a34e5a4502a/model.safetensors",
           ROOT / "models/hf-cache/hub/models--BAAI--bge-m3/snapshots/5617a9f61b028005a4858fdac845db406aefb181/pytorch_model.bin"]


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def files():
    out = [ROOT / r for r in REQUIRED]
    for pat in PATTERNS:
        out += [Path(p) for p in sorted(glob.glob(str(ROOT / pat)))]
    return out


def build():
    lock = subprocess.run([str(ROOT / ".venv/bin/python"), "-m", "pip", "freeze"], capture_output=True, text=True).stdout
    (ROOT / "requirements.lock").write_text(lock)
    missing = [str(p.relative_to(ROOT)) for p in files() if not p.exists()] + [str(w) for w in WEIGHTS if not w.exists()]
    if missing:
        print("NOT FROZEN. Missing:\n  " + "\n  ".join(missing))
        sys.exit(1)
    rep = json.loads((ROOT / "review/merge_report.json").read_text())
    if not rep.get("ready_to_finalise"):
        print("NOT FROZEN. The question review is not complete (review/merge_report.json).")
        sys.exit(1)
    dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"], capture_output=True, text=True).stdout
    man = {"study": "IR-010 Tier 1", "files": {str(p.relative_to(ROOT)): sha(p) for p in files()},
           "weights": {str(w): sha(w) for w in WEIGHTS},
           "questions_kept": rep["kept"], "questions_per_area": rep["questions_per_area"]}
    (ROOT / "FREEZE_MANIFEST.json").write_text(json.dumps(man, indent=1, sort_keys=True) + "\n")
    digest = sha(ROOT / "FREEZE_MANIFEST.json")
    if not (ROOT / "FREEZE.md").exists():
        (ROOT / "FREEZE.md").write_text(
            "# Freeze record, IR-010 Tier 1\n\n"
            "Manifest file: FREEZE_MANIFEST.json\n\nManifest SHA-256: %s\n\n"
            "Git commit of the manifest: (filled in after the commit)\n\n"
            "Outside timestamp receipt: FREEZE_MANIFEST.json.ots (filled in after stamping)\n\n"
            "Publication decision, made by the founder on 18 December 2026 before any system was run: "
            "\"We commit to publishing the research regardless of whether the results are positive, negative or "
            "inconclusive, subject to licensing and research integrity requirements.\"\n\n"
            "Questions kept: %d\n\n"
            "Founder's approval: NOT YET GIVEN. Only the founder's own written approval, copied here word for word "
            "on a line that begins with the two words FOUNDER APPROVAL followed by a colon, allows the run to start.\n"
            % (digest, rep["kept"]))
    print("Manifest written. SHA-256: %s" % digest)
    if dirty.strip():
        print("Note: the git working tree has uncommitted changes. Commit, then build again so the manifest matches.")


def verify():
    man = json.loads((ROOT / "FREEZE_MANIFEST.json").read_text())
    bad = [k for k, v in man["files"].items() if not (ROOT / k).exists() or sha(ROOT / k) != v]
    bad += [k for k, v in man["weights"].items() if not Path(k).exists() or sha(k) != v]
    print("manifest SHA-256:", sha(ROOT / "FREEZE_MANIFEST.json"))
    if bad:
        print("CHANGED SINCE THE FREEZE:\n  " + "\n  ".join(bad))
        sys.exit(1)
    print("All %d files and %d weight files match." % (len(man["files"]), len(man["weights"])))


if __name__ == "__main__":
    {"build": build, "verify": verify}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: print(__doc__))()
