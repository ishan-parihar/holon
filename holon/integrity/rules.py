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
# Record files under `decisions/`/`regressions/` that parsed to nothing. Module state for the same
# reason `integrity.LOAD_ERRORS` is: a caller that asks for the corpus must be able to see the part
# of it that could not be read, or the count silently shrinks to match the tree.
UNPARSED: list[str] = []
# Files in those directories that carry a frontmatter block but are neither a record nor a broken one:
# a prose page, or a record whose filename and fields are both off-convention. Reported, not gated --
# see the call site. Without this list such a file was indistinguishable from an empty directory.
UNRECOGNISED: list[str] = []

PROSE = "prose"


def undeclared_rules() -> list[str]:
    """Rules registered with no `falsifies` declaration, id-sorted.

    `_run_one` reads `falsifies` and reports DRIFTED when the record it is bound to is not the record
    the rule names -- but the decorator defaults the field to `""`, so a rule that declares nothing
    has no claim to contradict and the guard's condition is simply false. Measured 2026-11-15: a rule
    registered with no `falsifies`, bound to an unrelated Critical regression, whose record carried no
    `Falsified-by` either, reported HOLDS and `ENFORCED: 1 of 1`. That is the same write-only field
    the guard was written to replace, one level up. Nothing here fails on it -- a rule may
    legitimately guard several records and name them in its docstring -- but the report says so.
    """
    return sorted(rid for rid, r in _REGISTRY.items() if not (r.falsifies or "").strip())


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

_CHECK_RE = re.compile(r"^Check:[ \t]*(.+?)[ \t]*$", re.M | re.I)
_FALSIFY_RE = re.compile(r"^Falsified-by:[ \t]*(.+?)[ \t]*$", re.M | re.I)
# **CASE-INSENSITIVE, AND THE DENOMINATOR DEPENDS ON IT.** Measured 2026-11-15: 121 record files on
# the instance, 108 carrying `ID:` and 13 carrying lowercase `id:`. Those 13 returned None from
# `parse_record` and were dropped by `if r:` in `records()` -- not UNDECLARED, not counted, not
# mentioned. Nine ids vanished from the report entirely, `CAM-RG-002` (a Critical regression) among
# them, so "6 of 91 enforced" was a ratio over a number nobody could check. A record that fails to
# parse is the corpus's own defect, and the count must say so rather than shrink.
#
# **`[ \t]*`, NOT `\s*`, BEFORE THE VALUE.** `\s` matches a newline, so `id:` with an empty value let
# the regex run into the NEXT line and mint it as the id: measured 2026-11-15, `id:\\ntitle: t`
# produced `id='title: t'`. An empty value is a defect in the record, and it must not silently become
# whatever is written below it.
_ID_RE = re.compile(r'^id:[ \t]*"?([^"\n]+?)"?[ \t]*$', re.M | re.I)
_TITLE_RE = re.compile(r'^title:[ \t]*"?([^"\n]+?)"?[ \t]*$', re.M | re.I)
# The filename convention: every record on the instance is named `<PREFIX>-AD-<n>-…` or
# `<PREFIX>-RG-<n>-…` (measured 2026-11-15: 121 of 121). It is the one property a record has that no
# note does, so it is the first of the two candidate tests in `_is_record_candidate`.
_ID_STEM_RE = re.compile(r"^[A-Z]{2,6}-(?:AD|RG)-\d+")
# An id written inside prose: `guards X-RG-001 only`, `see RI-AD-038 and CP-RG-008`. The record ids in
# this corpus are always `<PREFIX>-AD-<n>` or `<PREFIX>-RG-<n>`, so the shape is unambiguous.
ID_IN_PROSE_RE = re.compile(r"\b[A-Z]{2,6}-(?:AD|RG)-\d+\b")


def _unquote(v: str) -> str:
    """The corpus quotes its scalar values (`Title: "..."`), and the ID regex already strips them.

    `Check` and `Falsified-by` did not, so `Check: prose` parsed as `"prose"` and the record's
    falsifier kept its quotes -- which made the very first bound record report DRIFTED for the right
    reason (the strings differed) and would have made every rule look drifted.
    """
    return v.strip().strip('"').strip("'").strip()


