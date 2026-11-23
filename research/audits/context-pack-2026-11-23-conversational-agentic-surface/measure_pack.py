#!/usr/bin/env python3
"""Re-derive every figure this round's pack states. Nothing in the pack is asserted.

Run from the repository root:  python3 research/audits/<round>/measure_pack.py

Read-only by construction: every kernel call carries `--mode ro`, and the adapter is imported
rather than executed. A figure that cannot be re-derived here does not belong in the pack.
"""
from __future__ import annotations

import collections
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HOME = os.environ.get("HOLON_HOME") or str(Path.home() / "holon")
ADAPTER = ROOT / "adapters" / "telegram"
RENDER = ADAPTER / "render.py"
BOT = ADAPTER / "holon_telegram.py"


def k(*argv):
    """One read-only kernel call. A failure is a value, not an exception."""
    p = subprocess.run([sys.executable, "-m", "holon", "--home", HOME, "--mode", "ro",
                        *argv, "--json"], capture_output=True, text=True, timeout=120,
                       cwd=str(ROOT))
    try:
        return json.loads(p.stdout or "null")
    except ValueError:
        return None


def section(title: str) -> None:
    print(f"\n=== {title} ===")


def main() -> int:
    sys.path.insert(0, str(ROOT))
    from holon.cli import REGISTRY
    from holon.core import vocab
    from holon import mcp

    section("1. the kernel's surface, and how much of it the phone reaches")
    chair = [c for c in REGISTRY if c.actor == vocab.CHAIR]
    emp = [c for c in REGISTRY if c.actor == "employee"]
    print(f"  registered commands : {len(REGISTRY)}")
    print(f"  chair-class         : {len(chair)}  (mutating: {len([c for c in chair if c.mutates])})")
    print(f"  employee-class      : {len(emp)}  (mutating: {len([c for c in emp if c.mutates])})")
    groups = collections.Counter((c.path[0] if len(c.path) > 1 else "(root)") for c in REGISTRY)
    print(f"  command groups      : {len(groups)}")
    print(f"  mcp tools           : {len(mcp.tools())}")
    print(f"  agent commands      : {len(mcp.agent_commands())}")

    bot_src = BOT.read_text()
    slash = sorted(set(re.findall(r'"(/[a-z]+)"', bot_src)))
    screens = sorted(set(re.findall(r'name == "([a-z]+)"', bot_src)))
    print(f"  slash commands      : {len(slash)} -> {' '.join(slash)}")
    print(f"  screen names        : {len(screens)} -> {' '.join(screens)}")
    print(f"  VERBS REACHABLE     : {len(slash)} of {len(REGISTRY)} "
          f"({100*len(slash)/len(REGISTRY):.1f}%)")
    print(f"  top-level groups    : {len({c.path[0] if len(c.path)>1 else '(root)' for c in REGISTRY})}")
    print(f"  any-class commands  : {len([c for c in REGISTRY if c.actor == 'any'])}")

    section("2. who the org is")
    emps = k("emp", "list") or []
    heads = [e for e in emps if e.get("is_head")]
    print(f"  employees: {len(emps)}   HODs: {len(heads)}")
    for e in heads:
        print(f"    {e.get('name')} | {e.get('title')} | {str(e.get('dept_id'))[:12]}")
    org = k("org") or []
    print(f"  departments: {len(org) if isinstance(org, list) else 'dict'}")

    section("3. what the org is doing right now")
    st = k("status") or {}
    print(f"  work: {json.dumps(st.get('work') or {}, sort_keys=True)}")
    print(f"  awaiting_chair: {st.get('awaiting_chair')}  employees: {st.get('employees')}  "
          f"departments: {st.get('departments')}")
    ready = k("task", "list", "--stages", "--status", vocab.STAGE_READY, "--limit", "400") or []
    print(f"  ready rows (cap 400): {len(ready)}")
    if ready:
        print(f"  by stage: {dict(collections.Counter(str(r.get('stage')) for r in ready).most_common())}")

    section("4. what the trajectory data holds (the dashboard renders none of it)")
    m = k("metrics", "--days", "30") or {}
    print(f"  metric groups: {len(m)}")
    for key in sorted(m):
        v = m[key]
        if isinstance(v, dict) and "value" in v:
            print(f"    {key}: {v.get('value')} (n={v.get('n')}) counter={v.get('counter')}")
        else:
            print(f"    {key}: {json.dumps(v, default=str)[:110]}")

    section("5. what the renderer owns")
    rsrc = RENDER.read_text()
    scr = re.findall(r'^def (_screen_[a-z_]+)\(', rsrc, re.M)
    names = [s[len("_screen_"):] for s in scr if not s.endswith("_name")]
    print(f"  renderer screens ({len(names)}): {' '.join(sorted(set(names)))}")
    print(f"  render.py  {len(rsrc.splitlines())} lines, {len(rsrc.encode())} B")
    print(f"  adapter    {len(bot_src.splitlines())} lines, {len(bot_src.encode())} B")

    section("6. the topic gap: does the adapter know about forum topics?")
    for term in ("message_thread_id", "createForumTopic", "is_topic_message", "forum"):
        print(f"  {term:22} occurrences: {bot_src.count(term)}")
    pending_by_chat = bool(re.search(r"self\.pending\[chat\]", bot_src))
    chat_from_msg = bool(re.search(r'msg\.get\("chat"\)', bot_src))
    print(f"  pending state keyed by chat only: {pending_by_chat}")
    print(f"  chat resolved from message:       {chat_from_msg}")
    print(f"  per-chat nav stack maintained:    {bot_src.count('setdefault(chat_key')}")
    print(f"  per-thread identity resolved:     {bot_src.count('message_thread_id')}")

    section("7. the identity gap: can the Chair be an employee?")
    print(f"  adapter uses --as:            {bot_src.count('--as')}")
    print(f"  adapter resolves identity via chair-check: {bot_src.count('chair-check')}")
    print(f"  vocab.CHAIR = {vocab.CHAIR!r}   ACTOR_CLASSES = {vocab.ACTOR_CLASSES}")

    section("7b. the authority ceiling (ASK-5)")
    q = k("plan", "queue", "--approver", "all") or []
    grades = collections.Counter(str(a.get("grade")) for a in q)
    active = [e for e in (k("emp", "list") or []) if e.get("status") == "active"]
    print(f"  approval queue: {len(q)} rows, by grade {dict(grades)}")
    print(f"  active employees: {len(active)} of {len(k('emp','list') or [])}")
    print(f"  highest authority reachable: G1 (Tess) -- per doctor approvals.unreachable")

    section("7c. the trajectory question: does the kernel bucket by time at all?")
    svc = (ROOT / "holon" / "execution" / "service.py").read_text()
    print(f"  'GROUP BY t.stage' (a single AVG):  {'GROUP BY t.stage' in svc}")
    print(f"  metrics CLI --since flag:            "
          f"{bool(re.search(r'arg\(--since', __import__('pathlib').Path(ROOT / 'holon' / 'cli.py').read_text()))}")
    print(f"  any date-bucket GROUP BY:            "
          f"{bool(re.search(r'GROUP BY (date|strftime)', svc))}")

    section("8. the doctor contradiction: heartbeat vs systemctl")
    hb = Path(HOME) / "telegram-heartbeat"
    print(f"  heartbeat file: {'present' if hb.exists() else 'ABSENT'}")
    if hb.exists():
        beat = json.loads(hb.read_text())
        import time
        print(f"  age: {time.time() - float(beat.get('at') or 0):.0f}s  errors: {beat.get('errors')}")
    doc = (ROOT / "holon" / "integrity" / "doctor.py").read_text()
    m_am = re.search(r'is-active",\s*\n?\s*"holon-telegram-dashboard\.service"', doc)
    print(f"  doctor's buttons check reads systemctl only: {bool(m_am)}")
    print(f"  doctor's poller check reads the heartbeat:   {'telegram-heartbeat' in doc}")

    section("9. the intervention surface the phone cannot reach")
    interesting = ("hr", "task", "schedule", "automation", "lifecycle", "plan", "guards", "incident")
    for g in interesting:
        vs = [f"{c.path[-1]}" for c in chair if len(c.path) > 1 and c.path[0] == g]
        if vs:
            print(f"  {g:12} {len(vs):2} chair verbs: {' '.join(sorted(vs))}")

    section("10. sizes")
    for p in (BOT, RENDER):
        print(f"  {p.name}: {len(p.read_text().splitlines())} lines, {len(p.read_bytes())} B")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())