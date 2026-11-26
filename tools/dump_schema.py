"""Import the live Life-OS schema from Notion, as a scrub-safe structural reference.

The Life-OS's eight databases are an architecture with a property contract each: what
a property is called, what type it is, which options a select offers, where a relation
points and what its reverse twin is called. That contract is what every agent, tool and
design record must be checkable against -- and before this tool it existed in exactly
one place: `_kernel/lifeos_schema.md`, gitignored, undated, and stale on four of eight
stores (measured 2026-11-26: Trajectory 1076->1081, Logbook 7984->8008, Synthesis
365->377, Atlas 77->79) because an unowned file nobody re-ran.

This tool is the deterministic half of that. It writes TWO artefacts from one read:

* `--live` (default `.gitignore`d) -- the full dump: database ids, data-source ids,
  parent blocks, the workspace's own description text, property ids. Everything here is
  instance state, which `AGENTS.md` keeps out of the repository, so this path is never
  tracked and its default is under `_kernel/`.
* `--structural` (default tracked) -- the same schema with every UUID and every
  description stripped, plus the row count and the date it was taken.
* `--relations` (default tracked) -- the relation graph from the same read: which
  relations are dual, what each twin is called, which are one-way, and what each relation
  points at by label. `twin_defects` refuses a twin naming a property the read did not
  find, because a twin that no longer resolves is the `Logbook.Evidences`
  → `Trajectory.Logs` defect, and it was silent because nothing checked.

The relation graph (`TWINS`) is hand-maintained knowledge, not a measurement, and it
lives here so the structural artefact can say where a relation points and what it is
called on the other side.

    python3 tools/dump_schema.py --config lifeos.json
    python3 tools/dump_schema.py --config lifeos.json --structural docs/lifeos/SCHEMA.md
    python3 tools/dump_schema.py --init-config --lifeos-client <path>   # write the config
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
# The checkout root, not this directory: `tools/notion_client.py` is imported as
# `tools.notion_client`, and putting `tools/` itself on the path would make that
# import look for `tools/tools/`. It also works when the tool is run by path.
for _p in (str(ROOT), os.environ.get("PYTHONPATH", "")):
    if _p and _p not in sys.path:
        sys.path.insert(0, _p)
from tools import notion_client as nc  # noqa: E402  (the paced client, tracked)
DEFAULT_LIVE = ROOT / "_kernel" / "lifeos_schema.md"
DEFAULT_STRUCTURAL = ROOT / "docs" / "lifeos" / "SCHEMA.md"
DEFAULT_RELATIONS = ROOT / "docs" / "lifeos" / "RELATIONS.md"

# The eight databases, by the label every Life-OS document calls them. The ids are
# instance state and come from the config, never from this file.
LABELS = ("Areas", "Profile", "Trajectory", "Logbook",
          "Synthesis", "Atlas", "Cadence", "Skills")

# Every relation, by the label it is known under here and its twin name. Knowledge, not
# measurement: it is what the architecture says a relation's other half is called.
TWINS = {
    "Areas": {"Work": "Trajectory.Area", "Events": "Logbook.Area",
              "Knowledge": "Synthesis.Area", "Entities": "Atlas.Area",
              "Skills": "Skills.Area"},
    "Profile": {"Served By": "Trajectory.Serves",
                "Distilled From": "Synthesis.Condenses Into"},
    "Trajectory": {"Cycle": "Cadence.Planned Work", "Involves": "Atlas.Involved In",
                   "Parent": "Trajectory.Children", "Area": "Areas.Work",
                   "Serves": "Profile.Served By",
                   "Driven By": "Synthesis.Drives"},
    "Logbook": {"Involves": "Atlas.Subject Of", "Area": "Areas.Events"},
    "Synthesis": {"Condenses Into": "Profile.Distilled From",
                  "Drives": "Trajectory.Driven By", "Area": "Areas.Knowledge",
                  "Referenced In": "Atlas.Referenced In"},
    "Atlas": {"Involved In": "Trajectory.Involves", "Subject Of": "Logbook.Involves",
              "Referenced In": "Synthesis.Referenced In", "Area": "Areas.Entities"},
    "Cadence": {"Planned Work": "Trajectory.Cycle"},
    "Skills": {"Area": "Areas.Skills"},
}


def read_config(path: Path) -> dict:
    """The instance's data-source ids, by database label.

    Instance state never lives in the repository, so it arrives through a file the
    operator owns. A label the config does not carry is refused by name rather than
    skipped in silence: a missing database read as zero rows is the silent-empty shape.
    """
    try:
        cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SystemExit(f"dump_schema: cannot read {path}: {e}")
    ds = cfg.get("data_sources") or {}
    missing = [lab for lab in LABELS if not ds.get(lab)]
    if missing:
        raise SystemExit(f"dump_schema: {path} has no data_sources for {', '.join(missing)}")
    return ds


def read_lifeos_client(path: Path) -> dict:
    """Discover the ids from the Life-OS skill's own client, as `lifeos_capture` does."""
    client = Path(path)
    if not client.exists():
        raise SystemExit(f"dump_schema: no Life-OS client at {client}")
    namespace: dict = {}
    src = client.read_text(encoding="utf-8")
    exec(compile(src, str(client), "exec"), namespace)  # noqa: S102 - the operator's own client
    ids = {}
    for name, value in namespace.items():
        if name.upper() == name and isinstance(value, str) and value.count("-") == 4:
            ids[name] = value
    return {"data_sources": ids}


