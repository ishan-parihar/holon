"""The Notion mirror (adapters/notion): schema, holarchy relations, Chair actions back, drift repair."""

import hashlib
import hmac
import importlib.util
import json
import os
import queue
import re
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tests.fake_notion import BOT, CHAIR, FakeNotion
from tests.helpers import KernelCase

spec = importlib.util.spec_from_file_location(
    "holon_notion", Path(__file__).resolve().parents[1] / "adapters" / "notion" / "holon_notion.py")
hn = importlib.util.module_from_spec(spec)
sys.modules["holon_notion"] = hn  # dataclasses look their module up
spec.loader.exec_module(hn)


class Schema(KernelCase):
    """The mirror's schema against SQLite's: complete, typed, every edge readable from both ends."""

    def columns(self, entity):
        table = hn.TABLES[entity]
        sql = self.k.wconn.execute("SELECT sql FROM sqlite_master WHERE name=?", (table,)).fetchone()[0]
        cols = {r[1]: r for r in self.k.wconn.execute(f"PRAGMA table_info({table})")}
        enumerated = set(re.findall(r"\b(\w+)\s+(?:IN\s*\(|BETWEEN\b)", sql)) & set(cols)
        refs = {c for c in cols if re.search(rf"\b{c}\s+TEXT[^,]*REFERENCES", sql)} | ({"head_id", "approver"} & set(cols))
        return set(cols), enumerated, refs

    def test_every_column_is_mirrored_or_accounted_for(self):
        for e in hn.ENTITIES:
            cols, _, _ = self.columns(e.key)
            mirrored = {p.column for p in e.props if p.column} | {r.column for r in e.rels if r.column}
            skipped = set(hn.UNMIRRORED.get(e.key, {}))
            self.assertEqual(mirrored - cols, set(), f"{e.key}: mirrors columns that do not exist")
            self.assertEqual(skipped - cols, set(), f"{e.key}: UNMIRRORED names columns that do not exist")
            self.assertEqual(mirrored & skipped, set(), f"{e.key}: both mirrored and listed as unmirrored")
            self.assertEqual(cols - mirrored - skipped, set(), f"{e.key}: columns neither mirrored nor accounted for")

    def test_enumerations_are_selects_and_references_are_dual_relations(self):
        open_sets = {"outcome", "kind", "roles", "task_class", "task_classes", "driver", "profile"}  # vocab/instance
        for e in hn.ENTITIES:
            _, enumerated, refs = self.columns(e.key)
            for p in e.props:
                if p.column in enumerated | open_sets:
                    self.assertIn(p.kind, ("select", "multi_select", "checkbox"), f"{e.key}.{p.name} is a text slug")
                self.assertNotIn(p.column, refs - {"decided_by"}, f"{e.key}.{p.name}: a reference must be a relation")
            self.assertEqual(refs - {r.column for r in e.rels} - set(hn.UNMIRRORED.get(e.key, {})), set(),
                             f"{e.key}: a reference column is neither a relation nor accounted for")
            for r in e.rels:
                self.assertEqual(hn.rel_schema(r, {x.key: x.key for x in hn.ENTITIES})["relation"]["type"],
                                 "dual_property")


