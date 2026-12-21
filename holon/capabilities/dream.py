"""The dream pass: an offline hindsight review of what runs actually did.

Consolidation is deterministic and per-run. It records what a run SAID it did. Nothing re-reads the
run afterwards against what the organization already believes, so a run whose summary contradicts its
own exit code leaves no trace beyond its log -- and the next stage plans against the summary.

A dream pass closes that. Four stages, in order, and the first two are pure Python so the pass is
reproducible without a model:

    1. watermark + collect   which runs have not been reviewed yet, and what they said
    2. cluster               group the records that describe the same thing
    3. analyze               propose a change per contradiction (DETERMINISTIC rule, model pluggable)
    4. organize              commit the approved proposals, through Memory.add_item

The load-bearing rule, and the reason this exists at all: **the exit code beats the summary.** A body
that printed a confident "done" and exited 1 did not finish, and a body that exited 0 while reporting
failure is a reporting bug worth a row of its own. Everything else a dream might notice is enrichment;
this one is the check.

Analyzers are READ-ONLY on memory.db. Only the organizer's commit writes, and it writes through
`Memory.add_item` -- one writer (law 3) -- so a committed mutation also gets its `memory_versions`
row from 0008 for free, and a dream can itself be reverted.

State lives in `dream_runs` / `dream_mutations` (migration 0009), so a cancelled or disapproved pass
loses nothing: the proposals are rows, and the commit is a single reviewable step.

GATE (W3-B.5): the heartbeat runs a pass only under `[dream] enabled` (default **false**;
`auto_commit` stays a separate, also-default-false key). Empty `dream_runs` /
`dream_mutations` on an instance that never set `[dream] enabled = true` is the gate
holding — the mechanism is wired (`Kernel._dream_if_due`, BYLAWS §6), not broken.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.core.db import now, write_txn
from holon.core.ids import new_id
from holon.capabilities.memory import scrub_text

# The log line drivers.py writes: `[exit] <code>`. Anchored, because a body's own output could
# legitimately contain the word and must not be read as the driver's verdict.
_EXIT = re.compile(r"^\[exit\]\s+(-?\d+)\s*$", re.M)

STATUS_RUNNING = "running"
STATUS_PROPOSED = "proposed"
STATUS_COMMITTED = "committed"
STATUS_REJECTED = "rejected"
STATUS_FAILED = "failed"
# A pass that holds its scope. This is CONCURRENCY, not approval: `proposed` is a pass that has
# finished and is waiting on a human, and holding the scope through that wait would make the
# dream hostage to approval latency -- it could never run again unassisted. The existing test
# `test_a_new_run_after_the_watermark_is_seen` is what caught this: two sequential passes must
# both run, and the second only refused because `proposed` was in this tuple.
ACTIVE = (STATUS_RUNNING,)
# How long a claimed lease is good for. A pass reads logs and clusters them; it does not call a
# model unless the operator asked for one, so minutes is generous and an hour is a wedged process.
DEFAULT_LEASE_S = 900


@dataclass
class Record:
    """One run, as the dream reads it: what the driver saw, and what the body claimed."""

    run_id: str
    exit_code: int | None
    summary: str
    task_id: str | None = None
    stage: str | None = None
    source: str = "result.json"

    @property
    def contradiction(self) -> str | None:
        """Which way the claim and the exit code disagree, or None when they agree.

        This is the rule stage 3 acts on, and it lives HERE rather than in `analyze` so there is one
        place to read and one place to test. It was in `analyze` first, and the mutation check proved
        that was worse: a `contradicts` property sat beside it that nothing called, so breaking it
        changed nothing and the suite stayed green.
        """
        if self.exit_code is None:
            return None
        says_success = bool(_CLAIMS_SUCCESS.search(self.summary or ""))
        says_failure = bool(_CLAIMS_FAILURE.search(self.summary or ""))
        if self.exit_code == 0 and says_failure:
            return "claimed_failure"
        if self.exit_code != 0 and says_success and not says_failure:
            return "claimed_success"
        return None

    @property
    def contradicts(self) -> bool:
        return self.contradiction is not None


_CLAIMS_SUCCESS = re.compile(
    r"(?i)\b(done|complete|completed|success|succeeded|finished|shipped|all set|passed)\b")
_CLAIMS_FAILURE = re.compile(
    r"(?i)\b(fail|failed|failure|error|errored|could not|couldn't|unable|refused|blocked|stalled)\b")


def _runs_dir(home) -> Path:
    """The runs directory. Accepts a Home or a plain root (see the isinstance note below)."""
    # `getattr(home, "root", home)` is wrong here and was measured being wrong: a Path HAS a `.root`
    # attribute (its anchor, "/"), so a plain path silently became the filesystem root. The isinstance
    # check is the only version that tells a Home from a path.
    root = Path(home) if isinstance(home, (str, Path)) else Path(home.root)
    return root / "execution" / "runtime" / "runs"


def _exit_code(log_text: str) -> int | None:
    m = _EXIT.search(log_text or "")
    return int(m.group(1)) if m else None


def _envelope(run_dir: Path) -> dict | None:
    """The body's own hand-in, read the way the kernel reads it: result.json first."""
    path = run_dir / "result.json"
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _summary_of(env: dict | None, log_text: str) -> tuple[str, str]:
    if not env:
        return log_text[-2000:], "driver.log"
    for key in ("summary", "result", "text", "message"):
        v = env.get(key)
        if isinstance(v, str) and v.strip():
            return v, "result.json"
    return json.dumps(env)[:2000], "result.json"


