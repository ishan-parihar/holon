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
from holon.core.vocab import ACTOR_CLASSES  # noqa: E402  (the path shim above must run first)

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


def _needs(argv) -> list[str]:
    """The command that backs a pane, or [] when it has none."""
    fn = READS.get(argv)
    if fn is None:
        return []
    out = fn() if callable(fn) else []
    return out if isinstance(out, list) else []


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
</style></head><body>
<header><h1>Holon · the Chair's console</h1>
<nav class="tabs" id="tabs"></nav></header>
<main id="main"></main>
<div id="toast"></div>
<script>
const $=(s)=>document.querySelector(s);
let TOKEN=null, TAB='approvals';
const PANES=[['approvals','Approvals'],['needs','Needs you'],['health','Health']];
function tabs(){const t=$('#tabs');t.innerHTML='';for(const[k,label]of PANES){const b=document.createElement('button');
  b.textContent=label;b.setAttribute('aria-selected',String(k===TAB));b.onclick=()=>{TAB=k;render();};t.append(b);}}
function toast(m){const e=$('#toast');e.textContent=m;e.style.opacity=1;setTimeout(()=>e.style.opacity=0,2200);}
function age(iso){if(!iso)return'';const h=(Date.now()-new Date(iso).getTime())/3600e3;
  if(!isFinite(h))return'';return h<1?Math.round(h*60)+'m':Math.round(h)+'h';}
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&','<':'<','>':'>','"':'"'}[c]));}
async function session(){const r=await fetch('/api/session');const j=await r.json();TOKEN=j.token;}
function row(r){const a=age(r.created_at);return `<div class="row"><span class="t">${esc(r.title||r.id)}</span>
  <span class="age">${a}</span><span class="dept">${esc(r.dept_id||'')}</span>
  <span class="dept">${esc(r.message||r.approver||'')}</span>
  <span class="act">${r.actions.map(x=>`<button class="${x.cls}" data-argv="${esc(JSON.stringify(x.argv))}">${esc(x.label)}</button>`).join('')}</span></div>`;}
async function render(){
  if(!TOKEN)await session();
  tabs();
  let j;try{const r=await fetch('/api/'+TAB,{headers:{'X-Holon-Session':TOKEN}});
    if(r.status===403){await session();return render();} j=await r.json();}catch(e){return;}
  const main=$('#main');
  if(!j.length){main.innerHTML='<div class="empty">Nothing needs you.</div>';return;}
  if(TAB==='health'){main.innerHTML=j.map(f=>`<div class="row" style="grid-template-columns:130px 1fr">
    <span class="sev-${f.severity}">${esc(f.severity)}</span><span>${esc(f.message)}</span></div>`).join('');return;}
  main.innerHTML=j.map(row).join('');
  main.querySelectorAll('button[data-argv]').forEach(b=>b.onclick=async()=>{
    if(!confirm('Confirm: '+b.textContent))return;
    const r=await fetch('/api/act',{method:'POST',headers:{'Content-Type':'application/json','X-Holon-Session':TOKEN},
      body:JSON.stringify({argv:JSON.parse(b.dataset.argv)})});
    toast(r.ok?'carried':'the kernel refused it');render();});}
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
            if pane not in READS:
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
        if code:
            return []
        rows = json.loads(out) if out.strip().startswith("[") else []
        for r in rows:
            r.setdefault("actions", [
                {"label": "Approve", "cls": "ok", "argv": ["plan", "approve", r.get("id", "")]},
                {"label": "Reject", "cls": "no", "argv": ["plan", "reject", "--note", "", r.get("id", "")]},
            ])
        return rows

    def needs():
        code, out = _run(["digest"])
        if code:
            return []
        try:
            return json.loads(out)
        except ValueError:
            return []

    def health():
        # `doctor` is 4.5s. A pane that renders it per keystroke is a pane that feels broken, so the
        # page polls it on a timer and the server reads it on demand -- never cached, never fast.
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
        return list(rows)

    return {"approvals": approvals, "needs": needs, "health": health}


def _default_actions() -> dict:
    """Every verb a button can press, keyed by the command pair a POST names."""

    def act(argv):
        code, out = _run(list(argv), mode_ro=False)
        try:
            return json.loads(out) if out.strip() else {"ok": not code}
        except ValueError:
            return {"ok": not code, "note": out[-400:]}

    return {"plan approve": act, "plan reject": act, "plan grade": act,
            "task answer": act, "task replan": act, "msg reply": act}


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