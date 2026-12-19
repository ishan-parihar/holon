"""The bylaws layer (U1–U3): units and their services, declared not registered.

A **unit** is a thing with an identity the organization works through — a service its
departments consume or pool (a foundation in the legacy organism's terms), or a department's
own declared bylaws. One manifest per unit, `$HOLON_HOME/bylaws/units/<slug>.toml`:

    charter  = "what this unit is for"
    category = "service"          # "surface" = a harness-level capability (browser, channels)
    tier     = "foundation"       # free-form documentation today
    roots    = ["~/data/vault"]   # read scope granted to departments that pool this unit
    owner    = "platform-ops"     # the department that keeps a surface true (C4)
    pool_of  = ["career"]         # departments that pool it (charter+services render in their
                                  # briefs; roots join their reach; writes go through msg request);
                                  # ["*"] = every brief, org-wide
    consumed = ["vault:kosmos"]   # services this unit's work calls (bind.service checks them)

    [[services]]
    id      = "kosmos"
    command = "kosmos --query"    # the executable entry point, verbatim
    accepts = "a research query"
    returns = "sources and notes"
    effect  = "read"              # read | write: a write route is offered to act stages only
    note    = "beats ad-hoc web search"   # when to prefer this route (rendered in briefs)
    args    = "--query <text>"    # the call shape, for a runtime's tool index
    output  = "text"              # toon | json | text
    health  = "kosmos --version"  # a command probing this route's liveness ([smoke])

`holon bylaws sync` (chair) regenerates the database rows from the manifests and is the only
writer; `holon lint` (bind.service, bind.pool) checks references; `holon bylaws emit` derives
`bylaws/registry.md`. Nothing here flows back into the files: the manifests are the source.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.core.db import now, write_txn
from holon.core.vocab import CHAIR


def _mtime(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def load(home) -> tuple[dict[str, dict], list[str]]:
    """Every parseable manifest, and the findings for those that are not. Findings are plain
    strings: lint reports them, sync refuses to touch the database while any exist."""
    units: dict[str, dict] = {}
    problems: list[str] = []
    d = home.bylaws_units_dir
    if d.is_dir():
        for f in sorted(d.glob("*.toml")):
            try:
                m = tomllib.loads(f.read_text())
            except (tomllib.TOMLDecodeError, OSError) as e:
                problems.append(f"{f.name}: {e}")
                continue
            slug = f.stem
            services = m.get("services") or []
            if not isinstance(m.get("charter", ""), str) or not services:
                problems.append(f"{f.name}: needs a charter and at least one [[services]] entry")
                continue
            for s in services:
                if not s.get("id") or not s.get("command"):
                    problems.append(f"{f.name}: a service needs an id and a command (its entry point)")
            # `scope` names which of the two kinds of capability this is: `org` (a shared
            # capability any entitled run may use) or `dept` (a department's own automation, pooled
            # by exactly one). It defaults to `org`, which is what every unit was before the column
            # existed -- so the default is not a guess, it is the history.
            scope = m.get("scope") or "org"
            if scope not in ("org", "dept"):
                problems.append(f"{f.name}: scope must be 'org' or 'dept' (got {scope!r})")
                continue
            units[slug] = {"charter": m.get("charter", ""), "category": m.get("category", ""),
                           "tier": m.get("tier", ""), "roots": m.get("roots") or [],
                           "owner": m.get("owner", ""), "scope": scope,
                           # a capability whose store is not beside its brick SAYS SO, and the
                           # resolver reads this rather than guessing a sibling: the logbook's split
                           # put `store/` beside `brick/`, which a `<root>/store` rule would miss.
                           "store": (m.get("store") or None),
                           # a version is the operator's own mark on a change, so a manifest may
                           # omit it; `updated_at` is always stamped by sync.
                           "version": (m.get("version") or None),
                           "pool_of": m.get("pool_of") or [], "consumed": m.get("consumed") or [],
                           "services": services, "mtime": _mtime(f), "file": f.name}
    # OPEN-2: a plugin may declare a `unit` hook; its manifest is read by THIS loader (the only
    # reader of the unit layout), so a packaged capability is a real unit rather than a dead
    # manifest. The plugin's own directory is the manifest's home, so the same parse applies; an
    # unparseable plugin unit becomes a problem string (sync refuses on any problem), never a
    # silent skip -- the capability layer's deletion is never a loader's job.
    from holon.core import plugin_hooks as plugins
    for h in plugins.hooks(home, "unit"):
        if h["error"] or h["path"] is None:
            if h["error"]:
                problems.append(h["error"])
            continue
        try:
            m = tomllib.loads(h["path"].read_text())
        except (tomllib.TOMLDecodeError, OSError) as e:
            problems.append(f"{h['plugin']}/{h['name']}: {e}")
            continue
        slug = h["name"]
        services = m.get("services") or []
        if not isinstance(m.get("charter", ""), str) or not services:
            problems.append(f"{h['plugin']}/{h['name']}: needs a charter and at least one [[services]] entry")
            continue
        units[slug] = {"charter": m.get("charter", ""), "category": m.get("category", ""),
                       "tier": m.get("tier", ""), "roots": m.get("roots") or [],
                       "owner": m.get("owner", ""), "scope": m.get("scope") or "org",
                       "store": (m.get("store") or None), "version": (m.get("version") or None),
                       "pool_of": m.get("pool_of") or [], "consumed": m.get("consumed") or [],
                       "services": services, "mtime": _mtime(h["path"]), "file": str(h["path"]),
                       "plugin": h["plugin"]}
    return units, problems


# The manifest directory's former name (the layer was "genome" before the bylaws rename). A
# manifest left there is invisible to load() and to lint: the capability layer's only unit
# disappears from the tables on the next sync, with no error and no finding. The doctor names
# it; sync refuses to empty the tables while it is there.
LEGACY_MANIFEST_DIRS = ("genome/units",)


def orphan_manifests(home) -> list[str]:
    """Manifest files that exist outside the manifest directory — the layer's old path, or a
    directory that was renamed. Each is a capability the kernel cannot see."""
    out: list[str] = []
    for rel in LEGACY_MANIFEST_DIRS:
        d = home.root / rel
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.toml")):
            out.append(f"{rel}/{f.name}")
    return out


def sync(k) -> dict:
    """Regenerate the units tables from the manifests (the only writer). Refuses on any parse
    problem: a half-parsed bylaws is worse than a stale one. And refuses to empty the tables
    when the manifest directory yields nothing while the tables hold units — the capability
    layer's own deletion is never a sync's job (a manifest at the wrong path would take it)."""
    units, problems = load(k.home)
    if problems:
        raise ValueError("; ".join(problems))
    orphans = orphan_manifests(k.home)
    current = k.wconn.execute("SELECT count(*) FROM units").fetchone()[0]
    if orphans and not units:
        raise ValueError(
            f"refusing to empty the units tables: {len(orphans)} manifest(s) exist outside "
            f"{k.home.bylaws_units_dir.name}/ ({', '.join(orphans)}) — move them there, or remove them "
            "if the capability is retired")
    if not units and current:
        raise ValueError(
            f"refusing to empty the units tables: {current} unit(s) are synced but "
            f"{k.home.bylaws_units_dir} holds no manifest — moving a manifest out of the directory "
            "would silently drop the capability layer; restore it or sync from a manifest directory "
            "that still has it")
    n_services = sum(len(u["services"]) for u in units.values())
    with write_txn(k.wconn):
        k.wconn.execute("DELETE FROM units")
        k.wconn.execute("DELETE FROM unit_services")
        k.wconn.execute("DELETE FROM unit_edges")
        for slug, u in units.items():
            k.wconn.execute("INSERT INTO units (slug, charter, category, tier, roots, owner,"
                            " scope, version, store, updated_at, synced_at)"
                            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            (slug, u["charter"], u["category"], u["tier"], json.dumps(u["roots"]),
                             u.get("owner"), u.get("scope") or "org", u.get("version"),
                             u.get("store"), now(), now()))
            for s in u["services"]:
                k.wconn.execute("INSERT OR REPLACE INTO unit_services (slug, service, command, accepts,"
                                " returns, effect, args, output, note, health, kind, function, utility)"
                                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                (slug, s["id"], s.get("command"), s.get("accepts"), s.get("returns"),
                                  s.get("effect"), s.get("args"), s.get("output"),
                                  s.get("note"), s.get("health"),
                                  s.get("kind"), s.get("function"), s.get("utility")))
            for d in u["pool_of"]:
                k.wconn.execute("INSERT OR REPLACE INTO unit_edges VALUES (?,?,?)", (slug, "pool", d))
            for c in u["consumed"]:
                k.wconn.execute("INSERT OR REPLACE INTO unit_edges VALUES (?,?,?)", (slug, "consumes", c))
    return {"units": len(units), "services": n_services}


def _names_its_verb_set(args: str) -> bool:
    """Whether a read route's `args` document the verb set its command may be given.

    The false positive Fix 5 shipped: a bare head was refused outright, and a bare head is the
    CORRECT form for a command-group CLI. Measured 2026-10-24, `sourcehound` and `identity`
    both list a subcommand group, so the command alone cannot distinguish a dispatcher from a
    mutation surface. `args` already can: a group entry point writes its choices right there,
    as a BRACKETED alternation — `<search|read|news|papers|social>`.

    The bracket is the whole test, and narrowing to it was this rule's own red-team. An
    unbracketed `|` is ambiguous in the wrong direction: `pipe output to jq: use --json then |
    jq`, `--sep "|" for the field separator`, and `<query> (a|b as a regex)` all contain a pipe
    and none of them names a verb set, so a looser pattern silently exempted the very defect the
    rule exists to catch. A bracketed alternation is how a call shape documents a choice and how
    nothing else is written, and `[--json]` (an optional flag bracket) has no `|` so it still
    fails for the right reason.

    What this deliberately does NOT do: verify the verbs are real, or that any of them is a read.
    This layer checks what the manifest declares, not what the binary does. Measured 2026-10-24T20:13Z,
    that disclaimer was the live case rather than a caveat: `browser.toml` declared
    `<search|read|news|papers|social>` while `sourcehound --help` lists 34 real groups starting
    `mcp, call, pools, sources, news, reddit, research, web…`. None of the four declared verbs
    existed, so the exemption was passing on shape alone. The manifest was corrected, not the rule.
    A future edit inventing a plausible bracket set still passes here.
    """
    return bool(re.search(r"<[^<>]*\|[^<>]*>|\[[^\[\]]*\|[^\[\]]*\]", args))


def validate(k) -> list[str]:
    """bind.service and bind.pool (lint): every consumed ref names a service a unit offers;
    every pooled unit names a department that exists; and the sync is not stale."""
    units, problems = load(k.home)
    problems = [f"manifest: {p}" for p in problems]
    if not k.wconn.execute("SELECT count(*) FROM units").fetchone()[0] and not units:
        return problems
    known_depts = {d["slug"] for d in k.org.depts()}
    slugs = set(units)
    for slug, u in units.items():
        if u["category"] == "surface":
            for s in u["services"]:
                if not s.get("effect") or not s.get("note"):
                    problems.append(f"{u['file']}: a surface service needs effect (read|write) and note "
                                    "(when to prefer this route) — lint's surface rule (C1)")
        # Fix 5: `effect` declared a read while the command is the whole mutation surface. `effect`
        # was read in exactly one behavioral place (capabilities/context.py hides a write route
        # from an observe posture) and never constrained the command, so `effect = "read"` on
        # `identity` was a promise the kernel transmitted to agents while the binary carried
        # `set`/`propose`/`validate`. The rule: a read-effect service invoked through PATH names
        # the verb it uses, because that invocation can carry any verb the binary has. A service
        # that needs the whole binary declares `write`, and then an observe posture never sees it
        # at all (context.py:312).
        #
        # Two things the red-team found I had wrong, both fixed here:
        #   1. A path (absolute OR relative) is exempt even with no verb: it is a file the
        #      operator addressed, not a name resolved through PATH, so there is no verb to
        #      name. The defect is a bare command *name*.
        #   2. Counting tokens was wrong, not just crude: `kosmos --query` is a flag, not a verb,
        #      so `len(toks) > 1` accepted a command that still names no verb. What matters is
        #      whether the invocation addresses one verb — the head plus a non-flag argument.
        #   3. A bare head is CORRECT for a command-group CLI, and refusing it was the false
        #      positive that made this row exist. Measured 2026-10-24 on the live instance:
        #      `identity` and `sourcehound` each list a subcommand group, so a bare head is the
        #      refused form for `identity` (which carries `set`/`propose` behind every verb) and
        #      the necessary form for `sourcehound` (whose head is only a dispatcher). The rule
        #      cannot tell them apart from the command alone, so it now asks the manifest what it
        #      already declares: `args` names the call shape, and a group entry point documents
        #      its verb set right there — `sourcehound <search|read|news|papers|social> …`. A bare
        #      name whose `args` names that set has named its verbs; a bare name with a generic or
        #      absent `args` (`identity`) still says nothing about what it can do, and still fails.
        for s in u["services"]:
            cmd = (s.get("command") or "").strip()
            if s.get("effect") != "read" or not cmd:
                continue
            head, *rest = cmd.split()
            if os.sep in head:
                continue          # a path, absolute or relative: no verb exists to name
            if rest and not rest[0].startswith("-"):
                continue          # the head addresses a verb: `identity get`
            if _names_its_verb_set(s.get("args") or ""):
                continue          # a group entry point whose args declare the verb set it offers
            problems.append(f"{u['file']}: service '{s.get('id')}' declares effect=read but its "
                            f"command is the bare '{cmd}' — a read route must name the verb it "
                            "invokes (identity → `identity get`), or declare the verb set in "
                            "`args`, or declare effect=write and let context.py:312 keep it out "
                            "of observe postures")
        for d in u["pool_of"]:
            if d != "*" and d not in known_depts:
                problems.append(f"{u['file']}: pools '{d}', which is not a department (bind.pool)")
        for c in u["consumed"]:
            other, _, service = c.rpartition(":")
            if not other or other not in slugs or \
                    not any(s["id"] == service for s in units[other]["services"]):
                problems.append(f"{u['file']}: consumes '{c}', which no unit offers (bind.service)")
    # **THE GRAPH MUST BE ACYCLIC, AND THE CHECK IS HERE BECAUSE HERE IS WHERE IT IS CHEAP.**
    #
    # `consumed` makes the capability layer a DAG: `cap fetch` walks the closure, `cap impact`
    # walks the reverse, and both are only meaningful if the walk terminates. Two capabilities
    # that each consume the other is a plausible mistake -- a shared helper gets split, each half
    # names the other -- and it is invisible in the manifests: every edge looks fine alone.
    #
    # The rule is one DFS over the declared edges, run at validate time (so `sync` refuses it and
    # lint reports it), not at query time: a cycle that reaches a query is a cycle somebody has
    # already built, and the error then names a traversal rather than the two manifests to fix.
    problems.extend(_cycles(units))
    stale = [(slug, u) for slug, u in units.items() for _ in [0]
             if _synced_at(k, slug) and _synced_at(k, slug) < u["mtime"]]
    if stale:
        slug, u = stale[0]
        problems.append(f"bylaws stale: {slug}'s manifest is newer than the last sync "
                        f"(run `holon bylaws sync`)")
    return problems


def audit(k, days: int = 7) -> dict:
    """The daily infrastructure audit: what the capability layer did, and what it should do about it.

    Four questions, each with a decision attached -- a report that only counts is a dashboard, and
    a dashboard is not work:

      exercised  which bricks were in scope for a run, and how often (the `run_capabilities` rows)
      redundant  which services share a `function` -- a candidate generator, NOT a verdict: the
                 reader opens the pairs and rules, because `govern x3` is three distinct verbs
      missing    what exists and no unit declares (`capability.undeclared`). It does NOT
                 count the stages refused for want of a route: no reader produces that
                 number, and a docstring naming a producer that does not exist reads as
                 the wiring proof -- which is how this line came to promise it
      stale      units nobody has had in scope for `days` -- the reader sees each unit's own
                 `updated_at`, because the table has no "added on" and a proxy for it is a lie

    The report is deliberately short: at most a handful of lines per question, ranked, with the
    count inline. A report nobody reads is a cost, and fifty rows is a data dump.
    """
    # **THE SAME FORMAT AS EVERY STORED STAMP.** `.isoformat()` on an aware UTC datetime writes a
    # `+00:00` suffix, while the kernel's `now()` writes `Z` -- and a lexicographic comparison of
    # the two decides a same-second boundary on the suffix: `'...:00.000000Z' >= '...:00.123456+00:00'`
    # is False, and `'...:00.500000Z' >= '...:00.123456+00:00'` is also False, because `Z` (0x5A)
    # sorts below `+` (0x2B). The staleness check is exactly that boundary, so the window is built
    # in the stored format rather than converted afterwards.
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    w = k.wconn
    exercised = [{"unit": r["unit"], "runs": r["n"], "last": r["last"]} for r in w.execute(
        "SELECT rc.unit, count(DISTINCT rc.run_id) n, max(r.started_at) last"
        " FROM run_capabilities rc JOIN runs r ON r.id = rc.run_id"
        " WHERE r.started_at >= ? GROUP BY rc.unit ORDER BY n DESC", (since,))]
    # **A COLLISION IS ACROSS UNITS, NOT ACROSS SERVICES.** The grouping counted rows, so two services
    # inside ONE unit sharing a `function` read as redundancy -- measured 2026-11-15, all five reported
    # groups were single-unit, so the report's headline redundancy number was non-zero and never meant
    # anything. The question is "which two units both claim this job", which is `count(DISTINCT slug)`.
    redundant = [{"function": r["function"], "services": r["who"].split(",")} for r in w.execute(
        "SELECT function, group_concat(slug || ':' || service) who FROM unit_services"
        " WHERE function IS NOT NULL AND function <> '' GROUP BY function"
        " HAVING count(DISTINCT slug) > 1 ORDER BY count(*) DESC")]

    dept_roots = [(str(r), d["slug"]) for d in k.org.depts()
                  for r in (k.scope(d["slug"]).get("roots") or [])]
    missing = undeclared_capabilities(k.home, k.config.get("capability", {}).get("roots") or [],
                                      dept_roots)

    exercised_units = {e["unit"] for e in exercised}
    # **THE EXCLUSION WAS DEAD, AND A CHECK THAT CANNOT FIRE IS WORSE THAN NONE.** It skipped a
    # unit whose `updated_at` was newer than the window, to spare a brick added on Monday the
    # accusation of being unused by Friday. But `sync` stamps `updated_at` on EVERY unit on EVERY
    # run (measured 2026-11-14: all 25 carry the same second, the last sync), so after any sync
    # every unit is "younger than the window" and the list is empty at every window -- 1 day and
    # 365 days both report 0 stale. What it actually measured was "the registry itself is stale",
    # which is a different question with a different owner.
    #
    # The signal it wanted -- when this unit was ADDED -- is not in the table, and `updated_at`
    # is not a proxy for it. So the check asks only what the data supports: no run in the window.
    # A unit added yesterday appears there, which is true and useful, and its `updated_at` is in
    # the row so the reader can see how new it is rather than guessing.
    stale = []
    for r in w.execute("SELECT slug, updated_at, synced_at FROM units"):
        if r["slug"] in exercised_units:
            continue
        stale.append({"unit": r["slug"], "updated_at": r["updated_at"] or r["synced_at"] or ""})
    # **THE DENOMINATOR'S OWN CHECK.** A run that was dispatched and has no closure row means the
    # recording did not happen -- and without this, the auditor reads "0 exercised" as "nothing
    # ran" rather than "the recording broke". The absence is visible from the data, so it is
    # reported rather than inferred from an exception nobody logged.
    # Bounded by the moment recording began: the migration that created the table, not the window.
    # Without the bound, every run that predates the table counts as a gap forever and the number
    # trains the reader to ignore it (measured 2026-11-14: 130 "unrecorded" on a table created an
    # hour earlier, all of them legitimately older than the recording).
    # The stored name carries its extension (`0026_run_capabilities.sql`); matching without it
    # finds nothing, `began` is None, and the bound silently does not apply -- measured: 130
    # "unrecorded" persisted after the first fix because the lookup missed by three characters.
    began = w.execute("SELECT applied_at FROM schema_migrations"
                      " WHERE name LIKE '0026_run_capabilities%'").fetchone()
    floor = max(since, began[0]) if began and began[0] else since
    unrecorded = w.execute(
        "SELECT count(*) FROM runs r WHERE r.started_at >= ? AND NOT EXISTS"
        " (SELECT 1 FROM run_capabilities rc WHERE rc.run_id = r.id)", (floor,)).fetchone()[0]
    # **HOW MANY PROPOSED UNITS WAIT.** A draft is the adoption queue made visible, and the audit
    # is where the answer to "what is the layer missing" belongs. Until 2026-11-14 the four drafts
    # were invisible to every query, so the Chair's promote queue had no count.
    drafts = graph(k).get("drafts", [])
    return {"days": days, "exercised": exercised, "redundant": redundant,
            "unrecorded": unrecorded, "recording_since": floor, "drafts": drafts,
            "missing": [{"name": m["name"], "dept": m.get("dept")} for m in missing],
            "stale": stale,
            "counts": {"units": w.execute("SELECT count(*) FROM units").fetchone()[0],
                       "exercised": len(exercised), "redundant": len(redundant),
                       "missing": len(missing), "stale": len(stale), "unrecorded": unrecorded,
                       "drafts": len(drafts)}}


def store(k, slug: str) -> Path:
    """Where a capability's DATA lives: `$HOLON_HOME/capabilities/<slug>/store`.

    **The one rule that makes a brick relocatable.** A brick is code and belongs in the
    distribution; its store is data and belongs in the instance. A brick that names its own
    absolute path cannot be published and run elsewhere -- the path is wrong, and the store it
    opens is the old one. Measured 2026-11-14: 24 of 47 declared service commands carry an
    absolute or `~` path, and `crm/bin/rel-intel` still names `~/organism/organism/foundations/
    relationship-crm`, a tree the organism dissolved.

    The resolver is deliberately dumb: one directory, derived from the instance root and the unit
    name, created on demand. A capability that needs a different layout declares it in its manifest
    (`store = "..."`), which is the escape hatch for a store that is not a directory (a single db
    file) or that lives beside its department.
    """
    # No mkdir: asking where a store WOULD be is not a write, and a resolver with a side effect
    # turns every read into a mutation of the instance. The capability creates its own directory
    # when it first writes.
    #
    # **THE STORE IS BESIDE THE BRICK, AND THE BRICK'S LOCATION IS THE MANIFEST'S, NOT OURS.**
    # Deriving it from `$HOLON_HOME` alone assumes every capability lives at
    # `$HOLON_HOME/capabilities/<slug>` -- true of every unit today, and the standard layout the
    # design names. But the manifest's `roots` is the authoritative statement of where the code
    # actually is (measured 2026-11-14: an instance moved to another root keeps its old absolute
    # roots, so `$HOLON_HOME` and the real tree disagree, and a store derived from the former would
    # be granted beside code that is not there). The first root is the brick; its `store` sibling
    # is the data. The `$HOLON_HOME` path stays the fallback for a unit with no root.
    row = k.wconn.execute("SELECT roots, store FROM units WHERE slug=?", (slug,)).fetchone()
    if not row:
        raise ValueError(f"no unit {slug!r}")
    if row[1]:                                  # the manifest declared it: that is the answer
        return Path(row[1])
    roots = json.loads(row[0] or "[]")
    if roots:                                   # else the sibling of the first root (the brick's)
        return Path(roots[0]) / "store"
    return k.home.root / "capabilities" / slug / "store"


def graph(k) -> dict:
    """The capability layer as a graph: every unit, its services, and its two edge sets.

    `consumes` is the DAG's spine (unit -> unit: a capability depends on another). `pool` is the
    other direction (unit -> department: who may use it). The reverse of `consumes` is derived
    here rather than stored, so there is one source of truth for the edge and no second table to
    keep in step.
    """
    units = {r["slug"]: dict(r) for r in k.wconn.execute(
        "SELECT slug, charter, category, tier, owner, scope, version, updated_at, roots FROM units")}
    services: dict[str, list[dict]] = {}
    for r in k.wconn.execute("SELECT slug, service, effect FROM unit_services ORDER BY slug, service"):
        services.setdefault(r["slug"], []).append({"service": r["service"], "effect": r["effect"]})
    # **`consumes` STORES A REF, `pool` STORES A SLUG, AND THE COLUMN IS ONE COLUMN.** Measured
    # 2026-11-14: the edges read `('campaigns', 'crm:rel-intel')` -- `other` is `unit:service`,
    # because `sync` writes the manifest's `consumed` entry verbatim. Treating it as a unit slug
    # made `cap fetch campaigns` die with `KeyError: 'strategy:compass'` and made every `impact`
    # answer "consumed by 0": the walk was looking for a node named `strategy:compass` and never
    # found one. The ref is normalized to its unit here, so the graph is over units, as designed.
    consumes: dict[str, list[str]] = {}
    for r in k.wconn.execute("SELECT slug, other FROM unit_edges WHERE kind='consumes' ORDER BY slug"):
        consumes.setdefault(r["slug"], []).append(r["other"].rpartition(":")[0] or r["other"])
    pooled: dict[str, list[str]] = {}
    for r in k.wconn.execute("SELECT slug, other FROM unit_edges WHERE kind='pool' ORDER BY slug"):
        pooled.setdefault(r["slug"], []).append(r["other"])
    # **THE PROPOSALS ARE PART OF THE LAYER'S PICTURE, NOT A SEPARATE PILE.** A draft is a unit
    # that does not exist yet, and until 2026-11-14 no query read the draft directory at all: four
    # proposals sat on disk while `cap graph`, `cap audit` and `capability list` each answered from
    # the tables alone, so an agent could not discover what was coming and the Chair's queue had no
    # view. They are carried HERE rather than folded into `units`, because they are not in the
    # registry -- a draft that renders as a unit reads as one, and the whole point of a draft is
    # that it changes nothing until the Chair promotes it.
    drafts = []
    ddir = k.home.root / "bylaws" / "drafts"
    if ddir.is_dir():
        for f in sorted(ddir.glob("*.toml")):
            try:
                d = tomllib.loads(f.read_text())
            except (tomllib.TOMLDecodeError, OSError):
                continue
            drafts.append({"slug": f.stem, "charter": d.get("charter", ""),
                           "services": [s.get("id") for s in (d.get("services") or []) if s.get("id")]})
    return {"units": units, "services": services, "consumes": consumes, "pool": pooled,
            "drafts": drafts,
            "used_by": {u: sorted(s2 for s2, outs in consumes.items() if u in outs)
                        for u in units}}


def _walk(edges: dict[str, list[str]], start: str) -> list[str]:
    """Every node reachable from `start`, start included, in dependency order (dependencies first).

    Iterative, because a closure is exactly the walk that must not blow the stack on a graph that
    grew while nobody was looking.

    **The mark is set on PUSH, not on emit, and that is the whole of the cycle guard.** The first
    version marked a node only when it was emitted (post-order), so a node sitting on the stack as
    "pending" was not marked at all -- and in a cycle A->B->A each traversal pushed A again, forever.
    Measured 2026-11-14: `_walk({'a':['b'],'b':['a']}, 'a')` did not return (killed at 15 s). A
    graph `validate` refuses can still exist in a stale instance or a manifest edited after the last
    sync, and `cap fetch` and the brief both walk it: the failure was a hung dispatch, not an error.
    """
    order: list[str] = []
    seen: set[str] = set()
    stack = [(start, False)]
    while stack:
        n, done = stack.pop()
        if done:
            # No dedup here: the push guard above admits a node once, so its `(n, True)` marker is
            # pushed once and this emits once. The first attempt deduped against `seen` -- which the
            # push guard had already filled -- and so emitted nothing at all (measured: every walk
            # returned `[]`). One guard, one job: `seen` keeps the walk finite, this stays trivial.
            order.append(n)
            continue
        if n in seen:                       # marked on PUSH, not on emit
            continue
        seen.add(n)
        stack.append((n, True))
        for m in edges.get(n, ()):          # dependencies are walked before the node is emitted
            if m not in seen:
                stack.append((m, False))
    return order


def closure(k, slug: str, edges: dict | None = None) -> list[str]:
    """A unit and everything it transitively consumes -- what a body must be able to see to use it.

    The order is dependencies first, so a reader can follow it top to bottom: the substrate before
    the thing built on it. `edges` lets a caller that already built the graph pass it in: the
    command that prints a unit's closure and its impact was building the same graph three times.

    **`edges` IS THE GRAPH, EXACTLY AS `impact` TAKES IT.** The two functions had one parameter name
    and two meanings -- this one wanted `graph()["consumes"]`, that one wanted `graph()` -- so every
    caller that passed the graph got `_walk` over a dict whose keys are `units`/`services`/`consumes`
    and whose `.get(slug)` is always empty. Measured 2026-11-15 at all three call sites in `cli.py`:
    `cap graph --unit crm` printed `consumes: infra, logbook` and `closure: crm` on adjacent lines,
    and `cap fetch campaigns` returned the unit alone. A parameter that means two things is a silent
    wrong answer; a caller passing the wrong shape now gets a refusal that names the fix.
    """
    g = edges if edges is not None else graph(k)
    if "consumes" not in g:
        raise ValueError("closure() takes the graph (as impact() does), not its 'consumes' map; "
                         "pass graph(k) or nothing at all")
    return _walk(g["consumes"], slug)


def impact(k, slug: str, edges: dict | None = None) -> list[str]:
    """Everything that transitively consumes `slug` -- what a change to it touches.

    The reverse walk over the same edge set, with the start node dropped: `closure` includes the
    unit itself because a body must *see* it, and `impact` excludes it because the question is
    what *else* breaks. This is the query that makes a version bump mean something: the number of
    units it reaches is the blast radius, computed rather than remembered.
    """
    g = edges if edges is not None else graph(k)
    return [u for u in _walk(g["used_by"], slug) if u != slug]


def _cycles(units: dict[str, dict]) -> list[str]:
    """Every dependency cycle in the declared `consumed` graph, as one finding per cycle.

    Edges are unit-level: `consumed` names `other:service`, and the service is resolved against
    that unit's services before the edge is drawn (a ref that names no service is `bind.service`'s
    finding, not a graph problem). The DFS colours nodes so a back edge is found in one pass, and
    the cycle is reported as the path that closes it -- which names the manifests to open.
    """
    edges: dict[str, set[str]] = {}
    for slug, u in units.items():
        out: set[str] = set()
        for c in u["consumed"]:
            other, _, service = c.rpartition(":")
            if other and other in units and any(s["id"] == service for s in units[other]["services"]):
                out.add(other)
        edges[slug] = out

    WHITE, GREY, BLACK = 0, 1, 2
    colour = {s: WHITE for s in units}
    stack: list[str] = []
    found: list[str] = []

    def walk(n: str) -> None:
        colour[n] = GREY
        stack.append(n)
        for m in sorted(edges.get(n, ())):
            if colour.get(m) == GREY:                      # a back edge: the stack is the cycle
                found.append(" -> ".join(stack[stack.index(m):] + [m]))
            elif colour.get(m) == WHITE:
                walk(m)
        stack.pop()
        colour[n] = BLACK

    for s in sorted(units):
        if colour[s] == WHITE:
            walk(s)
    return [f"capability graph: a dependency cycle: {c} (bylaws/units/*.toml `consumed`)" for c in found]


def _synced_at(k, slug: str) -> str | None:
    r = k.wconn.execute("SELECT synced_at FROM units WHERE slug=?", (slug,)).fetchone()
    return r[0] if r else None


def resolve_token(token: str) -> str | None:
    """Where a command's first token resolves from here, or None.

    One resolver, shared by `command_problems` (lint: is this route runnable at all?) and
    `execution/isolation.reach` (the same question, asked to decide what to grant). Two copies
    was the red-team's own finding: they had already drifted, so the same token could be a
    finding in one and a grant in the other.

    A bare name resolves through PATH (`shutil.which`) — the rule
    `execution/briefs.holon_command` already applies to `holon` before handing an agent an
    environment. A path resolves only if absolute: a RELATIVE path (`bin/tool`) resolves against
    whatever cwd the caller happens to have, which is precisely the thing that made the check
    non-deterministic, so it is reported as unresolved rather than guessed at.
    """
    p = Path(token).expanduser()
    if os.sep in token:
        return str(p) if p.is_absolute() and p.exists() else None
    return shutil.which(token)


def command_problems(home) -> list[dict]:
    """Which services declare a command nothing on this machine can run.

    `validate` checks that a service *has* a command; it never checked that the command
    resolves. A manifest could therefore declare a dead capability and pass `bylaws sync`,
    `bylaws promote` and `holon lint` clean — and then every agent in every pooling department
    was offered a route it could not execute, with no finding anywhere. Measured 2026-10-24:
    a `service`-category unit whose `identity get` failed synced, linted and promoted clean.

    Resolvable means: a first token with a path separator exists on disk, or a bare first token
    is on PATH (`shutil.which`, the same test `execution/briefs.py:48-53` applies to `holon`
    before handing an agent an environment). A unit whose tool is installed elsewhere is not
    broken — it is a **warning** on the machine that does not have it, never an error: lint runs
    where the operator is, the binary may only live on the machine the agent runs on.
    """
    out: list[dict] = []
    for slug, u in load(home)[0].items():
        for s in u["services"]:
            for key in ("command", "health"):
                raw = (s.get(key) or "").strip()
                if not raw:
                    continue
                token = raw.split()[0]
                if not resolve_token(token):
                    out.append({"slug": slug, "service": s.get("id", "?"), "key": key,
                                "token": token, "category": u.get("category", "")})
    return out


def pooled_by(conn, dept_slug: str) -> list[dict]:
    """The units a department pools (U2): charter and services render in its briefs, and their
    roots join its reach. Writes to a unit still go through `msg request` — pooling grants
    presence and reads, never the pen."""
    out = []
    for u in conn.execute(
            "SELECT u.slug, u.charter, u.roots FROM unit_edges e JOIN units u ON u.slug = e.slug"
            " WHERE e.kind='pool' AND e.other=?", (dept_slug,)).fetchall():
        services = conn.execute("SELECT service, command, accepts, returns FROM unit_services"
                                " WHERE slug=?", (u["slug"],)).fetchall()
        out.append({"slug": u["slug"], "charter": u["charter"],
                    "roots": json.loads(u["roots"] or "[]"),
                    "services": [dict(s) for s in services]})
    return out


def capabilities_for(conn, dept_slug: str | None) -> list[dict]:
    """What a run may use (C2): the department's pooled units plus every org-wide surface
    (`pool_of = ["*"]` — the browser, comms — so department-less work still sees them, C-G4),
    surfaces first. Each service carries its route `note` (which to prefer) and its `health`
    command (which is down), and its `effect` — a write route is offered to act stages only."""
    # The edge table is read ONCE for the whole brief, not once per unit offered: `_deps` scanned
    # it for every unit, so a brief offering 21 units did 21 scans and 21 IN queries to render a
    # dependency line. One read, passed down.
    edge_rows = list(conn.execute("SELECT slug, other FROM unit_edges WHERE kind='consumes'"))
    out = []
    for u in conn.execute(
            "SELECT u.slug, u.charter, u.owner, u.category, u.version FROM unit_edges e"
            " JOIN units u ON u.slug=e.slug"
            " WHERE e.kind='pool' AND (e.other=? OR e.other='*') ORDER BY (u.category<>'surface'), u.slug",
            (dept_slug,)).fetchall():
        services = conn.execute(
            "SELECT service, command, accepts, returns, effect, note, health, args, output"
            " FROM unit_services WHERE slug=? ORDER BY service", (u["slug"],)).fetchall()
        # **THE CLOSURE RIDES ALONG, AS CONTEXT RATHER THAN AS A GRANT.** A body that may use
        # `crm` does not thereby gain `infra` -- pooling grants presence and reads, never the pen,
        # and a dependency is not a second capability the department chose. What the body needs is
        # to KNOW what the route it was handed runs on, because a capability whose substrate moved
        # is a capability whose behaviour moved with it. So each unit carries its transitive
        # `consumes` with versions, and the brief renders it as one line.
        #
        # Measured 2026-11-14: 0 of 25 units declared an edge, so this renders nothing today and
        # starts paying the moment the edges are real. That is the point of building it now rather
        # than after the declarations: the brief cannot be retrofitted with a fact it never had.
        out.append({"slug": u["slug"], "charter": u["charter"], "owner": u["owner"],
                    "category": u["category"], "version": u["version"],
                    "deps": _deps(conn, u["slug"], edge_rows),
                    "services": [dict(s) for s in services]})
    return out


def _deps(conn, slug: str, edges: list | None = None) -> list[dict]:
    """A unit's transitive `consumes`, dependencies first, each with its version.

    Read straight from the edge table rather than through `closure(k)`, because this runs inside a
    brief build with a connection and no kernel: the walk is the same and the inputs are two
    queries. A cycle (which `validate` refuses, but a stale instance can hold) is guarded by the
    `seen` set, so a brief still renders.
    """
    # ONE WALK, TWO READERS. This was a second copy of `_walk` -- and the two had already diverged
    # where it mattered: the copy marked a node when it POPPED, so it survived a cycle, while
    # `_walk` marked on emit and hung on one (measured 2026-11-14: `_walk({'a':['b'],'b':['a']})`
    # never returned). Two implementations of one traversal is how a fix lands in one and not the
    # other, so the brief now reads the edges and calls the same walk the kernel does.
    if edges is None:
        edges = list(conn.execute("SELECT slug, other FROM unit_edges WHERE kind='consumes'"))
    adj: dict[str, list[str]] = {}
    for s, o in edges:
        adj.setdefault(s, []).append(o.rpartition(":")[0] or o)     # `unit:service` -> unit
    order = [u for u in _walk(adj, slug) if u != slug]
    if not order:
        return []
    rows = {r["slug"]: r for r in conn.execute(
        "SELECT slug, version, updated_at FROM units WHERE slug IN ("
        + ",".join("?" * len(order)) + ")", tuple(order))}
    return [{"unit": u, "version": rows[u]["version"] if u in rows else None,
             "updated_at": rows[u]["updated_at"] if u in rows else None} for u in order]


def emit(k) -> Path:
    """U3: derive the registry (registry.md) from the synced tables — the living architecture's
    role in the Holon grain: the unit tree, the services each offers, and the consumption graph.
    The manifests are the source; this is a view, never a register."""
    lines = ["# The organization's units (derived — regenerate with `holon bylaws emit`)", ""]
    units = k.wconn.execute("SELECT * FROM units ORDER BY slug").fetchall()
    for u in units:
        pool = [r["other"] for r in k.wconn.execute(
            "SELECT other FROM unit_edges WHERE slug=? AND kind='pool'", (u["slug"],))]
        consumed = [r["other"] for r in k.wconn.execute(
            "SELECT other FROM unit_edges WHERE slug=? AND kind='consumes'", (u["slug"],))]
        lines.append(f"## {u['slug']} ({u['tier'] or 'unit'})\n")
        lines.append(f"{u['charter']}\n")
        lines.append((f"owner: {u['owner']} · " if u["owner"] else "")
                     + f"pooled by: {', '.join(pool) or 'nobody'} · consumes: {', '.join(consumed) or 'nothing'}\n")
        # WHERE THE DATA LIVES, because the registry is the one page a reader opens to find out and
        # the manifest declares it without the view rendering it. Absent for a unit with no store
        # (a pure-code capability has nothing to separate), so this adds a line only where there is
        # one. The path is shown as the kernel resolves it, not as the manifest spells it.
        store = (u["store"] if "store" in u.keys() else None)
        if store is None:
            roots = json.loads(u["roots"] or "[]")
            store = str(Path(roots[0]) / "store") if roots else None
        # ONLY WHEN THERE IS ONE. A capability that has not been split has no store directory, and
        # naming the path it would have is a promise the tree does not keep -- measured: the first
        # version printed "store (data)" for campaigns, crm, identity and infra, all still flat.
        if store and Path(store).exists():
            lines.append(f"store (data): `{store}`\n")
        for s in k.wconn.execute("SELECT * FROM unit_services WHERE slug=?", (u["slug"],)):
            lines.append(f"- **{u['slug']}:{s['service']}** — `{s['command']}`"
                         f" (accepts: {s['accepts'] or '?'}; returns: {s['returns'] or '?'}"
                         + (f"; effect {s['effect']}" if s["effect"] else "")
                         + (f"; {s['kind']}/{s['function']}/{s['utility']}"
                            if (s["kind"] or s["function"] or s["utility"]) else "")
                         + (f"; prefer: {s['note']}" if s["note"] else "")
                         + (f"; health `{s['health']}`" if s["health"] else "") + ")")
        lines.append("")
    out = k.home.bylaws_registry
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines))
    return out


# ── the pooling workflow (A10, 2026-10-22 audit) ────────────────────────────
# The units layer had the mechanism and no workflow: one manifest pools a capability, renders it
# into every pooler's brief, fences its binaries — and nothing ever turned "a script a department
# keeps running" into one. The live instance held a single manifest while ventures' scripts landed
# wherever the venture kept them. `draft` proposes the manifest into a drafts area that changes no
# state; `promote` (the Chair) moves it into the manifest directory after the same validation lint
# runs — the KB's blueprint draft/promote shape, one level down.

_DRAFT_VOCAB = re.compile(r"^[a-z][a-z0-9-]{1,39}$")
_SERVICE_VOCAB = re.compile(r"^[a-z][a-z0-9-]{0,39}$")   # one-letter service ids are fine (kb's rule)


def drafts_dir(home) -> Path:
    return home.bylaws_units_dir.parent / "drafts"


def _quote(s: str) -> str:
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'


def draft(k, slug: str, charter: str, service: str, command: str, accepts: str = "",
          returns: str = "", note: str = "", effect: str = "read", args: str = "",
          health: str = "", category: str = "service", tier: str = "proposed",
          pool_of: list[str] | None = None, owner: str = "", roots: list[str] | None = None) -> Path:
    """An employee's proposal of a unit, written as a manifest into the drafts area. Changes no
    state: the units tables, the reach and the registry are untouched until the Chair promotes
    it. One service is required (the observed script); more can be added to the file by hand."""
    if not _DRAFT_VOCAB.match(slug or ""):
        raise ValueError(f"unit name {slug!r}: lowercase letters, digits and hyphens")
    for name, v in (("service", service), ("command", command), ("charter", charter)):
        if not (v or "").strip():
            raise ValueError(f"{name} is empty: a draft says what it does and how it is called")
    if not _SERVICE_VOCAB.match(service):
        raise ValueError(f"service id {service!r}: lowercase letters, digits and hyphens")
    body = [f"charter = {_quote(charter)}", f"category = {_quote(category)}",
            f"tier = {_quote(tier)}",
            f"roots = [{', '.join(_quote(r) for r in roots or [])}]",
            f"pool_of = [{', '.join(_quote(p) for p in pool_of or [])}]",
            "consumed = []", ""]
    if owner:
        body.append(f"owner = {_quote(owner)}")
        body.append("")
    body += ["[[services]]", f"id = {_quote(service)}", f"command = {_quote(command)}"]
    for key, v in (("accepts", accepts), ("returns", returns), ("note", note),
                   ("effect", effect), ("args", args), ("health", health)):
        if v:
            body.append(f"{key} = {_quote(v)}")
    d = drafts_dir(k.home)
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"{slug}.toml"
    # A DRAFT MERGES; it never overwrites. Measured 2026-11-12: a department that declared
    # its second capability under the same slug lost the first, because the draft body was
    # written fresh every time — and the registry's whole promise is that an item keeps its
    # entry. The manifest is the record; adding a service to it is an edit, not a rewrite.
    existing = ""
    if out.exists():
        try:
            existing = out.read_text(encoding="utf-8")
        except OSError:
            existing = ""
    if existing.strip():
        import tomllib as _tomllib
        try:
            prior = _tomllib.loads(existing)
        except Exception as exc:
            raise ValueError(f"the draft {out.name} does not parse, so a new service cannot be "
                             f"added to it: {exc}") from exc
        if any(s.get("id") == service for s in prior.get("services", [])):
            raise ValueError(f"the draft {out.name} already declares a service {service!r}")
        # keep the prior manifest's header AND its services, then append the new one
        head, _, prior = existing.partition("[[services]]")
        out.write_text(head.rstrip("\n") + "\n\n[[services]]" + prior.rstrip("\n")
                       + "\n\n" + "\n".join(body[body.index("[[services]]"):]).strip() + "\n")
        return out
    out.write_text("\n".join(body) + "\n")
    return out


def promote(k, slug: str, principal: str) -> Path:
    """The Chair's ruling: move a draft into the manifest directory. The same validation lint
    runs first (a unit that would fail its first lint does not land), and a name that is already
    a unit is refused — the drafts area must never become a second, unvalidated manifest
    directory."""
    if principal != CHAIR and not principal.startswith("chair:"):
        raise PermissionError(f"promoting a unit is the Chair's call, not {principal!r}")
    f = drafts_dir(k.home) / f"{slug}.toml"
    if not f.is_file():
        raise LookupError(f"no draft {slug}")
    if (k.home.bylaws_units_dir / f"{slug}.toml").exists():
        raise ValueError(f"a unit {slug} already exists: two manifests of one capability is the "
                         "redundancy the drafts area exists to prevent")
    k.home.bylaws_units_dir.mkdir(parents=True, exist_ok=True)
    staged = k.home.bylaws_units_dir / f"{slug}.toml"
    staged.write_text(f.read_text())
    problems = validate(k)
    if problems:
        staged.unlink()
        raise ValueError("; ".join(problems))
    f.unlink()
    return staged


def acknowledged(home, dept: str) -> dict:
    """What a department has said is NOT a capability, with the reason.

    The completeness check names every executable nothing declares. It found 48 of them on the
    live instance and the number has only grown, because "undeclared" is not a state an owner
    can CLEAR: an entry point that is research scratch, a one-off analysis, or a dead file is
    not a capability and never will be, and nothing lets its owner say so. A warning nobody
    can clear is a warning nobody reads.

    So an owner states it once, in their own department's file, with a reason — and the check
    stops naming it. The reason is the point: "not a capability" without why is indistinguishable
    from silence, and the next owner cannot tell a retired file from a missing declaration.

    The file lives at `$HOLON_HOME/bylaws/acknowledged/<dept>.toml`, because it is the
    DEPARTMENT'S OWN statement about ITS OWN work — instance specifics, not distribution.
    """
    # `home` arrives as either a `Home` object (the kernel's) or a str (a test's scratch dir):
    # the two callers in this distribution pass it differently, and both are right.
    root = getattr(home, "root", home)
    path = Path(root) / "bylaws" / "acknowledged" / f"{dept}.toml"
    if not path.is_file():
        return {}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, OSError) as e:
        raise ValueError(f"{path}: {e}") from None
    out: dict = {}
    for row in data.get("entry") or []:
        resolved = str(Path(str(row["path"])).expanduser().resolve())
        out[resolved] = row.get("reason") or "not a capability"
    return out


def undeclared_capabilities(home, roots: list[str], dept_roots: list[tuple] | None = None) -> list[dict]:
    """Executables the organization OWNS that no unit declares.

    **The gap this closes.** Every check the registry had was about a declaration's
    correctness: `bylaws.command` asks whether a declared route resolves, `bylaws.fence`
    whether a pooling department has a fence, `bind.service` whether a consumed ref is
    offered. None of them asks whether a capability that EXISTS is DECLARED — so a
    registry can be perfectly consistent and 90% empty, and an agent that needs a tool
    the organization already owns is told nothing and writes its own.

    Measured 2026-11-12 on the live instance: one unit and two services, against a
    machine carrying fourteen working interaction surfaces and eight-seven scripts in
    the distribution's own `tools/`. The tools were installed and reachable; they were
    simply not in the registry, because nothing in the registry could notice absence.

    **What counts as a capability.** Two shapes, and only two, because a check that
    cries wolf over a hundred venv helpers is a check nobody reads:

    * a **symlink on PATH whose target lies under a declared root** — the operator
      chose to put this on PATH, which is exactly the choice that makes it something an
      agent would reach for; and
    * an **executable in a declared root's own `bin/` directory** — the conventional
      entry-point directory, where a repository puts the commands it means to publish.

    A file inside a virtualenv's `lib/`, a `__pycache__`, a `node_modules`, a
    non-executable, and a third-party binary the operator did not link into a
    first-party tree are all **not** capabilities. The check looks at what is REACHABLE
    and OWNED, because that is what the registry is for.

    The declared set is the basename of every service's command: a unit that names
    `/opt/bin/tool` declares `tool`, because that is the name a body reads and the name
    a symlink carries. A command that names a binary which itself takes a subcommand
    (`tool mcp-call`) declares the binary too.

    **A DEPARTMENT'S OWN SCRIPTS.** The two shapes above only see what the operator
    PUBLISHED. A department that writes a script into its own pool and runs it from a
    protocol has published nothing, so it was invisible — and the invisible ones are
    exactly the ones that matter, because a script nobody declared is the one a body
    cannot find. Measured 2026-11-12 on the live instance: **46 executable entry points
    across five departments' own pools, with no registry entry** — 30 in pioneer, 9 in
    career-pipeline, 5 in architectural-leads, 4 in oss-growth, 2 in freelance-agency.

    So `dept_roots` (the path, the department) adds the third shape: an **executable in a
    department's own entry-point directory** — `bin`, `scripts`, `cron-jobs`, `jobs`,
    `automations` — which is where a department puts the things it runs. A file that is
    not executable is not a capability: a library module a script imports is not something
    a body invokes, and calling it one would bury the finding in noise.
    """
    if not roots and not dept_roots:
        return []
    declared: set[str] = set()
    declared_real: set[str] = set()
    try:
        manifests, _ = load(home)
    except Exception:
        manifests = {}
    for u in manifests.values():
        for s in u.get("services", []):
            raw = (s.get("command") or "").strip()
            if not raw:
                continue
            # A COMMAND IS NOT ITS FIRST TOKEN. `python3 /pool/scripts/measure.py` declares
            # the SCRIPT; taking `raw.split()[0]` declared `python3` and nothing else — so the
            # engine's own four scripts were reported undeclared by the very manifest that
            # declares them. Measured 2026-11-12: the check named `measure.py`,
            # `readiness.py`, `gate.py` and `health.py` in oss-growth, all four of them
            # declared services whose command is an absolute path, because the walker stopped
            # at the interpreter.
            #
            # So EVERY token is a candidate, and the ones that resolve are the declaration: an
            # absolute or relative path is a file, a bare name is a PATH command. A capability
            # is whatever the command RUNS, however many tokens it takes to say it.
            #
            # And a binary is one binary however it is named: `cloakctl` and `cloakctl-mcp` are
            # two symlinks to one executable, and a declaration of either must cover both.
            # Comparing names alone reported the same executable twice — once as undeclared
            # under each of its names — which is the check crying wolf about one tool. The
            # resolved path is what settles it, so a resolved declaration covers every name.
            for token in raw.split():
                if not token or token.startswith("-"):
                    continue
                declared.add(Path(token).name)
                declared.add(token)
                resolved = resolve_token(token)
                if resolved:
                    try:
                        declared_real.add(str(Path(resolved).resolve()))
                    except OSError:
                        pass
    bases: list[Path] = []
    for root in roots or []:
        b = Path(root).expanduser()
        try:
            b = b.resolve()
        except OSError:
            continue
        if b.is_dir():
            bases.append(b)
    if not bases and not dept_roots:
        return []
    path_dirs = [Path.home() / ".local" / "bin", Path.home() / "bin",
                 Path("/usr/local/bin"), Path("/usr/bin")]
    out: list[dict] = []
    seen: set[str] = set()
    for base in bases:
        # (1) a published `bin/` directory inside the root
        bindir = base / "bin"
        if bindir.is_dir():
            for entry in sorted(bindir.iterdir()):
                if not entry.is_file() or entry.is_symlink():
                    continue
                if not os.access(entry, os.X_OK) or entry.name in declared:
                    continue
                if entry.name in seen:
                    continue
                seen.add(entry.name)
                out.append({"name": entry.name, "path": str(entry), "root": str(base)})
        # (2) a PATH symlink INTO the root — what the operator published
        for d in path_dirs:
            if not d.is_dir():
                continue
            try:
                entries = sorted(d.iterdir())
            except OSError:
                continue
            for entry in entries:
                if not entry.is_symlink():
                    continue
                try:
                    real = entry.resolve()
                except OSError:
                    continue
                if not any(str(real).startswith(str(b) + os.sep) for b in bases):
                    continue
                name = entry.name
                if name in declared or name in seen or real.name in declared:
                    continue
                if str(real) in declared_real:
                    continue
                seen.add(name)
                out.append({"name": name, "path": str(entry), "root": str(base)})
    # (3) a DEPARTMENT'S OWN entry point — what it wrote and runs, published to nobody
    for path, dept in (dept_roots or []):
        base = Path(path).expanduser()
        if not base.is_dir():
            continue
        # what THIS department has said is not a capability, resolved so a file moved between
        # two declared roots is still the same file
        try:
            ack = acknowledged(home, dept)
        except ValueError:
            ack = {}
        for sub in base.rglob("*"):
            if not sub.is_dir() or sub.name not in _ENTRY_DIRS:
                continue
            if any(x in sub.parts for x in ("__pycache__", "node_modules", ".git", ".venv",
                                            "site-packages", "target", "vendor")):
                continue
            for entry in sorted(sub.iterdir()):
                if not entry.is_file() or entry.is_symlink():
                    continue
                if not os.access(entry, os.X_OK):
                    continue
                # A TEST is not a route. `test_x.py`, `x_test.py` and `conftest.py` are the
                # suite's own machinery: nothing a body invokes, and counting them would bury
                # the finding in the noise of a department that keeps a test next to its script.
                if entry.name == "__init__.py" or entry.name == "conftest.py":
                    continue
                if entry.name.startswith("test_") or entry.stem.endswith("_test"):
                    continue
                name = entry.name
                if name in declared or name in seen:
                    continue
                # the OWNER'S STATEMENT beats the scanner's inference: a file the department
                # has said is research scratch is named no more, and the check's remaining
                # findings are the ones nobody has cleared
                if str(entry.resolve()) in ack:
                    continue
                seen.add(name)
                out.append({"name": name, "path": str(entry), "root": str(base),
                            "dept": dept, "shape": "department"})
    return out


def dept_declared_scripts(k) -> dict[str, set[str]]:
    """Each department's DECLARED entry-point script names, keyed by department.

    **The fourth declared set.** `undeclared_capabilities` accepts a unit's service
    commands as a declaration; a department declares its surface the same way and in
    its own file -- `[[dept.<slug>.entrypoints]]` in holon.toml. This is the lookup
    both `lint` and `capability doctor` must apply, or the two surfaces disagree about
    what "declared" means (they did: doctor reported entry-point-declared scripts as
    undeclared until 2026-12-08).

    KEYED BY DEPARTMENT, not by bare name: a bare stem let one script excuse a
    DIFFERENT script of the same name in another department's pool.

    A declaration counts whether or not the file exists: `schema.entrypoint` already
    reports a declaration naming a missing file, and excusing here too would hide the
    one finding while the other is read.
    """
    out: dict[str, set[str]] = {}
    try:
        entries = k.dept_entrypoints()
    except Exception:
        return out
    for e in entries:
        dept = e.get("dept")
        if not dept:
            continue
        names = out.setdefault(dept, set())
        # `path` is the script the declaration resolves to (`dept_entrypoints` already
        # skips an interpreter prefix), so its basename IS the name the walker compares.
        path = str(e.get("path") or "")
        if path:
            name = Path(path).name
            names.add(name)
            # a declaration may name an extensionless script (`bin/rotate`); the stem is
            # how that meets a walker reporting `rotate`
            names.add(Path(name).stem)
        for tok in e.get("argv") or []:
            tok = str(tok)
            if tok.endswith((".py", ".sh")):
                names.add(Path(tok).name)
    return out


# ── the registry, queryable (the dimension an agentic loop sorts on) ──────────
#
# Before these three functions the registry answered "what exists" and nothing else. A body
# that needed a route to publish had to read every `note` as prose, because the only fields a
# service carried were a command, an effect and a free-text note. Measured 2026-11-12: the
# live instance carried 38 declared services and 175 undeclared entry points across 70 trees,
# with no dimension to sort either set by — so "which route publishes, and which do I prefer?"
# was answerable only by a human reading the whole registry.
#
# `query` is the search: filter by kind, function, utility, owner, unit, effect, the department
# that may use it, or free text over the note; sort by any column. `one` is the show. `doctor`
# is the check that runs on a fleet interval rather than only at audit time.
#
# `architecture` is DERIVED, never stored: a capability in a `surface` unit is surface-layer,
# in an `external` unit is external, otherwise pool-layer. A stored architecture field would
# be a second source of truth for a fact the unit's category already owns — the drift class
# `bind.term` exists to prevent.

# where a department puts the things it RUNS (its own entry points)
_ENTRY_DIRS = ("bin", "scripts", "cron-jobs", "jobs", "automations")

_ARCHITECTURE = {"surface": "surface", "external": "external"}


def _architecture(category: str) -> str:
    return _ARCHITECTURE.get(category or "", "pool")


def query(k, kind: str = "", function: str = "", utility: str = "", unit: str = "",
          owner: str = "", effect: str = "", dept: str = "", text: str = "",
          sort: str = "function") -> list[dict]:
    """Search the registry. Every filter is an exact match except `text`, which is a substring
    over the note and the charter — the human's question turned into a filter."""
    where, params = ["1=1"], []
    for col, val in (("kind", kind), ("function", function), ("utility", utility),
                     ("u.slug", unit), ("u.owner", owner), ("effect", effect)):
        if val:
            where.append(f"{col}=?")
            params.append(val)
    if dept:
        # "*" is an org-wide surface: every department may use it
        where.append("(e.other=? OR e.other='*')")
        params.append(dept)
    if text:
        where.append("(s.note LIKE ? OR u.charter LIKE ? OR s.command LIKE ?)")
        params.extend([f"%{text}%"] * 3)
    order = {"function": "s.function, s.kind, u.slug", "kind": "s.kind, s.function, u.slug",
             "utility": "s.utility, s.function, u.slug", "unit": "u.slug, s.function, s.kind",
             "owner": "u.owner, s.function, u.slug", "command": "s.command, u.slug, s.function",
             "service": "s.service, u.slug, s.function"}.get(sort, "s.function, s.kind, u.slug")
    rows = k.wconn.execute(
        f"SELECT u.slug unit, u.category, u.charter, u.owner, s.*,"
        f" (SELECT group_concat(DISTINCT e2.other) FROM unit_edges e2"
        f"   WHERE e2.slug=u.slug AND e2.kind='pool') pooled_to"
        f" FROM unit_services s JOIN units u ON u.slug=s.slug"
        f" LEFT JOIN unit_edges e ON e.slug=u.slug AND e.kind='pool'"
        f" WHERE {' AND '.join(where)} GROUP BY u.slug, s.service ORDER BY {order}",
        params).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["architecture"] = _architecture(d.get("category"))
        d.pop("category", None)
        out.append(d)
    return out


