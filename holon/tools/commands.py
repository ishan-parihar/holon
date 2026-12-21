"""`holon help` and the distribution's command reference.

`holon help` prints the registry as a terminal table. This module is the same registry as
prose: `docs/COMMANDS.md` is generated from it (`python3 -m holon.tools.commands`), so a command
that exists and is not documented is a lint finding rather than a reader's surprise.

Why generated rather than written: a hand-written reference of 119 commands is a document that
starts wrong on the day a command is added and is never corrected. The one-line help each
command already declares (`@command(..., "what it does")`) is the smallest honest description,
and every command necessarily has one because `command()` requires it.
"""

from __future__ import annotations

from collections import defaultdict

from holon.core import runtime_hooks

# The families, in the order a new agent reads them: what the organization IS, then what work
# flows through it, then how it stays healthy, then how the machine it runs on is managed.
FAMILY_ORDER = [
    ("getting started", "org", "hr", "emp", "intake", "whoami", "chair-channels", "drivers"),
    ("the work graph", "task", "plan", "approval", "claim", "submit", "run", "run-script",
     "verify", "dispatch", "process", "enter",
     "dispatches", "post-execute", "audit", "merge-audit"),
    # `topic` sits here because a topic binding IS a department-shaped thing -- it points a
    # conversation at the employee who holds it, and AD-007's whole point is that the kernel mints
    # that pointer rather than the adapter inferring it. A reader looking for "who owns this thread"
    # should not have to know whether the answer is a department or a conversation.
    ("a system (department)", "dept", "topic", "venture", "workspace", "bylaws", "scope", "smoke"),
    # `migrate` sits with the operations that change the instance on disk: it applies schema
    # migrations and snapshots first, and R7 made it the ONLY thing that may -- a database that is
    # behind refuses to open rather than upgrading itself. A reader looking for "how do I upgrade
    # this instance" should not have to know whether the answer is an operation or a capability.
    ("operating the instance", "migrate", "backup", "backup-r2", "restore", "doctor", "lint", "admit", "web"),
    # the capability registry: what this organization can do, searchable and sortable. It sits
    # beside `bylaws` because a unit manifest IS the registry, and these are its readers. `cap` is
    # the graph view of the same registry -- closure, impact, the daily audit -- so it is named
    # here beside `capability`, and a command group with no family is the reader's surprise the
    # reference pack exists to prevent.
    ("capabilities", "capability", "cap"),
    # `plugin` is the capabilities family's installation half: a plugin is a portable bundle of the
    # five payload kinds the capability registries already load (W3-1), so its one door belongs
    # beside the two readers of that registry rather than under a family of its own.
    ("capabilities", "plugin"),
    # `dream` belongs beside `memory`: it is the offline pass over the same store, and its proposals
    # become memory items. A separate family would tell a reader it is a different subsystem.
    ("knowledge", "kb", "memory", "dream", "recall", "law", "ad", "playbook", "graph"),
    # `memory rule`/`memory rules` are set by the Chair and read by everyone, so they sit with the
    # rules the Chair writes rather than with the memory store's own readers
    ("rules", "memory rule", "memory rules"),
    ("skills", "skill"),
    # the automations that are work (`schedule`, `operation`) and the one registry that sees the
    # other estate too (`automation`: the systemd timers and crontab entries this instance records
    # and does not run). They sit together because "what runs here?" is one question, and a reader
    # who has to know which of two families to look in has not been answered.
    # `lifecycle` sits here because it GOVERNS the two above it: every operation, wake schedule and
    # adopted unit has a lifecycle row, and `lifecycle` is its only reader and writer. A command
    # group with no family is the reader's surprise this pack exists to prevent -- lint said so for
    # `lifecycle` from the round it was added.
    # `service` sits here for the same reason: it is the reader/writer of the supervised
    # child processes the daemon runs — "what runs here?" covers daemons AND schedules.
    ("recurring work and objectives", "schedule", "operation", "automation", "objective",
     "lifecycle", "service"),
    # the Chair's own surface: what needs you (as structure, for a channel to render), and
    # the one rule that says whether a sender is you. They sit together because they are the
    # two halves of a channel — the rows and the identity — and because the 2026-10-24 audit
    # found both of them built and unread.
    # the two drives' ledger (docs/design/2026-11-18-the-two-drives-in-tandem.md): the record
    # manifest is what is KEPT, the variation ledger is what was TRIED to deserve keeping, and the
    # census is the only reader that puts the two against what is actually on disk. All three were
    # built as one mechanism and a reader who has to know which of three families to look in has not
    # been answered -- which is the whole reason this pack exists.
    ("the two drives' ledger", "manifest", "census", "variation"),
    # `window` is the other half of "what needs me": `digest` is what the Chair is told, `window` is
    # what happened while nobody was watching. Same question, same reader. `ux` is the same
    # question at the surface layer: the projections and the audited command router every operator
    # front-end (web, telegram, briefing) reads and acts through.
    ("the Chair's surface", "digest", "chair-check", "window", "ux", "board", "brief"),
    ("communication", "msg"),
    # `observe`/`trace` are the phase-2 debugging surface: the live dashboard and the causal
    # debugger, reads over the same signals the checks above watch.
    ("intactness", "lint", "doctor", "watchdog", "supervisor", "gc", "backup", "restore", "keys",
     "guards", "incident", "observe", "trace", "evolve", "janitor"),
    # `policy` is the guardrail wall's git-facing half (`check-staged`, `install-hook`):
    # the same altitude-scoped path denies `check_write_access` enforces post-run,
    # applied to a staged diff — trust-boundary business, so it sits with permit/harness.
    ("isolation: the trust boundary", "isolation", "broker", "mcp", "adapter", "permit",
     "harness", "policy"),
    ("the harness contract", "contract", "classify", "route"),
    # `queues` sits with `status`/`metrics` because it is the same question at a different
    # resolution: status says whether the instance is alive, queues says how deep the five
    # chokepoints are. It is read-only and answers a question every ranking needs.
    ("the instance", "init", "status", "tick", "events", "charter", "metrics", "queues", "config",
     "guide", "help"),
]

