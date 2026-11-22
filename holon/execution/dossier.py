"""The quality dossier: what an automation actually wrote, and whether it does it twice.

WHY THIS EXISTS. The Chair named seven things a dossier must carry and called two of them the ones
that matter (R5): **what the automation actually wrote, measured rather than declared**, and **a
regression probe that runs the same automation against a fixed input twice and compares the two
outputs**. The other five are a declaration, a run history, the checks and their verdicts, the
rubric/judge verdicts, and tokens and cost per run -- all of which something else in the kernel
already records, so the dossier reads them rather than restating them.

WHY MEASURED AND NOT DECLARED. An operation declares a command and, in prose, what it is for.
Neither is evidence. Measured live 2026-11-21, `runs` carries `tokens_in` on **6 of 1,074** rows:
a dossier built from declared cost would have reported the cost of half a percent of the estate and
read as authoritative. So the two load-bearing sections are computed from rows that exist:

  * `measured_writes` counts `outputs` rows -- the artefacts the automation really produced;
  * `probe` runs the command twice and compares the bytes.

A number the kernel cannot produce is reported as **unknown**, not as zero. A dossier that prints 0
for a cost nobody recorded is worse than one that prints nothing, because the reader believes it.
"""

from __future__ import annotations

import hashlib
import subprocess
from datetime import datetime, timezone

from holon.core import vocab
from holon.execution import breaker

# The probe's wall-clock bound. A probe that can hang takes the heartbeat down with it, so every
# invocation is bounded rather than trusted.
DEFAULT_PROBE_TIMEOUT_S = 30.0


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _subject_parts(subject: str) -> tuple[str, str]:
    kind, _, ref = subject.partition(":")
    return kind, ref


def _template_of(conn, subject: str) -> str | None:
    """The plan-task id when the subject is a recurring operation, else None."""
    kind, ref = _subject_parts(subject)
    if kind != "template":
        return None
    return ref


def measured_writes(k, subject: str) -> dict:
    """What this automation actually wrote, counted from `outputs`.

    `has_run` is separate from the count on purpose: "it has never run" and "it ran and wrote
    nothing" are different findings with different repairs, and a single zero collapses them.
    """
    kind, ref = _subject_parts(subject)
    conn = k.wconn
    if kind == "template":
        # A recurring operation's outputs are the outputs of every work it fired.
        rows = conn.execute(
            "SELECT o.kind AS kind, count(*) AS n FROM outputs o "
            "JOIN tasks t ON t.id = o.task_id JOIN tasks w ON w.id = t.parent_id "
            "WHERE w.requested_by = ? GROUP BY o.kind", (f"recurring:{ref}",)).fetchall()
        total_runs = conn.execute(
            "SELECT count(*) FROM runs r JOIN tasks t ON t.id = r.task_id "
            "JOIN tasks w ON w.id = t.parent_id WHERE w.requested_by = ?",
            (f"recurring:{ref}",)).fetchone()[0]
    else:
        rows = conn.execute(
            "SELECT o.kind AS kind, count(*) AS n FROM outputs o "
            "JOIN tasks t ON t.id = o.task_id WHERE t.parent_id = ? GROUP BY o.kind", (ref,)).fetchall()
        total_runs = conn.execute(
            "SELECT count(*) FROM runs r JOIN tasks t ON t.id = r.task_id "
            "WHERE t.parent_id = ?", (ref,)).fetchone()[0]
    by_kind = {r["kind"]: r["n"] for r in rows}
    return {
        "outputs": sum(by_kind.values()),
        "by_kind": by_kind,
        "has_run": bool(total_runs),
        "runs_seen": total_runs,
        # The honest answer about cost: the kernel knows what a run cost only when the harness
        # reported a usage block, and on this estate that is 6 runs in 1,074.
        "tokens": _token_summary(k, subject),
    }


def _token_summary(k, subject: str) -> dict:
    """Tokens and cost, with the coverage that makes them readable.

    `known` used to be `count(*) > 0`, which was true of almost every work in the estate and said
    nothing: a run row exists whether or not the harness reported a usage block. Measured live
    2026-11-21, **6 of 1,079 runs carry tokens and 0 carry a cost**, so a dossier that printed
    `known: true` over any work with a history would have asserted a measurement that does not
    exist -- the same failure the measured-writes section exists to prevent, committed by the
    tokens section itself.

    So `known` means "at least one run in this population actually reported", and `coverage` says
    how much of the population that is. An empty population is unknown for the opposite reason:
    nothing has run.
    """
    kind, ref = _subject_parts(subject)
    conn = k.wconn
    if kind == "template":
        where, arg = "w.requested_by = ?", (f"recurring:{ref}",)
        join = ("FROM runs r JOIN tasks t ON t.id = r.task_id "
                "JOIN tasks w ON w.id = t.parent_id ")
    else:
        where, arg = "t.parent_id = ?", (ref,)
        join = "FROM runs r JOIN tasks t ON t.id = r.task_id "
    row = conn.execute(
        "SELECT count(*) AS n, sum(r.tokens_in IS NOT NULL) AS with_tokens, "
        "coalesce(sum(r.tokens_in),0) AS tin, coalesce(sum(r.tokens_out),0) AS tout, "
        "sum(r.cost IS NOT NULL) AS with_cost, coalesce(sum(r.cost),0) AS cost "
        + join + "WHERE " + where, arg).fetchone()
    n = row["n"] if row else 0
    with_tokens = row["with_tokens"] if row else 0
    return {
        "known": bool(n and with_tokens),
        "runs": n,
        "runs_with_tokens": with_tokens,
        "coverage": (with_tokens / n) if n else None,
        "tokens_in": row["tin"] if row else 0,
        "tokens_out": row["tout"] if row else 0,
        "runs_with_cost": (row["with_cost"] if row else 0) or 0,
        "cost": row["cost"] if row else 0.0,
        "note": ("no run in this population reported a usage block, so the cost is UNKNOWN "
                 "rather than zero" if not (n and with_tokens) else None),
    }


