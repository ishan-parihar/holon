#!/usr/bin/env python3
"""lifeos_report — the weekly report, rendered from the stores that already hold the facts.

    lifeos_report.py week [--date YYYY-MM-DD] [--config FILE] [--genome DIR]
                          [--token-file FILE] [--json] [--brief] [--fail-on-gap]

WHY THIS EXISTS. The Life-OS's stores are full and the flow between them is cut
(`docs/design/2026-11-25-the-operational-thesis.md`). A report is the cheapest transit that
exists: it reads every store and writes none of them, so it cannot corrupt the thing it reports
on. The boundary record's law holds here — no system writes another's store.

WHAT IT READS (never writes):
  * the goal-pipeline genome — telos, axes, initiatives, vectors, drives (markdown + frontmatter)
  * the Notion Life-OS, EIGHT stores (query only): Logbook, Trajectory, Synthesis, Cadence,
    Atlas, Skills, Profile, Areas

  Profile is the spine's top (what a Goal's `Serves` points at) and Areas is the *where* (its
  `Charter` relation is what a standalone row resolves its Anchor through). A six-store reader
  silently omitted both, and the report read 0 Charters for the wrong reason.

THREE SURFACES, ONE DICT. `--brief` and `scripts/lifeos_review.py` both project this module's
own result rather than re-deriving anything, so a correction lands in all three at once. That is
the structural fix for the round-36 defect, where the brief still said `25 of 3` after the full
report had been corrected: two readers of one field, one of them blind.

WHAT IT REFUSES. No instance ids, host paths or tokens in this file: the data-source ids come from
`--config`, the token from `--token-file` or `$NOTION_API_TOKEN`. A missing config is an error,
not a guess — a report that silently reads the wrong database is worse than no report.

THE HONEST FOOTER. Every section reports what it could not read. `--fail-on-gap` turns that
footer into an exit status, so a timer can tell a clean run from a half-blind one. A report that omits a store it
claims to cover is the defect class this repo keeps finding (a mechanism healthy over state that
is not), so the gaps are printed on the face of the output.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request

API_BASE = "https://api.notion.com"
API_VERSION = "2025-09-03"

# The canonical property names this report reads. They are the contract, not a config value: a
# store that renames one is a store this report cannot read, and it says so in the footer.
LOG_TYPE = "Type"
TRAJ_TYPE = "Type"
SYNTH_TYPE = "Type"


# ---------------------------------------------------------------- genome (markdown + frontmatter)

def frontmatter(path: str) -> dict:
    """Parse the `key: value` frontmatter the genome writes. Scalars only, quotes stripped."""
    out: dict[str, str] = {}
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return out
    if not lines or lines[0].strip() != "---":
        return out
    for line in lines[1:]:
        if line.strip() == "---":
            break
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$", line)
        if not m:
            continue
        k, v = m.group(1), m.group(2).strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        out[k] = v
    return out


def genome_entities(root: str, kind: str) -> list[dict]:
    """Every entity of a goal-pipeline kind, frontmatter only. Missing dir → empty, not an error."""
    d = os.path.join(root, kind)
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return []
    out = []
    for n in names:
        if not n.endswith(".md"):
            continue
        fm = frontmatter(os.path.join(d, n))
        fm["_file"] = n
        out.append(fm)
    return out


def genome_section(root: str) -> dict:
    return {
        "telos": [e for e in genome_entities(root, "telos")],
        "axes": genome_entities(root, "axes"),
        "initiatives": genome_entities(root, "initiatives"),
        "vectors": genome_entities(root, "vectors"),
        "drives": genome_entities(root, "drives"),
    }


# ---------------------------------------------------------------- notion (read-only)

class Notion:
    """A paced, read-only Notion client. Only GET and data-source query are implemented."""

    def __init__(self, token: str, timeout: int = 30):
        self._token = token
        self._timeout = timeout

    def _call(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(API_BASE + path, data=data, method=method)
        req.add_header("Authorization", f"Bearer {self._token}")
        req.add_header("Notion-Version", API_VERSION)
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:  # a 404 here is a share/config fact, not a crash
            raise NotionError(e.code, e.read().decode("utf-8", "replace"), path) from None
        except urllib.error.URLError as e:
            raise NotionError(0, str(e.reason), path) from None

    def query(self, data_source: str, page_size: int = 100, max_pages: int = 200) -> list[dict]:
        """Every page of a data source, following the cursor. Bounded so a report cannot hang."""
        out: list[dict] = []
        cursor = None
        for _ in range(max_pages):
            body: dict = {"page_size": page_size}
            if cursor:
                body["start_cursor"] = cursor
            resp = self._call("POST", f"/v1/data_sources/{data_source}/query", body)
            out += resp.get("results", [])
            cursor = resp.get("next_cursor")
            if not cursor:
                break
        return out


class NotionError(RuntimeError):
    def __init__(self, status: int, body: str, path: str):
        super().__init__(f"{status} {path}: {body[:200]}")
        self.status = status


def _sel(page: dict, name: str):
    """A select/status value, or None."""
    v = (page.get("properties") or {}).get(name) or {}
    t = v.get("type")
    if t in ("select", "status"):
        return (v.get(t) or {}).get("name")
    return None


def _rich(page: dict, name: str) -> str:
    v = (page.get("properties") or {}).get(name) or {}
    if v.get("type") != "rich_text":
        return ""
    return "".join(x.get("plain_text", "") for x in v.get("rich_text", []))


def _num(page: dict, name: str):
    v = (page.get("properties") or {}).get(name) or {}
    return v.get("number") if v.get("type") == "number" else None


def _rel(page: dict, name: str) -> list[str]:
    v = (page.get("properties") or {}).get(name) or {}
    if v.get("type") != "relation":
        return []
    return [r["id"] for r in v.get("relation", [])]


def _date(page: dict, name: str) -> str | None:
    v = (page.get("properties") or {}).get(name) or {}
    if v.get("type") != "date":
        return None
    d = v.get("date") or {}
    return d.get("start")


def _has_rel(page: dict, name: str) -> bool:
    """Whether a relation property carries a value.

    `Trajectory.Cycle` is a RELATION. A reader that handles select/status only reports every row as
    having no Cycle — which is how a first pass over the verifier's "4 of 83" failure produced 31
    false positives. The Life-OS skill's rule again: read the property's own type.
    """
    v = (page.get("properties") or {}).get(name) or {}
    return v.get("type") == "relation" and bool(v.get("relation"))


def _multi(page: dict, name: str) -> list[str]:
    """A multi_select's values.

    `Profile.Type` is a MULTI_SELECT (Vision · Identity · Purpose · Value). A select/status reader
    reports every Profile row as untyped -- the same blindness that hid `Dimension`'s formula, one
    property type further along.
    """
    v = (page.get("properties") or {}).get(name) or {}
    if v.get("type") != "multi_select":
        return []
    return [x.get("name") for x in v.get("multi_select", []) if x.get("name")]


def _date_end(page: dict, name: str) -> str | None:
    """A date property's END.

    `_date` returns the start, which is right for a Due date and wrong for a WINDOW: the first
    draft compared a quarter's end against its own start and so never matched a quarter at all.
    """
    v = (page.get("properties") or {}).get(name) or {}
    if v.get("type") != "date":
        return None
    return (v.get("date") or {}).get("end")


def _formula(page: dict, name: str):
    """A formula's computed value.

    MEASURED 2026-11-25: `Logbook.Dimension` is a **formula over `Type`**, not a column. A reader
    that handles only select/status/rich_text/number/relation reports it as absent — which is how
    the first survey concluded the Logbook had no canonical dimension. It has one; the reader was
    blind. The Life-OS skill's own rule: measure a store through the reader that consumes it, never
    with a pattern you wrote yourself.
    """
    v = (page.get("properties") or {}).get(name) or {}
    if v.get("type") != "formula":
        return None
    f = v.get("formula") or {}
    return f.get("string") if f.get("type") == "string" else f.get("number")


def _title(page: dict) -> str:
    v = (page.get("properties") or {}).get("Name") or {}
    if v.get("type") == "title":
        return "".join(x.get("plain_text", "") for x in v.get("title", []))
    return ""


def _canonical_dimension(page: dict) -> str:
    """The `dimension=` line the lens reads, or "" when the row is not a filed reading.

    The lens picks the line that STARTS with `dimension=` out of the Summary
    (`src/lens.py:reading_evidence`), so that is the contract — a second parser here would be a
    second contract to drift.
    """
    for line in _rich(page, "Summary").split("\n"):
        if line.startswith("dimension="):
            return line.split(";", 1)[0].split("=", 1)[1].strip()
    return ""


def _direction(page: dict) -> str:
    """The operator's direction, read from the property. Unset is `un-attested`, never neutral."""
    v = (page.get("properties") or {}).get("Direction") or {}
    return (v.get("select") or {}).get("name") if v.get("type") == "select" else ""


