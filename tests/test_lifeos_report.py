"""The weekly report: a read-only projection over stores that are already full.

The thesis (`docs/design/2026-11-25-the-operational-thesis.md`) says the Life-OS is missing
*transit*, not components. A report is the cheapest transit there is — it reads every store and
writes none — so the guards here are about the two ways such a renderer lies:

  1. it reports a store it did not read (an empty section that looks like a zero), and
  2. it writes to the thing it reports on.

Every test plants a fact in a fake store and asserts the fact reaches the output, or plants a
failure and asserts the failure is named on the face of the report rather than swallowed.
"""

import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import lifeos_report as lr  # noqa: E402

# a Monday: the report's week runs Monday..Sunday
MONDAY = dt.date(2026, 11, 23)


def page(name: str, *, type=None, status=None, date=None, number=None, rich=None, rel=None,
         selects=None, dates=None, numbers=None) -> dict:
    """A Notion page in the shape the report reads. Only the properties a test names are set."""
    props: dict = {"Name": {"type": "title", "title": [{"plain_text": name}]}}
    for k, v in (selects or {}).items():
        props[k] = {"type": "select", "select": {"name": v}}
    for k, v in (dates or {}).items():
        props[k] = {"type": "date", "date": {"start": v}}
    if type is not None:
        props["Type"] = {"type": "select", "select": {"name": type}}
    if status is not None:
        props["Status"] = {"type": "status", "status": {"name": status}}
    if date is not None:
        props["Date"] = {"type": "date", "date": {"start": date}}
    if number is not None:
        props["Value"] = {"type": "number", "number": number}
        props["Current Stage"] = {"type": "number", "number": number}
    for k, v in (numbers or {}).items():
        props[k] = {"type": "number", "number": v}
    if rich is not None:
        props["Key"] = {"type": "rich_text", "rich_text": [{"plain_text": rich}]}
    for r in rel or []:
        props[r] = {"type": "relation", "relation": [{"id": "rel-1"}]}
    return {"id": props["Name"]["title"][0]["plain_text"], "properties": props}


class FakeNotion:
    """Records every call so a test can prove the report never mutated anything."""

    def __init__(self, data: dict, fail: set | None = None):
        self.data = data
        self.fail = fail or set()
        self.calls: list[tuple] = []

    def query(self, data_source: str, **kw):
        self.calls.append(("query", data_source))
        if data_source in self.fail:
            raise lr.NotionError(404, "object_not_found", f"/v1/data_sources/{data_source}/query")
        return self.data.get(data_source, [])


CFG = {
    "data_sources": {
        "logbook": "ds-log",
        "trajectory": "ds-traj",
        "synthesis": "ds-syn",
        "cadence": "ds-cad",
        "atlas": "ds-atlas",
        "skills": "ds-skill",
        "profile": "ds-profile",
        "areas": "ds-areas",
    }
}


def genome(root: Path, telos_state: str = "stated") -> None:
    (root / "telos").mkdir(parents=True)
    (root / "telos" / "TL-0001.md").write_text(
        f"---\nid: \"TL-0001\"\nkind: \"telos\"\nstate: \"{telos_state}\"\n---\n\n# Systemic impact\n",
        encoding="utf-8",
    )
    (root / "axes").mkdir()
    (root / "axes" / "AX-001.md").write_text(
        "---\nid: \"AX-001\"\nkind: \"axis\"\nstate: \"current\"\nname: \"Psychological\"\n"
        "lifeos_key: \"axis-psychological\"\n---\n",
        encoding="utf-8",
    )
    (root / "initiatives").mkdir()
    (root / "initiatives" / "IN-001.md").write_text(
        "---\nid: \"IN-001\"\nkind: \"initiative\"\nstate: \"chartered\"\ntitle: \"Get 10k Cashflow\"\n"
        "lifeos_key: \"traj-get-10k-cashflow-per-month\"\n"
        "axis: \"axis-social\"\nnext_rung: \"12\"\n---\n",
        encoding="utf-8",
    )
    # IN-002 deliberately carries no lifeos_key: the impact-leg case (Q2), where the root's name is
    # the operator's and the report must say "no Life-OS row yet" rather than invent one.
    (root / "initiatives" / "IN-002.md").write_text(
        "---\nid: \"IN-002\"\nkind: \"initiative\"\nstate: \"proposed\"\ntitle: \"Impact leg\"\n"
        "axis: \"axis-material-systemic\"\n---\n",
        encoding="utf-8",
    )
    (root / "vectors").mkdir()
    (root / "vectors" / "VC-001.md").write_text(
        "---\nid: \"VC-001\"\nkind: \"vector\"\nstate: \"named\"\ntitle: \"Capital\"\n"
        "standing: \"unknown\"\n---\n",
        encoding="utf-8",
    )


