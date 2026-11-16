"""Phase 4 - retirements and cleanup.

Runs only after Phase 3 verification passes (hard constraint: additive first).

Order matters:
  1. descriptions      (non-destructive, but describes the post-migration state)
  2. Archive toggle    (create before moving anything)
  3. move legacy DBs   (State, Days, Weeks, Months, Quarters, Years -> Archive)
  4. prune relations   (Profile.Informs Goal, Synthesis.Spawns/Revises,
                        Trajectory.Generates Logs) - proven 0-populated first
  5. drop properties   (Profile legacy set)
  6. drop options      (Logbook legacy Type options, Synthesis old Priority scale)
  7. removals          (6 archived misfiled Atlas rows, the empty Context twin)
  8. Agent Spec page   (the shared dialect, written down)

Every step is checkpointed and idempotent.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import Checkpoint, get, patch, post, plain_text  # noqa: E402
import schema_ops as S  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
DESC = os.path.join(ROOT, "_kernel", "descriptions")
CKPT = os.path.join(ROOT, "_kernel", "checkpoints", "phase4.json")
LOG = os.path.join(ROOT, "_kernel", "phase4_log.txt")

DESCRIPTIONS = {
    "Logbook": "Logbook.txt", "Trajectory": "Trajectory.txt", "Profile": "Profile.txt",
    "Synthesis": "Synthesis.txt", "Atlas": "Atlas.txt", "Cadence": "Cadence.txt",
}
DEAD_RELATIONS = {
    "Profile": ["Informs Goal"],
    "Synthesis": ["Spawns", "Revises"],
    "Trajectory": ["Generates Logs"],
}
LEGACY_PROFILE_PROPS = ["Category", "Target Value", "Current Value", "Closes Gap For",
                         "Work", "Logs", "Knowledge"]
LEGACY_LOGBOOK_TYPE_OPTIONS = ["Financial", "Subjective", "Relational", "Systemic", "Strategic"]
LEGACY_SYNTH_PRIORITY_OPTIONS = ["Critical", "High", "Medium", "Low"]
LEGACY_DBS = ["State", "Days", "Weeks", "Months", "Quarters", "Years"]
MISFILED_ATLAS_ROWS = [
    "396c18ce-5aab-8135-883e-f62835d0b680", "396c18ce-5aab-81d1-a92b-f52d8dcd6447",
    "396c18ce-5aab-81ac-bf95-fc85fd9aedbe", "396c18ce-5aab-8131-a3ed-e1a37f2e7d8f",
    "396c18ce-5aab-81d1-8985-f410860ad432", "396c18ce-5aab-8191-8c13-ca81dbd46a49",
]

LINES = []


def say(*a):
    line = " ".join(str(x) for x in a)
    LINES.append(line)
    print(line, flush=True)


def drop_property_checked(dsid, label, prop, ckpt):
    """Remove a property; verify it is gone. Tries null-delete, then full-rewrite."""
    key = f"dropprop:{label}:{prop}"
    if ckpt.skip(key):
        say(f"  [skip] {label}.{prop}")
        return True
    schema = S.ds_schema(dsid)
    if prop not in schema.get("properties", {}):
        say(f"  [skip] {label}.{prop} already absent")
        ckpt.mark(key)
        return True
    ok = False
    try:
        resp = patch(f"/v1/data_sources/{dsid}", {"properties": {prop: None}})
        if prop not in resp.get("properties", {}):
            ok = True
            say(f"  [drop] {label}.{prop} via null-delete")
    except Exception as exc:  # noqa: BLE001
        say(f"  [warn] {label}.{prop} null-delete failed: {str(exc)[:140]}")
    if not ok:
        # Fallback: send the complete remaining property set.
        schema = S.ds_schema(dsid)
        props = {k: v for k, v in schema.get("properties", {}).items() if k != prop}
        try:
            resp = patch(f"/v1/data_sources/{dsid}", {"properties": props})
            ok = prop not in resp.get("properties", {})
            say(f"  [drop] {label}.{prop} via full-rewrite -> absent={ok}")
        except Exception as exc:  # noqa: BLE001
            say(f"  [FAIL] {label}.{prop} could not be dropped: {str(exc)[:200]}")
    if ok:
        ckpt.mark(key)
    return ok


def relation_is_empty(dsid, prop):
    """True when no row carries a value in the relation."""
    n = 0
    from notion_client import query_data_source
    for page in query_data_source(dsid, page_size=100):
        p = page.get("properties", {}).get(prop)
        if p and p.get("type") == "relation" and p.get("relation"):
            n += 1
    return n == 0, n


def main():
    ckpt = Checkpoint(CKPT)

    # ---------------------------------------------------------------- 1. descriptions
    say("## 1. Rewrite data-source descriptions")
    for label, fname in DESCRIPTIONS.items():
        key = f"desc:{label}"
        if ckpt.skip(key):
            say(f"  [skip] {label}")
            continue
        with open(os.path.join(DESC, fname), encoding="utf-8") as fh:
            text = fh.read()
        S.set_description(S.DB[label], text)
        ckpt.mark(key)

    # ---------------------------------------------------------------- 2. Archive toggle
    say("\n## 2. Archive toggle")
    archive_path = os.path.join(ROOT, "_kernel", "archive_toggle.json")
    if os.path.exists(archive_path):
        with open(archive_path, encoding="utf-8") as fh:
            archive_id = json.load(fh)["archive_toggle"]
        say(f"  [skip] Archive toggle already exists: {archive_id}")
    else:
        archive_id = S.ensure_archive_toggle()
        with open(archive_path, "w", encoding="utf-8") as fh:
            json.dump({"archive_toggle": archive_id}, fh, indent=1)

    # ---------------------------------------------------------------- 3. move legacy DBs
    say("\n## 3. Move legacy databases into the Archive toggle")
    for name in LEGACY_DBS:
        key = f"move:{name}"
        if ckpt.skip(key):
            say(f"  [skip] {name}")
            continue
        try:
            S.move_database(S.DB[name], {"type": "block_id", "block_id": archive_id})
            ckpt.mark(key)
        except Exception as exc:  # noqa: BLE001
            say(f"  [warn] {name} block_id parent rejected: {str(exc)[:160]}")
            say("        -> falling back to a page parent")
            try:
                page_id = S.create_page("Archive", "page_id", S.TOGGLES_PARENT)
                S.move_database(S.DB[name], {"type": "page_id", "page_id": page_id})
                ckpt.mark(key)
            except Exception as exc2:  # noqa: BLE001
                say(f"  [FAIL] {name} could not be archived: {str(exc2)[:200]}")

    # ---------------------------------------------------------------- 4. dead relations
    say("\n## 4. Prune dead relations")
    for label, props in DEAD_RELATIONS.items():
        for prop in props:
            key = f"rel:{label}:{prop}"
            if ckpt.skip(key):
                say(f"  [skip] {label}.{prop}")
                continue
            empty, n = relation_is_empty(S.DS[label], prop)
            if not empty:
                say(f"  [REFUSE] {label}.{prop} is populated on {n} rows - not dead, kept")
                continue
            say(f"  {label}.{prop}: verified 0 populated rows")
            drop_property_checked(S.DS[label], label, prop, ckpt)

    # ---------------------------------------------------------------- 5. legacy properties
    say("\n## 5. Drop legacy Profile properties")
    for prop in LEGACY_PROFILE_PROPS:
        drop_property_checked(S.DS["Profile"], "Profile", prop, ckpt)

    # ---------------------------------------------------------------- 6. legacy options
    say("\n## 6. Remove legacy select options")
    for opts in [("Logbook", "Type", LEGACY_LOGBOOK_TYPE_OPTIONS),
                 ("Synthesis", "Priority", LEGACY_SYNTH_PRIORITY_OPTIONS)]:
        label, prop, names = opts
        key = f"opts:{label}:{prop}"
        if ckpt.skip(key):
            say(f"  [skip] {label}.{prop}")
            continue
        counts = S.count_prop_values(S.DS[label], prop, "select")
        blocked = [nm for nm in names if counts.get(nm, 0) > 0]
        if blocked:
            say(f"  [REFUSE] {label}.{prop}: still populated {blocked}")
            continue
        current = S.option_list(S.ds_schema(S.DS[label]), prop, "select")
        keep = [o for o in current if o["name"] not in names]
        S.set_options(S.DS[label], prop, keep, "select")
        ckpt.mark(key)

    # ---------------------------------------------------------------- 7. approved removals
    say("\n## 7. Approved removals")
    for pid in MISFILED_ATLAS_ROWS:
        key = f"trash:atlas:{pid}"
        if ckpt.skip(key):
            continue
        S.trash_page(pid)
        ckpt.mark(key)
    key = "trash:context-twin"
    if not ckpt.skip(key):
        S.trash_database(S.DB["ContextTwin"])
        ckpt.mark(key)

    say("\n## Phase 4 complete")
    with open(LOG, "w", encoding="utf-8") as fh:
        fh.write("\n".join(LINES) + "\n")


if __name__ == "__main__":
    main()
