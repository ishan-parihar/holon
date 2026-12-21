"""`holon board` commands: immutable Boardroom Packs, prompts & Chair rulings.

Thin L4 CLI wiring delegating to `holon.planes.governance.board` (L3).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from holon.cli._core import UsageError, _out, arg, command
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


# ── Board promotion of genome v3 objectives (Sprint 4, Task 4.4) ────────────
# The verb itself lives in `holon.ux.board_ops.promote_objective` — ONE
# canonical implementation shared with the web `/api/v1/act` token
# `board.promote_objective` (C-08). The names below stay importable for
# compatibility; `_parse_objective_ref` keeps its UsageError (exit 2) shape.
from holon.ux.board_ops import (  # noqa: E402,F401
    ObjectivePromoteError, _objective_gate, _rewrite_objective_state,
    parse_objective_ref, promote_objective,
)


def _parse_objective_ref(ref: str) -> tuple[str, str]:
    try:
        return parse_objective_ref(ref)
    except ObjectivePromoteError as e:
        raise UsageError(str(e)) from e


@command(
    "board promote-objective",
    "chair",
    "promote a draft OB-* objective to approved or active after the SMART/"
    "first-principles/inversion gate passes; writes board_approval_ref + a "
    "History ledger entry, commits the record and emits a hash-chained event "
    "(Chair ONLY — employee/hod/ceo principals get exit 4)",
    arg("objective_ref", help="<scope>:<OB-id>, e.g. holding:OB-001 or venture:oss-growth:OB-001"),
    arg("--to", dest="to_state", choices=("approved", "active"), default="approved",
        help="target state (default approved)"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=True,
)
def cmd_board_promote_objective(args, k):
    home = Path(k.home.root)
    try:
        result = promote_objective(
            home, args.objective_ref, args.to_state,
            kernel=k, surface="cli board promote-objective")
    except ObjectivePromoteError as e:
        if e.kind == "usage":
            raise UsageError(str(e)) from e
        raise
    if not result.get("promoted"):
        blockers = result.get("blockers") or []
        warnings = result.get("warnings") or []
        _out(args, result, "promotion REFUSED (fail-closed):\n" + "\n".join(
            f"  - {b}" for b in blockers) + ("\n  warnings:\n" + "\n".join(
                f"    ! {w}" for w in warnings) if warnings else ""))
        return 1
    payload = {"objective": result["objective"], "path": result["path"],
               "from": result["from"], "to": result["to"],
               "board_approval_ref": result["board_approval_ref"],
               "promoted": True, "warnings": result["warnings"],
               "git": result.get("git")}
    approval_ref = result["board_approval_ref"]
    lines = [f"{result['objective']}: {result['from']} -> {result['to']}  ref={approval_ref}",
             f"  {result['path']}"] + [f"  ! {w}" for w in result["warnings"]]
    git = result.get("git") or {}
    if git.get("committed"):
        lines.append(f"  commit {str(git.get('sha'))[:12]}")
    elif git.get("reason") == "not_a_git_repo":
        lines.append("  ! record repo is not a git worktree — no commit made")
    return _emit(args, payload, args.fmt, lines)
