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
_OBJECTIVE_REQUIRED_FIELDS = ("metric", "target", "baseline", "deadline",
                              "assumptions", "failure_modes")


def _parse_objective_ref(ref: str) -> tuple[str, str]:
    """`holding:OB-001`, `venture:oss-growth:OB-001`, `oss-growth:OB-001` -> (ns, OB-id)."""
    parts = [p for p in str(ref).split(":") if p]
    if len(parts) < 2:
        raise UsageError("pass <scope>:<OB-id>, e.g. holding:OB-001 or venture:oss-growth:OB-001")
    obj_id, scope = parts[-1], ":".join(parts[:-1])
    # normalize: `oss-growth:OB-001` -> `venture:oss-growth`; explicit prefixes pass through
    if ":" not in scope:
        scope = f"venture:{scope}"
    return scope, obj_id


def _objective_gate(graph, node) -> tuple[list[str], list[str]]:
    """(blockers, warnings) for promoting `node` past draft. Fail-closed on
    SMART/first-principles/inversion gaps and decomposes_from cycles; warns on
    bootstrap gaps (no active bound process yet) without blocking `approved`."""
    from holon.graph import validator as gvalidator
    blockers: list[str] = []
    warnings: list[str] = []
    f = node.fields or {}
    for name in _OBJECTIVE_REQUIRED_FIELDS:
        val = f.get(name)
        empty = val is None or val == "" or val == [] or val == {}
        if empty:
            blockers.append(f"missing required v3 field `{name}`")
    target = str(f.get("target") or "")
    if target and not any(ch.isdigit() for ch in target):
        blockers.append(f"`target` has no number ({target!r}); SMART needs a measurable target")
    for cyc in gvalidator._find_decomposition_cycles(graph):
        if node.qid in cyc:
            blockers.append("decomposes_from cycle: " + " -> ".join(cyc))
            break
    # The validator's own v3 checks, scoped to this record: anything it would
    # flag at approved/active state is a blocker here too.
    report = gvalidator.validate_workspace(graph)
    for fnd in getattr(report, "findings", []) or []:
        if getattr(fnd, "entity_id", "") != node.qid:
            continue
        if getattr(fnd, "severity", "") == "error":
            blockers.append(f"{fnd.code}/{fnd.category}: {fnd.message}")
    if node.kind == "objective":
        has_active_proc = False
        try:
            for e in graph.outgoing(node.qid, "bound_processes"):
                tgt = graph.entities.get(e.dst)
                if tgt is not None and tgt.state in ("active", "approved"):
                    has_active_proc = True
        except Exception:
            pass
        if not has_active_proc:
            warnings.append("no active bound PR-* process yet — bootstrap warning only; "
                            "wire `bound_processes:` before relying on execution coverage")
    return blockers, warnings


def _rewrite_objective_state(path: Path, to_state: str, approval_ref: str,
                             note_line: str) -> None:
    """Surgical frontmatter + History-ledger edit of one OB-*.md record."""
    import re as _re
    text = path.read_text(encoding="utf-8")
    new = _re.sub(r'(?m)^(state:\s*)"[^"]*"', lambda m: m.group(1) + f'"{to_state}"', text, count=1)
    if new == text:
        new = _re.sub(r"(?m)^(state:\s*)'[^']*'", lambda m: m.group(1) + f'"{to_state}"',
                      new, count=1)
    if new == text:
        raise ValueError(f"no `state:` frontmatter field in {path}")
    new = _re.sub(r'(?m)^(board_approval_ref:\s*)"[^"]*"',
                  lambda m: m.group(1) + f'"{approval_ref}"', new, count=1)
    if "## History" in new:
        new = new.rstrip() + "\n" + note_line + "\n"
    else:
        new = new.rstrip() + "\n\n## History\n\n" + note_line + "\n"
    path.write_text(new, encoding="utf-8")


@command(
    "board promote-objective",
    "chair",
    "promote a draft OB-* objective to approved or active after the SMART/"
    "first-principles/inversion gate passes; writes board_approval_ref + a "
    "History ledger entry and emits a hash-chained event (Chair ONLY — "
    "employee/hod/ceo principals get exit 4)",
    arg("objective_ref", help="<scope>:<OB-id>, e.g. holding:OB-001 or venture:oss-growth:OB-001"),
    arg("--to", dest="to_state", choices=("approved", "active"), default="approved",
        help="target state (default approved)"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=True,
)
def cmd_board_promote_objective(args, k):
    from holon.core.db import now as _now
    from holon.graph import loader as gloader
    home = Path(k.home.root)
    scope, obj_id = _parse_objective_ref(args.objective_ref)
    graph = gloader.load_workspace_graph(home, scope=scope)
    node = None
    for n in graph.entities.values():
        if n.kind == "objective" and (n.id == obj_id or n.qid.endswith(":" + obj_id)):
            node = n
            break
    if node is None:
        raise KeyError(f"no objective {obj_id!r} found in scope {scope!r}")
    if node.state not in ("draft", "proposed"):
        raise ValueError(f"{node.qid} is already '{node.state}' — promotion is draft -> approved|active only")
    blockers, warnings = _objective_gate(graph, node)
    if blockers:
        payload = {"objective": node.qid, "to": args.to_state, "promoted": False,
                   "blockers": blockers, "warnings": warnings}
        _out(args, payload, "promotion REFUSED (fail-closed):\n" + "\n".join(
            f"  - {b}" for b in blockers) + ("\n  warnings:\n" + "\n".join(
                f"    ! {w}" for w in warnings) if warnings else ""))
        return 1
    repo_root = graph.repos.get(node.ns)
    path = (repo_root / node.path) if repo_root else None
    if path is None or not path.is_file():
        raise ValueError(f"objective record not found on disk: {node.ns}:{node.path}")
    approval_ref = f"BOARD-{_now()[:10].replace('-', '')}-{obj_id}"
    stamp = _now()
    note = (f"- {stamp} — chair promoted `{node.id}` {node.state} -> {args.to_state} "
            f"({approval_ref})")
    _rewrite_objective_state(path, args.to_state, approval_ref, note)
    try:
        k.work._event("objective", node.id, node.state, args.to_state,
                      f"board promote-objective {approval_ref}: {path}", actor="chair")
    except Exception:
        pass
    payload = {"objective": node.qid, "path": str(path), "from": node.state,
               "to": args.to_state, "board_approval_ref": approval_ref,
               "promoted": True, "warnings": warnings}
    lines = [f"{node.qid}: {node.state} -> {args.to_state}  ref={approval_ref}",
             f"  {path}"] + [f"  ! {w}" for w in warnings]
    return _emit(args, payload, args.fmt, lines)