def reading(key: str, summary: str, direction: str | None = None) -> dict:
    """A filed Synthesis reading: the Key is the contract, the Summary carries `dimension=`."""
    props = {"Name": {"type": "title", "title": [{"plain_text": key}]},
             "Key": {"type": "rich_text", "rich_text": [{"plain_text": key}]},
             "Summary": {"type": "rich_text", "rich_text": [{"plain_text": summary}]}}
    if direction is not None:
        props["Direction"] = {"type": "select", "select": {"name": direction}}
    return {"properties": props}


class ReportCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="lifeos-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.base = self.tmp
        self.root = self.base / "goal-pipeline"
        genome(self.root)

    def report(self, data: dict, fail: set | None = None, cfg: dict | None = None):
        n = FakeNotion(data, fail)
        r = lr.collect(cfg or CFG, n, str(self.root), MONDAY)
        return r, n


class TheWeekIsTheWeek(ReportCase):
    def test_a_row_planted_inside_the_week_is_counted(self):
        r, _ = self.report({"ds-log": [page("Meditation", type="Mind", date="2026-11-24", number=20)]})
        self.assertEqual(r["logbook"]["in_week"], 1)
        self.assertEqual(r["logbook"]["numeric_in_week"], 1)

    def test_a_row_outside_the_week_is_total_but_not_this_week(self):
        r, _ = self.report({"ds-log": [page("Old", type="Mind", date="2026-11-01", number=5)]})
        self.assertEqual(r["logbook"]["total"], 1)
        self.assertEqual(r["logbook"]["in_week"], 0)

    def test_the_week_runs_monday_to_sunday(self):
        self.assertEqual(lr._week_bounds(MONDAY), (MONDAY, MONDAY + dt.timedelta(days=6)))
        sunday = MONDAY + dt.timedelta(days=6)
        self.assertEqual(lr._week_bounds(sunday)[0], MONDAY)
        # the next Monday belongs to the NEXT week, not this one
        self.assertEqual(lr._week_bounds(MONDAY + dt.timedelta(days=7))[0], MONDAY + dt.timedelta(days=7))


class TheReportNamesWhatItCouldNotRead(ReportCase):
    def test_a_store_that_raises_is_a_gap_not_an_empty_section(self):
        r, _ = self.report({}, fail={"ds-atlas"})
        self.assertTrue(any("atlas" in g for g in r["gaps"]), r["gaps"])
        self.assertIn("assets", r)  # the section is still there

    def test_a_config_with_no_data_source_names_the_store(self):
        r, _ = self.report({}, cfg={"data_sources": {"logbook": "ds-log"}})
        for store in ("trajectory", "synthesis", "cadence", "atlas", "skills"):
            self.assertTrue(any(store in g for g in r["gaps"]), f"{store} not named in {r['gaps']}")

    def test_the_footer_prints_the_gaps(self):
        r, _ = self.report({}, fail={"ds-cad"})
        text = lr.render(r)
        self.assertIn("Not read", text)
        self.assertIn("cadence", text)


