"""Authority, identity, decisions, script-hash binding, approval gates and triggers mixin.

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


class AuthorityMixin:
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
            # The same door `_exec` opens: a `holon …` inside the command self-forwards through
            # the broker instead of opening work.db directly — which the agent user's ACL denies,
            # measured as `unable to open database file` on every daily capability-doctor firing.
            environ.setdefault("HOLON_BROKER", iso["broker"])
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
        # PER-TICK PROBE MEMO (hardening wave B): the class-check, guard and invariant loops
        # can all name the SAME [checks.class] command, and each used to pay its full
        # subprocess cost — measured live, one ~23 s health script ran three times per tick
        # (~59 s of every ~97 s tick). The memo lives only inside `_tick_locked`: `tick()`
        # arms it and disarms it, so a CLI or post-tick `_exec` never reads a stale answer,
        # and an `alive` callback (a caller that must observe liveness mid-run) is never
        # memoized. Check commands are read-only probes by contract; memoizing can only make
        # them run FEWER times, never change what they answer within one tick.
        key = None
        if alive is None and getattr(self, "_exec_memo_active", False):
            key = (cmd, cwd, tuple(sorted(env.items())), float(timeout_s), alive_every_s)
            hit = self._exec_memo.get(key)
            if hit is not None:
                return hit
        iso = self.isolation
        poll = {"alive_every_s": alive_every_s} if alive_every_s is not None else {}
        if iso:
            # the same safe base the non-isolated branch gets: `_check_env` strips the Chair,
            # employee and run credentials and adds HOLON_HOME — and carries PATH, without which
            # a spawn sees only the shell's built-in default (measured live 2026-10-26:
            # /usr/local/sbin:/usr/local/bin:/usr/bin, omitting ~/.local/bin where every granted
            # harness lives, so a bare `sourcehound` failed with 127 though the binary was
            # granted; the caller's env still overrides any name). The runner adds nothing.
            base = {**self._check_env(), **env}
            # HOLON_BROKER is the one name the allowlist cannot know: it is the address of the
            # door the command's own `holon …` calls need. Without it an agent-side `holon`
            # opens work.db directly and dies on the ACL — measured 2026-12-08 as
            # `unable to open database file` on EVERY firing of the daily capability-doctor
            # gate (the command was right, the lane never told it where the organization was).
            # The broker's actor gate decides what the forwarded command may do; the name
            # itself grants nothing the agent user did not already reach.
            base.setdefault("HOLON_BROKER", iso["broker"])
            code, out, err = isolation.run(iso["runner"], cmd, cwd, base, timeout_s,
                                           alive=alive, **poll)
        else:
            code, out, err = drivers.execute(cmd, cwd, {**self._check_env(), **env}, timeout_s,
                                             alive=alive, **poll)
        result = (code, out + err)
        if key is not None:
            self._exec_memo[key] = result
        return result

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
        mgr = None
        if e.get("reports_to"):
            try:
                mgr = self.org.employee(e["reports_to"])
            except LookupError:
                # `reports_to` may name an employee on ANOTHER shard — a venture
                # department head legitimately reports to the holding exec, and
                # this kernel only sees its own shard's employees table. Measured
                # live 2026-12-20 on venture:oss-growth: Iris's reports_to pointed
                # at a holding employee id, and every claim that built her
                # identity card died on LookupError. The card degrades to
                # "reporting to the Chair", which is the truthful reading from
                # inside this shard.
                mgr = None
        auth = [r for r in self.org.authority_table() if r["approver"] == approver_ref(e["id"])]
        return identity_card(e, mgr, auth, self.org.review(e["id"]), self.org.predecessors(e["id"]))

    # ── decisions (the Chair's gate, and any delegated approver's) ────────
    def decide(self, ref: str, decision: str, note: str | None = None, recurring: bool = False,
               review_run: str | None = None, decider: str | None = None) -> dict:
        if decision == "approve":
            from holon.execution import plane_bridge as _pb
            try:
                _appr = self.work.resolve_approval(ref)
                _wk = self.work.get(_appr["parent_id"])
                _pbody = ((self.work.plan_for_approval(_appr["id"]) or {}).get("output") or {}).get("body") or {}
                _dslug = self._dept_slug(_wk.get("dept_id"))
                _ak = str(_pbody.get("action_kind") or "").strip().lower()
                if not _ak and str(_wk.get("task_class") or "").strip().lower() == "objective":
                    _ak = "objective.approve"
                if _ak in _pb.BOARD_ONLY_ACTIONS or _ak == "kernel.mutate":
                    _alt = _pb.actor_altitude_for(self, decider or self.actor, _wk.get("dept_id"))
                    _gate = _pb.check_contract_scoped(
                        self,
                        dept_slug=_dslug,
                        action_kind=_ak,
                        actor_altitude=_alt,
                        process_id=str(_pbody.get("process_id") or _wk.get("project_ref") or ""),
                        task_id=_appr["id"],
                        work_id=_wk["id"],
                        target_id=_wk["id"],
                        summary=f"approve {_ak} denied for altitude {_alt} on {_wk.get('title') or _wk['id']}",
                        requested_by=decider or self.actor,
                    )
                    if _gate is not None and not _gate["allowed"]:
                        raise TransitionError(
                            f"contract_denied ({_gate['code']}): {_gate['reason']}"
                            + (f" — {_gate['remediation']}" if _gate.get("remediation") else "")
                        )
            except TransitionError:
                raise
            except Exception:
                pass
        out = self.work.decide(ref, decision, note, recurring, review_run, decider=decider)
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
        if decision == "approve":
            # APPROVED-COMMAND CONTENT BINDING (hardening wave A): the command string is
            # immutable in the ledger, but the file it names is agent-writable. Bind the
            # resolved files' digests NOW — at the moment a person (or the pre-authorized
            # policy) signed off — so `run_script` can refuse bytes that changed after.
            self._bind_script_hashes(out.get("plan"), by=out.get("decider") or self.actor,
                                     work_id=work["id"])
        return out

    def _bind_script_hashes(self, plan: dict | None, *, by: str | None,
                            work_id: str | None = None) -> None:
        """Store `settings['script_hash:<cmd-key>']` for every kernel-run command a plan
        body carries — the top-level `command` AND each `operation_steps` command (a
        firing's step nodes inherit the operation's approval, so they bind here too).

        First binding wins: an approval that lands twice (a re-decide, a copied plan)
        never rewrites the digest the first signature covered. A command with no
        resolvable file binds nothing — there are no bytes to protect.
        """
        try:
            body = ((self.work.output(plan["id"]) or {}).get("body") or {}) if plan else {}
        except Exception:
            return
        for cmd in operation_commands(body):
            files = script_file_digests(cmd, self.home)
            if not files:
                continue
            key = "script_hash:" + script_command_key(cmd)
            if self._setting(key):
                continue
            payload = {"sha": script_digests_fingerprint(files), "files": files,
                       "at": now(), "by": by}
            try:
                with write_txn(self.wconn):
                    self.wconn.execute("INSERT OR REPLACE INTO settings VALUES (?,?)",
                                       (key, json.dumps(payload, separators=(",", ":"))))
                if work_id:
                    self.work._event("task", work_id, None, None,
                                     f"script hash bound: {cmd[:120]}", actor="kernel")
            except Exception:
                pass    # a binding that cannot be written must not break the approval itself

    def _script_hash_verdict(self, cmd: str) -> tuple[bool, str | None]:
        """`(ok, why)` for firing `cmd`: the stored digest must match the files NOW.

        No stored binding means a plan approved before this gate existed — the first
        fire binds it (grandfather semantics, recorded on the work) rather than refusing
        work the organization already authorized. A binding that cannot be read is not a
        refusal either: this is an integrity check, not the availability path — but it IS
        recorded so the gap is visible.
        """
        files = script_file_digests(cmd, self.home)
        if not files:
            return True, None
        key = "script_hash:" + script_command_key(cmd)
        stored = self._setting(key)
        if stored is None:
            payload = {"sha": script_digests_fingerprint(files), "files": files,
                       "at": now(), "by": "first-fire (pre-hash plan)"}
            try:
                with write_txn(self.wconn):
                    self.wconn.execute("INSERT OR REPLACE INTO settings VALUES (?,?)",
                                       (key, json.dumps(payload, separators=(",", ":"))))
            except Exception:
                pass
            return True, "bound-on-first-fire"
        try:
            want = json.loads(stored).get("sha")
        except (ValueError, AttributeError):
            want = None
        if want and script_digests_fingerprint(files) != want:
            changed = sorted(p for p in files
                             if (json.loads(stored).get("files") or {}).get(p) != files[p])
            return False, ("approved script bytes changed since approval: "
                           + (", ".join(changed[:3]) or "content digest differs"))
        return True, None

    def _admit_or_raise(self, command: str, *, kind: str = "script",
                        dept: str | None = None, workdir: str | None = None) -> dict:
        """The universal admission gate at a creation seam (hardening wave B).

        Runs `integrity.admit.gate_command` — verdict cache → legacy baseline → full battery —
        and raises `admit.AdmitError` (a ValueError carrying `.findings`/`.envelope`) when the
        candidate fails. The envelope is the constraint-as-context payload: error_code,
        file:line, the invariant broken, exact fix steps and a copy-paste command, so a small
        agent that wrote the script can repair it from the refusal alone.

        `[admit] enabled = false` / `enforce = false` in holon.toml disables enforcement
        (the checker `holon admit` keeps working either way).
        """
        from holon.integrity import admit as _admit
        verdict = _admit.gate_command(self, command, dept=dept, workdir=workdir)
        if not verdict.get("ok"):
            findings = verdict.get("findings") or []
            first = findings[0] if findings else {}
            raise _admit.AdmitError(
                findings,
                f"admission refused for `{command[:120]}`: {first.get('message', 'failed checks')} "
                f"({first.get('error_code', 'unknown')}) — fix and re-check with `holon admit "
                f"<script> --json`")
        return verdict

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
        # 0.5: AN INCIDENT'S FIX REGISTERS ITS GUARD BEFORE THE CLOSE, so the close is atomic --
        # a closed incident always leaves something that re-checks it (a guard or a waiver). A
        # no-guard fix then refuses to close (the law); the kernel's own sweep closes with
        # actor="kernel" and records its guard/waiver itself, so it is exempt.
        node = self.work.get(ref)
        pre = self.work.get(node["parent_id"]) if node and node.get("parent_id") else None
        if verdict == "pass" and pre and pre.get("task_class") == "incident":
            self._register_guard(pre)
        out = self.work.verify(ref, verdict, note, run_id)
        if out["work"]["status"] == "done":
            out["skill_changes"] = self.apply_skill_changes(out["work"])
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
        # CADENCE (hardening wave B): the bound probes are estate-wide health scripts —
        # measured live, one ~23 s command ran inside EVERY 2-minute tick across the
        # guards and invariants loops. `[cadence] class_check_every_min` (0 = every
        # tick, the default) throttles only the PROBE execution: binding validation
        # still runs every tick, and a skipped probe can only delay a gate's RE-ARM —
        # the fail-safe direction — never admit work a check would have refused.
        every = int(((self.config.get("cadence") or {}).get("class_check_every_min", 0)) or 0)
        probe_due = True
        if every:
            last = self._setting("class_check_ts")
            probe_due = not (last and last > (datetime.now(timezone.utc)
                                             - timedelta(minutes=every)).strftime(
                                                 "%Y-%m-%dT%H:%M:%S.%fZ"))
            if probe_due:
                with write_txn(self.wconn):
                    self.wconn.execute(
                        "INSERT OR REPLACE INTO settings VALUES ('class_check_ts', ?)", (now(),))
        # class_checks is class -> check NAME, and two classes may name the same repair
        # (`permission` and `tools_refused` are one boundary family). The check's answer cannot
        # differ between them, so it runs ONCE per sweep -- iterating the mapping naively ran a
        # shared probe twice every heartbeat.
        by_name: dict[str, str] = {}
        for failure_class, name in sorted(bound.items()):
            by_name.setdefault(name, failure_class)
        for name, failure_class in sorted(by_name.items()):
            spec = classes.get(name)
            if not spec:
                # A name nothing runs. Reported once, as a doctor finding would be, rather than
                # silently skipped: this is the exact state the binding exists to prevent.
                out.append({"class_check": name, "failure_class": failure_class,
                            "error": f"[checks.class.{name}] does not exist: the binding is dead"})
                continue
            if not probe_due:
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
        from holon.core.paths import DIST as _dist_path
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
            spec = ((self.config.get("checks") or {}).get("class") or {}).get(binding, {})
            cmds = spec.get("commands", [])
            if not cmds:
                # A binding whose class is gone is a corpus defect, not a runtime incident: the doctor's
                # ad.dead_binding reports it, and minting an incident per record per tick would make the
                # incident stream the noise the binding exists to remove.
                continue
            code, tail = 0, ""
            # The DECLARED timeout, same as _class_check_triggers: passing a private 120 here gave
            # the same probe a different _exec signature than the guards loop's call, so the per-tick
            # memo saw two distinct calls and ran the ~23 s health script twice every heartbeat.
            for cmd in cmds:
                c, tt = self._exec(cmd, str(self.home.root), {},
                                   float(spec.get("timeout") or 120))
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
        canon = normalize_authority_subject(approver)
        return self.org.employee(canon[4:])["dept"] if canon.startswith("emp:") else None

    def _earned_authority(self, approver: str, task_class: str | None) -> dict | None:
        canon = normalize_authority_subject(approver)
        pol = self.org.policy(self._approver_dept(canon))
        change = self.org.earned_authority_change(canon, task_class, pol["promote_after"], pol["auto_promote_cap"])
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
        approver = normalize_authority_subject(approver)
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

    # ── the 4-tier approval router (Sprint 4) ────────────────────────────
    def _route_plan_approval(self, work: dict, body: dict, grading: dict) -> dict | None:
        """The Kernel's half of `autonomy.resolve_plan_approval`: gather the live context
        (mode, altitude, grade cap, contract verdict, guardrail-denied writes) and map the
        route to a concrete approver. Returns None under the `supervised` preset, so the
        pre-router `resolve_approver` chain — and every test that pins it — is untouched.
        """
        from holon.execution import plane_bridge
        dept_id = work.get("dept_id")
        dept = self.org.dept(dept_id) if dept_id else None
        dept_slug = dept["slug"] if dept else None
        pol = autonomy.policy(self.config, dept_slug)
        mode = pol.get("mode")
        if mode == "supervised":
            return None
        author = body.get("author")
        emp = self.org.employee(author) if author else None
        altitude = plane_bridge.actor_altitude_for(
            self, f"emp:{author}" if author else self.actor, dept_id)
        task_class = work.get("task_class")
        grade_cap = None
        if emp is not None:
            try:
                grade_cap = self.org.authority_of(approver_ref(emp["id"]), task_class)
            except Exception:
                grade_cap = None
        # The external-action verdict, when the plan declares one: fail-closed verification
        # against the repo's contract (consume=False — routing must not spend the daily cap).
        ea = None
        spend = float(body.get("spend_usd") or 0.0)
        external = bool(body.get("external_action") or body.get("external_effects"))
        if external:
            try:
                from holon.planes.governance import contracts as _contracts
                root = plane_bridge.resolve_repo_root(self.home.root, dept_slug)
                d = _contracts.verify_external_action(
                    root, process_id=str(body.get("process_id") or ""),
                    channel=str(body.get("channel") or ""),
                    clause_id=body.get("clause_id"), entry_rel_path=body.get("entrypoint"),
                    spend_usd=spend, consume=False)
                ea = {"allowed": d.allowed, "code": d.code, "reason": d.reason}
            except Exception as exc:
                ea = {"allowed": False, "code": "CONTRACT_MISSING_OR_INACTIVE",
                      "reason": f"contract verdict unavailable: {exc}"}
        # Guardrail wall: a plan whose declared writes touch the altitude's denied globs can
        # never take policy_auto — the same check the snapshot guard enforces post-run.
        denied = []
        repo_root = work.get("workdir") or (dept or {}).get("root")
        for w in body.get("writes") or []:
            p = str(w)
            if p.startswith(("skill:", "http://", "https://")):
                continue
            ok, rule, reason = run_policy.check_write_access(
                altitude, p, repo_root=repo_root, change_kind="modify")
            if not ok:
                denied.append((p, rule, reason))
        decision = autonomy.resolve_plan_approval({
            "mode": mode, "dept_slug": dept_slug,
            "task": {"task_class": task_class, "risk": work.get("risk"),
                     "dept_id": dept_id, "objective_id": work.get("objective_id")},
            "plan": {"kind": body.get("kind"), "writes": body.get("writes") or [],
                     "external_effects": body.get("external_effects"),
                     "external_action": body.get("external_action"),
                     "apply": body.get("apply"),
                     "writes_fingerprint": body.get("writes_fingerprint")},
            "actor_altitude": altitude, "grade": (grading or {}).get("grade"),
            "grade_cap": grade_cap if grade_cap is not None and grade_cap >= 0 else None,
            "process_bound": bool(body.get("process_id") or work.get("process_id")),
            "ea": ea, "spend_usd": spend,
            "denied_writes": denied,
            "dept_domain": True,
        })
        out = {"route": decision.route, "reason": decision.reason,
               "policy_rule": decision.policy_rule, "decider_label": decision.decider_label,
               "required_grade": decision.required_grade}
        if decision.route == "hod":
            head = self.org.head_of(dept_id)
            out["approver"] = approver_ref(head["id"]) if head else CHAIR
        elif decision.route == "ceo":
            ceo_emp = self.org.ceo()
            out["approver"] = approver_ref(ceo_emp["id"]) if ceo_emp else CHAIR
        elif decision.route == "chair":
            out["approver"] = CHAIR
        return out

