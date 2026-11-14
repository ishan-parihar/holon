"""The rule registry: an AD/RG record's `Check:` id resolves to a function, or the record is unbound.

The corpus is 91 markdown records (83 AD, 25 RG) across seven capability trees, and until this module
**0 of 91 had an executable binding**: fifteen ids appear in code, all fifteen as string literals in a
lookup table, and a name in a dict is a citation rather than an enforcement path. This module is the
other half of that -- the place an id becomes something that runs.

Three rules, and they are the whole design:

1. **A rule returns its violations, not a boolean.** A boolean cannot say *which* record broke, and an
   integrity report that says "1 failure" is a riddle. Empty list means it holds.
2. **The decorator registers at import.** The registry is the set of imported `checks.py` modules, so
   an id cannot exist on paper only: an id with no function never registers, and the record that names
   it reports UNBOUND.
3. **The docstring is the falsifier.** A rule that proves a proxy is worse than no rule, because it
   buys confidence the record cannot earn -- which is exactly how CP-RG-008 passed at 100/100 while
   8 of 19 strategies referenced the wrong domain. The runner compares the docstring against the
   record's own `Falsified-by` and reports DRIFTED when they disagree.

A rule may be `prose` -- the explicit declaration that a record states a choice and claims no
invariant. It is a first-class state, not a missing one, because most decision records are choices and
forcing a check onto a choice produces a check that proves nothing.
"""

from __future__ import annotations

import importlib
import importlib.util
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

# id -> rule. Populated by @rule at import, so the registry is what actually loaded.
_REGISTRY: dict[str, "Rule"] = {}
# Which module each id came from, so a violation can name the file that should carry the fix.
_SOURCES: dict[str, str] = {}

PROSE = "prose"


@dataclass(frozen=True)
class Rule:
    id: str
    fn: Callable
    falsifies: str
    docstring: str
    source: str


class DriftError(ValueError):
    """A rule's docstring does not match the record's `Falsified-by`."""


def rule(rid: str, falsifies: str = ""):
    """Register `fn` as the check for rule id `rid`.

    `falsifies` names the record id the rule exists to protect. The decorator is deliberately
    shallow: it records, it does not enforce. Enforcement is `load_unit_rules` plus the runner,
    because a decorator that raised on a missing record would make importing a capability fail
    for a reason that has nothing to do with the capability.
    """
    def deco(fn: Callable) -> Callable:
        if rid in _REGISTRY:
            raise ValueError(f"rule {rid!r} is registered twice: "
                             f"{_SOURCES[rid]} and {fn.__code__.co_filename}")
        _REGISTRY[rid] = Rule(id=rid, fn=fn, falsifies=falsifies,
                              docstring=(fn.__doc__ or "").strip(), source=fn.__code__.co_filename)
        _SOURCES[rid] = fn.__code__.co_filename
        return fn
    return deco


def register(rid: str, fn: Callable, falsifies: str = "", source: str = "") -> Rule:
    """Register an already-defined function (used when a module cannot import the decorator)."""
    if rid in _REGISTRY:
        raise ValueError(f"rule {rid!r} is registered twice")
    r = Rule(id=rid, fn=fn, falsifies=falsifies, docstring=(fn.__doc__ or "").strip(),
             source=source or fn.__code__.co_filename)
    _REGISTRY[rid] = r
    _SOURCES[rid] = r.source
    return r


def get(rid: str) -> Rule | None:
    return _REGISTRY.get(rid)


def all_rules() -> dict[str, Rule]:
    return dict(_REGISTRY)


def load_unit_rules(path: str | Path) -> list[str]:
    """Import a capability's `checks.py`, which registers its rules as a side effect.

    Returns the ids that module registered. A module that does not exist is not an error -- most
    capabilities have no rules yet -- but a module that exists and registers nothing is worth
    knowing about, so the caller can tell the difference from the returned list.
    """
    p = Path(path)
    if not p.is_file():
        return []
    before = set(_REGISTRY)
    spec = importlib.util.spec_from_file_location(f"_checks_{p.parent.name}", p)
    if spec is None or spec.loader is None:
        return []
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return sorted(set(_REGISTRY) - before)


# --------------------------------------------------------------------------- the records

_CHECK_RE = re.compile(r"^Check:\s*(.+?)\s*$", re.M)
_FALSIFY_RE = re.compile(r"^Falsified-by:\s*(.+?)\s*$", re.M)
_ID_RE = re.compile(r'^ID:\s*"?([^"\n]+?)"?\s*$', re.M)
_TITLE_RE = re.compile(r'^Title:\s*"?([^"\n]+?)"?\s*$', re.M)


def _unquote(v: str) -> str:
    """The corpus quotes its scalar values (`Title: "..."`), and the ID regex already strips them.

    `Check` and `Falsified-by` did not, so `Check: prose` parsed as `"prose"` and the record's
    falsifier kept its quotes -- which made the very first bound record report DRIFTED for the right
    reason (the strings differed) and would have made every rule look drifted.
    """
    return v.strip().strip('"').strip("'").strip()


@dataclass(frozen=True)
class Record:
    id: str
    title: str
    check: str
    falsified_by: str
    path: str
    kind: str          # "RG" | "AD" | "other"


def parse_record(text: str, path: str) -> Record | None:
    """Parse one record's frontmatter. `check` is None when the record declares nothing.

    A record with no `Check:` field parses with `check=None`, and the caller reports it as
    UNDECLARED rather than silently skipping it -- an absent field is indistinguishable from a
    rule nobody has got round to, and that is the state the whole design exists to make visible.
    """
    m = _ID_RE.search(text)
    if not m:
        return None
    rid = m.group(1).strip()
    kind = "RG" if "-RG-" in rid else ("AD" if "-AD-" in rid else "other")
    cm = _CHECK_RE.search(text)
    fm = _FALSIFY_RE.search(text)
    tm = _TITLE_RE.search(text)
    return Record(id=rid, title=tm.group(1).strip() if tm else "",
                  check=_unquote(cm.group(1)) if cm else None,
                  falsified_by=_unquote(fm.group(1)) if fm else "",
                  path=path, kind=kind)


def records(home: Path, include: tuple[str, ...] = ("decisions", "regressions")) -> list[Record]:
    """Every AD/RG record under the instance's capability trees.

    Both directory names are scanned wherever they appear (`<unit>/decisions`,
    `<unit>/core/regressions`, and a brick's copy), because the records were migrated from a
    layout that nested them inconsistently and the corpus is the union of all of them.
    """
    out: list[Record] = []
    root = Path(home) / "capabilities"
    if not root.is_dir():
        return out
    for name in include:
        for d in root.rglob(name):
            if "__pycache__" in str(d) or not d.is_dir():
                continue
            for f in sorted(d.glob("*.md")):
                try:
                    r = parse_record(f.read_text(errors="ignore"), str(f))
                except OSError:
                    continue
                if r:
                    out.append(r)
    # one record can appear in a brick and its unmoved source; the id is the identity
    seen: dict[str, Record] = {}
    for r in out:
        seen.setdefault(r.id, r)
    return sorted(seen.values(), key=lambda r: r.id)