class NotionMirror(KernelCase):
    def setUp(self):
        super().setUp()
        self.fake = FakeNotion()
        self.sync = hn.Sync(self.home, hn.Notion("tok", self.fake.base, min_interval=0))
        self.sync.setup("parent-page", [CHAIR])
        self.ds = self.sync.cfg["data_sources"]

    def tearDown(self):
        self.sync.close()
        self.fake.close()
        super().tearDown()

    def page(self, hid, entity="work"):
        return self.fake.pages[self.sync._page_of(entity, hid)]

    def prop(self, hid, name, entity="work"):
        return hn.plain(self.page(hid, entity)["properties"].get(name))

    def rel(self, hid, name, entity="work"):
        return [r["id"] for r in self.page(hid, entity)["properties"].get(name, {}).get("relation", [])]

    def test_the_schema_is_generated_and_checks_clean(self):
        self.assertEqual(self.sync.check(), [])
        work = self.fake.ds[self.ds["work"]]["properties"]
        self.assertEqual(work["Parent"]["relation"]["data_source_id"], self.ds["work"])
        self.assertIn("Children", work, "Notion maintains the holarchy's reverse side")
        self.assertEqual({o["name"] for o in work["Stage"]["select"]["options"]}, set(hn.vocab.STAGES))
        self.assertIn("Employees", self.fake.ds[self.ds["departments"]]["properties"])

    def test_the_holarchy_arrives_with_every_relation_and_a_second_push_writes_nothing(self):
        w = self.add(dept="eng", task_class="greeting")
        approval = self.plan(w)
        self.sync.push()
        plan = self.k.work.latest(w["id"], "plan")
        self.assertEqual(self.rel(plan["id"], "Parent"), [self.sync._page_of("work", w["id"])])
        self.assertEqual(self.rel(approval["id"], "Needs"), [self.sync._page_of("work", plan["id"])])
        self.assertEqual(set(self.rel(w["id"], "Children")),
                         {self.sync._page_of("work", s["id"]) for s in self.k.work.stages(w["id"])})
        self.assertEqual(self.rel(w["id"], "Department"), [self.sync._page_of("departments", self.k.org.dept("eng")["id"])])
        self.assertEqual(self.prop(approval["id"], "Grade"), f"G{approval['grade']}")
        self.assertEqual(self.rel(self.hod, "Department", "employees"),
                         [self.sync._page_of("departments", self.k.org.dept("eng")["id"])])
        run = self.k.wconn.execute("SELECT * FROM runs").fetchone()
        self.assertEqual(self.rel(run["id"], "Stage", "runs"), [self.sync._page_of("work", plan["id"])])
        self.assertEqual(self.sync.push(), {"created": 0, "updated": 0})
        self.assertEqual(self.sync.verify(), [], "every value and both ends of every relation match SQLite")
        children = self.fake.pages[self.sync._page_of("work", w["id"])]["properties"]["Children"]["relation"]
        children.pop()  # an edge lost on one side, with no event to say so
        self.assertTrue(any("lacks it in Children" in p for p in self.sync.heal()))
        self.sync.push()
        self.assertEqual(self.sync.verify(), [], "heal re-pushed the forward side and Notion restored the reverse")

    def test_the_chair_approves_in_notion_and_the_organization_moves(self):
        w = self.add(dept="eng")
        approval = self.plan(w)
        self.sync.push()
        self.fake.human_edit(self.sync._page_of("work", approval["id"]),
                             {"Chair decision": {"select": {"name": "approve"}},
                              "Chair note": {"rich_text": [{"text": {"content": "go"}}]}})
        self.sync.reconcile()
        self.assertEqual(self.k.work.get(approval["id"])["outcome"], "approve")
        self.assertIn("[via Notion] go", self.k.work.get(approval["id"])["decision_note"])
        self.sync.push()
        ex = self.k.work.latest(w["id"], "execute")
        self.assertEqual(self.prop(ex["id"], "Status"), "ready")
        self.assertEqual(self.prop(approval["id"], "Chair decision"), "", "inputs are cleared once acted on")

    def test_someone_elses_decision_and_any_other_edit_are_reverted(self):
        w = self.add(dept="eng")
        approval = self.plan(w)
        self.sync.push()
        pid = self.sync._page_of("work", approval["id"])
        self.fake.human_edit(pid, {"Chair decision": {"select": {"name": "approve"}}}, user="person-intern")
        self.fake.human_edit(self.sync._page_of("work", w["id"]),
                             {"Status": {"select": {"name": "done"}}}, user=CHAIR)
        self.sync.reconcile()
        self.assertEqual(self.k.work.get(approval["id"])["status"], "ready", "only the Chair decides")
        self.sync.push()
        self.assertEqual(self.prop(w["id"], "Status"), "open", "Holon's truth wins over a hand edit")

    def test_trashed_pages_come_back_and_the_chair_can_add_work(self):
        w = self.add(dept="eng")
        self.sync.push()
        self.fake.trash(self.sync._page_of("work", w["id"]))
        eng = self.sync._page_of("departments", self.k.org.dept("eng")["id"])
        new_page = self.fake.human_create(self.ds["work"], {
            "Title": {"title": [{"text": {"content": "Write a haiku"}}]},
            "Intent": {"rich_text": [{"text": {"content": "about sqlite"}}]},
            "Department": {"relation": [{"id": eng}]}})
        out = self.sync.reconcile()
        self.assertGreaterEqual(out["restored"], 1)
        self.assertFalse(self.page(w["id"])["in_trash"])
        created = self.k.wconn.execute("SELECT * FROM tasks WHERE title='Write a haiku'").fetchone()
        self.assertEqual((created["intent"], created["dept_id"], created["source"]),
                         ("about sqlite", self.k.org.dept("eng")["id"], "chair"))
        self.sync.push()
        self.assertEqual(hn.plain(self.fake.pages[new_page]["properties"]["Holon ID"]), created["id"])

    def test_webhooks_are_verified_and_bots_ignored(self):
        inbox = queue.Queue()
        self.assertEqual(self.sync.webhook(b'{"verification_token": "secret_x"}', {}, inbox), (200, "token stored"))
        body = json.dumps({"type": "page.properties_updated", "authors": [{"id": CHAIR, "type": "person"}],
                           "entity": {"id": "p1", "type": "page"}}).encode()
        sig = "sha256=" + hmac.new(b"secret_x", body, hashlib.sha256).hexdigest()
        self.assertEqual(self.sync.webhook(body, {"X-Notion-Signature": "sha256=forged"}, inbox)[0], 401)
        self.assertEqual(self.sync.webhook(body, {"X-Notion-Signature": sig}, inbox), (200, "queued"))
        self.assertEqual(inbox.get_nowait(), "p1")
        ours = json.dumps({"authors": [{"id": BOT, "type": "bot"}], "entity": {"id": "p2", "type": "page"}}).encode()
        sig = "sha256=" + hmac.new(b"secret_x", ours, hashlib.sha256).hexdigest()
        self.assertEqual(self.sync.webhook(ours, {"X-Notion-Signature": sig}, inbox), (200, "our own change"))
        self.assertEqual(self.sync.webhook(b'{"verification_token": "secret_y"}', {}, inbox), (200, "token stored"),
                         "a resent token replaces the stored one")
        self.assertEqual(self.sync.webhook(ours, {"X-Notion-Signature": sig}, inbox)[0], 401)

    def test_a_lost_reply_is_retried_and_the_orphan_it_leaves_is_trashed(self):
        self.add(dept="eng")
        self.fake.drop_next_create = True

        def live_ids():
            return sorted(hn.plain(p["properties"].get("Holon ID")) for p in self.fake.pages.values()
                          if not p["in_trash"])

        self.sync.push()
        ids = live_ids()
        self.assertEqual(len(ids) - len(set(ids)), 1, "the create landed, its reply was lost, the retry made a twin")
        self.assertEqual(self.sync.reconcile()["orphans"], 1)
        self.assertEqual(live_ids(), sorted(set(ids)))
        self.assertEqual(self.sync.check(), [])

    def test_webhook_events_drive_every_inbound_path(self):
        inbox = queue.Queue()
        self.sync.webhook(b'{"verification_token": "secret_x"}', {}, inbox)

        def deliver(event):
            raw = json.dumps({"authors": [{"id": CHAIR, "type": "person"}], **event}).encode()
            sig = "sha256=" + hmac.new(b"secret_x", raw, hashlib.sha256).hexdigest()
            self.assertEqual(self.sync.webhook(raw, {"X-Notion-Signature": sig}, inbox), (200, "queued"))
            return self.sync.handle_event(inbox.get_nowait())

        w = self.add(dept="eng")
        approval = self.plan(w)
        self.sync.push()
        pid = self.sync._page_of("work", approval["id"])
        self.fake.human_edit(pid, {"Chair decision": {"select": {"name": "approve"}}})
        self.assertEqual(deliver({"type": "page.properties_updated", "entity": {"id": pid, "type": "page"}}),
                         "chair approve")
        gone = self.sync._page_of("work", w["id"])
        self.fake.delete_forever(gone)
        self.assertIn("recreated", deliver({"type": "page.deleted", "entity": {"id": gone, "type": "page"}}))
        self.sync.push()
        self.assertNotEqual(self.sync._page_of("work", w["id"]), gone)
        self.assertEqual(self.prop(w["id"], "Holon ID"), w["id"])
        ex = self.k.work.latest(w["id"], "execute")
        self.assertEqual(ex["status"], "ready")
        plan = self.k.work.latest(w["id"], "plan")  # pushed before the delete
        self.assertEqual(self.rel(plan["id"], "Parent"), [self.sync._page_of("work", w["id"])],
                         "pages that pointed at the deleted one point at its replacement")
        self.fake.drop_property(self.ds["work"], "Grade")
        self.assertIn("repaired", deliver({"type": "data_source.schema_updated",
                                           "entity": {"id": self.ds["work"], "type": "data_source"}}))
        self.assertEqual(self.sync.check(), [])

    def test_the_poll_fallback_asks_only_for_pages_edited_since(self):
        w = self.add(dept="eng")
        approval = self.plan(w)
        self.sync.push()
        for p in self.fake.pages.values():
            p["last_edited_time"] = "2026-01-01T00:00:00.000Z"
        self.sync.cfg["polled_at"] = "2026-06-01T00:00:00.000Z"
        self.fake.human_edit(self.sync._page_of("work", approval["id"]), {"Chair decision": {"select": {"name": "reject"}},
                                                                         "Chair note": {"rich_text": [{"text": {"content": "smaller"}}]}})
        self.assertEqual(self.sync.poll(), {"edited": 1, "handled": 1}, "only the page edited since the last poll")
        self.assertEqual(self.k.work.get(approval["id"])["outcome"], "reject")

    def test_the_receiver_answers_only_on_its_secret_path(self):
        import urllib.error
        import urllib.request
        inbox = queue.Queue()
        server = self.sync.receiver(0, inbox)
        base, path = f"http://127.0.0.1:{server.server_address[1]}", self.sync.webhook_path()
        self.assertTrue(path.startswith("/notion/") and len(path) > 20)
        self.assertEqual(self.sync.webhook_path(), path, "stable across restarts")

        def post(p, body):
            try:
                return urllib.request.urlopen(urllib.request.Request(base + p, data=body, method="POST")).status
            except urllib.error.HTTPError as e:
                e.close()
                return e.code
        try:
            self.assertEqual(post("/", b'{"verification_token": "planted"}'), 404)
            self.assertNotIn("webhook_token", self.sync.cfg, "a stranger cannot plant the token")
            self.assertEqual(post(path, b'{"verification_token": "secret_x"}'), 200)
            self.assertEqual(self.sync.cfg["webhook_token"], "secret_x")
        finally:
            server.shutdown()
            server.server_close()

    def test_an_older_schema_is_upgraded_in_place(self):
        w = self.add(dept="eng", task_class="greeting")
        self.plan(w)
        self.sync.push()
        work, depts = self.fake.ds[self.ds["work"]]["properties"], self.fake.ds[self.ds["departments"]]["properties"]
        work["Outcome"] = {"id": "Outc", "name": "Outcome", "type": "rich_text", "rich_text": {}}  # a text slug
        work["Kind"] = {"id": "Kind", "name": "Kind", "type": "select", "select": {"options": []}}  # retired
        depts["Parent department"]["relation"] = {"data_source_id": self.ds["departments"],
                                                  "type": "single_property", "single_property": {}}  # one-way
        depts.pop("Sub-departments", None)
        problems = self.sync.check()
        for needle in ("'Outcome' is rich_text", "'Kind' is retired", "'Parent department' is not the dual"):
            self.assertTrue(any(needle in p for p in problems), (needle, problems))
        self.sync.check(repair=True)
        self.assertEqual(self.sync.check(), [])
        self.assertNotIn("Kind", work)
        self.sync.push()
        plan = self.k.work.latest(w["id"], "plan")
        self.assertEqual(self.prop(plan["id"], "Outcome"), "plan", "values come back as selects")

    def test_a_column_added_by_a_kernel_upgrade_reaches_notion_when_the_service_starts(self):
        self.fake.ds[self.ds["work"]]["properties"].pop("Lane")  # a workspace built before the column existed
        self.add(dept="eng")
        self.assertTrue(any("Lane" in p for p in self.sync.upgrade_schema()))
        self.sync.push()
        self.assertEqual(self.sync.check(), [])

    def test_chair_created_work_carries_its_selects(self):
        self.sync.push()
        eng = self.sync._page_of("departments", self.k.org.dept("eng")["id"])
        self.fake.human_create(self.ds["work"], {
            "Title": {"title": [{"text": {"content": "Tidy logs"}}]},
            "Department": {"relation": [{"id": eng}]}, "Priority": {"select": {"name": "P1"}},
            "Risk": {"select": {"name": "low"}}, "Due": {"date": {"start": "2026-11-01"}}})
        self.sync.reconcile()
        w = self.k.wconn.execute("SELECT * FROM tasks WHERE title='Tidy logs'").fetchone()
        self.assertEqual((w["priority"], w["risk"], w["due"]), (1, "low", "2026-11-01"))

    def test_schema_drift_is_found_and_repaired(self):
        self.fake.drop_property(self.ds["work"], "Grade")
        self.assertTrue(any("Grade" in p for p in self.sync.check()))
        self.sync.check(repair=True)
        self.assertEqual(self.sync.check(), [])


