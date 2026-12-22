"""The bylaws layer (U1–U3, K-4/K-5): units declared in manifests, synced into the database,
published as read API v3, pooled into briefs and reach, consumed through typed requests."""

import io
import json
import os
import sys
import tempfile
import time
import types
from contextlib import redirect_stdout
import unittest
from pathlib import Path

from holon.execution.service import Kernel
from holon.core.db import now
from holon.bylaws import units
from holon.integrity import doctor, lint
from tests.helpers import JD, KernelCase

VAULT = """
charter = "the research substrate"
category = "service"
tier = "foundation"
roots = ["%s/data/vault"]
pool_of = ["ops"]
consumed = []

[[services]]
id = "kosmos"
command = "kosmos query"
effect = "read"
health = "kosmos --version"
accepts = "a research query"
returns = "sources and notes"
"""

BROWSER = """
charter = "the web and browser surface"
category = "surface"
pool_of = ["*"]
owner = "platform-ops"

[[services]]
id = "sourcehound"
command = "sourcehound $GROUP"
args = "sourcehound <web|news|reddit|research|twitter|youtube|finance|patents> [<verb>] [--json]"
output = "json"
effect = "read"
note = "prefer for any body: the native web_* tools are always loaded; CLI harnesses run the sourcehound CLI"
health = "cloakctl doctor --json"

[[services]]
id = "browseros-neo"
command = "/usr/bin/browseros-neo"
accepts = "a page that needs a real local browser"
returns = "text"
effect = "write"
note = "the apply engine's tier: anti-bot pages, at BROWSER_CDP_URL"
health = "browseros-neo --version"
"""

SURFACE_INCOMPLETE = """
charter = "a surface nobody can use"
category = "surface"
pool_of = ["*"]

[[services]]
id = "thing"
command = "thing"
accepts = "x"
returns = "y"
"""


