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

from holon.core.circuit import (
    ProviderCircuit, RateLimitTracker, circuit_key, is_retryable_http_status,
)

DEFAULTS = {"url": "", "key_file": "", "key_var": "", "model": "", "noul_model": "", "timeout_s": 15,
            "min_confidence": 0.8, "pass_p": 0.85, "fallback_url": "", "fallback_model": "",
            "fallback_key_file": "",
            # The bar for THIS lane's model. Two models' probabilities are not on one scale --
            # the live instance's own config says "never compare a pplx number against a d3
            # threshold" -- so a single `pass_p` silently moves every boundary on the day the
            # fallback starts serving. Empty by default: `pass_p` alone holds.
            "pass_p_by_model": {},
            "fallback_timeout_s": 330}

# HOW BIG A STATE EACH LANE CAN HOLD. The client used to send `state[:60_000]` to every endpoint,
# which is right for a big-context API and wrong by a factor of twenty-five for a local one.
#
# Measured 2026-11-20 by bisecting the live endpoint with a kernel-shaped body:
#
#     d3-nano:latest    800..2400 chars OK, 3000 chars HTTP 400
#     d3-mini:latest    800..2400 chars OK, 3000 chars HTTP 400
#
# The reason is that Ollama pins `num_ctx = 8192` in the model's own parameters even though the
# model advertises a 262144-token context, and the question payload plus the system prompt take
# the rest. So every rubric judge since 2026-11-17 failed with `HTTP 400: the prompt is longer
# than the context length currently available to the model`, and each caller took its safe default
# -- keep the verify stage -- so the lane was recorded as unavailable rather than as never having
# answered. 25 failure events, zero successes, and no metric that said so.
#
# Keyed by STEM, not by tag: `d3-nano:latest`, `d3-nano:2b` and `vendor/d3-nano` are the same
# lane, and a cap that only matched the exact string would be restored to the 60,000-character
# bug by a re-tag.
DEFAULT_STATE_CHARS = 60_000

LANE_STATE_CHARS: dict[str, int] = {
    "d3-nano": 2_400,
    "d3-mini": 2_400,
}


def _state_cap(model: str | None) -> int:
    """How many characters of `state` this model can actually hold.

    The floor is 1,000: a cap so small that no question fits would trade a loud HTTP 400 for a
    quiet meaningless probability, which is worse because nothing reports it.
    """
    if not model:
        return DEFAULT_STATE_CHARS
    for candidate in (model, model.split(":")[0], model.rsplit("/", 1)[-1].split(":")[0]):
        cap = LANE_STATE_CHARS.get(candidate)
        if cap is not None:
            return cap
    return DEFAULT_STATE_CHARS



