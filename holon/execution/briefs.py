"""Briefs: the harness-neutral handoff between the kernel and an agent.

The brief for a stage is rendered from its role skill (`BRIEF_OF_STAGE`), resolved through the skill
layers, so a department's tailored playbook is what its employees receive.

    runs/<run_id>/BRIEF.md      stage instructions (any harness can read markdown)
    runs/<run_id>/brief.json    the same, machine-readable (includes the run token and the department's
                               resolved secrets: mode 0600)
    runs/<run_id>/identity.md   who the employee is (for harnesses that put it in the system prompt)
    runs/<run_id>/context.md    compiled context bundle
    runs/<run_id>/result.json   WRITTEN BY THE AGENT: the result envelope
    runs/<run_id>/trajectory.json  optional (H4): the run's ordered steps, kept with the output
    runs/<run_id>/policy.json   the run's reach + budget, compiled at claim (H3+H5)
    runs/<run_id>/driver.log    driver stdout/stderr (push mode only)
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import sys
from pathlib import Path

from holon.capabilities.skills import Library
from holon.core.db import now
from holon.core.paths import Home
from holon.execution import policy as run_policy

from holon.core import vocab

BRIEF_OF_STAGE = {s: (f"holon-{vocab.STAGE_ROLE[s]}", f"briefs/{s}.md") for s in vocab.STAGES}

# The exploration budget, rendered into every stage's brief (R2, the 2026-10-20 bridge plan).
# One place, one number, every stage — so a body can follow it and a reader sees one rule.
#
# The measurement that made it a rule: one body spent 66 tool calls and hit its
# 40-iteration cap hunting `schemas/plan-result.schema.json` — a file the brief never asks
# for — while the brief had already named the exact path to write and the exact JSON shape.
# A budget a body can follow carries a number; a budget without one is a hope.
BUDGET = ("Read the context and your skill, and consult **at most three more sources**. The result "
          "shape is in this brief — do not search for a schema, a template or a reference file, and do "
          "not read Holon's own source to plan. When the budget is spent, write the result with what "
          "you have: a thin result is rework, an unfinished run is nothing.")

# The lane ladder and what a body costs, rendered into every stage's brief (2026-11-12). One place,
# every stage — so the rule reaches the agent that decides, not only the Chair who reads the law.
#
# The measurement that made it a rule: one body run spends ~173K input tokens (live instance,
# 2026-10-31; the same figure `complexity_floor` prices an `agent` step at). A body woken for work
# a command could do is therefore the most expensive mistake the organization makes, and the rule
# was in BYLAWS §10 and in the kernel's grading — reachable only by an agent that volunteered
# `holon law show bylaws`, and structurally unreachable by a planner, because the plan-stage
# grade-floor section carried no `steps` for `complexity_floor` to price.
#
# A budget the reader cannot act on is a hope, so this section names the action: say it in your
# result, and the kernel turns it into work (a one-off `holon task script`, or a recurring
# operation) that an approver approves and no body ever runs.
LANES = ("**Cheapest lane first, and the cheapest one has to be ASKED for.** **script** is the kernel "
         "running an approved command — no body, and nothing spent; **fast** is one body; **full** is "
         "two to six. Work starts in `full`, because the kernel will not guess that a piece of work "
         f"is deterministic. **One body run costs a measured {vocab.BODY_RUN_INPUT_TOKENS}** "
         f"(live instance, {vocab.BODY_RUN_MEASURED_ON}).\n\n"
         "So: if this job can be a command, say so — name it in your result (`proposals`), or name "
         "the kind of job the department keeps repeating. A body's repeated work becomes a command: "
         "the department's operator drafts it, an approver reads the command before it runs, and "
         "after that the kernel runs it with no body and nothing spent.\n\n"
         "The department's own numbers — the cost of one verified result, and the share of its work "
         "in a body-waking lane — are measured, and past a bound a department retro is due.")


def holon_command(home: Home) -> str:
    """How an agent invokes the kernel from any shell, as an ABSOLUTE command.

    It said `holon` when an installed launcher was on the *kernel's* PATH — and the agent's PATH is
    not the kernel's. Measured 2026-11-14 inside the isolation: the runner's PATH is
    `/usr/local/sbin:/usr/local/bin:/usr/bin`, the launcher lives in `~/.local/bin`, and
    `command -v holon` finds nothing — so a brief that told a body to run `holon …` told it to run
    a name that does not resolve, and the broker (which is the whole point: it authorizes by run
    token) was never reached. Invoking the launcher by absolute path returns the live answer
    (`rc=0`), and the agent can already execute the distribution's `bin/holon` and read its package,
    so the absolute path is the whole fix: the agent gets the CLI without the kernel's authority,
    because the CLI is a thin client that forwards to the broker.
    """
    # A LAUNCHER ON PATH IS NOT NECESSARILY THIS KERNEL. `~/.local/bin/holon` is a shim that
    # hard-codes its own checkout and PREPENDS it to PYTHONPATH, so a body that runs it while the
    # kernel was imported from a different tree talks to a different Holon than the one that
    # prepared its run. Measured 2026-11-21: any worktree carrying a new memory migration failed
    # the supervisor conformance suite with "this instance was migrated by a newer Holon (unknown
    # memory migrations: 0011_dream_lease.sql)", because the shim's tree did not know the
    # migration the worktree's tree had just applied. The conformance body does exactly what a
    # real body does -- it shells out to `holon` -- so the defect was on the production path, not
    # only in the test.
    #
    # The running kernel's own package root is the one that can read the database it prepared, so
    # prefer `-m holon` whenever the launcher resolves somewhere else. `kernel_env` already
    # prepends that root to PYTHONPATH; this is the same rule applied to the command string.
    here = Path(__file__).resolve().parents[2]
    found = shutil.which("holon")
    if found and Path(found).resolve().parent.parent == here:
        exe = shlex.quote(found)
    else:
        exe = f"{shlex.quote(sys.executable)} -m holon"
    return f"{exe} --home {shlex.quote(str(home.root))}"


def kernel_env(home: Home) -> dict[str, str]:
    pkg_parent = str(Path(__file__).resolve().parents[2])
    pythonpath = os.pathsep.join(p for p in (pkg_parent, os.environ.get("PYTHONPATH", "")) if p)
    # The contract (docs/CONTRACT.md §1) promises the body "the kernel command to run from any
    # shell (also `holon` on PATH)", and `HOLON` alone is only half of that: `HOLON` is one
    # command string, while a body shells out to `cat`, `grep`, `which` and the harness's own
    # launcher by bare name. Measured live 2026-10-30, after the adapter home was chowned and
    # the harness booted: the body read its brief in full, produced a complete envelope, and
    # could not hand it in — `PATH` was empty, so nothing its brief named resolved. The
    # 2026-10-26 ledger row fixed this exact name for `Kernel._exec`'s isolated branch
    # (`_check_env` merges a safe base), and that guard passed while the seam a real dispatch
    # takes — `drivers.run`, which builds its environment from `run_env` + `driver_env` — still
    # had no base. One rule, two spawn paths, only one covered.
    # No credentials: the kernel's own `HOLON_CHAIR_KEY`/`HOLON_KEY` never reach a harness (the
    # run() isolated branch drops them explicitly, and the non-isolated one drops them here).
    safe_path = os.environ.get("PATH") or "/usr/local/bin:/usr/bin:/bin"
    # HOME IS NOT A CREDENTIAL, AND A SCRIPT WITHOUT ONE CANNOT FIND ITSELF. Measured live
    # 2026-11-22: `company-kb-regrade.sh` begins `set -uo pipefail` and then `cd "$HOME/holon/..."`
    # on the next line, so the script lane -- which hands a command this allowlist and nothing
    # else -- killed it with `HOME: unbound variable` on a daily clock, at streak 4, for days. The
    # script was right to fail loudly; the environment was wrong to omit a variable every shell
    # user takes for granted. It is not a secret, it does not widen the trust boundary, and the
    # allowlist's purpose -- keeping CREDENTIALS out of a command's reach -- is untouched by it.
    return {"HOLON_HOME": str(home.root), "PYTHONPATH": pythonpath, "HOLON": holon_command(home),
            "PATH": safe_path, "HOME": os.environ.get("HOME") or str(Path.home())}


def build(home: Home, run: dict, node: dict, context_md: str, library: Library | None = None,
          dept: str | None = None, employee: dict | None = None, identity_md: str | None = None,
          token: str | None = None, scope: dict | None = None, policy: dict | None = None,
          secrets: dict[str, str] | None = None, telemetry: dict | None = None,
          run_telemetry: dict | None = None, shard: str | None = None) -> Path:
    stage = run["kind"]
    d = home.run_dir(run["id"])
    d.mkdir(parents=True, exist_ok=True)
    result_path = d / "result.json"
    if result_path.exists():
        result_path.unlink()
    workdir = node.get("workdir") or str(d)
    (d / "context.md").write_text(context_md)
    if identity_md:
        (d / "identity.md").write_text(identity_md)
    skill, file = BRIEF_OF_STAGE[stage]
    lib = library or Library(home)
    holon = holon_command(home)
    variables = dict(
        run_id=run["id"], task_id=node["id"], work_id=node["parent_id"] or node["id"], stage=stage,
        context_md=str(d / "context.md"), result_path=str(result_path), workdir=workdir, holon=holon,
        envelope_path=str(d / "envelope.schema.json"))
    md = lib.render(lib.read(skill, file, dept), variables)
    # R2 (the 2026-10-20 bridge plan): the exploration budget is rendered here, once, for
    # every stage — not copied into each brief. Seven copies of one paragraph is exactly
    # the redundancy the bridge plan set out to remove, and the kernel's own lint says so
    # ("dry.paragraph"). The budget is the kernel's rule, so the kernel states it.
    md = md.rstrip() + "\n\n## Your budget\n\n" + BUDGET
    # The lane ladder and the price of a body, rendered here for every stage — one copy, every
    # brief. The rule decides which lane a job takes and what a body's repeat costs, so it belongs
    # where the body reads, not only in the law the Chair reads.
    md = md.rstrip() + "\n\n## What a body costs\n\n" + LANES
    if scope and (scope["roots"] or scope.get("read_roots") or scope["commands"] or scope["act_commands"]):
        cmds = scope["commands"] + (scope["act_commands"] if vocab.POSTURE[stage] == "act" else [])
        md = md.rstrip() + "\n\n## Your reach\n\n" + (
            f"Beyond `{workdir}` and this run's directory, you may work in: "
            + ", ".join(f"`{r}`" for r in scope["roots"]) + ".\n" if scope["roots"] else "") + (
            "You may read (never write): " + ", ".join(f"`{r}`" for r in scope.get("read_roots") or [])
            + " — pooled units are their owners' work; ask through `msg request`.\n" if scope.get("read_roots") else "") + (
            "Commands granted to your department: " + ", ".join(f"`{c}`" for c in cmds) + ".\n" if cmds else "") + \
            "Anything else is outside your department's scope: say so in your result instead of working around it.\n"
    # G-d (measured 2026-10-21): the observe posture's own commands were compiled into policy.json
    # and rendered nowhere, so a body that could read policy.json saw a list it had been told
    # nothing about — and a body that could not had no shell at all. The reach section is where a
    # body learns what it may run; state the posture's own list here, once, for every stage, so the
    # machine-readable policy and the human-readable brief cannot disagree.
    if vocab.POSTURE[stage] == "observe":
        md = md.rstrip() + "\n\n## Reading what you plan\n\n" + (
            "You may run these read-only commands (they are in this run's `policy.json`): "
            + ", ".join(f"`{c}`" for c in run_policy.observe_commands()) + ".\n\n"
            "Use them to see the current state before you plan it. Anything that would change state "
            "is not yours at this stage: the executor runs with a different reach, so plan the "
            "change and let it make it.\n")
    if run_telemetry:
        # Kernel-attested, computed by the kernel for THIS verify stage's execute
        # run — the isolated verifier cannot read the operator-owned driver.log,
        # so this block is the only truthful telemetry it will ever see. It is a
        # measurement, not a claim: the executor's own summary is in context.md.
        md = md.rstrip() + "\n\n## Execution telemetry (kernel-attested)\n\n" + (
            "Measured by the kernel for the execute run under verification "
            f"(`{run_telemetry.get('run_id')}`). Trust these numbers over any the "
            "result asserts; you cannot and need not open the run's own log.\n\n"
            + "\n".join(f"- `{k}`: `{v}`" for k, v in run_telemetry.items())) + "\n"
    (d / "BRIEF.md").write_text(md)
    # R-09: the run carries the department-resolved library, so a body that loads skills from
    # disk sees one copy of every skill — a department fork is the only version it is offered.
    # Deliberately not registered with the harness exports: a run's snapshot is written once,
    # before the body runs, and is never refreshed underneath it.
    # M2 (2026-10-24): "one copy of every skill" means one copy of every skill *this employee
    # may hold*. The whole-library export measured 50,325 chars where an executor's own
    # membership rule names 13,303 — every role the employee does not hold is a token cost the
    # brief never asked for. The rule is the same one `skill list --as` ships and tests
    # (protocol skills + one holon-<role> per role held + the employee's extra skills), so this
    # applies an existing policy at one more site; the stage's own role skill is added whether
    # or not the record names it, and `skill show` still resolves any skill by name from the
    # library — nothing is lost, only un-auto-loaded.
    names: list[str] | None = None
    if employee:
        # The NAME rule is a naming convention, and the CATALOG reads a different one: `skill list
        # --as head` maps a role to a skill by the skill's own frontmatter (`roles: [head,
        # steward]`), while this export maps it by name (`holon-<role>`). Measured 2026-11-13:
        # `holon-operator` and `holon-system-design` both declare `roles: [head, steward]`, so the
        # catalog lists them for a head or a steward and NO run directory ever contained them --
        # the only route to them was `holon skill invoke`, which an observe fence does not grant.
        # So the export now asks the same question the catalog asks, and adds the name convention
        # beside it: one set, two ways of being named, neither of them a secret.
        held = set(employee["roles"])
        by_frontmatter = {m["name"] for m in lib.catalog(dept)
                          if held & set(m.get("roles") or [])}
        names = sorted({"holon-employee", "holon-collaboration", "holon-memory"}
                      | {f"holon-{r}" for r in held}
                      | by_frontmatter
                      | set(employee.get("skills") or []) | {skill})
    lib.export(d / "skills", variables, names=names, dept=dept)
    # OPEN-3: the resolved skill set this run loaded, recorded on the run so skill evidence has a
    # join. `names` is None for a body with no employee (the whole instance library); resolve it
    # the same way `export` does so the recorded set is exactly what was materialized, not a guess.
    resolved_skills = sorted(names if names is not None else lib.names(dept))
    # The envelope's schema, written beside the brief rather than pointed at in the distribution.
    # A body that has to know the exact shape it must write was previously told "do not read
    # Holon's source" while the distribution — which holds schemas/ — was in its read reach, so the
    # one artifact it needed was both visible and forbidden and it spent its budget hunting for it.
    # Rendered from the contract (the one writer of the rules, law 5), so it can never drift.
    from holon.core import contract as _contract
    (d / "envelope.schema.json").write_text(_contract.schema_text(stage))
    if policy:
        # The ONE writer of policy.json (holon/execution/policy.py). This used to be a
        # copy-paste of that helper's body, so the helper was dead and the copy nobody
        # read was the one that ran -- a stricter mode or a checksum added to the helper
        # would have changed nothing. The mode is not cosmetic: 0640 is what lets the
        # enforcing harness READ the policy it must enforce (CONTRACT §10, H-07/H-08).
        from holon.execution import policy as _policy
        _policy.write_policy(d, policy)
    bj = d / "brief.json"
    bj.write_text(json.dumps({
        "run_id": run["id"], "task_id": node["id"], "work_id": node["parent_id"], "stage": stage,
        # The causal id the whole run carries: the work's root task id, propagated to the
        # worker's environment as HOLON_TRACE_ID and onto runs/dispatches/events rows (0046).
        "trace_id": node.get("root_id") or node["id"],
        # What the context bundle cost and cut, measured at compile — the run's telemetry row
        # reads it back so `runs.telemetry` records the prompt side, not just the token side.
        "context": telemetry,
        # The kernel-attested execute-run telemetry a verify brief carried (None elsewhere).
        "execution_telemetry": run_telemetry,
        "role": vocab.STAGE_ROLE[stage], "posture": vocab.POSTURE[stage],
        "employee_id": employee["id"] if employee else None, "employee_name": employee["name"] if employee else None,
        "employee_slug": slug(employee["name"]) if employee else None,
        "brief_md": str(d / "BRIEF.md"), "context_md": str(d / "context.md"),
        "skills": str(d / "skills"),
        "identity_md": str(d / "identity.md") if identity_md else None, "result_path": str(result_path),
        "workdir": workdir, "holon": holon, "lease_until": run.get("lease_until"), "token": token,
        "envelope": str(d / "envelope.schema.json"), "skill": skill, "scope": scope or {"name": "org"},
        # The work-DB shard this run lives on (`venture:<slug>` etc., None/"holding" on the
        # holding shard). `drivers.run_env` stamps it as HOLON_SCOPE so the body's `holon`
        # calls — broker-forwarded or in-process MCP — resolve the run token against the
        # shard that minted it instead of always the holding DB (2026-12-22: scoped runs
        # could not submit at all; approve seats cannot write result.json).
        "shard": shard,
        "policy": str(d / "policy.json") if policy else None,
        "secrets": secrets or {},   # G8: dept key files, resolved at claim; 0600 like the token above
        "resolved_skills": resolved_skills,   # OPEN-3: the skill set this run loaded, for skill evidence
        "created_at": now()}, indent=2))
    bj.chmod(0o600)
    return d


def slug(name: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-") or "employee"


def load(home: Home, run_id: str) -> dict:
    return json.loads((home.run_dir(run_id) / "brief.json").read_text())