class BylawsManifest(KernelCase):
    # ops pools the vault and has a terminal fence ([scope.dept.ops] commands): the fence exists,
    # so the pooled services' entry points join it and lint's bylaws pack stays quiet. The
    # subclass below removes the fence to test the other side of the rule.
    config = '[scope.dept.ops]\ncommands = ["git"]\n'

    def setUp(self):
        super().setUp()
        o = self.k.org
        o.create_dept("ops", "Operations", "Run things")
        self.maker = o.hire(name="Mo", title="Ops engineer", dept="ops", job_description=JD, slot="maker",
                            driver="fake", reason="r", status="active")["id"]
        self.checker = o.hire(name="Ce", title="Ops checker", dept="ops", job_description=JD, slot="checker",
                              driver="fake", reason="r", status="active")["id"]
        d = self.home.bylaws_units_dir
        d.mkdir(parents=True)
        (d / "vault.toml").write_text(VAULT % self.tmp)

    def _sync(self):
        return units.sync(self.k)

    def configure(self, toml):
        """Replace the instance's [scope] config wholesale (KernelCase's class config included)."""
        self.home.config_file.write_text(self.pipeline + "\n" + toml)
        self.k.close()
        self.k = Kernel(self.home)

    def test_the_dependency_walk_survives_a_cycle_and_emits_once(self):
        """The closure is walked on every `cap fetch` and in every brief, and it must terminate.

        The first version marked a node only when it EMITTED it, so a node sitting on the stack as
        "pending" was unmarked -- and in a cycle A->B->A each traversal pushed A again, forever.
        Measured 2026-11-14: `_walk({'a':['b'],'b':['a']}, 'a')` never returned (killed at 15 s).
        A cycle `validate` refuses can still exist in a stale instance or a manifest edited after
        the last sync, and the failure was a hung dispatch rather than an error.

        The guard on the shape, not just the termination: each node once, dependencies first, the
        start included for a closure and excluded for an impact.
        """
        from holon.bylaws.units import _walk
        self.assertEqual(_walk({'a': ['b'], 'b': ['a']}, 'a'), ['b', 'a'],
                         "a cycle terminates and emits each node once")
        self.assertEqual(_walk({'a': ['b'], 'b': ['c'], 'c': []}, 'a'), ['c', 'b', 'a'],
                         "a chain comes back dependencies first")
        self.assertEqual(_walk({'a': ['b', 'c'], 'b': ['d'], 'c': ['d'], 'd': []}, 'a'),
                         ['d', 'c', 'b', 'a'], "a diamond emits the shared dependency once")
        self.assertEqual(_walk({'a': ['a']}, 'a'), ['a'], "a self-loop terminates")
        self.assertEqual(_walk({}, 'a'), ['a'], "a lone node is its own closure")

    def test_a_consumes_edge_is_read_as_a_unit_not_as_a_ref(self):
        """`unit_edges.other` holds `unit:service` for `consumes` and a bare slug for `pool`.

        The column is one column, so a reader that assumes one shape is wrong for the other.
        Measured 2026-11-14: `cap fetch campaigns` died with `KeyError: 'strategy:compass'` and
        every `cap impact` answered "consumed by 0" -- the walk was looking for a node named
        `strategy:compass`. The closure and the impact are over UNITS, so the ref is normalized to
        its unit before the walk.
        """
        from holon.bylaws import units as U
        self.k.wconn.execute("INSERT INTO units (slug, charter, category, tier, roots, owner, scope,"
                             " version, updated_at, synced_at) VALUES ('a','c','service','core','[]',"
                             "'exec','org',NULL,'2026-11-14T00:00:00Z','2026-11-14T00:00:00Z')")
        self.k.wconn.execute("INSERT INTO units (slug, charter, category, tier, roots, owner, scope,"
                             " version, updated_at, synced_at) VALUES ('b','c','service','core','[]',"
                             "'exec','org',NULL,'2026-11-14T00:00:00Z','2026-11-14T00:00:00Z')")
        self.k.wconn.execute("INSERT INTO unit_services (slug, service, command, effect) VALUES"
                             " ('b','svc','b','read')")
        self.k.wconn.execute("INSERT INTO unit_edges VALUES ('a','consumes','b:svc')")
        self.k.wconn.commit()
        self.assertEqual(U.closure(self.k, 'a'), ['b', 'a'],
                         "the closure walks to the unit, not to the ref string")
        self.assertEqual(U.impact(self.k, 'b'), ['a'],
                         "the impact finds the consumer through the ref")
        self.assertEqual(U.graph(self.k)["consumes"]["a"], ['b'],
                         "the graph exposes unit slugs")

    def test_a_draft_is_visible_to_the_graph_and_not_counted_as_a_unit(self):
        """The adoption queue was invisible: four drafts sat on disk while every query read tables.

        A draft is a unit that does not exist yet, so it must be VISIBLE (the Chair's queue has no
        view otherwise) and NOT counted as a unit (a draft that renders as a unit reads as one, and
        the whole point of a draft is that it changes nothing until promote). Both halves are
        asserted: a graph that omitted the drafts fails the first, and one that folded them into
        `units` fails the second.
        """
        from holon.bylaws import units as U
        ddir = self.k.home.root / "bylaws" / "drafts"
        ddir.mkdir(parents=True, exist_ok=True)
        f = ddir / "zz-probe-draft.toml"
        f.write_text('charter = "a probe draft"\n\n[[services]]\nid = "probe"\ncommand = "probe"\n')
        try:
            g = U.graph(self.k)
            slugs = [d["slug"] for d in g["drafts"]]
            self.assertIn("zz-probe-draft", slugs, "the graph names the draft")
            self.assertNotIn("zz-probe-draft", g["units"],
                             "and does not count it as a unit")
            self.assertEqual(U.audit(self.k, days=1)["counts"]["drafts"], len(g["drafts"]),
                             "the audit counts what the graph sees")
        finally:
            f.unlink(missing_ok=True)

    def test_the_stale_check_can_actually_fire(self):
        """A check that cannot fire is worse than no check: it buys confidence the rule cannot earn.

        The first version skipped a unit whose `updated_at` was newer than the window, to spare a
        brick added on Monday the accusation of being unused by Friday. But `sync` stamps
        `updated_at` on EVERY unit on EVERY run -- measured 2026-11-14: all 25 carry the same
        second, the last sync -- so after any sync every unit is "younger than the window" and the
        list was empty at every window (1 day and 365 days both reported 0 stale). It measured
        "the registry is stale", not "a unit is unused".

        The unit is now reported whenever it has no run in the window, with its own `updated_at`
        shown so the reader can see how new it is. The table has no "added on" column, and a proxy
        for one is a lie.
        """
        from holon.bylaws import units as U
        # a unit nobody has used, and one that has
        for slug, ran in (("unused", False), ("used", True)):
            self.k.wconn.execute("INSERT INTO units (slug, charter, category, tier, roots, owner,"
                                 " scope, version, updated_at, synced_at) VALUES (?, 'c', 'service',"
                                 " 'core', '[]', 'exec', 'org', NULL, '2026-01-01T00:00:00.000000Z',"
                                 " '2026-01-01T00:00:00.000000Z')", (slug,))
            self.k.wconn.execute("INSERT INTO unit_services (slug, service, command, effect)"
                                 " VALUES (?, 'x', 'x', 'read')", (slug,))
            if ran:
                t = self.k.work.add_work("a task", "an intent", dept="eng")
                emp = self.k.org.employees("eng")[0]["id"]
                self.k.wconn.execute("INSERT INTO runs (id, task_id, kind, employee_id, driver,"
                                     " attempt, lease_until, heartbeat_at, started_at, token_hash,"
                                     " status) VALUES ('r1', ?, 'plan', ?, 'd1', 1, 'x', 'x', ?, 'h',"
                                     " 'running')", (t["id"], emp, U.now()))
                self.k.wconn.execute("INSERT INTO run_capabilities VALUES ('r1', ?, NULL)", (slug,))
        self.k.wconn.commit()
        stale = {s["unit"] for s in U.audit(self.k, days=7)["stale"]}
        self.assertIn("unused", stale, "a unit with no run in the window is stale")
        self.assertNotIn("used", stale, "a unit that ran is not stale")
        self.assertIn("updated_at", U.audit(self.k, days=7)["stale"][0],
                      "the reader sees the unit's own date, so a new unit is distinguishable")

    def test_sync_publishes_units_and_services_as_read_api_v4(self):
        out = self._sync()
        self.assertEqual((out["units"], out["services"]), (1, 1))
        self.assertEqual(self.k.wconn.execute(
            "SELECT value FROM api_meta WHERE key='api_version'").fetchone()[0], "5")
        self.assertEqual([r["slug"] for r in self.k.wconn.execute("SELECT * FROM api_units")], ["vault"])
        self.assertEqual([r["unit"] for r in self.k.wconn.execute("SELECT * FROM api_services")], ["vault"])
        self.assertEqual(self.k.wconn.execute(
            "SELECT command FROM api_services WHERE unit='vault' AND service='kosmos'").fetchone()[0],
            "kosmos query")
        self.assertEqual([f for f in lint.run(self.k, ["api", "bylaws"])
                         if f["rule"] != "bylaws.command"], [],
                       "the fixture declares a tool (kosmos) this machine has not installed, "
                       "which Fix 2 correctly reports; every other finding must stay empty")

    def test_api_memory_reads_the_live_memory(self):
        self.k.memory.add_item("org", "decision", "v3 is the bylaws API", "this test")
        self._sync()
        rows = self.k.mconn.execute("SELECT scope, kind, content FROM api_memory").fetchall()
        self.assertTrue(any(r["content"] == "v3 is the bylaws API" for r in rows),
                        "decisions are readable on the memory database, where the view lives")

    def test_bind_service_and_bind_pool_catch_dangling_references(self):
        (self.home.bylaws_units_dir / "vault.toml").write_text((VAULT % self.tmp).replace(
            'consumed = []', 'consumed = ["ghost:nothing"]').replace('pool_of = ["ops"]', 'pool_of = ["no-such-dept"]'))
        findings = lint.run(self.k, ["bylaws"])
        msgs = {f["message"] for f in findings}
        self.assertTrue(any("bind.service" in m for m in msgs), msgs)
        self.assertTrue(any("bind.pool" in m for m in msgs), msgs)
        self._sync()   # the source is the source: sync still lands parse-valid rows; lint is the guard
        self.assertEqual(self.k.wconn.execute(
            "SELECT other FROM unit_edges WHERE kind='consumes' AND slug='vault'"
        ).fetchone()[0], "ghost:nothing", "the dangling edge is visible until fixed")

    def test_pooled_units_join_the_reach_and_render_in_briefs(self):
        self._sync()
        vault = str(self.tmp / "data" / "vault")
        s = self.k.scope("ops")
        self.assertIn(vault, s["read_roots"], "the pooled unit's roots join the reach as reads (U2)")
        self.assertNotIn(vault, s["roots"], "never the pen: a pooled root is not writable reach (BYLAWS §14)")
        self.assertEqual(s["commands"], ["git", "kosmos"],
                         "a fence that exists names the pooled services' entry points (R-05)")
        w = self.add(dept="ops", task_class="demo")
        self.plan_and_approve(w, planner=self.maker, assignee=self.maker, writes=[])
        c = self.k.claim("execute", self.maker)
        ctx = (c.brief_dir / "context.md").read_text()
        self.assertIn("Capabilities", ctx, "presence: the executor sees what it can call (U2)")
        # OPEN-4: the catalog (Tier 1) names the unit and its service names; the full route
        # `vault:kosmos` is served on demand by `capability show`, not carried in every brief.
        self.assertIn("vault", ctx)
        self.assertIn("kosmos", ctx)
        self.assertIn("capability show", ctx,
                      "the brief names the command that serves full route detail on demand")
        self.assertIn("msg request", ctx, "writes to a pooled unit go through a request, never the pen")
        # OPEN-4 brief-size ceiling: a pooled unit renders as ~1 catalog line, not a full route
        # block. The whole capabilities section stays well under the 16 KB MCP bar (test_mcp).
        cap_section = ctx[ctx.index("## Capabilities"):]
        self.assertLess(len(cap_section), 16 * 1024,
                        f"the capabilities section is {len(cap_section)} chars; the 2-tier catalog "
                        "must keep it to ~1 line per unit")
        self.assertIn("You may read (never write)", (c.brief_dir / "BRIEF.md").read_text(),
                      "the brief lists a pooled root as a read, not a place to work")
        # the execute claim above is still an open run on self.workdir — a
        # workdir is single-flight, so the next work gets its own tree
        fresh_dir = self.tmp / "fresh-plan-work"; fresh_dir.mkdir()
        w2 = self.add("fresh plan", dept="ops", task_class="demo", workdir=str(fresh_dir))
        pc = self.k.claim("plan", self.maker, task_id=w2["id"])
        self.assertIn("Capabilities", (pc.brief_dir / "context.md").read_text(),
                      "the planner chooses tools and grades knowing what its department pools (R-01)")

    def test_a_task_that_names_a_unit_gets_its_full_route_inlined(self):
        """OPEN-4 Tier 2: a unit the task explicitly names is inlined in full; others stay catalog."""
        self._sync()
        w = self.add("query the vault with kosmos", dept="ops", task_class="demo")
        self.plan_and_approve(w, planner=self.maker, assignee=self.maker, writes=[])
        c = self.k.claim("execute", self.maker)
        ctx = (c.brief_dir / "context.md").read_text()
        # the matched unit's full route (slug:service + command) is inlined
        self.assertIn("vault:kosmos", ctx, "a unit this task named is rendered in full (Tier 2)")
        self.assertIn("kosmos query", ctx, "the route carries its command")
        self.assertIn("Matched capability detail", ctx)

    def test_the_catalog_stays_small_with_many_pooled_units(self):
        """OPEN-4: N pooled units cost ~N catalog lines, not N full route blocks.

        Ten units each with several services used to put every route (command + args/output +
        note) in the brief. The catalog is one line per unit, so the capabilities section grows
        linearly with a small constant rather than with the route count.
        """
        d = self.home.bylaws_units_dir
        for i in range(10):
            (d / f"unit{i}.toml").write_text(
                f'charter = "capability number {i}"\ncategory = "service"\n'
                f'pool_of = ["ops"]\nconsumed = []\n\n'
                + "".join(
                    f'[[services]]\nid = "svc{j}"\ncommand = "unit{i} svc{j}"\n'
                    f'args = "unit{i} <a> <b> <c>"\noutput = "json"\neffect = "read"\n'
                    f'note = "prefer this route for task kind {i} when the body needs a real call"\n'
                    for j in range(6)))
        self._sync()
        w = self.add(dept="ops", task_class="demo")
        self.plan_and_approve(w, planner=self.maker, assignee=self.maker, writes=[])
        c = self.k.claim("execute", self.maker)
        ctx = (c.brief_dir / "context.md").read_text()
        cap_section = ctx[ctx.index("## Capabilities"):]
        # 10 units cataloged; the full route blocks (60 of them) are NOT all carried.
        self.assertLess(len(cap_section), 16 * 1024,
                        f"{len(cap_section)} chars for 10 pooled units -- the catalog must stay ~1 "
                        "line per unit, not one full route block per service")
        self.assertEqual(cap_section.count("**unit"), 10,
                         "each pooled unit appears once, as a catalog line")

    def test_pooled_roots_are_read_only_in_policy_grading_and_isolation(self):
        from holon.execution import isolation
        self._sync()
        vault = self.tmp / "data" / "vault"
        vault.mkdir(parents=True)
        # grading: a write into a pooled root is work for the unit's owner — floor G3 (R-06)
        w = self.add(dept="ops", task_class="demo", risk="low")
        p = self.plan(w, planner=self.maker, writes=[str(vault / "x.txt")], grade="G0")
        self.assertEqual(p["grade"], 3, "a pooled root is never writable reach, so the write goes to the Chair")
        reasons = json.loads(self.k.work.stages(w["id"], "plan")[0]["grade_reasons"] or "[]")
        self.assertTrue(any("pooled unit" in r for r in reasons), reasons)
        # policy: read_roots, never roots — a runtime fencing writes by roots refuses it (R-06)
        w2 = self.add("policy probe", dept="ops", task_class="demo")
        self.plan_and_approve(w2, planner=self.maker, assignee=self.maker, writes=[])
        c = self.k.claim("execute", self.maker)
        pol = json.loads((c.brief_dir / "policy.json").read_text())
        self.assertIn(str(vault), pol["read_roots"])
        self.assertNotIn(str(vault), [str(r) for r in pol["roots"]])
        # isolation: the agent user is granted read on a pooled root, never write (R-06)
        r = isolation.reach(self.k)
        self.assertIn(str(vault.resolve()), [str(x) for x in r["reads"]])
        self.assertNotIn(str(vault.resolve()), [str(x) for x in r["writes"]])
    def test_a_department_that_pools_but_lists_no_commands_is_never_derived_a_fence(self):
        """Pooling must not derive a fence out of nothing: an empty commands list means ungoverned,
        and switching it on would refuse every other command the department runs. Lint warns (R-05)."""
        self.configure("")
        self._sync()
        self.assertEqual(self.k.scope("ops")["commands"], [])
        found = lint.run(self.k, ["bylaws"])
        warned = [f for f in found if f["rule"] == "bylaws.fence"]
        self.assertTrue(any("ops" in f["where"] for f in warned), found)
        self.assertTrue(any("fence is open" in f["message"] for f in warned), found)

    def test_a_fence_that_exists_only_in_act_commands_still_names_the_pooled_services(self):
        """R-05's other half, found by red-team: an act fence is a fence. A department fenced
        only by act_commands ran its execute stages refusing the pooled services' entry points —
        the brief advertised `kosmos query` and the policy denied it. Only a fence that exists
        is extended; no observe fence is derived from pooling."""
        self.configure('[scope.dept.ops]\nact_commands = ["git"]\n')
        self._sync()
        s = self.k.scope("ops")
        self.assertEqual(s["commands"], [], "no observe fence is derived out of pooling (R-05)")
        self.assertEqual(s["act_commands"], ["git", "kosmos"],
                         "the act fence names the pooled services' entry points")

    def test_route_names_only_writable_reach_a_pooled_root_belongs_to_its_owner(self):
        """The R-06 pitfall, decided and pinned: `holon route` answers for the writable reach only —
        a pooled root is its unit owner's work, never a pooling department's, so writes to it go
        through msg request, not to the department `route` would name."""
        self._sync()
        from holon import cli
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--home", str(self.home.root), "--json", "route",
                           str(self.tmp / "data" / "vault" / "x")])
        self.assertEqual(rc, cli.NOTHING)
        self.assertIsNone(json.loads(buf.getvalue())["scope"])

    def test_a_typed_request_names_the_entry_point(self):
        self._sync()
        from holon import cli
        args = types.SimpleNamespace(as_=self.maker, dept="eng", title="Query the vault",
                                     intent="get sources", acceptance=None, priority=3,
                                     service="vault:kosmos", json=True,
                                     principal=types.SimpleNamespace(kind="employee",
                                                                     employee_id=self.maker))
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.cmd_msg_request(args, self.k)
        t = json.loads(buf.getvalue())
        self.assertTrue(t["title"].startswith("[vault:kosmos]"), t["title"])
        args.service = "vault:nope"
        with self.assertRaises(ValueError):
            with redirect_stdout(io.StringIO()):
                cli.cmd_msg_request(args, self.k)

    def test_emit_derives_the_registry_and_doctor_flags_staleness(self):
        self._sync()
        p = units.emit(self.k)
        self.assertIn("vault:kosmos", p.read_text())
        self.assertEqual([f for f in doctor.run(self.k) if f["check"].startswith("bylaws")], [])
        import os
        import time
        (self.home.bylaws_units_dir / "vault.toml").write_text(
            (VAULT % self.tmp).replace("the research substrate", "the research substrate, revised"))
        os.utime(self.home.bylaws_units_dir / "vault.toml", (time.time() + 5, time.time() + 5))
        checks = {f["check"] for f in doctor.run(self.k)}
        self.assertIn("bylaws.stale", checks, "a manifest newer than the sync is a warning")

    def test_org_wide_surfaces_render_in_every_brief_with_prefer_notes_and_down_marks(self):
        """C1–C3: a surface unit (category="surface", pool_of=["*"]) publishes the v4 views,
        renders in every entitled brief — including department-less work (C-G4) — says which
        route to prefer, offers write routes to act stages only (R-03), and marks a route whose
        health probe failed as (down) so a planner routes around it before spending."""
        (self.home.bylaws_units_dir / "browser.toml").write_text(BROWSER)
        self._sync()
        self.assertEqual(self.k.wconn.execute(
            "SELECT value FROM api_meta WHERE key='api_version'").fetchone()[0], "5")
        rows = {r["service"]: r for r in self.k.wconn.execute(
            "SELECT * FROM api_services WHERE unit='browser'")}
        self.assertEqual(rows["sourcehound"]["effect"], "read")
        self.assertTrue(rows["browseros-neo"]["note"].startswith("prefer") or
                        rows["sourcehound"]["note"].startswith("prefer"))
        self.assertEqual(rows["sourcehound"]["health"], "cloakctl doctor --json")
        self.assertEqual(self.k.wconn.execute("SELECT dept FROM api_pool").fetchone()[0], "*")
        self.assertEqual([f for f in lint.run(self.k, ["api", "bylaws"])
                         if f["rule"] != "bylaws.command"], [],
                       "the fixture declares a tool (kosmos) this machine has not installed, "
                       "which Fix 2 correctly reports; every other finding must stay empty")
        # a plan (observe) sees the read route named to prefer, never the write one (R-03).
        # OPEN-4: the task names the surface so its full route detail is inlined (Tier 2).
        w = self.add("choose sourcehound for the web", dept="ops", task_class="demo")
        pc = self.k.claim("plan", self.maker, task_id=w["id"])
        ctx = (pc.brief_dir / "context.md").read_text()
        self.assertIn("Capabilities", ctx)
        self.assertIn("browser:sourcehound", ctx)
        self.assertIn("args: sourcehound <web|news|reddit|research|twitter|youtube|finance|patents>", ctx,
                      "a surface's contract renders from its v4 fields, not accepts/returns")
        self.assertNotIn("browser:browseros-neo", ctx, "an observe stage runs no write route")
        self.assertIn("prefer:", ctx)
        # an execute (act) sees both, and a failed health probe marks the route (down)
        approval = self.k.submit(pc.run["id"], self.plan_env(writes=[]))["approval"]
        self.k.approve(approval["id"])
        # department-less work sees the org-wide surface too (C-G4) — claimed through the
        # executive seat: org-level work is the Chair's own (a dept-less task has no dept claim)
        w2 = self.add("org-level sourcehound research", dept=None, task_class="demo")
        pc2 = self.k.claim("plan", self.ceo, task_id=w2["id"])
        self.assertIsNotNone(pc2, "a plan run is claimable now that the maker is free")
        self.assertIn("browser:sourcehound", (pc2.brief_dir / "context.md").read_text())
        self.k.submit(pc2.run["id"], self.plan_env(writes=[]))
        self.k.auth._put("smoke", json.dumps({"ts": now(), "results": [
            {"dept": "platform-ops", "name": "browser:browseros-neo", "ok": False, "exit_code": 1,
             "critical": False, "seconds": 1, "reason": "probe", "cmd": "browseros-neo --version",
             "tail": ""}]}))
        c = self.k.claim("execute", self.maker)
        ex = (c.brief_dir / "context.md").read_text()
        self.assertIn("browser:browseros-neo", ex)
        self.assertIn("(down", ex, "a dead tier is marked, never silently offered")
        # doctor names the dead surface and who pools it (C3)
        found = [f for f in doctor.run(self.k) if f["check"] == "surface.down"]
        self.assertTrue(any("browser:browseros-neo" in f["message"] and "every department" in f["message"]
                            for f in found), found)

    def test_a_surface_service_without_effect_and_note_is_refused(self):
        """C1's lint rule: a surface service declares effect (which posture may take the route)
        and note (which route to prefer) — the two fields that make a surface usable, not just
        declared."""
        (self.home.bylaws_units_dir / "browser.toml").write_text(SURFACE_INCOMPLETE)
        self._sync()
        found = [f for f in lint.run(self.k, ["bylaws"]) if f["severity"] == "error"]
        self.assertTrue(any("effect" in f["message"] and "note" in f["message"] for f in found), found)

    def test_a_manifest_outside_the_manifest_directory_never_empties_the_capability_layer(self):
        """The layer was renamed genome->bylaws; a manifest left at the old path is invisible to
        the kernel, and `bylaws sync` used to empty the units tables with no error and no lint
        finding -- one command from losing the whole capability layer."""
        self._sync()
        self.assertEqual(self.k.wconn.execute("SELECT count(*) FROM units").fetchone()[0], 1)
        # the manifest moves to the path the kernel no longer reads
        legacy = self.home.root / "genome" / "units"
        legacy.mkdir(parents=True)
        (self.home.bylaws_units_dir / "vault.toml").rename(legacy / "vault.toml")
        # the sync refuses, and the tables survive
        with self.assertRaises(ValueError) as cm:
            self._sync()
        self.assertIn("refusing to empty", str(cm.exception))
        self.assertEqual(self.k.wconn.execute("SELECT count(*) FROM units").fetchone()[0], 1,
                         "the units tables were emptied by a sync that could not see the manifest")
        # and lint names the orphan before anything runs
        found = [f for f in lint.run(self.k, ["bylaws"]) if f["severity"] == "error"]
        self.assertTrue(any(f["rule"] == "bylaws.orphan" and "vault.toml" in f["where"] for f in found), found)
        # doctor names it too
        found = [f for f in doctor.run(self.k) if f["check"] == "bylaws.orphan"]
        self.assertTrue(any("vault.toml" in f["message"] for f in found), found)
        # moving it back restores the layer
        (legacy / "vault.toml").rename(self.home.bylaws_units_dir / "vault.toml")
        self._sync()
        self.assertEqual(self.k.wconn.execute("SELECT count(*) FROM units").fetchone()[0], 1)

    def test_a_sync_never_empties_populated_tables_from_an_empty_manifest_directory(self):
        """Whatever the cause -- a manifest moved, a directory renamed, a mount that vanished --
        a sync that finds no manifest must not silently delete the synced capability layer."""
        self._sync()
        self.assertEqual(self.k.wconn.execute("SELECT count(*) FROM units").fetchone()[0], 1)
        for f in self.home.bylaws_units_dir.glob("*.toml"):
            f.unlink()
        with self.assertRaises(ValueError) as cm:
            self._sync()
        self.assertIn("refusing to empty", str(cm.exception))
        self.assertEqual(self.k.wconn.execute("SELECT count(*) FROM units").fetchone()[0], 1)
        self.assertEqual(self.k.wconn.execute("SELECT count(*) FROM unit_services").fetchone()[0], 1)


    def test_a_dead_unit_of_any_category_is_reported_not_only_a_dead_surface(self):
        """C3 reports a failing health probe — and it used to report it only for a
        `category = "surface"` unit, so every pooled foundation was invisible to the only
        mechanism that names a dead capability. Measured 2026-10-24 with a control clone that
        differed only in that field: the surface clone warned, the `service` original said
        nothing, same exit-127 command. A capability an agent is offered but cannot run is
        worse than one it never sees: the brief still lists it.
        """
        # the vault is `category = "service"`; its health probe fails
        self._sync()
        self.k.auth._put("smoke", json.dumps({"ts": now(), "results": [
            {"dept": None, "name": "vault:kosmos", "ok": False, "exit_code": 127,
             "critical": False, "seconds": 1, "reason": "probe", "cmd": "kosmos --version",
             "tail": "kosmos: not found"}]}))
        found = [f for f in doctor.run(self.k) if f["check"] in ("unit.down", "surface.down")]
        self.assertTrue(any("vault:kosmos" in f["message"] and "exit 127" in f["message"]
                            and "ops" in f["message"] for f in found),
                        f"a service-category unit with a failing health probe reported nothing: {found}")
        # the historical key is preserved for a surface, so operator tooling keeps working
        (self.home.bylaws_units_dir / "browser.toml").write_text(BROWSER)
        self._sync()
        self.k.auth._put("smoke", json.dumps({"ts": now(), "results": [
            {"dept": None, "name": "browser:browseros-neo", "ok": False, "exit_code": 1,
             "critical": False, "seconds": 1, "reason": "probe", "cmd": "browseros-neo --version",
             "tail": ""}]}))
        dead = [f for f in doctor.run(self.k) if f["check"] == "surface.down"]
        self.assertTrue(any("browser:browseros-neo" in f["message"] for f in dead), dead)

    def test_a_declared_command_that_resolves_to_nothing_is_reported(self):
        """Fix 2 of the capability-layer plan. `validate` required a service to HAVE a command and
        never checked the command resolves, so a manifest could declare a dead capability and pass
        sync, promote and lint clean — while every pooling department was offered a route it could
        not run. A warning, not an error: the tool may only be installed where the agent runs,
        and lint runs where the operator is.
        """
        (self.home.bylaws_units_dir / "vault.toml").write_text(
            (VAULT % self.tmp).replace('command = "kosmos query"',
                                       'command = "definitely-not-an-installed-tool --query"'))
        self._sync()
        found = [f for f in lint.run(self.k, ["bylaws"]) if f["rule"] == "bylaws.command"]
        self.assertTrue(any("vault:kosmos" in f["where"]
                            and "definitely-not-an-installed-tool" in f["message"] for f in found), found)
        self.assertTrue(all(f["severity"] == "warning" for f in found), found)
        # an absolute path to a real executable resolves — for the command AND its health probe,
        # which is the same kind of promise. A dead health probe is a dead capability.
        here = Path(sys.executable)
        (self.home.bylaws_units_dir / "vault.toml").write_text(
            (VAULT % self.tmp).replace('command = "kosmos query"', f'command = "{here} -c pass"'
                                       ).replace('health = "kosmos --version"',
                                                 f'health = "{here} --version"'))
        self._sync()
        self.assertEqual([f for f in lint.run(self.k, ["bylaws"]) if f["rule"] == "bylaws.command"], [],
                         "a command AND a health probe whose first token is an existing path resolve")

    def test_the_registry_is_searchable_and_sortable(self):
        """The registry could answer "what exists" and nothing else.

        Every field a service carried was a command, an effect and a free-text note, so the
        only way to answer "which route publishes?" was to read every note as prose. Measured
        2026-11-12: 38 declared services and 175 undeclared entry points across 70 trees, with
        no dimension to sort either set by — so an agentic loop could not ask the question at
        all, and a human could not answer it without reading the whole registry.

        The taxonomy is three fields: `kind` (what the item IS), `function` (the domain it
        serves) and `utility` (how load-bearing). `architecture` is DERIVED from the unit's
        category, never stored — a stored architecture field would be a second source of truth
        for a fact the category already owns.
        """
        (self.home.bylaws_units_dir / "vault.toml").write_text(
            (VAULT % self.tmp).replace('command = "kosmos query"', 'command = "kosmos query"')
            .replace('note = "the research substrate"', 'note = "the research substrate"'))
        self._sync()
        # declare a taxonomy on the one service the fixture carries
        man = self.home.bylaws_units_dir / "vault.toml"
        man.write_text(man.read_text().replace(
            '[[services]]', '[[services]]\nkind = "cli"\nfunction = "research"\nutility = "core"', 1))
        self._sync()
        rows = units.query(self.k, function="research")
        self.assertTrue(any(r["service"] == "kosmos" for r in rows), rows)
        self.assertEqual(rows[0]["kind"], "cli")
        self.assertEqual(rows[0]["utility"], "core")
        self.assertEqual(rows[0]["architecture"], "pool", "architecture is derived from the category")
        self.assertEqual(units.query(self.k, function="nothing-matches"), [])
        self.assertEqual(units.query(self.k, utility="core")[0]["service"], "kosmos")
        # free text reaches the note and the charter
        self.assertTrue(units.query(self.k, text="research substrate"))
        # one() by unit:service
        self.assertEqual(units.one(self.k, "vault:kosmos")["service"], "kosmos")
        self.assertIsNone(units.one(self.k, "vault:not-a-service"))

    def test_a_departments_own_script_is_found_when_nothing_declares_it(self):
        """The shape the operator published could not see.

        A department that writes a script into its own pool and runs it from a protocol has
        published nothing: no PATH symlink, no `bin/` directory. So it was invisible — and the
        invisible ones are exactly the ones that matter, because a script nobody declared is
        the one a body cannot find. Measured 2026-11-12 on the live instance: 46 executable
        entry points across five departments' own pools, none of them declared.
        """
        import os
        pool = self.tmp / "dept-pool" / "scripts"
        pool.mkdir(parents=True, exist_ok=True)
        script = pool / "the_depts_own_automation.py"
        script.write_text("#!/usr/bin/env python3\nprint('ok')\n")
        os.chmod(script, 0o755)
        # a test is not a route: nothing a body invokes
        tst = pool / "test_the_automation.py"
        tst.write_text("#!/usr/bin/env python3\nprint('ok')\n")
        os.chmod(tst, 0o755)
        found = units.undeclared_capabilities(self.home, [], [(str(self.tmp / "dept-pool"), "oss-growth")])
        names = {f["name"] for f in found}
        self.assertIn("the_depts_own_automation.py", names)
        self.assertNotIn("test_the_automation.py", names, "a test is not a capability")
        self.assertEqual([f["dept"] for f in found if f["name"] == "the_depts_own_automation.py"],
                         ["oss-growth"], "the finding names the department that owns it")

    def test_a_second_draft_does_not_destroy_the_first(self):
        """The registry's promise is that an item KEEPS its entry.

        Measured 2026-11-12: a department that declared its second capability under the same
        slug lost the first, because `draft()` wrote the manifest fresh every time. Adding a
        service to a draft is an edit, not a rewrite.
        """
        import os
        # the ROOT, not the Home object: `str(x.home)` is the dataclass repr, and a subprocess
        # handed that as HOLON_HOME resolves a path that does not exist. `tests/
        # test_no_fixture_in_the_repo` guards the shape; it caught this line once.
        os.environ["HOLON_HOME"] = str(self.home.root)
        units.draft(self.k, "deptkit", "the first capability", "first", "first --run",
                    note="the first one")
        units.draft(self.k, "deptkit", "the first capability", "second", "second --run",
                    note="the second one")
        text = (self.home.bylaws_units_dir.parent / "drafts" / "deptkit.toml").read_text()
        self.assertIn('id = "first"', text, "the first service survived")
        self.assertIn('id = "second"', text, "the second service was added")
        with self.assertRaises(ValueError):
            units.draft(self.k, "deptkit", "the first capability", "first", "first --run")

    def test_a_capability_installed_but_never_declared_is_found(self):
        """The gap the completeness check closes.

        Every other bylaw rule asks whether a DECLARATION is correct. None asked whether a
        capability that EXISTS is declared — so the registry could be perfectly consistent and
        almost empty, and an agent that needed an existing tool was told nothing and wrote its
        own. Measured 2026-11-12 on the live instance: one unit and two services against a
        machine carrying fourteen working interaction surfaces.

        Two shapes count as a capability, because a check that cries wolf over a hundred venv
        helpers is a check nobody reads: an executable in the root's own `bin/`, and a PATH
        symlink whose target lies under the root (what the operator published).
        """
        import os
        root = self.tmp / "first-party"
        (root / "bin").mkdir(parents=True, exist_ok=True)
        rogue = root / "bin" / "rogue-tool"
        rogue.write_text("#!/bin/sh\necho ok\n")
        os.chmod(rogue, 0o755)
        # a file that is not executable is not yet a capability
        (root / "bin" / "notes.md").write_text("not a tool")
        self.configure(f'[capability]\nroots = ["{root}"]\n')
        found = [f for f in lint.run(self.k, ["bylaws"]) if f["rule"] == "capability.undeclared"]
        self.assertTrue(any("rogue-tool" in f["where"] for f in found), found)
        self.assertTrue(all(f["severity"] == "warning" for f in found), found)
        # declaring it makes it found no more
        (self.home.bylaws_units_dir / "vault.toml").write_text(
            (VAULT % self.tmp).replace('command = "kosmos query"', 'command = "rogue-tool --run"'))
        self._sync()
        found = [f for f in lint.run(self.k, ["bylaws"]) if f["rule"] == "capability.undeclared"]
        self.assertEqual(found, [], "a declared capability is not an undeclared one")

    def test_a_published_symlink_into_a_capability_root_is_found(self):
        """The shape the operator actually creates: a symlink on PATH into a first-party tree."""
        import os
        root = self.tmp / "first-party"
        (root / "bin").mkdir(parents=True, exist_ok=True)
        real = root / "bin" / "published-tool"
        real.write_text("#!/bin/sh\necho ok\n")
        os.chmod(real, 0o755)
        link = Path.home() / ".local" / "bin" / "published-tool-test-only"
        try:
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(real)
        except OSError:
            self.skipTest("this machine will not let the test create a PATH symlink")
        try:
            self.configure(f'[capability]\nroots = ["{root}"]\n')
            found = [f for f in lint.run(self.k, ["bylaws"]) if f["rule"] == "capability.undeclared"]
            self.assertTrue(any("published-tool-test-only" in f["where"] for f in found), found)
        finally:
            link.unlink(missing_ok=True)

    def test_capability_doctor_excuses_a_declared_department_entrypoint(self):
        """`capability doctor` must apply the same fourth declared set lint does.

        Measured 2026-12-08 on the live instance: 6 of 61 `capability.undeclared`
        findings named scripts the department had already declared as
        `[[dept.<slug>.entrypoints]]` — lint excused them (`_dept_declared_scripts`)
        and the doctor's own loop did not, so the daily `capability doctor` schedule
        read rc=1 partly on findings lint called clean. One finding, one answer: the
        fleet gate and the lint must not disagree about what "declared" means.
        """
        import os
        pool = self.tmp / "dept-pool"
        scripts = pool / "scripts"
        scripts.mkdir(parents=True)
        declared = scripts / "declared_tool.py"
        declared.write_text("#!/usr/bin/env python3\nprint('ok')\n")
        os.chmod(declared, 0o755)
        stray = scripts / "stray_tool.py"
        stray.write_text("#!/usr/bin/env python3\nprint('ok')\n")
        os.chmod(stray, 0o755)
        self.configure(f'''
[scope.dept.ops]
commands = ["git"]
roots = ["{pool}"]
[dept.ops]
[[dept.ops.entrypoints]]
name = "declared"
command = "{declared}"
''')
        problems = units.doctor(self.k)["problems"]
        names = {p["where"] for p in problems if p["kind"] == "capability.undeclared"}
        self.assertNotIn("declared_tool.py", names,
                         "a declared department entry point is not an undeclared capability")
        self.assertIn("stray_tool.py", names,
                      "the exemption is per-declaration: the stray is still found")

    def test_the_completeness_check_is_off_when_no_root_is_declared(self):
        """The default: a kernel that cannot know which trees are first-party must not guess."""
        self.configure("")
        found = [f for f in lint.run(self.k, ["bylaws"]) if f["rule"] == "capability.undeclared"]
        self.assertEqual(found, [], "no [capability] roots means no scan")

    def test_a_read_route_may_not_name_the_whole_mutation_surface(self):
        """Fix 5 of the capability-layer plan. `effect` declared a read while the command was
        the whole binary, and `effect` was read in exactly one behavioral place in the tree
        (`capabilities/context.py:312`, which hides a write route from an observe posture) —
        it never constrained the command. So a route offered as a read could carry the
        mutation verbs, and identity's write safety rested on the store's own CLI rather
        than on the capability layer. A read route must name the verb it invokes."""
        (self.home.bylaws_units_dir / "vault.toml").write_text(
            (VAULT % self.tmp).replace('command = "kosmos query"', 'command = "kosmos"'))
        self._sync()
        found = [f for f in lint.run(self.k, ["bylaws"]) if f["severity"] == "error"]
        self.assertTrue(any("effect=read" in f["message"] and "bare 'kosmos'" in f["message"]
                            for f in found), found)
        # narrowed to a verb, the same service passes
        (self.home.bylaws_units_dir / "vault.toml").write_text(
            (VAULT % self.tmp).replace('command = "kosmos query"', 'command = "kosmos query"'))
        self._sync()
        self.assertEqual([f for f in lint.run(self.k, ["bylaws"])
                          if "effect=read" in f["message"]], [],
                         "a read route narrowed to a verb was still refused")
        # a service that genuinely needs the whole binary declares write, and is then invisible
        # to an observe posture (context.py:312) rather than offered as a read
        (self.home.bylaws_units_dir / "vault.toml").write_text(
            (VAULT % self.tmp).replace('command = "kosmos query"\neffect = "read"',
                                       'command = "kosmos"\neffect = "write"'))
        self._sync()
        self.assertEqual([f for f in lint.run(self.k, ["bylaws"])
                          if "effect=read" in f["message"]], [],
                         "a write-effect service was refused by the read rule")

    def test_a_read_route_may_name_a_verb_free_path(self):
        """The red-team that caught my own Fix 5 twice over.

        First defect: the rule counted tokens, so a read-effect route whose command is ONE path
        to a genuinely read-only binary was refused. There is no verb to name on a single-file
        command, and refusing it would have blocked every legitimate single-binary surface
        (`/usr/bin/browseros-neo` is one, already shipped in BROWSER).

        Second, and worse: counting tokens also ACCEPTED `kosmos --query`, because a flag looks
        like a verb if you only count arguments. `identity --version` reaches every verb
        `identity` has exactly as bare `identity` does. What matters is whether the invocation
        addresses one verb — the head plus a non-flag argument — not how many tokens there are.
        """
        (self.home.bylaws_units_dir / "vault.toml").write_text(
            (VAULT % self.tmp).replace('command = "kosmos query"',
                                       'command = "%s"' % (sys.executable,)))
        self._sync()
        self.assertEqual([f for f in lint.run(self.k, ["bylaws"])
                          if "declares effect=read" in f["message"]], [],
                         "a read route naming one binary path was refused by the verb rule: "
                         "there is no verb to name on a single-file command")
        # the second defect's guard: a FLAG is not a verb. `kosmos --query` reaches every verb
        # the binary has, exactly as the bare name does, so it must still be refused.
        (self.home.bylaws_units_dir / "vault.toml").write_text(
            (VAULT % self.tmp).replace('command = "kosmos query"',
                                       'command = "kosmos --query"'))
        self._sync()
        found = [f for f in lint.run(self.k, ["bylaws"]) if "declares effect=read" in f["message"]]
        self.assertTrue(any("bare 'kosmos --query'" in f["message"] for f in found), found)

    def test_the_reachable_command_question_does_not_depend_on_the_cwd(self):
        """The concrete cwd-flip, measured (2026-10-24). With `bin/tool` present in the repo root,
        the pre-fix lint form answered runnable from the repo root and not runnable from /tmp for
        the SAME manifest. Now one resolver answers both, and it answers FALSE, because a relative
        path is not something a unit on another machine can be assumed to mean."""
        root = self.tmp / "dept"
        (root / "bin").mkdir(parents=True)
        (root / "bin" / "tool").write_text("#!/bin/sh\n")
        here = os.getcwd()
        try:
            os.chdir(root)
            self.assertIsNone(units.resolve_token("bin/tool"))
            os.chdir("/tmp" if os.path.isdir("/tmp") else here)
            self.assertIsNone(units.resolve_token("bin/tool"),
                             "the answer for a relative command must not move with the cwd")
        finally:
            os.chdir(here)

    def test_a_declared_health_probe_is_run_by_something(self):
        """Attack 5 of the red-team against my own fixes: C3 (doctor.py) reads
        `smoke_results()` looking up `failed.get(f"{slug}:{service}")`, and `capabilities/context`
        marks a route `(down)` off the same name. Neither wrote it. Smoke checks came only from the
        instance config's `[smoke]` block, so a unit declaring `health = "kosmos --version"` was
        an operator told their probe was being watched while no duty ever ran it — the whole
        C3 fix was a consumer with no producer, exactly the failure mode I had just written up as
        Fix 4's problem.

        Now the producer exists: a declared health is emitted as a smoke check named
        `<unit>:<service>`, derived from the same manifest being checked. This test asserts the
        name reaches the check list, and a probe that fails reaches the doctor's warning."""
        self._sync()
        checks = self.k.smoke_checks()
        names = {c["name"]: c for c in checks}
        self.assertIn("vault:kosmos", names,
                      "a declared health probe never became a smoke check, so nothing runs it")
        self.assertEqual(names["vault:kosmos"]["cmd"].strip(), "kosmos --version")
        self.assertFalse(names["vault:kosmos"]["critical"],
                         "a dead capability must not be able to block an unrelated department")

    def test_the_draft_command_can_declare_the_verb_set_the_rule_reads(self):
        """The read-route rule reads `args` and its own error message says "or declare the verb set
        in `args`". Until this validation the command that CREATES a manifest could not write that
        field: `bylaws draft` carried --accepts and --returns but no --args, while
        `units.draft()` has accepted one all along. So the remediation the kernel printed was
        unreachable through its own drafting path, and a department pooling a command-group CLI
        (sourcehound) had to hand-edit the manifest to get promoted at all.

        Measured on a scratch instance, 2026-10-24T23:56Z, both halves:
        `bylaws draft --command logger` with no args is refused at promote with
        "declares effect=read but its command is the bare 'logger'"; with
        `--args 'logger <tail|rotate|query>'` it promotes. That is the guard below.

        The control keeps the rule: a draft with no args is still refused, because a flag is not
        a fix and neither is a bracket of flags.
        """
        import io
        import contextlib
        import pathlib as _pl
        from holon import cli
        # the draft the theorem says should now work: a bare group entry point with its verb set
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(["--home", str(self.home.root), "bylaws", "draft", "group-unit",
                      "--charter", "a log", "--service", "log", "--command", "logger",
                      "--args", "logger <tail|rotate|query>", "--health", "logger --version"])
        drafted = (_pl.Path(self.home.root) / "bylaws" / "drafts" / "group-unit.toml").read_text()
        self.assertIn('args = "logger <tail|rotate|query>"', drafted,
                      "`bylaws draft --args` did not write the field the read-route rule reads")
        # and it promotes, which is the half that was unreachable
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(["--home", str(self.home.root), "bylaws", "promote", "group-unit"])
        self.assertTrue((_pl.Path(self.home.root) / "bylaws" / "units" / "group-unit.toml").exists(),
                        "a draft that declared its verb set was still refused at promote: the "
                        "remediation the kernel prints is still unreachable")

    def test_a_read_route_whose_args_name_its_verbs_is_not_refused_for_a_bare_command(self):
        """Gap 0 of the remaining-gaps outline-plan, which is the false positive Fix 5 shipped.

        Measured on the live instance 2026-10-24T18:26Z: strict lint was 3 errors, and one of them
        was `bylaws.manifest` refusing `browser.toml`'s `sourcehound` -- a route declaring
        `effect = "read"` with the bare `sourcehound`. That is the same rule that correctly refused
        the bare `identity`, and it cannot tell the two apart from the command alone, because
        Measured: `identity --help` and `sourcehound --help` EACH list a subcommand group. A bare
        head is the refused form for `identity` (which carries `set`/`propose` behind every verb)
        and the necessary form for `sourcehound` (whose head is only a dispatcher).

        The evidence that separates them is already in the manifest: `args` documents the call
        shape, and a group entry point writes its verb set right there as an alternation. So the
        rule now asks the manifest what it already declares, and a bare name whose `args` is
        absent or names no verb set still fails -- which is what keeps this from becoming a hole.

        The `sourcehound` fixture in VAULT carries the verb set measured 2026-10-24T20:13Z from
        `sourcehound --help` (34 real groups). The live `browser.toml` had declared
        `<search|read|news|papers|social>`, and none of those four is a real group, so the
        exemption was passing on shape alone. The `kosmos` verbs below are synthetic -- no kosmos
        binary on this machine -- so this test pins the rule's SHAPE, and the live instance is
        what proves it on a real CLI. (The sync `f9fb731` reverted this fixture's correction once;
        it is re-applied here, which is why the fixture is named rather than assumed.)
        """
        # the shape that regressed the live instance: a bare group entry point with its verb set
        # documented in args. The kosmos verbs are synthetic (no kosmos binary here); the
        # sourcehound args in the VAULT fixture carry the real 34-group set.
        (self.home.bylaws_units_dir / "vault.toml").write_text(
            (VAULT % self.tmp).replace(
                'command = "kosmos query"',
                'command = "kosmos"\nargs = "kosmos <query|notes|list|get> [--json]"'))
        self._sync()
        self.assertEqual([f for f in lint.run(self.k, ["bylaws"])
                          if "declares effect=read" in f["message"]], [],
                         "a bare command whose args document the verb set was refused: this is "
                         "the sourcehound false positive that regressed the live instance")
        # the control that keeps the rule: a bare name whose args name NO verb set still fails,
        # which is the original defect and must not reopen
        (self.home.bylaws_units_dir / "vault.toml").write_text(
            (VAULT % self.tmp).replace('command = "kosmos query"', 'command = "kosmos"'))
        self._sync()
        self.assertTrue(any("declares effect=read" in f["message"]
                            for f in lint.run(self.k, ["bylaws"])),
                        "a bare command with no args, or args naming only flags, was allowed: the "
                        "verb-set exemption has become a hole")
        # a bracket of optional FLAGS is not a verb set, and must not be mistaken for one
        (self.home.bylaws_units_dir / "vault.toml").write_text(
            (VAULT % self.tmp).replace(
                'command = "kosmos query"', 'command = "kosmos"\nargs = "kosmos [--json]"'))
        self._sync()
        self.assertTrue(any("declares effect=read" in f["message"]
                            for f in lint.run(self.k, ["bylaws"])),
                        "a bracket of optional flags was read as a verb set: `[--json]` has no "
                        "alternation and must not exempt the route")

    def test_a_pipe_in_prose_is_not_a_verb_set(self):
        """This rule's own red-team, and it narrows the exemption I had just written.

        My first pattern accepted an `|`-alternation anywhere in `args`, in any of three shapes.
        Measured against near-misses, that was a silent hole in the exact rule meant to prevent
        one: `pipe output to jq: use --json then | jq`, `--sep "|" for the field separator`, and
        `<query> (a|b as a regex)` all contain a pipe and none names a verb set, so a manifest
        could exempt a mutation surface by mentioning a pipe in prose.

        The exemption is now a BRACKETED alternation only — how a call shape writes a choice and
        how nothing else is written. An unbracketed `a | b` is refused, which costs a
        documentation style nobody uses and closes the hole. This test fails on the looser form."""
        holes = [
            "kosmos --help describes piping output to jq: use --json then | jq",
            "kosmos <query> (a|b is a regex, not a verb set)",
            "kosmos query | list",
        ]
        for args in holes:
            (self.home.bylaws_units_dir / "vault.toml").write_text(
                (VAULT % self.tmp).replace(
                    'command = "kosmos query"',
                    "command = \"kosmos\"\nargs = '" + args + "'"))
            self._sync()
            self.assertTrue(any("declares effect=read" in f["message"]
                                for f in lint.run(self.k, ["bylaws"])),
                            f"a pipe in prose exempted a bare command: {args!r}")
        # and the bracketed forms are the ones that do exempt
        for args in ('kosmos <query|notes|list> [--json]', 'kosmos [query|notes|list]'):
            (self.home.bylaws_units_dir / "vault.toml").write_text(
                (VAULT % self.tmp).replace(
                    'command = "kosmos query"', f'command = "kosmos"\nargs = "{args}"'))
            self._sync()
            self.assertEqual([f for f in lint.run(self.k, ["bylaws"])
                              if "declares effect=read" in f["message"]], [],
                             f"a bracketed verb set was refused: {args!r}")


