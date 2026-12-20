"""Scoring pipeline for the run of record (protocol sections 6, 6.1, 6.2, 6.3; specification sections 2, 9, 15).

    python src/retrieval/score_run.py --variant BM25 --index TA --set calibration \
        --queries calibration/v2/questions_draft.jsonl --out analysis/calibration_inputs
    python src/retrieval/score_run.py --variant GEN-Q8 --index TA --docs-only      # document vectors only
    python src/retrieval/score_run.py --variant E5 --index TA --time-docs 50       # timing, nothing stored
    python src/retrieval/score_run.py --variant BIO-Q8 --index TA --set final \
        --queries <frozen question file> --out run_of_record                     # only after the freeze

Guards (protocol sections 11 and 14):
  * --set final is refused unless FREEZE.md exists in the repository root, has a line starting with
    "FOUNDER APPROVAL:" followed by text, names the freeze manifest in a line "Manifest file: <path>"
    (the form src/freeze.py writes), records that manifest's own SHA-256 in a line "Manifest SHA-256: <hex>",
    and the SHA-256 of the question file, the corpus, the target lists, this scoring code,
    models/weights_manifest.txt and the Gemma weight file matches the manifest. The question file is not
    opened before the checks on FREEZE.md pass.
  * --set calibration accepts only calibration questions (qid C..., set "calibration", calibration
    targets), refuses any path inside questions/ or review/, and accepts only the variant BM25.
    Neither Gemma file may be run on calibration questions (protocol section 11); E5 and BGE are held
    back as well until the freeze.
  * --docs-only and --time-docs read documents only. No question is read.

Processor only. Gemma files: llama-cpp-python, n_gpu_layers=0, embedding mode, one text per call.
E5 and BGE: sentence-transformers on device cpu, one text per call.
"""
import argparse
import gzip
import hashlib
import io
import json
import os
import platform
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from retrieval.bm25 import BM25  # noqa: E402

N_DOCS = 8952
INDEXES = ("TA", "A")
LANGS = (("HINGLISH", "hinglish"), ("HI-ROM", "hi_rom"), ("HI-DEV", "hi_dev"), ("EN", "en"))   # spec section 15 order
BIO_DIR = Path("/Users/pankajupadhyay/Research/embeddinggemma-biomed-eval/models")           # used in place, never copied
GEN_DIR = ROOT / "models" / "embeddinggemma-2-gguf"
HF_HOME = ROOT / "models" / "hf-cache"
CACHE_DIR = ROOT / "models" / "cache"
CORPUS_PATH = ROOT / "data" / "corpus.jsonl"
TARGETS_PATH = ROOT / "data" / "targets.json"
FREEZE_ROOT = ROOT          # where FREEZE.md is looked for. The tests point these five names at toy files.
GEMMA_QUERY_PREFIX = "task: search result | query: "
EXIT_GUARD = 3
EXIT_FAULT = 2

VARIANTS = {
    "BM25": {"kind": "bm25"},
    "E5": {"kind": "st", "repo": "intfloat/multilingual-e5-base",
           "revision": "d128750597153bb5987e10b1c3493a34e5a4502a", "weights": "model.safetensors",
           "dim": 768, "limit": 512},
    "BGE": {"kind": "st", "repo": "BAAI/bge-m3",
            "revision": "5617a9f61b028005a4858fdac845db406aefb181", "weights": "pytorch_model.bin",
            "dim": 1024, "limit": 2048},
    "GEN-Q8": {"kind": "gguf", "path": GEN_DIR / "embeddinggemma-2-Q8_0.gguf", "dim": 768, "limit": 2048},
    "GEN-BF16": {"kind": "gguf", "path": GEN_DIR / "embeddinggemma-2-BF16.gguf", "dim": 768, "limit": 2048},
    "BIO-Q8": {"kind": "gguf", "path": BIO_DIR / "embeddinggemma-biomed-Q8_0.gguf", "dim": 768, "limit": 2048},
    "BIO-BF16": {"kind": "gguf", "path": BIO_DIR / "embeddinggemma-biomed-BF16.gguf", "dim": 768, "limit": 2048},
}
DENSE = tuple(v for v in VARIANTS if v != "BM25")
DEFAULT_THREADS = 10    # fixed and recorded, so that a rerun on this machine uses the same setting


class GuardError(Exception):
    """The run is not allowed. Nothing was scored."""


class Fault(Exception):
    """A fault of specification section 9. The output of this variant and index is void."""


# ---------------------------------------------------------------- text formats (protocol section 6 table and 6.1)

def nfc(s):
    return unicodedata.normalize("NFC", s)


def query_text(variant, question):
    """The text given to the system for one query. The question is NFC-normalised first, for every system."""
    q = nfc(question)
    if variant == "E5":
        return "query: " + q
    if variant.startswith(("GEN-", "BIO-")):
        return GEMMA_QUERY_PREFIX + q
    if variant in ("BM25", "BGE"):
        return q
    raise ValueError(variant)