def runs_summary(k, subject: str) -> dict:
    """The run history with failures BY CLASS -- the third item R5 names.

    Grouped by class rather than by count alone, because 711 failures that are all one mechanism is
    one repair and 711 failures spread over seven is seven.
    """
    kind, ref = _subject_parts(subject)
    conn = k.wconn
    if kind == "template":
        where, arg = "w.requested_by = ?", (f"recurring:{ref}",)
    else:
        where, arg = "t.parent_id = ?", (ref,)
    by_status = {r["status"]: r["n"] for r in conn.execute(
        f"SELECT r.status AS status, count(*) AS n FROM runs r JOIN tasks t ON t.id = r.task_id "
        f"JOIN tasks w ON w.id = t.parent_id WHERE {where} GROUP BY r.status", arg)}
    by_class = {r["failure_class"] or "(none)": r["n"] for r in conn.execute(
        f"SELECT coalesce(r.failure_class,'(none)') AS failure_class, count(*) AS n "
        f"FROM runs r JOIN tasks t ON t.id = r.task_id JOIN tasks w ON w.id = t.parent_id "
        f"WHERE {where} AND r.status IN ('failed','timeout') GROUP BY 1 ORDER BY n DESC", arg)}
    return {
        "total": sum(by_status.values()),
        "by_status": by_status,
        "failures_by_class": by_class,
        "last_run_at": (conn.execute(
            f"SELECT max(r.started_at) FROM runs r JOIN tasks t ON t.id = r.task_id "
            f"JOIN tasks w ON w.id = t.parent_id WHERE {where}", arg).fetchone()[0]),
    }


def regression_probe(k, command: str, *, times: int = 2, timeout_s: float = DEFAULT_PROBE_TIMEOUT_S,
                     workdir: str | None = None) -> dict:
    """Run `command` `times` times against one fixed input and compare the outputs.

    WHY TWICE AND NOT ONCE. A single run proves the automation still starts. The regression the name
    promises is a change in BEHAVIOUR, and that is only visible by running the same thing twice: two
    runs that differ mean the automation is not deterministic, which may be fine (a report carrying a
    timestamp) and may be a fault (a job that writes a different file each night). The probe's job is
    to say which, so the Chair can judge -- not to decide.

    A non-zero exit is REPORTED, not swallowed: a probe that cannot tell "failed" from "differed" is
    not a probe.
    """
    if times < 2:
        raise ValueError("a regression probe needs at least two runs to compare")
    outputs: list[str] = []
    codes: list[int] = []
    timed_out = False
    for _ in range(times):
        try:
            p = subprocess.run(command, shell=True, capture_output=True, text=True,
                               timeout=timeout_s, cwd=workdir)
            outputs.append(p.stdout)
            codes.append(p.returncode)
        except subprocess.TimeoutExpired:
            outputs.append("")
            codes.append(-1)
            timed_out = True
    return {
        "ran": True,
        "command": command,
        "runs": times,
        "outputs": [o[:2000] for o in outputs],
        "exit_codes": codes,
        "identical": len(set(outputs)) == 1,
        "digests": [hashlib.sha256(o.encode("utf-8", "replace")).hexdigest()[:16] for o in outputs],
        "timed_out": timed_out,
    }


def build(k, subject: str, *, probe_command: str | None = None) -> dict:
    """The whole dossier. Generated, never written by hand.

    `generated_at` is the only field that varies between two builds moments apart, so a reviewer can
    diff one dossier against the next and see what actually changed.
    """
    kind, ref = _subject_parts(subject)
    lc = getattr(k, "lifecycle", None)
    if lc is None:
        from holon.execution.lifecycle import Lifecycle
        lc = Lifecycle(k.wconn)
    automation = dict(lc.row(kind if kind in vocab.AUTOMATION_KINDS else "operation", ref) or {})
    b = getattr(k.work, "breaker", None)
    gate = None
    if b is not None:
        row = b.gate(subject, "execute")
        gate = dict(row) if row else None
    return {
        "automation": {
            "subject": subject,
            "lifecycle": automation.get("state") or "undeclared",
            "since": automation.get("since"),
            "dossier": automation.get("dossier"),
        },
        "runs": runs_summary(k, subject),
        "measured_writes": measured_writes(k, subject),
        "checks": {"note": "the kernel's own checks are reported by `holon doctor`; a per-automation "
                           "check list is not yet wired (see the design record §5)"},
        "gate": gate,
        "probe": regression_probe(k, probe_command) if probe_command else
                 {"ran": False, "reason": "no probe command was supplied"},
        "generated_at": _now(),
    }