def _options(prop: dict, kind: str) -> str:
    opts = prop.get(kind, {}).get("options", [])
    if not opts:
        return ""
    return " | ".join(o.get("name", "?") for o in opts)


def _prop_extra(prop: dict, kind: str) -> str:
    """The type-specific half of a property line, with no id in it."""
    if kind in ("select", "status"):
        out = _options(prop, kind)
        if kind == "status":
            out += f" — default: {prop.get(kind, {}).get('default_option')}"
        return out
    if kind == "multi_select":
        return _options(prop, "multi_select")
    return ""


def structural_lines(label: str, schema: dict, twins: dict, rows, taken: str) -> list[str]:
    """The scrubbed artefact's body for one database.

    Every UUID and every description the workspace wrote about itself is left out: the
    architecture is what a property is called and what it can hold, not which workspace
    holds it. The test that pins this is the whole reason the structural artefact can be
    tracked at all.
    """
    out = [f"## {label} — {rows} rows, {len(schema)} properties", ""]
    for name, prop in sorted(schema.items()):
        kind = prop.get("type")
        extra = _prop_extra(prop, kind)
        if kind == "relation":
            twin = twins.get(name)
            out.append(f"- `{name}` : relation"
                       f"{' (dual: ' + twin + ')' if twin else ' (ONE-WAY)'}"
                       f"{(' — ' + extra) if extra else ''}")
        else:
            out.append(f"- `{name}` : {kind}" + (f" — {extra}" if extra else ""))
    out.append("")
    return out, taken


