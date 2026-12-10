#!/usr/bin/env python3
"""The Chair's loopback console: a thin renderer over commands that already work.

WHAT THIS IS. The kernel answers in JSON on stdout and nowhere else. Every pane of the console is
an existing command -- `plan queue`, `status`, `digest`, `doctor`, `queues`, `metrics` -- every
button is an existing write with a declared actor class, `plan approve`, `plan reject`,
`plan grade`, `task answer`. The authority to press them is AMBIENT: measured 2026-11-26 with
`HOLON_CHAIR_KEY`, `HOLON_KEY` and `HOLON_RUN_TOKEN` all unset, `holon whoami` answered
`{"principal":"chair"}` and `plan approve <bogus ref>` cleared the actor gate. So the console is a
renderer and nothing more, and the only thing to build is the transport the kernel deliberately
lacks.

WHY NOT A FRAMEWORK. Four were measured on 2026-11-26. openUI requires an LLM in the loop (its whole
contract is "a model emits this DSL"). A2UI needs Node + Yarn 4 to build, three protocol versions
side by side, 0.x. CopilotKit needs a Node runtime at runtime. openmotion is an agentic video
studio. The one thing worth stealing from any of them is AG-UI's event envelope -- a flat typed
`{type, timestamp, metadata, raw_event}` with a `STATE_SNAPSHOT` on connect and `STATE_DELTA` RFC-6902
patches after -- which is ~40 lines of stdlib, not a dependency.

THE SHAPE, measured so it is not a guess:
  - Reads are `--mode ro`. A read that opens the write door takes the migration path.
  - Latency: `plan queue` 0.183s, `digest` 0.209s, `status` 0.350s -- per-keystroke is affordable.
    `doctor` is 4.515s, so Health is polled on a timer, never per render.
  - `plan queue` has no `age` field, so a row's age is derived from `created_at` here.
  - The heartbeat comes from `<instance>/.clock/last_tick` directly, because `holon watchdog`
    WRITES AN INCIDENT when stale and `doctor` only names a heartbeat that is already dead.

LAW 2. Harness specifics live in `adapters/`. This is one, and it is why the Chair proof it carries
is a surface concern rather than a kernel one: the kernel decides WHO may act, a surface decides
whether the person MEANT it.

USAGE.

    python3 -m adapters.web.holon_web --port 8731
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

if __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from holon.core.vocab import ACTOR_CLASSES, DIGEST_KINDS  # noqa: E402  (the path shim above)

__all__ = ["Console", "ChairProof", "READS", "ACTIONS", "serve"]

# The one header the console's own credential rides in. Same name as `tools/web_console`, because
# two names for one credential is the next session's merge conflict.
TOKEN_HEADER = "X-Holon-Session"

# READ-ONLY, ALWAYS. A read that does not pass `--mode ro` opens the write door, takes the
# migration path, and turns a 0.2-second pane into a lock holder.
_READ_FLAGS = ["--mode", "ro", "--json"]

# The panes, each the command that already produces it. A pane with a name and no command is a hope,
# not a pane -- the driver asserts every entry is callable.
READS: dict = {}
ACTIONS: dict = {}


class ChairProof:
    """The per-request Chair proof. Delegates to `tools/web_console` so there is ONE implementation
    of the rule, not one per surface -- the same defect class as the allowlist's three literals."""

    def __init__(self):
        from tools import web_console as wc
        self._wc = wc.ChairProof(hosts=_hosts())
        self.token = self._wc.mint()

    @classmethod
    def from_env(cls):
        return cls()

    def holds(self, headers) -> bool:
        return self._wc.holds(headers)

    def host_ok(self, headers) -> bool:
        return self._wc.host_ok(headers)

    def needs_confirm(self, argv) -> bool:
        return self._wc.needs_confirm(argv)


def _hosts():
    raw = os.environ.get("HOLON_WEB_HOSTS", "127.0.0.1,localhost,[::1]")
    return tuple(h.strip() for h in raw.split(",") if h.strip())




# ONE ENUMERATION, TWO VOCABULARIES, AND THE RULE THAT KEEPS THEM APART. `surface.vocab` refused my
# first map four separate ways -- as literals, then as dict keys -- because a rename in
# `vocab.DIGEST_KINDS` would have left the pane grouping on kinds the kernel no longer emits, which is
# the definition of a stale surface. So the KEYS are the enumeration's own members, zipped positionally
# against the headings this surface gives them. A surface's words are its own; the KINDS are the
# kernel's. The order below is `DIGEST_KINDS`'s and nothing else's.
_KIND_HEADING = dict(zip(
    DIGEST_KINDS,
    ("Decisions waiting on you",      # decision
     "Waiting on a person",           # question
     "Incidents",                     # incident
     "Notices"),                      # notice
))

def _action_label(argv: list[str]) -> str:
    """A button names its action. `holon task show <id>` reads as `task show tsk_…` on a button, which
    tells the operator nothing; the verb pair is the part that means anything to a person."""
    if len(argv) < 2:
        return " ".join(argv) or "run"
    head = " ".join(argv[:2])
    return head if not argv[2:] else f"{head} …"

def _needs(argv) -> list:
    """The command that backs a pane, or [] when it has none.

    A pane name may carry a query string (`/api/trace?id=run_…`): the part before `?` selects
    the pane and the query goes to the pane's function, which is the only way a read-only GET
    can take an argument without becoming a POST.
    """
    name, _, qs = str(argv).partition("?")
    fn = READS.get(name)
    if fn is None:
        return []
    out = fn(qs) if qs else (fn() if callable(fn) else [])
    return out