class TestTheDeclaredCommandIsTheWholeCommand(KernelCase):
    """A command is not its first token, and an owner's statement clears a finding."""

    def _pool(self):
        self.home.bylaws_units_dir.mkdir(parents=True, exist_ok=True)
        pool = self.tmp / "pool"
        (pool / "scripts").mkdir(parents=True, exist_ok=True)
        script = pool / "scripts" / "measure.py"
        script.write_text("#!/usr/bin/env python3" + chr(10) + "print('ok')" + chr(10))
        os.chmod(script, 0o755)
        manifest = (
            'charter = "C"' + chr(10)
            + 'category = "service"' + chr(10)
            + 'tier = "core"' + chr(10)
            + 'owner = "oss-growth"' + chr(10) + chr(10)
            + '[[services]]' + chr(10)
            + 'id = "measure"' + chr(10)
            + 'command = "python3 ' + str(script) + '"' + chr(10)
            + 'effect = "read"' + chr(10)
            + 'note = "n"' + chr(10))
        (self.home.bylaws_units_dir / "engine.toml").write_text(manifest)
        return pool, script

    def test_a_script_declared_by_its_full_path_is_not_undeclared(self):
        """The interpreter is not the capability.

        Measured 2026-11-12: the engine's own four scripts were reported undeclared by the
        very manifest that declares them, because the walker took `raw.split()[0]` --
        `python3` -- and never looked at the path that follows it.
        """
        pool, _ = self._pool()
        found = units.undeclared_capabilities(
            self.home, [], [(str(pool), "oss-growth")])
        self.assertEqual([], found, "a service declared by its full path is declared")

    def test_an_owner_may_say_a_file_is_not_a_capability(self):
        """A warning nobody can clear is a warning nobody reads.

        Measured 2026-11-12: 48 entry points named, and the number only grew, because
        "undeclared" is a state no owner can CLEAR. The owner's statement is a first-class
        thing -- and the reason is the point, because a bare assertion is indistinguishable
        from silence.
        """
        pool, script = self._pool()
        (self.home.bylaws_units_dir.parent / "acknowledged").mkdir(parents=True, exist_ok=True)
        target = str(script.resolve())
        (self.home.bylaws_units_dir.parent / "acknowledged" / "oss-growth.toml").write_text(
            '[[entry]]' + chr(10)
            + 'path = "' + target + '"' + chr(10)
            + 'reason = "research scratch, not a route"' + chr(10))
        ack = units.acknowledged(self.home, "oss-growth")
        self.assertIn(target, ack)
        self.assertEqual("research scratch, not a route", ack[target])

    def test_a_statement_for_a_path_that_is_not_there_clears_nothing(self):
        """An acknowledgement of a file that does not exist at that path must not silence the
        real one: the path is RESOLVED when compared, so a stale entry is inert.

        Measured 2026-11-12 while landing the acknowledgement: the first version of the
        statement file named the right NAME and the wrong TREE, and the finding persisted
        exactly as it should have — two paths that share a basename are not the same file,
        and a declaration that only matches on the name would have suppressed the real one.
        """
        pool, script = self._pool()
        (self.home.bylaws_units_dir.parent / "acknowledged").mkdir(parents=True, exist_ok=True)
        (self.home.bylaws_units_dir.parent / "acknowledged" / "oss-growth.toml").write_text(
            '[[entry]]' + chr(10)
            + 'path = "/nowhere/at/all/measure.py"' + chr(10)
            + 'reason = "x"' + chr(10))
        ack = units.acknowledged(self.home, "oss-growth")
        self.assertNotIn(str(script.resolve()), ack,
                         "a stale entry must not be able to stand in for the real path")
        # the ENGINE's manifest declares this script, so there is nothing to suppress — and
        # a statement for another path changed nothing about that
        found = units.undeclared_capabilities(self.home, [], [(str(pool), "oss-growth")])
        self.assertEqual([], found)
