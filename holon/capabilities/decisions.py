"""Decision models: typed judgments with calibrated probabilities, for choices the kernel makes often.

A decision endpoint takes a `state` (text) and typed `questions` and returns, per question, a choice
with probabilities, a score, or a yes/no probability ("noul"). It costs a fraction of a second and no
output tokens, so the kernel can ask on every intake and every result instead of spending an agent
session. Configured in holon.toml (docs/BYLAWS.md §10):

    [classifier]
    url = "https://…/decisions"           # the endpoint; empty = off
    key_file = "~/.config/holon/classifier.key"   # 0600; read by the kernel, never put in a run's environment
    model = "…"                           # answers choice, score and yes/no questions
    noul_model = "…"                      # optional: a yes/no-only model used when every question is yes/no
    fallback_url = "…"                    # optional: a second endpoint (same protocol) for decisions that can
    fallback_model = "…"                  #   wait (the rubric judge), tried when the first fails; it may be
    fallback_key_file = "…"               #   slow, hence its own timeout
    fallback_timeout_s = 330

The rule every caller keeps: a decision may only make the organization *more* careful on its own
(a costlier lane, a verifier, a higher floor). Where it lets something skip a step, the kernel's
deterministic checks must allow it too, and anything below `min_confidence` takes the safe default.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path

DEFAULTS = {"url": "", "key_file": "", "model": "", "noul_model": "", "timeout_s": 15,
            "min_confidence": 0.8, "pass_p": 0.85, "fallback_url": "", "fallback_model": "", "fallback_key_file": "",
            # The bar for THIS lane's model. Two models' probabilities are not on one scale --
            # the live instance's own config says "never compare a pplx number against a d3
            # threshold" -- so a single `pass_p` silently moves every boundary on the day the
            # fallback starts serving. Empty by default: `pass_p` alone holds.
            "pass_p_by_model": {},
            "fallback_timeout_s": 330}


class Decider:
    def __init__(self, cfg: dict | None):
        self.cfg = {**DEFAULTS, **(cfg or {})}
        self.error: str | None = None
        # Which model produced the answer that survived. `service.judge` reads this to pick its
        # bar, so it must EXIST whether or not anything has answered yet -- a `getattr` default at
        # the call site turns a missing method into a missing attribute and the same crash, quieter.
        self.answered_by: str | None = None

    @property
    def on(self) -> bool:
        return bool(self.cfg["url"] and self.cfg["model"])

    @staticmethod
    def _key(f: str) -> str | None:
        try:
            return Path(f).expanduser().read_text().strip() if f else None
        except OSError:
            return None

    def ask(self, state: str, questions: dict, impatient: bool = False) -> dict | None:
        """Answers keyed by question id, or None: off, or every endpoint failed (`self.error` says why).
        Callers treat None as "no opinion" and take their safe default.

        `impatient`: the caller CANNOT wait for the second endpoint, so the fallback is skipped. Waiting
        is the default and only a named caller opts out of it — measured live 2026-10-30, three of
        four call sites passed `patient=False` (the old default), so a keyed, working fallback was
        never consulted and the Chair was told the decision model was unavailable while it answered
        the same question at 0.762. A new call site therefore inherits the behaviour that tries both
        endpoints rather than the one that hides a dead primary. Every caller here takes its safe
        default on failure either way, so the cost of waiting is bounded by `fallback_timeout_s`."""
        if not self.on or not questions:
            return None
        noul_only = all(q["type"] == "noul" for q in questions.values())
        model = (self.cfg["noul_model"] or self.cfg["model"]) if noul_only else self.cfg["model"]
        a = self._post(self.cfg["url"], model, self.cfg["key_file"], self.cfg["timeout_s"], state, questions)
        if a is not None:
            # The bar belongs to the MODEL that answered, so name it here rather than letting the
            # caller guess from the config. A fallback that serves on the same request would
            # otherwise be judged at the primary's threshold -- the one mistake the live instance's
            # own config warns against ("never compare a pplx number against a d3 threshold").
            self.answered_by = model
            return a
        if not impatient and self.cfg["fallback_url"] and self.cfg["fallback_model"]:
            first = self.error
            a = self._post(self.cfg["fallback_url"], self.cfg["fallback_model"], self.cfg["fallback_key_file"],
                           self.cfg["fallback_timeout_s"], state, questions)
            if a is None:
                self.error = f"{first}; fallback: {self.error}"
            else:
                self.answered_by = self.cfg["fallback_model"]
        return a

    def pass_bar(self, model: str | None = None) -> float:
        """The probability a rubric criterion must reach, for the model that ANSWERED.

        `service.judge` calls `self.decider.pass_bar(self.decider.answered_by)`. It did so with
        neither `pass_bar` nor `answered_by` on `Decider`, so every rubric judgement on a live
        instance raised `AttributeError: 'Decider' object has no attribute 'pass_bar'`.

        Measured 2026-11-21 against the live instance, not a fixture: the classifier is fully
        configured, `decider.on` is True, 40 judgments are on record, and the exact expression
        `service.judge` evaluates raises. `post_execute` runs inside the heartbeat tick with nothing
        above it, so the raise takes the tick -- dispatch, retros, incidents, backup -- with it.

        It survived because NO TEST CONFIGURES A LANE: `Decider.on` is false in every fixture, so
        `judge` never reached the line.

        The bar is looked up BY MODEL, not by lane. Two models' probabilities are on different
        scales, so reusing the primary's threshold moves every pass/fail boundary on the day the
        fallback starts serving. The live instance already carried `pass_p_by_model`
        (pplx-flash-v13-q4 at 0.62, d3-nano at 0.5) with nothing reading it; this is that key
        finally getting its reader.

        An unknown model takes `pass_p`. A judge that raises closes no work, so a threshold that
        cannot be resolved must not become a second outage inside the first.
        """
        cfg = self.cfg or {}
        if model:
            table = cfg.get("pass_p_by_model") or {}
            # An exact id wins; the stem is the next match, so a tag (`:latest`) does not silently
            # miss the key.
            for candidate in (model, model.split(":")[0]):
                v = table.get(candidate)
                if v is not None:
                    return float(v)
        return float(cfg.get("pass_p", 0.85))

    def _post(self, url: str, model: str, key_file: str, timeout_s, state: str, questions: dict) -> dict | None:
        headers = {"Content-Type": "application/json"}
        key = self._key(key_file) if key_file else None
        if key:
            headers["Authorization"] = f"Bearer {key}"
        body = json.dumps({"model": model, "state": state[:60_000], "questions": questions}).encode()
        try:
            req = urllib.request.Request(url, body, headers)
            with urllib.request.urlopen(req, timeout=float(timeout_s)) as r:
                answers = json.load(r).get("answers") or {}
        except urllib.error.HTTPError as e:
            with e:
                self.error = f"HTTP {e.code}: {e.read()[:300].decode(errors='replace')}"
            return None
        except (OSError, ValueError) as e:
            self.error = f"{type(e).__name__}: {e}"
            return None
        if set(answers) != set(questions):
            self.error = f"answers {sorted(answers)} do not match questions {sorted(questions)}"
            return None
        self.error = None
        return answers


def noul(question: str, yes: str, no: str) -> dict:
    return {"type": "noul", "instructions": question, "criteria": {"true": yes, "false": no}}


def choice(question: str, options: dict[str, str]) -> dict:
    return {"type": "choice", "instructions": question, "criteria": options}


def picked(answer: dict) -> tuple[str | None, float]:
    """(choice, confidence) of a choice answer.

    The confidence is the probability the answer's own distribution gives the option it chose.

    WHY NOT THE `confidence` FIELD. An endpoint may answer a choice with three numbers: the
    winning label, a `confidence` scalar, and a `probabilities` map over every option. They need
    not agree, and the kernel reads this value for three decisions that change what the
    organization does -- the lane a job runs in (`service.classify`), the department that owns it
    (`service._dept`), and the cause of a failure (`service._cause`). Each compares it against
    `min_confidence` and, when it is short, DISCARDS the answer and takes the safe default.

    Measured 2026-11-17 on the local lane (`d3-nano` via Ollama) with the kernel's own lane
    question: `confidence` read 0.52-0.61 while the distribution put 0.83-0.85 on the same label
    the model chose. Reading the scalar discarded 8 of 8 lane decisions and priced every job at
    the most expensive lane, while the model's actual answer would have cleared the floor on the
    confident ones. The distribution is the answer; the scalar is a summary of it.

    A cloud endpoint that fills both from one value reads exactly as it did before this change.
    When the distribution is missing, unnamed, or does not carry the chosen option, the scalar is
    the only number left that describes the answer, so it is used -- and a choice with no label at
    all is not confident, whatever the scalar says, because there is nothing to be confident IN.
    """
    label = answer.get("choice")
    if not label:
        return None, 0.0
    probabilities = answer.get("probabilities")
    if isinstance(probabilities, dict):
        won = probabilities.get(label)
        if isinstance(won, (int, float)) and not isinstance(won, bool):
            return label, float(won)
    try:
        return label, float(answer.get("confidence") or 0.0)
    except (TypeError, ValueError):
        return label, 0.0


def p_yes(answer: dict) -> float:
    return float(answer.get("noul") or 0.0)