def doc_text(variant, index, title, abstract):
    """The text indexed for one document. index TA = title plus abstract, A = abstract only."""
    if index not in INDEXES:
        raise ValueError(index)
    if variant == "BM25":
        # specification section 2: BM25 text is put in NFC form before tokenising
        return nfc(title + " " + abstract) if index == "TA" else nfc(abstract)
    if variant == "E5":
        return "passage: " + title + ". " + abstract if index == "TA" else "passage: " + abstract
    if variant == "BGE":
        return title + ". " + abstract if index == "TA" else abstract
    if variant.startswith(("GEN-", "BIO-")):
        return "title: " + (title if index == "TA" else "none") + " | text: " + abstract
    raise ValueError(variant)


# ---------------------------------------------------------------- small helpers

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fmt_bm25(x):
    return "%.9f" % x


def fmt_dense(x):
    return "%.6f" % x


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def load_corpus(path=None):
    path = path or CORPUS_PATH
    docs = [json.loads(l) for l in open(path, encoding="utf-8")]
    return docs


def read_manifest(path):
    """Lines '<sha256>  <bytes, optional>  <path>'. Returns {resolved path: sha256}. Paths are relative to the root
    of the repository that holds the manifest unless absolute."""
    out = {}
    base = ROOT
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2 or len(parts[0]) != 64:
            continue
        p = Path(parts[-1])
        out[str((p if p.is_absolute() else base / p).resolve())] = parts[0].lower()
    return out


def environment():
    def ver(name):
        try:
            from importlib import metadata
            return metadata.version(name)
        except Exception:
            return None

    def sysctl(key):
        try:
            return subprocess.run(["sysctl", "-n", key], capture_output=True, text=True).stdout.strip() or None
        except Exception:
            return None
    return {
        "python": sys.version.split()[0],
        "unicodedata_version": unicodedata.unidata_version,
        "packages": {n: ver(n) for n in ("numpy", "torch", "sentence-transformers", "transformers", "tokenizers",
                                          "huggingface-hub", "safetensors", "llama_cpp_python")},
        "machine": {"platform": platform.platform(), "machine": platform.machine(),
                    "processor": sysctl("machdep.cpu.brand_string"), "logical_cpus": sysctl("hw.ncpu"),
                    "performance_cores": sysctl("hw.perflevel0.physicalcpu"),
                    "memory_bytes": sysctl("hw.memsize"), "os_version": sysctl("kern.osproductversion"),
                    "node": platform.node()},
    }


# ---------------------------------------------------------------- guards

MANIFEST_LABELS = ("Manifest file:", "MANIFEST:")


def parse_freeze_manifest(mpath, root):
    """{resolved path: sha256}. Accepts the JSON written by src/freeze.py ("files" relative to the repository
    root, "weights" with absolute paths) or plain lines '<sha256>  <path>'."""
    text = Path(mpath).read_text(encoding="utf-8")
    listed = {}

    def add(p, digest):
        p = Path(p)
        listed[str((p if p.is_absolute() else Path(root) / p).resolve())] = str(digest).lower()
    try:
        man = json.loads(text)
    except ValueError:
        man = None
    if isinstance(man, dict):
        for section in ("files", "weights"):
            for p, digest in (man.get(section) or {}).items():
                add(p, digest)
    else:
        for line in text.splitlines():
            parts = line.strip().split()
            if len(parts) >= 2 and len(parts[0]) == 64 and not line.startswith("#"):
                add(parts[-1], parts[0])
    return listed


def check_freeze(root, question_path, other_files=()):
    """Raise GuardError unless the freeze is recorded and every listed file matches the freeze manifest.
    FREEZE.md is examined before the question file is opened. Returns a dict for the run log."""
    root = Path(root)
    freeze = root / "FREEZE.md"
    if not freeze.is_file():
        raise GuardError("REFUSED: FREEZE.md does not exist in %s. No system may be run on final or reserve "
                         "questions before the freeze (protocol section 14)." % root)
    lines = freeze.read_text(encoding="utf-8").splitlines()
    approval = [l for l in lines if l.startswith("FOUNDER APPROVAL:") and l[len("FOUNDER APPROVAL:"):].strip()]
    if not approval:
        raise GuardError("REFUSED: FREEZE.md has no line starting with 'FOUNDER APPROVAL:' followed by the "
                         "founder's written approval (protocol section 14, step 10).")
    named = [l[len(lab):].strip() for l in lines for lab in MANIFEST_LABELS if l.startswith(lab) and l[len(lab):].strip()]
    if len(named) != 1:
        raise GuardError("REFUSED: FREEZE.md must name the freeze manifest in exactly one line "
                         "'Manifest file: <path>'.")
    mpath = Path(named[0])
    mpath = mpath if mpath.is_absolute() else root / mpath
    if not mpath.is_file():
        raise GuardError("REFUSED: the freeze manifest named in FREEZE.md does not exist: %s" % mpath)
    recorded = [l[len("Manifest SHA-256:"):].strip().lower() for l in lines if l.startswith("Manifest SHA-256:")]
    msha = sha256_file(mpath)
    if len(recorded) != 1 or recorded[0] != msha:
        raise GuardError("REFUSED: FREEZE.md must record the manifest's checksum in one line 'Manifest SHA-256: "
                         "<hex>' and it must equal the SHA-256 of %s (%s). The manifest changed after FREEZE.md "
                         "was written, or the line is missing." % (mpath, msha))
    listed = parse_freeze_manifest(mpath, root)
    checked = {}
    for label, p in [("question file", question_path)] + [("input", f) for f in other_files]:
        key = str(Path(p).resolve())
        if key not in listed:
            raise GuardError("REFUSED: %s is not listed in the freeze manifest %s: %s" % (label, mpath, p))
        got = sha256_file(key)
        if got != listed[key]:
            raise GuardError("REFUSED (fault 6, checksum mismatch): %s %s has SHA-256 %s but the freeze manifest "
                             "says %s." % (label, p, got, listed[key]))
        checked[key] = got
    return {"freeze_file": str(freeze), "freeze_sha256": sha256_file(freeze), "manifest": str(mpath),
            "manifest_sha256": msha, "approval_line": approval[0], "files_verified": checked}


