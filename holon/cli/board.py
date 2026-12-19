"""`holon board` commands: immutable Boardroom Packs, prompts & Chair rulings.

Thin L4 CLI wiring delegating to `holon.planes.governance.board` (L3).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from holon.cli._core import _out, arg, command
from holon.planes.governance import board


def _emit(args, payload: Any, fmt: str, text_lines: list[str]) -> int:
    text = json.dumps(payload, indent=2, sort_keys=True) if fmt == "json" else "\n".join(text_lines)
    _out(args, payload, text)
    return 0


@command(
    "board pack",
    "any",
    "compile an immutable Boardroom Pack snapshot under holding/board/packs/<BP-YYYY-WNN>/",
    arg("--pack-id", dest="pack_id", default=None, help="override base pack ID"),
    arg("--budget", dest="budget", type=int, default=24000, help="max chars for BOARD_PACK.md"),
    arg("--format", dest="fmt", choices=("text", "json", "md"), default="text", help="output format"),
    mutates=True,
)
def cmd_board_pack(args, k):
    home = Path(k.home.root)
    res = board.generate_board_pack(
        home,
        pack_id=args.pack_id,
        budget_chars=args.budget,
        write_files=True,
    )
    if args.fmt == "md":
        _out(args, res["board_pack"], res["markdown"].rstrip())
        return 0
    lines = [
        f"pack_id={res['pack_id']}",
        f"pack_dir={res['pack_dir']}",
        f"markdown_chars={res['board_pack']['markdown_chars']}",
        f"pending_decisions={res['board_pack']['scorecard']['pending_decisions']}",
        f"overall_alignment={res['board_pack']['scorecard']['overall_alignment']}",
    ]
    return _emit(args, res["board_pack"], args.fmt, lines)


@command(
    "board list",
    "any",
    "list generated Boardroom Packs (newest first, read-only)",
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=False,
    readonly=True,
)
def cmd_board_list(args, k):
    packs = board.list_board_packs(Path(k.home.root))
    lines = [
        f"{p['pack_id']}  {p['generated_at']}  align={p['overall_alignment']}  decisions={p['pending_decisions']}"
        for p in packs
    ] or ["no board packs found"]
    return _emit(args, {"packs": packs}, args.fmt, lines)


@command(
    "board show",
    "any",
    "show one immutable Boardroom Pack (read-only)",
    arg("pack_id", help="board pack ID (e.g. BP-2026-W51)"),
    arg("--format", dest="fmt", choices=("md", "json"), default="md", help="output format"),
    mutates=False,
    readonly=True,
)
def cmd_board_show(args, k):
    loaded = board.load_board_pack(Path(k.home.root), args.pack_id)
    if args.fmt == "json":
        _out(args, loaded["board_pack"], json.dumps(loaded["board_pack"], indent=2, sort_keys=True))
    else:
        _out(args, loaded["board_pack"], loaded["markdown"].rstrip())
    return 0


@command(
    "board prompt",
    "any",
    "render the cold-start Boardroom session prompt for one pack (read-only)",
    arg("pack_id", help="board pack ID"),
    arg("--minutes-tail", dest="minutes_tail", type=int, default=25, help="prior BOARD_MINUTES.md tail lines"),
    mutates=False,
    readonly=True,
)
def cmd_board_prompt(args, k):
    loaded = board.load_board_pack(Path(k.home.root), args.pack_id)
    prompt = board.render_boardroom_prompt(loaded["pack_dir"], minutes_tail_lines=args.minutes_tail)
    _out(args, {"pack_id": args.pack_id, "prompt": prompt}, prompt.rstrip())
    return 0


@command(
    "board decide",
    "chair",
    "record a Chair/Board decision on a pack decision item (approve, defer, reject, or amend)",
    arg("pack_id", help="board pack ID"),
    arg("item_id", help="decision item ID (e.g. D-01)"),
    arg("decision", choices=("approve", "defer", "reject", "amend"), help="ruling"),
    arg("note", help="rationale recorded in decisions.jsonl and BOARD_MINUTES.md"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=True,
)
def cmd_board_decide(args, k):
    rec = board.record_board_decision(
        Path(k.home.root),
        args.pack_id,
        args.item_id,
        args.decision,
        args.note,
        actor_altitude="chair",
    )
    lines = [
        f"recorded {rec['pack_id']} {rec['item_id']} -> {rec['decision']} ({rec['record_hash'][:12]})",
    ]
    return _emit(args, rec, args.fmt, lines)