# ---------------------------------------------------------------- the report

def _week_bounds(date: dt.date) -> tuple[dt.date, dt.date]:
    """Monday 00:00 to Sunday 23:59 of the week containing `date`."""
    start = date - dt.timedelta(days=date.weekday())
    return start, start + dt.timedelta(days=6)


def collect(cfg: dict, notion: Notion, genome_root: str, date: dt.date) -> dict:
    """Read every store once. A store that fails is recorded as a gap, never as an empty section."""
    start, end = _week_bounds(date)
    gaps: list[str] = []
    ds = cfg.get("data_sources") or {}

    def read(key: str) -> list[dict]:
        ident = ds.get(key)
        if not ident:
            gaps.append(f"{key}: no data source in the config")
            return []
        try:
            return notion.query(ident)
        except NotionError as e:
            gaps.append(f"{key}: {e}")
            return []

    logbook = read("logbook")
    traj = read("trajectory")
    synth = read("synthesis")
    cadence = read("cadence")
    atlas = read("atlas")
    skills = read("skills")
    profile = read("profile")
    areas = read("areas")

    in_week = lambda p: (lambda s: bool(s) and start.isoformat() <= s[:10] <= end.isoformat())(_date(p, "Date"))
    log_week = [p for p in logbook if in_week(p)]

    by_type: dict[str, int] = {}
    for p in traj:
        by_type[_sel(p, TRAJ_TYPE) or "(untyped)"] = by_type.get(_sel(p, TRAJ_TYPE) or "(untyped)", 0) + 1

    active = [p for p in traj if _sel(p, "Status") in ("Active", "Inbox")]

    # WAVE 4 — the asset and synthesis bridges. The three asset stores were measured full and
    # unread (Atlas 79 · Areas 13 · Skills 23, no consumer anywhere), and 377 synthesis notes with
    # 0 driving a goal. A report names them; it does not move them.
    due = []
    for p in atlas:
        d = _date(p, "Reconnect By")
        if d and d[:10] <= end.isoformat():
            due.append({"name": _title(p), "reconnect_by": d[:10],
                        "value": _sel(p, "Strategic Value"), "touch": _sel(p, "Touch Every")})
    due.sort(key=lambda r: (r["reconnect_by"], r["name"]))
    mine = sorted(
        ({"name": _title(p), "type": _sel(p, "Type")} for p in skills if _sel(p, "Owner") == "Me"),
        key=lambda r: r["name"],
    )
    applied = sorted(_title(p) for p in synth if _sel(p, "Status") == "Applied")

    # THE COMMITMENT INVARIANT. `Active means committed`: an Active row carries a Cycle (a week for
    # a Task/Content, a quarter for a Project/Campaign, a year or quarter for a Goal). A row that
    # names no period gets NO Cycle and is listed for the Chair rather than guessed at — the skill's
    # own rule, and the reason this is a list and not an edit.
    # THE WEEKLY REVIEW'S STEP 1, DERIVED FROM ROWS. The Home page's Inbox / Due this week /
    # Reconnect Today / Review due are VIEW filters, and a view filter is opaque to the API: querying
    # the view's data source returns the whole store (measured: 1,080 for "Inbox", 79 for "Reconnect
    # Today"). So the queues are recomputed here from the rows themselves — the only honest way to
    # count them — and the report says so rather than implying it read the view.
    # THE JOIN, MEASURED. `genome.initiative.lifeos_key == Trajectory.Key` is the one relation
    # between the two systems (the boundary record §5: the joins are keys, not writes). Measured
    # 2026-11-25: five of six initiatives resolve; IN-005 has no key, correctly — it is the impact
    # leg and Q2 (the root's name) is the operator's. A key that resolves to nothing is the failure
    # this section exists to make visible.
    traj_by_key = {}
    for p in traj:
        k = _rich(p, "Key")
        if k:
            traj_by_key.setdefault(k, p)
    join = []
    for e in genome_section(genome_root)["initiatives"]:
        if e.get("state") in ("retired",):
            continue
        k = e.get("lifeos_key", "")
        row = traj_by_key.get(k)
        join.append({"id": e.get("id"), "title": e.get("title"), "key": k,
                     "resolves": bool(row),
                     "status": _sel(row, "Status") if row else None})

    inbox = sorted(({"name": _title(p), "type": _sel(p, TRAJ_TYPE)} for p in traj
                    if _sel(p, "Status") == "Inbox"), key=lambda r: r["name"])
    due_week = sorted(({"name": _title(p), "due": _date(p, "Due")} for p in traj
                       if (_date(p, "Due") or "")[:10] and start.isoformat() <= _date(p, "Due")[:10] <= end.isoformat()),
                      key=lambda r: r["due"])
    reconnect = [d for d in due]   # Atlas rows whose Reconnect By has arrived
    # AN HONEST ZERO. MEASURED 2026-11-25: of 64 Atlas people, ZERO carry `Strategic Value`,
    # `Touch Every`, `Reconnect By` or `Relation` -- only Summary and Access are set. So "due for
    # reconnect: 0" is not "nobody is due", it is "nothing is scheduled", and a reader who takes the
    # first reading concludes the asset layer is healthy. The coverage is printed beside the count.
    people = [p for p in atlas if _sel(p, "Type") == "Person"]
    scheduled = [p for p in people if _date(p, "Reconnect By")]
    valued = [p for p in people if _sel(p, "Strategic Value")]
    review_due = sorted(({"name": _title(p), "dates": _date(p, "Dates")} for p in cadence
                         if not (p.get("properties", {}).get("Review Done") or {}).get("checkbox")
                         and (_date(p, "Dates") or "")[:10] and _date(p, "Dates")[:10] <= end.isoformat()),
                        key=lambda r: r["dates"])

    # THE LEGAL-PARENT MATRIX. The Agent Spec carries it per Type option's own description, and it
    # says a row with no Parent is NOT an orphan when it has an Anchor — because Parent is
    # containment and Anchor is purpose, and a row may have either, both or neither. So the two
    # cases are counted apart: a *wrong* parent type is a defect; a *missing* parent is only a defect
    # for `Content`, whose matrix entry is "a Campaign" and nothing else.
    _LEGAL = {"Goal": {None, "Goal"}, "Project": {None, "Goal"}, "Campaign": {None, "Goal"},
              "Task": {None, "Project", "Campaign"}, "Content": {"Campaign"}}
    _by_id = {p["id"]: p for p in traj if p.get("id")}   # a page with no id cannot be a parent
    ladder_wrong: list[tuple] = []
    unparented_content: list[str] = []
    for p in traj:
        if _sel(p, "Status") in ("Dropped", "Done"):
            continue
        t = _sel(p, TRAJ_TYPE)
        if t not in _LEGAL:
            continue
        ps = _rel(p, "Parent")
        if not ps:
            # `Content` is the one type the matrix does not allow to stand alone.
            if t == "Content":
                unparented_content.append(_title(p))
            continue
        if ps[0] not in _by_id:
            continue   # outside the fetched set: unresolvable here, not wrong
        pt = _sel(_by_id[ps[0]], TRAJ_TYPE)
        if pt not in _LEGAL[t]:
            ladder_wrong.append((t, pt, _title(p)))

    # THE REVIEW'S STEP 3 -- CHECK DIRECTION. The template says: open this quarter's goals (Cadence
    # quarter, Focus relation) and update Current and Progress. MEASURED 2026-11-25: the current
    # quarter (Q4 2026) carries ZERO Focus goals, which is why no Goal in the store has a `Current`
    # -- the mechanism that asks for one has nothing to ask about. The Agent Spec forbids an agent
    # writing a `Current` on someone else's goal, so this reports the emptiness and never invents.
    today = end
    quarter = None
    for p in cadence:
        if _sel(p, "Type") != "Quarter":
            continue
        d, d_end = _date(p, "Dates"), _date_end(p, "Dates")
        if d and d_end and d[:10] <= today.isoformat() <= d_end[:10]:
            quarter = p   # the week's end falls inside this quarter's window
            break
    # THE REAL LINK IS `Planned Work`, NOT `Focus`. MEASURED 2026-11-25: `Cadence` has NO `Focus`
    # property at all -- its relations are Parent, Children and Planned Work (-> Trajectory). The
    # Agent Spec names a "Focus" relation that does not exist on this schema, so reading it returned
    # [] and the thesis called the whole chain empty. Q4 2026 in fact carries **25** Planned Work
    # rows. A spec sentence is a hypothesis; the property list is the evidence.
    focus_ids = _rel(quarter, "Planned Work") if quarter else []
    focus = sorted(({"name": _title(_by_id[i]), "current": _num(_by_id[i], "Current"),
                     "target": _num(_by_id[i], "Target"),
                     "measured": _date(_by_id[i], "Measured On")}
                    for i in focus_ids if i in _by_id), key=lambda r: r["name"])
    # THE CANDIDATES. The one act that unblocks the whole downstream chain -- Focus -> Current ->
    # Measured On -> axis reading -> A5 -> stage goal -- is the operator picking this quarter's
    # Focus. A report that only says "0 in Focus" makes them go and find the list; naming the
    # Active Goals here makes it a pick. The Agent Spec's rule is untouched: an agent never writes
    # a `Current`, and this writes nothing at all.
    candidates = sorted(({"name": _title(p), "area": _title(_by_id[_rel(p, "Area")[0]])
                          if _rel(p, "Area") and _rel(p, "Area")[0] in _by_id else "",
                          "current": _num(p, "Current"), "target": _num(p, "Target")}
                         for p in traj
                         if _sel(p, TRAJ_TYPE) == "Goal" and _sel(p, "Status") == "Active"),
                        key=lambda r: r["name"])
    # MEASURABLE vs MEASURED. "0 of 53 Goals carry a Current" is one number; the actionable split
    # is which Goals have a Target and no Current -- those are ready for the weekly review to
    # measure, and the rest are not measurable at all. MEASURED 2026-11-25: 15 Target-only, 38 with
    # neither. A report that prints only the 0 tells the operator nothing to do.
    goals_with_current = sum(1 for p in traj if _sel(p, TRAJ_TYPE) == "Goal"
                             and _num(p, "Current") is not None)
    ready_to_measure = sorted(({"name": _title(p), "target": _num(p, "Target"),
                                "unit": _rich(p, "Unit")} for p in traj
                               if _sel(p, TRAJ_TYPE) == "Goal"
                               and _num(p, "Current") is None
                               and _num(p, "Target") is not None), key=lambda r: r["name"])
    unmeasurable = sum(1 for p in traj if _sel(p, TRAJ_TYPE) == "Goal"
                       and _num(p, "Current") is None and _num(p, "Target") is None)

    # THE SPINE'S TOP. The Agent Spec: "the row's Anchor points at a Goal, and that Goal's Serves
    # points at the Profile Value" -- reading "why" is one read. MEASURED 2026-11-25: 19 of 22
    # Profile rows are Values and ALL NINETEEN are Archived; 32 of 53 Goals carry `Serves`, and 27 of
    # those point at an ARCHIVED Value. And 0 of 377 Synthesis rows carry `Condenses Into`, so the
    # notes cannot reach the values they inform. The top of the spine is empty, which is why "why"
    # has no live answer -- and it is a data state, not a code defect.
    prof_by_id = {p["id"]: p for p in profile}
    values = [p for p in profile if "Value" in _multi(p, "Type")]
    values_live = [p for p in values if _sel(p, "Status") != "Archived"]
    serves_archived = serves_live = 0
    for p in traj:
        if _sel(p, TRAJ_TYPE) != "Goal":
            continue
        for t in _rel(p, "Serves"):
            tgt = prof_by_id.get(t)
            if not tgt:
                continue
            if _sel(tgt, "Status") == "Archived":
                serves_archived += 1
            else:
                serves_live += 1
    # WHICH VALUES ARE LOAD-BEARING. "19 Values are archived" is a count; the actionable fact is
    # that 42 of 47 Goals serve one of them, so archiving was not a tidy-up -- it cut the spine at
    # the top while everything below still points there. Named, with the goal count, so the
    # operator unarchives by demand rather than by alphabet.
    demand: dict[str, int] = {}
    for p in traj:
        if _sel(p, TRAJ_TYPE) != "Goal":
            continue
        for t in _rel(p, "Serves"):
            tgt = prof_by_id.get(t)
            if tgt:
                demand[_title(tgt)] = demand.get(_title(tgt), 0) + 1
    spine = {"profile_rows": len(profile),
             "value_demand": sorted(demand.items(), key=lambda kv: -kv[1]),
             "by_type": _counts(t for p in profile for t in (_multi(p, "Type") or ["(untyped)"])),
             "values": len(values), "values_live": len(values_live),
             "serves_archived": serves_archived, "serves_live": serves_live,
             "condenses": sum(1 for p in synth if _rel(p, "Condenses Into"))}

    # THE "WHERE" COORDINATE. The Agent Spec: every live row resolves to an Anchor -- the topmost
    # Goal in its tree, OR the CHARTER of its Area, OR it is not shaped yet and waits in the Inbox.
    # "An Area with no Charter leaves its standalone work unanchored, so every Area carries one."
    # MEASURED 2026-11-25: 13 Areas (5 Domain, 8 Venture) and ALL THIRTEEN are `Draft` with an EMPTY
    # Charter -- so anchor resolution fails at step 2 for every standalone row, which is the fourth
    # empty mechanism this thesis has found and the reason 140 rows wait unanchored.
    areas_live = [p for p in areas if _sel(p, "Status") == "Active"]
    # Charter is a RELATION to a Trajectory Goal, not rich text (measured round 30), so reading it
    # with a rich_text reader returns "" for every row -- 0 for the wrong reason, the same blindness
    # that hid `Dimension`'s formula and `Profile.Type`'s multi_select. The right answer and the blind
    # one look identical on screen, which is why the guard names the property type.
    areas_chartered = [p for p in areas if _rel(p, "Charter")]

    uncommitted = sorted(
        ({"name": _title(p), "type": _sel(p, TRAJ_TYPE)} for p in traj
         if _sel(p, "Status") == "Active" and not _has_rel(p, "Cycle")),
        key=lambda r: r["name"],
    )

    # WAVE 3 (repo half) — the filed readings the lens actually reads. The lens does NOT read the
    # raw Logbook: it reads one filed Synthesis row per dimension per week, keyed `syn-`, carrying
    # a `dimension=` line and the operator's `Direction`. Measured 2026-11-25: 376 rows whose Key
    # starts `syn-`, of which 365 are ordinary notes whose TITLE begins "syn…" — a prefix
    # collision that makes any count by prefix wrong by 30x — and 0 of the genuine ones carry a
    # Direction, so every reading is `un-attested` and the lens can never report a stage.
    filed, collisions, attested = [], 0, 0
    by_dim: dict[str, int] = {}
    by_week: dict[str, int] = {}
    for p in synth:
        key = _rich(p, "Key")
        dim = _canonical_dimension(p)
        if not dim:
            if key.startswith("syn-"):
                collisions += 1
            continue
        filed.append(p)
        by_dim[dim] = by_dim.get(dim, 0) + 1
        m = re.match(r"syn-(\d{4}-W\d+)", key)
        if m:
            by_week[m.group(1)] = by_week.get(m.group(1), 0) + 1
        if _direction(p):
            attested += 1

    return {
        "week": {"start": start.isoformat(), "end": end.isoformat(), "date": date.isoformat()},
        "genome": genome_section(genome_root),
        "logbook": {
            "total": len(logbook),
            "in_week": len(log_week),
            "by_type": _counts(_sel(p, LOG_TYPE) for p in log_week),
            # The dimension is a FORMULA over Type (mind/spirit/body/resources/social/systems), so
            # the report reads the computed value rather than re-deriving it from the type.
            "by_dimension": _counts(_formula(p, "Dimension") for p in logbook),
            "numeric_in_week": sum(1 for p in log_week if isinstance(_num(p, "Value"), (int, float))),
        },
        "trajectory": {
            "total": len(traj),
            "by_type": dict(sorted(by_type.items(), key=lambda kv: -kv[1])),
            "active": len(active),
            "active_by_type": _counts(_sel(p, TRAJ_TYPE) for p in active),
            "goals_without_axis": sum(1 for p in traj if _sel(p, TRAJ_TYPE) == "Goal" and not _rel(p, "Axis")),
            "with_stage": sum(1 for p in traj if _num(p, "Current Stage") is not None),
            "active_without_cycle": uncommitted,
            "join": join,
            "direction": {"quarter": _title(quarter) if quarter else None,
                          "focus": focus, "link": "Planned Work", "goals_with_current": goals_with_current,
                          "candidates": candidates, "ready": ready_to_measure,
                          "unmeasurable": unmeasurable},
            "ladder_wrong": ladder_wrong,
            "unparented_content": sorted(unparented_content),
            "inbox": inbox,
            "due_this_week": due_week,
        },
        "synthesis": {
            "total": len(synth),
            "weekly_readings": sum(1 for p in synth if _sel(p, SYNTH_TYPE) == "Weekly reading"),
            "drawn_from": sum(1 for p in synth if _rel(p, "Drawn From")),
            "drives": sum(1 for p in synth if _rel(p, "Drives")),
            "applied": applied,
            "filed": len(filed),
            "filed_by_dimension": dict(sorted(by_dim.items())),
            "filed_by_week": dict(sorted(by_week.items())),
            # NAMED, not just counted: `lifeos_act attest <key> <direction>` needs a key to point at,
            # and a count gives the operator nothing to type. This is the same fix as the Focus
            # candidates -- a choice is unblocked by a typed list, not by more downstream building.
            "filed_named": sorted(({"key": _rich(p, "Key"), "dimension": _canonical_dimension(p),
                                    "direction": _direction(p)} for p in filed),
                                  key=lambda r: r["key"]),
            "attested": attested,
            "prefix_collisions": collisions,
        },
        "cadence": {
            "total": len(cadence),
            "week_rows": sum(1 for p in cadence if _sel(p, "Type") == "Week"),
            "planned_work": sum(1 for p in cadence if _rel(p, "Planned Work")),
        },
        "assets": {
            "people": sum(1 for p in atlas if _sel(p, "Type") == "Person"),
            "communities": sum(1 for p in atlas if _sel(p, "Type") == "Community"),
            "due_people": len(due),
            "due": due,
            "skills_mine": len(mine),
            "skills": mine,
            "reconnect": reconnect,
            "people": len(people), "scheduled": len(scheduled), "valued": len(valued),
            "review_due": review_due,
        },
        "spine": spine,
        "areas": {"total": len(areas), "live": len(areas_live),
                  "chartered": len(areas_chartered),
                  "by_type": _counts(_sel(p, "Type") for p in areas),
                  "draft": sum(1 for p in areas if _sel(p, "Status") == "Draft")},
        "gaps": gaps,
    }