def check_calibration_request(variant, question_path, root=ROOT):
    root = Path(root)
    p = Path(question_path).resolve()
    for forbidden in ("questions", "review"):
        try:
            p.relative_to((root / forbidden).resolve())
        except ValueError:
            continue
        raise GuardError("REFUSED: %s is inside %s/. Final and reserve questions are not read with "
                         "--set calibration." % (question_path, forbidden))
    low = p.name.lower()
    if "final" in low or "reserve" in low:
        raise GuardError("REFUSED: the file name %s looks like a final or reserve question file." % p.name)
    if variant != "BM25":
        raise GuardError("REFUSED: variant %s is not run on calibration questions. Neither Gemma file may be run "
                         "on them (protocol section 11), and E5 and BGE are held back until the freeze. "
                         "Only BM25 is allowed with --set calibration." % variant)


def load_queries(path, qset, targets):
    """Return [(qid, target_id, {language code: NFC question})] in sampling order.
    targets: the parsed data/targets.json. Call only after the guard for the set has passed."""
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    if qset == "calibration":
        allowed = {t["qid"]: t for t in targets["calibration"]}
        latest = {}
        for r in rows:
            if not (str(r.get("qid", "")).startswith("C") and r.get("set") == "calibration" and r["qid"] in allowed):
                raise GuardError("REFUSED: %s holds a question that is not a calibration question (qid %r). "
                                 "Nothing was scored." % (path, r.get("qid")))
            latest[r["qid"]] = r            # a redraft replaces the earlier draft of the same qid (as src/calibrate.py)
        rows = [r for r in latest.values() if r.get("ok", True)]
        order = {q: (0, t["order"]) for q, t in allowed.items()}
    elif qset == "final":
        # The frozen file (questions/frozen_candidate.jsonl, written by src/merge_review_edits.py) is already in
        # sampling order, a reserve standing in the place of the question it replaces. That order is kept and checked.
        allowed = {t["qid"]: t for t in targets["final"]}
        allowed.update({t["qid"]: t for t in targets["reserve"]})
        final_order = {t["qid"]: t["order"] for t in targets["final"]}
        seen, slots = set(), []
        for r in rows:
            if r["qid"] not in allowed or r["qid"] in seen:
                raise GuardError("REFUSED: unknown or repeated qid %r in %s." % (r["qid"], path))
            seen.add(r["qid"])
            slot = r["qid"] if r["qid"] in final_order else r.get("replaces")
            if slot not in final_order:
                raise GuardError("REFUSED: reserve %s does not say which final question it replaces." % r["qid"])
            slots.append(final_order[slot])
        if slots != sorted(slots) or len(set(slots)) != len(slots):
            raise GuardError("REFUSED: %s is not in sampling order." % path)
        order = {r["qid"]: (0, i) for i, r in enumerate(rows)}
    else:
        raise ValueError(qset)
    out = []
    for r in sorted(rows, key=lambda r: order[r["qid"]]):
        if r["target_id"] != allowed[r["qid"]]["target_id"]:
            raise GuardError("REFUSED: target of %s differs from data/targets.json." % r["qid"])
        q = r["question"]
        out.append((r["qid"], r["target_id"], {code: nfc(q[key]) for code, key in LANGS}))
    return out


# ---------------------------------------------------------------- encoders (processor only)