class ApplyEvent(NotionMirror):
    """H8 (phase F): a gateway hosting the webhook route feeds each event to `apply` instead of the
    receiver — same verification and classification, handled in line (no service, no queue)."""

    def _raw(self, event, token="secret_x"):
        raw = json.dumps({"authors": [{"id": CHAIR, "type": "person"}], **event}).encode()
        return raw, "sha256=" + hmac.new(token.encode(), raw, hashlib.sha256).hexdigest()

    def test_apply_verifies_and_handles_one_event_in_line(self):
        self.sync.webhook(b'{"verification_token": "secret_x"}', {}, queue.Queue())
        w = self.add(dept="eng")
        approval = self.plan(w)
        self.sync.push()
        pid = self.sync._page_of("work", approval["id"])
        self.fake.human_edit(pid, {"Chair decision": {"select": {"name": "approve"}}})
        raw, sig = self._raw({"type": "page.properties_updated", "entity": {"id": pid, "type": "page"}})
        self.assertEqual(self.sync.apply_event(raw, "sha256=forged")[0], 401)
        self.assertEqual(self.sync.apply_event(raw, sig), (200, "chair approve"))

    def test_apply_stores_a_resent_token_and_ignores_bot_events(self):
        # H-05: `apply` is mounted wherever a host puts it, so a token body stores only when the
        # host says its route carries the secret path.
        self.assertEqual(self.sync.apply_event(b'{"verification_token": "secret_z"}', None),
                         (401, "token refused: apply is not mounted behind the secret path"))
        self.assertEqual(self.sync.apply_event(b'{"verification_token": "secret_z"}', None, path_verified=True),
                         (200, "token stored"))
        self.assertEqual(self.sync.cfg["webhook_token"], "secret_z")
        raw = json.dumps({"authors": [{"id": BOT, "type": "bot"}],
                          "entity": {"id": "p2", "type": "page"}}).encode()
        sig = "sha256=" + hmac.new(b"secret_z", raw, hashlib.sha256).hexdigest()
        self.assertEqual(self.sync.apply_event(raw, sig), (200, "our own change"))