def _counts(values) -> dict:
    out: dict[str, int] = {}
    for v in values:
        k = v or "(none)"
        out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def _table(rows: list[tuple[str, object]], empty: str = "—") -> str:
    if not rows:
        return empty
    return "\n".join(f"  {k:<28} {v}" for k, v in rows)


def render(r: dict, fmt: str = "text", brief: bool = False) -> str:
    if fmt == "json":
        return json.dumps(r, indent=2, sort_keys=True)
    if brief:
        return _brief(r)

    g = r["genome"]
    telos = ", ".join(f"{e.get('id')} [{e.get('state')}]" for e in g["telos"]) or "none"
    axes = ", ".join(f"{e.get('name') or e.get('id')} [{e.get('state')}]" for e in g["axes"]) or "none"
    ini = [e for e in g["initiatives"] if e.get("state") not in ("retired",)]
    vec = g["vectors"]
    stage_goals = [e for e in ini if e.get("axis") and e.get("next_rung")]

    out = [
        f"# Life-OS weekly report — {r['week']['start']} to {r['week']['end']}",
        "",
        "## Genome (the pipeline's own direction)",
        f"  telos      {telos}",
        f"  axes       {axes}",
        f"  initiatives  {len(ini)} live · {sum(1 for e in ini if e.get('state') == 'committed')} committed · "
        f"{sum(1 for e in ini if e.get('state') == 'chartered')} chartered",
        f"  stage-goals  {len(stage_goals)} with an axis and a next rung",
        f"  vectors    " + (", ".join(f"{e.get('title')} {e.get('standing') or 'unknown'}" for e in vec) or "none"),
        "",
        "## Capture (Logbook)",
        f"  rows total   {r['logbook']['total']}",
        f"  this week    {r['logbook']['in_week']}  ({r['logbook']['numeric_in_week']} with a numeric Value)",
        f"  by type      " + (", ".join(f"{k} {v}" for k, v in r["logbook"]["by_type"].items()) or "—"),
        f"  by dimension " + (", ".join(f"{k} {v}" for k, v in r["logbook"]["by_dimension"].items()) or "—"),
        "",
        "## Work (Trajectory)",
        f"  rows total   {r['trajectory']['total']}",
        f"  active/inbox {r['trajectory']['active']}",
        f"  by type      " + ", ".join(f"{k} {v}" for k, v in r["trajectory"]["by_type"].items()),
        f"  goals with no Axis        {r['trajectory']['goals_without_axis']}",
        f"  rows with a Current Stage {r['trajectory']['with_stage']}",
        ("  active with no Cycle  " + " · ".join(f"{u['name']} ({u['type']})"
         for u in r["trajectory"]["active_without_cycle"][:6])
         + (f" … +{len(r['trajectory']['active_without_cycle']) - 6}"
            if len(r["trajectory"]["active_without_cycle"]) > 6 else "")
         + "  ← listed for the Chair: Active means committed, and a goal naming no period gets no Cycle"
         if r["trajectory"]["active_without_cycle"] else "  active with no Cycle  —"),
        "",
        "## Synthesis",
        f"  notes total  {r['synthesis']['total']} · weekly readings {r['synthesis']['weekly_readings']}",
        f"  drawn from a source {r['synthesis']['drawn_from']} · driving a goal {r['synthesis']['drives']}",
        (f"  applied       " + " · ".join(r["synthesis"]["applied"][:5])
         + (f" … +{len(r['synthesis']['applied']) - 5}" if len(r["synthesis"]["applied"]) > 5 else "")
         if r["synthesis"]["applied"] else "  applied       —"),
        "",
        "## Filed readings (what the lens can actually read)",
        f"  filed        {r['synthesis']['filed']} · by dimension "
        + (", ".join(f"{k} {v}" for k, v in r["synthesis"]["filed_by_dimension"].items()) or "—"),
        f"  by week      " + (", ".join(f"{k} {v}" for k, v in r["synthesis"]["filed_by_week"].items()) or "—"),
        f"  attested     {r['synthesis']['attested']} of {r['synthesis']['filed']} carry the operator's Direction"
        + ("  ← every reading is un-attested" if r["synthesis"]["filed"] and not r["synthesis"]["attested"] else ""),
        f"  collisions   {r['synthesis']['prefix_collisions']} rows whose Key starts `syn-` but are not "
        "filed readings (a title prefix, not a contract)",
        *(["  keys         " + " · ".join(
            f"{x['key']}" + ("" if x["direction"] else " (un-attested)")
            for x in r["synthesis"]["filed_named"][:6])]
          if r["synthesis"]["filed_named"] else []),
        "",
        "## Cadence",
        f"  week rows    {r['cadence']['week_rows']} of {r['cadence']['total']} · with planned work {r['cadence']['planned_work']}",
        "",
        "## The join (genome initiative → Life-OS Trajectory, by Key)",
        *["  " + (f"{j['id']} {j['key'] or '(no key)':46} "
                  + (f"→ {j['status']}" if j["resolves"] else "→ NO ROW")
                  + ("" if j["key"] else "  ← no Life-OS row yet"))
          for j in r["trajectory"]["join"]],
        "",
        "## The ladder (the Spec's legal-parent matrix)",
        f"  rows under an illegal parent type  {len(r['trajectory']['ladder_wrong'])}",
        f"  Content with no Campaign parent    {len(r['trajectory']['unparented_content'])}"
        + ("  ← " + " · ".join(r["trajectory"]["unparented_content"][:4])
           if r["trajectory"]["unparented_content"] else ""),
        "  (a row with no Parent is not an orphan when it has an Anchor — Parent is containment,",
        "   Anchor is purpose — so only a WRONG parent type is counted as a defect)",
        "",
        "## Areas (the where, and whether it is anchored)",
        f"  areas {r['areas']['total']} · by type "
        + (", ".join(f"{k} {v}" for k, v in r["areas"]["by_type"].items()) or "—")
        + f" · live {r['areas']['live']} · draft {r['areas']['draft']}",
        f"  with a Charter {r['areas']['chartered']} of {r['areas']['total']}"
        + ("  ← none, so standalone work cannot resolve an Anchor" if r["areas"]["total"]
           and not r["areas"]["chartered"] else ""),
        "",
        "## The spine (why anything is done at all)",
        f"  Profile rows {r['spine']['profile_rows']} · by type "
        + (", ".join(f"{k} {v}" for k, v in r["spine"]["by_type"].items()) or "—"),
        f"  Values {r['spine']['values']} · live {r['spine']['values_live']} · archived "
        f"{r['spine']['values'] - r['spine']['values_live']}",
        f"  Goal Serves → archived Value {r['spine']['serves_archived']} · live {r['spine']['serves_live']}",
        f"  notes condensing into a Value {r['spine']['condenses']} of {r['synthesis']['total']}",
        ("  demanded    " + " · ".join(f"{n}×{v}" for v, n in r["spine"]["value_demand"][:6])
         + f"  ← {sum(n for _, n in r['spine']['value_demand'])} Goals point at a Value"
         if r["spine"]["value_demand"] else ""),
        "",
        "## Direction (the weekly review's step 3)",
        f"  this quarter {r['trajectory']['direction']['quarter'] or '(none found)'}",
        f"  goals in Focus {len(r['trajectory']['direction']['focus'])}"
        + ("" if r["trajectory"]["direction"]["focus"]
           else "  ← nothing is focused this quarter, which is why no Goal carries a Current"),
        *(["  " + " · ".join(f"{f['name'][:34]} {f['current']}/{f['target']}"
                             for f in r["trajectory"]["direction"]["focus"][:4])]
          if r["trajectory"]["direction"]["focus"] else []),
        f"  goals with a Current  {r['trajectory']['direction']['goals_with_current']} of 53"
        + (f"  ← {len(r['trajectory']['direction']['ready'])} have a Target and no Current"
           f" (ready to measure), {r['trajectory']['direction']['unmeasurable']} have neither"
           if r["trajectory"]["direction"]["ready"] else ""),
        *(["  ready       " + " · ".join(
            f"{x['name'][:30]}→{x['target']}" for x in r["trajectory"]["direction"]["ready"][:4])]
          if r["trajectory"]["direction"]["ready"] else []),
        ("  candidates    " + " · ".join(f"{c['name'][:30]}" for c in r["trajectory"]["direction"]["candidates"][:5])
         + (f" … +{len(r['trajectory']['direction']['candidates']) - 5}"
            if len(r["trajectory"]["direction"]["candidates"]) > 5 else "")
         + "  ← Active Goals: pick up to three for Focus") if r["trajectory"]["direction"]["candidates"] else "",
        "",
        "## Queues (the weekly review's step 1, derived from rows)",
        f"  inbox          {len(r['trajectory']['inbox'])}"
        + ("  ← " + " · ".join(x["name"][:34] for x in r["trajectory"]["inbox"][:4])
           if r["trajectory"]["inbox"] else ""),
        f"  due this week  {len(r['trajectory']['due_this_week'])}"
        + ("  ← " + " · ".join(x["name"][:30] for x in r["trajectory"]["due_this_week"][:4])
           if r["trajectory"]["due_this_week"] else ""),
        f"  reconnect      {len(r['assets']['reconnect'])} of {r['assets']['scheduled']} scheduled"
        f" ({r['assets']['people']} people, {r['assets']['valued']} with a Strategic Value)"
        + ("  ← " + " · ".join(x["name"][:30] for x in r["assets"]["reconnect"][:4])
           if r["assets"]["reconnect"] else ""),
        f"  review due     {len(r['assets']['review_due'])}"
        + ("  ← " + " · ".join(x["name"][:30] for x in r["assets"]["review_due"][:4])
           if r["assets"]["review_due"] else ""),
        "  (the Home page's views are filters, and a filter is opaque to the API — these are",
        "   counted from the rows, which is the only honest way to count them)",
        "",
        "## Assets",
        f"  people {r['assets']['people']} · communities {r['assets']['communities']} · due for reconnect {r['assets']['due_people']}",
        f"  skills owned by me {r['assets']['skills_mine']}",
        ("  due          " + " · ".join(f"{d['name']} ({d['reconnect_by'][:10]})"
                                        for d in r["assets"]["due"][:5])
         + (f" … +{len(r['assets']['due']) - 5}" if len(r["assets"]["due"]) > 5 else "")
         if r["assets"]["due"] else "  due          —"),
        ("  skills       " + " · ".join(f"{s['name']} ({s['type']})" for s in r["assets"]["skills"][:6])
         + (f" … +{len(r['assets']['skills']) - 6}" if len(r["assets"]["skills"]) > 6 else "")
         if r["assets"]["skills"] else "  skills       —"),
    ]
    if r["gaps"]:
        out += ["", "## Not read (the honest footer)"] + [f"  ! {g}" for g in r["gaps"]]
    return "\n".join(out)


