"""The integrity runner: every AD/RG record, resolved to a check, reported in one of six states.

The six states are the whole point of the report, and each one is a different instruction to the
operator:

  HOLDS       bound, and the check returned no violations
  VIOLATED    bound, and the check named its violations -- these are the bugs the corpus describes
  UNBOUND     the record names a `Check:` id that no module registers
  DRIFTED     bound, but the check's docstring does not match the record's `Falsified-by`
  PROSE       `Check: prose` -- a declared choice, no invariant claimed
  UNDECLARED  no `Check:` field at all

UNDECLARED is reported rather than skipped because an absent field is indistinguishable from a rule
nobody has got round to, and that ambiguity is the state this whole layer exists to remove.

Exit code: non-zero on VIOLATED and UNBOUND, because both are a promise the system cannot keep. DRIFTED
warns (a check proving the wrong thing is a defect, but not a broken build), and PROSE is legitimate.
"""

from __future__ import annotations

import re as _re
from dataclasses import dataclass, field

from . import rules


@dataclass
class Result:
    record: rules.Record
    state: str
    violations: list[str] = field(default_factory=list)
    detail: str = ""

    @property
    def gating(self) -> bool:
        return self.state in ("VIOLATED", "UNBOUND")


def _run_one(rec: rules.Record, k) -> Result:
    """Resolve one record's `Check:` to a rule and run it."""
    if rec.check is None:
        return Result(rec, "UNDECLARED",
                      detail="no `Check:` field -- add one, or `Check: prose` if it claims no invariant")
    # `prose` compared case- and comment-insensitively. Measured: `Check: Prose` and `Check: PROSE`
    # both fell through to a rule lookup and reported UNBOUND, so the first person to write the
    # declaration in the obvious capitalisation would have filed a bug against a correct corpus.
    if rec.check.split("#")[0].strip().lower() == rules.PROSE:
        return Result(rec, "PROSE", detail="declared prose: a choice, no invariant claimed")
    r = rules.get(rec.check)
    if r is None:
        # If the capability that should own this rule failed to import, say so: "no module
        # registers this id" and "the module is broken" are different instructions to a person, and
        # only the second one is a bug in the layer rather than a gap in the corpus.
        broken = [f"{cap}: {err}" for cap, err in LOAD_ERRORS.items()
                  if f"/capabilities/{cap}/" in rec.path]
        return Result(rec, "UNBOUND",
                      detail=(f"the rule module failed to import -- {broken[0]}" if broken
                              else f"no module registers {rec.check!r}"))
    # DRIFT: the rule's own docstring must name what the record says it falsifies. A check that
    # proves a proxy is worse than none, because it buys confidence the rule cannot earn.
    # Whitespace-normalized, because a docstring wraps at the author's line length and the
    # record's sentence does not. Measured on the first bound record: the text matched exactly and
    # the comparison still reported DRIFTED, because the docstring had a newline in the middle of
    # the phrase. A drift check that fires on a correct pair trains the reader to ignore drift.
    #
    # **AND `falsifies` MUST BE READ, NOT MERELY WRITTEN.** It was the only field in the layer that
    # nothing consumed (measured 2026-11-15: two writes, zero reads), so a rule registered against
    # the wrong record could not be caught -- constructed case: a rule declaring `X-AD-009` whose
    # docstring guards `X-RG-001` reported nothing at all, and the record it claimed to protect was
    # exactly the one left UNDECLARED. This is the check that makes the field an assertion.
    _norm = lambda t: " ".join(t.split()).lower()
    # A falsifier is written by hand, so it arrives in whatever shape the author types: `X-RG-001`,
    # `X-RG-001, X-RG-002`, backticked, with a trailing period, on separate lines. Measured 2026-11-15:
    # an exact-string compare after a `[,;]` split reported DRIFTED -- a false alarm on a CORRECT
    # record -- for `'X-RG-001.'`, `` '`X-RG-001`' ``, `'X-RG-001\\nX-RG-002'`, `'guards X-RG-001
    # only'` and lowercase `'x-rg-001'`. The claim list is normalised the same way an id is, and the
    # comparison is case-insensitive like the four field regexes above it.
    _claims = [_norm(rules._clean_id(c)) for c in _re.split(r"[,;\n]\s*", r.falsifies or "")]
    _claims = [c for c in _claims if c]
    # A falsifier written as a sentence ("guards X-RG-001 only") still names an id, and failing to see
    # it is a false DRIFTED on a correct record. Any id-shaped token in the field is a claim.
    _claims += [_norm(m) for m in rules.ID_IN_PROSE_RE.findall(r.falsifies or "")]
    if _claims and _norm(rec.id) not in _claims:
        return Result(rec, "DRIFTED",
                      detail=f"{rec.check} declares it falsifies {', '.join(sorted(set(_claims)))}, "
                             f"not {rec.id}")
    if rec.falsified_by and r.docstring and _norm(rec.falsified_by) not in _norm(r.docstring):
        return Result(rec, "DRIFTED",
                      detail=f"{rec.check} does not restate: {rec.falsified_by.strip()[:70]}")
    try:
        violations = r.fn(k) or []
    except Exception as e:                      # a rule that cannot run is a broken rule
        return Result(rec, "UNBOUND", detail=f"{rec.check} raised {type(e).__name__}: {e}")
    if violations:
        return Result(rec, "VIOLATED", violations=list(violations))
    return Result(rec, "HOLDS")