# Each family's one-line framing, so a reader knows why these commands are together.
FAMILY_BLURB = {
    "getting started": "what the organization is, who works in it, and who you are to it",
    "the work graph": "work flows through a fixed pipeline; these move it",
    "a system (department)": "a department is one holon: a mission, staff, reach and checks",
    "knowledge": "what the organization has learned, and the rules it operates from",
    "skills": "the standard skills library: list, read, tailor, extend and export",
    "recurring work and objectives": "work that repeats on a clock, and work that owns an outcome",
    "communication": "asking a colleague, and reaching another department",
    "intactness": "checks that watch the live instance, and the housekeeping they trigger",
    "isolation: the trust boundary": "the Chair's boundary between agents and credentials",
    "the harness contract": "how a harness proves it speaks the contract",
    "the instance": "the machine the organization runs on",
}


def by_family(manifest: list[dict] | None = None) -> list[tuple[str, list[dict]]]:
    """The registry grouped into families, every command exactly once, in FAMILY_ORDER."""
    if manifest is None:
        fn = runtime_hooks.get("cli.manifest")
        manifest = list(fn()) if fn is not None else []
    groups: dict[str, list[dict]] = defaultdict(list)
    for c in manifest:
        groups[c["command"].split()[0]].append(c)
    out = []
    for family, *roots in FAMILY_ORDER:
        rows = [c for r in roots for c in sorted(groups.get(r, []), key=lambda c: c["command"])]
        if rows:
            out.append((family, rows))
    # a command family a future agent adds without extending FAMILY_ORDER is still listed,
    # under a family that says so, rather than vanishing from the reference
    known = {r for _, *rest in FAMILY_ORDER for r in rest}
    for root in sorted(set(groups) - known):
        out.append((f"unclassified: {root}", groups[root]))
    return out


def render() -> str:
    lines = [
        "# Commands",
        "",
        "Every command the distribution registers, generated from the registry (`holon help` prints",
        "the same table; regenerate with `python3 -m holon.tools.commands`). A command that exists and",
        "is not in this file fails `holon lint` — so this file can never drift from the code.",
        "",
        "**Actor classes** (law 8): every command declares who may call it.",
        "",
        "| Class | Who |",
        "|---|---|",
        "| `chair` | the Chair (a `--token`, or the Chair key on a trusted path) |",
        "| `employee` | an employee, with their own key or a run token |",
        "| `intake` | a department's intake key: it may file work into that department, nothing else |",
        "| `any` | anyone holding any credential, plus the kernel calling itself |",
        "| `kernel` | the heartbeat's own calls, never a person or an agent |",
        "",
        "**Exit codes.** Every command answers with one of these. They were real and documented "
        "nowhere -- 13 commands branch on a non-zero an agent must act on, and exactly one said so "
        "in its help.",
        "",
        "| Code | Means |",
        "|---|---|",
    ] + [f"| `{c}` | {m} |" for c, m in (runtime_hooks.get("cli.EXIT_CODES") or ())] + [
        "",
        "**Output.** Every command answers one JSON value on stdout under `--json` -- an object, or "
        "an array of rows -- and renders the same value as text without it, so parse `--json`. The "
        "one exception is `recall`, whose payload is prose. A usage error answers "
        "`{\"error\": \"usage\", \"message\": …}`; a refusal answers "
        "`{\"error\": \"<Kind>\", \"message\": …}`.",
        "",
    ]
    for family, rows in by_family():
        blurb = FAMILY_BLURB.get(family)
        lines.append(f"## {family}")
        if blurb:
            lines.append("")
            lines.append(f"*{blurb}.*")
        lines.append("")
        lines.append("| Command | Actor | What it does |")
        lines.append("|---|---|---|")
        for c in rows:
            opts = "".join(f" `{o}`" for o in c["options"])
            pos = "".join(f" <{p}>" for p in c["positionals"])
            name = f"`holon {c['command']}`{opts}{pos}"
            help_text = str(c["help"]).replace("|", "\\|")
            lines.append(f"| {name} | {c['actor']} | {help_text} |")
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":  # python3 -m holon.tools.commands > docs/COMMANDS.md
    import importlib
    importlib.import_module("holon.cli")  # registers cli.* hooks only when run as a script
    print(render(), end="")
