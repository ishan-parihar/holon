"""The organization's vocabulary: every enumeration Holon uses, defined once.

Code imports these; SQL CHECK constraints, CLI choices, JSON Schemas and documentation tables
are generated from or linted against them (`holon lint`, pack SCHEMA). Never copy a list.
"""

from __future__ import annotations

# ── the bylaws: six roles, and the pipeline stage each one performs ─────────
ROLES = ("head", "researcher", "planner", "executor", "verifier", "steward")

# A stage is one unit of work done by one role. A work node's pipeline is a chain of stages.
#
# TWO REVIEW STAGES, TWO BRANCHES. They used to share one name, `retro`, created by two
# mechanisms with opposite purposes -- so every evolution loop read a queue the immune branch
# owns and cannot drain. The split:
#
#   retro   FAILURE ANALYSIS -- what went wrong. A failed run, a failed verification, a second
#           rejected plan. The immune branch's queue.
#   repair  REMEDIATION -- what should change. A department's metric breach, its proposal
#           backlog, its repeated manual work. The evolution branch's queue.
#
# The ROLE is the same (the steward keeps a department healthy and learning); the QUEUE each
# stage drains is what differs, and that is the entire point. Never collapse them back into one
# name.
#
# 0032 widened the tasks.stage CHECK to admit `repair`; this is the enumeration it widened it
# TOWARD. Landing the migration without this line is the exact drift `lint`'s schema.vocab
# rule exists to catch, and it caught it: the database would accept a stage the kernel could
# not name.
STAGES = ("research", "shape", "plan", "approve", "execute", "verify", "retro", "repair")
STAGE_ROLE = {"research": "researcher", "shape": "head", "plan": "planner", "approve": "head",
              "execute": "executor", "verify": "verifier", "retro": "steward",
              "repair": "steward"}
ROLE_STAGES = {r: tuple(s for s in STAGES if STAGE_ROLE[s] == r) for r in ROLES}
# observe = may read anything, must change nothing outside Holon's records; act = changes the world
POSTURE = {s: ("act" if s == "execute" else "observe") for s in STAGES}
LEASE_S = {"research": 1800, "shape": 900, "plan": 1800, "approve": 900, "execute": 3600, "verify": 1200,
           "retro": 1200, "repair": 1200}

# ── nodes ────────────────────────────────────────────────────────────────
# a work node has no stage; it holds stages (its pipeline) and/or child work nodes
WORK_STATUSES = ("blocked", "open", "waiting", "needs_input", "done", "failed", "cancelled")
STAGE_STATUSES = ("ready", "claimed", "done", "failed", "cancelled")
# Named so a surface can wait on one of them without restating the literal. `adapters/telegram`
# asked for `--status ready` as a string, which is a second definition of this enum: rename the
# value here and the surface silently renders an empty board. Same reason CHAIR is named.
STAGE_READY = "ready"
TERMINAL = ("done", "failed", "cancelled")
SOURCES = ("chair", "agent", "audit", "schedule", "kernel", "intake")
RISKS = ("low", "normal", "high", "irreversible")
GRADE_NAMES = {0: "plain", 1: "minor", 2: "significant", 3: "major", 4: "critical"}
PRIORITIES = (0, 1, 2, 3, 4)
# how a piece of work is run, cheapest first: the kernel runs an approved command (script); one agent
# session plans and acts on plain (G0) work (fast); the full pipeline of separate stages (full)
LANES = ("script", "fast", "full")