class STEncoder:
    """sentence-transformers on the processor, one text per call, the model's own tokeniser and pooling.
    The model's Normalize module is skipped so that the vector length before normalisation can be checked;
    normalisation is done in numpy float32 (specification section 2)."""

    def __init__(self, variant, threads=DEFAULT_THREADS):
        spec = VARIANTS[variant]
        os.environ["HF_HOME"] = str(HF_HOME)
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
        os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
        os.environ["TOKENIZERS_PARALLELISM"] = "false"
        import torch
        from sentence_transformers import SentenceTransformer
        from sentence_transformers.models import Normalize
        torch.set_num_threads(threads)
        self.torch = torch
        self.variant, self.limit, self.dim = variant, spec["limit"], spec["dim"]
        self.snapshot = (HF_HOME / "hub" / ("models--" + spec["repo"].replace("/", "--")) / "snapshots"
                         / spec["revision"])
        self.model = SentenceTransformer(spec["repo"], revision=spec["revision"], device="cpu",
                                         cache_folder=str(HF_HOME / "hub"), local_files_only=True, token=False)
        self.model.eval()
        self.model.max_seq_length = self.limit
        self.modules = [m for m in self.model if not isinstance(m, Normalize)]
        tok = self.model.tokenizer
        if tok.truncation_side != "right":
            raise Fault("tokeniser of %s does not truncate at the right-hand end" % variant)
        self.settings = {"library": "sentence-transformers", "device": "cpu", "dtype": "float32",
                         "torch_threads": threads, "texts_per_call": 1, "max_seq_length": self.limit,
                         "truncation_side": tok.truncation_side,
                         "modules": [type(m).__name__ for m in self.model],
                         "modules_applied": [type(m).__name__ for m in self.modules],
                         "pooling": self.model[1].get_pooling_mode_str() if len(self.model) > 1 else None,
                         "repo": spec["repo"], "revision": spec["revision"]}

    def model_files(self):
        return sorted(p for p in self.snapshot.rglob("*") if p.is_file())

    def count_tokens(self, text):
        """Tokens of the whole input, prefix and special tokens included, before any cut.
        The text is stripped of outer white space first, as sentence-transformers does before encoding."""
        return len(self.model.tokenizer(text.strip(), add_special_tokens=True, truncation=False)["input_ids"])

    def encode(self, text):
        """Return (vector before normalisation as float32, token count before truncation)."""
        n = self.count_tokens(text)
        feats = self.model.tokenize([text])
        if feats["input_ids"].shape[1] != min(n, self.limit):
            raise Fault("token count disagreement for %s" % self.variant)
        with self.torch.no_grad():
            for m in self.modules:
                feats = m(feats)
        v = feats["sentence_embedding"][0].to(self.torch.float32).cpu().numpy()
        return v, n


class GemmaEncoder:
    """llama-cpp-python, no GPU layers, embedding mode, one text per call, pooling as set in the file."""

    def __init__(self, variant, threads=DEFAULT_THREADS):
        spec = VARIANTS[variant]
        import llama_cpp
        self.variant, self.limit, self.dim, self.path = variant, spec["limit"], spec["dim"], Path(spec["path"])
        self.llm = llama_cpp.Llama(model_path=str(self.path), embedding=True, n_gpu_layers=0, offload_kqv=False,
                                   op_offload=False, n_ctx=self.limit, n_batch=self.limit, n_ubatch=self.limit,
                                   n_threads=threads, n_threads_batch=threads, seed=0, verbose=False)
        pooling = int(self.llm.pooling_type())
        if pooling != int(llama_cpp.LLAMA_POOLING_TYPE_MEAN):
            raise Fault("pooling type of %s is %d, not mean (1)" % (variant, pooling))
        self.cpp = llama_cpp
        # The file has an inner width (embedding_length, 512) and an output width (embedding_length_out, 768).
        # Llama.embed() of llama-cpp-python 0.3.38 reads only the inner width, that is the first 512 of the 768
        # output values. The protocol requires the full 768, so the vector is read here with the output width.
        self.n_inner = int(llama_cpp.llama_model_n_embd(self.llm._model.model))
        self.n_out = int(llama_cpp.llama_model_n_embd_out(self.llm._model.model))
        if self.n_out != self.dim:
            raise Fault("output length of %s is %d, not %d" % (variant, self.n_out, self.dim))
        meta = self.llm.metadata or {}
        self.settings = {"library": "llama-cpp-python", "n_gpu_layers": 0, "offload_kqv": False, "op_offload": False,
                         "embedding": True, "n_ctx": self.limit, "n_batch": self.limit, "n_ubatch": self.limit,
                         "n_threads": threads, "texts_per_call": 1, "pooling_type_from_file": pooling,
                         "inner_width": self.n_inner, "output_width_read": self.n_out,
                         "read_with": "llama_get_embeddings_seq, llama_model_n_embd_out values (not Llama.embed)",
                         "tokenise": "Llama.tokenize(add_bos=True, special=False), as Llama.embed does",
                         "gguf_metadata": {k: meta[k] for k in sorted(meta)
                                           if not k.startswith("tokenizer.") or k == "tokenizer.ggml.model"}}

    def model_files(self):
        return [self.path]

    def count_tokens(self, text):
        return len(self.llm.tokenize(text.encode("utf-8")))

    def encode(self, text):
        """One text, one decode call. Same steps as Llama.embed for a single input, but all output values are read."""
        import numpy as np
        llm = self.llm
        tokens = llm.tokenize(text.encode("utf-8"))
        n = len(tokens)
        tokens = tokens[:self.limit]                 # right truncation, counted by the caller
        llm._batch.reset()
        llm._batch.add_sequence(tokens, 0, True)
        llm._ctx.kv_cache_clear()
        llm._ctx.decode(llm._batch)
        llm._batch.reset()
        ptr = self.cpp.llama_get_embeddings_seq(llm._ctx.ctx, 0)
        if not ptr:
            raise Fault("fault 3: no vector returned by %s" % self.variant)
        v = np.asarray(ptr[:self.n_out], dtype=np.float32)
        llm._ctx.kv_cache_clear()
        llm.reset()
        return v, n


def make_encoder(variant, threads=DEFAULT_THREADS):
    kind = VARIANTS[variant]["kind"]
    if kind == "st":
        return STEncoder(variant, threads)
    if kind == "gguf":
        return GemmaEncoder(variant, threads)
    raise ValueError(variant)