def _clean_id(v: str) -> str:
    """An id as the record meant it: no quotes, no trailing comment, no trailing punctuation.

    Measured 2026-11-15: `id: 'AD-333'` kept its single quotes and degraded `kind` to `other`;
    `id: AD-444 # minted 2026-11-15` carried the comment into the id, so the report could not match
    the record by the id a reader would type. Both are the same file the corpus means.
    """
    s = _unquote(v)
    s = s.split("#", 1)[0].strip()          # a trailing comment is not part of the id
    return s.strip("`").strip().rstrip(".,;")


@dataclass(frozen=True)
class Record:
    id: str
    title: str
    check: str
    falsified_by: str
    path: str
    kind: str          # "RG" | "AD" | "other"


def _leading_block(text: str) -> str | None:
    """The YAML between the file's opening fence and its closing one, or None.

    **TOLERANT OF THE FOUR THINGS REAL FILES DO.** The old regex was `^---\\n(.*?)\\n---\\n`, which
    fails on a UTF-8 BOM, on a blank line before the fence, and on CRLF line endings -- and when it
    failed it fell back to the WHOLE FILE as the head, so a `Check:` in the body bound the record to
    a rule the frontmatter never named. Measured 2026-11-15 on a CRLF record: it parsed with
    `check='crm.consumer_symlinks_resolve'` from the body; the same bytes with LF endings parsed with
    `check=None`. That is the silent rebinding the docstring below claims was closed, one line ending
    away. A file with a BOM or a leading blank line was dropped entirely, so a broken record vanished
    from the report instead of being counted.
    """
    t = text.lstrip("\ufeff").lstrip()
    if not t.startswith("---"):
        return None
    t = t[3:]
    if t.startswith("\r"):
        t = t[1:]
    elif t.startswith("\n"):
        t = t[1:]
    end = re.search(r"\r?\n---\s*(\r?\n|$)", t)
    return t[:end.start()] if end else None


def parse_record(text: str, path: str) -> Record | None:
    """Parse one record's frontmatter. `check` is None when the record declares nothing.

    A record with no `Check:` field parses with `check=None`, and the caller reports it as
    UNDECLARED rather than silently skipping it -- an absent field is indistinguishable from a
    rule nobody has got round to, and that is the state the whole design exists to make visible.
    """
    # The frontmatter is the first `---` block and nothing else. The first version searched the
    # whole file, so a record whose BODY said "Check: see the validator" would bind to that id --
    # latent today (0 records carry a body Check: line, measured) and a silent rebinding the moment
    # one does. `_leading_block` keeps that promise across line endings; the fallback to the whole
    # file is gone, because a file with no closing fence has no frontmatter to trust and guessing at
    # its body is what produced the phantom ids (`id: AD-901` in a prose sentence became a record).
    head = _leading_block(text)
    if head is None:
        return None
    m = _ID_RE.search(head)
    if not m:
        return None
    rid = _clean_id(m.group(1))
    kind = "RG" if "-RG-" in rid else ("AD" if "-AD-" in rid else "other")
    cm = _CHECK_RE.search(head)
    fmatch = _FALSIFY_RE.search(head)
    tm = _TITLE_RE.search(head)
    return Record(id=rid, title=tm.group(1).strip() if tm else "",
                  check=_unquote(cm.group(1)) if cm else None,
                  falsified_by=_unquote(fmatch.group(1)) if fmatch else "",
                  path=path, kind=kind)