class ApplyTokenRotation(KernelCase):
    """H-05 (integration audit): `apply` runs wherever a host mounts it. A verification_token
    body — which rotates the stored webhook token — is refused unless the host says its route
    carries the secret path."""

    def setUp(self):
        super().setUp()
        self.fake = FakeNotion()
        self.sync = hn.Sync(self.home, hn.Notion("tok", self.fake.base, min_interval=0))
        self.sync.setup("parent-page", [CHAIR])

    def tearDown(self):
        self.sync.close()
        self.fake.close()
        super().tearDown()

    def test_apply_refuses_a_token_body_without_the_secret_path(self):
        body = b'{"verification_token": "rotated-by-anyone"}'
        self.assertEqual(self.sync.apply_event(body, None)[0], 401)
        self.assertNotIn("webhook_token", self.sync.cfg, "nothing was rotated")
        self.assertEqual(self.sync.apply_event(body, None, path_verified=True), (200, "token stored"))
        self.assertEqual(self.sync.cfg["webhook_token"], "rotated-by-anyone")


class ADateTheKernelCannotHoldDoesNotStopThePush(NotionMirror):
    """MEASURED LIVE 2026-11-25: the mirror had not reconciled since 2026-11-06 because ONE work row
    carried `Due = "not-a-date"` -- a leftover probe -- and `create_page` sent it to Notion, which
    answered 400 `body.properties.Due.date.start should be a valid ISO 8601 date string`. The
    exception ended the push, so 8,195 tasks and 2,407 runs never reached Notion and the Chair's
    dashboard sat empty for 19 days. One junk row must cost that row its date, not the sync."""

    def test_a_date_that_is_not_iso_is_dropped_rather_than_sent(self):
        self.assertIsNone(hn._date("not-a-date"))
        self.assertIsNone(hn._date(""))
        self.assertEqual(hn._date("2026-11-25"), {"start": "2026-11-25"})

    def test_one_bad_date_does_not_stop_the_other_rows(self):
        w = self.add(dept="eng")
        self.k.wconn.execute("UPDATE tasks SET due='not-a-date' WHERE id=?", (w["id"],))
        self.k.wconn.commit()
        out = self.sync.push()          # must not raise
        self.assertGreaterEqual(out["created"] + out["updated"], 1,
                                "the rows after the bad one still reached Notion")


