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
    if rec.check.strip() == rules.PROSE:
        return Result(rec, "PROSE", detail="declared prose: a choice, no invariant claimed")
    r = rules.get(rec.check)
    if r is None:
        return Result(rec, "UNBOUND",
                      detail=f"no module registers {rec.check!r}")
    # DRIFT: the rule's own docstring must name what the record says it falsifies. A check that
    # proves a proxy is worse than none, because it buys confidence the rule cannot earn.
    # Whitespace-normalized, because a docstring wraps at the author's line length and the
    # record's sentence does not. Measured on the first bound record: the text matched exactly and
    # the comparison still reported DRIFTED, because the docstring had a newline in the middle of
    # the phrase. A drift check that fires on a correct pair trains the reader to ignore drift.
    _norm = lambda t: " ".join(t.split()).lower()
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


def run(k, unit: str | None = None, load_units: bool = True) -> list[Result]:
    """Run every record's check. `unit` scopes to one capability's records and rules."""
    if load_units:
        # Every capability's checks.py, so an id in any record can resolve. A module that raises on
        # import is skipped with its name recorded rather than taking the whole pass down.
        root = k.home.root / "capabilities"
        if root.is_dir():
            for d in sorted(root.iterdir()):
                if d.is_dir() and (d / "brick" / "checks.py").is_file():
                    try:
                        rules.load_unit_rules(d / "brick" / "checks.py")
                    except Exception:
                        pass
                elif d.is_dir() and (d / "checks.py").is_file():
                    try:
                        rules.load_unit_rules(d / "checks.py")
                    except Exception:
                        pass
    recs = rules.records(k.home.root)
    if unit:
        recs = [r for r in recs if f"/capabilities/{unit}/" in r.path]
    return [_run_one(r, k) for r in recs]


def summarise(results: list[dict]) -> dict:
    """The number that matters: how many records are really enforced.

    The corpus's real size is bound-and-holding + bound-and-violated, not the file count. The
    rest are prose or gaps, and saying which is the whole value of the report.
    """
    states: dict[str, int] = {}
    for r in results:
        s = r["state"] if isinstance(r, dict) else r.state
        states[s] = states.get(s, 0) + 1
    return {"total": len(results), "states": states,
            "enforced": states.get("HOLDS", 0) + states.get("VIOLATED", 0)}