def _brief(r: dict) -> str:
    """The actionable core: what is empty, what to pick, what is waiting.

    The full report is the record; this is the ritual. It keeps the honest footer ALWAYS -- a brief
    that hides a store it could not read is the one failure the footer exists to prevent.
    """
    d, sp = r["trajectory"]["direction"], r["spine"]
    out = [f"# Life-OS — week of {r['week']['start']}", ""]
    out.append("## Needs the operator")
    # "25 of 3" is nonsense: the quarter already carries 25 Planned Work rows, so the question is no
    # longer "pick some" but "which of these get measured" -- and the measurement is the review's.
    out.append(f"  Planned Work this quarter  {len(d['focus'])}"
               + (f"  ← {len(d['ready'])} have a Target and no Current, ready to measure"
                  if d["ready"] else ""))
    if not d["focus"]:
        out.append("  (nothing planned this quarter -- pick from the candidates below)")
    out.append(f"  Direction on readings {r['synthesis']['attested']} of {r['synthesis']['filed']}"
               + ("  ← every reading is un-attested" if r["synthesis"]["filed"]
                  and not r["synthesis"]["attested"] else ""))
    out.append(f"  Values live          {sp['values_live']} of {sp['values']}"
               + ("  ← the spine's top is archived" if sp["values"] and not sp["values_live"] else ""))
    ar = r["areas"]
    out.append(f"  Areas with a Charter {ar['chartered']} of {ar['total']}"
               + ("  ← none, so standalone work cannot resolve an Anchor" if ar["total"]
                  and not ar["chartered"] else ""))
    if d["candidates"]:
        out += ["", "## Candidates (Active Goals)"]
        out += [f"  {c['name']}" + (f"  [{c['current']}/{c['target']}]"
                                    if c["current"] is not None and c["target"] is not None else "")
                for c in d["candidates"]]
    q = r["trajectory"]
    out += ["", "## Waiting",
            f"  inbox {len(q['inbox'])} · due this week {len(q['due_this_week'])}"
            f" · reconnect {len(r['assets']['reconnect'])} · review due {len(r['assets']['review_due'])}",
            f"  active with no Cycle {len(q['active_without_cycle'])}"
            + ("  ← " + ", ".join(u["name"][:30] for u in q["active_without_cycle"][:4])
               if q["active_without_cycle"] else ""),
            f"  Content with no Campaign {len(q['unparented_content'])}"]
    if r["gaps"]:
        out += ["", "## Not read (the honest footer)"] + [f"  ! {g}" for g in r["gaps"]]
    return "\n".join(out)