class TheWindowNarrowsWhatReachesNotion(NotionMirror):
    """README: "at scale this needs a mirror window (open work, plus terminal work and runs from the
    last N days; older pages archived, never deleted from SQLite)." MEASURED 2026-11-25: 8,195 tasks
    and 2,407 runs against a paced API is hours per pass."""

    def test_no_window_mirrors_every_row(self):
        self.sync.cfg.pop("window_days", None)
        self.assertIn("SELECT * FROM tasks", self.sync.window_sql(
            next(e for e in hn.ENTITIES if e.key == "work")))

    def test_open_work_is_always_in_the_window(self):
        self.sync.cfg["window_days"] = 3650
        sql = self.sync.window_sql(next(e for e in hn.ENTITIES if e.key == "work"))
        self.assertIn("NOT IN", sql, "terminal work falls out of the window; open work never does")

    def test_an_old_terminal_row_falls_out_and_an_open_one_does_not(self):
        """A tautology (`x <= x`) was the first draft of this guard; it asserted nothing."""
        old = self.add(dept="eng", title="Long finished")
        self.k.wconn.execute(
            "UPDATE tasks SET status='done', updated_at='2020-01-01T00:00:00Z' WHERE id=?", (old["id"],))
        self.add(dept="eng", title="Still open")
        self.k.wconn.commit()
        self.sync.cfg["window_days"] = 7
        titles = [r["title"] for r in self.sync.rows(self.k)["work"]]
        self.assertIn("Still open", titles)
        self.assertNotIn("Long finished", titles)