def relations(labels: list[str], schemas: dict, ids: dict, twins: dict) -> str:
    """The relation graph: which relations are dual, what each twin is called, which are
    one-way, and what each relation points at -- by label, never by id.

    `TWINS` is hand-maintained knowledge, and hand-maintained knowledge drifts without a
    check. The defect class is recorded in this repository's own ledger: retiring the
    Logbook's `Evidences` relation removed its twin `Trajectory.Logs` silently, hours later,
    because the duality was never checked. So this artefact is derived from the same read
    as the schema, and `twin_defects` (tested) refuses a twin that names a property no
    longer on the database it claims.
    """
    by_id = {v: k for k, v in ids.items()}
    out = ["# Life-OS relations — the graph, derived", "",
           "Generated by `tools/dump_schema.py` from the same read as `SCHEMA.md`. A dual",
           "relation is two properties on two databases that Notion keeps in step; a one-way",
           "relation is a pointer whose other end does not exist, so nothing on the target",
           "database knows it is being pointed at.",
           ""]
    for lab in labels:
        rels = [(name, prop) for name, prop in sorted(schemas[lab].items())
                if prop.get("type") == "relation"]
        if not rels:
            continue
        out.append(f"## {lab}")
        out.append("")
        for name, prop in rels:
            target_id = prop.get("relation", {}).get("data_source_id", "")
            target = by_id.get(target_id)
            if target is None:
                # A relation leaving the eight databases is a real finding, not an
                # unknown. `?` is the silent-empty shape: a reader cannot tell a target
                # outside the corpus from a target the read lost.
                target = f"(not read: {str(target_id)[:8]}…)"
            twin = twins.get(lab, {}).get(name)
            if twin:
                out.append(f"- `{name}` → **{target}** — dual: `{twin}`")
            else:
                out.append(f"- `{name}` → **{target}** — **ONE-WAY**")
        out.append("")
    defects = twin_defects(labels, schemas, twins)
    if defects:
        out += ["## A twin that no longer resolves", "",
                "Each of these names a property the read did not find on the database it",
                "claims. They are the half of a dual relation that has been retired or",
                "renamed, and the ledger records what that costs when nobody checks."] + \
               [f"- {d}" for d in defects] + [""]
    return "\n".join(out) + "\n"


def twin_defects(labels: list[str], schemas: dict, twins: dict) -> list[str]:
    """A twin naming a property or database that this read did not find.

    Knowledge that is not checked is knowledge that has already drifted. A twin that no
    longer resolves is a dual relation with half its meaning gone, which is the shape of
    the `Logbook.Evidences` → `Trajectory.Logs` defect.
    """
    out: list[str] = []
    for lab, row in twins.items():
        if lab not in labels:
            out.append(f"{lab}: not one of the eight databases read ({', '.join(labels)})")
            continue
        for name, twin in row.items():
            if name not in schemas[lab]:
                out.append(f"{lab}.{name}: the TWINS map names it, the schema has no such property")
                continue
            db, _, prop = twin.partition(".")
            if db not in labels:
                out.append(f"{lab}.{name} → {twin}: {db} is not one of the eight databases")
            elif prop and prop not in schemas[db]:
                out.append(f"{lab}.{name} → {twin}: {db} has no `{prop}` property")
    return out


def structural(labels: list[str], schemas: dict, rows: dict, taken: str) -> str:
    """The whole tracked artefact: a header naming what it is and when it was taken."""
    lines = ["# Life-OS schema — the structural reference", "",
             "Generated by `tools/dump_schema.py` from the live Notion API, scrubbed of every",
             "instance id and every description the workspace wrote about itself. This is the",
             "architecture: what each database's properties are called, what type each is, which",
             "options a select offers, and where each relation points and what its twin is called.",
             "",
             f"**Row counts are a measurement taken {taken}** — they drift (four of eight stores",
             "moved between 2026-11-17 and 2026-11-26), and a stale count is a reader deciding on a",
             "number that is not there. The counts are the only live figure in this file; everything",
             "else is the contract.",
             ""]
    for lab in labels:
        body, _ = structural_lines(lab, schemas[lab], TWINS.get(lab, {}), rows[lab], taken)
        lines.extend(body)
    return "\n".join(lines) + "\n"


