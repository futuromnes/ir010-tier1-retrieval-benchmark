"""Private, local review interface for the founder's review of the Tier 1 questions.

    python src/review_app.py            then open  http://127.0.0.1:8796
    python src/review_app.py --port N

What it is
  A small web page served from this machine only (address 127.0.0.1). Nothing is sent anywhere and the page loads
  nothing from the internet. It shows each question with its source abstract and the mechanical check results,
  takes the six review decisions, edits and exclusions, and saves after every change.

What it writes (all under review/)
  review_state.json            the working state, so the review can be done over several sittings
  review_sheet.csv             the required review sheet, rewritten on every save (same columns as before)
  reserve_review_sheet.csv     the same for any reserve question brought in by an exclusion
  review_audit_log.jsonl       one line per saved change: time, question, field, old value, new value

What it cannot show
  No retrieval ranking and no output of any study model. This program imports only the text checks
  (src/checks.py) and the merge rules (src/merge_review_edits.py). It does not import or read any scoring code,
  score file, calibration result or model. Standard library only.
"""
import csv
import datetime
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import checks  # noqa: E402
import merge_review_edits as M  # noqa: E402

REVIEW = ROOT / "review"
STATE = REVIEW / "review_state.json"
AUDIT = REVIEW / "review_audit_log.jsonl"
VERSIONS = M.VERSIONS
JUDGEMENTS = M.JUDGEMENTS
COLS = ["order", "qid", "target_id", "doi", "area", "flags"] + [v + "_draft" for v in VERSIONS] + list(JUDGEMENTS) + \
       [v + "_edit" for v in VERSIONS] + ["exclude_rule_E1_to_E5", "notes"]
LOCK = threading.Lock()


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


