#!/usr/bin/env python3
"""The free step: decide ONE action, or none, and emit a mandate the body can execute.

WHAT THIS REPLACES. `qou_pulse_gate.py`, `qou_curiosity_gate.py`, `qou-pulse-gated.sh`,
`qou-curiosity-gated.sh` and `qou-pulse.sh` — five files, three failure postures, two
decision-model configurations and three sent-markers. This is one step the kernel runs for
free (no body, no tokens) on every cycle.

THE CONTRACT (this is the whole interface with the rest of the system):

    stdout, first line   MANDATE <action> <json>     → the branch lets the body through
    stdout, first line   NONE <reason>              → the branch ends the operation
    exit                 0 in both cases

A crash is not an option here: an unhandled exception becomes `NONE <reason>`, because a
free step that raises would fail the whole operation instead of costing one cycle. The
reason is always written to the state, so a silent cycle is impossible (LO-RG-062).

WHY THE DECISION IS ONE CALL OVER A CLOSED SET. The two old gates each asked a different
free-text question with a different model on a different endpoint, and the two model lists
disagreed with each other and with the kernel's own configured classifier. Here the question
is a single choice over the taxonomy's labels, answered by whatever decider is injected --
which in production is the kernel's own decision capability (`holon/capabilities/decisions.py`,
configured in `[classifier]`), so there is exactly one configuration surface.

THE CONFIDENCE RULE. A decision may only make the system more careful. Below the floor, or
unreadable, or unknown label → `stay_silent`. A "yes" is never an authorization to post: the
deterministic guard inside the door still has to pass.

LAW: stdlib only (AGENTS.md law 1).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import community_state as state_mod          # noqa: E402
import community_taxonomy as taxonomy        # noqa: E402

DEFAULT_STATE = HERE.parent / "data" / "community_state.json"
DEFAULT_LEDGER = HERE.parent / "data" / "loo_outcomes.jsonl"

# Below this, the answer is discarded and the safe default stands. The kernel's
# `[classifier] min_confidence` is the same idea; this is the department's copy of the
# floor for its own call, and it must never be lower than the kernel's.
CONFIDENCE_FLOOR = 0.6

QUESTION = (
    "A facilitator for a Law of One study group is deciding what, if anything, to do in "
    "the community this cycle. Choose exactly one action. reply = one member asked "
    "something that deserves an answer. open_theme = nobody asked, but a theme would "
    "deepen the room. post_quote = deliver the day's quote. notify_calendar = deliver the "
    "calendar digest. moderate = act on a flagged message. welcome = greet a new member. "
    "escalate = a human must decide. stay_silent = none of these; do nothing."
)


# ── the decider seam ──────────────────────────────────────────────────────────────────────
class KernelDecider:
    """Production decider: the kernel's own decision capability.

    Imported lazily and defensively. If the capability is absent or off, `ask` returns None
    and the checker fails closed -- a missing classifier must never become a guess.
    """

    def __init__(self, home: Path | None = None):
        self.home = home

    def _kernel_roots(self) -> list[Path]:
        """Where the `holon` package may live, best guess first.

        In a deployment the package is installed in the interpreter's environment, so this is
        empty and the import just works. In a checkout it is the tree above the department --
        but only when that tree actually carries the package, because the instance root
        (`$HOLON_HOME`) is a *runtime* home and holds no `holon/` package at all. Assuming it
        does is what made every live cycle answer `ModuleNotFoundError`.

        The checkout is found the way the kernel itself finds it: through the `holon` launcher
        on PATH, resolved to its real file, two levels up from `bin/`. That is general -- it
        follows the launcher the operator actually runs -- and it is why no absolute path is
        written here.
        """
        roots: list[Path] = []
        candidates: list[Path] = []
        # 1. the launcher on PATH: `<checkout>/bin/holon` -> `<checkout>`
        launcher = shutil.which("holon")
        if launcher:
            try:
                real = Path(launcher).resolve()
                candidates.append(real.parent.parent)
            except OSError:
                pass
        # 2. an explicit operator override, for a checkout that lives elsewhere
        override = os.environ.get("HOLON_KERNEL_CHECKOUT")
        if override:
            candidates.insert(0, Path(override))
        # 3. the tree above the instance, and the working directory
        here = HERE.parent.parent.parent                  # <instance>
        candidates.extend([here, here.parent, Path.cwd()])
        for base in candidates:
            try:
                if base and (base / "holon" / "__init__.py").is_file():
                    roots.append(base)
            except OSError:
                continue
        return roots
        return roots

    def ask(self, state_text: str) -> tuple[str | None, float | None, str | None]:
        # The kernel package is installed in the deployment venv, but a checkout runs this
        # script straight from its tree. Adding a root that actually carries the package makes
        # the two identical; when none does, the import fails and the caller fails closed.
        for root in self._kernel_roots():
            if str(root) not in sys.path:
                sys.path.insert(0, str(root))
        try:
            from holon.capabilities import decisions
        except Exception as e:                                   # pragma: no cover - env dependent
            return None, None, f"decider unavailable: {type(e).__name__}: {e}"
        try:
            # `[classifier]` is read from the instance's own holon.toml rather than imported
            # from the kernel: this step runs as a department script, and importing the
            # kernel's service module to read a config value couples the lane to the
            # kernel's import graph for no benefit.
            cfg = _classifier_config(self.home)
            dec = decisions.Decider(cfg) if cfg else None
            # `on` is a property on the kernel's Decider, not a method -- read it as a
            # bool, never call it.
            if dec is None or not dec.on:
                return None, None, "classifier off"
            q = decisions.choice(QUESTION, {a: a.replace("_", " ") for a in taxonomy.ACTIONS})
            ans = dec.ask(state_text, {"action": q})
            if not ans:
                return None, None, "no answer"
            # The endpoint answers `{"<question id>": {"type": "choice", "choice": ...}}`.
            # `picked` reads ONE answer dict, not the keyed envelope -- handing it the whole
            # payload returns (None, 0.0), so a working classifier reads as "model declined"
            # on every cycle.
            inner = ans.get("action")
            if not isinstance(inner, dict):
                vals = [v for v in ans.values() if isinstance(v, dict)]
                inner = vals[0] if len(vals) == 1 else None
            if not isinstance(inner, dict):
                return None, None, "answer is not a choice object"
            label, conf = decisions.picked(inner)
            return label, conf, None
        except Exception as e:                                   # pragma: no cover - env dependent
            return None, None, f"decider error: {type(e).__name__}: {e}"


def _classifier_config(home: Path | None) -> dict | None:
    """Read `[classifier]` without importing the kernel, so this step stays a department script.

    THREE levels up, matching `community_crm.INSTANCE_ROOT`: `scripts/` -> `community-loo/` ->
    `departments/` -> the instance. Two levels reads `departments/holon.toml`, which does not
    exist, and the step then answers "classifier off" on a host where the classifier is fine --
    a wrong reason for a correct refusal, which is the kind that sends an operator looking at
    the wrong layer.
    """
    root = home or Path(os.environ.get("HOLON_HOME") or HERE.parent.parent.parent)
    cfg_path = Path(root) / "holon.toml"
    try:
        import tomllib
    except ModuleNotFoundError:                                  # py<3.11
        return None
    try:
        data = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    cfg = data.get("classifier")
    return cfg if isinstance(cfg, dict) else None


# ── the step ──────────────────────────────────────────────────────────────────────────────

def import_crm():
    """The CRM bridge, resolved here so a test can substitute one.

    A module-level import would make the bridge load at import time and make the decision
    untestable without a live relationship store; resolving it through this one function keeps
    the seam explicit and the failure local.
    """
    import community_crm
    return community_crm


def enrich_with_crm(st: dict) -> dict:
    """Attach the relationship brief to every candidate, best-effort.

    This is the integration point. The CRM answers *who* -- tier, cadence, the journal of what has
    passed between you -- and the candidate list answers *what was said*. A reply needs both, so
    the two are joined here, before the decision, rather than in the body: a body that discovered
    mid-draft that the member is unknown would have to refuse, and a refusal after a draft is a
    wasted session.

    A CRM failure never raises and never fabricates: the candidate simply carries
    `crm.known = False`, which makes `reply` ineligible and lets the plane choose something safe.
    """
    out = dict(st)
    candidates = []
    for cand in (st.get("candidates") or []):
        c = dict(cand or {})
        slug = c.get("crm_slug") or c.get("slug") or c.get("from")
        brief = None
        if slug:
            try:
                brief = import_crm().brief_for(str(slug))
            except Exception:                                # pragma: no cover - defensive
                brief = {"known": False, "reason": "crm bridge error"}
        if brief is None:
            brief = {"known": False, "reason": "no crm slug on the candidate"}
        c["crm"] = brief
        candidates.append(c)
    out["candidates"] = candidates
    return out


def render_state(state: dict, eligible: list) -> str:
    """The state digest the decision reads. Compact, and honest about what is empty."""
    lines = [
        f"member messages in window: {int(state.get('member_messages_window') or 0)}",
        f"unanswered candidates: {len(state.get('candidates') or [])}",
        f"themes opened: {len(state.get('themes_opened') or [])}",
        f"flagged messages: {len(state.get('flagged') or [])}",
        f"new members: {len(state.get('new_members') or [])}",
        f"calendar events pending: {len(state.get('calendar_events') or [])}",
        f"quote available: {bool(state.get('quote_available'))}",
        f"a human is needed: {bool(state.get('needs_human'))}",
        f"missed cycles so far: {int(state.get('missed_cycles') or 0)}",
        f"eligible actions right now: {', '.join(a.name for a in eligible) or '(none)'}",
    ]
    for cand in (state.get("candidates") or [])[:8]:
        crm = (cand or {}).get("crm") or {}
        lines.append(f"- candidate {cand.get('message_id')} from {cand.get('from')}: "
                     f"{str(cand.get('text'))[:160]}")
        if crm.get("known"):
            lines.append(f"    crm: tier={crm.get('tier')} cadence_ok={crm.get('cadence_ok')} "
                         f"({crm.get('cadence_note')})")
        else:
            lines.append(f"    crm: UNKNOWN ({crm.get('reason')}) -- a reply is not available")
    gate = (state.get("crm_outbound") or {})
    if gate:
        lines.append(f"crm outbound gate open: {bool(gate.get('open'))}")
    return "\n".join(lines)


def decide(st: dict, decider, now_min: float) -> tuple[taxonomy.Action, float | None, str | None]:
    """Choose one action. Returns (action, confidence, error)."""
    eligible = taxonomy.offer(st, now_min)
    if not eligible:
        return taxonomy.ACTIONS[taxonomy.SILENT], None, "nothing eligible"
    label, conf, err = decider.ask(render_state(st, eligible))
    action = taxonomy.resolve(label)
    if err is not None:
        return taxonomy.ACTIONS[taxonomy.SILENT], conf, err
    if action.name == taxonomy.SILENT:
        return action, conf, "model declined"
    # Eligibility is checked against the RESOLVED action, not the raw label: a model that
    # answers "moderate" when only a reply is possible must be refused, and a model that
    # answers prose resolves to SILENT and is refused as declined above.
    if action not in eligible:
        return taxonomy.ACTIONS[taxonomy.SILENT], conf, f"{action.name} not eligible"
    if conf is not None and conf < CONFIDENCE_FLOOR:
        return taxonomy.ACTIONS[taxonomy.SILENT], conf, f"below floor {conf:.3f}"
    return action, conf, None


def run(state_path: Path, ledger_path: Path, decider, now: float | None = None) -> tuple[str, str]:
    """One cycle. Returns (verdict, detail). Never raises.

    The whole body is wrapped, not just the decision: an exception in the state writer (a
    corrupt file, a full disk, a permission change) must cost the cycle, not fail the
    operation and silently stop the community lane -- the exact "crashed gate looks like a
    quiet day" failure LO-RG-062 names.
    """
    now = now if now is not None else time.time()
    now_min = now / 60.0
    try:
        # The whole cycle is one critical section. Without the lock, two cycles that overlap --
        # and they can: one fetch plus three decision attempts is longer than the heartbeat --
        # both read the same state, both decide, and both write a mandate.
        with state_mod.lock(state_path):
            return _cycle(state_path, ledger_path, decider, now, now_min)
    except Exception as e:                                       # the last backstop
        # A cycle that dies must still leave a row. Returning quietly is how a lane reads green
        # while doing nothing: the heartbeat sees a clean exit and the record shows no cycle.
        detail = f"checker exception: {type(e).__name__}: {e}"
        _append(ledger_path, {"event": "decision", "action": "checker_error", "sent": False,
                              "detail": detail[:300],
                              "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        return "NONE", detail


def _cycle(state_path: Path, ledger_path: Path, decider, now: float,
           now_min: float) -> tuple[str, str]:
    """One cycle, called with the state lock held.

    Deliberately does NOT catch: `run` owns the backstop and the audit row that proves the cycle
    happened. When this function carried its own `except`, a corrupt state returned a clean
    `NONE checker exception: ...`, the caller saw a quiet cycle, and no ledger row was ever
    written -- the exact "a crashed gate looks like a quiet day" failure the backstop exists to
    prevent, defeated by a second handler one layer down.
    """
    st = state_mod.load(state_path)
    # The CRM join happens before the decision, not inside the body -- and the enriched
    # state is WRITTEN BACK, because the brief is what the body and the next cycle read.
    # Enriching a copy and discarding it meant every cycle re-asked the CRM and the state
    # on disk never carried the relationship at all.
    st = enrich_with_crm(st)
    if st != state_mod.load(state_path):
        state_mod.save(state_path, st)
    action, conf, err = decide(st, decider, now_min)

    if action.name == taxonomy.SILENT:
        st = state_mod.update(state_path, missed_cycles=state_mod.note_missed(st))
        row = {"event": "decision", "action": action.name, "sent": False,
               "detail": err or "no action",
               "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        _append(ledger_path, row)
        return "NONE", err or "no action"

    mandate = {"action": action.name, "confidence": conf, "at_min": now_min,
               "note": action.note, "risk": action.risk}
    # The relationship travels with the mandate. The body must not have to re-ask the CRM who
    # it is talking to: the brief is part of the instruction, so a reply is written by an agent
    # that already knows the tier, the cadence and the last thing that passed between them.
    target = None
    if action.name == "reply":
        target = next((c for c in (st.get("candidates") or [])
                       if (c or {}).get("crm", {}).get("known")), None)
        if target:
            mandate["target"] = {
                "message_id": target.get("message_id"),
                "from": target.get("from"),
                "text": str(target.get("text"))[:400],
                "crm": target.get("crm"),
            }
    # THE ID THE ACTION CONSUMED IS THE RECORD'S REFERENCE. `served_ids` is how the next
    # cycle knows this message was answered, and it is fed from exactly this call. Passing
    # `mandate.get("ref")` -- a key nothing ever set -- left the whole mechanism empty while
    # every reader of it believed it was populated.
    ref = (mandate.get("target") or {}).get("message_id")
    # The mandate is recorded BEFORE the body runs: if the body dies, the next cycle
    # sees that this action was already in flight and does not double-send.
    st = state_mod.load(state_path)
    state_mod.mark_acted(st, action.name, ref=ref, confidence=conf, status="dispatched")
    state_mod.save(state_path, st)
    _append(ledger_path, {"event": "decision", "action": action.name, "sent": False,
                          "detail": "mandate dispatched", "confidence": conf,
                          "ref": ref,
                          "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    # ONLY A BODY ACTION MAY WAKE THE FACILITATOR. A free action is deterministic work: it
    # is recorded here so the step that performs it has the instruction, but it exits 0, so
    # the branch is not taken and no agent session is spent on a script's job.
    if taxonomy.needs_body(action.name):
        return f"MANDATE {action.name}", json.dumps(mandate, ensure_ascii=False)
    return f"FREE {action.name}", json.dumps(mandate, ensure_ascii=False)


def _append(ledger: Path, row: dict) -> None:
    try:
        ledger.parent.mkdir(parents=True, exist_ok=True)
        with open(ledger, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass          # the audit is best-effort; the state is the record of truth


def decider_factory(home: Path | None = None):
    """The decider for a run, resolved here so a test can inject one.

    `main` used to build `KernelDecider` directly, which made the exit-code contract untestable
    without a live classifier. Same reasoning as `import_crm`: the seam is explicit and the
    default is the production object.
    """
    return KernelDecider(home)


def main() -> int:
    ap = argparse.ArgumentParser(description="the community's free decision step")
    ap.add_argument("--state", type=Path, default=DEFAULT_STATE)
    ap.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    ap.add_argument("--home", type=Path, default=None, help="the instance root, for [classifier]")
    ap.add_argument("--for-dag", action="store_true",
                    help="exit non-zero only for a BODY mandate, so a kernel steps-DAG can branch "
                         "on it: the body is woken on FAILURE (`branch_one ... on: 'failure'`), so "
                         "'an agent is needed' must be the failing exit. A FREE action exits 0 -- "
                         "deterministic work must not spend a session. Without this flag the step "
                         "always exits 0, which is what a hand run wants.")
    args = ap.parse_args()
    try:
        verdict, detail = run(args.state, args.ledger, decider_factory(args.home))
    except Exception as e:                                       # the last backstop
        verdict, detail = "NONE", f"checker exception: {type(e).__name__}: {e}"
    print(f"{verdict} {detail}")
    if args.for_dag:
        # FREE means deterministic work: no body, so exit 0 and the branch is not taken.
        return 0 if verdict.startswith("NONE") or verdict.startswith("FREE") else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())