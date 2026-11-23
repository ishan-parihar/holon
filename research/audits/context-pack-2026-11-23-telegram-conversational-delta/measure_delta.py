#!/usr/bin/env python3
"""Re-derive every figure in this round's pack, from the live tree and the live wire.

The reviewer has no session history, so a number it cannot re-derive is a claim. Run this from
the repository root:

    python3 research/audits/context-pack-2026-11-23-telegram-conversational-delta/measure_delta.py

It prints one block per pack section. Nothing is written; the only network calls are two
read-only Telegram probes (`getMe`, `getUpdates?offset=-1`), which peek without consuming.
No token value is printed, by design.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ADAPTER = ROOT / "adapters" / "telegram" / "holon_telegram.py"
RENDER = ROOT / "adapters" / "telegram" / "render.py"


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def section(title: str) -> None:
    print(f"\n=== {title} ===")


def main() -> int:
    src = ADAPTER.read_text()
    rsrc = RENDER.read_text()
    ht = load("delta_ht", ADAPTER)

    section("1. the two bots, and whether anything is polling (E-EVIDENCE §1)")
    tokens = {}
    cfg_path = Path.home() / ".config" / "holon" / "telegram.json"
    if cfg_path.exists():
        tokens["A"] = json.loads(cfg_path.read_text()).get("bot_token")
    op = Path.home() / ".operant" / "operant.toml"
    if op.exists():
        for line in op.read_text().splitlines():
            if line.strip().startswith("telegram_token"):
                tokens["B"] = line.split("=", 1)[1].strip().strip('"')
    for label, tok in sorted(tokens.items()):
        if not tok:
            print(f"  bot {label}: no token resolved")
            continue
        try:
            me = json.loads(urllib.request.urlopen(
                urllib.request.Request(f"https://api.telegram.org/bot{tok}/getMe"),
                timeout=8).read())["result"]
            peek = (f"https://api.telegram.org/bot{tok}/getUpdates?"
                    + urllib.parse.urlencode({"offset": -1, "limit": 1, "timeout": 0}))
            try:
                got = json.loads(urllib.request.urlopen(
                    urllib.request.Request(peek), timeout=8).read())
                poll = "free (NO consumer)" if got.get("ok") else f"code {got.get('error_code')}"
            except urllib.error.HTTPError as e:
                poll = f"code {e.code} (a consumer holds it)" if e.code == 409 else f"code {e.code}"
            print(f"  bot {label}: @{me.get('username')} ({me.get('first_name')!r}) "
                  f"id={me.get('id')} poller={poll}")
        except Exception as e:                                  # noqa: BLE001
            print(f"  bot {label}: probe failed: {type(e).__name__}")

    section("2. the offset and the heartbeat, i.e. was a serve running (E-EVIDENCE §2)")
    home = Path(os.environ.get("HOLON_HOME") or Path.home() / "holon")
    for name in ("telegram-offset", "telegram-heartbeat"):
        p = home / name
        if p.exists():
            age = (ht.time.time() - p.stat().st_mtime) / 3600
            print(f"  {name}: present, {age:.1f} h old")
        else:
            print(f"  {name}: ABSENT")
    for f in (ADAPTER, RENDER):
        print(f"  {f.name} mtime: {f.stat().st_mtime:.0f}")

    section("3. the conversational surface, counted (E-EVIDENCE §3)")
    print("  slash commands:", sorted(set(re.findall(r'"(/[a-z]+)"', src))))
    print("  nav destinations:", sorted(set(re.findall(r'"(nav:[a-z]+)"', rsrc))))
    print("  act verbs:", sorted(set(re.findall(r'"(act:[a-z]+):', rsrc))))
    print("  open verbs:", sorted(set(re.findall(r'"(open:[a-z]+):', rsrc))))
    print("  screens:", sorted(set(re.findall(r'"(home|inbox|incidents|approvals|item|'
                                              r'people|health)":\s*_screen_', rsrc))))
    hits = [(i, l) for i, l in enumerate(src.split("\n"), 1)
            if re.search(r"classifier|llm|complete\(|anthropic|openai|gemini", l, re.I)
            and not l.lstrip().startswith("#")]
    print(f"  model-call candidates: {len(hits)}")
    for i, l in hits:
        print(f"    {i}: {l.strip()[:90]}")

    section("4. the caps (E-EVIDENCE §6)")
    for name in ("MAX_ROWS", "SUBJECT_CHARS", "MAX_MESSAGE_CHARS", "ITEM_CHARS",
                 "_LINE_CHARS", "MAX_BUTTONS", "MAX_CALLBACK_BYTES"):
        m = re.search(rf"^{name} = (\d+)", rsrc, re.M)
        print(f"  {name:20} {m.group(1) if m else '?'}")

    section("5. the eye button's labels (E-EVIDENCE §7)")
    # three call sites, read as written: two labels are a bare glyph, one is a word
    for i, line in enumerate(rsrc.split("\n"), 1):
        if "act:show:" not in line:
            continue
        inner = line.split("_button(", 1)[1]
        depth, at = 0, None
        for j, ch in enumerate(inner):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == "," and depth == 0:
                at = j
                break
        label = inner[:at].strip() if at is not None else inner.strip()
        print(f"  line {i}: label={label} -> act:show")

    section("6. the keyboard semantics, as the wire behaves (E-EVIDENCE §5)")
    edit = src.split("def _edit(", 1)[1].split("\n    def ", 1)[0]
    print(f"  _edit redirects a None keyboard to the nav: "
          f"{'_render._nav_rows() if keys is None else keys' in edit}")
    print(f"  _edit always sends reply_markup:            "
          f"{'payload["reply_markup"] = {"inline_keyboard": rows}' in edit}")
    print(f"  _edit docstring claims \"leaves its keyboard alone\": "
          f"{'leaves its keyboard alone' in edit}")
    print(f"  _edit callers that pass keys explicitly:    "
          f"{len(re.findall(r'self\._edit\(', src))}")

    section("7. the kernel-reply seam (E-EVIDENCE §4)")
    print(f"  render.human exists: {'def human(' in rsrc}")
    print(f"  /msg uses it:        {'_render.human(self.k.run(\"msg\", \"reply\"' in src}")
    print(f"  typed answer uses it: "
          f"{'_render.human(self.k.run(\"msg\", \"reply\", wait[\"id\"]' in src}")

    section("8. sizes")
    print(f"  holon_telegram.py: {len(src.splitlines())} lines, {len(src.encode())} B")
    print(f"  render.py:         {len(rsrc.splitlines())} lines, {len(rsrc.encode())} B")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())