def live_lines(labels: list[str], schemas: dict, dbs: dict, ds: dict, rows: dict,
               descriptions: dict, taken: str) -> str:
    """The full dump: ids, parents, property ids and the workspace's own descriptions.

    Instance state, so its default path is gitignored and nothing in the repository
    points at it as truth.
    """
    lines = ["# Life-OS live schema — the full dump", "",
             f"Generated {taken} by `tools/dump_schema.py`. Database ids, data-source ids, parent",
             "blocks, property ids and the workspace's own descriptions are all instance state:",
             "they belong in `$HOLON_HOME`, not the repository. The structural artefact is the",
             "tracked half of this read.", ""]
    for lab in labels:
        schema = schemas[lab]
        lines.append(f"## {lab} — {rows[lab]} rows, {len(schema)} properties")
        lines.append("")
        lines.append(f"- Database id: `{dbs[lab]}`")
        lines.append(f"- Data source id: `{ds[lab]}`")
        lines.append(f"- Description: {len(descriptions[lab])} characters")
        lines.append("")
        for name, prop in sorted(schema.items()):
            kind = prop.get("type")
            extra = _prop_extra(prop, kind)
            if kind == "relation":
                rel = prop.get("relation", {})
                target = rel.get("data_source_id", "")
                twin = TWINS.get(lab, {}).get(name, "-")
                extra = f" — -> {str(target)[:8]}…"
                extra += f" (dual: {twin})" if twin != "-" else " (ONE-WAY)"
            pdesc = nc.plain_text(prop.get("description"))
            line = f"- `{name}` : {kind}  `{prop.get('id')}`{extra}"
            if pdesc:
                line += f"\n    - {pdesc}"
            lines.append(line)
        lines.append("")
    return "\n".join(lines) + "\n"


def store_labels(ids: dict) -> list[str]:
    """The labels to read: the eight canonic ones in order, then whatever else the config names.

    A store the operator adds to the config must be READ. Iterating a fixed tuple instead would
    leave it configured and unread, which reads from the output exactly like a store with nothing
    in it: absent from every artefact, and silent.
    """
    return list(LABELS) + [k for k in ids if k not in LABELS]


def read_stores(ids: dict) -> tuple[dict, dict, dict, dict]:
    """One paced read of every configured data source: schema, database id, rows, description."""
    schemas, dbs, rows, descs = {}, {}, {}, {}
    for lab in store_labels(ids):
        ds = ids[lab]
        source = nc.get(f"/v1/data_sources/{ds}")
        schemas[lab] = source.get("properties", {})
        dbs[lab] = (source.get("parent") or {}).get("database_id", "")
        descs[lab] = nc.plain_text(source.get("description"))
        rows[lab] = sum(1 for _ in nc.query_data_source(ds, page_size=100))
    return schemas, dbs, rows, descs


def write(path: Path, text: str) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return len(text.splitlines())


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="dump_schema", description=__doc__.splitlines()[0])
    p.add_argument("--config", type=Path, help="json with data_sources: {label: data-source id}")
    p.add_argument("--init-config", action="store_true",
                   help="write the config from the Life-OS skill's client and exit")
    p.add_argument("--lifeos-client", type=Path, default=None,
                   help="path to lifeos_client.py for --init-config")
    p.add_argument("--config-out", type=Path, default=Path("lifeos.json"))
    p.add_argument("--live", type=Path, default=DEFAULT_LIVE,
                   help="the full dump, instance state, default gitignored")
    p.add_argument("--structural", type=Path, default=DEFAULT_STRUCTURAL,
                   help="the scrubbed artefact, tracked")
    p.add_argument("--relations", type=Path, default=DEFAULT_RELATIONS,
                   help="the relation graph, derived from the same read")
    p.add_argument("--no-live", action="store_true", help="write only the tracked artefacts")
    a = p.parse_args(argv)

    if a.init_config:
        if not a.lifeos_client:
            p.error("--init-config needs --lifeos-client <path>")
        cfg = read_lifeos_client(a.lifeos_client)
        a.config_out.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {a.config_out} ({len(cfg['data_sources'])} data sources)")
        return 0
    if not a.config:
        p.error("--config is required (the data-source ids are instance state, not a default)")

    ids = read_config(a.config)
    taken = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    schemas, dbs, rows, descs = read_stores(ids)
    labels = store_labels(ids)
    if not a.no_live:
        n = write(a.live, live_lines(labels, schemas, dbs, ids, rows, descs, taken))
        print(f"wrote {a.live} ({n} lines) — instance state, never tracked")
    n = write(a.structural, structural(labels, schemas, rows, taken))
    print(f"wrote {a.structural} ({n} lines) — the tracked schema")
    m = write(a.relations, relations(labels, schemas, ids, TWINS))
    print(f"wrote {a.relations} ({m} lines) — the relation graph")
    print(f"row counts: {rows}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())