def collect(home, watermark: str | None, limit: int = 200) -> list[Record]:
    """Stage 1: every run at or after the watermark, oldest first.

    `watermark` is the last run id a completed pass saw. Ids are ULIDs, so "after" is a string
    comparison -- the same ordering `ORDER BY run_id` gives. A run with no log is skipped rather than
    guessed at: a missing log is a fact about the run, not evidence about the work.
    """
    root = _runs_dir(home)
    if not root.is_dir():
        return []
    out: list[Record] = []
    for run_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        if watermark and run_dir.name <= watermark:
            continue
        log_path = run_dir / "driver.log"
        try:
            log_text = log_path.read_text(errors="replace")
        except OSError:
            continue
        env = _envelope(run_dir)
        summary, source = _summary_of(env, log_text)
        meta = env or {}
        out.append(Record(
            run_id=run_dir.name,
            exit_code=_exit_code(log_text),
            summary=summary,
            task_id=meta.get("task_id") or _task_from_log(log_text),
            stage=meta.get("stage"),
            source=source,
        ))
        if len(out) >= limit:
            break
    return out


def _task_from_log(log_text: str) -> str | None:
    m = re.search(r"\[task\]\s+(\S+)", log_text or "")
    return m.group(1) if m else None


def cluster(records: list[Record]) -> list[list[Record]]:
    """Stage 2: group records that describe the same thing.

    Keyed on (task, stage) when the run names them, and on the claim otherwise -- a batch of runs
    that all say "done" while exiting 1 is one finding, not forty.
    """
    groups: dict[tuple, list[Record]] = {}
    for r in records:
        key = (r.task_id or "-", r.stage or "-") if r.task_id else ("-", _CLAIMS_SUCCESS.search(r.summary or "") is not None)
        groups.setdefault(key, []).append(r)
    return [v for _, v in sorted(groups.items(), key=lambda kv: kv[0][0])]


def analyze(group: list[Record], *, now_items: list[dict] | None = None) -> list[dict]:
    """Stage 3: the deterministic rule. One proposal per contradiction, never per record.

    The rule is deliberately narrow and it is the whole value of the pass: where the driver's exit
    code and the body's own summary disagree, the EXIT CODE wins and the disagreement is recorded.
    An analyzer that "notices more" is a later, model-driven stage; it plugs in here and must return
    the same shape.

    `now_items` is the existing memory, so a proposal can name the item it would supersede instead of
    adding a second copy of the same lesson.
    """
    out: list[dict] = []
    for r in (r for r in group if r.contradiction == "claimed_success"):
        out.append({
            "operation": "lesson",
            "content": (f"Run {r.run_id} reported success but exited {r.exit_code}: "
                        f"the summary is not evidence the work finished."),
            "rationale": "the driver's exit code beats the body's summary",
            "evidence": {"run_id": r.run_id, "exit_code": r.exit_code, "source": r.source,
                         "summary": r.summary[:400]},
        })
    # The other direction: a clean exit with a failure claim is a reporting bug, and it is worth a
    # row because a dashboard reading summaries would call this run broken.
    for r in (r for r in group if r.contradiction == "claimed_failure"):
        out.append({
            "operation": "fact",
            "content": (f"Run {r.run_id} exited 0 while its summary reported a failure: "
                        f"the report understates what happened."),
            "rationale": "a clean exit with a failure claim is a reporting defect",
            "evidence": {"run_id": r.run_id, "exit_code": 0, "summary": r.summary[:400]},
        })
    if now_items is not None:
        for p in out:
            p["node_id"] = _nearest_item(p["content"], now_items)
    return out