def one(k, cid: str) -> dict | None:
    """one capability in full: `<unit>:<service>`, or by a command whose basename is unique."""
    if ":" in cid:
        unit, service = cid.split(":", 1)
    else:
        found = [r for r in query(k, unit=cid) if Path(r["command"].split()[0]).name == cid]
        if len(found) == 1:
            return found[0]
        found = [r for r in query(k) if r["service"] == cid]
        if len(found) == 1:
            return found[0]
        return None
    rows = query(k, unit=unit)
    for r in rows:
        if r["service"] == service:
            return r
    return None


def doctor(k) -> dict:
    """The capability layer's integrity, as one answer: what resolves, what has a closed fence,
    and — the direction every other check misses — what exists and nothing declares.

    `capability_problems` is lint's `bylaws.command` and `capability.undeclared`; `fence_problems`
    is lint's `bylaws.fence`. Both live in lint, and this is the same questions asked by a
    command a fleet runs, rather than only by an operator who remembered to ask.

    **THE IDS ARE LINT'S IDS, NOT A SECOND SET.** This emitted `route.dead`, `cap.undeclared` and
    `fence.open` while lint emitted `bylaws.command`, `capability.undeclared` and `bylaws.fence`
    for the same three findings from the same three functions. Measured 2026-11-15: 18
    undeclared capabilities appeared as `capability.undeclared` in `lint` and as
    `cap.undeclared` in `capability doctor`, identical file sets -- so an agent that grepped one
    command's output for the other's rule id found nothing, on the one finding that tells it a tool
    it needs is undeclared. Two names for one finding is two findings as far as any reader is
    concerned.
    """
    problems: list[dict] = []
    for p in command_problems(k.home):
        problems.append({"kind": "bylaws.command", "where": f"{p['slug']}:{p['service']}",
                         "message": f"its declared {p['key']} '{p['token']}' resolves to nothing "
                                    "here — every department pooling this unit is offered a route it cannot run"})
    dept_roots = [(str(r), d["slug"]) for d in k.org.depts()
                    for r in (k.scope(d["slug"]).get("roots") or [])]
    # THE SAME EXEMPTIONS LINT APPLIES. `undeclared_capabilities` knows unit service
    # commands and `bylaws/acknowledged/`, but a department's own
    # `[[dept.<slug>.entrypoints]]` declaration lives one layer up — lint filters on it
    # (`_dept_declared_scripts`) and this command did not, so `capability doctor` reported
    # scripts `holon lint` had already excused. Measured 2026-12-08 on the live instance:
    # 6 of 61 findings named an entry point the department had declared (the daily
    # `capability doctor` schedule's rc=1 was partly this). One finding, one answer — the
    # fleet gate and the lint must not disagree about what "declared" means.
    declared = dept_declared_scripts(k)
    for cap in undeclared_capabilities(k.home, k.config.get("capability", {}).get("roots") or [],
                                       dept_roots):
        if cap["name"] in declared.get(cap.get("dept") or "", set()):
            continue
        problems.append({"kind": "capability.undeclared", "where": cap["name"],
                         "message": (f"{cap.get('dept')} writes it and runs it, and no unit offers it"
                                     if cap.get("dept") else
                                     f"an executable in the declared capability root '{cap['root']}' "
                                     "that no unit offers")
                                    + " — an agent needing this route is told nothing"})
    known = {d["slug"] for d in k.org.depts()}
    for slug, u in load(k.home)[0].items():
        for d in u["pool_of"]:
            if d in known and not k.scope(d).get("commands") and not k.scope(d).get("act_commands"):
                problems.append({"kind": "bylaws.fence", "where": f"dept:{d}",
                                 "message": f"pools {slug} but lists no [scope] commands — an empty "
                                            "commands list means ungoverned"})
    return {"declared": k.wconn.execute("SELECT COUNT(*) FROM unit_services").fetchone()[0],
            "problems": problems}