# Rule modules that failed to import, by capability. A broken module registers nothing, so every
# record naming its rules would otherwise report UNBOUND -- "no module registers this id" -- when
# the truth is "the module is broken". Measured: a checks.py importing a nonexistent name raises
# ModuleNotFoundError, the loader swallowed it, and the corpus read as less complete than it is.
LOAD_ERRORS: dict[str, str] = {}


def load_all(k) -> list[str]:
    """Import every capability's `checks.py` so its rules register. Returns the errors.

    An error is returned rather than raised, because one broken module must not stop the other
    capabilities' rules from running -- but it is returned rather than swallowed, because a rule
    module that does not load is the difference between "no rule was written" and "the rule is
    broken", and the report must be able to say which.
    """
    LOAD_ERRORS.clear()
    root = k.home.root / "capabilities"
    if not root.is_dir():
        return []
    for d in sorted(root.iterdir()):
        if not d.is_dir():
            continue
        for cand in (d / "brick" / "checks.py", d / "checks.py"):
            if not cand.is_file():
                continue
            try:
                rules.load_unit_rules(cand)
            except Exception as e:
                LOAD_ERRORS[d.name] = f"{cand}: {type(e).__name__}: {e}"
            break
    return list(LOAD_ERRORS.items())


def run(k, unit: str | None = None, load_units: bool = True) -> list[Result]:
    """Run every record's check. `unit` scopes to one capability's records and rules."""
    if load_units:
        load_all(k)
    recs = rules.records(k.home.root)
    if unit:
        # A path SEGMENT, not a substring: `--unit crm` must not also match a hypothetical
        # `crm-archive`, and `--unit c` must match nothing rather than silently widening.
        recs = [r for r in recs
                if r.path.split("/capabilities/")[-1].split("/")[0] == unit]
    return [_run_one(r, k) for r in recs]


def summarise(results) -> dict:
    """The number that matters: how many records are really enforced.

    The corpus's real size is bound-and-holding + bound-and-violated, not the file count. The
    rest are prose or gaps, and saying which is the whole value of the report.
    """
    states: dict[str, int] = {}
    for r in results:
        s = r.state if hasattr(r, "state") else r["state"]
        states[s] = states.get(s, 0) + 1
    return {"total": len(results), "states": states,
            "enforced": states.get("HOLDS", 0) + states.get("VIOLATED", 0)}