def verify_weights(files, manifest_path=None):
    """Checksum every model file. The main weight files must be listed in models/weights_manifest.txt and match."""
    listed = read_manifest(manifest_path or ROOT / "models" / "weights_manifest.txt")
    out = []
    for p in files:
        key = str(Path(p).resolve())
        digest = sha256_file(key)
        entry = {"path": str(p), "resolved": key, "bytes": os.path.getsize(key), "sha256": digest,
                 "in_weights_manifest": key in listed}
        if key in listed and listed[key] != digest:
            raise Fault("checksum of %s does not match models/weights_manifest.txt" % p)
        out.append(entry)
    big = max(out, key=lambda e: e["bytes"])
    if not big["in_weights_manifest"]:
        raise Fault("weight file %s is not listed in models/weights_manifest.txt" % big["path"])
    return out


def unit(v):
    """L2-normalise in 32-bit floating point. Returns (unit vector, length before normalisation)."""
    import numpy as np
    v = np.asarray(v, dtype=np.float32)
    length = np.sqrt(np.dot(v, v))        # float32 in, float32 out
    if not np.isfinite(v).all() or not np.isfinite(length):
        raise Fault("fault 1: a vector that is not finite")
    if length == 0:
        raise Fault("fault 2: a vector of zero length before normalisation")
    return (v / length).astype(np.float32), float(length)


def encode_many(enc, texts, progress=None):
    """Encode texts one at a time. Returns (matrix of unit vectors float32, lengths, token counts)."""
    import numpy as np
    M = np.zeros((len(texts), enc.dim), dtype=np.float32)
    lengths, ntok = [], []
    t0 = time.time()
    for i, t in enumerate(texts):
        v, n = enc.encode(t)
        if v.shape != (enc.dim,):
            raise Fault("vector of wrong shape %r" % (v.shape,))
        M[i], length = unit(v)
        lengths.append(length)
        ntok.append(n)
        if progress and (i + 1) % progress == 0:
            el = time.time() - t0
            print("  %d / %d texts, %.0f s, about %.0f s left" % (i + 1, len(texts), el, el / (i + 1) * (len(texts) - i - 1)),
                  file=sys.stderr, flush=True)
    return M, lengths, ntok


def dense_scores(Q, M):
    """Dot products in 32-bit floating point with numpy, converted to 64-bit. Rows: queries. Columns: documents."""
    import numpy as np
    assert Q.dtype == np.float32 and M.dtype == np.float32
    with np.errstate(all="ignore"):     # Accelerate raises spurious floating-point flags; finiteness is checked below
        S = Q @ M.T
    assert S.dtype == np.float32
    return S.astype(np.float64)


# ---------------------------------------------------------------- document vectors and their cache

def cache_paths(variant, index, corpus_sha):
    stem = "docvec__%s__%s__%s" % (variant, index, corpus_sha[:16])
    return CACHE_DIR / (stem + ".npy"), CACHE_DIR / (stem + ".json")


def cache_key(variant, index, corpus_sha, enc, weights, env):
    return {"variant": variant, "index": index, "corpus_sha256": corpus_sha, "n_docs": N_DOCS,
            "encoder_settings": enc.settings,
            "weights": [{"resolved": w["resolved"], "sha256": w["sha256"]} for w in weights],
            "packages": env["packages"], "python": env["python"], "machine": env["machine"],
            "doc_format_example": doc_text(variant, index, "<title>", "<abstract>")}


def document_vectors(variant, index, docs, corpus_sha, enc, weights, env, use_cache=True, progress=500):
    """Return (M, info). Loads the cache when its key matches exactly, otherwise encodes all documents and stores."""
    import numpy as np
    npy, meta_path = cache_paths(variant, index, corpus_sha)
    key = cache_key(variant, index, corpus_sha, enc, weights, env)
    if use_cache and npy.exists() and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta["key"] == json.loads(json.dumps(key)) and meta["npy_sha256"] == sha256_file(npy):
            M = np.load(npy)
            if M.shape == (len(docs), enc.dim) and M.dtype == np.float32:
                info = dict(meta)
                info["from_cache"] = True
                return M, info
        print("  document cache %s does not match this run; encoding again" % npy.name, file=sys.stderr)
    t0 = time.time()
    texts = [doc_text(variant, index, d["title"], d["text"]) for d in docs]
    M, lengths, ntok = encode_many(enc, texts, progress)
    seconds = time.time() - t0
    info = {"key": key, "built_utc": now(), "seconds": round(seconds, 1), "token_counts": ntok,
            "lengths_before_normalisation": {"min": min(lengths), "max": max(lengths)},
            "code_sha256": sha256_file(__file__), "from_cache": False}
    if use_cache:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        np.save(npy, M)
        info["npy_sha256"] = sha256_file(npy)
        meta_path.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    return M, info


# ---------------------------------------------------------------- output files (specification section 15)

def write_corpus_ids(out_dir, ids):
    p = Path(out_dir) / "corpus_ids.txt"
    text = "".join(i + "\n" for i in ids)
    if p.exists() and p.read_text(encoding="utf-8") != text:
        raise Fault("corpus_ids.txt in %s differs from the corpus order" % out_dir)
    p.write_bytes((text).encode("utf-8"))
    return p


