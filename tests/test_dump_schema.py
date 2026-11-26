"""The schema import tool's guards — the scrubbed half must be scrub-proof.

The Life-OS's property contract is what every agent and design record must be
checkable against, and before `tools/dump_schema.py` it existed in one place:
`_kernel/lifeos_schema.md`, gitignored, undated, and stale on four of eight stores
between 2026-11-17 and 2026-11-26 because nothing re-ran it. Promoting the script out
of `_kernel/` puts it in the tracked tree, which is exactly where `AGENTS.md`'s
instance-specifics law applies — so the tool is built to write two artefacts from one
read, and the tracked one cannot carry an id.

What is pinned:

- **the structural artefact carries no UUID and no workspace description.** This is the
  law, and it is the reason the artefact can be tracked at all. It is asserted on a
  schema built to be hostile: ids in every property, a description on every property, a
  relation whose target is a real id.
- a database the config does not name is **refused by name**, never read as zero rows —
  the silent-empty shape, where a missing store looks like an empty one.
- a relation names its twin or says ONE-WAY, so the architecture never loses the half
  that makes a relation dual.
- the row counts carry the date they were taken, because that is the one live figure in
  the artefact and the thing that already drifted once.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "tools" / "dump_schema.py"
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def load_tool():
    spec = importlib.util.spec_from_file_location("dump_schema", TOOL)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = load_tool()


def prop(name, kind="select", pid=None, options=(), description=None, target=None):
    """One property, shaped the way Notion answers, with an id in every one of them."""
    out = {"id": pid or f"{name[:4].lower()}-1111-2222-3333-444444444444", "type": kind,
           "description": [{"plain_text": description}] if description else []}
    if kind in ("select", "status"):
        out[kind] = {"options": [{"name": o} for o in options]}
        if kind == "status":
            out[kind]["default_option"] = options[0] if options else None
    if kind == "multi_select":
        out[kind] = {"options": [{"name": o} for o in options]}
    if kind == "relation":
        out["relation"] = {"data_source_id": target or "11111111-2222-3333-4444-555555555555"}
    return out


def a_schema():
    """Every trap at once: ids in property ids, a description on every property, a real
    relation target id, and a status with options."""
    return {
        "Name": prop("Name", "title", description="the row's own name in the workspace"),
        "Type": prop("Type", "select", options=("Domain", "Venture"),
                     description="what kind of area this is"),
        "Status": prop("Status", "status", options=("Draft", "Active", "Dormant"),
                       description="the row's lifecycle"),
        "Tags": prop("Tags", "multi_select", options=("a", "b")),
        "Work": prop("Work", "relation", target="38dc18ce-5aab-80a9-8913-000b1ef8286a",
                     description="the goals this area holds"),
    }


class TheStructuralArtefactIsScrubProof(unittest.TestCase):
    """`AGENTS.md`: instance specifics stay out of the repository, and a promoted script is
    where they would arrive. The structural half must be unable to carry one."""

    def test_no_uuid_reaches_the_tracked_artefact(self):
        text = M.structural(["Areas"], {"Areas": a_schema()}, {"Areas": 13}, "2026-11-26T00:00:00Z")
        self.assertEqual([], UUID.findall(text), text)

    def test_no_workspace_description_reaches_the_tracked_artefact(self):
        text = M.structural(["Areas"], {"Areas": a_schema()}, {"Areas": 13}, "2026-11-26T00:00:00Z")
        self.assertNotIn("what kind of area this is", text)
        self.assertNotIn("the row's own name in the workspace", text)

    def test_the_structure_that_must_survive_scrubbing_survives(self):
        text = M.structural(["Areas"], {"Areas": a_schema()}, {"Areas": 13}, "2026-11-26T00:00:00Z")
        self.assertIn("`Type` : select — Domain | Venture", text)
        self.assertIn("`Tags` : multi_select — a | b", text)
        self.assertIn("`Work` : relation", text)
        self.assertIn("`Status` : status", text)

    def test_the_row_count_carries_the_date_it_was_taken(self):
        text = M.structural(["Areas"], {"Areas": a_schema()}, {"Areas": 13}, "2026-11-26")
        self.assertIn("measurement taken 2026-11-26", text)
        self.assertIn("13 rows", text)


class AConfigurationNamesEveryDatabase(unittest.TestCase):
    """A store the config omits is a store that reads as empty, which is the silent-empty
    shape: the artifact looks complete and one of eight databases is simply gone."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="dump-schema-")
        self.cfg = Path(self.tmp) / "lifeos.json"

    def write(self, obj):
        self.cfg.write_text(json.dumps(obj), encoding="utf-8")
        return self.cfg

    def test_a_missing_database_is_refused_by_name(self):
        self.write({"data_sources": {"Areas": "822de34f-9d0f-417d-a1f6-91970e27251c"}})
        with self.assertRaises(SystemExit) as e:
            M.read_config(self.cfg)
        self.assertIn("Profile", str(e.exception), "it names what it refused, not a count")

    def test_a_complete_config_reads(self):
        full = {"data_sources": {lab: f"{i:08d}-1111-4111-8111-111111111111"
                                 for i, lab in enumerate(M.LABELS)}}
        self.write(full)
        self.assertEqual(len(M.read_config(self.cfg)), 8)

    def test_an_unreadable_config_is_refused_not_zero(self):
        self.cfg.write_text("{not json", encoding="utf-8")
        with self.assertRaises(SystemExit):
            M.read_config(self.cfg)