def _is_record_candidate(f: Path, text: str) -> bool:
    """Whether a file in `decisions/`/`regressions/` was trying to be a record.

    See the comment at the call site: a filename carrying an id (all 121 real records do, measured
    2026-11-15) or a frontmatter block declaring `Check`/`Falsified-by` (the two fields only a record
    has). A `README.md` with a title, an index page with a status, and a prose note that mentions an
    id in a sentence are all notes, and none of them is a broken record.
    """
    if _ID_STEM_RE.match(f.stem):
        return True
    head = _leading_block(text)
    if not head:
        return False
    # A block that declares any of the three fields only a record has: an `id:`, a `Check:`, or a
    # `Falsified-by:`. A title, a status or a description is something any note carries.
    return bool(_ID_RE.search(head) or _CHECK_RE.search(head) or _FALSIFY_RE.search(head))


def records(home: Path, include: tuple[str, ...] = ("decisions", "regressions")) -> list[Record]:
    """Every AD/RG record under the instance's capability trees.

    Both directory names are scanned wherever they appear (`<unit>/decisions`,
    `<unit>/core/regressions`, and a brick's copy), because the records were migrated from a
    layout that nested them inconsistently and the corpus is the union of all of them.

    A file in one of those directories that parses to nothing is a DEFECT, not an absence: measured
    2026-11-15, 13 of 121 files carried lowercase `id:` and were dropped in silence, taking nine
    ids out of the report. They are collected in `UNPARSED` so the count can be checked against the
    tree instead of shrinking to match it.
    """
    UNPARSED.clear()
    UNRECOGNISED.clear()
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
                    text = f.read_text(errors="ignore")
                except OSError:
                    UNPARSED.append(str(f))
                    continue
                r = parse_record(text, str(f))
                if r:
                    out.append(r)
                elif _is_record_candidate(f, text):
                    # **A FILE COUNTS ONLY IF IT TRIED TO BE A RECORD.** The first version flagged every
                    # unparsed `.md` in these directories, so one `decisions/README.md` paged the 06:00
                    # gate for documentation. The second version used "has a frontmatter block", which is
                    # a property most markdown NOTES also have: measured on a scratch home, an index page
                    # carrying `---\\ntitle: ...\\n---` still produced "1 unparsed" and exit 1.
                    #
                    # Two tests that actually separate a record from a note, and a file needs either:
                    # the stem carries an id (all 121 real records do, measured), or the block declares a
                    # field only a record declares (`Check` / `Falsified-by`). Everything else is a note
                    # that happens to live beside the records, and a note is not a broken record.
                    UNPARSED.append(str(f))
                elif _leading_block(text):
                    # **THREE STATES, NOT TWO.** A file that is neither a record, a broken record, nor a
                    # documentation page still cannot vanish: measured 2026-11-15, a record whose FILENAME
                    # carries no id (the convention is `<PREFIX>-AD-<n>-…`, and 121 of 121 obey it today)
                    # and whose block declares no `id:`/`Check:`/`Falsified-by:` -- its `Check:` mangled to
                    # `chek:`, say -- was dropped with no row anywhere, which is the same shrink-to-match-
                    # the-tree defect the counter exists to close. It is reported, NOT gated: the alternative
                    # is paging the 06:00 gate for a prose page that happens to live in `decisions/`, which
                    # is the defect the first version had. A reader sees the file and rules on it.
                    UNRECOGNISED.append(str(f))
    # A record can appear in two files -- 17 ids do, in `<unit>/decisions` and `<unit>/core/decisions`.
    # The id is the identity, so one row is reported, BUT which copy wins must not depend on `rglob`
    # order: when the copies disagree on `Check:` the disagreement is the finding, because binding one
    # copy and not the other is exactly what this layer exists to surface. Measured before the fix: the
    # copies agree today, so this is latent and the moment one is bound it becomes live.
    seen: dict[str, Record] = {}
    for r in out:
        prev = seen.get(r.id)
        if prev is None:
            seen[r.id] = r
        elif prev.check != r.check:
            # keep the bound one, so the report does not flip with the walk, and say both paths
            winner = r if (r.check and not prev.check) else prev
            seen[r.id] = Record(id=winner.id, title=winner.title, check=winner.check,
                                falsified_by=winner.falsified_by or prev.falsified_by,
                                path=f"{prev.path} ALSO {r.path}", kind=winner.kind)
    return sorted(seen.values(), key=lambda r: r.id)