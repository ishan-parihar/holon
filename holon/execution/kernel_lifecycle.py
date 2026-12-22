"""Run claim, workdir isolation, usage/cost telemetry, submit, merge audit and post-execute mixin.

Extracted verbatim from `holon.execution.service.Kernel` (Phase 1 decomposition).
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
import sys
import time
import tomllib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.bylaws import units
from holon.capabilities import decisions, kb as kb_mod, memory as mem, playbooks, skills as skills_mod
from holon.capabilities.context import DEFAULT_BUDGET_CHARS, compile_context, identity_card
from holon.capabilities.decisions import Decider, choice, noul, p_yes, picked
from holon.capabilities.memory import Memory
from holon.capabilities.skills import Library
from holon.core import contract, db, vocab
from holon.core.contract import EnvelopeError
from holon.core.db import close as db_close, connect, migrate, now, write_txn
from holon.core.ids import new_id
from holon.core.paths import DIST, Home
from holon.core.vocab import BREAKER_BOUNDARIES, CHAIR, EXECUTIVE, STAGES
from holon.execution import autonomy, breaker, briefs, bylaws, drivers, failure, grading, isolation, lifecycle, security, staleness
from holon.execution import policy as run_policy
from holon.execution.briefs import kernel_env
from holon.execution.cron import Cron
from holon.execution.kernel_lib import (
    CONFIG_KEYS,
    DEFAULT_CONFIG,
    FAILURE_CAUSES,
    LANE_OPTIONS,
    METRIC_ZERO_IS_OFF,
    OBJECTIVE_PLAN,
    OBJECTIVE_REVIEW,
    SCRIPT_ALIVE_EVERY_S,
    SCRIPT_IGNORED_PATHS,
    SCRIPT_OUTPUT_CHARS,
    SCRIPT_WRITE_SCAN_DEPTH,
    SCRIPT_WRITE_SCAN_MAX,
    Claimed,
    KernelRules,
    SkillExportError,
    _GATE_STAGES,
    _INTERPRETERS,
    _SCRIPT_SYSTEM_PREFIXES,
    _SEGMENT_SPLIT,
    _SHELL_KEYWORDS,
    _abs,
    _command_positions,
    _disk_refusals,
    _is_system_path,
    _keep_both_ends,
    _kernel_owns,
    _metric_brief,
    _resolves_in,
    _sha256_file,
    _since_days,
    _smoke_payload,
    _snapshot,
    _writes_between,
    command_resolves,
    config_owners,
    hashlib,
    known_sections,
    load_config,
    operation_commands,
    script_command_key,
    script_digests_fingerprint,
    script_file_digests,
    unresolved_command_token,
)
from holon.execution.org import Org, approver_ref, normalize_authority_subject
from holon.execution.schedules import Schedules, staffing_note, unstaffed_stages
from holon.execution.work import CHECKING, HELD, Claimant, Rules, TransitionError, Work


class LifecycleMixin:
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
        _mri = (self.config.get("healing", {}) or {}).get("max_repair_in_flight")
        got = self.work.claim(who, stages, driver or (emp["driver"] if emp else None), task_id, token_hash,
                              exclude_depts=self.over_budget(), smoke_depts=self.smoke_blocked(),
                              max_running=max_running,
                              exclude_tasks=self.backed_off(),
                              max_repair_in_flight=_mri if _mri is not None else 2)
        if got is None:
            return None
        node, run = got
        work = self.work.work_of(node)
        if node["stage"] == "execute":
            from holon.execution import plane_bridge as _pb
            if not _pb.enforce_execute_claim_gate(self, who, node, work, run):
                return None
            self._capture_execute_lint_baseline(run, work)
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
                    f"- `{d['slug']}`: {str(d.get('mission') or d['name'])[:200]}" for d in others)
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
        md, ctx_meta = compile_context(self.home, self.work, self.memory, node["id"],
                                budget=int(self.config["context"]["budget_chars"]), run_id=run["id"],
                                recall_floor=int(self.config["context"]["recall_floor_chars"]),
                                unread_cap=int(self.config["context"].get("unread_cap") or 0),
                                employee=emp, predecessors=self.org.predecessors(emp["id"]) if emp else None,
                                extra=[*extra, *dept_sections])
        scope = self.scope(slug)
        plan_out = None
        if node["stage"] == "execute":
            approved = self.work.approved_plan(node["parent_id"] or node["id"])
            plan_out = ((approved or {}).get("output") or {}).get("body") if approved else None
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
        # The run's altitude decides which guardrail globs policy.json carries —
        # the same list `check_write_access` enforces at plan time and post-run.
        from holon.execution import plane_bridge as _pb
        run_altitude = _pb.actor_altitude_for(
            self, f"emp:{emp['id']}" if emp else self.actor,
            brief_node.get("dept_id") or work.get("dept_id"))
        policy_doc = run_policy.compile_policy(
            brief_node, work, scope, plan_out,
            run_policy.per_run_budget(self.config, slug, emp["id"] if emp else None),
            altitude=run_altitude)
        # A verify brief carries the kernel's OWN measurement of the execute run it
        # judges — the isolated verifier cannot read the operator-owned driver.log,
        # so without this block it verifies telemetry it cannot see (2026-12-22).
        exec_telemetry = (self._verify_execution_telemetry(node["parent_id"] or node["id"], node)
                          if node["stage"] == "verify" else None)
        bdir = briefs.build(self.home, run, brief_node, md, self.skills, slug, emp,
                            self.identity(emp["id"]) if emp else None, token, scope=scope,
                            policy=policy_doc, secrets=secrets_env,
                            telemetry=self._context_telemetry(ctx_meta),
                            run_telemetry=exec_telemetry, shard=self.shard_id)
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
            self._record_skills(run["id"], bdir, slug)
        if self.isolation:
            isolation.share_run_dir(bdir, self.isolation["agent_user"])
        self.work.set_run_paths(run["id"], str(bdir), str(bdir / "driver.log"))
        # THE CLAIM HANDS BACK THE NODE THE BRIEF DESCRIBED. Returning the
        # un-isolated `node` made `run_driver` guard and run in the shared checkout
        # while the brief told the body to work in the worktree.
        return Claimed(run=self.work.get_run(run["id"]), node=brief_node, brief_dir=bdir, token=token, employee=emp)

    def _lint_gate_scope(self, work: dict) -> str | None:
        """The `dept_lint` scope (`dept:<slug>`) an execute run's repo answers to, or None."""
        slug = self._dept_slug(work.get("dept_id"))
        if not slug:
            return None
        scope = f"dept:{slug}"
        try:
            from holon.integrity import dept_lint
            dept_lint.scope_root(self.home.root, scope)
            return scope
        except Exception:
            return None

    def _capture_execute_lint_baseline(self, run: dict, work: dict) -> None:
        """Snapshot the repo's `dept_lint` errors at claim so `submit` can diff
        them post-run. Best-effort: an unmeasurable scope carries no baseline —
        the gate never blocks a claim on its own inability to measure."""
        scope = self._lint_gate_scope(work)
        if scope is None:
            return
        try:
            from holon.integrity import lint_gate
            base = lint_gate.capture_lint_baseline(self.home.root, scope)
            run_dir = self.home.run_dir(run["id"])
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "lint_baseline.json").write_text(json.dumps(base.to_dict()))
        except Exception:
            pass  # an unmeasurable repo simply carries no baseline

    def _lint_gate_diff(self, run_id: str, work: dict, env: dict):
        """Post-run `dept_lint` diff; None when the gate does not apply or
        cannot measure. Fails closed only on a REAL new error."""
        scope = None if env.get("outcome") == "failure" else self._lint_gate_scope(work)
        if scope is None:
            return None
        try:
            payload = json.loads(
                (self.home.run_dir(run_id) / "lint_baseline.json").read_text())
            from holon.integrity import lint_gate
            return lint_gate.diff_lint_post_run(self.home.root, scope, payload)
        except Exception:
            return None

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

    def _record_skills(self, run_id: str, bdir, slug: str | None) -> None:
        """Write the run's resolved skill set (OPEN-3), so skill evidence has a join.

        The set is read from the run's own `brief.json` (`resolved_skills`), written by
        `briefs.build` at compile -- the same artifact the body was handed, so the rows and the
        brief cannot disagree. A missing key or table (a build path that did not resolve skills, or
        an instance whose migrations have not run) is swallowed: an instrumentation fault must not
        fail a dispatch, and the gap reads as "runs with no skill rows", the same way
        `_record_capabilities` treats its own absence.
        """
        try:
            brief = json.loads((Path(bdir) / "brief.json").read_text())
            names = brief.get("resolved_skills") or []
        except (OSError, ValueError):
            return
        if not names:
            return
        self.work.conn.executemany(
            "INSERT OR IGNORE INTO run_skills (run_id, skill, dept) VALUES (?,?,?)",
            [(run_id, s, slug) for s in names])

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

    def _estimate_usage_cost(self, u: dict, run: dict, env: dict) -> float | None:
        """Compute cost from `[pricing.models."<model>"]` when tokens exist without explicit cost.

        Returns None when no matching pricing entry exists (never fabricates 0.0 for unknown cost).
        """
        if u.get("cost") is not None:
            return u["cost"]
        if u.get("tokens_in") is None and u.get("tokens_out") is None:
            return None
        models_cfg = (self.config.get("pricing") or {}).get("models") or {}
        if not isinstance(models_cfg, dict) or not models_cfg:
            return None
        candidates: list[str] = []
        for val in (u.get("model"), env.get("model"), run.get("model"),
                    (env.get("usage") or {}).get("model") if isinstance(env.get("usage"), dict) else None):
            if isinstance(val, str) and val.strip():
                candidates.append(val.strip())
        if run.get("employee_id"):
            try:
                emp = self.org.employee(run["employee_id"])
                if emp and emp.get("model"):
                    candidates.append(str(emp["model"]).strip())
            except Exception:
                pass
        if run.get("driver"):
            candidates.append(str(run["driver"]).strip())
        lower_map = {str(k).lower(): v for k, v in models_cfg.items() if isinstance(v, dict)}
        entry = None
        for name in candidates:
            if name in models_cfg and isinstance(models_cfg[name], dict):
                entry = models_cfg[name]
                break
            if name.lower() in lower_map:
                entry = lower_map[name.lower()]
                break
        if not entry:
            return None
        in_rate = entry.get("input_per_1m")
        out_rate = entry.get("output_per_1m")
        if in_rate is None and out_rate is None:
            return None
        try:
            tin = float(u.get("tokens_in") or 0)
            tout = float(u.get("tokens_out") or 0)
            cost = (tin / 1_000_000.0) * float(in_rate or 0.0) + (tout / 1_000_000.0) * float(out_rate or 0.0)
        except (TypeError, ValueError):
            return None
        return round(cost, 8)

    @staticmethod
    def _driver_log_sections(text: str) -> tuple[str, str, bool]:
        """Split a driver.log into `(stdout, stderr, has_markers)`."""
        has_out = "--- stdout ---" in text
        has_err = "--- stderr ---" in text
        if not has_out and not has_err:
            return text, "", False
        stdout_s = ""
        stderr_s = ""
        if has_out:
            after_out = text.split("--- stdout ---", 1)[1]
            if "--- stderr ---" in after_out:
                stdout_s, stderr_s = after_out.split("--- stderr ---", 1)
            else:
                stdout_s = after_out
        elif has_err:
            stderr_s = text.split("--- stderr ---", 1)[1]
        return stdout_s, stderr_s, True

    @classmethod
    def _usage_from_driver_log(cls, pattern: str, text: str, cumulative: bool = False) -> dict | None:
        """Parse usage lines across BOTH stdout and stderr, deduplicating mirrored streams."""
        if not pattern or not text:
            return None
        stdout_s, stderr_s, has_markers = cls._driver_log_sections(text)
        if not has_markers:
            return drivers.usage_from_lines(pattern, text, cumulative=cumulative)
        out_hits = [m.group(0) for m in re.finditer(pattern, stdout_s)]
        err_hits = [m.group(0) for m in re.finditer(pattern, stderr_s)]
        if out_hits and err_hits:
            if out_hits == err_hits:
                combined = "\n".join(out_hits)
            else:
                seen_out = list(out_hits)
                merged = list(out_hits)
                for h in err_hits:
                    if h in seen_out:
                        seen_out.remove(h)
                    else:
                        merged.append(h)
                combined = "\n".join(merged)
            return drivers.usage_from_lines(pattern, combined, cumulative=cumulative)
        if out_hits:
            return drivers.usage_from_lines(pattern, stdout_s, cumulative=cumulative)
        if err_hits:
            return drivers.usage_from_lines(pattern, stderr_s, cumulative=cumulative)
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
                    u = {k: f[k] for k in ("tokens_in", "tokens_out", "tokens_total", "cost", "tool_calls", "duration_s", "build", "model")
                         if f.get(k) is not None}
        except (json.JSONDecodeError, isolation.IsolationError, ValueError):
            pass
        e = env.get("usage") if isinstance(env.get("usage"), dict) else {}
        for k in ("tokens_in", "tokens_out", "tokens_total", "cost", "tool_calls", "duration_s", "build", "model"):
            if u.get(k) is None and e.get(k) is not None:
                u[k] = e[k]
        # A run that reached collect_output but never submit — crash-close, lease sweep —
        # still left driver.log: the same usage lines collect_output would have parsed,
        # read back through the driver's own declared pattern. usage.json and the
        # envelope's claim still win; this only fills what they never recorded.
        if (u.get("tokens_in") is None or u.get("cost") is None) and run.get("driver"):
            try:
                d = drivers.get(self.home, run["driver"])
                text = isolation.read_agent_file(
                    self.home.run_dir(run["id"]) / "driver.log")
                if text:
                    u_line = self._usage_from_driver_log(
                        d.usage_line, text,
                        cumulative=bool(getattr(d, "tokens_cumulative", False)))
                    if u_line:
                        for k in ("tokens_in", "tokens_out", "tokens_total", "cost"):
                            if u.get(k) is None and u_line.get(k) is not None:
                                u[k] = u_line[k]
            except Exception:
                pass
        if u and u.get("cost") is None:
            est = self._estimate_usage_cost(u, run, env)
            if est is not None:
                u["cost"] = est
        if u.get("build") is None and run.get("driver"):
            build = self._driver_build(run["driver"])
            if build:
                u["build"] = build
        return u or None

    @staticmethod
    def _context_telemetry(meta: dict | None) -> dict | None:
        """The prompt-side half of a run's telemetry, from `compile_context`'s meta.

        Only what was measured: chars against the budget, the sections the budget cut (parsed
        out of `degraded`, which is where the bundle already records them), recall and KB
        counts. A field the bundle did not measure is absent, never a zero that reads as a
        measurement — the same rule `usage.json` follows.
        """
        if not meta:
            return None
        truncated: list[str] = []
        for d in meta.get("degraded") or []:
            for marker in ("truncated '", "budget exhausted before '", "reserved for recall before '"):
                if marker in d:
                    title = d.split(marker, 1)[1].split("'", 1)[0]
                    if title and title not in truncated:
                        truncated.append(title)
                    break
        return {
            "context_chars": meta.get("chars"),
            "context_budget": meta.get("budget"),
            "sections_kept": len(meta.get("sections") or []),
            "truncated_sections": truncated,
            "memory_recall_hits": (meta.get("recall_items") or 0) + (meta.get("recall_episodes") or 0),
            "kb_routing_count": meta.get("kb_routed"),
            "kb_search_calls": meta.get("kb_searches"),
            "kb_search_hits": meta.get("kb_hits"),
        }

    def _collect_run_telemetry(self, run_id: str) -> dict:
        """Everything the run directory itself can still say, for `runs.telemetry` (0046).

        Three bounded sources, each read defensively — telemetry must never be the reason a
        submit fails:

        - `brief.json.context`: the prompt side, written at claim by `_context_telemetry`;
        - `usage.json`: harness-measured extras beyond tokens (guard blocks, tool errors);
        - `refusals.jsonl`: the policy denials the harness recorded, counted here because the
          envelope's own `refusals` list is the body's claim and this file is the harness's.
        """
        out: dict = {}
        rdir = self.home.run_dir(run_id)
        try:
            brief = json.loads(isolation.read_agent_file(rdir / "brief.json") or "{}")
            ctx = brief.get("context") if isinstance(brief, dict) else None
            if isinstance(ctx, dict):
                out.update({k: v for k, v in ctx.items() if v is not None})
        except Exception:
            pass
        try:
            text = isolation.read_agent_file(rdir / "usage.json")
            if text:
                u = json.loads(text)
                if isinstance(u, dict):
                    for key in ("guard_blocks", "guard_block_top", "tool_error_count"):
                        if u.get(key) is not None:
                            out[key] = u[key]
        except Exception:
            pass
        try:
            text = isolation.read_agent_file(rdir / "refusals.jsonl")
            if text:
                reasons: dict[str, int] = {}
                n = 0
                for line in text.splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    n += 1
                    try:
                        r = json.loads(line)
                        why = str(r.get("reason") or r.get("rule") or "?")[:120]
                    except ValueError:
                        why = line[:120]
                    reasons[why] = reasons.get(why, 0) + 1
                if n:
                    out["policy_refusals"] = n
                    out["refusal_top"] = sorted(reasons.items(), key=lambda kv: -kv[1])[:3]
        except Exception:
            pass
        return out

    def _persist_run_telemetry(self, run_id: str) -> None:
        try:
            data = self._collect_run_telemetry(run_id)
            if data:
                self.work.set_run_telemetry(run_id, data)
        except Exception:
            pass   # telemetry must never be the reason a submit or a sweep fails

    def _verify_execution_telemetry(self, work_id: str, verify_node: dict) -> dict | None:
        """The execute run this verify stage judges, as the KERNEL measured it.

        An isolated verifier cannot read the operator-owned `runs/<id>/driver.log`
        — correctly — so its brief used to carry no run telemetry at all, and a
        verifier that tried to confirm the harness even ran was guessing
        (measured live 2026-12-22: verify runs failed acceptance citing a
        driver.log they could never have opened). The kernel reads its own
        runtime dir and attests the numbers; the verifier checks the executor's
        claims against them instead of taking them on faith. Every field is
        read defensively: telemetry must never be the reason a claim fails.
        """
        try:
            needs = self.work.needs(verify_node["id"])
            if not needs:
                return None
            ex_id = needs[0]
            row = self.wconn.execute(
                "SELECT * FROM runs WHERE task_id=? AND kind='execute' "
                "ORDER BY started_at DESC, rowid DESC LIMIT 1", (ex_id,)).fetchone()
            if row is None:
                return None
            run = dict(row)
            tel: dict = {
                "run_id": run["id"], "driver": run.get("driver"),
                "status": run.get("status"), "exit_code": run.get("exit_code"),
                "duration_s": run.get("duration_s"),
                "tokens_in": run.get("tokens_in"), "tokens_out": run.get("tokens_out"),
                "tokens_total": run.get("tokens_total"),
            }
            # driver.log: bytes prove the harness ran; the tail digest lets a
            # verifier match an excerpt without being handed the log itself.
            log_path = run.get("log_path")
            if log_path:
                try:
                    p = Path(log_path)
                    size = p.stat().st_size
                    tel["driver_log_bytes"] = size
                    with p.open("rb") as fh:
                        fh.seek(max(0, size - 4096))
                        tel["driver_log_tail_digest"] = (
                            "sha256:" + hashlib.sha256(fh.read()).hexdigest()[:16])
                except OSError:
                    pass
            # The execute stage's own result row carries the lint-gate verdict
            # the submit path computed; absent means the gate never ran.
            body = (self.work.output(ex_id) or {}).get("body") or {}
            lg = body.get("lint_gate")
            tel["lint_gate_status"] = (
                ("passed" if lg.get("passed") else "failed") if isinstance(lg, dict)
                else "not_run")
            # The approved plan's writes fingerprint vs the tree NOW: True means
            # the declared write paths moved since approval — the execute's own
            # writes landing is the expected case; False on a 'success' result
            # is the suspicious one. None when the plan declared no writes.
            plan = self.work.approved_plan(work_id)
            pbody = ((plan or {}).get("output") or {}).get("body") or {}
            fp = pbody.get("writes_fingerprint")
            if fp:
                ex_task = self.work.get(ex_id)
                tel["declared_writes_changed"] = (
                    staleness.fingerprint(ex_task.get("workdir"),
                                          pbody.get("writes") or []) != fp)
            else:
                tel["declared_writes_changed"] = None
            # Housekeeping writes the read-only attribution already excused —
            # recorded as kernel events on the execute task, replayed here so
            # the verifier sees them without reading the event log.
            tel["housekeeping_concurrent_writes"] = [
                str(r[0]).split(":", 1)[1].strip()
                for r in self.wconn.execute(
                    "SELECT note FROM events WHERE entity='task' AND entity_id=? "
                    "AND note LIKE 'housekeeping_concurrent_write:%' "
                    "ORDER BY seq DESC LIMIT 20", (ex_id,))]
            return tel
        except Exception:
            return None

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
            all_of = [run_policy.refusal_detail(r)
                      for r in (env.get("refusals") or disk_refusals)]
            env = {**env, "refusals": all_of,
                   "blockers": [*env.get("blockers", []),
                   *[f"refused: {r.get('tool', '?')} under policy"
                     + (f" ({r.get('rule') or r.get('policy_rule')})"
                        if (r.get('rule') or r.get('policy_rule')) else "")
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
            # Honest cost: harness-reported cost, else `[pricing.models."<model>"]` fallback
            # computed in `_run_usage`. If neither exists, keep `cost = None` (never coerce
            # missing cost to fake 0.0).
            cost = (u or {}).get("cost")
            if u:
                self.work.set_run_usage(run_id, u.get("tokens_in"), u.get("tokens_out"), cost,
                                         u.get("tool_calls"), u.get("duration_s"), u.get("build"),
                                         tokens_total=u.get("tokens_total"))
            self._persist_run_telemetry(run_id)
            if not self.readonly:
                if u:
                    self.budget_ledger.reconcile(
                        run_id, tokens_in=u.get("tokens_in"), tokens_out=u.get("tokens_out"), cost=cost)
                else:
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
            # WAVE-3 LINT GATE: the promotion above already landed the run's
            # diff, so the claim-time `dept_lint` baseline can be diffed — a
            # NEW error rewrites the result to a bounded-retry failure with
            # `{rule_id, path, why, fix_hint}` evidence; pre-existing errors pass.
            lint_diff = self._lint_gate_diff(run_id, work, env)
            if lint_diff is not None and not lint_diff.passed:
                ev = [f"{f.get('rule_id')} {f.get('path') or ''}: "
                      f"{f.get('why') or f.get('message') or ''}"
                      + (f" (fix: {f['fix_hint']})" if f.get("fix_hint") else "")
                      for f in lint_diff.new_errors]
                note = (f"lint gate: {len(lint_diff.new_errors)} new dept_lint "
                        f"error(s) in `{lint_diff.scope}`: " + " | ".join(ev))[:1800]
                env = {**env, "outcome": "failure",
                       "summary": f"lint gate rejected the result: "
                                  f"{len(lint_diff.new_errors)} new dept_lint error(s)",
                       "blockers": [*env.get("blockers", []), note],
                       "lint_gate": lint_diff.to_dict()}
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
            # Honest cost: harness-reported cost, else `[pricing.models."<model>"]` fallback,
            # else `None` (never coerce missing cost to fake 0.0).
            cost = (u or {}).get("cost")
            if u:
                self.work.set_run_usage(run_id, u.get("tokens_in"), u.get("tokens_out"), cost,
                                        u.get("tool_calls"), u.get("duration_s"), u.get("build"),
                                        tokens_total=u.get("tokens_total"))
            self._persist_run_telemetry(run_id)
            if not self.readonly:
                if u:
                    self.budget_ledger.reconcile(
                        run_id, tokens_in=u.get("tokens_in"), tokens_out=u.get("tokens_out"), cost=cost)
                else:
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
        refusals = [run_policy.refusal_detail(r)
                    for r in (env.get("refusals") or disk_refusals)]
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
        # Phase 8B: closed-loop N-ops evolution tracking (only when control_plane.enabled=true).
        try:
            from holon.execution import plane_bridge as _pb
            _pb.record_evolution_progress(self, work, run, stage, env, out, exit_code)
        except Exception:
            pass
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
        ex = self.work.linked_stage(v, "execute")
        if ex is None:
            return {}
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