def write_questions_tsv(out_dir, queries, docs_by_id):
    p = Path(out_dir) / "questions.tsv"
    lines = ["qid\tarea_number\ttarget_id\n"]
    for qid, target, _ in queries:
        lines.append("%s\t%s\t%s\n" % (qid, docs_by_id[target]["subfield_id"], target))
    p.write_bytes(("".join(lines)).encode("utf-8"))
    return p


def write_score_file(path, rows):
    """rows: list of (qid, language code, list of written scores). gzip with no file name and no time stamp,
    so the same scores always give the same bytes. Written to a temporary name and renamed when complete."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".partial")
    with open(tmp, "wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=6) as gz:
            with io.TextIOWrapper(gz, encoding="utf-8", newline="\n") as f:
                for qid, lang, scores in rows:
                    f.write(qid + "\t" + lang + "\t" + "\t".join(scores) + "\n")
    os.replace(tmp, path)
    return path


def read_score_file(path):
    with gzip.open(path, "rt", encoding="utf-8", newline="\n") as f:
        return [line.rstrip("\n").split("\t") for line in f]


def check_score_file(path, n_queries, n_docs=None):
    """Faults 1, 3 and 5 on the file as written. Returns the counts for the run log."""
    import math
    n_docs = N_DOCS if n_docs is None else n_docs
    rows = read_score_file(path)
    if len(rows) != n_queries:
        raise Fault("fault 5: %d lines, expected %d" % (len(rows), n_queries))
    cells = neg_zero = 0
    for r in rows:
        if len(r) != n_docs + 2:
            raise Fault("fault 5: a line with %d scores, expected %d" % (len(r) - 2, n_docs))
        for s in r[2:]:
            if not s or not math.isfinite(float(s)):
                raise Fault("fault 1 or 3: a score that is missing or not finite")
            if s.startswith("-0.") and float(s) == 0.0:
                neg_zero += 1
        cells += n_docs
    return {"lines": len(rows), "scores": cells, "expected_scores": n_queries * n_docs,
            "scores_written_as_negative_zero": neg_zero}


# ---------------------------------------------------------------- BM25

def bm25_written_scores(doc_texts, query_texts):
    """Written BM25 scores ('%.9f') of every query against every document."""
    bm = BM25()
    bm.index(doc_texts)
    return [[fmt_bm25(s) for s in bm.score_all(q)] for q in query_texts], bm


# ---------------------------------------------------------------- timing (documents only)

def time_docs(variant, index, n, threads):
    docs = load_corpus()
    step = len(docs) // n
    sample = [docs[i * step] for i in range(n)]
    t0 = time.time()
    enc = make_encoder(variant, threads)
    load = time.time() - t0
    texts = [doc_text(variant, index, d["title"], d["text"]) for d in sample]
    enc.encode(texts[0])                       # warm-up, not timed
    t0 = time.time()
    _, _, ntok = encode_many(enc, texts)
    sec = time.time() - t0
    return {"variant": variant, "index": index, "threads": threads, "documents_timed": n, "model_load_s": round(load, 2),
            "seconds": round(sec, 2), "seconds_per_document": round(sec / n, 4), "mean_tokens": sum(ntok) / n,
            "max_tokens": max(ntok), "projected_seconds_8952_documents": round(sec / n * 8952)}


# ---------------------------------------------------------------- the run

def run(args):
    variant, index = args.variant, args.index
    out_dir = Path(args.out) if args.out else None
    log = {"variant": variant, "index": index, "set": args.set, "docs_only": bool(args.docs_only),
           "started_utc": now(), "status": "running", "command": sys.argv, "faults": [], "timings_s": {}}
    T = log["timings_s"]

    # guards first: nothing is opened before they pass
    freeze = None
    qpath = None
    if not args.docs_only:
        if not args.queries or not out_dir:
            raise GuardError("--queries and --out are needed unless --docs-only is given.")
        qpath = Path(args.queries) if Path(args.queries).is_absolute() else ROOT / args.queries
        if args.set == "final":
            spec = VARIANTS[variant]
            code = [Path(__file__).resolve(), ROOT / "src" / "retrieval" / "bm25.py"]
            inputs = [CORPUS_PATH, TARGETS_PATH,
                      ROOT / "models" / "weights_manifest.txt"] + code
            if spec["kind"] == "gguf":
                inputs.append(spec["path"])
            # E5 and BGE files are checked against models/weights_manifest.txt, which is itself in the freeze manifest
            freeze = check_freeze(FREEZE_ROOT, qpath, inputs)
        elif args.set == "calibration":
            check_calibration_request(variant, qpath)
        else:
            raise GuardError("--set must be calibration or final.")
    log["freeze"] = freeze

    env = environment()
    log["software"] = {"python": env["python"], "unicodedata_version": env["unicodedata_version"],
                       "packages": env["packages"]}
    log["machine"] = env["machine"]
    corpus_path = CORPUS_PATH
    corpus_sha = sha256_file(corpus_path)
    docs = load_corpus(corpus_path)
    ids = [d["id"] for d in docs]
    if len(docs) != N_DOCS or len(set(ids)) != N_DOCS:
        raise Fault("the corpus does not have %d distinct documents" % N_DOCS)
    targets = json.loads(TARGETS_PATH.read_text(encoding="utf-8"))
    if targets["corpus_sha256"] != corpus_sha:
        raise Fault("fault 6: corpus checksum differs from data/targets.json")
    log["inputs"] = {"corpus": {"path": str(corpus_path), "sha256": corpus_sha, "documents": len(docs)},
                     "targets_sha256": sha256_file(TARGETS_PATH),
                     "code_sha256": {"score_run.py": sha256_file(__file__),
                                     "bm25.py": sha256_file(ROOT / "src" / "retrieval" / "bm25.py")}}

    queries = []
    if not args.docs_only:
        queries = load_queries(qpath, args.set, targets)
        log["inputs"]["queries"] = {"path": str(qpath), "sha256": sha256_file(qpath), "questions": len(queries),
                                    "query_lines": len(queries) * len(LANGS)}
        out_dir.mkdir(parents=True, exist_ok=True)
        score_path = out_dir / "scores" / ("%s__%s.tsv.gz" % (variant, index))
        log_path = out_dir / "logs" / ("%s__%s.runlog.json" % (variant, index))
        if score_path.exists() and args.set == "final":
            if not args.rerun_after_fault:
                raise GuardError("REFUSED: %s exists. The systems are run once (protocol section 15). A rerun is "
                                 "allowed only for a fault of specification section 9: give "
                                 "--rerun-after-fault \"<the fault and the repair>\"." % score_path)
            stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
            n = 0
            while True:             # never overwrite an earlier void output
                void = out_dir / "void" / ("%s__%s__%s%s" % (stamp, variant, index, "_%d" % n if n else ""))
                if not void.exists():
                    break
                n += 1
            void.mkdir(parents=True)
            for p in (score_path, log_path):
                if p.exists():
                    os.replace(p, void / p.name)
            log["rerun_after_fault"] = {"reason": args.rerun_after_fault, "void_output_kept_in": str(void)}
    else:
        log_path = CACHE_DIR / ("docvec__%s__%s__%s.buildlog.json" % (variant, index, corpus_sha[:16]))
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    def save_log():
        log_path.write_text(json.dumps(log, indent=1, ensure_ascii=False), encoding="utf-8")
    save_log()

    try:
        flat = [(qid, code, qs[code]) for qid, _t, qs in queries for code, _k in LANGS]
        target_pos = {d["id"]: i for i, d in enumerate(docs)}
        target_cols = sorted({target_pos[t] for _q, t, _ in queries})
        if variant == "BM25":
            if args.docs_only:
                raise GuardError("BM25 has no document vectors to build.")
            t0 = time.time()
            texts = [doc_text(variant, index, d["title"], d["text"]) for d in docs]
            written, bm = bm25_written_scores(texts, [query_text(variant, q) for _a, _b, q in flat])
            T["index_and_score"] = round(time.time() - t0, 2)
            from retrieval.bm25 import tokenize
            qtok = [len(tokenize(query_text(variant, q))) for _a, _b, q in flat]
            log["model"] = {"system": "BM25", "k1": bm.k1, "b": bm.b, "documents": bm.n, "average_length": bm.avg,
                            "distinct_terms": len(bm.postings), "total_tokens": sum(bm.lengths)}
            log["token_limits"] = {"limit": None, "note": "BM25 has no token limit; counts are BM25 tokens",
                                   "documents_over_limit": 0, "queries_over_limit": 0, "targets_over_limit": 0}
            log["vector_checks"] = None
        else:
            import numpy as np
            t0 = time.time()
            enc = make_encoder(variant, args.threads)
            T["model_load"] = round(time.time() - t0, 2)
            t0 = time.time()
            weights = verify_weights(enc.model_files())
            T["weights_checksum"] = round(time.time() - t0, 2)
            log["model"] = {"system": variant, "settings": enc.settings, "files": weights,
                            "query_format_example": query_text(variant, "<question>"),
                            "document_format_example": doc_text(variant, index, "<title>", "<abstract>")}
            save_log()
            t0 = time.time()
            M, info = document_vectors(variant, index, docs, corpus_sha, enc, weights, env,
                                       use_cache=not args.no_cache)
            T["documents"] = round(time.time() - t0, 2)
            dtok = info["token_counts"]
            norms = np.sqrt((M.astype(np.float64) ** 2).sum(axis=1))
            log["document_vectors"] = {k: info.get(k) for k in ("from_cache", "built_utc", "seconds", "npy_sha256",
                                                                  "code_sha256", "lengths_before_normalisation")}
            log["vector_checks"] = {
                "document_vectors": int(M.shape[0]), "dimension": int(M.shape[1]), "dtype": str(M.dtype),
                "documents_not_finite": int((~np.isfinite(M).all(axis=1)).sum()),
                "documents_zero_length": int((norms == 0).sum()),
                "document_unit_length_min": float(norms.min()), "document_unit_length_max": float(norms.max())}
            if M.shape != (N_DOCS, enc.dim):
                raise Fault("fault 3: %d document vectors, expected %d" % (M.shape[0], N_DOCS))
            if log["vector_checks"]["documents_not_finite"] or log["vector_checks"]["documents_zero_length"] \
                    or abs(norms - 1).max() > 1e-4:
                raise Fault("fault 1 or 2 in the document vectors")
            log["token_limits"] = {
                "limit": enc.limit, "counted": "the model's own tokeniser, prefix and special tokens included",
                "truncation": "right-hand end",
                "documents_over_limit": sum(1 for n in dtok if n > enc.limit),
                "document_tokens_max": max(dtok), "document_tokens_mean": sum(dtok) / len(dtok),
                "targets_over_limit": sum(1 for c in target_cols if dtok[c] > enc.limit),
                "targets_over_limit_ids": [ids[c] for c in target_cols if dtok[c] > enc.limit]}
            if args.docs_only:
                log["status"] = "document vectors ready"
                log["ended_utc"] = now()
                save_log()
                print(json.dumps({"variant": variant, "index": index, "document_vectors": int(M.shape[0]),
                                  "from_cache": info["from_cache"], "seconds": T["documents"],
                                  "documents_over_limit": log["token_limits"]["documents_over_limit"]}))
                return 0
            t0 = time.time()
            Q, qlen, qtok = encode_many(enc, [query_text(variant, q) for _a, _b, q in flat])
            T["queries"] = round(time.time() - t0, 2)
            log["vector_checks"].update({"query_vectors": int(Q.shape[0]),
                                         "query_length_before_normalisation_min": min(qlen),
                                         "query_length_before_normalisation_max": max(qlen)})
            t0 = time.time()
            S = dense_scores(Q, M)
            if not np.isfinite(S).all():
                raise Fault("fault 1: a score that is not finite")
            written = [[fmt_dense(x) for x in row] for row in S]
            T["score"] = round(time.time() - t0, 2)
        log["token_limits"]["queries_over_limit"] = sum(
            1 for n in qtok if log["token_limits"]["limit"] and n > log["token_limits"]["limit"])
        log["query_tokens"] = [{"qid": a, "language": b, "tokens": n} for (a, b, _q), n in zip(flat, qtok)]
        log["query_tokens_max"] = max(qtok)

        t0 = time.time()
        write_corpus_ids(out_dir, ids)
        qtsv = write_questions_tsv(out_dir, queries, {d["id"]: d for d in docs})
        beside = qpath.parent / "questions.tsv"
        if args.set == "final" and beside.exists() and beside.read_bytes() != qtsv.read_bytes():
            raise Fault("questions.tsv written from the question file differs from %s" % beside)
        write_score_file(score_path, [(a, b, w) for (a, b, _q), w in zip(flat, written)])
        T["write"] = round(time.time() - t0, 2)
        log["score_file_check"] = check_score_file(score_path, len(flat))
        log["output"] = {"score_file": str(score_path), "sha256": sha256_file(score_path),
                         "bytes": os.path.getsize(score_path), "format": "%.9f" if variant == "BM25" else "%.6f",
                         "corpus_ids_sha256": sha256_file(out_dir / "corpus_ids.txt"),
                         "questions_tsv_sha256": sha256_file(out_dir / "questions.tsv")}
        log["status"] = "clean"
        log["ended_utc"] = now()
        save_log()
        print(json.dumps({"variant": variant, "index": index, "set": args.set, "status": "clean",
                          "queries": len(flat), "score_file": str(score_path), "sha256": log["output"]["sha256"],
                          "timings_s": T}))
        return 0
    except Fault as e:
        log["status"] = "FAULT: output void"
        log["faults"].append(str(e))
        log["ended_utc"] = now()
        save_log()
        print("FAULT (specification section 9): %s. The output of %s %s is void." % (e, variant, index), file=sys.stderr)
        return EXIT_FAULT
    except BaseException as e:      # fault 4: a run that was interrupted or ended with an error
        log["status"] = "FAULT: run interrupted or ended with an error; output void"
        log["faults"].append("fault 4: %s: %s" % (type(e).__name__, e))
        log["ended_utc"] = now()
        save_log()
        raise


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--variant", required=True, choices=list(VARIANTS))
    ap.add_argument("--index", required=True, choices=INDEXES)
    ap.add_argument("--set", choices=("calibration", "final"))
    ap.add_argument("--queries", help="question file (JSON lines)")
    ap.add_argument("--out", help="output folder")
    ap.add_argument("--docs-only", action="store_true", help="build and store the document vectors; reads no question")
    ap.add_argument("--time-docs", type=int, metavar="N", help="time N corpus documents; stores nothing")
    ap.add_argument("--threads", type=int, default=DEFAULT_THREADS)
    ap.add_argument("--no-cache", action="store_true", help="do not read or write the document-vector cache")
    ap.add_argument("--rerun-after-fault", metavar="REASON")
    args = ap.parse_args(argv)
    try:
        if args.time_docs:
            print(json.dumps(time_docs(args.variant, args.index, args.time_docs, args.threads)))
            return 0
        if not args.docs_only and not args.set:
            raise GuardError("--set calibration|final is required.")
        return run(args)
    except GuardError as e:
        print(str(e), file=sys.stderr)
        return EXIT_GUARD


if __name__ == "__main__":
    sys.exit(main())