class ARelationNamesItsOtherHalf(unittest.TestCase):
    """A dual relation is two properties. An artifact that drops the twin's name loses the
    half that makes it dual — the defect class that retired `Logbook.Evidences`."""

    def test_a_twin_is_named(self):
        text = M.structural(["Areas"], {"Areas": a_schema()}, {"Areas": 13}, "2026-11-26")
        self.assertIn("dual: Trajectory.Area", text)

    def test_a_relation_with_no_twin_says_one_way(self):
        schema = {"Secret": prop("Secret", "relation")}
        text = M.structural(["Areas"], {"Areas": schema}, {"Areas": 1}, "2026-11-26")
        self.assertIn("ONE-WAY", text)
        self.assertNotIn("dual:", text)


class TheLiveArtefactIsTheOtherHalf(unittest.TestCase):
    """Instance state has to live somewhere; this pins that it is the *other* file, so a
    reader of the repository is never pointed at it as truth."""

    def test_the_live_artefact_keeps_the_ids_the_structural_one_strips(self):
        ids = {"Areas": "822de34f-9d0f-417d-a1f6-91970e27251c"}
        dbs = {"Areas": "7e744eab-3d08-4a4e-b0f6-f99de208103f"}
        text = M.live_lines(["Areas"], {"Areas": a_schema()}, dbs, ids, {"Areas": 13},
                            {"Areas": "desc"}, "2026-11-26")
        self.assertIn("822de34f", text)
        self.assertIn("7e744eab", text)
        self.assertIn("what kind of area this is", text, "the operator's own words live here")

    def test_its_default_path_is_the_ignored_one(self):
        self.assertIn("_kernel", str(M.DEFAULT_LIVE), "ids default to the gitignored tree")
        self.assertNotIn("_kernel", str(M.DEFAULT_STRUCTURAL))