# ── an operation's steps ───────────────────────────────────────────────────
# An operation is one unit of work that repeats: a job the organization runs on a clock or on a
# trigger. Its steps are the vocabulary that makes it more than "agent or script", because a
# revenue operation is mostly cheap decisions with one expensive part.
#
# Measured on the live instance, 2026-10-31: an agent run spends ~173K input tokens, and the
# The measurement itself, named, so the brief and the price agree. It used to be a literal in three
# files (grading's reason string, the brief's text, BYLAWS) with no guard that they matched, and the
# brief is the one a body reads: the grade could say one number and the brief another.
BODY_RUN_INPUT_TOKENS = "~173K input tokens"
BODY_RUN_MEASURED_ON = "2026-10-31"
# importable revenue operations declare 37.4 agent fires a day (~13M tokens/day) against 5
# script-only operations that cost nothing. A `branch_one` is the construct that closes that gap:
# run the free script first, and wake a body only on the days the script came back empty.
#
# The loop kinds (for_loop, while_loop) are ABSENT ON PURPOSE, and the guard
# `tests/test_operations.py` holds them out. A loop is a second way to repeat work beside two the
# organization already has and polices: the task DAG (`task_needs`: a node is ready only when
# everything it needs is done) and a schedule (`0 6 * * *`). It is also the one step kind with no
# ceiling, and the ceiling is where the cost lives. They wait for a measurement from a real run --
# specifically, an operation that must walk a variable-length list and proves slower or noisier as
# N stages than as one looping step.
#
# WHAT EACH KIND MEANS, because the DAG dispatches on it (work.materialize_steps):
#   script      the kernel runs `command` in the script lane: free, no body
#   shell       the kernel runs `command` as a shell line: free, no body
#   call        the kernel calls another operation by name: free, no body
#   sleep       the kernel waits `seconds`: free, no body
#   agent       a BODY is woken to do this step: the cost the organization prices
#   branch_one  a conditional edge: it runs its dependants only when exactly one trigger ended
#               in the branch's outcome (`on`, default `failure`)
#   branch_all  a conditional edge: it runs its dependants only when every trigger ended in the
#               branch's outcome (`on`, default `failure`)
#
# `agent` was ADDED on 2026-11-05, and the reason is a defect this file's own consumers carried:
# `grading._complexity_floor` priced `kind == "agent"` (a step that wakes a body raises the floor)
# and `startswith("branch")` (an operation that escalates from a branch to a body is G3) -- but
# "agent" was NOT in this tuple, and `contract.step_problems` refuses any kind that is not. So the
# two rules that price an escalation were unreachable: an operation that runs a free script and wakes
# a body only when the script came back empty priced as FREE. The vocabulary and the grader disagreed
# about the same list, and the grader was the one nobody could see. One list, one meaning.
STEP_KINDS = ("script", "shell", "branch_one", "branch_all", "sleep", "call", "agent")
# How the kinds split by WHO runs them -- the DAG dispatches on this, so it lives beside the
# vocabulary it splits (and a guard proves the split covers every kind).
STEP_KINDS_KERNEL = ("script", "shell", "call", "sleep")   # the kernel runs it: no body, no tokens
STEP_KINDS_BODY = ("agent",)                               # a body is woken: the cost the grade prices
STEP_KINDS_BRANCH = ("branch_one", "branch_all")           # a conditional edge, not a node
STEP_KINDS_DOC = "the loop kinds (for_loop, while_loop) are absent on purpose: a loop repeats work, " \
                 "the DAG and a schedule already do, and a step with no ceiling is the one that spends"

# The verbs that reach people outside the organization: the kernel names them so it can decide
# outside-reach from a job's own words, without asking a decision model that may be off, rate-limited
# or down. A job whose title or intent names one of these is held at G3 (and G4 in a pilot
# department) whatever the model says. It is a floor, not a ceiling: the model can still hold a job
# whose words name no verb.
OUTSIDE_REACH_VERBS = (
    "apply", "applications", "blitz", "cold-email", "cold-outreach", "comment", "dm", "email",
    "emailing", "followup", "follow-up", "invoice", "mail", "message", "messageing", "order",
    "outreach", "post", "post-job", "posting", "publish", "replies", "reply", "send", "sending",
    "submit", "tweet",
)

# The shell's own outside-reach vocabulary: the tools that reach another machine, another person
# or another privilege. `OUTSIDE_REACH_VERBS` is a witness for PROSE ("the job emails clients");
# this one is a witness for a COMMAND, whose words are the tool it runs. `sendmail` does not match
# the verb "mail" (\bmail\b cannot match inside "sendmail"), and a pipe into an interpreter is a
# download-and-run whatever it is called.
COMMAND_REACH_TOOLS = (
    "curl", "wget", "ssh", "scp", "sftp", "rsync", "nc", "ncat", "netcat", "telnet", "ftp",
    "sendmail", "mailx", "smtp", "sudo", "doas",
)
COMMAND_INTERPRETERS = ("sh", "bash", "zsh", "python", "python3", "perl", "ruby", "node")

# stage outcomes (tasks.outcome on a finished stage)
OUTCOMES = {
    "research": ("mapped",),
    "shape": ("accept", "redirect", "cancel"),
    "plan": ("plan", "decompose", "needs_input"),
    "approve": ("approve", "reject"),
    "execute": ("success", "partial", "failure", "noop"),
    "verify": ("pass", "fail"),
    "retro": ("done",),
    "repair": ("done",),
}

