"""Post-run `dept_lint` diff gate (Wave-3 Track C).

Layer: L1 — a pure function of (repo files, genome lint, runtime_snapshot), exactly
like `dept_lint` itself. ZERO `execution` imports: this module is wired inside
`work.py` / `kernel_operations.py` at the Wave-3 merge, and a module-scope upward
import would add a reverse edge the import-direction gate refuses (a function-local
import would work, but the gate should not have to be reasoned about at a call site
that runs after every body).

The rule the gate enforces:

    pre-existing errors do NOT fail an unrelated run — a scope carrying 308
    `design-aesthetics` errors must not block a run that touched none of them —
    but ANY error that was not in the baseline DOES fail, with the finding's
    `{rule_id, path, why, fix_hint, context_refs}` attached so the failure names
    its own repair.

The intended wire-in (three lines, Wave-3 merge owns it):

    from holon.integrity import lint_gate
    _lint_base = lint_gate.capture_lint_baseline(k.home.root, scope)   # before dispatch
    ...                                                                # the run happens
    _lint_diff = lint_gate.diff_lint_post_run(k.home.root, scope, _lint_base)
    if not _lint_diff.passed:
        <fail the work / open an incident naming _lint_diff.new_errors>
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from holon.integrity import dept_lint


def _error_key(f: dict) -> tuple[str, str]:
    """A finding's diff identity: `(rule_id, path)`.

    A finding with no `path` (a scope-level rollup) falls back to its message so
    two different scope-level findings under one rule do not collapse into a
    single key — collapsing them would let a NEW error hide behind a resolved
    one of the same rule.
    """
    return (str(f.get("rule_id") or ""),
            str(f.get("path") or f.get("message") or ""))


def _errors(findings: Iterable[dict]) -> list[dict]:
    return [f for f in findings if f.get("severity") == "error"]


def lint_errors(home: Path | str, scope: str, *,
                runtime_snapshot: dict | None = None,
                run_genome: bool = True) -> list[dict]:
    """The scope's current `dept_lint` ERROR findings (warnings/infos excluded)."""
    res = dept_lint.lint_scope(home, scope, runtime_snapshot=runtime_snapshot,
                               run_genome=run_genome)
    return _errors(res.get("findings") or [])


@dataclass(frozen=True)
class LintBaseline:
    """The error set a scope carried before a run. `errors` is the diff key set;
    `findings` keeps the full envelopes so a report can say what was already wrong."""

    scope: str
    home: str
    taken_at: float
    errors: frozenset[tuple[str, str]] = frozenset()
    findings: tuple[dict, ...] = ()

    @property
    def error_count(self) -> int:
        return len(self.errors)

    def to_dict(self) -> dict:
        return {"scope": self.scope, "home": self.home, "taken_at": self.taken_at,
                "errors": sorted(list(self.errors)),
                "findings": [dict(f) for f in self.findings]}

    @classmethod
    def from_dict(cls, d: dict) -> "LintBaseline":
        return cls(scope=str(d.get("scope") or ""), home=str(d.get("home") or ""),
                   taken_at=float(d.get("taken_at") or 0.0),
                   errors=frozenset(tuple(e) for e in d.get("errors") or ()),
                   findings=tuple(dict(f) for f in d.get("findings") or ()))


@dataclass
class LintDiffResult:
    """What changed between baseline and post-run lint.

    `passed` is False iff `new_errors` is non-empty — the ONLY failure mode.
    `resolved_errors` is reported for the record (a run that fixed a pre-existing
    error is good news, not a gate event)."""

    scope: str
    passed: bool
    new_errors: list[dict] = field(default_factory=list)
    resolved_errors: list[tuple[str, str]] = field(default_factory=list)
    pre_existing_count: int = 0
    post_error_count: int = 0
    baseline_at: float = 0.0
    checked_at: float = 0.0

    def to_dict(self) -> dict:
        return {"scope": self.scope, "passed": self.passed,
                "new_errors": self.new_errors,
                "resolved_errors": [list(e) for e in self.resolved_errors],
                "pre_existing_count": self.pre_existing_count,
                "post_error_count": self.post_error_count,
                "baseline_at": self.baseline_at, "checked_at": self.checked_at}


def capture_lint_baseline(home: Path | str, scope: str, *,
                          runtime_snapshot: dict | None = None,
                          run_genome: bool = True) -> LintBaseline:
    """Snapshot the scope's current `dept_lint` error set. Read-only."""
    findings = lint_errors(home, scope, runtime_snapshot=runtime_snapshot,
                           run_genome=run_genome)
    return LintBaseline(scope=scope, home=str(home), taken_at=time.time(),
                        errors=frozenset(_error_key(f) for f in findings),
                        findings=tuple(findings))


def diff_lint_post_run(home: Path | str, scope: str,
                       baseline: LintBaseline | set[tuple[str, str]] | dict,
                       *, runtime_snapshot: dict | None = None,
                       run_genome: bool = True) -> LintDiffResult:
    """Re-lint `scope` and diff against `baseline`.

    `baseline` may be a `LintBaseline` (the snapshot helper's own output), a bare
    `set[tuple[str, str]]` of error keys, or a `LintBaseline.to_dict()` payload —
    the wire-in site may hold the baseline across a process boundary.
    """
    if isinstance(baseline, LintBaseline):
        before = set(baseline.errors)
        taken_at = baseline.taken_at
    elif isinstance(baseline, dict):
        b = LintBaseline.from_dict(baseline)
        before, taken_at = set(b.errors), b.taken_at
    else:
        before, taken_at = set(baseline or ()), 0.0
    findings = lint_errors(home, scope, runtime_snapshot=runtime_snapshot,
                           run_genome=run_genome)
    after = {_error_key(f): f for f in findings}
    new_keys = sorted(set(after) - before)
    resolved = sorted(before - set(after))
    return LintDiffResult(
        scope=scope,
        passed=not new_keys,
        new_errors=[after[k] for k in new_keys],
        resolved_errors=resolved,
        pre_existing_count=len(before),
        post_error_count=len(after),
        baseline_at=taken_at,
        checked_at=time.time(),
    )


def diff_lint(home: Path | str, scope: str,
              pre_errors: LintBaseline | set[tuple[str, str]] | dict | None = None,
              *, runtime_snapshot: dict | None = None,
              run_genome: bool = True) -> LintDiffResult:
    """One-shot form: diff the current lint against a pre-collected error set.

    `pre_errors=None` captures a baseline and diffs against it in the same call —
    every error then reads as "new", which is the fail-closed answer for a caller
    that forgot to snapshot. Pass `capture_lint_baseline(...)` output for the
    real gate.
    """
    if pre_errors is None:
        pre_errors = capture_lint_baseline(home, scope,
                                           runtime_snapshot=runtime_snapshot,
                                           run_genome=run_genome)
    return diff_lint_post_run(home, scope, pre_errors,
                              runtime_snapshot=runtime_snapshot,
                              run_genome=run_genome)


__all__ = [
    "LintBaseline",
    "LintDiffResult",
    "capture_lint_baseline",
    "diff_lint",
    "diff_lint_post_run",
    "lint_errors",
]