class ATwinThatNoLongerResolvesIsAReportedDefect(unittest.TestCase):
    """A dual relation is two properties. `Logbook.Evidences` was retired and its twin
    `Trajectory.Logs` went with it, silently, because nothing checked the duality -- the
    ledger's own row for it. `TWINS` is hand-maintained knowledge, so it drifts, and the
    only thing that catches it is a check against the same read."""

    def build(self, twins, labels, schemas, ids):
        return M.twin_defects(labels, schemas, twins), ids

    def test_a_twin_naming_a_property_that_is_gone_is_reported(self):
        twins = {"Areas": {"Work": "Trajectory.Nonexistent"}}
        defects, _ = self.build(twins, ["Areas", "Trajectory"],
                                {"Areas": a_schema(), "Trajectory": {}}, {})
        self.assertTrue(any("Trajectory has no `Nonexistent`" in d for d in defects), defects)

    def test_a_twin_naming_a_database_that_is_not_read_is_reported(self):
        twins = {"Areas": {"Work": "Ghost.Area"}}
        defects, _ = self.build(twins, ["Areas"], {"Areas": a_schema()}, {})
        self.assertTrue(any("Ghost is not one of the databases" in d for d in defects), defects)

    def test_a_twin_whose_own_property_is_gone_is_reported(self):
        twins = {"Areas": {"Missing": "Trajectory.Area"}}
        defects, _ = self.build(twins, ["Areas", "Trajectory"],
                                {"Areas": a_schema(), "Trajectory": {}}, {})
        self.assertTrue(any("no such property" in d for d in defects), defects)

    def test_a_twin_that_resolves_is_quiet(self):
        twins = {"Areas": {"Work": "Trajectory.Area"}}
        defects, _ = self.build(twins, ["Areas", "Trajectory"],
                                {"Areas": a_schema(), "Trajectory": {"Area": prop("Area")}}, {})
        self.assertEqual([], defects)

    def test_the_relations_artefact_names_both_the_target_and_the_twin(self):
        ids = {"Areas": "822de34f-9d0f-417d-a1f6-91970e27251c",
               "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a"}
        text = M.relations(["Areas", "Trajectory"], {"Areas": a_schema(), "Trajectory": {}},
                           ids, M.TWINS)
        self.assertIn("`Work` → **Trajectory** — dual: `Trajectory.Area`", text)

    def test_the_relations_artefact_carries_no_id_either(self):
        ids = {"Areas": "822de34f-9d0f-417d-a1f6-91970e27251c",
               "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a"}
        text = M.relations(["Areas", "Trajectory"], {"Areas": a_schema(), "Trajectory": {}},
                           ids, M.TWINS)
        self.assertEqual([], UUID.findall(text), text)


class EveryConfiguredStoreIsActuallyRead(unittest.TestCase):
    """The first run of this tool read 8 of the 10 stores the config named: `read_stores` iterated
    a fixed LABELS tuple, so `Streams` and `Axes` were configured, present in the row counts'
    absence, and absent from every artefact. A guard over `store_labels` alone proves the
    computation, not the use -- and the defect was in the use."""

    def build(self, ids):
        read = []

        class Fake:
            def get(self, path):
                read.append(path)
                return {"properties": {"Name": prop("Name", "title")},
                        "parent": {"database_id": "dbdbdbdb-1111-4222-8333-444444444444"},
                        "description": []}
            def plain_text(self, x):
                return ""
            def query_data_source(self, ds_id, page_size=100):
                read.append(ds_id)
                return iter([])
        M.nc = Fake()
        try:
            schemas, dbs, rows, descs = M.read_stores(ids)
        finally:
            M.nc = __import__("tools.notion_client", fromlist=["x"])
        return read, schemas, rows

    def test_every_configured_store_reaches_the_api(self):
        ids = {lab: f"{i:08d}-1111-4111-8111-111111111111" for i, lab in enumerate(M.LABELS)}
        ids["Streams"] = "aaaa1111-2222-4333-8444-555555555555"
        read, schemas, rows = self.build(ids)
        self.assertIn("aaaa1111-2222-4333-8444-555555555555", read,
                      "a configured store must reach the API, not sit in the config unread")
        self.assertIn("Streams", schemas)
        self.assertIn("Streams", rows)


class AStoreTheConfigNamesIsRead(unittest.TestCase):
    """A configured store that is never read is silent in the exact way an empty store is: absent
    from every artefact. The first run of this tool did it -- the operator added Streams and Axes
    to the config and the row counts still showed eight."""

    def test_a_store_beyond_the_eight_is_read(self):
        ids = {lab: f"{i:08d}-1111-4111-8111-111111111111" for i, lab in enumerate(M.LABELS)}
        ids["Streams"] = "aaaa1111-2222-4333-8444-555555555555"
        self.assertIn("Streams", M.store_labels(ids))
        self.assertEqual(M.store_labels(ids)[:8], list(M.LABELS), "the eight keep their order")

    def test_the_eight_keep_their_order_when_nothing_else_is_named(self):
        ids = {lab: f"{i:08d}-1111-4111-8111-111111111111" for i, lab in enumerate(M.LABELS)}
        self.assertEqual(M.store_labels(ids), list(M.LABELS))


if __name__ == "__main__":
    unittest.main()