def _nearest_item(text: str, items: list[dict]) -> str | None:
    """The item a proposal would supersede, by token overlap. Conservative: a weak match is None."""
    words = {w for w in re.findall(r"[a-z0-9]{4,}", text.lower())}
    best, score = None, 0.0
    for it in items:
        other = {w for w in re.findall(r"[a-z0-9]{4,}", (it.get("content") or "").lower())}
        if not words or not other:
            continue
        j = len(words & other) / len(words | other)
        if j > score:
            best, score = it["id"], j
    return best if score >= 0.55 else None


def counts_for_run(conn, run_id: str) -> dict:
    """The per-run mutation tally (plan 15 X3).

    `integrity/metrics.py` ran this same query once per run to compute dream precision, which made a
    capability's table a thing the integrity layer read directly. The tally belongs to the capability
    that writes the rows; the reader aggregates through it.
    """
    counts = {s: 0 for s in ("proposed", "committed", "rejected")}
    for r in conn.execute(
            "SELECT state, count(*) FROM dream_mutations WHERE run_id=? GROUP BY state", (run_id,)):
        counts[r[0]] = r[1]
    return counts


class Dream:
    """The pass, as the kernel calls it. One instance per Kernel, like every other capability."""

    def __init__(self, conn, home):
        self.conn = conn
        self.home = home

    # ── the watermark ────────────────────────────────────────────────────────────────
    def watermark(self) -> str | None:
        """The last watermark a pass actually FINISHED at.

        It read `ORDER BY started_at DESC LIMIT 1` over every row with a non-NULL
        `watermark_to`, which includes a pass that started and never finished -- so a crash
        advanced the watermark past everything it had not read, and every later pass started
        after the gap and never saw those runs. Measured 2026-11-21 on the shipped code: a
        hand-inserted `running` row with `watermark_to='wm-b'` was returned as the watermark,
        while the pass that would have read wm-a..wm-b had never completed. A watermark is a
        claim about what has been READ, so only a completed pass may move it.
        """
        row = self.conn.execute(
            "SELECT watermark_to FROM dream_runs WHERE watermark_to IS NOT NULL "
            "AND status != ? ORDER BY started_at DESC LIMIT 1", (STATUS_RUNNING,)).fetchone()
        return row[0] if row else None

    def reclaim_stale(self, lease_s: int | None = None) -> list[str]:
        """Fail every pass whose lease expired, and return their ids.

        Without this a crashed pass holds its scope forever: `uniq_active_dream` is a unique
        index over active statuses, so one dead `running` row would block every later pass over
        that scope until someone edited the row by hand. A lease is what makes a crash cost one
        interval instead of the mechanism.
        """
        secs = DEFAULT_LEASE_S if lease_s is None else lease_s
        cutoff = f"{datetime.now(timezone.utc) - timedelta(seconds=secs):%Y-%m-%dT%H:%M:%S.%f}Z"
        with write_txn(self.conn):
            rows = self.conn.execute(
                "SELECT run_id FROM dream_runs WHERE status = ? "
                "AND (lease_expires_at IS NULL OR lease_expires_at < ?)",
                (STATUS_RUNNING, cutoff)).fetchall()
            for r in rows:
                self.conn.execute(
                    "UPDATE dream_runs SET status=?, finished_at=?,"
                    " rationale=COALESCE(rationale,'') || ? WHERE run_id=?",
                    (STATUS_FAILED, now(),
                     " [reclaimed: its lease expired, so the pass died rather than finished]",
                     r["run_id"]))
        return [r["run_id"] for r in rows]

    def _active(self, scope: str | None) -> list[dict]:
        """The passes already holding a scope.

        `IS NOT NULL` rather than `= NULL`: the unscoped pass is the operator's own run, and a
        scope of None is a real value here, not "match anything".
        """
        ph = ",".join("?" * len(ACTIVE))
        args = tuple(ACTIVE) if scope is None else tuple(ACTIVE) + (scope,)
        is_null = "IS NULL" if scope is None else "= ?"
        rows = self.conn.execute(
            f"SELECT run_id, status, started_at FROM dream_runs WHERE status IN ({ph}) "
            f"AND target_scope {is_null} ORDER BY started_at", args)
        return [dict(r) for r in rows]

    def _start(self, wm: str | None, scope: str | None = None, lease_s: int | None = None) -> str:
        """Claim the scope and open the pass, or refuse because one is already live.

        The insert is what enforces it: `uniq_active_dream` is a unique index over
        `target_scope` for active statuses, so two passes racing for one scope cannot both win
        even though the check above and the insert are separate statements. A None scope is
        the unscoped pass, and SQLite treats NULLs as distinct in a unique index -- so an
        unscoped pass is guarded by the explicit query instead, which is the honest trade:
        scoping is what the caller asked for, and the unscoped pass is the operator's own run.
        """
        secs = DEFAULT_LEASE_S if lease_s is None else lease_s
        rid = new_id("dream")
        expires = f"{datetime.now(timezone.utc) + timedelta(seconds=secs):%Y-%m-%dT%H:%M:%S.%f}Z"
        with write_txn(self.conn):
            self.conn.execute(
                "INSERT INTO dream_runs (run_id, started_at, status, watermark_from,"
                " lease_expires_at, target_scope) VALUES (?,?,?,?,?,?)",
                (rid, now(), STATUS_RUNNING, wm, expires, scope))
        return rid

    def _finish(self, rid: str, status: str, **kw) -> None:
        sets = ", ".join(f"{k}=?" for k in kw) + ", status=?, finished_at=?"
        with write_txn(self.conn):
            self.conn.execute(f"UPDATE dream_runs SET {sets} WHERE run_id=?",
                              (*kw.values(), status, now(), rid))

    # ── stages 1-4 ───────────────────────────────────────────────────────────────────
    def run(self, *, auto_commit: bool = False, limit: int = 200,
            scope: str | None = None, lease_s: int | None = None) -> dict:
        """One pass: collect, cluster, analyze, and (only if asked) commit.

        The default proposes and stops. A pass that committed by default would make the organization's
        beliefs a function of an offline job nobody read -- and the proposals are the point.
        """
        wm = self.watermark()
        self.reclaim_stale(lease_s)
        live = self._active(scope)
        if live:
            return {"run_id": None, "status": "busy",
                    "detail": (f"a dream pass is already {live[0]['status']} over "
                               f"{scope or 'the whole corpus'} (started {live[0]['started_at']})"),
                    "records": 0, "clusters": 0, "mutations": 0, "committed": 0}
        rid = self._start(wm, scope, lease_s)
        try:
            records = collect(self.home, wm, limit=limit)
            groups = cluster(records)
            items = [dict(r) for r in self.conn.execute(
                "SELECT id, content FROM items WHERE superseded_by IS NULL")]
            proposals: list[dict] = []
            for g in groups:
                proposals.extend(analyze(g, now_items=items))
            for p in proposals:
                # The summary is the BODY'S OWN WORDS -- untrusted. It reaches the row through
                # `evidence` (analyze puts `summary[:400]` there), so the evidence is scrubbed at
                # this single write choke point exactly as the content is: a dream row a reader
                # reviews and may promote must not carry a credential the body printed forward.
                # Measured while writing test_an_injection_in_a_research_brief_is_scrubbed: the
                # content was scrubbed and the evidence was not, so an `AKIA…` in a summary landed
                # verbatim in `dream_mutations.evidence`.
                evidence_json = scrub_text(json.dumps(p.get("evidence") or {}))
                with write_txn(self.conn):
                    self.conn.execute(
                        "INSERT INTO dream_mutations (mutation_id, run_id, operation, node_id, content,"
                        " rationale, evidence, state, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                        (new_id("mut"), rid, p["operation"], p.get("node_id"), scrub_text(p["content"]),
                         p["rationale"], evidence_json, "proposed", now()))
            last = records[-1].run_id if records else wm
            committed = self._commit(rid) if auto_commit else 0
            self._finish(rid, STATUS_COMMITTED if auto_commit else STATUS_PROPOSED,
                         watermark_to=last, records=len(records), clusters=len(groups),
                         mutations=len(proposals), committed=committed,
                         rationale="auto-committed" if auto_commit else "awaiting review")
            return self.report(rid)
        except Exception as e:
            self._finish(rid, STATUS_FAILED, rationale=f"{type(e).__name__}: {e}")
            raise

    def _commit(self, run_id: str) -> int:
        """Stage 4: commit every proposed mutation, through Memory.add_item (law 3).

        Called with the caller's transaction already open where it can be; add_item opens its own, so
        this is deliberately NOT wrapped -- one write transaction per item, and a failure mid-way
        leaves the rest committable rather than rolling back a decision already taken.
        """
        from holon.capabilities.memory import Memory

        mem = Memory(self.conn)
        rows = self.conn.execute(
            "SELECT * FROM dream_mutations WHERE run_id=? AND state='proposed' ORDER BY created_at",
            (run_id,)).fetchall()
        n = 0
        for m in rows:
            it = mem.add_item("org", "lesson" if m["operation"] == "lesson" else "fact",
                              m["content"], f"dream:{run_id}")
            with write_txn(self.conn):
                self.conn.execute(
                    "UPDATE dream_mutations SET state='committed', item_id=?, decided_at=? WHERE mutation_id=?",
                    (it["id"], now(), m["mutation_id"]))
            n += 1
        return n

    # ── the doors ────────────────────────────────────────────────────────────────────
    def report(self, run_id: str) -> dict:
        run = self.conn.execute("SELECT * FROM dream_runs WHERE run_id=?", (run_id,)).fetchone()
        if run is None:
            raise KeyError(f"no dream run {run_id}")
        muts = [dict(r) for r in self.conn.execute(
            "SELECT * FROM dream_mutations WHERE run_id=? ORDER BY created_at", (run_id,))]
        # `mutations` on the run row is a COUNT; the rows themselves are `proposals`. Reporting the
        # list under `mutations` shadowed the column and made every count read as a list -- measured
        # while writing the tests, which is exactly what a report is for.
        return {**dict(run), "proposals": muts,
                "proposed": sum(1 for m in muts if m["state"] == "proposed")}

    def approve(self, run_id: str, mutation_id: str | None = None) -> int:
        """Commit one proposal, or every proposal in the run when none is named."""
        if mutation_id:
            return self._commit_one(run_id, mutation_id)
        return self._commit(run_id)

    def _commit_one(self, run_id: str, mutation_id: str) -> int:
        from holon.capabilities.memory import Memory

        m = self.conn.execute("SELECT * FROM dream_mutations WHERE mutation_id=? AND run_id=?",
                              (mutation_id, run_id)).fetchone()
        if m is None or m["state"] != "proposed":
            return 0
        mem = Memory(self.conn)
        it = mem.add_item("org", "lesson" if m["operation"] == "lesson" else "fact",
                          m["content"], f"dream:{run_id}")
        with write_txn(self.conn):
            self.conn.execute(
                "UPDATE dream_mutations SET state='committed', item_id=?, decided_at=? WHERE mutation_id=?",
                (it["id"], now(), mutation_id))
        self._refresh_status(run_id)
        return 1

    def reject(self, run_id: str, mutation_id: str | None = None) -> int:
        """Refuse one proposal, or all of them. Rejection is recorded, not deleted."""
        where, args = "run_id=? AND state='proposed'", [run_id]
        if mutation_id:
            where += " AND mutation_id=?"
            args.append(mutation_id)
        with write_txn(self.conn):
            cur = self.conn.execute(
                f"UPDATE dream_mutations SET state='rejected', decided_at=? WHERE {where}",
                (now(), *args))
        self._refresh_status(run_id)
        return cur.rowcount or 0

    def revert(self, run_id: str) -> int:
        """Undo a committed run by reverting each item it created (0008's trail does the work)."""
        from holon.capabilities.memory import Memory

        mem = Memory(self.conn)
        rows = self.conn.execute(
            "SELECT item_id FROM dream_mutations WHERE run_id=? AND state='committed' AND item_id IS NOT NULL",
            (run_id,)).fetchall()
        n = 0
        for r in rows:
            vs = [v for v in mem.history(r[0]) if v["operation"] == "create"]
            if not vs:
                continue
            try:
                mem.revert(vs[0]["version_id"])
                n += 1
            except (KeyError, ValueError):
                continue
        return n

    def _refresh_status(self, run_id: str) -> None:
        counts = counts_for_run(self.conn, run_id)
        status = (STATUS_COMMITTED if counts["committed"] and not counts["proposed"]
                  else STATUS_REJECTED if counts["rejected"] and not counts["proposed"]
                  else STATUS_PROPOSED)
        with write_txn(self.conn):
            self.conn.execute("UPDATE dream_runs SET status=? WHERE run_id=?", (status, run_id))