class TheReportOnlyReads(ReportCase):
    def test_every_call_is_a_query(self):
        data = {k: [] for k in CFG["data_sources"].values()}
        _, n = self.report(data)
        self.assertTrue(n.calls)
        for kind, _ in n.calls:
            self.assertEqual(kind, "query", "the report must never mutate a store")

    def test_the_script_source_carries_no_instance_state(self):
        src = (ROOT / "scripts" / "lifeos_report.py").read_text(encoding="utf-8")
        # AGENTS.md: hosts, ids and keys stay out of the repo. A UUID is an instance id.
        import re
        self.assertIsNone(re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", src))
        self.assertNotIn("/home/", src)


class TheGenomeIsRead(ReportCase):
    def test_the_telos_state_reaches_the_report(self):
        r, _ = self.report({})
        self.assertEqual(r["genome"]["telos"][0]["state"], "stated")
        self.assertIn("[stated]", lr.render(r))

    def test_a_stage_goal_is_counted_from_the_initiative_fields(self):
        r, _ = self.report({})
        text = lr.render(r)
        self.assertIn("stage-goals  1", text)

    def test_a_missing_genome_root_is_empty_not_a_crash(self):
        r = lr.collect(CFG, FakeNotion({}), str(self.base / "nope"), MONDAY)
        self.assertEqual(r["genome"]["telos"], [])


class TheAssetsAreNamedNotCounted(ReportCase):
    """Wave 4: three asset stores were measured full and unread. A count is not a use."""

    def test_a_person_due_for_reconnect_is_named(self):
        r, _ = self.report({"ds-atlas": [page("Asha", type="Person",
                                             selects={"Strategic Value": "High", "Touch Every": "Quarter"},
                                             dates={"Reconnect By": "2026-11-20"})]})
        self.assertEqual(r["assets"]["due_people"], 1)
        self.assertEqual(r["assets"]["due"][0]["name"], "Asha")
        self.assertIn("Asha", lr.render(r))

    def test_a_person_not_due_is_not_named(self):
        r, _ = self.report({"ds-atlas": [page("Asha", type="Person",
                                             dates={"Reconnect By": "2027-06-01"})]})
        self.assertEqual(r["assets"]["due"], [])

    def test_a_skill_i_own_is_named(self):
        r, _ = self.report({"ds-skill": [page("Grant writing", type="Skill",
                                             selects={"Owner": "Me"})]})
        self.assertEqual([s["name"] for s in r["assets"]["skills"]], ["Grant writing"])
        self.assertIn("Grant writing", lr.render(r))

    def test_an_applied_note_is_named(self):
        r, _ = self.report({"ds-syn": [page("Weekly reading 42", type="Weekly reading",
                                            status="Applied")]})
        self.assertEqual(r["synthesis"]["applied"], ["Weekly reading 42"])
        self.assertIn("Weekly reading 42", lr.render(r))


class TheFiledReadingsAreWhatTheLensReads(ReportCase):
    """Wave 3's repo half: the lens reads filed Synthesis rows, not the raw Logbook.

    Measured 2026-11-25: 376 rows whose Key starts `syn-`, 365 of them ordinary notes whose TITLE
    begins "syn…". A count by prefix is wrong by 30x, and a reading with no Direction is
    `un-attested` — a different thing from a neutral one, and never a zero.
    """

    def test_a_filed_reading_is_counted_by_dimension_and_week(self):
        r, _ = self.report({"ds-syn": [
            reading("syn-2026-W44-mind", "2026-W44 · mind — 1 entries\ndimension=mind; entries=1"),
            reading("syn-2026-W43-body", "2026-W43 · body\ndimension=body; entries=2"),
        ]})
        self.assertEqual(r["synthesis"]["filed"], 2)
        self.assertEqual(r["synthesis"]["filed_by_dimension"], {"body": 1, "mind": 1})
        self.assertEqual(r["synthesis"]["filed_by_week"], {"2026-W43": 1, "2026-W44": 1})

    def test_a_note_whose_title_starts_syn_is_a_collision_not_a_reading(self):
        r, _ = self.report({"ds-syn": [
            reading("syn-abliterated-notes", "Abliterated Notes"),
            reading("syn-2026-W44-mind", "dimension=mind; entries=1"),
        ]})
        self.assertEqual(r["synthesis"]["filed"], 1)
        self.assertEqual(r["synthesis"]["prefix_collisions"], 1)
        self.assertIn("collisions   1", lr.render(r))

    def test_a_reading_with_no_direction_is_unattested_and_the_report_says_so(self):
        r, _ = self.report({"ds-syn": [
            reading("syn-2026-W44-mind", "dimension=mind; entries=1"),
        ]})
        self.assertEqual(r["synthesis"]["attested"], 0)
        self.assertIn("every reading is un-attested", lr.render(r))

    def test_a_direction_is_read_from_the_property(self):
        r, _ = self.report({"ds-syn": [
            reading("syn-2026-W44-mind", "dimension=mind; entries=1", direction="rising"),
        ]})
        self.assertEqual(r["synthesis"]["attested"], 1)


class TheDimensionIsAFormulaNotAColumn(ReportCase):
    """MEASURED 2026-11-25: `Logbook.Dimension` is a formula over `Type`.

    The first survey read the property list with a select/status/rich_text/number/relation reader,
    saw no `Dimension`, and concluded the Logbook had no canonical dimension. It has one — the
    reader was blind. This guard is the reader's half of that correction.
    """

    def row(self, type_name, dimension):
        return {"properties": {
            "Name": {"type": "title", "title": [{"plain_text": "x"}]},
            "Type": {"type": "select", "select": {"name": type_name}},
            "Dimension": {"type": "formula", "formula": {"type": "string", "string": dimension}},
            "Date": {"type": "date", "date": {"start": "2026-11-24"}},
        }}

    def test_the_formula_value_is_read(self):
        r, _ = self.report({"ds-log": [self.row("Mind", "mind"), self.row("Interaction", "social")]})
        self.assertEqual(r["logbook"]["by_dimension"], {"mind": 1, "social": 1})

    def test_a_formula_is_not_mistaken_for_an_absent_property(self):
        r, _ = self.report({"ds-log": [self.row("Diet", "body")]})
        self.assertIn("body", r["logbook"]["by_dimension"])
        self.assertIn("by dimension", lr.render(r))


class ActiveMeansCommitted(ReportCase):
    """`Active` carries a Cycle; a goal naming no period gets none and is listed, not guessed.

    `Cycle` is a RELATION, so a select/status reader reports every row as having none — a first
    pass over the verifier's real "4 of 83" produced 31 false positives. This guard pins the
    relation-aware read and the list-not-edit rule.
    """

    def row(self, name, type_name, cycle=None):
        props = {"Name": {"type": "title", "title": [{"plain_text": name}]},
                 "Type": {"type": "select", "select": {"name": type_name}},
                 "Status": {"type": "status", "status": {"name": "Active"}}}
        if cycle:
            props["Cycle"] = {"type": "relation", "relation": [{"id": cycle}]}
        else:
            props["Cycle"] = {"type": "relation", "relation": []}
        return {"properties": props}

    def test_an_active_row_with_no_cycle_is_listed(self):
        r, _ = self.report({"ds-traj": [self.row("Physical axis: heal the substrate", "Goal")]})
        self.assertEqual(len(r["trajectory"]["active_without_cycle"]), 1)
        self.assertIn("listed for the Chair", lr.render(r))

    def test_an_active_row_with_a_cycle_is_not_listed(self):
        r, _ = self.report({"ds-traj": [self.row("A task", "Task", cycle="cy-1")]})
        self.assertEqual(r["trajectory"]["active_without_cycle"], [])


class TheReviewQueuesAreCountedFromRows(ReportCase):
    """The Home page's Inbox / Due / Reconnect / Review-due are VIEW filters.

    A filter is opaque to the API: querying the view's data source returns the whole store — measured
    1,080 rows for "Inbox" and 79 for "Reconnect Today". So the queues are recomputed from rows, and
    the report says it did rather than implying it read the view.
    """

    def test_the_inbox_is_the_rows_with_status_inbox(self):
        r, _ = self.report({"ds-traj": [page("A task", type="Task", status="Inbox"),
                                        page("Active work", type="Task", status="Active")]})
        self.assertEqual([x["name"] for x in r["trajectory"]["inbox"]], ["A task"])
        self.assertIn("inbox", lr.render(r))

    def test_due_this_week_is_the_rows_due_inside_the_week(self):
        r, _ = self.report({"ds-traj": [
            page("Due now", type="Task", status="Active", dates={"Due": "2026-11-24"}),
            page("Due later", type="Task", status="Active", dates={"Due": "2027-01-10"})]})
        self.assertEqual([x["name"] for x in r["trajectory"]["due_this_week"]], ["Due now"])

    def test_the_report_says_the_filter_is_opaque(self):
        r, _ = self.report({})
        self.assertIn("opaque to the API", lr.render(r))


class TheJoinIsMeasuredNotAssumed(ReportCase):
    """`genome.initiative.lifeos_key == Trajectory.Key` is the one relation between the systems.

    The boundary record's law: the joins are keys, not writes. A key that resolves to nothing is
    the failure this section exists to make visible — measured 2026-11-25, five of six resolve and
    IN-005 has no key, correctly, because it is the impact leg and Q2 is the operator's.
    """

    def test_a_key_that_resolves_names_the_trajectory_status(self):
        r, _ = self.report({"ds-traj": [page("Cashflow", type="Goal", status="Active",
                                            rich="traj-get-10k-cashflow-per-month")]})
        j = next(x for x in r["trajectory"]["join"] if x["id"] == "IN-001")
        self.assertTrue(j["resolves"])
        self.assertEqual(j["status"], "Active")

    def test_a_key_with_no_row_is_shown_as_no_row(self):
        r, _ = self.report({"ds-traj": []})
        j = next(x for x in r["trajectory"]["join"] if x["id"] == "IN-001")
        self.assertFalse(j["resolves"])
        self.assertIn("NO ROW", lr.render(r))

    def test_an_initiative_with_no_key_says_so(self):
        r, _ = self.report({"ds-traj": []})
        self.assertIn("no Life-OS row yet", lr.render(r))


class TheLadderIsTwoCasesNotOne(ReportCase):
    """Parent is containment; Anchor is purpose. The Spec's rule makes them independent.

    Measured 2026-11-25: 0 rows sit under a wrong parent type, and 7 `Content` rows have no Campaign
    — the only case the matrix forbids. A reader that conflates "no parent" with "wrong parent"
    reports 50 defects, half of them the system working.
    """

    def task(self, name, type_name, parent_type=None):
        props = {"Name": {"type": "title", "title": [{"plain_text": name}]},
                 "Status": {"type": "status", "status": {"name": "Active"}},
                 "Type": {"type": "select", "select": {"name": type_name}},
                 "Parent": {"type": "relation", "relation": []}}
        return {"properties": props}

    def test_a_content_row_with_no_campaign_is_reported(self):
        r, _ = self.report({"ds-traj": [self.task("A draft", "Content")]})
        self.assertEqual(r["trajectory"]["unparented_content"], ["A draft"])

    def test_a_task_under_a_parent_of_the_wrong_type_is_reported(self):
        """The matrix is carried per Type option's own description; this is the case it forbids."""
        r, _ = self.report({"ds-traj": [self.task("A Task under an Artifact", "Task"),
                                        self.task("A Goal", "Goal")]})
        # the fixture has no Parent relation, so plant one directly
        r = None
        pages = {"ds-traj": [self.task("A Task under an Artifact", "Task"), self.task("A Goal", "Goal")]}
        for p in pages["ds-traj"]:
            p["id"] = "p-" + p["properties"]["Name"]["title"][0]["plain_text"]
        pages["ds-traj"][0]["properties"]["Parent"] = {
            "type": "relation", "relation": [{"id": "p-A Task under an Artifact"}]}
        r, _ = self.report(pages)
        self.assertEqual(len(r["trajectory"]["ladder_wrong"]), 1, r["trajectory"]["ladder_wrong"])
        self.assertIn("illegal parent type", lr.render(r))

    def test_a_task_with_no_parent_is_not_a_defect(self):
        r, _ = self.report({"ds-traj": [self.task("A standalone task", "Task")]})
        self.assertEqual(r["trajectory"]["ladder_wrong"], [])
        self.assertEqual(r["trajectory"]["unparented_content"], [])


class TheDirectionIsThisQuartersFocus(ReportCase):
    """The review's step 3: open this quarter's goals and read Current.

    MEASURED: Cadence has NO `Focus` property -- the relation is `Planned Work` (-> Trajectory), and
    Q4 2026 carries 25 rows on it. The Agent Spec's "Focus relation" names a field that does not
    exist, so a reader that trusted the sentence called the whole chain empty.

    The Agent Spec also forbids an agent writing a `Current` on someone else's goal, so this reports
    and never invents.
    """

    def quarter(self, name, start, end, focus=()):
        return {"id": "q-" + name, "properties": {
            "Name": {"type": "title", "title": [{"plain_text": name}]},
            "Type": {"type": "select", "select": {"name": "Quarter"}},
            "Dates": {"type": "date", "date": {"start": start, "end": end}},
            "Planned Work": {"type": "relation", "relation": [{"id": f"goal-{i}"} for i in focus]},
        }}

    def goal(self, name, current=None, target=None):
        props = {"Name": {"type": "title", "title": [{"plain_text": name}]},
                 "Type": {"type": "select", "select": {"name": "Goal"}},
                 "Status": {"type": "status", "status": {"name": "Active"}}}
        if current is not None:
            props["Current"] = {"type": "number", "number": current}
        if target is not None:
            props["Target"] = {"type": "number", "number": target}
        return {"id": "goal-" + name, "properties": props}

    def test_the_focus_goals_are_named_with_their_numbers(self):
        r, _ = self.report({"ds-cad": [self.quarter("Q4 2026", "2026-10-01", "2026-12-31", ["Cash"])],
                            "ds-traj": [self.goal("Cash", current=7, target=10)]})
        self.assertEqual(r["trajectory"]["direction"]["quarter"], "Q4 2026")
        self.assertEqual(len(r["trajectory"]["direction"]["focus"]), 1)
        self.assertEqual(r["trajectory"]["direction"]["focus"][0]["current"], 7)
        self.assertIn("Cash 7/10", lr.render(r))

    def test_a_quarter_with_nothing_focused_says_so(self):
        r, _ = self.report({"ds-cad": [self.quarter("Q4 2026", "2026-10-01", "2026-12-31")],
                            "ds-traj": []})
        self.assertEqual(r["trajectory"]["direction"]["focus"], [])
        self.assertIn("nothing is focused this quarter", lr.render(r))

    def test_active_goals_are_named_as_candidates(self):
        r, _ = self.report({"ds-traj": [self.goal("Cash", current=1),
                                        page("A mere task", type="Task", status="Active")]})
        names = [c["name"] for c in r["trajectory"]["direction"]["candidates"]]
        self.assertEqual(names, ["Cash"], "only Goals are candidates, never Tasks")
        self.assertIn("pick up to three for Focus", lr.render(r))

    def test_measurable_is_split_from_measured(self):
        """MEASURED: 15 Goals have a Target and no Current -- ready for the review to measure.
        "0 of 53" alone tells the operator nothing to do."""
        r, _ = self.report({"ds-traj": [
            page("Ready one", type="Goal", status="Active", numbers={"Target": 10}),
            page("Not measurable", type="Goal", status="Active")]})
        d = r["trajectory"]["direction"]
        self.assertEqual([x["name"] for x in d["ready"]], ["Ready one"])
        self.assertEqual(d["unmeasurable"], 1)
        self.assertIn("ready to measure", lr.render(r))

    def test_goals_with_a_current_are_counted(self):
        r, _ = self.report({"ds-traj": [self.goal("A", current=1), self.goal("B")]})
        self.assertEqual(r["trajectory"]["direction"]["goals_with_current"], 1)


class TheSpineIsMeasured(ReportCase):
    """The Agent Spec: a Goal's `Serves` points at the Profile Value -- that is the one read for "why".

    MEASURED 2026-11-25: 19 of 22 Profile rows are Values and ALL NINETEEN are Archived; 27 of the
    32 Goals that carry `Serves` point at an ARCHIVED Value; and 0 of 377 Synthesis rows carry
    `Condenses Into`. `Profile.Type` is a MULTI_SELECT, so a select/status reader reports every
    Profile row untyped -- the same blindness that hid `Dimension`'s formula.
    """

    def value(self, name, status="Archived"):
        return {"id": "v-" + name, "properties": {
            "Name": {"type": "title", "title": [{"plain_text": name}]},
            "Type": {"type": "multi_select", "multi_select": [{"name": "Value"}]},
            "Status": {"type": "status", "status": {"name": status}}}}

    def test_an_archived_value_a_goal_serves_is_counted(self):
        goal = {"id": "g-1", "properties": {
            "Name": {"type": "title", "title": [{"plain_text": "A goal"}]},
            "Type": {"type": "select", "select": {"name": "Goal"}},
            "Status": {"type": "status", "status": {"name": "Active"}},
            "Serves": {"type": "relation", "relation": [{"id": "v-Courage"}]}}}
        r, _ = self.report({"ds-profile": [self.value("Courage")], "ds-traj": [goal]})
        self.assertEqual(r["spine"]["serves_archived"], 1)
        self.assertEqual(r["spine"]["values"], 1)
        self.assertEqual(r["spine"]["values_live"], 0)

    def test_a_live_value_is_counted_as_live(self):
        r, _ = self.report({"ds-profile": [self.value("Courage", "Active")], "ds-traj": []})
        self.assertEqual(r["spine"]["values_live"], 1)
        self.assertIn("Values 1 · live 1", lr.render(r))

    def test_the_multi_select_type_is_read(self):
        r, _ = self.report({"ds-profile": [self.value("Courage")]})
        self.assertIn("Value", r["spine"]["by_type"])


class TheBriefIsTheRitual(ReportCase):
    """The full report is the record; the brief is what the weekly ritual actually reads.

    It keeps the honest footer ALWAYS -- a brief that hides a store it could not read is the one
    failure the footer exists to prevent.
    """

    def test_the_brief_names_the_operator_acts(self):
        r, _ = self.report({"ds-traj": [page("A real goal", type="Goal", status="Active")]})
        out = lr.render(r, brief=True)
        self.assertIn("Needs the operator", out)
        self.assertIn("Candidates (Active Goals)", out)
        self.assertIn("Waiting", out)
        self.assertIn("Planned Work this quarter", out)

    def test_the_brief_names_the_fourth_mechanism(self):
        r, _ = self.report({"ds-areas": [{"id": "a-Health", "properties": {
            "Name": {"type": "title", "title": [{"plain_text": "Health"}]},
            "Type": {"type": "select", "select": {"name": "Domain"}},
            "Status": {"type": "status", "status": {"name": "Draft"}},
            "Charter": {"type": "rich_text", "rich_text": []}}}]})
        self.assertIn("Areas with a Charter", lr.render(r, brief=True))

    def test_the_brief_keeps_the_honest_footer(self):
        r, _ = self.report({}, fail={"ds-log"})
        out = lr.render(r, brief=True)
        self.assertIn("Not read (the honest footer)", out)
        self.assertIn("logbook", out)

    def test_the_brief_does_not_print_the_full_tables(self):
        r, _ = self.report({})
        out = lr.render(r, brief=True)
        self.assertNotIn("by dimension", out)


class TheAreasAreTheWhere(ReportCase):
    """The Spec: an Area with no Charter leaves its standalone work unanchored.

    MEASURED 2026-11-25: 13 Areas (5 Domain, 8 Venture), ALL `Draft` with an EMPTY Charter -- so
    anchor resolution fails at step 2 for every standalone row.
    """

    def area(self, name, type_name="Domain", status="Draft", charter=""):
        return {"id": "a-" + name, "properties": {
            "Name": {"type": "title", "title": [{"plain_text": name}]},
            "Type": {"type": "select", "select": {"name": type_name}},
            "Status": {"type": "status", "status": {"name": status}},
            # Charter is a RELATION to a Trajectory Goal (measured round 30), not rich text.
            "Charter": {"type": "relation",
                        "relation": [{"id": "charter-" + name}] if charter else []}}}

    def test_an_area_with_no_charter_is_counted_and_named(self):
        r, _ = self.report({"ds-areas": [self.area("Health")]})
        self.assertEqual(r["areas"]["chartered"], 0)
        self.assertEqual(r["areas"]["total"], 1)
        self.assertIn("standalone work cannot resolve an Anchor", lr.render(r))

    def test_a_chartered_live_area_is_counted(self):
        """MEASURED: Areas.Charter is a RELATION to a Trajectory Goal. A rich_text reader returns ""
        for every row, so the blind count and the real count agree on screen and differ in meaning."""
        r, _ = self.report({"ds-areas": [self.area("Health", "Domain", "Active", "A body that works")]})
        self.assertEqual(r["areas"]["chartered"], 1)
        self.assertEqual(r["areas"]["live"], 1)

    def test_the_charter_is_read_as_a_relation(self):
        a = self.area("Health", "Domain", "Active")
        a["properties"]["Charter"] = {"type": "relation", "relation": [{"id": "g1"}]}
        r, _ = self.report({"ds-areas": [a]})
        self.assertEqual(r["areas"]["chartered"], 1)


class TheGapIsAStatusNotJustAText(ReportCase):
    """A scheduled report that exits 0 with half its stores unread teaches the reader to ignore it."""

    def setUp(self):
        super().setUp()
        # An EMPTY data-source map: every store is a gap, no network is touched, and the test
        # measures the exit status rather than the speed of a DNS failure.
        self.cfg = self.base / "cfg.json"
        self.cfg.write_text(json.dumps({"data_sources": {}}), encoding="utf-8")
        self.tok = self.base / "tok"
        self.tok.write_text("secret", encoding="utf-8")

    def test_fail_on_gap_exits_nonzero_when_a_store_is_unread(self):
        import io, contextlib
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            rc = lr.main(["week", "--config", str(self.cfg), "--token-file", str(self.tok),
                          "--fail-on-gap"])
        self.assertEqual(rc, 1)
        self.assertIn("unread", err.getvalue())

    def test_without_the_flag_a_gap_is_still_reported_but_exits_zero(self):
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc = lr.main(["week", "--config", str(self.cfg), "--token-file", str(self.tok)])
        self.assertEqual(rc, 0)


class AnUnscheduledAssetIsNotADueAsset(ReportCase):
    """MEASURED 2026-11-25: of 64 Atlas people, ZERO carry Strategic Value, Touch Every or
    Reconnect By. "due 0" read as "nobody is due" is a misleading zero -- the truth is that
    nothing is scheduled, and the coverage must be printed beside the count."""

    def test_coverage_is_named_not_just_the_count(self):
        r, _ = self.report({"ds-atlas": [page("Someone", type="Person")]})
        self.assertEqual(r["assets"]["people"], 1)
        self.assertEqual(r["assets"]["scheduled"], 0)
        self.assertIn("0 scheduled", lr.render(r))
        self.assertIn("0 with a Strategic Value", lr.render(r))

    def test_a_scheduled_person_is_counted(self):
        r, _ = self.report({"ds-atlas": [page("Someone", type="Person",
                                             dates={"Reconnect By": "2026-11-20"})]})
        self.assertEqual(r["assets"]["scheduled"], 1)
        self.assertEqual(len(r["assets"]["reconnect"]), 1)


class TheDemandNamesTheValues(ReportCase):
    """"19 Values are archived" is a count; 42 of 47 Goals serving one is the actionable fact.
    Named with the goal count, so the operator unarchives by demand rather than by alphabet."""

    def test_the_goal_count_per_value_is_named(self):
        goal = {"id": "g1", "properties": {
            "Name": {"type": "title", "title": [{"plain_text": "A goal"}]},
            "Type": {"type": "select", "select": {"name": "Goal"}},
            "Status": {"type": "status", "status": {"name": "Active"}},
            "Serves": {"type": "relation", "relation": [{"id": "v-Sovereignty"}]}}}
        val = {"id": "v-Sovereignty", "properties": {
            "Name": {"type": "title", "title": [{"plain_text": "Sovereignty"}]},
            "Type": {"type": "multi_select", "multi_select": [{"name": "Value"}]},
            "Status": {"type": "status", "status": {"name": "Archived"}}}}
        r, _ = self.report({"ds-profile": [val], "ds-traj": [goal]})
        self.assertEqual(r["spine"]["value_demand"], [("Sovereignty", 1)])
        self.assertIn("1×Sovereignty", lr.render(r))


class TheReadingsAreNamedSoTheyCanBeAttested(ReportCase):
    """`lifeos_act attest <key> <direction>` needs a key to point at. A count gives the operator
    nothing to type -- the same fix as the Focus candidates: a choice is unblocked by a typed list."""

    def test_the_keys_are_named_with_their_attestation(self):
        r, _ = self.report({"ds-syn": [
            reading("syn-2026-W44-mind", "2026-W44 · mind\ndimension=mind"),
            reading("syn-2026-W45-body", "2026-W45 · body\ndimension=body")]})
        keys = [x["key"] for x in r["synthesis"]["filed_named"]]
        self.assertEqual(keys, ["syn-2026-W44-mind", "syn-2026-W45-body"])
        self.assertIn("syn-2026-W44-mind (un-attested)", lr.render(r))

    def test_an_attested_reading_is_not_marked_unattested(self):
        r, _ = self.report({"ds-syn": [
            reading("syn-2026-W44-mind", "2026-W44 · mind\ndimension=mind", "rising")]})
        self.assertEqual(r["synthesis"]["filed_named"][0]["direction"], "rising")


class TheHeadingsAreUnique(ReportCase):
    """Two sections were both headed "Direction" -- the genome's and the review's step 3. A reader
    searching the report for the review's direction finds the genome's first and stops."""

    def test_no_two_sections_share_a_heading(self):
        r, _ = self.report({})
        text = lr.render(r)
        heads = [ln for ln in text.splitlines() if ln.startswith("## ")]
        self.assertEqual(len(heads), len(set(heads)), f"duplicate headings: {heads}")

    def test_the_review_step_is_named_for_the_review(self):
        r, _ = self.report({})
        text = lr.render(r)
        self.assertIn("Direction (the weekly review's step 3)", text)
        self.assertNotIn("## Direction (goal-pipeline)", text)


class TheDocstringMatchesTheCLI(ReportCase):
    """A docstring is the first contract an agent reads, and three of them had drifted: the report
    claimed six stores (it reads eight), capture omitted --init-config, and act described charter as
    taking text when it takes a Goal Key. Each drift is a wrong call waiting to happen."""

    def _src(self, name):
        return (ROOT / "scripts" / name).read_text(encoding="utf-8")

    def test_the_report_docstring_names_every_flag_it_has(self):
        src = self._src("lifeos_report.py")
        doc = src.split('"""')[1]
        for flag in ("--brief", "--fail-on-gap", "--json", "--token-file"):
            self.assertIn(flag, doc, f"{flag} is a real flag but absent from the docstring")

    def test_the_report_docstring_does_not_understate_the_stores(self):
        """Check the STORE LIST itself, not the whole docstring: a name mentioned in prose
        elsewhere would make a whole-docstring check pass while the list still says six."""
        doc = self._src("lifeos_report.py").split('"""')[1]
        start = doc.index("the Notion Life-OS")
        # Bound to the bullet: prose after it names the stores too, so a wider window passes
        # while the list itself still says six.
        block = doc[start:doc.index("\n\n", start)]
        for store in ("Logbook", "Trajectory", "Synthesis", "Cadence", "Atlas", "Skills",
                      "Profile", "Areas"):
            self.assertIn(store, block, f"{store} is read but the store list omits it")

    def test_the_act_docstring_says_charter_takes_a_key(self):
        doc = self._src("lifeos_act.py").split('"""')[1]
        self.assertIn("Goal Key", doc)
        self.assertNotIn("<charter text>", doc)


class TheJsonIsTheSameReport(ReportCase):
    def test_json_mode_emits_the_same_facts(self):
        data = {"ds-log": [page("Meditation", type="Mind", date="2026-11-24", number=20)]}
        n = FakeNotion(data)
        r = lr.collect(CFG, n, str(self.root), MONDAY)
        payload = json.loads(lr.render(r, "json"))
        self.assertEqual(payload["logbook"]["in_week"], 1)
        self.assertEqual(payload["week"]["start"], "2026-11-23")


if __name__ == "__main__":
    unittest.main()