# ── runs ─────────────────────────────────────────────────────────────────
RUN_STATUSES = ("running", "succeeded", "failed", "timeout", "abandoned")
# Why a run failed, read from the harness's own log (holon.execution.failure). One vocabulary: the
# kernel writes it on the run row, the Command Center's run ledger and the native `holon_run` read
# it, and the incident that names a failing stage names it too. Before this the cause lived only in
# a log file: the 2026-11-06 terrain audit read 362 failed runs' logs by hand and found that 263 of
# them were one permission fault and 40 were one route timeout — four causes behind 341 failures,
# none of them visible to the operator who has to fix them.
FAILURE_CLASSES = (
    "permission",            # the process was refused a path it needed
    "route_timeout",         # the model route did not answer in time
    "missing_dependency",    # a library or binary the harness needs is not there
    "invalid_configuration", # the harness's own configuration did not parse
    "tools_refused",         # the seat refused the harness's calls
    "no_output",             # the harness wrote nothing before it was stopped
    "deadline",              # it spoke, and was stopped at its deadline anyway
    "unknown",               # the log does not say
)

# How a DISPATCH ended. A dispatch is the heartbeat's child process: it is spawned, it does the
# claiming, and it reports what happened. The four words are the whole vocabulary, because the
# question the AOS could not answer before 2026-11-12 was exactly this one -- "did the work
# happen, and if not, why not?" -- and the answer lived in a log file with no consumer.
#
#   dispatched     -- it claimed work and ran it.
#   refused        -- it did not claim work, and it says why (over budget, backing off, ...).
#   crashed        -- it died. The traceback is in the dispatch log; the row says it happened.
#   spawn_failed   -- it never started: the heartbeat could not even launch it.
DISPATCH_OUTCOMES = ("dispatched", "refused", "crashed", "spawn_failed")

# ── people and authority ─────────────────────────────────────────────────
EMPLOYEE_STATUSES = ("probation", "active", "paused", "retired")
CHAIR = "chair"
EXECUTIVE = "executive"
# who may run a command (the command registry declares one per command; R3 enforces it)
ACTOR_CLASSES = ("chair", "employee", "intake", "any", "kernel")

# ── memory ───────────────────────────────────────────────────────────────
MEMORY_KINDS = ("fact", "decision", "constraint", "preference", "lesson", "open_question", "glossary", "artifact")
STEERING_KINDS = ("constraint", "decision", "preference")
PERSONAL_KINDS = ("lesson", "preference")
CONFIDENCE = ("low", "medium", "high")

# ── messages and schedules ───────────────────────────────────────────────
MESSAGE_KINDS = ("dm", "channel", "request", "question", "answer", "proposal")
SCHEDULE_KINDS = ("wake", "recurring")

# ── the Chair's digest ───────────────────────────────────────────────────
# What a digest row can BE: what the Chair owes, and what the organization is telling them.
# These four were an *unowned* enumeration -- literals in `service.digest_rows` and again in
# `adapters/telegram/holon_telegram.py`, declared nowhere, so law 5 could not see them and a
# fifth kind added at the writer made every reader render "nothing is owed" instead. Declaring
# them here is what lets `lint` fail when a reader and a writer disagree about the set.
#
#   decision -- a yes/no the Chair owes: `approve?` or `sampled for your review`
#   question -- an answer the Chair owes: a question on work, or one from a body
#   incident -- the organization needs a fix: the verb is "open it and read"
#   notice   -- nothing owed: the classifier being down, a digest line with no id
DIGEST_KINDS = ("decision", "question", "incident", "notice")
# Named for the same reason STAGE_READY and CHAIR are: a surface that must COMPARE against one
# of them should not restate the string. `adapters/telegram` branched on `kind == "decision"`,
# which is a second definition of this enum that no rename would ever reach.
DIGEST_DECISION = "decision"
DIGEST_QUESTION = "question"
DIGEST_INCIDENT = "incident"
DIGEST_NOTICE = "notice"
# The kinds that ask something of the Chair, so a row of one of these is *owed* and the digest
# is not finished until it has been answered. `notice` is deliberately not among them.
DIGEST_KINDS_OWED = ("decision", "question")
# What a surface's BUTTON does with a row of each kind, as (label, callback action). It lives
# HERE rather than in a surface for two reasons. First, law 5: the mapping is a property of the
# vocabulary, not of one adapter -- a second surface should not have to rediscover it. Second,
# `tests.test_core.NoDeadVocabulary` scans `holon/` and `tests/`, NOT `adapters/`, so a named
# constant whose only reader is an adapter reads as dead and fails the guard; the mapping is
# what makes these constants answerable from inside the kernel.
DIGEST_ACTIONS = {
    DIGEST_DECISION: ("Approve", "approve"),
    DIGEST_QUESTION: ("Answer", "answer"),
    DIGEST_INCIDENT: ("Open", "show"),
    DIGEST_NOTICE: ("Open", "show"),
}
# The verb a row's callback runs, for any kind -- the one place the answer lives.
DIGEST_VERBS = {kind: verb for kind, (_label, verb) in DIGEST_ACTIONS.items()}