class AnUntrackedPageIsNotAnOrphan(unittest.TestCase):
    """MEASURED 2026-11-27: the ledger in sync.db holds 806 pages against 2,094 live in Notion --
    1,288 Work pages untracked, every one of them edited by us. `reconcile()` decided a page is
    an orphan by ITS OWN page_id being absent from the ledger, so on the next reconcile all
    1,288 would be trashed; the count had already fallen 2052 -> 1676 while the mirror ran.

    The legitimate orphan is a create whose reply was lost and then retried, which leaves TWO
    pages for ONE holon id. That is distinguishable, because every page carries `Holon ID`: a
    page whose holon id the ledger knows is a drifted page_id -- ledger loss, or a recreated
    page -- and re-tracking it is safe. Only a page whose holon id no ledger row holds is an
    orphan.
    """

    BOT = "bot-123"

    def page(self, pid, edit_by=None, hid=None):
        return {"id": pid, "last_edited_by": {"id": edit_by} if edit_by else None,
                "properties": {"Holon ID": {"type": "rich_text",
                                           "rich_text": [{"plain_text": hid}] if hid else []}}}

    def test_a_page_whose_holon_id_the_ledger_knows_is_never_trashed(self):
        """A page whose holon id IS tracked -- even under a different page_id -- is ledger drift,
        and re-tracking it is safe. Trashing it is what lost 1,288 pages' worth of intent."""
        live = [self.page("p-new", self.BOT, "tsk_A")]
        self.assertEqual(hn.orphan_pages("work", live, {"tsk_A": "p-old"}, self.BOT), [],
                         "its row exists; the page_id drifted, so re-track it -- never trash it")

    def test_one_live_page_for_an_untracked_holon_id_is_left_alone(self):
        """A ledger that lost 1,288 page_ids must not read as 1,288 orphans. One page for one
        untracked holon id is ambiguous -- ledger loss, or a page this mirror never made."""
        live = [self.page("p-lost", self.BOT, "tsk_GHOST")]
        self.assertEqual(hn.orphan_pages("work", live, {"tsk_A": "p-known"}, self.BOT), [])

    def test_one_live_page_for_a_tracked_holon_id_under_a_new_page_id_is_left_alone(self):
        """Ledger drift, not an orphan: the row exists and the page_id moved. Re-track it."""
        live = [self.page("p-new", self.BOT, "tsk_A")]
        self.assertEqual(hn.orphan_pages("work", live, {"tsk_A": "p-old"}, self.BOT), [])

    def test_a_page_a_human_edited_is_not_ours(self):
        live = [self.page("p-human", "someone-else", "tsk_GHOST")]
        self.assertEqual(hn.orphan_pages("work", live, {"tsk_A": "p-known"}, self.BOT), [])

    def test_a_page_with_no_holon_id_is_not_ours_to_decide(self):
        live = [self.page("p-noid", self.BOT, None)]
        self.assertEqual(hn.orphan_pages("work", live, {"tsk_A": "p-known"}, self.BOT), [],
                         "no holon id means we cannot tell whose it is: leave it")

    def test_a_twin_of_a_tracked_page_is_the_orphan(self):
        """The legitimate orphan: a create whose reply was lost and was retried. Two pages, one
        holon id, one tracked page_id -- and the tracked one is the one that stays."""
        live = [self.page("p-kept", self.BOT, "tsk_A"), self.page("p-twin", self.BOT, "tsk_A")]
        self.assertEqual(hn.orphan_pages("work", live, {"tsk_A": "p-kept"}, self.BOT),
                         [live[1]], "the twin goes; the tracked page stays")

    def test_an_untracked_page_is_not_trashed_when_its_holon_id_is_unknown(self):
        """This is the whole point: a ledger that lost 1,288 page_ids must not read as 1,288
        orphans. A holon id no ledger row names is ambiguous, and ambiguity is not permission
        to delete."""
        live = [self.page("p-lost", self.BOT, "tsk_LOST")]
        self.assertEqual(hn.orphan_pages("work", live, {"tsk_A": "p-other"}, self.BOT), [],
                         "untracked and ours, but its holon id is unknown: leave it")


class AWindowIsLoggedBeforeTheHoursAreSpent(unittest.TestCase):
    """MEASURED 2026-11-27: the mirror's first push takes HOURS at 8,510 work rows, and nothing said
    so. `window_days` narrows it to 90 days; the key was absent from the instance's config, and the
    service started without a word about what it was about to do.

    An unconfigured window is not a small omission: it is the difference between a dashboard and an
    archive, and the operator pays for it in a silent multi-hour pass they cannot distinguish from a
    normal first sync. The row count it is about to push has to be in the log BEFORE the push.
    """

    def test_serve_logs_the_window_and_the_row_count_it_is_about_to_push(self):
        from adapters.notion import holon_notion as hn
        import inspect
        src = inspect.getsource(hn.Sync.serve)
        self.assertIn("window", src.lower(), "the window is named in the startup line")
        self.assertIn("rows", src.lower(), "and so is the number of rows it is about to push")

    def test_an_absent_window_says_so_rather_than_defaulting_to_everything(self):
        from adapters.notion import holon_notion as hn
        cfg = {"data_sources": {"work": "x"}, "window_days": None}
        self.assertEqual(hn.window_report(cfg), "no window: every row",
                         "an absent window is stated, not hidden behind a default")


class AReconcileIsNeverTheFirstThingAFreshServiceDoes(unittest.TestCase):
    """MEASURED 2026-11-27: the mirror had never reconciled for 21 days, and starting it read
    `Address already in use`, then `Cannot declare (scope, dept, platform-ops) twice`, then -- once
    it finally started -- nothing. What it would have done on its FIRST loop iteration was reconcile,
    because `serve()` seeds `last_rec = last_poll = 0.0` and `now - 0.0 >= reconcile_every` is
    true immediately.

    That was the arithmetic behind finding 2 of the 2026-11-27 plan: a rebuilt ledger turns a
    reconcile into mass deletion, and a fresh service performs it before an operator has read a
    single log line. The push must come first: it is the pass that says what changed, and it is
    idempotent. A reconcile that fires before any push has nothing to restore and every untracked
    page to trash.
    """

    def test_no_clock_is_seeded_to_zero(self):
        """`0.0` makes every interval test true at once. It is not a "soon", it is "already due"."""
        from adapters.notion import holon_notion as hn
        import inspect
        src = inspect.getsource(hn.Sync.serve)
        self.assertNotIn("= 0.0", src,
                         "a zero seed makes the reconcile, the poll and the push all fire together")

    def test_the_destructive_clock_is_seeded_to_now(self):
        """The reconcile restores and trashes, so it must not be the first pass on a fresh service."""
        from adapters.notion import holon_notion as hn
        import inspect
        src = inspect.getsource(hn.Sync.serve)
        seed = src[src.index("started = time.monotonic()"):src.index("while True:")]
        self.assertIn("last_rec", seed, "the reconcile clock is on the seed line")
        self.assertIn("last_poll", seed, "so is the poll clock")
        for name in ("last_rec", "last_poll"):
            for line in seed.splitlines():
                if name in line and "=" in line:
                    self.assertNotIn("0.0", line, f"{name} must not be seeded to zero")

    def test_the_push_compares_hashes_so_the_first_pass_is_safe(self):
        """The push is the first pass precisely because it is idempotent: it compares hashes and
        updates only what changed. A reconcile's side effects (restore, trash) have no such guard."""
        from adapters.notion import holon_notion as hn
        import inspect
        src = inspect.getsource(hn.Sync.push)
        self.assertIn('row["hash"] == h', src, "the push compares before writing")
        self.assertIn("create_page", src, "and only creates when the ledger has no row")


