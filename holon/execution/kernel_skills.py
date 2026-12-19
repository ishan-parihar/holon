"""Skill integrity, exports, write checks, promotion and contract-breach mixin.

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


class SkillsMixin:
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
        versions = {}
        if applied:
            for name in {c["skill"] for c in changes}:
                pb = playbooks.read(self.skills, slug, name)
                if pb:
                    v = playbooks.bump(self.skills, slug, name, pb["version"])
                    versions[name] = v
                    with write_txn(self.wconn):
                        self.work._event("skill", f"@{slug}/{name}", f"v{pb['version']}", f"v{v}",
                                         f"playbook refined by {work['id']}", actor="kernel")
            # The upgrade guard's record: previous contents + the versions this change minted,
            # so `efficiency.audit` can judge the upgrade against before/after telemetry and
            # revert it if the healthy artifact got worse. Recorded only on `applied` — a
            # rejected change left the files untouched and has nothing to judge.
            from holon.execution import efficiency
            efficiency.record_upgrade(self, work, slug, changes, before, versions)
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
        # Telemetry is the run's own record, not the envelope's: a body that died before it
        # could hand a result still has a brief, a usage file and a refusals log — and this
        # path returns before every stage branch that would have persisted them (0046).
        self._persist_run_telemetry(run["id"])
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

