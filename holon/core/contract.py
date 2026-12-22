"""The result contract: what an agent must return for each stage, defined once.

`validate(stage, envelope)` checks an agent's output; `json_schema(stage)` publishes the same rules
as JSON Schema for harness authors (`holon contract schemas` writes schemas/; `holon lint` fails if
the published files drift from this module). No schema library: stdlib only.

Every envelope may also carry the common fields: `learnings` and `decisions` (become memory),
`proposals` (improvements, routed to the department's steward), `refusals` (policy refusals),
`usage` (what the run consumed) and `guard` (an incident fix's regression check).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from holon.core import vocab

MAX_DOC_CHARS = 200_000


@dataclass(frozen=True)
class F:
    type: str                      # text | str | int | num | bool | grade | list | object | text_or_list
    required: bool = False
    enum: tuple = ()
    items: "F | None" = None
    fields: dict = field(default_factory=dict)
    min_items: int = 0
    max_items: int = 0              # 0 = no cap; a list over it is refused where the body is written
    max_chars: int | None = None
    required_if: tuple | None = None   # (other_field, value): required when other_field == value
    lo: int | None = None
    hi: int | None = None
    doc: str = ""


TEXT = F("text")
STR_LIST = F("list", items=F("str"))
MEMORY_ENTRY = F("object", fields={"content": F("text", required=True), "kind": F("str", enum=vocab.MEMORY_KINDS),
                                   "confidence": F("str", enum=vocab.CONFIDENCE)})
PROPOSAL = F("object", fields={"title": F("text", required=True), "intent": F("text", required=True)})
COMMON = {
    "learnings": F("list", items=F("entry", items=MEMORY_ENTRY), doc="lessons (your memory) and facts (the project's)"),
    "decisions": F("list", items=F("entry", items=MEMORY_ENTRY), doc="decisions future work must respect"),
    "proposals": F("list", items=F("entry", items=PROPOSAL), doc="improvements, routed to the steward"),
    "refusals": F("list", items=F("object", fields={
        "tool": F("str", required=True), "reason": F("text", required=True),
        "policy": F("text", doc="the policy.json rule that refused it (roots, writes, commands, budget)"),
        "remediation": F("text", doc="what clears the refusal -- the action, not a restatement of it"),
        "suggested_command": F("text", doc="the command that gets there, when there is one"),
    }), doc="calls your harness refused under policy.json (H3): tool + reason + rule. The kernel treats "
            "them as blockers (rework or escalation), never breaches"),
    "usage": F("object", fields={
        "tokens_in": F("num", lo=0), "tokens_out": F("num", lo=0),
        "tokens_total": F("num", lo=0,
                          doc="the harness's own total when it reports no in/out split — recorded "
                              "as itself, never derived by adding the split (0051)"),
        "cost": F("num", lo=0),
        "tool_calls": F("num", lo=0), "duration_s": F("num", lo=0),
        "build": F("str", doc="the harness build that ran (its version or revision string); pass rates "
                          "group by it and a regression opens incident work (H10)"),
    }, doc="what the run consumed (H4): the kernel records it on the run — budgets and cost per "
           "verified result read it; a usage the driver measured wins over the envelope's claim"),
    "guard": F("object", fields={
        "name": F("str"), "check": F("str"), "timeout": F("num", lo=1),
    }, doc="a fix's regression guard (K-2), on an incident fix's execute result: `check` names a "
           "[checks.class.<name>] entry — the Chair authored the command, the fixer only names it; "
           "registered when the fix verifies, the heartbeat runs it forever, and a failure reopens "
           "the incident"),
    "witnesses": F("list", max_items=32, items=F("object", fields={
        "source": F("str", required=True), "quote": F("text", required=True),
    }), doc="verbatim source quotes (`rel/path` or `rel/path:start:end`) checked deterministically against the workdir"),
    "worker_self_rating": F("num", lo=0, hi=1,
                            doc="non-authoritative worker confidence in [0, 1]; never grants memory or verification admission"),
}
WORK_ITEM = {"title": F("text", required=True), "intent": F("text", required=True), "acceptance": TEXT,
             "dept": F("str"), "task_class": F("str"), "priority": F("int", lo=0, hi=4),
             "lane": F("str", enum=vocab.LANES, doc="fast: one session plans and acts (only work the kernel grades "
                                                   "G0); script: an operation's approved command, run by the kernel"),
             "cron": F("str", doc="makes the item an operation (a recurring job) on this 5-field schedule"),
             "command": F("str", doc="a script operation's command (lane script)"),
             "rubric": STR_LIST}
# A repair's action is a WORK_ITEM plus the two fields the variation ledger needs. docs/design/
# 2026-11-18-the-two-drives-in-tandem.md §4.4: "every proposal names the dimension it opens and the
# surface it will add". They are OPTIONAL because most remediation is ordinary work; when a body
# names them the kernel opens a VARIATION for that action, and the two answers become the
# Differentia's row rather than prose in a summary nothing can count.
REPAIR_ACTION = dict(WORK_ITEM,
                     dimension=F("str", enum=vocab.VARIATION_DIMENSIONS,
                                 doc="the dimension this action varies: automation, protocol, skill, "
                                     "check, staffing or law"),
                     surface=F("str", doc="the surface it will add -- the file, command, class or role "
                                          "it changes"))

SPECS: dict[str, dict[str, dict[str, F]]] = {
    "research": {"": {
        "summary": F("text", required=True, doc="what the terrain looks like, in one paragraph"),
        "terrain": F("list", required=True, items=F("object", fields={
            "content": F("text", required=True), "source": F("text", required=True),
            "kind": F("str", enum=vocab.MEMORY_KINDS), "confidence": F("str", enum=vocab.CONFIDENCE)}),
            doc="one item per fact a planner needs, each with its source"),
        "open_questions": STR_LIST,
    }},
    "shape": {"": {
        "decision": F("str", required=True, enum=vocab.OUTCOMES["shape"]),
        "note": F("text", required=True, doc="why, for the planner and the requester"),
        "title": TEXT, "intent": TEXT, "acceptance": TEXT, "task_class": F("str"),
        "risk": F("str", enum=vocab.RISKS), "priority": F("int", lo=0, hi=4), "assignee": F("str"),
        "dept": F("str", required_if=("decision", "redirect")), "research": F("bool"),
    }},
    "plan": {
        "plan": {
            "kind": F("str", required=True, enum=("plan",)),
            "findings": F("text", required=True), "steps": F("text_or_list", required=True),
            "writes": STR_LIST, "external_effects": STR_LIST, "grade": F("grade"), "assignee": F("str"),
            "risks": TEXT, "rollback": TEXT, "estimate": TEXT, "acceptance": TEXT, "context_refs": STR_LIST,
        },
        "decompose": {
            "kind": F("str", required=True, enum=("decompose",)),
            "rationale": F("text", required=True), "grade": F("grade"),
            # 12 is a decomposition, not a fan-out: every child that names no lane is a full
            # pipeline (1-15 sessions, measured -- see `grading.SESSIONS_PER_WORK`), so an
            # unbounded list is the one place a body can multiply the organization's cost by
            # writing a plan. Measured live: 923 of 944 works run `full`, and no budget bound is
            # on by default.
            "children": F("list", required=True, min_items=2, max_items=12, items=F("object", fields={
                **WORK_ITEM, "assignee": F("str"), "risk": F("str", enum=vocab.RISKS), "workdir": F("str"),
                "after": F("list", items=F("int", lo=0))})),
        },
        "needs_input": {
            "kind": F("str", required=True, enum=("needs_input",)),
            "question": F("text", required=True, doc="one question with options and your recommendation"),
        },
    },
    "approve": {"": {
        "decision": F("str", required=True, enum=vocab.OUTCOMES["approve"]),
        "note": F("text", required_if=("decision", "reject")),
    }},
    "execute": {"": {
        "outcome": F("str", required=True, enum=vocab.OUTCOMES["execute"]),
        "summary": F("text", required=True), "documentation": F("text", required=True, max_chars=MAX_DOC_CHARS),
        "artifacts": STR_LIST, "blockers": STR_LIST, "next_intent": TEXT,
        "writes": F("list", items=F("str"), doc="paths you changed (the fast lane is graded again on them)"),
        "external_effects": F("list", items=F("str"), doc="anything you sent or published outside the organization"),
        "skill_changes": F("list", items=F("object", fields={
            "skill": F("str", required=True), "file": F("str", required=True),
            "content": F("text", required=True, max_chars=MAX_DOC_CHARS), "why": F("text", required=True)}),
            doc="department skill files to write; the approved plan must list each as `skill:<skill>/<file>`, "
                "and the kernel applies them when the work is verified"),
    }},
    "verify": {"": {
        "verdict": F("str", required=True, enum=vocab.OUTCOMES["verify"]),
        "note": F("text", required=True, doc="which criteria were checked, how, and what you found"),
    }},
    "retro": {"": {
        "summary": F("text", required=True), "cause": F("text", required=True, doc="the root cause, not the symptom"),
        "actions": F("list", items=F("object", fields=dict(WORK_ITEM)),
                     doc="each becomes new work in the department, planned and approved like any other; one with a "
                         "`cron` becomes an operation proposal for its approver"),
        "objective_met": F("bool", doc="an objective's review: its key results are met, so it closes"),
    }},
    # The twin of `retro`, and NOT the same contract: `retro` asks what went WRONG (cause,
    # actions), `repair` asks what should CHANGE. A department's metric breach or proposal
    # backlog is a deficiency to remediate, not a failure to explain -- so `cause` is optional
    # here where it is required there, and `summary` names the deficiency and its evidence.
    "repair": {"": {
        "summary": F("text", required=True, doc="the deficiency and the evidence for it, in one paragraph"),
        "cause": F("text", doc="the mechanism behind the deficiency, when the review found one"),
        "actions": F("list", items=F("object", fields=REPAIR_ACTION),
                     doc="each becomes new work in the department, planned and approved like any other; one with a "
                         "`cron` becomes an operation proposal for its approver. An action that names "
                         "`dimension` and `surface` also opens a variation in the Differentia, and is "
                         "assayed before and after"),
    }},
}
assert set(SPECS) == set(vocab.STAGES)


class EnvelopeError(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def _check(path: str, v: Any, f: F, problems: list[str]) -> None:
    t = f.type
    if t == "entry":  # a string, or an object of the item spec
        if isinstance(v, str):
            if not v.strip():
                problems.append(f"'{path}' is empty")
            return
        if not isinstance(v, dict):
            problems.append(f"'{path}' must be a string or an object")
            return
        _check(path, v, f.items, problems)
        return
    if t in ("text", "str"):
        if not isinstance(v, str) or (t == "text" and f.required and not v.strip()):
            problems.append(f"'{path}' must be a {'non-empty ' if f.required else ''}string")
        elif f.enum and v not in f.enum:
            problems.append(f"'{path}' must be one of {list(f.enum)}")
        elif f.max_chars and len(v) > f.max_chars:
            problems.append(f"'{path}' exceeds {f.max_chars} characters")
    elif t == "text_or_list":
        if isinstance(v, list):
            if not v or not all(isinstance(s, (str, dict)) for s in v):
                problems.append(f"'{path}' list must contain strings or objects")
        elif not isinstance(v, str) or not v.strip():
            problems.append(f"'{path}' must be a non-empty string or list")
    elif t == "int":
        if not isinstance(v, int) or isinstance(v, bool) or (f.lo is not None and v < f.lo) or \
                (f.hi is not None and v > f.hi):
            problems.append(f"'{path}' must be an integer" + (f" in {f.lo}..{f.hi}" if f.hi is not None else ""))
    elif t == "num":
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            problems.append(f"'{path}' must be a number")
        elif f.lo is not None and v < f.lo:
            problems.append(f"'{path}' must be >= {f.lo}")
        elif f.hi is not None and v > f.hi:
            problems.append(f"'{path}' must be <= {f.hi}")
    elif t == "bool":
        if not isinstance(v, bool):
            problems.append(f"'{path}' must be true or false")
    elif t == "grade":
        if parse_grade(v) is None:
            problems.append(f"'{path}' must be 0-4 or 'G0'..'G4'")
    elif t == "list":
        if not isinstance(v, list):
            problems.append(f"'{path}' must be a list")
            return
        if len(v) < f.min_items:
            problems.append(f"'{path}' must have at least {f.min_items} items")
        if f.max_items and len(v) > f.max_items:
            problems.append(f"'{path}' must have at most {f.max_items} items: it has {len(v)}. A child that "
                            f"names no lane is a full pipeline, so an unbounded list is an unbounded bill")
        for i, x in enumerate(v):
            _check(f"{path}[{i}]", x, f.items, problems)
    elif t == "object":
        if not isinstance(v, dict):
            problems.append(f"'{path}' must be an object")
            return
        _fields(path + ".", v, f.fields, problems)


def _fields(prefix: str, env: dict, spec: dict[str, F], problems: list[str]) -> None:
    for name, f in spec.items():
        required = f.required or (f.required_if is not None and env.get(f.required_if[0]) == f.required_if[1])
        if env.get(name) is None:
            if required:
                problems.append(f"missing '{prefix}{name}'")
            continue
        _check(prefix + name, env[name], f, problems)


def variant(stage: str, env: dict) -> str:
    variants = SPECS[stage]
    return "" if "" in variants else env.get("kind", "")


# Every field the contract says IS a list, across every stage and variant. Derived from
# the spec — the one writer of the rules — so a new list field is covered the moment it
# is declared, and the shape repair below can never touch a field the contract does not
# call a list.
_LIST_FIELDS: dict[str, F] = {}
for _variants in SPECS.values():
    for _variant in _variants.values():
        for _name, _f in {**_variant, **COMMON}.items():
            if _f.type in ("list", "entry", "text_or_list"):
                _LIST_FIELDS.setdefault(_name, _f)


def _artifact_paths(env: "dict") -> "list[str]":
    """`artifacts` is the permanent record of what a result left behind, and it had no reader:
    the field accepted prose, URLs and typos, so a pointer rotted in `outputs` with nothing to
    notice. An entry is an absolute path or a workdir-relative fragment, the same shape as a
    `writes` entry — a URL is not a thing the organization can reach, and an empty string is
    a pointer to nothing."""
    problems: list[str] = []
    for i, a in enumerate(env.get("artifacts") or []):
        if not isinstance(a, str) or not a.strip():
            problems.append(f"artifacts[{i}] must be a non-empty path")
            continue
        if "://" in a:
            problems.append(f"artifacts[{i}] must be a path, not a URL: {a}")
        elif "//" in a:
            problems.append(f"artifacts[{i}] has an empty path segment: {a}")
        elif len(a.splitlines()) > 1:
            problems.append(f"artifacts[{i}] must be one path")
    return problems


def step_problems(path: str, steps: list) -> list[str]:
    """A plan's `steps` list, checked where the grade and the DAG read it.

    `vocab.STEP_KINDS` is the one list an operation's step kinds must come from -- it is the
    vocabulary the grade prices (`_complexity_floor` reads `== "agent"` and
    `startswith("branch")`) and the kind the DAG dispatches. Accepting anything else means the
    organization declares a cost it never computed. `depends_on` is an EDGE into this same
    list, so an index that does not exist is a graph that cannot run.

    A step that is a bare string is a step with no declared kind, and it prices as free; that
    is legitimate prose (`F("text_or_list")` accepts it, and historical plans carry it), so it
    is left alone -- the guard refuses typos, not terseness.

    A step that IS a dict is a step the DAG will dispatch, so it must be runnable as declared
    (measured 2026-11-05, when the DAG could not run any step at all and this list was the only
    place the refusal could live): it names its kind, a kind that does work carries the command
    that work is, a branch says which outcome it branches on, and `retry`/`stop_if` are the
    shapes the DAG reads. A step that is accepted here and cannot run later is the defect class
    this repo keeps naming: a field nobody reads, priced as if it were read.
    """
    problems: list[str] = []
    for i, step in enumerate(steps):
        if not isinstance(step, dict):
            continue
        kind = step.get("kind")
        if kind is None:
            problems.append(f"{path}[{i}] has no kind: a step the DAG dispatches must name one of "
                            f"{list(vocab.STEP_KINDS)}")
        elif kind not in vocab.STEP_KINDS:
            problems.append(f"{path}[{i}].kind {kind!r} is not one of {list(vocab.STEP_KINDS)}")
        for dep in step.get("depends_on") or []:
            if not isinstance(dep, int) or isinstance(dep, bool) or not 0 <= dep < len(steps):
                problems.append(f"{path}[{i}].depends_on names step {dep!r}, which is not a "
                                 f"step in this list (0..{len(steps) - 1})")
            elif dep == i:
                problems.append(f"{path}[{i}].depends_on names itself: a step cannot wait for itself")
            elif dep > i:
                problems.append(f"{path}[{i}].depends_on names step {dep}, which comes LATER: the "
                                 "list is the order the DAG is built in, so a step waits on "
                                 "earlier steps only")
        cmd = step.get("command")
        if kind in ("script", "shell", "call", "agent"):
            if not isinstance(cmd, str) or not cmd.strip():
                problems.append(f"{path}[{i}] is a {kind} step with no command: it is work the kernel "
                                "cannot run")
        if kind == "sleep":
            secs = step.get("seconds")
            if not (isinstance(secs, int) and not isinstance(secs, bool) and secs > 0) \
                    and not (isinstance(cmd, str) and cmd.strip()):
                problems.append(f"{path}[{i}] is a sleep step with no seconds: it is a wait the kernel "
                                "cannot run")
        if kind in ("branch_one", "branch_all"):
            on = step.get("on", "failure")
            if on not in ("success", "failure"):
                problems.append(f"{path}[{i}].on {on!r} is not one of ['success', 'failure']")
        stop_if = step.get("stop_if")
        if stop_if is not None and stop_if not in ("success", "failure", "always"):
            problems.append(f"{path}[{i}].stop_if {stop_if!r} is not one of "
                            "['success', 'failure', 'always']")
        retry = step.get("retry")
        if retry is not None and (not isinstance(retry, int) or isinstance(retry, bool) or retry < 0):
            problems.append(f"{path}[{i}].retry {retry!r} is not a count of attempts (0 or more)")
    return problems


def validate(stage: str, env: Any) -> dict:
    if stage not in SPECS:
        raise EnvelopeError([f"unknown stage {stage!r}"])
    if not isinstance(env, dict):
        raise EnvelopeError(["envelope must be a JSON object"])
    env = _repair_untyped_lists(env)
    variants = SPECS[stage]
    key = variant(stage, env)
    if key not in variants:
        raise EnvelopeError([f"'kind' must be one of {[k for k in variants]}"])
    env = _repair_annotations(env)
    problems: list[str] = []
    _fields("", env, {**variants[key], **COMMON}, problems)
    problems.extend(_artifact_paths(env))
    if env.get("kind") == "decompose":
        # A script child with no command is the shape the contract allows and the kernel cannot
        # run: `WORK_ITEM` declares `command` optional, so a decompose plan validated, reached the
        # approve stage, and then RAISED inside `_add_work` — rolling back the whole approval and
        # leaving the approver an opaque message naming no child. Refusing it where the body is
        # WRITTEN means the planner is told which child, and the approval that follows never runs.
        for i, c in enumerate(env.get("children") or []):
            if isinstance(c, dict) and c.get("lane") == "script" and not (c.get("command") or "").strip():
                problems.append(f"'children[{i}]' ({c.get('title') or 'untitled'}) declares lane 'script' "
                                f"but no command: the kernel runs the command, and a script work has "
                                f"nothing else in its plan")
    if stage == "retro":
        # The same shape on the loop's terminal step, and worse: `submit_retro` creates each action
        # INSIDE the retro's own transaction, so `lane: "script"` with no command raised there and
        # rolled back the WHOLE retro -- the output, the stage, the proposals. Measured: the body
        # that followed the brief lost its work for one missing word, and the loss surfaced as a
        # stage that "timed out". A steward that names a command says what it is; one that does not
        # is asking for a body to look at it.
        for i, a in enumerate(env.get("actions") or []):
            if isinstance(a, dict) and a.get("lane") == "script" and not (a.get("command") or "").strip():
                problems.append(f"'actions[{i}]' ({a.get('title') or 'untitled'}) declares lane 'script' "
                                f"but no command: the kernel runs the command, and a retro action has "
                                f"nothing else in it. Name the command, or drop the lane and let a "
                                f"body do the work")
    if isinstance(env.get("steps"), list):
        problems.extend(step_problems("steps", env["steps"]))
    if problems:
        raise EnvelopeError(problems)
    return env


def _repair_untyped_lists(env: dict) -> dict:
    """A list that arrived as `{"item": ...}` is unwrapped.

    **Why this exists (measured 2026-10-20).** An MCP client that cannot type a field
    coerces an untyped array to an object and wraps it as `{"item": ...}` — where the
    value is the array's SINGLE element, not the array. A real body produced a
    complete, well-formed plan; the client transmitted it wrapped; the kernel rejected
    it and the plan was lost. A body that spent twenty minutes producing a plan must
    not lose it to a shape detail the body never chose.

    The wrapper comes in two shapes, and both were measured:

    - `{"item": [...]}` — the array, unflattened
    - `{"item": "a string"}` — a one-element array, flattened by the client

    And one more shape the body itself produced: a **blank string** for a list field
    (`"external_effects": ""`), which means "no external effects" — a clear intent in a
    shape the contract does not accept.

    So the repair restores the list the contract expects: a wrapper whose value is a
    list stays a list, a wrapper whose value is a scalar becomes a one-element list, and
    a blank string becomes the empty list. The repair is applied ONLY where the
    contract says the field IS a list, so it can never turn a genuine object into a
    list. Everything that decides an outcome stays strict: this repairs a shape, it
    does not relax a rule.
    """
    out = dict(env)
    for key in _LIST_FIELDS:
        value = out.get(key)
        if isinstance(value, dict) and set(value) == {"item"}:
            inner = value["item"]
            out[key] = inner if isinstance(inner, list) else [inner]
        elif isinstance(value, str) and not value.strip():
            # a blank string for a list field means "no items" — the body said "none"
            out[key] = []
    # A proposal the body wrote as {"content": ...} is split into the {title, intent} the
    # contract wants. Measured 2026-10-21: a real verifier produced three genuinely good
    # improvement proposals as content-only objects; the kernel rejected the whole verify
    # result with six field complaints and the verdict was lost over a shape the brief never
    # taught. The first clause of the content becomes the title; the whole content stays the
    # intent (a proposal's meaning is in its text, and nothing here invents one).
    fixed = []
    for item in out.get("proposals") or []:
        if isinstance(item, dict) and "title" not in item and "intent" not in item:
            text = item.get("content") or item.get("text") or item.get("note") or ""
            if isinstance(text, str) and text.strip():
                head = text.strip().split(". ", 1)[0].rstrip(".").strip()
                fixed.append({"title": head[:80], "intent": text.strip()})
                continue
        fixed.append(item)
    if fixed:
        out["proposals"] = fixed
    return out


def _repair_annotations(env: dict) -> dict:
    """A learning or decision whose `kind` or `confidence` is not in the vocabulary loses that label (memory's
    defaults apply) instead of voiding the result: annotations steer memory, not the work, and an hour of
    agent work must not be discarded over a label. Everything that decides an outcome stays strict."""
    allowed = {"kind": vocab.MEMORY_KINDS, "confidence": vocab.CONFIDENCE}
    out = dict(env)
    for key in ("learnings", "decisions"):
        if isinstance(out.get(key), list):
            out[key] = [{k: v for k, v in e.items() if k not in allowed or v in allowed[k]} if isinstance(e, dict) else e
                        for e in out[key]]
    # AN ANNOTATION THAT CANNOT BE READ IS DROPPED, NOT FATAL. The docstring's own rule -- "an hour of
    # agent work must not be discarded over a label" -- applies to a MALFORMED ENTRY as much as to a
    # bad label, and it did not: `learnings[].content` is required when the entry exists, so an agent
    # writing `{"text": ...}` instead of `{"content": ...}` breached the WHOLE submission.
    #
    # Measured live 2026-11-23: 599 breach events, the dominant two shapes being
    #   result contract breach: missing 'learnings[0].content'
    #   result contract breach: missing 'proposals[0].title'; missing 'proposals[0].intent'
    # and 75 of the 80 affected runs reached `done` ANYWAY -- the work landed, the breach was noise,
    # and the agent then spent its remaining budget RESUBMITTING to clear an advisory note until the
    # harness killed it ("the run's result was already in"). That is 20 runs/day of body sessions
    # spent on a field-shape technicality.
    #
    # Same principle as the labels: `learnings`/`decisions`/`proposals` are annotations the STEWARD
    # reads. They steer memory and routing; they never decide an outcome. Drop what does not parse
    # and keep the result. What must stay strict is everything that decides the stage's outcome --
    # `decision`, `note`, `summary` -- and that is untouched here.
    out = _drop_malformed_annotations(out)
    return out


def _drop_malformed_annotations(env: dict) -> dict:
    """Drop annotation entries that do not carry their required text, keeping the result.

    `learnings`, `decisions` and `proposals` are annotations the steward reads: they steer memory and
    routing and never decide an outcome. An entry with no readable text is dropped rather than
    voiding the submission -- the same rule `_repair_annotations` already applies to a bad label, and
    for the same reason: an hour of agent work must not be discarded over a field-shape technicality.

    MEASURED LIVE 2026-11-23: 599 breach events, dominated by
      missing 'learnings[0].content'      (an agent wrote {"text": ...} for {"content": ...})
      missing 'proposals[0].title'/'intent'
    75 of the 80 affected runs reached `done` anyway -- the work landed, the breach was noise, and
    the agent spent its remaining budget resubmitting to clear it until the harness killed it.
    """
    out = dict(env)
    for key in ("learnings", "decisions"):
        if isinstance(out.get(key), list):
            kept = []
            for e in out[key]:
                # A BARE STRING IS THE ANNOTATION, IN THE FORM `memory.consolidate` DOCUMENTS.
                # `Memory.consolidate` has always accepted one -- `if isinstance(e, str): e =
                # {"content": e}` -- but this filter ran FIRST and dropped every non-dict, so that
                # branch was dead code and the lesson was silently lost. Measured 2026-11-23:
                # `tests/test_pipeline` failed with `promotions[0]` IndexError because two employees'
                # lessons never reached memory at all -- `live_items` read empty after a run whose
                # envelope carried a learning. Accept the string for the same reason the `text` slip
                # below is accepted: the annotation's PURPOSE is the text, not the shape it arrived in.
                if isinstance(e, str):
                    if e.strip():
                        kept.append({"content": e})
                    continue
                if not isinstance(e, dict):
                    continue
                txt = e.get("content")
                if isinstance(txt, str) and txt.strip():
                    kept.append(e)
                else:
                    # A common slip: the field is named `text`. Accept it rather than lose the
                    # lesson, since the annotation's PURPOSE is the text, not the key it arrived under.
                    alt = e.get("text")
                    if isinstance(alt, str) and alt.strip():
                        kept.append({**e, "content": alt})
            out[key] = kept
    if isinstance(out.get("proposals"), list):
        kept = []
        for e in out["proposals"]:
            if not isinstance(e, dict):
                # A BARE STRING IS A PROPOSAL THE AGENT ACTUALLY WROTE, and this tree has already
                # ruled that it survives: `test_bridge_shape.ContentOnlyProposalIsAccepted`
                # (2026-10-21) exists because a real harness verifier once wrote three good
                # proposals as content-only objects and the kernel lost a correct pass verdict
                # over a shape the brief never taught. Its guard asserts the string comes back
                # UNCHANGED -- so
                # neither dropping it (this pass) nor reshaping it into `{title, intent}` (the pass
                # above) is the ruling. Keep it.
                if isinstance(e, str) and e.strip():
                    kept.append(e)
                continue
            title, intent = e.get("title"), e.get("intent")
            if (isinstance(title, str) and title.strip()
                    and isinstance(intent, str) and intent.strip()):
                kept.append(e)
        out["proposals"] = kept
    return out


def parse_grade(v: Any) -> int | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, str):
        v = v.strip().upper().lstrip("G")
    try:
        g = int(v)
    except (TypeError, ValueError):
        return None
    return g if 0 <= g <= 4 else None


# ── JSON Schema (published for harness authors) ─────────────────────────
def _schema(f: F) -> dict:
    t = f.type
    if t == "entry":
        return {"oneOf": [{"type": "string", "minLength": 1}, _schema(f.items)]}
    if t in ("text", "str"):
        s: dict = {"type": "string"}
        if f.enum:
            s["enum"] = list(f.enum)
        if t == "text" and f.required:
            s["minLength"] = 1
        if f.max_chars:
            s["maxLength"] = f.max_chars
    elif t == "text_or_list":
        s = {"oneOf": [{"type": "string", "minLength": 1},
                       {"type": "array", "minItems": 1, "items": {"type": ["string", "object"]}}]}
    elif t == "int":
        s = {"type": "integer"}
        if f.lo is not None:
            s["minimum"] = f.lo
        if f.hi is not None:
            s["maximum"] = f.hi
    elif t == "bool":
        s = {"type": "boolean"}
    elif t == "grade":
        s = {"oneOf": [{"type": "integer", "minimum": 0, "maximum": 4}, {"type": "string", "pattern": "^[Gg]?[0-4]$"}]}
    elif t == "list":
        s = {"type": "array", "items": _schema(f.items)}
        if f.min_items:
            s["minItems"] = f.min_items
        if f.max_items:
            s["maxItems"] = f.max_items
    else:
        s = _object(f.fields)
    if f.doc:
        s["description"] = f.doc
    return s


def _object(spec: dict[str, F]) -> dict:
    s: dict = {"type": "object", "properties": {k: _schema(v) for k, v in spec.items()},
               "required": [k for k, v in spec.items() if v.required]}
    conds = [{"if": {"properties": {f.required_if[0]: {"const": f.required_if[1]}}, "required": [f.required_if[0]]},
              "then": {"required": [k]}} for k, f in spec.items() if f.required_if]
    if conds:
        s["allOf"] = conds
    if not s["required"]:
        del s["required"]
    return s


def json_schema(stage: str) -> dict:
    variants = SPECS[stage]
    body = ({"oneOf": [_object({**v, **COMMON}) for v in variants.values()]} if "" not in variants
            else _object({**variants[""], **COMMON}))
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": f"holon:{stage}-result",
            "title": f"Holon {stage} result", **body}


def schema_text(stage: str) -> str:
    return json.dumps(json_schema(stage), indent=2, ensure_ascii=False) + "\n"