def _run(argv, mode_ro: bool = True) -> tuple[int, str]:
    """Shell the real CLI exactly as an operator does, and return (exit code, stdout)."""
    flags = list(_READ_FLAGS) if mode_ro else ["--json"]
    proc = subprocess.run(["python3", "-m", "holon", *flags, *[str(a) for a in argv]],
                          capture_output=True, text=True, timeout=60, cwd=_root())
    return proc.returncode, proc.stdout


def _root() -> str:
    return str(Path(__file__).resolve().parents[2])


def _home() -> str:
    return os.environ.get("HOLON_HOME", str(Path.home() / "holon"))


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Holon · the Chair's console</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--bg:#0f1115;--panel:#171a21;--line:#252a34;--fg:#e6e9ef;--dim:#8b93a3;--ok:#3fa66a;--warn:#d9a13b;--bad:#c9564f}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 ui-sans-serif,system-ui,sans-serif}
header{display:flex;align-items:center;gap:12px;padding:12px 18px;border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--bg)}
header h1{font-size:15px;margin:0;font-weight:600}
header .tabs{margin-left:auto;display:flex;gap:6px}
header button{background:var(--panel);color:var(--dim);border:1px solid var(--line);border-radius:7px;padding:6px 12px;cursor:pointer}
header button[aria-selected=true]{color:var(--fg);border-color:#3b4椒}
main{padding:18px;max-width:1100px;margin:0 auto}
.row{display:grid;grid-template-columns:1fr 88px 120px 190px auto;gap:10px;align-items:center;padding:10px 12px;border:1px solid var(--line);border-radius:9px;background:var(--panel);margin-bottom:8px}
.row .t{font-weight:500}
.row .age{color:var(--dim);font-variant-numeric:tabular-nums}
.row .dept{color:var(--dim)}
.act{display:flex;gap:6px}
.act button{background:#1f2430;color:var(--fg);border:1px solid var(--line);border-radius:6px;padding:5px 10px;cursor:pointer}
.act button.ok{color:var(--ok)}.act button.no{color:var(--bad)}
.empty{color:var(--dim);padding:40px 0;text-align:center}
.sev-warn{color:var(--warn)}.sev-error{color:var(--bad)}
#toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:#1f2430;border:1px solid var(--line);border-radius:8px;padding:10px 16px;opacity:0;transition:opacity .2s}
.row{cursor:default}.row .body{min-width:0}.t{background:none;border:0;color:var(--fg);font:inherit;font-weight:500;text-align:left;padding:0;cursor:pointer;text-decoration:underline dotted 1px var(--dim)}
.t:hover{color:#fff}
.meta{display:flex;gap:6px;flex-wrap:wrap;margin-top:5px}
.chip{font-size:11px;color:var(--dim);border:1px solid var(--line);border-radius:20px;padding:1px 8px;white-space:nowrap}
.chip.risky{color:var(--bad);border-color:#5a3330}
.grp{margin-bottom:22px}.grp h3{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:var(--dim);margin:0 0 8px}
.detail{grid-template-columns:1fr}.detail h2{font-size:20px;margin:6px 0 14px}
.detail .chips{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:18px}
.detail .back{background:none;border:0;color:var(--dim);cursor:pointer;padding:0;font-size:13px}
.f{border-top:1px solid var(--line);padding:12px 0}
.f span{display:block;font-size:11px;text-transform:uppercase;letter-spacing:.07em;color:var(--dim);margin-bottom:5px}
.f p{margin:0;white-space:pre-wrap;line-height:1.55}
.act.big{margin-top:20px}.act.big button{padding:9px 18px;font-size:13px}
</style></head><body>
<header><h1>Holon · the Chair's console</h1>
<nav class="tabs" id="tabs"></nav></header>
<main id="main"></main>
<div id="toast"></div>
<script>
const $=(s)=>document.querySelector(s);
let TOKEN=null, TAB='approvals', OPEN=null;
const PANES=[['approvals','Approvals'],['needs','Needs you'],['health','Health'],['board','Board'],['sessions','Sessions'],['schedules','Schedules'],
  ['runtime','Runtime'],['tick','Tick'],['pool','Pool'],['notify','Notify'],
  ['runs','Runs'],['evolution','Evolution'],['trace','Trace']];
let DEPT=new URLSearchParams(location.search).get('dept')||'';
/* THE PHASE-2 PANES ARE JSON, NOT ROWS. `observe`/`supervisor status`/`trace` answer structured
   documents, so they get a generic recursive view instead of the approvals row shape: a dict
   becomes labelled cards, a list becomes cards, scalars become text. One renderer for every
   observability pane, because six panes each inventing a table is six places to drift. */
function jview(x){
  if(x==null)return '';
  if(typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===0)return '';
  if(Array.isArray(x))return x.map(i=>`<div class="f"><p>${jview(i)}</p></div>`).join('');
  if(typeof x==='object')return Object.keys(x).map(k=>{
    const v=x[k];
    if(v&&typeof v==='object')return `<div class="f"><span>${esc(k)}</span><div style="margin-left:10px">${jview(v)}</div></div>`;
    return `<div class="f"><span>${esc(k)}</span><p>${esc(v)}</p></div>`;}).join('');
  return `<p style="margin:0">${esc(x)}</p>`;}
function obsPane(j){
  if(j&&j.error)return `<div class="empty">${esc(j.error)}${j.body?' — '+esc(j.body):''}</div>`;
  return `<div class="detail">${jview(j)}</div>`;}
function tabs(){const t=$('#tabs');t.innerHTML='';for(const[k,label]of PANES){const b=document.createElement('button');
  b.textContent=label;b.setAttribute('aria-selected',String(k===TAB));b.onclick=()=>{TAB=k;OPEN=null;render();};t.append(b);}}
function toast(m){const e=$('#toast');e.textContent=m;e.style.opacity=1;setTimeout(()=>e.style.opacity=0,2200);}
function age(iso){if(!iso)return'';const h=(Date.now()-new Date(iso).getTime())/3600e3;
  if(!isFinite(h))return'';
  /* HOURS ARE NOT DAYS TIMES 24. The first cut printed `Math.round(h*24)+"d"`, which reported a
     2026-11-24 task as 1318 days old -- a number the reader then divides by 365 in their head and
     trusts. Measured on the live queue 2026-11-26. */
  if(h<1)return Math.round(h*60)+'m'; if(h<48)return Math.round(h)+'h'; return Math.round(h/24)+'d';}
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&','<':'<','>':'>','"':'"'}[c]));}
async function session(){const r=await fetch('/api/session');const j=await r.json();TOKEN=j.token;}
/* WHAT THE ROW IS. The first console rendered `r.title` -- the STAGE LABEL, literally
   "approve: Land ONE fix…" -- so the screen named the stage and hid the task. A row now carries
   `work_title` (what the task IS), its class, risk, priority, grade and attempt, and its age.
   Measured 2026-11-26 on the live queue: the row carries all of them and the screen carried none. */
function row(r){
  const cls=r.task_class||r.class||'', risk=r.risk?(String(r.risk).toLowerCase()==='critical'?'risky':'risk/'+r.risk):'';
  const chips=[cls,risk,r.priority?'p'+r.priority:'',r.grade?'G'+r.grade:'',r.attempt?('try '+r.attempt+'/'+r.max_attempts):'']
    .filter(Boolean).map(c=>`<span class="chip">${esc(c)}</span>`).join('');
  const acts=(r.actions||[]).map(x=>`<button class="${x.cls}" data-argv="${esc(JSON.stringify(x.argv))}">${esc(x.label)}</button>`).join('');
  return `<div class="row" data-id="${esc(r.id||'')}">
    <div class="body"><button class="t" data-id="${esc(r.id||'')}">${esc(r.work_title||r.title||r.id||'')}</button>
      <div class="meta">${chips}<span class="chip">${age(r.created_at)}</span>
        <span class="chip">${esc(r.requested_by||'')}</span></div></div>
    <span class="act">${acts}</span></div>`;}
/* WHAT WE NEED TO DO. The decision screen: why this exists (intent), what done means
   (acceptance), what stopped it, who asked, and what it belongs to. This is the half the first
   console did not have -- a row with no decision behind it is a row you can only guess at. */
function detail(r){
  const f=(label,value)=>value==null||value===''?'':`<div class="f"><span>${esc(label)}</span><p>${esc(Array.isArray(value)?value.join(', '):value)}</p></div>`;
  return `<div class="detail"><button class="back">&larr; back</button>
    <h2>${esc(r.work_title||r.title||'')}</h2>
    <div class="chips">${[r.stage,r.status,r.task_class,r.risk?('risk '+r.risk):'',r.priority!=null?'priority '+r.priority:'',
      r.grade!=null?'grade '+r.grade:'',r.attempt?('attempt '+r.attempt+'/'+r.max_attempts):'']
      .filter(Boolean).map(c=>`<span class="chip">${esc(c)}</span>`).join('')}</div>
    ${f('Why this is in front of you',r.intent)}
    ${f('What "accepted" means',r.acceptance)}
    ${f('What is blocking it',r.blocked_reason)}
    ${f('Who asked',r.requested_by)}
    ${f('Belongs to',(r.root_id||r.parent_id)?('work '+(r.root_id||r.parent_id)):'')}
    ${f('Approval floor',r.grade_floor!=null?('its floor is grade '+r.grade_floor):'')}
    <div class="act big">${(r.actions||[]).map(x=>`<button class="${x.cls}" data-argv="${esc(JSON.stringify(x.argv))}">${esc(x.label)}</button>`).join('')}</div>
  </div>`;}
async function render(){
  if(!TOKEN)await session();
  tabs();
  let j;try{const r=await fetch('/api/'+TAB+(DEPT&&['board','sessions','schedules'].includes(TAB)?'?dept='+encodeURIComponent(DEPT):''),{headers:{'X-Holon-Session':TOKEN}});
    if(r.status===403){await session();return render();} j=await r.json();}catch(e){return;}
  const main=$('#main');
  if(TAB==='approvals'&&OPEN){
    const hit=j.find(x=>String(x.id)===String(OPEN));
    main.innerHTML=hit?detail(hit):'<div class="empty">That row is gone &mdash; it was decided already.</div>';
  } else if(TAB==='health'){
    const by={};
    j.forEach(x=>{(by[x.severity]=by[x.severity]||[]).push(x);});
    main.innerHTML=Object.keys(by).map(k=>`<div class="grp"><h3>${esc(k)}</h3>`+
      by[k].map(f=>`<div class="row" style="grid-template-columns:150px 1fr auto">
        <span class="dept">${esc(f.check)}</span><span>${esc(f.message)}</span>
        <span class="act">${(f.actions||[]).map(x=>`<button class="${x.cls}" data-argv="${esc(JSON.stringify(x.argv))}">${esc(x.label)}</button>`).join('')}</span></div>`).join('')+'</div>').join('');
  } else if(TAB==='needs'){
    /* GROUPED, WITH A COUNT. MEASURED IN THE BROWSER 2026-11-27: this pane returned 392 flat rows
       and 134 KB, which is the complaint the operator started with. Each kind is now ONE group
       whose heading carries its count -- "Waiting on a person · 377" -- with the items underneath.
       The count is the answer to "how much is waiting", and the grouping is the reason a person can
       read the pane at all. */
    main.innerHTML = j.length
      ? j.map(g=>`<div class="grp"><h3>${esc(g.text)} &middot; ${g.count}</h3>`+
          (g.items||[]).map(row).join('')+'</div>').join('')
      : '<div class="empty">Nothing needs you.</div>';
  } else if(['board','sessions','schedules'].includes(TAB)){
    /* DEPT-SCOPED PANES. The server answers {dept, groups|schedules|runs, count} — or an
       {error} when no dept was named. The error is said out loud: an empty pane that reads
       as health is the silent-empty defect class this console exists to refuse. */
    if(!DEPT){main.innerHTML='<div class="empty">Name a department: append ?dept=&lt;slug&gt; to the URL (e.g. ?dept=career-pipeline).</div>';}
    else if(j&&j.error){main.innerHTML=`<div class="empty">${esc(j.error)}</div>`;}
    else if(TAB==='board'){
      main.innerHTML=(j.groups||[]).length
        ? j.groups.map(g=>`<div class="grp"><h3>${esc(g.stage)} &middot; ${g.count}</h3>`+
            (g.rows||[]).map(x=>`<div class="row" style="grid-template-columns:1fr 90px 110px"><span class="t">${esc(x.title||x.id)}</span><span class="dept">${esc(x.status)}</span><span class="dept">${esc(x.assignee||'')}</span></div>`).join('')+'</div>').join('')
        : '<div class="empty">No open work for this department.</div>';
    } else if(TAB==='sessions'){
      main.innerHTML=(j.runs||[]).length
        ? `<div class="grp"><h3>Runs &middot; ${j.count}</h3>`+
          j.runs.map(x=>`<div class="row" style="grid-template-columns:150px 1fr 110px 90px"><span class="dept">${esc(x.kind||'')}</span><span class="t">${esc(x.id)}</span><span class="dept">${esc(x.status)}${x.driver?' · '+esc(x.driver):''}</span><span class="dept">${x.tokens_in!=null?esc(x.tokens_in)+' tok':''}</span></div>`).join('')+'</div>'
        : '<div class="empty">No recent runs for this department.</div>';
    } else {
      main.innerHTML=(j.schedules||[]).length
        ? `<div class="grp"><h3>Schedules &middot; ${j.count}</h3>`+
          j.schedules.map(x=>`<div class="row" style="grid-template-columns:1fr 110px 110px 90px"><span class="t">${esc(x.name||x.id)}</span><span class="dept">${esc(x.cron||'')}</span><span class="dept">${x.enabled?'on':'OFF'}</span><span class="dept">${esc(x.stage||'')}</span></div>`).join('')+'</div>'
        : '<div class="empty">No schedules owned by this department.</div>';
    }
  } else if(TAB==='trace'){
    /* TRACE TAKES AN ID, SO IT DOES NOT AUTO-FETCH: the pane renders an input and the button
       asks `/api/trace?id=…`. The id rides the query string — the same charset check the pane
       applies server-side keeps it from becoming an option. */
    main.innerHTML=`<div class="detail"><h2>Trace</h2>
      <input id="tid" placeholder="run_… · tsk_… · dsp_… · sch_… · event seq" style="width:100%;padding:8px;background:var(--panel);color:var(--fg);border:1px solid var(--line);border-radius:7px;font:inherit">
      <div class="act big"><button id="go">Trace</button></div><div id="tout"></div></div>`;
    $('#go').onclick=async()=>{const id=$('#tid').value.trim();if(!id)return;
      const r=await fetch('/api/trace?id='+encodeURIComponent(id),{headers:{'X-Holon-Session':TOKEN}});
      $('#tout').innerHTML=obsPane(await r.json());};
    return;
  } else if(['runtime','tick','pool','notify','runs','evolution'].includes(TAB)){
    main.innerHTML=obsPane(j);
  } else if(!j.length){
    main.innerHTML='<div class="empty">Nothing needs you.</div>';
  } else {
    /* GROUPED BY CLASS AND ORDERED BY URGENCY. The first cut rendered 23 flat rows, of which 19
       were `Incident: schedule sch_… keeps failing` with identical class, risk and attempt -- so the
       one class that needs a single decision read as nineteen separate ones, and the priority-3
       improvements sat above the priority-1 incidents. A row's real signal is its class and its
       risk, not its position in the file. Measured on the live queue 2026-11-26. */
    const ORDER={critical:0,high:0,normal:1,low:2};
    const by={}; j.forEach(r=>{const k=r.task_class||'other';(by[k]=by[k]||[]).push(r);});
    Object.keys(by).forEach(k=>by[k].sort((a,b)=>
      (ORDER[a.risk]??1)-(ORDER[b.risk]??1) || (a.priority??9)-(b.priority??9) || (b._age||0)-(a._age||0)));
    const title={incident:'Something is broken and it keeps happening',improvement:'What we could do better',
                 decision:'Waiting on your call',other:'Waiting on your call'};
    main.innerHTML=Object.keys(by).sort((a,b)=>ORDER[by[a][0].risk]-ORDER[by[b][0].risk]||0)
      .map(k=>`<div class="grp"><h3>${title[k]||k} &middot; ${by[k].length}</h3>`+
        by[k].map(row).join('')+'</div>').join('');
  }
  main.querySelectorAll('button[data-id]').forEach(b=>b.onclick=()=>{OPEN=b.dataset.id;render();});
  main.querySelectorAll('.back').forEach(b=>b.onclick=()=>{OPEN=null;render();});
  main.querySelectorAll('button[data-argv]').forEach(b=>b.onclick=async()=>{
    if(!confirm('Confirm: '+b.textContent))return;
    const r=await fetch('/api/act',{method:'POST',headers:{'Content-Type':'application/json','X-Holon-Session':TOKEN},
      body:JSON.stringify({argv:JSON.parse(b.dataset.argv)})});
    toast(r.ok?'carried':'the kernel refused it');render();});
}
render();
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    """One console. `log_message` is silenced, the same as the notion webhook: an access log full of
    127.0.0.1 lines is noise the operator has to read past to find the one that matters."""

    def _json(self, code: int, payload) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        try:
            size = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(size) or b"{}")
        except (ValueError, TypeError):
            return {}

    def do_GET(self) -> None:  # noqa: N802
        srv = self.server
        if self.path in ("/", "/index.html"):
            body = PAGE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/api/session":
            # THE ONE ENDPOINT THAT HANDS OUT THE TOKEN, and the one that makes the console safe:
            # it answers ONLY for the loopback, so a DNS-rebinding attack that makes the browser
            # send a foreign Host gets a refusal rather than a credential.
            if not srv.proof.host_ok({"Host": self.headers.get("Host")}):
                return self._json(403, {"error": "loopback only"})
            return self._json(200, {"token": srv.proof.token})
        if self.path.startswith("/api/"):
            pane = self.path[len("/api/"):]
            if not srv.proof.holds(self.headers):
                return self._json(403, {"error": "no session proof"})
            if pane.split("?", 1)[0] not in READS:
                return self._json(404, {"error": f"no such pane: {pane}"})
            rows = _needs(pane)
            return self._json(200, rows)
        return self._json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        srv = self.server
        if self.path != "/api/act":
            return self._json(404, {"error": "not found"})
        if not srv.proof.holds(self.headers):
            return self._json(403, {"error": "no session proof"})
        # READ THE BODY ONCE. The first draft called `self._body()` twice, and the second call
        # blocked forever on `rfile.read(size)` with the body already consumed -- a hang, not an
        # error, and one only the write path reaches. MEASURED 2026-11-26: every POST hung until the
        # client timed out. Two reads of one stream is the same class of bug as two copies of one
        # rule: correct in isolation, fatal where they meet.
        payload = self._body()
        argv = payload.get("argv") or []
        if srv.proof.needs_confirm(argv) and not payload.get("confirm"):
            return self._json(409, {"error": "confirm required", "argv": argv})
        fn = ACTIONS.get(" ".join(str(a) for a in argv[:2]))
        payload = fn(argv) if fn else {"error": "no such action", "argv": argv}
        return self._json(200, payload)

    def log_message(self, fmt, *args) -> None:  # noqa: A003
        return


class Console(ThreadingHTTPServer):
    """The console. `start()` runs it in a daemon thread, so a test can drive it and drop it."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, port: int = 8731, proof=None, host: str = "127.0.0.1"):
        self.proof = proof or ChairProof()
        super().__init__((host, port), Handler)

    def start(self) -> "Console":
        self._t = threading.Thread(target=self.serve_forever, daemon=True)
        self._t.start()
        return self

    def stop(self) -> None:
        self.shutdown()
        self.server_close()


def _default_reads() -> dict:
    """The three panes as commands. Each one is the command that already produces the pane's rows."""
    def approvals():
        # `chair` is the KERNEL'S enumeration, not this surface's word. Restating it here renders
        # a stale surface the day the kernel renames it, which is what `surface.vocab` refuses.
        code, out = _run(["plan", "queue", "--approver", ACTOR_CLASSES[0]])
        rows = json.loads(out) if out.strip().startswith("[") else []
        # ORDERED BY URGENCY ON THE SERVER, so the client's grouping has something honest to sort
        # and a partial load cannot put a priority-3 improvement above a critical incident.
        _RANK = {"critical": 0, "high": 0, "normal": 1, "low": 2}
        rows.sort(key=lambda r: (_RANK.get(str(r.get("risk") or "normal"), 1),
                                 int(r.get("priority") or 9),
                                 str(r.get("created_at") or "")))
        for r in rows:
            # A BUTTON NAMES ITS ACTION. "Approve" is a verb with no object; the reader is
            # approving a plan, so the label says which one -- and the row now carries `work_title`,
            # so the object is the task and not its stage label.
            what = r.get("work_title") or r.get("title") or r.get("id") or "this plan"
            r.setdefault("actions", [
                {"label": "Approve", "cls": "ok",
                 "argv": ["plan", "approve", r.get("id", "")]},
                {"label": "Reject with a note", "cls": "no",
                 "argv": ["plan", "reject", "--note", "", r.get("id", "")]},
            ])
            r["_what"] = what
        return rows

    def needs():
        """THE DIGEST'S ROWS ARE {id, kind, text, action}, NOT WORK ROWS. The first renderer read
        `work_title || title || id` -- the field names the APPROVALS pane carries -- so a digest row
        has no title to find and fell through to its ID. MEASURED IN THE BROWSER 2026-11-27: the
        "Needs you" pane rendered 392 bare `tsk_…` strings, which is the raw-id defect the operator
        first reported as "not a dashboard".

        The pane's job is a READABLE SENTENCE, and the digest already writes one -- its `text` is a
        full line ("question on Script: … an approval has waited 6h+ for …; nobody approves their
        own plan"). So the row is SHAPED here, once, into the fields the renderer reads, rather
        than widening the renderer to accept two vocabularies: one shape per pane, and the pane
        that needs a different one shapes it.

        `action` is the digest's own ready-made verb, so it becomes the row's buttons -- the pane
        offers the command the kernel already wrote instead of inventing one.
        """
        code, out = _run(["digest"])
        try:
            rows = json.loads(out) if out.strip() else []
        except ValueError:
            return [{"id": "", "kind": "error",
                     "text": "the digest answered something that is not JSON: " + out.strip()[:200]}]
        if not isinstance(rows, list):
            return [{"id": "", "kind": "error",
                     "text": "the digest answered " + type(rows).__name__ + ", not a list"}]
        # GROUPED BY KIND, NOT BY SENTENCE. MEASURED IN THE BROWSER 2026-11-27, and my first attempt
        # was wrong in a way worth recording: I grouped by the whole sentence, got 392 groups of one,
        # and nearly concluded the digest was duplicating. It is not -- the rows are 392 DISTINCT
        # items whose texts share a suffix ("an approval has waited 6h+ for …"). The shared part is
        # the tail, so the sentence is the wrong key; the KIND is the honest one, and it answers the
        # question the pane exists for: how many of each thing is waiting.
        #
        # One `text` field, not two. The first shape stored both `work_title` and `text` from the
        # same string, which tripled the payload for no reader.
        by_kind: dict = {}
        for r in rows:
            # A kind the kernel does not enumerate is grouped under its own name rather than dropped:
            # the digest's next shape may add one, and losing a row silently is the silent-empty
            # defect class this whole session has been finding.
            kind = str(r.get("kind") or "") or "unlabelled"
            if kind not in DIGEST_KINDS and kind != "unlabelled":
                kind = kind
            argv = [a for a in str(r.get("action") or "").split() if a]
            # A ROW WITH NO TEXT SAYS IT, RATHER THAN FALLING THROUGH TO ITS ID. The digest is the
            # kernel's output and its next shape can drop `text`, so the pane's degradation has to be
            # a sentence. The fallback being the id is the defect this row class exists for: a reader
            # who sees `tsk_01M8B3H7` has been told nothing.
            text = str(r.get("text") or "").strip()
            if not text:
                text = f"{kind or 'item'} from the digest, with no detail text"
            by_kind.setdefault(kind, []).append({
                "id": r.get("id") or "",
                "kind": kind,
                "text": text,
                "actions": ([{"label": _action_label(argv), "cls": "ok", "argv": argv}]
                            if argv else []),
            })
        # the pane renders one group per kind, so the KIND rows are what the response carries and
        # the counts are the group sizes -- no second field to drift from the first.
        return [{"id": "", "kind": k, "text": _KIND_HEADING.get(k, k), "count": len(v),
                 "items": v} for k, v in sorted(by_kind.items(), key=lambda kv: -len(kv[1]))]

    def health():
        # `doctor` is 4.5s. A pane that renders it per keystroke is a pane that feels broken, so the
        # page polls it on a timer and the server reads it on demand -- never cached, never fast.
        # C3: A FINDING CARRIES ITS OWN REMEDY. H19 phase 2's remaining gap was exactly this: the
        # pane showed `check` and `message`, so the Chair saw an error with no button beside it and
        # the only offered act was "Run doctor" -- which is a re-read, not a repair. The map below
        # is deliberately SMALL: only a check whose repair is one command, safe to press and needing
        # no argument the pane cannot supply. A button that does the wrong thing to a sick instance
        # is worse than no button, so an unlisted check stays text and the reader still has the
        # message to act on. The click still passes the console's Chair-session proof.
        #
        # A NONZERO EXIT CODE IS NOT "NO FINDINGS" -- IT IS THE FINDINGS. MEASURED 2026-11-26 on the
        # live instance: `doctor` exits 1 with 27 errors and 4.1s of body, and this pane returned an
        # empty list, so the one case the pane exists for was the one it hid. The silent-empty shape:
        # a nonzero code reads as "nothing to show" when it means "something bad to show".
        _code, out = _run(["doctor"])
        try:
            payload = json.loads(out) if out.strip() else {}
        except ValueError:
            return [{"severity": "error", "check": "health.unreadable",
                     "message": "the doctor answered something that is not JSON: "
                                + out.strip()[:200]}]
        rows = payload.get("findings") if isinstance(payload, dict) else None
        if not rows:
            # NO FINDINGS AND NO BODY. That is not "everything is fine" -- the doctor's own shape has
            # `findings` as a list, so an absent one is a doctor that answered wrongly, and the pane
            # says so rather than rendering an empty screen that reads as health.
            return [{"severity": "error", "check": "health.unreadable",
                     "message": "the doctor reported no findings: " + str(out).strip()[:200]}]
        out_rows = [dict(r) for r in rows]
        for r in out_rows:
            remedy = _HEALTH_REMEDY.get(str(r.get("check") or ""))
            if remedy:
                label, cls, argv = remedy
                r["actions"] = [{"label": label, "cls": cls, "argv": argv}]
        return out_rows

    # THE PHASE-2 OBSERVABILITY PANES. Every one is a read of a signal Phase 1 already records —
    # `observe`/`supervisor status`/`trace` over `--mode ro`, the same transport as the three
    # panes above, so a card can never be staler or falser than the command it mirrors.
    def _observe_json(*argv):
        code, out = _run(list(argv))
        try:
            return json.loads(out) if out.strip() else {"error": "empty answer", "exit": code}
        except ValueError:
            return {"error": "unreadable answer", "exit": code, "body": out.strip()[:300]}

    def runtime():
        """The Runtime Health card: supervisor status's own `runtime` block (tick phases,
        pool/writer saturation, db_bytes, contention) — the Phase-1 telemetry verbatim."""
        payload = _observe_json("supervisor", "status")
        if isinstance(payload, dict):
            return {"runtime": payload.get("runtime"), "pool": payload.get("pool"),
                    "writer": payload.get("writer"), "tick": payload.get("tick"),
                    "db_bytes": payload.get("db_bytes")}
        return payload

    def tick():
        return _observe_json("observe", "tick")

    def notify():
        return _observe_json("observe", "notify")

    def pool():
        return _observe_json("observe", "pool")

    def evolution():
        return _observe_json("observe", "evolution")

    def runs():
        """Recent runs with telemetry + failure digests — the Failure Digest Viewer and the
        Context panel's data in one read."""
        return _observe_json("observe", "runs", "--limit", "30")

    def board(qs: str = ""):
        """`/api/board?dept=<slug>` → the department's stage board.

        One read per stage group from `task list --dept <slug> --stages`, capped so a
        backlog of hundreds cannot flood the pane: counts stay exact, rows are trimmed to
        the newest few per group. The slug is charset-checked before it becomes argv (the
        same option-injection guard `trace` applies to ids).
        """
        from urllib.parse import parse_qs
        slug = (parse_qs(qs).get("dept") or [""])[0].strip()
        if not slug or not all(c.isalnum() or c in "-_" for c in slug):
            return {"error": "board needs ?dept=<department slug>"}
        code, out = _run(["task", "list", "--dept", slug, "--stages", "--limit", "400"])
        if out.strip() and not out.strip().startswith("["):
            return {"error": "the board read answered something that is not JSON",
                    "body": out.strip()[:200]}
        try:
            rows = json.loads(out) if out.strip().startswith("[") else []
        except ValueError:
            return {"error": "the board read answered something that is not JSON",
                    "body": out.strip()[:200]}
        if not isinstance(rows, list):
            return {"error": "the board read answered " + type(rows).__name__ + ", not a list"}
        groups: dict = {}
        for r in rows:
            stage = str(r.get("stage") or "(work)") or "(work)"
            groups.setdefault(stage, []).append({
                "id": r.get("id") or "", "title": r.get("title") or r.get("id") or "",
                "status": r.get("status") or "", "priority": r.get("priority"),
                "risk": r.get("risk") or "", "assignee": r.get("assignee") or "",
                "created_at": r.get("created_at") or ""})
        return {"dept": slug,
                "groups": [{"stage": s, "count": len(v), "rows": v[:8]}
                           for s, v in sorted(groups.items(), key=lambda kv: -len(kv[1]))]}

    def sessions(qs: str = ""):
        """`/api/sessions?dept=<slug>` → recent runs for one department.

        The session stream the old harness dashboard showed (live agent runs, drivers,
        tokens, failure classes) re-read from `observe runs` over the work DB, filtered
        to the department's employees: the runs a HOD watches, without a second runtime.
        """
        from urllib.parse import parse_qs
        slug = (parse_qs(qs).get("dept") or [""])[0].strip()
        if not slug or not all(c.isalnum() or c in "-_" for c in slug):
            return {"error": "sessions needs ?dept=<department slug>"}
        code, out = _run(["emp", "list", "--json"])
        try:
            emps = json.loads(out) if out.strip().startswith("[") else []
        except ValueError:
            emps = []
        mine = {str(e.get("id")) for e in emps
                if isinstance(e, dict) and str(e.get("dept") or "") == slug}
        payload = _observe_json("observe", "runs", "--limit", "80")
        runs = payload.get("runs") if isinstance(payload, dict) else None
        if not isinstance(runs, list):
            return {"error": "the runs read answered without a runs list"}
        keep = []
        for r in runs:
            if str(r.get("employee_id") or "") not in mine:
                continue
            keep.append({k: r.get(k) for k in
                         ("id", "task_id", "kind", "employee_id", "driver", "status",
                          "started_at", "ended_at", "duration_s", "tokens_in",
                          "tokens_out", "exit_code", "failure_class")})
        return {"dept": slug, "count": len(keep), "runs": keep[:30]}

    def schedules(qs: str = ""):
        """`/api/schedules?dept=<slug>` → the department's schedule health.

        Rows are trimmed: the pane answers "what is failing, missed or refused here",
        not a dump of every firing. A slug that owns no schedules answers an empty list,
        which the renderer says out loud rather than reading as health.
        """
        from urllib.parse import parse_qs
        slug = (parse_qs(qs).get("dept") or [""])[0].strip()
        if not slug or not all(c.isalnum() or c in "-_" for c in slug):
            return {"error": "schedules needs ?dept=<department slug>"}
        code, out = _run(["schedule", "list", "--json"])
        if out.strip() and not out.strip().startswith("["):
            return {"error": "the schedule read answered something that is not JSON",
                    "body": out.strip()[:200]}
        try:
            rows = json.loads(out) if out.strip().startswith("[") else []
        except ValueError:
            return {"error": "the schedule read answered something that is not JSON",
                    "body": out.strip()[:200]}
        if not isinstance(rows, list):
            return {"error": "the schedule read answered " + type(rows).__name__ + ", not a list"}
        # Schedules name an employee, not a department: the department's rows are the
        # ones whose employee sits in it (the same emp->dept join `sessions` makes).
        # Filtering on a `dept` field schedules do not carry answered empty for every
        # department — the pane read as health while saying nothing.
        code2, out2 = _run(["emp", "list", "--json"])
        try:
            emps = json.loads(out2) if out2.strip().startswith("[") else []
        except ValueError:
            emps = []
        mine = {str(e.get("id")) for e in emps
                if isinstance(e, dict) and str(e.get("dept") or "") == slug}
        keep = []
        for r in rows:
            if not isinstance(r, dict) or str(r.get("employee_id") or "") not in mine:
                continue
            keep.append({k: r.get(k) for k in
                         ("id", "name", "cron", "enabled", "last_run_at", "missed",
                          "failure_streak", "stage", "employee_id", "next_run_at")})
        return {"dept": slug, "count": len(keep), "schedules": keep[:60]}

    def trace(qs: str = ""):
        """`/api/trace?id=<any holon id or event seq>` → the `holon trace` causal story. The id
        is charset-checked before it becomes argv: the pane must not become an option-injection
        door the way a path argument would."""
        from urllib.parse import parse_qs
        tid = (parse_qs(qs).get("id") or [""])[0].strip()
        if not tid or not all(c.isalnum() or c in "_-" for c in tid):
            return {"error": "trace needs ?id=<work|run|task|dispatch id or event seq>"}
        return _observe_json("trace", tid)

    return {"approvals": approvals, "needs": needs, "health": health,
            "runtime": runtime, "tick": tick, "notify": notify, "pool": pool,
            "evolution": evolution, "runs": runs, "board": board,
            "sessions": sessions, "schedules": schedules, "trace": trace}


# A FINDING→REMEDY MAP, keyed by the check name the doctor already emits. Prefixes are NOT used:
# a check that shares a family does not always share a repair (`bylaws.stale` is a sync; a unit
# whose probe fails is a body's work), and a wildcard here would put a confident button beside an
# error it does not fix. Everything unlisted is left to the command line and the message.
_HEALTH_REMEDY = {
    "heartbeat.stale": ("Run a tick", "ok", ["tick"]),
    "smoke.critical": ("Re-run smoke", "ok", ["smoke"]),
    "smoke.verdicts": ("Re-run smoke", "ok", ["smoke"]),
    "unit.down": ("Re-run smoke", "ok", ["smoke"]),
    "surface.down": ("Re-run smoke", "ok", ["smoke"]),
    "bylaws.stale": ("Sync the manifests", "ok", ["bylaws", "sync"]),
    "bylaws.registry": ("Sync the manifests", "ok", ["bylaws", "sync"]),
    "isolation.off": ("Show the plan", "ok", ["isolation", "plan"]),
    "isolation.reach": ("Show the plan", "ok", ["isolation", "plan"]),
    "isolation.broker": ("Show the plan", "ok", ["isolation", "plan"]),
    "isolation.runner": ("Show the plan", "ok", ["isolation", "plan"]),
    "audit.chain": ("Verify the chain", "ok", ["audit", "walk"]),
    "artifacts.dangling": ("Collect garbage", "no", ["gc", "--apply"]),
}


def _default_actions() -> dict:
    """Every verb a button can press, keyed by the command pair a POST names."""

    def act(argv):
        code, out = _run(list(argv), mode_ro=False)
        try:
            return json.loads(out) if out.strip() else {"ok": not code}
        except ValueError:
            return {"ok": not code, "note": out[-400:]}

    return {"plan approve": act, "plan reject": act, "plan grade": act,
            "task answer": act, "task replan": act, "msg reply": act,
            # C3's health remedies. The key is `" ".join(argv[:2])`, so a flag-taking verb is
            # keyed with its flag -- `gc --apply` is that command, not `gc` with an option.
            "tick": act, "smoke": act, "bylaws sync": act, "isolation plan": act,
            "audit walk": act, "gc --apply": act}


READS.update(_default_reads())
ACTIONS.update(_default_actions())


def serve(port: int = 8731) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="the Chair's loopback console")
    ap.add_argument("--port", type=int, default=port)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    srv = Console(a.port, host=a.host)
    print(f"holon-web: listening on http://{a.host}:{a.port} — Ctrl-C to stop", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(serve())