# ── skills ───────────────────────────────────────────────────────────────
SKILL_KINDS = ("protocol", "role", "operation", "playbook")

# ── the balance reading: the two drives, measured ────────────────────────
#
# The two drives share one uncapped `[budget]`, and the Chair's ruling withdrew the only thing that
# used to regulate the split: the plasticity cap. What replaces it is a READING -- four measures of
# what each drive actually did and owes -- reported every period and gated on nothing
# (docs/design/2026-11-18-the-two-drives-in-tandem.md §4.1, and §5 item 2). A reading that gated
# before it had been observed for a period goes red for reasons unrelated to drift, and the reader
# learns to skim it.
#
# The names live here because three places read them: the module that computes them, the surface
# that prints them, and the test that says the list is exactly these four. Law 5: one definition.
BALANCE_MEASURES = ("repair_load", "integrity_debt", "exploration_rate", "exploration_debt")
# Which drive each measure belongs to. Agape (integrity) keeps what exists true; Eros (evolution)
# finds what should exist. A measure answering to both would be measuring the coupling rather than
# a drive -- and the coupling object itself is not built (2026-11-18 F1).
BALANCE_DRIVES = ("integrity", "evolution")
BALANCE_DRIVE_OF = {"repair_load": "integrity", "integrity_debt": "integrity",
                    "exploration_rate": "evolution", "exploration_debt": "evolution"}
# Whether a measure was read, or has no source yet. UNMEASURED is not zero and not an error: it is
# the reading's word for "the system does not record that yet", and it always travels with a
# reason. A fabricated zero is the one outcome that makes the reading worse than nothing, because
# it is indistinguishable from health.
MEASURE_STATES = ("measured", "unmeasured")

# ── the Record Manifest: one object, two writers, disjoint fields ─────────
#
# One row per artifact CLASS -- a kind the organization keeps, not a file. The eight fields are the
# whole object, and the design's coupling is a partition of them (docs/design/2026-11-18-the-two-
# drives-in-tandem.md §4.2):
#
#   Branch E (evolution)   carrier, owner, consumer, surface, and `fitness`
#   Branch I (integrity)   `expiry` and `supersedes`
#
# `class` is the key both name. Neither branch may write the other's columns, and that refusal is
# the mechanism rather than a style rule: it is what makes the drives two instead of one, and it is
# asserted field by field in `tests/test_manifest.py`. The tuples below are one partition expressed
# several ways, and a test holds them to it -- a field in two sets, or in none, is a hole in the
# coupling that no writer would notice.
MANIFEST_FIELDS = ("class", "carrier", "owner", "consumer", "expiry", "supersedes", "fitness", "surface")
# Written once, by Branch E, at birth. Not writable afterwards by either branch: a class whose
# carrier or consumer changes is a new class with a `supersedes` link, because the census row and
# the expiry condition belong to the class that was surveilled.
MANIFEST_BIRTH_FIELDS = ("class", "carrier", "owner", "consumer", "surface")
MANIFEST_DRIVES = ("integrity", "evolution")
MANIFEST_INTEGRITY = "integrity"
MANIFEST_EVOLUTION = "evolution"
MANIFEST_DRIVE_FIELDS = {"integrity": ("expiry", "supersedes"), "evolution": ("fitness",)}
# The reverse index, so a refusal can name the branch that owns the field a caller reached for.
MANIFEST_DRIVE_OF_FIELD = {f: d for d, fs in MANIFEST_DRIVE_FIELDS.items() for f in fs}
# The word Branch E writes when it has no evidence yet. It is a VALUE, not an absence, and the
# difference is the whole point: "declared but unpopulated" must be sayable, and a fabricated
# fitness claim is worse than an honest `none`. NULL means nothing was declared -- and a class with
# neither this nor an expiry is what `lint`'s manifest pack fails.
MANIFEST_FITNESS_NONE = "none"
# Branch I's census states. `expiry_owed` is the state a class is BORN in: Branch I owes it an
# expiry condition. `satisfied` is written by `set_expiry` and means one is set.
MANIFEST_CENSUS = ("expiry_owed", "satisfied")
MANIFEST_EXPIRY_OWED = "expiry_owed"
MANIFEST_SATISFIED = "satisfied"