class Data:
    def __init__(self):
        p = json.loads((ROOT / "drafting" / "frozen_check_parameters.json").read_text())
        checks.EXTRA_SOURCE_WORDS_MAX = p["extra_source_words_max"]
        checks.HINGLISH_BAND = tuple(p["hinglish_band"])
        checks.MIXING_GAP_MIN = p["mixing_gap_min"]
        self.params = p
        self.cap = p["overlap_cap"]
        self.final = M.load_jsonl(ROOT / "questions" / "final_questions.jsonl")
        self.reserve = M.load_jsonl(ROOT / "questions" / "reserve_questions.jsonl")
        self.q = {x["qid"]: x for x in self.final + self.reserve}
        need = {x["target_id"] for x in self.q.values()}
        self.docs = {}
        for l in open(ROOT / "data" / "corpus.jsonl", encoding="utf-8"):
            d = json.loads(l)
            if d["id"] in need:
                self.docs[d["id"]] = d
        self.state = json.loads(STATE.read_text()) if STATE.exists() else self.import_sheets()
        self.cache = {}

    def cached(self, qid):
        """Check results for one question, recomputed only when that question is saved."""
        if qid not in self.cache:
            q, d, s = self.q[qid], self.docs[self.q[qid]["target_id"]], self.get(qid)
            r = M.review_one(q, self.row(q, 0), d, self.cap)
            current = {v: (s["edits"][v] or q["question"][v]) for v in VERSIONS}
            _, m = checks.check_one(current, d["title"], d["text"], self.cap)
            self.cache[qid] = (r, m, set(checks.content(checks.toks(current["en"]))))
        return self.cache[qid]

    def blank(self):
        return {"judgements": {k: "" for k in JUDGEMENTS}, "edits": {v: "" for v in VERSIONS}, "exclude_rule": "",
                "notes": "", "seconds": 0, "updated": ""}

    def import_sheets(self):
        """First start: take anything already typed into the CSV sheets."""
        st = {}
        for path in (REVIEW / "review_sheet.csv", REVIEW / "reserve_review_sheet.csv"):
            for qid, row in M.load_sheet(path).items():
                if qid not in self.q:
                    continue
                s = self.blank()
                for k in JUDGEMENTS:
                    val = (row.get(k) or "").strip().upper()
                    s["judgements"][k] = val if val in ("Y", "N") else ""
                for v in VERSIONS:
                    s["edits"][v] = (row.get(v + "_edit") or "").strip()
                s["exclude_rule"] = (row.get("exclude_rule_E1_to_E5") or "").strip().upper()
                s["notes"] = (row.get("notes") or "").strip()
                if any(s["judgements"].values()) or any(s["edits"].values()) or s["exclude_rule"] or s["notes"]:
                    st[qid] = s
        return st

    def get(self, qid):
        return self.state.get(qid) or self.blank()

    def row(self, q, order):
        s, d = self.get(q["qid"]), self.docs[q["target_id"]]
        r = {"order": order, "qid": q["qid"], "target_id": q["target_id"], "doi": d["doi"], "area": q["area"],
             "flags": "; ".join(q.get("flags", [])), "exclude_rule_E1_to_E5": s["exclude_rule"], "notes": s["notes"]}
        for v in VERSIONS:
            r[v + "_draft"] = q["question"][v]
            r[v + "_edit"] = s["edits"][v] if s["edits"][v] and s["edits"][v] != q["question"][v] else ""
        for k in JUDGEMENTS:
            r[k] = s["judgements"][k]
        return r

    def review(self, qid):
        return self.cached(qid)[0]

    def reserves_needed(self):
        areas = []
        for q in self.final:
            if self.review(q["qid"])["status"] == "excluded" and q["area"] not in areas:
                areas.append(q["area"])
        return [r for r in self.reserve if r["area"] in areas]

    def write_files(self):
        tmp = STATE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, ensure_ascii=False, indent=1))
        os.replace(tmp, STATE)
        self.write_sheet(REVIEW / "review_sheet.csv", self.final)
        res = self.reserves_needed()
        if res or (REVIEW / "reserve_review_sheet.csv").exists():
            self.write_sheet(REVIEW / "reserve_review_sheet.csv", res)

    def write_sheet(self, path, questions):
        tmp = path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLS)
            w.writeheader()
            for i, q in enumerate(questions, 1):
                w.writerow(self.row(q, i))
        os.replace(tmp, path)

    def public(self, qid, order):
        q, d = self.q[qid], self.docs[self.q[qid]["target_id"]]
        r, m, _ = self.cached(qid)
        s = self.get(qid)
        return {"qid": qid, "order": order, "set": q["set"], "area": q["area"], "doc_type": d["doc_type"],
                "year": d["year"], "title": d["title"], "abstract": d["text"], "doi": d["doi"],
                "journal": d.get("journal") or "", "openalex": d.get("openalex_id") or "",
                "fact": q["question"].get("source_fact", ""), "answer": q["question"].get("answer", ""),
                "draft": {v: q["question"][v] for v in VERSIONS}, "draft_flags": q.get("flags", []),
                "state": s, "status": r["status"], "needs": r.get("missing", []),
                "fails": r.get("fails_after", []), "marks": r.get("edit_marks", []),
                "edited": r.get("edited_versions", []), "measures": m}

    def everything(self):
        items = [self.public(q["qid"], i) for i, q in enumerate(self.final, 1)]
        items += [self.public(r["qid"], 150 + i) for i, r in enumerate(self.reserves_needed(), 1)]
        kept = [(i["qid"], self.cached(i["qid"])[2]) for i in items if i["status"] != "excluded"]
        dups = []
        for a in range(len(kept)):
            for b in range(a + 1, len(kept)):
                x, y = kept[a][1], kept[b][1]
                if x and y and len(x & y) / len(x | y) >= checks.DUP_JACCARD:
                    dups.append((kept[a][0], kept[b][0], round(len(x & y) / len(x | y), 3)))
        return {"items": items, "near_duplicates": dups, "params": {"cap": self.cap, "band": self.params["hinglish_band"],
                "gap": self.params["mixing_gap_min"]}}

    def save(self, body):
        qid = body["qid"]
        if qid not in self.q:
            raise ValueError("unknown question")
        old = self.get(qid)
        new = json.loads(json.dumps(old))
        for k in JUDGEMENTS:
            val = str(body.get("judgements", {}).get(k, old["judgements"][k])).upper()
            new["judgements"][k] = val if val in ("Y", "N") else ""
        for v in VERSIONS:
            text = " ".join(str(body.get("edits", {}).get(v, old["edits"][v])).split())
            new["edits"][v] = "" if text == self.q[qid]["question"][v] else text
        rule = str(body.get("exclude_rule", old["exclude_rule"])).upper()
        new["exclude_rule"] = rule if rule in M.RULES else ""
        new["notes"] = str(body.get("notes", old["notes"])).strip()
        new["seconds"] = int(old.get("seconds", 0)) + max(0, min(int(body.get("add_seconds", 0)), 600))
        changes = []
        for k in JUDGEMENTS:
            if old["judgements"][k] != new["judgements"][k]:
                changes.append((k, old["judgements"][k], new["judgements"][k]))
        for v in VERSIONS:
            if old["edits"][v] != new["edits"][v]:
                changes.append((v + "_edit", old["edits"][v], new["edits"][v]))
        for k in ("exclude_rule", "notes"):
            if old[k] != new[k]:
                changes.append((k, old[k], new[k]))
        if changes or new["seconds"] != old.get("seconds", 0):
            new["updated"] = now()
            self.state[qid] = new
            self.cache.pop(qid, None)
            self.write_files()
        if changes:
            status = self.review(qid)["status"]
            with open(AUDIT, "a", encoding="utf-8") as f:
                for field, a, b in changes:
                    f.write(json.dumps({"time": new["updated"], "qid": qid, "field": field, "old": a, "new": b,
                                        "status_after": status, "seconds_on_question": new["seconds"]},
                                       ensure_ascii=False) + "\n")
        return self.everything()


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Question review</title><style>
:root{--bg:#f6f5f1;--panel:#fff;--ink:#1c1d1f;--mute:#63666d;--line:#d9d7cf;--acc:#1f4e79;--ok:#1d7a4f;--warn:#a85b00;--bad:#a12a2a;--chip:#eceae3}
@media (prefers-color-scheme:dark){:root{--bg:#16171a;--panel:#1f2125;--ink:#ecebe6;--mute:#a2a5ab;--line:#34373d;--acc:#8ab8e6;--ok:#6cc79a;--warn:#e0a24c;--bad:#ef8a8a;--chip:#2a2d32}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,"Helvetica Neue","Kohinoor Devanagari","Devanagari Sangam MN",sans-serif}
header{position:sticky;top:0;z-index:5;background:var(--panel);border-bottom:1px solid var(--line);padding:10px 16px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header h1{font-size:16px;margin:0;font-weight:650}.bar{flex:1;min-width:160px;height:8px;background:var(--chip);border-radius:4px;overflow:hidden}.bar i{display:block;height:100%;background:var(--ok)}
.muted{color:var(--mute)}.small{font-size:13px}
.wrap{display:grid;grid-template-columns:250px 1fr;min-height:calc(100vh - 54px)}
nav{border-right:1px solid var(--line);background:var(--panel);overflow:auto;max-height:calc(100vh - 54px);position:sticky;top:54px}
nav .filters{display:flex;flex-wrap:wrap;gap:4px;padding:8px}nav button.f{font:inherit;font-size:12px;border:1px solid var(--line);background:none;color:var(--ink);border-radius:12px;padding:2px 9px;cursor:pointer}nav button.f.on{background:var(--acc);color:#fff;border-color:var(--acc)}
nav a{display:flex;gap:8px;align-items:center;padding:5px 10px;border-top:1px solid var(--line);cursor:pointer;font-size:13px}nav a.cur{background:var(--chip);font-weight:600}
.dot{width:9px;height:9px;border-radius:50%;background:var(--line);flex:none}.dot.kept{background:var(--ok)}.dot.excluded{background:var(--mute)}.dot.attn{background:var(--bad)}.dot.part{background:var(--warn)}
main{padding:16px;max-width:1500px}.cols{display:grid;grid-template-columns:minmax(300px,5fr) minmax(360px,6fr);gap:16px;align-items:start}
@media (max-width:1000px){.wrap{grid-template-columns:1fr}nav{position:static;max-height:220px}.cols{grid-template-columns:1fr}}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:14px;margin-bottom:14px}
.card h2{font-size:13px;text-transform:uppercase;letter-spacing:.05em;color:var(--mute);margin:0 0 8px}
.abstract{white-space:pre-wrap;max-height:62vh;overflow:auto}.src{position:sticky;top:70px}
.ver label{display:flex;justify-content:space-between;font-weight:600;margin:10px 0 3px}.ver .draft{font-size:13px;color:var(--mute);margin-bottom:4px}
textarea,input[type=text],select{width:100%;font:inherit;color:var(--ink);background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:7px 9px}
textarea{min-height:88px;resize:vertical;font-size:16px;line-height:1.55}textarea.changed{border-color:var(--warn)}
.linkbtn{font:inherit;font-size:12px;background:none;border:none;color:var(--acc);cursor:pointer;padding:0}
.chk li{margin:2px 0}.pass{color:var(--ok)}.fail{color:var(--bad);font-weight:600}.note{color:var(--warn)}
.j{display:grid;grid-template-columns:1fr auto;gap:6px 12px;align-items:center}.yn button{font:inherit;width:44px;padding:4px 0;border:1px solid var(--line);background:var(--bg);color:var(--ink);cursor:pointer}
.yn button:first-child{border-radius:6px 0 0 6px}.yn button:last-child{border-radius:0 6px 6px 0;border-left:none}.yn .y.on{background:var(--ok);color:#fff;border-color:var(--ok)}.yn .n.on{background:var(--bad);color:#fff;border-color:var(--bad)}
.actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}.btn{font:inherit;font-weight:600;border-radius:6px;padding:8px 14px;border:1px solid var(--line);background:var(--bg);color:var(--ink);cursor:pointer}
.btn.pri{background:var(--acc);border-color:var(--acc);color:#fff}.btn:focus-visible,textarea:focus-visible,button:focus-visible,select:focus-visible,input:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
.status{display:inline-block;border-radius:12px;padding:2px 10px;font-size:12px;font-weight:600;background:var(--chip)}.status.kept{background:var(--ok);color:#fff}.status.attn{background:var(--bad);color:#fff}.status.excluded{background:var(--mute);color:#fff}
.excl{display:grid;grid-template-columns:150px 1fr;gap:8px;margin-top:8px}kbd{font:12px Menlo,monospace;border:1px solid var(--line);border-radius:4px;padding:0 4px}
</style></head><body>
<header><h1>Tier 1 question review</h1><div class="bar"><i id="bar"></i></div><span id="prog" class="small"></span><span id="saved" class="small muted">Loading</span>
<button class="btn" id="report">Check what is left</button></header>
<div class="wrap"><nav><div class="filters" id="filters"></div><div id="list"></div></nav><main id="main"></main></div>
<script>
const V=[["en","English"],["hi_dev","Hindi (Devanagari)"],["hi_rom","Romanised Hindi"],["hinglish","Hinglish"]];
const J=[["answerable_Y_N","Answerable from this abstract alone"],["unambiguous_Y_N","Unambiguous: points to this abstract"],["same_meaning_Y_N","All four versions ask the same thing"],["hi_dev_natural_Y_N","Devanagari Hindi reads as a person would type it"],["hi_rom_natural_Y_N","Romanised Hindi reads as a person would type it"],["hinglish_natural_Y_N","Hinglish reads as a person would type it"]];
const RULES={E1:"E1 abstract is defective",E2:"E2 abstract states no specific finding",E3:"E3 cannot be made answerable and unambiguous",E4:"E4 still fails a mechanical check",E5:"E5 versions cannot be made to mean the same"};
const NAME={en:"English",hi_dev:"Devanagari Hindi",hi_rom:"Romanised Hindi",hinglish:"Hinglish"};
let D=null,cur=null,filter="all",timer=null,tick=0,lastTick=Date.now(),chain=Promise.resolve(),waiting=0;
const $=s=>document.querySelector(s),esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
function cls(i){return i.status=="kept"?"kept":i.status=="excluded"?"excluded":(i.status=="not_reviewed"||(i.status=="review_incomplete"&&!touched(i)))?"":(i.status=="review_incomplete"?"part":"attn")}
function touched(i){const s=i.state;return Object.values(s.judgements).some(x=>x)||Object.values(s.edits).some(x=>x)||s.exclude_rule||s.notes}
function label(i){return {kept:i.edited.length?"Approved with edits":"Approved",excluded:"Excluded "+i.state.exclude_rule,not_reviewed:"Not started",review_incomplete:touched(i)?"In progress":"Not started",fails_checks:"Fails a check",judged_no_without_exclusion:"A decision is No",exclusion_needs_reason:"Exclusion needs a reason",bad_exclusion_rule:"Exclusion rule missing"}[i.status]||i.status}
function explain(f,m){const p=f.split(":");const n=NAME[p[1]]||p[1];
 if(p[0]=="copy")return n+" repeats "+p[2]+" words in a row from the source. The limit is 3.";
 if(p[0]=="overlap")return "English question shares "+p[1]+" of its content words with the source. The limit is "+D.params.cap.toFixed(2)+".";
 if(p[0]=="script")return n+" uses the wrong script (Devanagari Hindi needs at least 60% Devanagari letters; the others Roman letters only).";
 if(p[0]=="length")return n+" has "+p[2]+" words (English 8 to 40, others 6 to 50).";
 if(p[0]=="mixing"&&p[1]=="hinglish")return "Hinglish is "+p[2]+" English by the measure. It must be from "+D.params.band[0].toFixed(2)+" to "+D.params.band[1].toFixed(2)+".";
 if(p[0]=="mixing"&&p[1]=="gap")return "Hinglish is only "+p[2]+" more English than Romanised Hindi. It must be at least "+D.params.gap.toFixed(2)+" more.";
 if(p[0]=="extra_source_words")return n+" uses "+p[2]+" source words or numbers that the English question does not: "+(m["extra_source_words_list_"+p[1]]||[]).join(", ")+". The limit is 2.";
 if(p[0]=="form")return "English version must end with a question mark.";return f}
function draw(){const items=D.items,done=items.filter(i=>i.status=="kept"||i.status=="excluded").length;
 $("#bar").style.width=(100*done/items.length)+"%";const secs=items.reduce((a,i)=>a+(i.state.seconds||0),0);
 $("#prog").textContent=done+" of "+items.length+" decided. "+items.filter(i=>cls(i)=="attn").length+" need attention. Time so far "+Math.floor(secs/3600)+" h "+Math.floor(secs%3600/60)+" min";
 const F=[["all","All"],["todo","To do"],["flag","Flagged"],["attn","Need attention"],["done","Done"]];
 $("#filters").innerHTML=F.map(f=>`<button class="f ${filter==f[0]?"on":""}" data-f="${f[0]}">${f[1]}</button>`).join("");
 const show=i=>filter=="all"||(filter=="todo"&&!["kept","excluded"].includes(i.status))||(filter=="flag"&&i.draft_flags.length)||(filter=="attn"&&cls(i)=="attn")||(filter=="done"&&["kept","excluded"].includes(i.status));
 $("#list").innerHTML=items.filter(show).map(i=>`<a data-q="${i.qid}" class="${i.qid==cur?"cur":""}"><span class="dot ${cls(i)}"></span>${i.qid}${i.set=="reserve"?" (reserve)":""}${i.draft_flags.length?" &#9873;":""}<span class="muted" style="margin-left:auto">${esc(label(i))}</span></a>`).join("")}
function item(){return D.items.find(i=>i.qid==cur)}
function open(q){flush();cur=q;const i=item();if(!i){$("#main").innerHTML="";return}const s=i.state,m=i.measures;
 const dup=D.near_duplicates.filter(d=>d[0]==q||d[1]==q);
 $("#main").innerHTML=`<p><b style="font-size:19px">${i.qid}</b> <span class="status ${cls(i)}" id="st"></span> <span class="muted">Question ${i.order}${i.set=="reserve"?" (reserve, brought in because a question in this area was excluded)":" of 150"}. ${esc(i.area)}. ${esc(i.doc_type.replace(/_/g," "))}. ${i.year}.</span></p>
 <div class="cols"><div class="src"><div class="card"><h2>Source abstract</h2><p><b>${esc(i.title)}</b></p><div class="abstract">${esc(i.abstract)}</div>
 <p class="small"><a href="${esc(i.doi)}" target="_blank" rel="noreferrer">${esc(i.doi)}</a>${i.journal?" &middot; "+esc(i.journal):""}${i.openalex?` &middot; <a href="${esc(i.openalex)}" target="_blank" rel="noreferrer">OpenAlex record</a>`:""}</p>
 <p class="small muted">Opening a link goes to the publisher's site in your browser. Nothing else on this page uses the internet.</p></div>
 <div class="card"><h2>Drafter's notes</h2><p><b>Fact asked about.</b> ${esc(i.fact)}</p><p><b>Expected answer.</b> ${esc(i.answer)}</p></div></div>
 <div><div class="card ver"><h2>The four versions. Edit in the boxes; the draft stays on record</h2>${V.map(([v,n])=>`<label for="e_${v}"><span>${n}</span><button class="linkbtn" data-reset="${v}">Put the draft back</button></label><div class="draft" lang="${v=="hi_dev"?"hi":"en"}">Draft: ${esc(i.draft[v])}</div><textarea id="e_${v}" data-v="${v}" lang="${v=="hi_dev"?"hi":"en"}" spellcheck="false">${esc(s.edits[v]||i.draft[v])}</textarea>`).join("")}</div>
 <div class="card"><h2>Mechanical checks on the text as it stands</h2><div id="checks"></div></div>
 <div class="card"><h2>Your six decisions</h2><div class="j">${J.map(([k,n])=>`<span>${n}</span><span class="yn" data-k="${k}"><button class="y">Yes</button><button class="n">No</button></span>`).join("")}</div>
 <div class="actions"><button class="btn pri" id="approve">Approve: all six Yes</button><button class="btn" id="next">Next question <kbd>&rarr;</kbd></button></div></div>
 <div class="card"><h2>Exclude this question</h2><p class="small muted">Only under one of the five written rules, with a one-line reason. The reserve for this clinical area then appears at the end of the list.</p>
 <div class="excl"><select id="rule"><option value="">Not excluded</option>${Object.entries(RULES).map(([k,n])=>`<option value="${k}">${n}</option>`).join("")}</select><input type="text" id="notes" placeholder="Reason for exclusion, or any note on this question"></div></div>
 ${dup.length?`<div class="card"><h2>Near-duplicate</h2><p class="fail">The English question is very close to ${dup.map(d=>d[0]==q?d[1]:d[0]).join(", ")}. One of the two must be reworded.</p></div>`:""}</div></div>`;
 $("#rule").value=s.exclude_rule;$("#notes").value=s.notes;paint();draw();window.scrollTo(0,0);tick=0;lastTick=Date.now()}
function paint(){const i=item(),s=i.state,m=i.measures;$("#st").textContent=label(i);$("#st").className="status "+cls(i);
 document.querySelectorAll(".yn").forEach(e=>{const val=s.judgements[e.dataset.k];e.querySelector(".y").classList.toggle("on",val=="Y");e.querySelector(".n").classList.toggle("on",val=="N")});
 V.forEach(([v])=>$("#e_"+v).classList.toggle("changed",!!s.edits[v]));
 let h=i.fails.length?`<ul class="chk">${i.fails.map(f=>`<li class="fail">Fails: ${esc(explain(f,m))}</li>`).join("")}</ul>`:`<p class="pass">All seven checks pass.</p>`;
 if(i.marks.length)h+=`<ul class="chk">${i.marks.map(k=>`<li class="note">Your edit ${k=="raises_english_overlap"?"raises the English overlap with the source":"adds a source word to "+NAME[k.split(":")[1]]}. Allowed if the checks pass, and it is recorded.</li>`).join("")}</ul>`;
 if(i.needs.length&&i.status!="review_incomplete"&&i.status!="not_reviewed"&&i.status!="fails_checks")h+=`<p class="note">${esc(i.needs.join(" "))}</p>`;
 h+=`<p class="small muted">Overlap of English with source ${m.overlap_en} (limit ${D.params.cap.toFixed(2)}). Longest copied run: English ${m.run_en}, Romanised Hindi ${m.run_hi_rom}, Hinglish ${m.run_hinglish} (limit 3). English share: Hinglish ${m.english_share_hinglish}, Romanised Hindi ${m.english_share_hi_rom}. Source words per version: English ${m.source_terms_en}, Devanagari ${m.source_terms_hi_dev}, Romanised ${m.source_terms_hi_rom}, Hinglish ${m.source_terms_hinglish}. Words: ${m.words_en} / ${m.words_hi_dev} / ${m.words_hi_rom} / ${m.words_hinglish}.</p>`;
 if(i.draft_flags.length)h+=`<p class="small muted">Flag on the draft as first written: ${esc(i.draft_flags.join("; "))}</p>`;$("#checks").innerHTML=h}
function body(){const i=item(),b={qid:cur,judgements:{...i.state.judgements},edits:{},exclude_rule:$("#rule").value,notes:$("#notes").value,add_seconds:Math.round(tick)};tick=0;
 V.forEach(([v])=>b.edits[v]=$("#e_"+v).value);return b}
function save(b){clearTimeout(timer);timer=null;waiting++;$("#saved").textContent="Saving";
 const i=D.items.find(x=>x.qid==b.qid);if(i){i.state.judgements=b.judgements;i.state.exclude_rule=b.exclude_rule;i.state.notes=b.notes;V.forEach(([v])=>i.state.edits[v]=b.edits[v]==i.draft[v]?"":b.edits[v])}
 chain=chain.then(async()=>{try{const r=await fetch("/api/save",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)});if(!r.ok)throw 0;const d=await r.json();waiting--;
  if(waiting==0){D=d;$("#saved").textContent="Saved "+new Date().toLocaleTimeString();if(item())paint();draw()}}
  catch(e){waiting--;$("#saved").textContent="NOT SAVED. Is the review program still running in the terminal?"}});return chain}
function later(){clearTimeout(timer);$("#saved").textContent="Typing";timer=setTimeout(()=>{timer=null;save(body())},700)}
function flush(){if(timer&&cur&&item()){save(body())}}
function step(n){const ids=[...document.querySelectorAll("#list a")].map(a=>a.dataset.q);const k=ids.indexOf(cur);const t=ids[Math.min(ids.length-1,Math.max(0,k+n))];if(t&&t!=cur)open(t)}
document.addEventListener("click",e=>{const t=e.target;
 if(t.dataset.f){filter=t.dataset.f;draw()}
 else if(t.closest("#list a"))open(t.closest("#list a").dataset.q)
 else if(t.closest(".yn")){const k=t.closest(".yn").dataset.k,val=t.classList.contains("y")?"Y":"N",b=body();b.judgements[k]=b.judgements[k]==val?"":val;save(b);paint()}
 else if(t.id=="approve"){const b=body();J.forEach(([k])=>b.judgements[k]="Y");save(b);paint()}
 else if(t.id=="next")step(1)
 else if(t.dataset.reset){$("#e_"+t.dataset.reset).value=item().draft[t.dataset.reset];save(body())}
 else if(t.id=="report")report()});
document.addEventListener("input",e=>{if(e.target.matches("textarea,#notes"))later()});
document.addEventListener("change",e=>{if(e.target.id=="rule")save(body())});
document.addEventListener("keydown",e=>{if(e.target.matches("textarea,input,select"))return;if(e.key=="ArrowRight")step(1);if(e.key=="ArrowLeft")step(-1)});
setInterval(()=>{const n=Date.now();if(document.visibilityState=="visible"&&document.hasFocus()&&cur)tick+=Math.min(5,(n-lastTick)/1000);lastTick=n},2000);
window.addEventListener("beforeunload",flush);
async function report(){flush();await chain;const r=await (await fetch("/api/report",{method:"POST"})).json();const p=Object.entries(r.pending||{});
 alert(r.kept+" kept, "+r.excluded.length+" excluded, "+p.length+" still need you."+(p.length?"\n\n"+p.slice(0,25).map(([q,x])=>q+": "+x.status.replace(/_/g," ")).join("\n")+(p.length>25?"\n...":""):"\n\nThe review is complete. Tell the assistant, who will prepare the freeze manifest."))}
(async()=>{D=await (await fetch("/api/state")).json();const first=D.items.find(i=>!["kept","excluded"].includes(i.status))||D.items[0];$("#saved").textContent="Saved automatically after every change";open(first.qid)})();
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    data = None

    def log_message(self, *a):
        pass

    def ok_origin(self):
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        good = host.split(":")[0] in ("127.0.0.1", "localhost")
        return good and (origin is None or origin.split("//")[-1].split(":")[0] in ("127.0.0.1", "localhost"))

    def send(self, code, body, ctype="application/json"):
        raw = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline'; connect-src 'self'")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self.ok_origin():
            return self.send(403, {"error": "local use only"})
        if self.path == "/":
            return self.send(200, PAGE.encode("utf-8"), "text/html")
        if self.path == "/api/state":
            with LOCK:
                return self.send(200, self.data.everything())
        self.send(404, {"error": "not found"})

    def do_POST(self):
        if not self.ok_origin():
            return self.send(403, {"error": "local use only"})
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        try:
            with LOCK:
                if self.path == "/api/save":
                    return self.send(200, self.data.save(body))
                if self.path == "/api/report":
                    self.data.write_files()
                    subprocess.run([sys.executable, str(ROOT / "src" / "merge_review_edits.py")], capture_output=True)
                    return self.send(200, json.loads((REVIEW / "merge_report.json").read_text()))
        except Exception as e:  # shown in the page as "not saved"
            return self.send(400, {"error": str(e)})
        self.send(404, {"error": "not found"})


def main():
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8796
    Handler.data = Data()
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print("Question review is running. Open  http://127.0.0.1:%d  in your browser." % port)
    print("It saves after every change. Close this window, or press Control-C, to stop. Reopen any time to carry on.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped. Your work is saved in review/.")


if __name__ == "__main__":
    main()