def load_config(path: str | None) -> dict:
    if not path:
        raise SystemExit("lifeos_report: --config is required (the data-source ids are instance state, "
                         "not a default)")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def token_from(path: str | None) -> str:
    if path:
        with open(path, encoding="utf-8") as fh:
            return fh.read().strip()
    tok = os.environ.get("NOTION_API_TOKEN", "").strip()
    if not tok:
        raise SystemExit("lifeos_report: no token — pass --token-file or set NOTION_API_TOKEN")
    return tok


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lifeos_report", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("week", help="render the week's report from every store")
    w.add_argument("--date", help="any date inside the week (default: today)")
    w.add_argument("--config", help="JSON with the Notion data-source ids")
    w.add_argument("--genome", default="goal-pipeline", help="the goal-pipeline root (default: ./goal-pipeline)")
    w.add_argument("--token-file", help="file holding the Notion token (never inline)")
    w.add_argument("--json", action="store_true", help="emit JSON instead of text")
    w.add_argument("--brief", action="store_true",
                   help="only what needs the operator, the candidates and the waiting queues")
    w.add_argument("--fail-on-gap", action="store_true",
                   help="exit 1 when a store could not be read (for a scheduled run)")
    a = p.parse_args(argv)

    date = dt.date.fromisoformat(a.date) if a.date else dt.date.today()
    cfg = load_config(a.config)
    r = collect(cfg, Notion(token_from(a.token_file)), a.genome, date)
    print(render(r, "json" if a.json else "text", brief=a.brief))
    # A scheduled report that exits 0 with half its stores unread teaches the reader to ignore it.
    # The gaps are already printed; this makes them a status a timer can see.
    if a.fail_on_gap and r["gaps"]:
        print(f"lifeos_report: {len(r['gaps'])} store(s) unread -- see the footer", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())