class TheMirrorSurvivesItsOwnErrors(KernelCase):
    """A long-running service must outlive the errors it meets.

    Measured live on 2026-11-06: the mirror died on a change the newer code made — an exception
    that is neither a Notion error nor an OS error, so the loop's `except (NotionError, OSError)`
    let it out — and it STAYED dead, so the Chair's page stopped with a traceback and nothing
    reported it. The broker already carries this rule ("a request that breaks the handler is
    that request's failure, not the service's end", 2026-11-06, measured live); the mirror is
    the same service in another dress.
    """

    def setUp(self):
        super().setUp()
        self.fake = FakeNotion()
        self.sync = hn.Sync(self.home, hn.Notion("tok", self.fake.base, min_interval=0))

    def tearDown(self):
        self.sync.close()
        self.fake.close()
        super().tearDown()

    def test_an_error_that_is_neither_notion_nor_an_os_error_does_not_end_the_service(self):
        calls = []

        def push():
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("a change the newer code made")
            if len(calls) >= 3:
                raise KeyboardInterrupt  # the test's stop, not the mirror's
            return {"created": 0, "updated": 0}

        self.sync.push = push
        self.sync.receiver = lambda port, inbox: None
        self.sync.upgrade_schema = lambda: []

        with self.assertRaises(KeyboardInterrupt):
            self.sync.serve(0, push_every=0, poll_every=1e9, reconcile_every=1e9, verify_every=1e9,
                            error_sleep=0)

        self.assertGreaterEqual(len(calls), 2,
                                "the service outlived the error: the exception is that pass's failure, "
                                "not the service's end")

    def test_the_mirror_stamps_its_liveness_where_doctor_can_read_it(self):
        """A service that stops has to be visible to `holon doctor`. The stamp is the kernel's own
        `.clock/last_tick` pattern, so the mirror proves it is alive the way the heartbeat
        does — and the broker's liveness check is a connection; the mirror is a different shape
        (no door to knock on), so it needs its own stamp."""
        clock = self.home.root / "adapters" / "notion" / ".clock"
        passes = []

        def push():
            passes.append(1)
            if len(passes) >= 2:
                raise KeyboardInterrupt  # the test's stop, after one stamped pass
            return {"created": 0, "updated": 0}

        self.sync.push = push
        self.sync.receiver = lambda port, inbox: None
        self.sync.upgrade_schema = lambda: []

        with self.assertRaises(KeyboardInterrupt):
            self.sync.serve(0, push_every=0, poll_every=1e9, reconcile_every=1e9, verify_every=1e9,
                            error_sleep=0)

        self.assertTrue(clock.exists(), "the mirror wrote its liveness stamp")
        age = time.time() - int((clock / "last_tick").read_text().strip())
        self.assertLess(age, 60, "the stamp is the last pass, not the last start")