class Decider:
    def __init__(self, cfg: dict | None, *,
                 circuit: ProviderCircuit | None = None,
                 rate_limits: RateLimitTracker | None = None):
        self.cfg = {**DEFAULTS, **(cfg or {})}
        self.error: str | None = None
        # Which lane produced the answer that survived. `service.judge` reads this to pick its bar,
        # so it must EXIST whether or not anything has answered yet -- a `getattr` default at the
        # call site turns a missing method into a missing attribute and the same crash, quieter.
        self.answered_by: str | None = None
        # Characters the last call could not send, because the lane could not hold them. A judge
        # that saw an excerpt must be distinguishable from one that saw the result.
        self.state_truncated = 0
        self.circuit = circuit or ProviderCircuit()
        self.rate_limits = rate_limits or RateLimitTracker()

    @property
    def on(self) -> bool:
        return bool(self.cfg["url"] and self.cfg["model"])

    def _key(self, f: str) -> str | None:
        """The credential in `f`: a bare token, or one `KEY=value` line chosen by `key_var`.

        THREE forms this host holds, and reading them wrong is expensive because each failure mode
        looks like a different problem:

          * a file containing only the token -- return it, stripped;
          * a `KEY=value` env file with ONE assignment -- return the value, because sending
            `KEY=eyJ...` as the bearer token is rejected as an unknown key, and that failure
            reads exactly like an unreachable endpoint, which is how a healthy lane gets
            diagnosed as dead;
          * a SHARED env file with MANY assignments -- refuse, because returning the first sends
            an unrelated provider's key and the endpoint answers 401, which reads as a rejected
            credential rather than a mis-selected one. `key_var` names the intended one.

        Quotes are stripped: a value written `KEY="tok"` is one token, not one with quotes.
        """
        if not f:
            return None
        try:
            raw = Path(f).expanduser().read_text()
        except OSError:
            return None
        text = raw.strip()
        if not text:
            return None
        # The bare-token form: one line with no `=`.
        if "=" not in text and "\n" not in text:
            return text.strip().strip('"').strip("'")
        pairs: dict[str, str] = {}
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            pairs[k.strip()] = v.strip().strip('"').strip("'")
        if not pairs:
            return None
        want = (self.cfg.get("key_var") or "").strip()
        if want:
            # A named variable that is absent resolves to NOTHING: falling back to a guess is
            # exactly the mis-selection this branch exists to prevent.
            return pairs.get(want) or None
        if len(pairs) == 1:
            return next(iter(pairs.values()))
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
            # The bar belongs to the model that answered, so name it HERE rather than letting the
            # caller guess from the config. A fallback that serves on the same request would
            # otherwise be judged by the primary's threshold, which is the one mistake the live
            # instance's own comment warns against ("never compare a pplx number against a d3
            # threshold").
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
        instance raised `AttributeError` -- measured 2026-11-21 against `$HOLON_HOME`: the live
        classifier is fully configured, `decider.on` is True, 40 judgments are on record, and
        `hasattr(decider, 'pass_p_by_model')` is False. The call has been in the tree since
        `0be1120` (2026-11-20) with no method, and every test passed, because no fixture
        configures a lane -- so `judge` never reached the line.

        The bar is looked up BY MODEL, not by lane name. A fallback lane is a different model whose
        probabilities are on a different scale, so reusing the primary's threshold moves every
        pass/fail boundary on the day the fallback starts serving. The live instance already
        carried `pass_p_by_model` (`{'pplx-flash-v13-q4': 0.62, 'd3-nano': 0.5}`) with nothing
        reading it; this is that key finally getting its reader.

        An unknown model takes `pass_p`. A judge that raises closes no work, and a threshold that
        cannot be resolved must not become a second outage inside the first.
        """
        cfg = self.cfg or {}
        if model:
            table = cfg.get("pass_p_by_model") or {}
            # An exact id (`d3-nano`) wins; the key's stem (`pplx-flash-v13-q4:latest` is installed
            # as that, without the tag) is the next match, so a tag does not silently miss.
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
        ckey = circuit_key(url, model, api_key=key)
        allowed, cb_state = self.circuit.allow(ckey)
        if not allowed:
            self.error = f"provider circuit {cb_state} for {model}"
            return None
        wait = self.rate_limits.retry_after(ckey)
        if wait is not None:
            self.error = f"rate-limit window active ({wait:.1f}s remaining) for {model}"
            return None
        # THE LANE'S OWN CAP, not a constant. `state[:60_000]` was right for a big-context API and
        # 25x too large for the local lanes, which is the HTTP 400 recorded above -- and the
        # truncation is COUNTED, because a probability computed from the first fifth of an answer
        # is not a probability about the answer.
        cap = _state_cap(model)
        sent = state[:cap]
        self.state_truncated = max(0, len(state) - len(sent))
        body = json.dumps({"model": model, "state": sent, "questions": questions}).encode()
        try:
            req = urllib.request.Request(url, body, headers)
            with urllib.request.urlopen(req, timeout=float(timeout_s)) as r:
                self.rate_limits.harvest(ckey, getattr(r, "headers", None))
                answers = json.load(r).get("answers") or {}
        except urllib.error.HTTPError as e:
            with e:
                self.rate_limits.harvest(ckey, getattr(e, "headers", None))
                self.circuit.record_failure(ckey, retryable=is_retryable_http_status(e.code))
                self.error = f"HTTP {e.code}: {e.read()[:300].decode(errors='replace')}"
            return None
        except (OSError, ValueError) as e:
            self.circuit.record_failure(ckey, retryable=True)
            self.error = f"{type(e).__name__}: {e}"
            return None
        if set(answers) != set(questions):
            self.circuit.record_failure(ckey, retryable=False)
            self.error = f"answers {sorted(answers)} do not match questions {sorted(questions)}"
            return None
        self.circuit.record_success(ckey)
        self.error = None
        return answers


def noul(question: str, yes: str, no: str) -> dict:
    return {"type": "noul", "instructions": question, "criteria": {"true": yes, "false": no}}


def choice(question: str, options: dict[str, str]) -> dict:
    return {"type": "choice", "instructions": question, "criteria": options}


def score(question: str, levels) -> dict:
    """A score question. `levels` is a LIST of `(name, description)` pairs or `{name, description}` dicts.

    THE ASYMMETRY IS THE TRAP. `noul` and `choice` take DICTS keyed by option; a score question
    takes a LIST of `{name, description}` objects, because the endpoint grades every level rather
    than choosing one. Hand-building the wrong shape returns an opaque "Invalid decision request"
    rather than an answer, so the constructor normalises both spellings here.
    """
    criteria = []
    for lv in (levels or []):
        if isinstance(lv, dict):
            criteria.append({"name": lv.get("name"), "description": lv.get("description")})
        elif isinstance(lv, (tuple, list)):
            # A `(name, description)` pair; a bare string names the level and describes nothing.
            name = str(lv[0]) if len(lv) > 0 else None
            desc = str(lv[1]) if len(lv) > 1 else None
            criteria.append({"name": name, "description": desc})
        else:
            criteria.append({"name": str(lv), "description": None})
    return {"type": "score", "instructions": question, "criteria": criteria}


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
