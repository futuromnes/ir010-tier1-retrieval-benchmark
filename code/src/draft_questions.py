"""Draft questions in four language versions with the Anthropic API. Keeps a cost ledger and a hard stop.

    python src/draft_questions.py --set calibration --prompt drafting/prompt_v1.md --out calibration/v1
    python src/draft_questions.py --set final --prompt drafting/prompt_FROZEN.md --out questions/final_raw
    python src/draft_questions.py --set final --prompt ... --out ... --only F012,F090 --tag redraft1

The API key is read in code from the founder's .env file and is never printed, logged or written.
No retrieval system is used in this script.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import anthropic

sys.path.insert(0, str(Path(__file__).resolve().parent))
from api_key import load_key  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "logs" / "api_ledger.jsonl"
MODEL = "claude-sonnet-5-5"
# Public list price read on 18 December 2026 at https://platform.claude.com/docs/en/about-claude/pricing
PRICE_IN, PRICE_OUT = 2.00, 10.00          # US dollars per million tokens. Thinking tokens bill as output.
HARD_STOP = 4.50                           # US dollars. The founder's cap is 5.00.
MAX_TOKENS = 1500
EFFORT = "low"

SCHEMA = {
    "type": "object",
    "properties": {
        "source_fact": {"type": "string"}, "answer": {"type": "string"},
        "en": {"type": "string"}, "hi_dev": {"type": "string"}, "hi_rom": {"type": "string"},
        "hinglish": {"type": "string"},
        "borrowed_words": {"type": "array", "items": {"type": "string"}},
        "unsuitable": {"type": "boolean"}, "unsuitable_reason": {"type": "string"},
    },
    "required": ["source_fact", "answer", "en", "hi_dev", "hi_rom", "hinglish", "borrowed_words",
                 "unsuitable", "unsuitable_reason"],
    "additionalProperties": False,
}


def spent():
    total = 0.0
    if LEDGER.exists():
        for line in open(LEDGER):
            row = json.loads(line)
            total += row.get("cost_usd", 0.0)
    return total


def log(row):
    with open(LEDGER, "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True, choices=["calibration", "final", "reserve"])
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default="")
    ap.add_argument("--tag", default="draft")
    ap.add_argument("--note", default="", help="extra line added to the user message on a redraft")
    args = ap.parse_args()

    prompt = (ROOT / args.prompt).read_text(encoding="utf-8")
    prompt_sha = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    docs = {}
    for line in open(ROOT / "data" / "corpus.jsonl", encoding="utf-8"):
        d = json.loads(line)
        docs[d["id"]] = d
    targets = json.loads((ROOT / "data" / "targets.json").read_text())[args.set]
    if args.only:
        keep = set(args.only.split(","))
        targets = [t for t in targets if t["qid"] in keep]
    outdir = ROOT / args.out
    outdir.mkdir(parents=True, exist_ok=True)
    outfile = outdir / ("questions_%s.jsonl" % args.tag)
    done = set()
    if outfile.exists():
        done = {json.loads(l)["qid"] for l in open(outfile, encoding="utf-8")}
    todo = [t for t in targets if t["qid"] not in done]

    # Worst case before the batch: every call uses the longest input and the full output allowance.
    longest = max((len(docs[t["target_id"]]["text"]) + len(docs[t["target_id"]]["title"]) for t in todo), default=0)
    in_tokens_bound = int((len(prompt) + longest) / 2.5) + 600   # generous: 2.5 characters per token, plus schema
    worst_call = (in_tokens_bound * PRICE_IN + MAX_TOKENS * PRICE_OUT) / 1e6
    worst_batch = worst_call * len(todo)
    already = spent()
    plan = {"type": "batch_plan", "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "set": args.set,
            "tag": args.tag, "prompt": args.prompt, "prompt_sha256": prompt_sha, "calls": len(todo), "model": MODEL,
            "price_in_per_mtok": PRICE_IN, "price_out_per_mtok": PRICE_OUT, "max_tokens": MAX_TOKENS,
            "input_tokens_bound_per_call": in_tokens_bound, "worst_case_batch_usd": round(worst_batch, 4),
            "spent_before_usd": round(already, 4), "hard_stop_usd": HARD_STOP, "cost_usd": 0.0}
    log(plan)
    print(json.dumps(plan))
    if already + worst_batch > HARD_STOP:
        print("REFUSED: spent so far plus the worst case of this batch would pass the hard stop.")
        sys.exit(2)

    client = anthropic.Anthropic(api_key=load_key(), max_retries=2, timeout=120.0)
    for t in todo:
        if spent() + worst_call > HARD_STOP:
            print("STOP: hard stop reached before", t["qid"])
            sys.exit(3)
        d = docs[t["target_id"]]
        user = "TITLE: %s\n\nABSTRACT: %s" % (d["title"], d["text"])
        if args.note:
            user += "\n\nNOTE: " + args.note
        try:
            resp = client.messages.create(
                model=MODEL, max_tokens=MAX_TOKENS, system=prompt,
                output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
                messages=[{"role": "user", "content": user}],
            )
        except anthropic.APIStatusError as e:
            log({"type": "call_error", "qid": t["qid"], "status": e.status_code, "message": str(e.message)[:300], "cost_usd": 0.0})
            print("API error", t["qid"], e.status_code, str(e.message)[:200])
            if e.status_code in (400, 401, 403, 404):
                sys.exit(4)
            continue
        u = resp.usage
        cost = (u.input_tokens * PRICE_IN + u.output_tokens * PRICE_OUT) / 1e6
        row = {"type": "call", "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "set": args.set,
               "tag": args.tag, "qid": t["qid"], "model": resp.model, "request_id": resp._request_id,
               "input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
               "cache_read_input_tokens": getattr(u, "cache_read_input_tokens", 0) or 0,
               "cache_creation_input_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0,
               "stop_reason": resp.stop_reason, "cost_usd": round(cost, 6)}
        row["cumulative_usd"] = round(spent() + cost, 6)
        log(row)
        text = next((b.text for b in resp.content if b.type == "text"), "")
        try:
            q = json.loads(text) if resp.stop_reason == "end_turn" else None
        except json.JSONDecodeError:
            q = None
        rec = {"qid": t["qid"], "target_id": t["target_id"], "area": t["area"], "set": args.set, "tag": args.tag,
               "prompt_sha256": prompt_sha, "model": resp.model, "stop_reason": resp.stop_reason,
               "ok": q is not None, "question": q, "raw_text": None if q is not None else text}
        with open(outfile, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(t["qid"], resp.stop_reason, u.input_tokens, u.output_tokens, "%.4f" % cost, "total %.4f" % row["cumulative_usd"], flush=True)
    print("done. spent so far: %.4f" % spent())


if __name__ == "__main__":
    main()