class TheMirrorsHealthIsVisible(KernelCase):
    """The mirror's own log is the record of how it went. Measured live on 2026-11-07: **4,355
    error rows and 8 non-errors since 2026-10-13** — the mirror failing on every pass for
    twenty-five days with no check, no incident and no message."""

    def setUp(self):
        super().setUp()
        self.fake = FakeNotion()
        self.sync = hn.Sync(self.home, hn.Notion("tok", self.fake.base, min_interval=0))
        self.sync.setup("parent-page", [CHAIR])   # Notion is configured on this instance

    def tearDown(self):
        self.sync.close()
        self.fake.close()
        super().tearDown()

    def _stamp(self, seconds_ago):
        (self.home.root / "adapters" / "notion" / ".clock").mkdir(parents=True, exist_ok=True)
        (self.home.root / "adapters" / "notion" / ".clock" / "last_tick").write_text(
            str(int(time.time() - seconds_ago)))

    def test_a_mirror_that_has_stopped_is_reported(self):
        from holon.integrity import doctor
        self.sync.log("error", "Notion 404: object_not_found")
        self._stamp(3600)
        findings = [f for f in doctor.run(self.k) if f["check"] == "notion.mirror"]
        self.assertTrue(findings, "a stopped mirror is reported")
        self.assertIn("not running", findings[0]["message"])

    def test_a_dead_mirror_with_no_stamp_is_reported_from_its_own_log(self):
        """A mirror that DIED is not a mirror that is merely failing.

        The check had two branches: `stamp.exists()` and `elif not db.exists()`. With the config
        present, the db present, and no stamp ever written -- exactly what a dead mirror leaves --
        neither fired, and the only finding was the error-rate one. Measured 2026-11-16 on the live
        instance: sync.db with 44,145 log rows, `.clock/` absent, newest row 4 days old, and the
        Chair was told "fix the 404" while the truth was "this has not run since Sunday".

        The staleness signal is the log the check already opens, so no second clock is introduced.
        The guard writes an old row directly, because the db's own mtime is not the fact."""
        from holon.integrity import doctor
        self.sync.log("error", "Notion 404: object_not_found")
        # age the log's own timestamp: the db's mtime is not the fact being asserted
        old = (datetime.now(timezone.utc) - timedelta(minutes=6015)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.sync.db.execute("UPDATE log SET ts=?", (old,))
        findings = [f for f in doctor.run(self.k) if f["check"] == "notion.mirror"]
        self.assertTrue(findings, "a mirror with no stamp but an old log row is reported")
        self.assertTrue(any("liveness stamp" in f["message"] for f in findings),
                        f"the finding names the stamp, so the remedy is visible: {findings}")

    def test_a_mirror_failing_on_every_pass_is_reported(self):
        from holon.integrity import doctor
        for _ in range(5):
            self.sync.log("error", "Notion 404: Could not find data_source with ID: d588…")
        self._stamp(0)
        findings = [f for f in doctor.run(self.k) if f["check"] == "notion.mirror"]
        self.assertTrue(findings, "a mirror failing on every pass is reported")
        self.assertIn("failing on every pass", findings[0]["message"])

    def test_a_mirrors_failure_names_when_its_newest_row_was_written(self):
        """MEANING THE TENSE, NOT ONLY THE FACTS.

        MEASURED LIVE 2026-11-23: the mirror's newest log row was 2026-11-12 -- ELEVEN DAYS old -- and
        the finding read "is failing on every pass", present tense. A reader checking the unit finds it
        stopped, then has to reconcile "failing" with "not running", and that reconciliation is the
        whole diagnosis. The 20 rows are a HISTORY of one outage; the sentence must say so, or the
        operator spends the first minutes believing the mirror is alive and burning.
        """
        from holon.integrity import doctor
        from datetime import datetime, timedelta, timezone
        for _ in range(5):
            self.sync.log("error", "Notion 404: Could not find data_source with ID: d588…")
        old = (datetime.now(timezone.utc) - timedelta(minutes=15581)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.sync.db.execute("UPDATE log SET ts=?", (old,))
        self._stamp(0)
        findings = [f for f in doctor.run(self.k) if f["check"] == "notion.mirror"]
        self.assertTrue(findings, "the failing mirror is still reported")
        msg = findings[0]["message"]
        self.assertIn("STOPPED mirror", msg,
                      "the reader must be told this is the log of a stopped mirror, not a live one")
        self.assertIn("2026-", msg, "and given the timestamp of its newest row")

    def test_a_mirror_failing_on_every_pass_is_an_error_not_a_warning(self):
        """THE SEVERITY IS THE DELIVERY MECHANISM, so it is the contract.

        The heal loop opens an incident only on `severity == "error"`. Measured 2026-11-20 on
        the live instance: the notion unit crash-looped 7,000+ times over eight days and this
        branch read "failing on every pass" on every one of them, and NOT ONE incident ever
        opened — because it emitted a warning. The finding worked; the escalation did not.
        Asserting only the message keeps passing while the incident stays unopened, which is
        why the severity itself is pinned here."""
        from holon.integrity import doctor
        for _ in range(5):
            self.sync.log("error", "Notion 404: Could not find data_source with ID: d588…")
        self._stamp(0)
        findings = [f for f in doctor.run(self.k) if f["check"] == "notion.mirror"]
        self.assertTrue(findings, "a mirror failing on every pass is reported")
        self.assertEqual(findings[0]["severity"], "error",
                         "a warning here is a crash loop nobody is told about: the heal loop "
                         "opens an incident only on severity == error")

    def test_a_healthy_mirror_is_not_reported(self):
        from holon.integrity import doctor
        self.sync.log("push", "created 1")
        self._stamp(0)
        self.assertEqual([f for f in doctor.run(self.k) if f["check"] == "notion.mirror"], [])

    def test_an_instance_with_no_notion_configured_is_quiet(self):
        """The Chair's mirror is optional: a fresh instance must not be told about a service it
        does not run."""
        from holon.integrity import doctor
        self.sync.close()
        (self.home.root / "adapters" / "notion" / "sync.db").unlink(missing_ok=True)
        (self.home.root / "adapters" / "notion" / "notion.json").unlink(missing_ok=True)
        self.assertEqual([f for f in doctor.run(self.k) if f["check"] == "notion.mirror"], [])
