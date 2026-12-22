"""Core primitives: ids, cron, the result contract, migrations (incl. converting pre-graph instances),
memory, context, grading, and the agnosticism guarantees."""

import ast
import contextlib
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from datetime import datetime, timedelta, timezone
from importlib import resources
from pathlib import Path

from holon.capabilities.context import compile_context
from holon.core import contract, vocab
from holon.core.contract import EnvelopeError
from holon.core.db import connect, log_event, migrate, walk_chain
from holon.core.ids import new_id, ulid
from holon.execution.cron import Cron, CronError
from holon.execution.drivers import extract_last_json
from holon.execution.grading import grade_plan
from holon.execution.service import Kernel
from tests.helpers import KernelCase

PKG = Path(__file__).resolve().parents[1] / "holon"
REPO = PKG.parent


class Ids(unittest.TestCase):
    def test_sortable_and_unique(self):
        ids = [ulid() for _ in range(2000)]
        self.assertEqual(ids, sorted(ids))
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(new_id("task").startswith("tsk_"))


class CronTests(unittest.TestCase):
    def test_next_after(self):
        base = datetime(2026, 10, 12, 10, 7, tzinfo=timezone.utc)  # a Monday
        self.assertEqual(Cron("*/15 * * * *").next_after(base), base.replace(minute=15))
        self.assertEqual(Cron("0 9 * * *").next_after(base), datetime(2026, 10, 13, 9, 0, tzinfo=timezone.utc))
        self.assertEqual(Cron("30 8 * * 0").next_after(base), datetime(2026, 10, 18, 8, 30, tzinfo=timezone.utc))
        self.assertEqual(Cron("0 0 1 1 *").next_after(base), datetime(2027, 1, 1, 0, 0, tzinfo=timezone.utc))

    def test_rejects_bad_expressions(self):
        for bad in ("* * * *", "61 * * * *", "*/0 * * * *", "a b c d e"):
            with self.assertRaises(CronError):
                Cron(bad)


class Contract(unittest.TestCase):
    def test_a_bad_label_on_a_learning_is_dropped_not_fatal(self):
        env = contract.validate("retro", {"summary": "s", "cause": "c",
                                          "learnings": [{"content": "x", "kind": "insight", "confidence": "sure"}]})
        self.assertEqual(env["learnings"], [{"content": "x"}])
        with self.assertRaises(contract.EnvelopeError):
            contract.validate("verify", {"verdict": "maybe", "note": "n"})

    def test_every_stage_has_a_spec(self):
        self.assertEqual(set(contract.SPECS), set(vocab.STAGES))

    def test_plan_variants(self):
        contract.validate("plan", {"kind": "plan", "findings": "t", "steps": ["a"]})
        contract.validate("plan", {"kind": "needs_input", "question": "q?"})
        contract.validate("plan", {"kind": "decompose", "rationale": "r", "children": [
            {"title": "a", "intent": "x"}, {"title": "b", "intent": "y", "after": [0]}]})
        for bad in ({"kind": "plan"}, {"kind": "decompose", "rationale": "r", "children": [{"title": "a"}]},
                    {"kind": "nope"}, [], {"kind": "plan", "findings": "t", "steps": [], "writes": "x"},
                    {"kind": "plan", "findings": "t", "steps": ["a"], "grade": "G9"}):
            with self.assertRaises(EnvelopeError):
                contract.validate("plan", bad)

    def test_execute_and_common_fields(self):
        contract.validate("execute", {"outcome": "success", "summary": "s", "documentation": "d",
                                      "learnings": ["x", {"content": "y", "kind": "fact"}],
                                      "proposals": ["p", {"title": "t", "intent": "i"}]})
        with self.assertRaises(EnvelopeError) as cm:
            contract.validate("execute", {"outcome": "meh", "summary": "", "learnings": [{"kind": "bogus"}]})
        self.assertGreaterEqual(len(cm.exception.problems), 3)

    def test_usage_is_a_common_field_of_numbers(self):
        base = {"outcome": "success", "summary": "s", "documentation": "d"}
        env = contract.validate("execute", {**base, "usage": {"tokens_in": 100, "tokens_out": 50,
                                                              "cost": 0.25, "tool_calls": 7,
                                                              "duration_s": 12.5}})
        self.assertEqual(env["usage"]["cost"], 0.25)
        contract.validate("execute", {**base, "usage": {}})
        for bad in ({"tokens_in": "many"}, {"tool_calls": True}, {"duration_s": -1}, "cheap"):
            with self.assertRaises(EnvelopeError):
                contract.validate("execute", {**base, "usage": bad})

    def test_conditional_requirements(self):
        contract.validate("approve", {"decision": "approve"})
        contract.validate("approve", {"decision": "reject", "note": "why"})
        with self.assertRaises(EnvelopeError):
            contract.validate("approve", {"decision": "reject"})
        contract.validate("shape", {"decision": "redirect", "note": "theirs", "dept": "ops"})
        with self.assertRaises(EnvelopeError):
            contract.validate("shape", {"decision": "redirect", "note": "theirs"})

    def test_research_and_retro(self):
        contract.validate("research", {"summary": "s", "terrain": [{"content": "c", "source": "ls"}]})
        with self.assertRaises(EnvelopeError):
            contract.validate("research", {"summary": "s", "terrain": [{"content": "c"}]})
        contract.validate("retro", {"summary": "s", "cause": "c", "actions": [{"title": "t", "intent": "i"}]})

    def test_published_schemas_match_the_contract(self):
        for stage in vocab.STAGES:
            published = REPO / "schemas" / f"{stage}-result.schema.json"
            self.assertTrue(published.exists(), f"missing {published}; run holon contract schemas --write schemas")
            self.assertEqual(published.read_text(), contract.schema_text(stage), f"{published} drifted")

    def test_extract_last_json(self):
        self.assertEqual(extract_last_json('noise {"a": 1} more {"b": {"c": 2}} tail'), {"b": {"c": 2}})
        self.assertIsNone(extract_last_json("no json here"))

    def test_the_per_call_usage_path_never_fabricates_a_cost(self):
        """A cost of `None` is honest; a cost of 0.0 would read as "free" (2026-11-16).

        Neither usage parser had a test. The per-call path (`usage_from_lines`, what a driver's
        `usage_line` regex feeds) sums tokens from each call's line and hardcodes `cost: None` --
        correctly, because a usage line carries no price. That matters more than it looks: the
        kernel writes `metrics.get("cost")` straight into the `runs.cost` column, so a `0.0` here
        would persist as a measurement and every "what did this cost" query would answer zero
        instead of "unknown". Measured live: `execute` and `verify` runs carry 218K and 474K
        tokens and not one row has a cost, because no harness in use emits one -- so the column is
        NULL, which is the truthful state, and BYLAWS §6 says what that means for `cost_per_run`.
        """
        from holon.execution.drivers import usage_from_lines, usage_of
        pattern = r"in=(?P<tokens_in>\d+) out=(?P<tokens_out>\d+)"
        got = usage_from_lines(pattern, "in=10 out=2\nin=5 out=3\n")
        self.assertEqual(got["tokens_in"], 15, "tokens sum over the calls")
        self.assertEqual(got["tokens_out"], 5)
        self.assertIsNone(got["cost"], "a usage line has no price; unknown is not free")
        self.assertIsNone(usage_from_lines(pattern, "nothing to parse"),
                          "no match is unknown, not a zero-token run")
        # and the JSON path DOES read a price when the harness prints one
        self.assertEqual(usage_of({"usage": {"input_tokens": 7}, "total_cost_usd": 0.25})["cost"], 0.25)
        self.assertIsNone(usage_of({"usage": {"input_tokens": 7}})["cost"],
                          "a summary with no price is unknown too, not free")
        # the aggregate is what work._finish writes: a run stopped after its agent submitted
        with_no_price = usage_of({"usage": {"input_tokens": 7}})
        self.assertEqual(with_no_price["tokens_in"], 7, "tokens still measured without a price")

    def test_cumulative_usage_lines_take_the_last_line_not_the_sum(self):
        """A driver that declares `tokens_cumulative` reports session totals per line:
        each line already includes every earlier call, so summing counts the first call
        once per subsequent line (measured live: those lines read 23k, 38k, 43k — a sum
        of 104k for a 43k session). The run's usage is the last line, alone.
        """
        from holon.execution.drivers import usage_from_lines
        pattern = r"token_usage input=(?P<tokens_in>\d+) output=(?P<tokens_out>\d+)"
        text = ("[trace] token_usage input=23315 output=638\n"
                "[trace] token_usage input=37909 output=3771\n"
                "[trace] token_usage input=43448 output=97\n")
        got = usage_from_lines(pattern, text, cumulative=True)
        self.assertEqual(got["tokens_in"], 43448, "the session total is the last line")
        self.assertEqual(got["tokens_out"], 97)
        self.assertEqual(usage_from_lines(pattern, text)["tokens_in"], 104672,
                         "the non-cumulative sum stays the default for per-call drivers")


class Migrations(unittest.TestCase):
    def test_concurrent_log_event_writers_leave_one_unbroken_chain(self):
        """Measured on the live instance 2026-10-28: B1's first two wake-dispatched bodies ended
        within the same second, both reached `log_event` outside any write transaction, and each
        read the same chain head before inserting — the audit chain forked at event 1815 and
        `holon doctor` has flagged `audit.chain` since. `log_event` now takes the write lock
        itself when no transaction is open, so the head it reads is the head it extends. Two
        writers serialize; the chain has one head.

        The guard races real threads with real connections — not a mock of the race — because the
        defect is exactly the gap between two statements, and only concurrent execution shows
        whether the gap is closed. It reads the chain the way `holon doctor` does: recompute
        every hash, compare to the stored one, and demand zero forks."""
        import threading
        from holon.core import db as db_mod

        d = Path(tempfile.mkdtemp())
        conn = connect(d / "work.db")
        migrate(conn, "work")
        # seed: one clean head to extend
        log_event(conn, "task", "t0", None, None, "chair", "seed")

        errs: list[str] = []
        N = 40

        def writer(tag: str) -> None:
            c = connect(d / "work.db")
            for i in range(N):
                try:
                    log_event(c, "run", f"{tag}{i}", None, None, f"emp:{tag}", f"note {tag} {i}")
                except Exception as e:  # pragma: no cover - surfaced by the assert below
                    errs.append(f"{tag}{i}: {e}")

        threads = [threading.Thread(target=writer, args=(t,)) for t in ("a", "b")]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errs, [], f"writers failed: {errs}")

        rows = conn.execute("SELECT * FROM events WHERE hash IS NOT NULL ORDER BY seq").fetchall()
        self.assertEqual(len(rows), 2 * N + 1, "every event landed")
        prev = ""
        for e in rows:
            self.assertEqual(e["prev_hash"], prev,
                             f"event {e['seq']} extends {e['prev_hash'][:8]}, not the head {prev[:8]}: "
                             "the chain forked")
            self.assertEqual(e["hash"], db_mod.event_hash(e["prev_hash"], e["ts"], e["entity"], e["entity_id"],
                                                          e["from_status"], e["to_status"], e["actor"],
                                                          e["note"]), f"event {e['seq']} hash mismatch")
            prev = e["hash"]

    def test_a_chain_with_two_breaks_reports_both_not_just_the_first(self):
        """G2, 2026-10-30. `doctor` walked the chain and stopped at the first break, so the one
        instrument that names a tampered trail named ONE event when the trail carried TWO. An
        operator who fixed the first break had already been told the trail was fine past it.

        The guard plants a **two-break** chain -- two independent edits, far apart -- and asserts
        the walk reports both. `stop_at_first=True` keeps doctor's one-error-per-check shape, and
        the same walker with `stop_at_first=False` is what `holon audit walk` uses.

        Mutation-verified 2026-10-30 by running four mutations, not by reading: (1) the
        shipped stop-at-first restored for every path fails on the second break (`1 != 2`);
        (2) both break kinds flattened to one word fails on the reason assertions; (3) the CLI's
        wrong "a single event was edited" sentence beside two named seqs fails the shape guard;
        (4) reading `tail_rewritten` off the break count instead of the rows' kinds fails the
        first assertion. One attempted mutation was a null test (`if False` left the full list in
        place) and is recorded as such rather than counted as verification.
        """
        from holon.core import db as db_mod

        d = Path(tempfile.mkdtemp())
        conn = connect(d / "work.db")
        migrate(conn, "work")
        for i in range(1, 9):
            db_mod.log_event(conn, "task", f"t{i}", None, None, "chair", f"note {i}")

        # Two independent edits: each tampered row no longer hashes to its stored value, and both
        # are `edited`. Every row after each edit still verifies, so the walk must not read this
        # as a rewritten tail.
        conn.execute("UPDATE events SET note='tampered one' WHERE seq=3")
        conn.execute("UPDATE events SET note='tampered two' WHERE seq=7")

        w = walk_chain(conn, stop_at_first=False)
        self.assertEqual(w["break_count"], 2,
                         f"both breaks reported, got {[b['seq'] for b in w['breaks']]}")
        self.assertEqual([b["seq"] for b in w["breaks"]], [3, 7])
        self.assertEqual([b["reason"] for b in w["breaks"]], ["edited", "edited"])
        self.assertFalse(w["tail_rewritten"],
                         "rows after each edit still verify: two edits, not a rewritten tail")

    def test_the_walk_names_the_shape_not_the_count_and_one_edit_is_one(self):
        """The same walker's CLI half. G2, 2026-10-30.

        Two guards, because two edits and one edit read DIFFERENTLY and an operator acts on the
        sentence, not the count:

        1. Two breaks far apart must NOT read "a single event was edited" -- the first draft of
           the CLI text said exactly that beside two named seqs, which would have told an
           operator one of the two edits did not happen. The guard runs the command as printed.
        2. One edited row must read "a single event" -- the opposite half, and a guard that only
           holds the first is satisfied by a message that never says anything.
        """
        import subprocess
        from holon.core import db as db_mod
        from holon.core.paths import Home
        from holon.execution.service import Kernel

        # Build a real instance the way KernelCase does, so the CLI reads the SAME work.db this
        # guard tampers. Planting `work.db` at the home root instead is the null-test shape: the
        # kernel migrates a fresh database at `execution/runtime/work.db` and reports a clean chain.
        def instance() -> tuple[Home, Kernel]:
            root = Path(tempfile.mkdtemp(prefix="holon-audit-"))
            home = Home(root / "home")
            home.root.mkdir(parents=True)
            home.config_file.write_text("[pipeline]\nresearch = \"never\"\nshape = \"never\"\n"
                                        "retro = \"never\"\n")
            return home, Kernel(home)

        env = dict(os.environ, PYTHONPATH=str(REPO))

        # Two independent edits, far apart
        home, k = instance()
        for i in range(1, 10):
            db_mod.log_event(k.wconn, "task", f"t{i}", None, None, "chair", f"note {i}")
        k.wconn.execute("UPDATE events SET note='tampered one' WHERE seq=3")
        k.wconn.execute("UPDATE events SET note='tampered two' WHERE seq=8")
        k.wconn.commit()

        p = subprocess.run([sys.executable, "-m", "holon", "--home", str(home.root), "audit", "walk"],
                           capture_output=True, text=True, env=env, timeout=300)

        self.assertEqual(p.returncode, 0, f"audit walk failed: {p.stderr[-500:]}")
        self.assertIn("seq 3", p.stdout, f"the first break is named by seq: {p.stdout}")
        self.assertIn("seq 8", p.stdout, f"the second break is named by seq: {p.stdout}")
        # `task:` is the entity prefix and each tampered row must name its own entity id
        self.assertEqual(p.stdout.count("task:t"), 2, f"both breaks name their entity: {p.stdout}")
        self.assertNotIn("a single event was edited", p.stdout,
                         "two edits must not be reported as one")
        self.assertIn("last event that verifies", p.stdout)
        self.assertIn("0 skipped event(s)", p.stdout,
                      f"an edit skips nothing, and the header says so: {p.stdout}")

        # One edit only: the opposite reading, on the same walker
        home2, k2 = instance()
        for i in range(1, 6):
            db_mod.log_event(k2.wconn, "task", f"t{i}", None, None, "chair", f"note {i}")
        k2.wconn.execute("UPDATE events SET note='one tamper' WHERE seq=4")
        k2.wconn.commit()
        p2 = subprocess.run([sys.executable, "-m", "holon", "--home", str(home2.root), "audit", "walk"],
                            capture_output=True, text=True, env=env, timeout=300)
        self.assertIn("a single event was edited", p2.stdout,
                      f"one edit reads as one: {p2.stdout}")
        self.assertIn("1 break", p2.stdout, f"and reports one break: {p2.stdout}")

    def test_the_walk_names_the_rows_a_fork_abandoned(self):
        """G2.1's own second draft, measured on the live instance 2026-10-31.

        The walk named the break and not what it stepped over. On the live chain a `re-linked`
        row whose predecessor was five rows back was reported as "1 separate events were edited
        or removed", so an operator was told one event moved when **three had been abandoned and
        nothing extended them** — and the attestation the Chair signs names that second number.

        The guard plants a real fork: two rows claim the same predecessor, and the row after the
        gap links back before it. It asserts the skipped rows are named, with their own seq,
        entity and note, in the command's printed output.

        Mutation-verified 2026-10-31 by dropping the `skipped` key from the walker's break record:
        the guard fails naming the skipped seqs.
        """
        import subprocess
        from holon.core import db as db_mod
        from holon.core.paths import Home
        from holon.execution.service import Kernel

        root = Path(tempfile.mkdtemp(prefix="holon-fork-"))
        home = Home(root / "home")
        home.root.mkdir(parents=True)
        home.config_file.write_text("[pipeline]\nresearch = \"never\"\n")
        k = Kernel(home)
        for i in range(1, 7):
            db_mod.log_event(k.wconn, "task", f"t{i}", None, None, "chair", f"note {i}")

        # A fork: the LAST row re-links to row 1, so nothing after it exists to be broken
        # by its changed hash, and every row between is stepped over by nothing.
        tip = k.wconn.execute("SELECT max(seq) FROM events").fetchone()[0]
        r1 = k.wconn.execute("SELECT hash FROM events WHERE seq=1").fetchone()[0]
        last = k.wconn.execute("SELECT * FROM events WHERE seq=?", (tip,)).fetchone()
        fixed = db_mod.event_hash(r1, last["ts"], last["entity"], last["entity_id"],
                                 last["from_status"], last["to_status"], last["actor"], last["note"])
        k.wconn.execute("UPDATE events SET prev_hash=?, hash=? WHERE seq=?", (r1, fixed, tip))
        k.wconn.commit()

        w = db_mod.walk_chain(k.wconn, stop_at_first=False)
        brk = [b for b in w["breaks"] if b["reason"] == "re-linked"]
        self.assertEqual([b["seq"] for b in brk], [tip], f"the fork's re-link is named: {brk}")
        self.assertEqual([s["seq"] for s in brk[0]["skipped"]], list(range(2, tip)),
                         f"the rows it stepped over are named: {[s['seq'] for s in brk[0]['skipped']]}")
        self.assertEqual(brk[0]["from_seq"], 1, "and the row it claims to follow")

        env = dict(os.environ, PYTHONPATH=str(REPO))
        p = subprocess.run([sys.executable, "-m", "holon", "--home", str(home.root), "audit", "walk"],
                           capture_output=True, text=True, env=env, timeout=300)
        self.assertIn("skipped seq 2", p.stdout, f"the printed report names what was skipped: {p.stdout}")
        self.assertIn(f"skipped seq {tip - 1}", p.stdout, f"…and the last one: {p.stdout}")
        self.assertIn(f"{tip - 2} skipped event(s)", p.stdout,
                      f"the header count is the number an operator attests to: {p.stdout}")

    def test_doctor_run_never_rebinds_the_connection_it_reads_through(self):
        """G2's own second draft broke doctor, and the break was one name.

        Wiring the shared chain walker into `doctor.run` first named its result `w` — the same
        local `run` already used for `k.wconn`. Everything downstream that read `w.execute(...)`
        then hit `AttributeError: 'dict' object has no attribute 'execute'`, so the audit-chain
        fix silenced doctor's taxonomy check, its reach check and its workdir check. The suite
        caught it (three Taxonomy errors); the guard is written so the next edit cannot land it
        silently.

        An AST scan, because the failure is a *shape*: the connection name `w` is bound
        once at the top of `run` and read by a dozen checks, so a second binding of the same
        name is the defect. It is mutation-verified by re-binding the name, which is exactly the
        first draft's edit.
        """
        import ast

        src = REPO.joinpath("holon", "integrity", "doctor.py").read_text()
        run = next(n for n in ast.walk(ast.parse(src))
                   if isinstance(n, ast.FunctionDef) and n.name == "run")
        bound: dict[str, int] = {}
        for node in ast.walk(run):
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        bound[t.id] = bound.get(t.id, 0) + 1
        self.assertEqual(bound.get("w"), 1,
                         "`w` is the work connection, bound once at the top of `run` and read by "
                         "every check below: a second binding re-points it and every later "
                         f"`w.execute(...)` dies. Bindings: {sorted(bound)}")

    def test_the_env_rule_can_be_satisfied_for_every_variable_the_driver_sets(self):
        """`ref.env` read a FIXED list of variable names and compared the driver's real
        environment against it. 2026-10-31, on a tree that was otherwise 0/0: `PATH` — set by
        the isolated `_exec` merge (2026-10-26) — was in the driver's environment and absent
        from the rule's list, so the lint reported "the driver sets PATH but the contract does
        not document it" for a variable the rule would not accept from a document even if it
        were written. The distribution's own gate could not pass.

        The guard asserts the invariant behind the rule rather than its wording: every name the
        harness actually gets must be reachable in the contract's own table. It reads the rule's
        own ENV_NAMES constant, so it measures the rule rather than a copy of it — the first
        draft re-used the same hardcoded list and PASSED while `PATH` was missing from the rule,
        which is the tautology the 2026-10-24 entropy audit recorded (two fences over one
        registry, each agreeing with itself).

        Mutation-verified 2026-10-31 by removing `PATH` from ENV_NAMES: the rule then reports
        `ref.env` (measured by running the lint) and this guard fails naming `PATH`.
        """
        from holon.core.paths import Home
        from holon.execution import drivers
        from holon.execution.service import Kernel
        from holon.integrity import lint as lint_mod

        root = Path(tempfile.mkdtemp(prefix="holon-env-"))
        home = Home(root / "home")
        home.root.mkdir(parents=True)
        home.config_file.write_text("[pipeline]\nresearch = \"never\"\n")
        k = Kernel(home)
        brief = {"stage": "plan", "run_id": "r", "task_id": "t", "brief_md": "/x/BRIEF.md",
                 "result_path": "/x/r"}
        expected = set(drivers.run_env(k.home, brief, "tok", broker="@b")) | {"PYTHONUNBUFFERED"}
        # the rule's OWN name set, never a copy
        accepted = set(re.findall(lint_mod.ENV_NAMES, (REPO / "docs" / "CONTRACT.md").read_text()))
        undocumentable = sorted(expected - accepted - {"HOLON_KEY", "HOLON_CHAIR_KEY"})
        self.assertEqual(undocumentable, [],
                         "the driver sets variables the contract's rule would never accept as "
                         "documented — the gate could not pass, so no reader trusts it")

    def test_the_apply_kind_a_row_stores_is_one_the_applier_registry_carries(self):
        """The 2026-10-31 rename moved the applier key from "routine" to "operation" in the code, and
        its audit answered "no migration names the word" -- true of the schema and blind to the
        DATA. A plan's output body is JSON, so the key lives inside a JSON document, and the rows
        filed before the rename carry the old word.

        Measured on the live instance 2026-11-05: 36 of 52 plan outputs carry `"kind": "routine"`,
        and **every one of the 26 ready approval gates** sits on one of them. The consequence is a
        live organization where the Chair's approve/reject is unreachable: `work.decide` looks the
        applier up by the string the row stores, the registry carries "operation", and the lookup
        raises a KeyError inside the approval transaction rather than a refusal a reader can act
        on. The repair is the migration's UPDATE; this guard holds BOTH halves -- the repair fixes
        the row, and the registry has the word the repair writes -- so the two can never drift
        apart again.
        """
        from holon.execution.service import Kernel
        from holon.core.paths import Home

        k = Kernel(Home(Path(tempfile.mkdtemp()) / "home"))
        k.close()
        self.assertIn("operation", k.work.appliers, "the applier the repair writes must be carried")
        self.assertNotIn("routine", k.work.appliers,
                         "the old word is not an applier: a row that still carries it fails at approval")

        conn = sqlite3.connect(":memory:", isolation_level=None)
        conn.row_factory = sqlite3.Row
        applied = migrate(conn, "work")
        self.assertIn("0019_apply_kind_routine_to_operation.sql", applied,
                      "the repair must be part of the shipped migration set")
        # the row the old code wrote, on a schema that already exists
        for tid in ("t1", "t2"):
            conn.execute("INSERT INTO tasks (id, root_id, depth, stage, source, title, intent, status, "
                         "created_at, updated_at, lane) VALUES (?,'r',1,'plan','kernel','t','i','done','x','x','full')",
                         (tid,))
        conn.execute("INSERT INTO outputs (id, task_id, kind, body, summary, documentation, created_at) "
                     "VALUES ('o1','t1','plan',?,'s','d','x')",
                     (json.dumps({"kind": "plan", "steps": ["x"], "apply": {"kind": "routine",
                                                                         "cron": "0 6 * * *"}}),))
        conn.execute("INSERT INTO outputs (id, task_id, kind, body, summary, documentation, created_at) "
                     "VALUES ('o2','t2','plan',?,'s','d','x')",
                     (json.dumps({"kind": "plan", "steps": ["x"], "apply": {"kind": "operation",
                                                                         "cron": "0 6 * * *"}}),))
        # the repair as it ships: the file's own SQL, which is what an upgrading instance runs
        pkg = resources.files("holon.migrations").joinpath("work")
        repair = pkg.joinpath("0019_apply_kind_routine_to_operation.sql").read_text()
        conn.executescript(repair)
        bodies = {r["id"]: json.loads(r["body"])["apply"]["kind"]
                  for r in conn.execute("SELECT id, body FROM outputs WHERE id IN ('o1','o2')")}
        self.assertEqual(bodies["o1"], "operation", "the row written by the old code is repaired")
        self.assertEqual(bodies["o2"], "operation", "a row already carrying the new word is untouched")
        conn.executescript(repair)
        stale = conn.execute("SELECT count(*) FROM outputs WHERE body LIKE '%\"kind\": \"routine\"%'").fetchone()[0]
        self.assertEqual(stale, 0, "no row may keep the word the registry does not carry")
        self.assertEqual(migrate(conn, "work"), [], "the migration set is idempotent")

    def test_idempotent(self):
        conn = sqlite3.connect(":memory:", isolation_level=None)
        conn.row_factory = sqlite3.Row
        self.assertTrue(migrate(conn, "work"))
        self.assertEqual(migrate(conn, "work"), [])
        self.assertFalse(conn.execute("SELECT 1 FROM schema_migrations WHERE checksum IS NULL").fetchone())
        conn.execute("UPDATE schema_migrations SET checksum=NULL WHERE name='0001_init.sql'")
        migrate(conn, "work")
        self.assertTrue(conn.execute("SELECT checksum FROM schema_migrations WHERE name='0001_init.sql'").fetchone()[0],
                        "pre-checksum instances adopt the shipped files as their baseline")

    def test_pre_graph_instance_converts(self):
        """An instance created before the work graph (migrations 0001-0003) keeps every task, plan and result."""
        d = Path(tempfile.mkdtemp())
        conn = connect(d / "work.db")
        conn.execute("CREATE TABLE schema_migrations (name TEXT PRIMARY KEY, applied_at TEXT)")
        pkg = resources.files("holon.migrations").joinpath("work")
        for name in ("0001_init.sql", "0002_search.fts.sql", "0003_roles_and_profiles.sql"):
            conn.executescript(pkg.joinpath(name).read_text())
            conn.execute("INSERT INTO schema_migrations VALUES (?, 'x')", (name,))
        ts = "2026-10-12T00:00:00.000000Z"
        x = conn.execute
        x("INSERT INTO departments (id, slug, name, created_at, head_id) VALUES ('d1','eng','Eng',?, 'e1')", (ts,))
        x("INSERT INTO employees (id,name,title,dept_id,job_description,duties,driver,status,hired_at,hired_reason) "
          "VALUES ('e1','Bo','HOD','d1','jd','[\"plan\",\"review\"]','x','active',?,'r')", (ts,))
        x("INSERT INTO employees (id,name,title,dept_id,job_description,duties,driver,status,hired_at,hired_reason) "
          "VALUES ('e2','Cy','Dev','d1','jd','[\"execute\"]','x','active',?,'r')", (ts,))

        def task(tid, status):
            x("INSERT INTO tasks (id, dept_id, title, intent, source, status, created_at, updated_at) "
              "VALUES (?, 'd1', ?, 'do it', 'chair', ?, ?, ?)", (tid, tid, status, ts, ts))

        def plan(pid, tid, status, approver="chair"):
            x("INSERT INTO plans (id, task_id, version, author, findings, steps, writes, grade, approver, status,"
              " created_at) VALUES (?,?,1,'e1','f','[\"s\"]','[]',2,?,?,?)", (pid, tid, approver, status, ts))

        task("t_inbox", "inbox")
        task("t_wait", "awaiting_approval")
        plan("pln_wait", "t_wait", "awaiting_approval")
        task("t_done", "done")
        plan("pln_done", "t_done", "approved")
        x("INSERT INTO runs (id, task_id, plan_id, kind, employee_id, started_at, status) "
          "VALUES ('run_x', 't_done', 'pln_done', 'execute', 'e2', ?, 'succeeded')", (ts,))
        x("INSERT INTO results (run_id, outcome, summary, documentation, verified, verified_by, created_at) "
          "VALUES ('run_x', 'success', 'did it', '# doc', 1, 'emp:e1', ?)", (ts,))
        x("INSERT INTO schedules (id, kind, cron, employee_id, created_at) VALUES ('sch1','plan','* * * * *','e1',?)",
          (ts,))
        applied = migrate(conn, "work")
        self.assertIn("0004_work_graph.py", applied)
        get = lambda q, *a: conn.execute(q, a).fetchone()  # noqa: E731
        self.assertEqual(get("SELECT status FROM tasks WHERE id='t_inbox'")[0], "open")
        self.assertEqual(get("SELECT stage, status FROM tasks WHERE parent_id='t_inbox'")[:], ("plan", "ready"))
        self.assertEqual(get("SELECT stage, status, outcome FROM tasks WHERE id='pln_wait'")[:], ("plan", "done", "plan"))
        self.assertEqual(get("SELECT status, approver FROM tasks WHERE parent_id='t_wait' AND stage='approve'")[:],
                         ("ready", "chair"))
        self.assertEqual(get("SELECT status FROM tasks WHERE id='t_done'")[0], "done")
        self.assertEqual(get("SELECT o.verified FROM outputs o JOIN tasks t ON t.id=o.task_id "
                             "WHERE t.parent_id='t_done' AND o.kind='execute'")[0], 1)
        self.assertEqual(json.loads(get("SELECT roles FROM employees WHERE id='e1'")[0]), ["head", "planner"])
        self.assertEqual(get("SELECT kind, stage FROM schedules WHERE id='sch1'")[:], ("wake", "plan"))
        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        conn.close()

    def test_a_table_rebuilding_sql_migration_applies_over_referenced_rows(self):
        """A .sql migration that rebuilds a table must apply with foreign keys off.

        Found on the live instance, 2026-10-20: `0017_intake_source.sql` rebuilds `tasks`
        (SQLite cannot alter a CHECK constraint in place) while `runs`, `outputs`,
        `task_needs` and `employees` still reference it. `PRAGMA foreign_keys=ON` is the
        driver's default (`connect` sets it), and SQLite checks a foreign key at the
        statement rather than at the commit, so `DROP TABLE tasks` fails with
        `IntegrityError: FOREIGN KEY constraint failed` -- which is the error the Notion
        mirror hit on every push tick for six hours.

        The guard: build the live-shaped state (a task with a run, an output and a needs
        row), then apply the shipped migrations over it. The rebuilt `tasks` keeps its
        rows, the referencing rows follow, and no foreign key is left dangling.
        """
        d = Path(tempfile.mkdtemp())
        conn = connect(d / "work.db")
        # Take a real instance to the last migration BEFORE the rebuilding one, the way
        # the live instance arrived at it: every migration up to 0016 applied, with rows
        # already in the shape 0004 built. `migrate` is asked for the list, then the
        # records for 0017 are removed so it is applied again over live-shaped rows.
        applied = migrate(conn, "work")
        self.assertIn("0017_intake_source.sql", applied)
        # the checksum-adoption pass runs for rows with a NULL checksum: a live instance
        # that applied 0017 before checksums existed is re-registered. This test leaves
        # them intact, so the state is: 0017 applied, its rows in the graph 0004 built.
        conn.execute("DELETE FROM schema_migrations WHERE name='0017_intake_source.sql'")
        # the live-shaped state: rows that reference `tasks` from four other tables
        ts = "2026-10-21T00:00:00.000000Z"
        from holon.execution.work import Work
        from holon.execution.org import Org
        from holon.execution.service import load_config

        from holon.core.paths import Home
        org = Org(conn, "chair", load_config(Home(d)))
        org.bootstrap()
        slug = org.depts()[0]["slug"]
        w = Work(conn, "chair")
        w.add_work(title="live work", intent="i", requested_by="chair", dept=slug)
        # the migration that rebuilds `tasks` over rows four tables point at
        applied = migrate(conn, "work")
        self.assertIn("0017_intake_source.sql", applied)
        tid = w.list(kind="work")[0]["id"]
        get = lambda q, *a: conn.execute(q, a).fetchone()  # noqa: E731
        # the rebuild copies every row: the work node and the stage node it owns both survive
        self.assertEqual(get("SELECT COUNT(*) FROM tasks")[0], 2)
        self.assertEqual(get("SELECT COUNT(*) FROM tasks WHERE parent_id=?", tid)[0], 1)
        self.assertEqual(get("SELECT status FROM tasks WHERE id=?", tid)[0], "open")
        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        # the CHECK it exists to widen: an intake may now be named as the source
        filed = w.add_work(title="intake work", intent="i", requested_by="chair", source="intake")
        self.assertEqual(filed["source"], "intake")
        conn.close()


class TheMetricsWindowIsIndexed(unittest.TestCase):
    """Every metric is a window over ONE department, and `_department_retros` runs the whole set for
    every department on every heartbeat -- twice.

    The indexes were `(status, stage, priority, created_at)` and `(dept_id, status)`: neither leads
    on the window, so each of the ~10 queries walked the department's rows and filtered them, and
    with D departments that is 20 D walks per tick. The window is now the leading column pair, so
    the scan is a range -- and the plan is the proof, not a claim.
    """

    def test_the_window_query_is_a_range_scan_on_the_department_and_the_clock(self):
        d = Path(tempfile.mkdtemp())
        conn = connect(d / "work.db")
        migrate(conn, "work")
        plan = " ".join(str(tuple(r)) for r in conn.execute(
            "EXPLAIN QUERY PLAN SELECT count(*) FROM tasks t WHERE t.created_at>'2026-01-01' "
            "AND t.dept_id='x'"))
        self.assertIn("idx_tasks_dept_created", plan,
                      f"the window query does not use its index: {plan}")
        self.assertNotIn("SCAN t", plan, f"the window query is a full scan: {plan}")


class EveryIndexAMigrationDeclaresSurvivesTheMigrationSet(unittest.TestCase):
    """A rebuild that recreates no index is a silent deletion, and nothing was watching (2026-11-14).

    `0017_intake_source.sql` rebuilt `tasks` -- create `tasks_new`, copy, `DROP TABLE tasks`,
    `ALTER ... RENAME` -- and recreated none of the five indexes `0001_init.sql` had declared.
    SQLite drops an index with the table it belongs to, so every install that migrated past 0017
    lost `idx_tasks_status`, `idx_tasks_dept`, `idx_tasks_assignee`, `idx_tasks_project` and
    `idx_tasks_parent`. Measured on the live instance: `tasks` carried two indexes, the primary key
    and the one added in 0024, and every board read was `SCAN tasks` plus a temp B-tree sort.

    The guard is the CLASS, not the five names: whatever any migration declares for a table must
    exist after the whole set has run. A future rebuild that forgets one fails here instead of
    costing a linear scan on every dispatch for a year.
    """

    def test_every_index_any_migration_declares_exists_after_migrating(self):
        import re
        d = Path(tempfile.mkdtemp())
        conn = connect(d / "work.db")
        migrate(conn, "work")
        have = {(r[0], r[1]) for r in conn.execute(
            "SELECT name, tbl_name FROM sqlite_master WHERE type='index'")}
        have_names = {n for n, _ in have}
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        declared: dict[str, str] = {}
        for f in sorted((Path(__file__).resolve().parents[1] / "holon" / "migrations" / "work").glob("*.sql")):
            for m in re.finditer(r"CREATE (?:UNIQUE )?INDEX (?:IF NOT EXISTS )?(\w+) ON (\w+)\b",
                                 f.read_text()):
                declared[m.group(1)] = m.group(2)
        self.assertTrue(declared, "the fixture must find declared indexes, or this proves nothing")
        # An index on a table a later migration dropped is dead text in an applied migration (law 6:
        # never edit one), not a lost index. `0001` declares two on `plans`, which `0004_work_graph`
        # folded into `tasks` and dropped. Only a LIVE table's indexes must survive.
        live = {n: t for n, t in declared.items() if t in tables}
        self.assertTrue(live, "no declared index has a live table: the fixture proves nothing")
        missing = {f"{n} on {t}" for n, t in live.items() if n not in have_names}
        self.assertEqual(missing, set(),
                         "a migration declares an index the migrated database does not have -- a "
                         "table rebuild dropped it and nothing recreated it")

    def test_the_board_read_is_not_a_full_scan(self):
        """The query the claim and the board both run, against the migrated schema."""
        d = Path(tempfile.mkdtemp())
        conn = connect(d / "work.db")
        migrate(conn, "work")
        plan = " ".join(str(tuple(r)) for r in conn.execute(
            "EXPLAIN QUERY PLAN SELECT id FROM tasks WHERE status='ready' AND stage IS NOT NULL "
            "ORDER BY priority, created_at"))
        self.assertNotIn("SCAN tasks", plan,
                         f"the board read is a full scan plus a sort: {plan}")


class TheReadApiVersionIsPublished(unittest.TestCase):
    """The contract a consumer reads must name the version the kernel ships.

    Measured 2026-11-13: CONTRACT §9 said "the read API (api_version 4)" and BYLAWS §14 said "read
    API v4" while the kernel's own migration set `api_version = '5'` and `api_services` carried
    `kind`, `function` and `utility` -- columns §9 did not list. The contract also says "a consumer
    refuses an api_version it does not know", so the one promise that crosses the trust boundary was
    the stale side, and lint accepts 1-5 so lint did not catch it.
    """

    def test_the_contract_names_the_version_the_migrations_publish(self):
        root = Path(__file__).resolve().parents[1]
        shipped = []
        for f in sorted((root / "holon" / "migrations" / "work").glob("*.sql")):
            for m in re.finditer(r"UPDATE\s+api_meta\s+SET\s+value='(\d+)'", f.read_text(), re.I):
                shipped.append(int(m.group(1)))
        self.assertTrue(shipped, "no migration publishes an api_version: the fixture is wrong")
        version = max(shipped)
        contract = (root / "docs" / "CONTRACT.md").read_text()
        heading = [l for l in contract.splitlines() if l.startswith("## 9.")]
        self.assertTrue(heading, "CONTRACT has no section 9")
        self.assertIn(f"api_version {version})", heading[0],
                      f"the kernel publishes api_version {version} and CONTRACT §9 names another: "
                      f"a consumer that refuses an unknown version refuses this one ({heading[0]!r})")
        # and no surviving mention of an older version anywhere: a doc that titles v5 and links v4
        # is the same lie with a newer title
        for doc in ("docs/CONTRACT.md", "docs/BYLAWS.md"):
            text = (root / doc).read_text()
            self.assertNotIn(f"api_version {version - 1}", text,
                             f"{doc} still names api_version {version - 1}")
            for m in re.finditer(r"read API v(\d+)", text):
                self.assertEqual(int(m.group(1)), version,
                                 f"{doc} names read API v{m.group(1)}: the kernel publishes v{version}")


class MemoryBehaviour(KernelCase):
    def test_exact_duplicate_reinforces_and_near_duplicate_supersedes(self):
        m = self.k.memory
        a = m.add_item("proj:x", "fact", "The API base URL is https://api.example.com/v2", "human")
        b = m.add_item("proj:x", "fact", "the api base url is https://api.example.com/v2!", "human")
        self.assertEqual((b["action"], b["id"]), ("reinforced", a["id"]))
        c = m.add_item("proj:x", "fact", "The API base URL is https://api.example.com/v2 (production)", "agent")
        self.assertEqual(c["action"], "superseded")
        self.assertEqual(m.get_item(a["id"])["superseded_by"], c["id"])
        self.assertEqual([i["id"] for i in m.live_items(["proj:x"])], [c["id"]])

    def test_context_budget_lineage_and_logbook(self):
        self.home.trajectory_db.parent.mkdir(parents=True, exist_ok=True)
        tc = sqlite3.connect(self.home.trajectory_db)
        tc.executescript("""CREATE TABLE nodes (id TEXT PRIMARY KEY, parent_id TEXT, item_type TEXT, name TEXT,
            status TEXT, description TEXT);
            INSERT INTO nodes VALUES ('v1', NULL, 'Vision-Statement', 'Sovereign life', 'Active', '');
            INSERT INTO nodes VALUES ('g1', 'v1', 'Annual-Goal', 'Ship holon', 'Active', 'agnostic kernel');
            INSERT INTO nodes VALUES ('p1', 'g1', 'Project', 'Kernel P1', 'Active', '');""")
        tc.close()
        self.home.logbook_db.parent.mkdir(parents=True, exist_ok=True)
        lc = sqlite3.connect(self.home.logbook_db)
        lc.executescript("""CREATE TABLE entries (id TEXT PRIMARY KEY, date TEXT, channel TEXT, title TEXT, body TEXT);
            CREATE VIRTUAL TABLE entries_fts USING fts5(title, body, content='entries', content_rowid='rowid');
            INSERT INTO entries VALUES ('e1','2026-10-01','strategic','Kernel thoughts','the kernel must be agnostic');
            INSERT INTO entries_fts(rowid, title, body) SELECT rowid, title, body FROM entries;""")
        lc.close()
        t = self.add("Kernel review", intent="Review the kernel design", project_ref="traj:p1")
        self.k.memory.add_item("traj:p1", "constraint", "Never import harness code", "human", pinned=True)
        stage = self.k.work.stages(t["id"])[0]
        md, meta = compile_context(self.home, self.k.work, self.k.memory, stage["id"])
        self.assertIn("Ship holon", md)
        self.assertIn("Never import harness code", md)
        self.assertIn("Kernel thoughts", md)
        self.assertEqual(meta["degraded"], [])
        small, meta = compile_context(self.home, self.k.work, self.k.memory, stage["id"], budget=600)
        self.assertLessEqual(len(small), 600 + 400)
        self.assertTrue(meta["degraded"])

    def test_missing_sources_degrade_not_fail(self):
        t = self.add(project_ref="traj:nowhere")
        md, meta = compile_context(self.home, self.k.work, self.k.memory, t["id"], run_id="run_x")
        self.assertIn("trajectory.db absent", meta["degraded"])
        self.assertIn("Context gaps", md)
        row = self.k.mconn.execute("SELECT degraded FROM context_log WHERE run_id='run_x'").fetchone()
        self.assertIn("trajectory", row[0])

    def test_recall_floor_keeps_cross_scope_recall_and_the_gaps_lead(self):
        t = self.add("Floor discipline task", intent="The recall floor must survive a crowded bundle",
                    project_ref="traj:missing")
        self.k.memory.add_item("org", "constraint", "Crowded bundle honesty binds future runs", "chair")
        self.k.memory.add_item("org", "lesson", "Floor discipline task crowded bundles recall honesty", "agent")
        stage = self.k.work.stages(t["id"])[0]
        md, meta = compile_context(self.home, self.k.work, self.k.memory, stage["id"], budget=2000,
                                   recall_floor=900,
                                   extra=[("Playbook: a long protocol", "x" * 1200),
                                          ("Playbook: a second protocol", "y" * 400)])
        self.assertIn("Relevant memory", md, "the recall family survives the crowded stage material")
        self.assertIn("Crowded bundle honesty", md, "the floor never sacrifices the steering section")
        self.assertLess(md.index("Context gaps"), md.index("Relevant memory"), "gaps lead, they do not trail")
        self.assertTrue(any(d.startswith("reserved for recall") for d in meta["degraded"]), meta["degraded"])

    def test_episodes_are_searchable_across_scopes(self):
        m = self.k.memory
        m.add_episode("dept:eng", "rerun the atlas projection nightly and reconcile the deltas")
        eps = m.search_episodes("atlas projection deltas")
        self.assertEqual(len(eps), 1)
        self.assertTrue(eps[0]["digest"].startswith("rerun the atlas"))

    def test_memory_episodes_command_reaches_agents(self):
        from holon import cli
        self.k.memory.add_episode("org", "rerun the atlas projection nightly and reconcile")
        with contextlib.redirect_stdout(buf := io.StringIO()):
            rc = cli.main(["--home", str(self.home.root), "--json", "memory", "episodes", "atlas projection"])
        self.assertEqual(rc, 0)
        self.assertIn("atlas", buf.getvalue())

    def test_search_renders_source_weight(self):
        from holon import cli
        self.k.memory.add_item("org", "fact", "The API base URL is https://api.example.com/v2",
                               "human:spec", confidence="high")
        with contextlib.redirect_stdout(buf := io.StringIO()):
            rc = cli.main(["--home", str(self.home.root), "memory", "search", "API base URL"])
        self.assertEqual(rc, 0)
        self.assertIn("confidence: high", buf.getvalue())
        self.assertIn("provenance: human:spec", buf.getvalue())

    def test_a_database_error_is_an_answer_not_a_traceback(self):
        """A command that hits a database error must answer, not raise.

        Measured live 2026-11-06: an isolated body asked the broker for `recall`; the broker's
        kernel held a read-only connection, and the sensor row raised
        `sqlite3.OperationalError` — a class no CLI clause caught. The exception left the CLI,
        left the broker's request handler, and ended the broker: the one door every isolated body
        has, closed by one body's read.
        """
        from holon import cli
        from holon.capabilities import memory as memory_mod
        real = memory_mod.Memory.log_recall

        def read_only(self, *a, **kw):
            raise sqlite3.OperationalError("attempt to write a readonly database")

        memory_mod.Memory.log_recall = read_only
        self.addCleanup(setattr, memory_mod.Memory, "log_recall", real)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(["--home", str(self.home.root), "--json", "recall", "the terrain"])
        self.assertEqual(rc, 1, f"the command answered: {err.getvalue()}")
        self.assertIn("OperationalError", out.getvalue() + err.getvalue(),
                      "the answer names the error")

    def test_chair_promote_writes_the_derived_from_edge(self):
        from holon import cli
        a = self.k.memory.add_item("emp:x", "lesson", "Project the receipts before you ship", "work:r1")
        with contextlib.redirect_stdout(io.StringIO()):
            rc = cli.main(["--home", str(self.home.root), "memory", "promote", a["id"], "--to", "org"])
        self.assertEqual(rc, 0)
        row = self.k.mconn.execute("SELECT 1 FROM links WHERE to_ref=? AND rel='derived_from'",
                                   (f"mem:{a['id']}",)).fetchone()
        self.assertIsNotNone(row, "a promoted item carries its provenance edge on every path")

    def test_memory_show_renders_the_provenance_graph(self):
        """R-4: the lineage reader — supersedes chain and derived-from edges are explorable."""
        from holon import cli
        m = self.k.memory
        old = m.add_item("org", "fact", "The API base URL is https://api.example.com/v1", "human:spec")
        new = m.add_item("org", "fact", "Note: the API base URL is https://api.example.com/v1", "human:spec")
        self.assertEqual(new["action"], "superseded")
        with contextlib.redirect_stdout(buf := io.StringIO()):
            rc = cli.main(["--home", str(self.home.root), "memory", "show", new["id"]])
        self.assertEqual(rc, 0)
        self.assertIn("supersedes", buf.getvalue())
        self.assertIn(old["id"], buf.getvalue(), "the superseded source is reachable from the live item")
        with contextlib.redirect_stdout(io.StringIO()):
            rc = cli.main(["--home", str(self.home.root), "--json", "memory", "show", new["id"]])
        self.assertEqual(rc, 0)

    def test_recall_joins_memory_skills_and_verified_results(self):
        """R-1: one question, one joined answer — the pull-mode counterpart of the bundle."""
        from holon import cli
        self.k.memory.add_item("org", "lesson", "Atlas projection needs the nightly token refresh", "work:r1")
        self.k.memory.add_episode("org", "reran the atlas projection after the token refresh")
        with contextlib.redirect_stdout(buf := io.StringIO()):
            rc = cli.main(["--home", str(self.home.root), "recall", "atlas projection token"])
        self.assertEqual(rc, 0)
        text = buf.getvalue()
        self.assertIn("## Memory", text)
        self.assertIn("## Past work", text)
        self.assertIn("atlas projection needs the nightly token refresh".split("needs")[0].strip().lower(),
                      text.lower(), "the memory item surfaced")
        self.assertNotIn("holon_", text, "a recall answer is text, not tool plumbing")

    def test_recall_logs_what_it_found(self):
        """R-2's sensor: every recall records its question and per-source hit counts, and items it
        surfaced gain a use — recall-vs-use becomes measurable, not narrated."""
        from holon import cli
        it = self.k.memory.add_item("org", "lesson", "Atlas projection needs the nightly token refresh", "work:r1")
        self.k.memory.add_episode("org", "reran the atlas projection after the token refresh")
        with contextlib.redirect_stdout(io.StringIO()):
            rc = cli.main(["--home", str(self.home.root), "recall", "atlas projection token"])
        self.assertEqual(rc, 0)
        row = self.k.mconn.execute(
            "SELECT question, items, episodes, skills, gold FROM recall_log ORDER BY ts DESC LIMIT 1").fetchone()
        self.assertIsNotNone(row, "a recall leaves its sensor row")
        self.assertIn("atlas", row["question"])
        self.assertGreaterEqual(row["items"], 1)
        self.assertGreaterEqual(row["episodes"], 1)
        uses = self.k.mconn.execute("SELECT uses FROM items WHERE id=?", (it["id"],)).fetchone()[0]
        self.assertGreaterEqual(uses, 1, "a surfaced item gains its use")

    def test_recall_scans_the_department_layer(self):
        """D-5's other half: a department's playbooks live in its skill layer — recall scans them
        there, so a rubric line is findable without knowing the playbook's name."""
        from holon import cli
        pb = self.home.root / "skills" / "@eng" / "playbook-atlas-projection"
        (pb / "briefs").mkdir(parents=True)
        (pb / "SKILL.md").write_text(
            "---\ntitle: Atlas projection playbook\nversion: 1\n---\n\nRun the atlas projection nightly.\n")
        (pb / "briefs" / "execute.md").write_text(
            "# Execute\n\nThe rubric: the projection reconciles every delta token against the ledger.\n")
        with contextlib.redirect_stdout(buf := io.StringIO()):
            rc = cli.main(["--home", str(self.home.root), "recall", "projection reconciles delta", "--dept", "eng"])
        self.assertEqual(rc, 0)
        self.assertIn("reconciles every delta", buf.getvalue(), "the playbook's rubric line surfaced")

    def test_law_show_serves_the_distributions_own_docs(self):
        """R-5: the law layer is reachable at runtime; the file served is the distribution's own."""
        from holon import cli
        with contextlib.redirect_stdout(buf := io.StringIO()):
            rc = cli.main(["--home", str(self.home.root), "law", "show", "intent"])
        self.assertEqual(rc, 0)
        self.assertIn("Every word is a mechanism", buf.getvalue())
        self.assertIn("The feedback loops", buf.getvalue())


class Grading(KernelCase):
    config = '[grading]\nnovelty_min_verified = 0\nsensitive_paths = ["*/billing/*"]\n'

    def test_external_effects_in_a_pilot_department_reach_the_chair(self):
        """"Pilot work never sends outreach" has to hold for EVERY route to outreach.

        `external_effects` bumped to G2, and the pilot escalation tested `floor >= 3`. So a pilot
        department whose plan had external effects landed at G2 -- and once HODs hold G2, the head
        could sign their own outreach. The two rules were each correct alone and wrong together,
        which is the shape a per-rule test cannot see. Found by the round-149 context-pack review
        (R2.2) reading them against each other.
        """
        cfg = {"pilot": {"depts": ["eng"]}, "grading": {"novelty_min_verified": 0}}
        t = self.add(dept="eng", task_class="ops", risk="low")
        g = lambda env: grade_plan(self.k.wconn, t, env, cfg)  # noqa: E731
        plain = g({"kind": "plan", "external_effects": ["sends email"]})
        self.assertEqual(plain["grade"], 4,
                         f"a pilot department sending outreach is the Chair's call: {plain}")
        self.assertTrue(any("pilot" in r for r in plain["reasons"]),
                        f"and the reason must name the pilot rule: {plain['reasons']}")
        # the same plan outside a pilot department stays at G2
        t2 = self.add(dept="executive", task_class="ops", risk="low")
        other = grade_plan(self.k.wconn, t2, {"kind": "plan", "external_effects": ["sends email"]}, cfg)
        self.assertEqual(other["grade"], 2,
                         f"outside a pilot department, outreach is G2 as before: {other}")

    def test_an_out_of_reach_write_names_the_grade_it_actually_set(self):
        """The reason beside a grade must name THAT grade.

        R2.5 of the round-149 Hydrogen review. The bump read
        `bump(2 if not roots else 3, "...: floor G2")` -- so a department WITH a reach sent the
        plan to G3 while the reason printed beside it said "floor G2". The grade is what routes the
        work; the reason is what an approver reads to decide whether to sign. When they disagree,
        the approver is deciding on a sentence that contradicts the number above it.
        """
        cfg = {"grading": {"novelty_min_verified": 0}}
        t = self.add(dept="eng", task_class="ops", risk="low")
        wd = "/tmp/holon-grading-workdir"
        # `artifacts`, not `writes`: a write outside the department's scope hits the earlier
        # "writes outside the department's scope" rule and never reaches this one. An artifact
        # pointer has no such prior rule, which is why the `roots` branch is reachable here.
        with_reach = grade_plan(self.k.wconn, t, {"kind": "plan", "artifacts": ["/etc/hosts"]},
                                cfg, reach=["/srv/dept"])
        self.assertEqual(with_reach["grade"], 3,
                         f"outside the workdir but inside the department's reach: {with_reach}")
        outside = [r for r in with_reach["reasons"] if "outside the task workdir" in r]
        self.assertTrue(outside, f"the reason must name the rule that fired: {with_reach}")
        self.assertIn("floor G3", outside[0],
                      f"a G3 bump must not print 'floor G2': {outside[0]}")
        # without a reach: G2, and the reason says G2
        no_reach = grade_plan(self.k.wconn, t, {"kind": "plan", "artifacts": ["/etc/hosts"]},
                              cfg, reach=[])
        self.assertEqual(no_reach["grade"], 2, no_reach)
        outside2 = [r for r in no_reach["reasons"] if "outside the task workdir" in r]
        self.assertIn("floor G2", outside2[0],
                      f"and a G2 bump must still say G2: {outside2}")

    def test_floor_signals(self):
        t = self.add(dept="eng", task_class="ops", risk="low")
        g = lambda env, w=t: grade_plan(self.k.wconn, w, env, self.k.config)  # noqa: E731
        self.assertEqual(g({"kind": "plan", "writes": ["a.txt"]})["grade"], 2, "no proposal -> default G2")
        self.assertEqual(g({"kind": "plan", "grade": 0})["grade"], 0)
        self.assertEqual(g({"kind": "plan", "grade": 0, "writes": ["/etc/hosts"]})["grade"], 2)
        r = g({"kind": "plan", "grade": 0, "writes": ["/srv/billing/x.py"]})
        self.assertEqual(r["grade"], 3)
        self.assertTrue(any("sensitive" in x for x in r["reasons"]))
        irreversible = self.add(dept="eng", task_class="ops", risk="irreversible")
        self.assertEqual(g({"kind": "plan", "grade": 0}, irreversible)["grade"], 4)


class Agnosticism(unittest.TestCase):
    """The kernel's defining guarantees: stdlib only, and no harness named anywhere in the distribution's
    kernel (code, skills, bylaws)."""

    def test_only_stdlib_imports(self):
        stdlib = set(sys.stdlib_module_names)
        offenders = []
        for f in PKG.rglob("*.py"):
            for node in ast.walk(ast.parse(f.read_text())):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    names = [node.module]
                for n in names:
                    top = n.split(".")[0]
                    if top != "holon" and top not in stdlib:
                        offenders.append(f"{f.relative_to(PKG)}: {n}")
        self.assertEqual(offenders, [])

    def test_no_harness_named_in_kernel(self):
        from holon.integrity.lint import Findings, harness_names, pack_agnostic
        self.assertTrue({"zeroclaw", "hermes", "claude"} <= harness_names())
        f = Findings()
        pack_agnostic(None, f)
        self.assertEqual(f, [])


class ChairChannels(KernelCase):
    """H8 (phase F): the Chair's channel identities — a runtime that fronts a channel (a gateway)
    may run Chair commands only for one of these; the broker still forbids agents every Chair
    command, so the list is read by runtimes, never by agent-reachable code paths."""

    config = '[chair]\nchannels = ["telegram:123456", "web:user-7"]\n'

    def test_channel_identities_come_from_config(self):
        self.assertEqual(self.k.chair_channels(), {"telegram:123456", "web:user-7"})
        self.home.config_file.write_text(self.pipeline + "\n")
        self.k.close()
        from holon.execution.service import Kernel
        self.assertEqual(Kernel(self.home).chair_channels(), set(), "no channels configured")

    def test_the_cli_exposes_the_channel_refs_for_runtimes(self):
        # a runtime that fronts a channel (a gateway) reads the refs through
        # the CLI — one parser of [chair], never a second one in the runtime
        from holon import cli
        rc = cli.main(["--home", str(self.home.root), "--json", "chair-channels"])
        self.assertEqual(rc, 0)
        rc = cli.main(["--home", str(self.home.root), "chair-channels"])
        self.assertEqual(rc, 0)  # the text arm prints; the exit is the contract

    def test_an_inbound_channel_identity_can_be_authorized_as_the_chair(self):
        """H8's promise, built (D1 of the 2026-10-25 successor outline).

        The class's own docstring states the mechanism: "a runtime that fronts a channel (a
        gateway) may run Chair commands only for one of these [identities]". Measured 2026-10-24,
        `chair_channels()` was read by nothing but the display command, and a message that
        arrived *from* `telegram:123456` could not become a chair principal at all. A button
        surface whose presses have no principal is a button surface that cannot act.

        The contract, now implemented as `Auth.channel_principal`: a channel identity in
        `[chair] channels` resolves to the chair actor, and one outside it resolves to
        anonymous (never to a chair by default). The guard once skipped (the skip was the
        finding, step 0 of the Chair interaction audit); the seam is built now, so the
        guard asserts directly — it can no longer re-skip, and removing the method fails it."""
        from holon.execution.security import Auth
        auth = Auth(self.k.wconn, self.home)
        # the mechanism a channel front-end needs: given the identity a message came from, who is this?
        self.assertEqual(auth.channel_principal("telegram:123456").actor, "chair")
        self.assertEqual(auth.channel_principal("web:user-7").actor, "chair")
        # fail-closed, every arm: unlisted, empty, malformed, and a config that will not parse
        self.assertNotEqual(auth.channel_principal("telegram:999999").actor, "chair")
        self.assertEqual(auth.channel_principal("telegram:999999").kind, "anonymous")
        self.assertEqual(auth.channel_principal("").kind, "anonymous")
        self.assertEqual(auth.channel_principal(None).kind, "anonymous")
        self.assertEqual(auth.channel_principal("not-a-ref").kind, "anonymous")
        self.home.config_file.write_text(self.pipeline + "\n[chair]\nchannels = [\"")  # unparsable
        self.assertEqual(auth.channel_principal("telegram:123456").kind, "anonymous",
                         "an unreadable config is nobody, not everyone")


class DatabaseVersion(KernelCase):
    """H-09 (integration audit): a database migrated by a newer Holon must refuse to run under
    older code — silently writing to a newer schema is undefined behaviour, and two checkouts
    sharing one launcher made it a live hazard."""

    def _inject_future_migration(self):
        for db in (self.home.work_db, self.home.memory_db):
            c = sqlite3.connect(db)
            c.execute("INSERT INTO schema_migrations VALUES ('9999_future.sql', ?, 'x')",
                      (datetime.now(timezone.utc).isoformat(),))
            c.commit()
            c.close()

    def test_a_database_newer_than_the_code_refuses_to_run(self):
        self._inject_future_migration()
        with self.assertRaises(RuntimeError) as cm:
            Kernel(self.home, "chair")
        self.assertIn("9999_future.sql", str(cm.exception))
        self.assertIn("newer Holon", str(cm.exception))


class NoDeadVocabulary(unittest.TestCase):
    """An enumeration with no reader is entropy wearing a vocabulary's clothes.

    Measured 2026-10-24 across the whole distribution: every name `holon/**/*.py` defines at
    module level in CAPS is matched against every use in the kernel and in the tests. One had no
    reader -- a five-element grade tuple duplicating `vocab.PRIORITIES` a few lines away, read by
    nothing. The audit that removed it found a live example of the same class first: a constant in
    `holon/mcp.py` described intent in a comment while no code read it, which is how two gates
    over one registry came to answer differently (see `test_mcp.OneFence`).

    The contract: a name in `holon/core/vocab.py` is a vocabulary because something reads it.
    A copy with no reader is two places to change one enumeration, and nothing says when one
    moved and the other did not.
    """

    def test_every_vocabulary_member_has_a_reader(self):
        import pathlib
        import re
        from holon.core import vocab

        # The repository root, not the cwd. Measured 2026-10-25: this guard read
        # `pathlib.Path("holon")` and `pathlib.Path("tests")`, which resolve against the
        # working directory — so from any other directory it saw NO source at all, every
        # mention counted as zero, and it failed claiming `vocab.ROLES` had no reader.
        # A guard that only works from one directory is a flaky guard: it passed or failed
        # on where it was run, not on what the code says.
        root = pathlib.Path(__file__).resolve().parents[1]
        src = ""
        # holon/, tests/, the adapters (a surface that keeps its own copy of a vocab member is
        # the exact entropy this guard exists to catch -- pack_surface catches the copy on the
        # lint side, this counts the reader), and install.py (the cold-start path).
        for tree in ("holon", "tests", "adapters"):
            src += "".join(p.read_text() for p in (root / tree).rglob("*.py"))
        src += (root / "install.py").read_text()
        vocab_src = pathlib.Path(vocab.__file__).read_text()
        for name, value in vars(vocab).items():
            if name.startswith("_") or not name.isupper():
                continue
            # every mention in the tree, minus the one that defines it, minus the one in this
            # guard's own docstring: a vocabulary with exactly its definition is unread
            mentions = len(re.findall(rf"\b{re.escape(name)}\b", src))
            definition = len(re.findall(rf"^{re.escape(name)}\s*=", vocab_src, re.M))
            self.assertGreater(mentions - definition, 0,
                               f"vocab.{name} has no reader: an enumeration nothing consumes is "
                               "two places to change one vocabulary. Delete it, or wire it up")


class MemoryIsNeverOnTheCriticalPath(KernelCase):
    """The 2026-11-16 memory audit (docs/design/2026-11-16-memory-architecture-audit.md, M-1/M-2/M-8).

    Memory is bookkeeping about work; work is the product. Both ends of a run used to write memory
    unguarded — `compile_context` at dispatch and `Kernel.submit` at completion — so a memory fault
    could leave a stage with no brief, or return a failure to an agent for a result the kernel had
    already accepted. On an instance that runs unattended, a memory problem must never present as an
    outage. These three tests are the guard: each one fails if its half is removed again.
    """

    def test_a_memory_failure_at_dispatch_still_yields_a_bundle(self):
        t = self.add("Bundle survives a memory fault", intent="the brief must not depend on bookkeeping")
        stage = self.k.work.stages(t["id"])[0]

        def boom(*a, **kw):
            raise sqlite3.OperationalError("database is locked")

        with unittest.mock.patch.object(type(self.k.memory), "mark_used", boom):
            md, meta = compile_context(self.home, self.k.work, self.k.memory, stage["id"], run_id="run_x")
        self.assertIn("Bundle survives a memory fault", md, "the stage still got its work")
        self.assertTrue(any(d.startswith("memory: usage not recorded") for d in meta["degraded"]),
                        meta["degraded"])

    def test_a_memory_failure_at_submit_does_not_fail_the_result(self):
        t = self.add("Submit survives a memory fault", dept="eng", risk="low",
                     intent="the result must outlive the lesson")
        self.plan_and_approve(t, planner=self.hod, assignee=self.dev1, writes=[str(self.workdir / "x.md")])
        c = self.k.claim("execute", self.dev1, task_id=self.k.work.latest(t["id"], "execute")["id"])

        def boom(*a, **kw):
            raise sqlite3.OperationalError("database is locked")

        with unittest.mock.patch.object(type(self.k.memory), "consolidate", boom):
            out = self.k.submit(c.run["id"], self.exec_env())
        self.assertIn("error", out["memory"], out["memory"])
        self.assertEqual(self.k.work.get(t["id"])["status"], "open",
                         "the result landed even though the consolidation raised")
        trail = self.k.wconn.execute("SELECT note FROM events WHERE entity='run' ORDER BY seq DESC LIMIT 1").fetchone()
        self.assertIn("memory consolidation failed", trail[0])

    def test_the_bundle_logs_its_own_recall(self):
        t = self.add("Recall is measured", intent="a zero-hit stretch must be visible")
        stage = self.k.work.stages(t["id"])[0]
        before = self.k.mconn.execute("SELECT count(*) FROM recall_log").fetchone()[0]
        compile_context(self.home, self.k.work, self.k.memory, stage["id"], run_id="run_y")
        rows = [r[0] for r in self.k.mconn.execute(
            "SELECT question FROM recall_log WHERE question LIKE 'bundle:%'").fetchall()]
        self.assertTrue(rows, "the bundle performed a recall and recorded nothing")
        after = self.k.mconn.execute("SELECT count(*) FROM recall_log").fetchone()[0]
        self.assertEqual(after, before + 1)

    def test_a_binding_budget_truncates_stage_material_and_not_memory(self):
        m = self.k.memory
        # A steering constraint is routed by the M-5 portfolio into the PROTECTED
        # "Constraints, decisions, preferences" heading (never cut). A non-steering,
        # transferable item (a fact/lesson) is what the recall family renders under
        # "Relevant memory" -- the section the budget must cut LAST (M-8). Both must
        # survive a crowded bundle; the stage material is what yields.
        m.add_item("org", "constraint", "Memory section survives a crowded bundle and binds future runs",
                   "chair")
        m.add_item("org", "lesson", "Memory section survives a crowded bundle: what was learned here",
                   "agent")
        t = self.add("A crowded bundle", intent="memory must survive the crowd it is crowded by",
                     project_ref="traj:missing")
        stage = self.k.work.stages(t["id"])[0]
        md, meta = compile_context(self.home, self.k.work, self.k.memory, stage["id"], budget=2000,
                                   recall_floor=900,
                                   extra=[("Playbook: a long protocol", "x" * 1200),
                                          ("Playbook: a second protocol", "y" * 400)])
        self.assertIn("## Relevant memory", md,
                      "the recall family never rendered; the fixture must recall a "
                      f"transferable item into it: {meta['degraded']}")
        memory_block = md[md.index("## Relevant memory"):]
        memory_block = memory_block[:memory_block.index("\n## ", 1)] if "\n## " in memory_block[1:] else memory_block
        self.assertNotIn("truncated to fit budget", memory_block,
                         f"the recall family was cut mid-content: {memory_block[:200]}")
        self.assertIn("Memory section survives a crowded bundle", md)
        self.assertTrue(any("Playbook" in d and ("truncated" in d or "reserved for recall" in d)
                            for d in meta["degraded"]),
                        f"stage material is what should have yielded: {meta['degraded']}")


class TheMemoryBudgetAndItsDecay(KernelCase):
    """The second memory tranche (docs/design/2026-11-16-memory-architecture-audit.md, M-3..M-7).

    M-3  one write transaction per run, not one per item — the single write lock was being taken a
         dozen times by one consolidation, which is what N parallel agents queue behind.
    M-4  memory's own logs have a retention window; they grew on every run with no policy.
    M-5  the steering section is a portfolio with an exploration term, so a new constraint can
         reach a brief at all. Ordered by popularity alone it cannot: measured live, the 25th
         executive item had 150 uses against 268 steering items, and selection is what increments
         `uses`, so the ordering was its own reward.
    M-6  the read side of the scope fence: another department's steering content is not carried
         into this brief under a heading that does not mark it as their binding law.
    M-7  a fact can expire. `review_by` existed on every row and was populated on 0 of 1,706.
    """

    def test_a_run_writes_its_memory_in_one_transaction(self):
        self.assertEqual(self.k.memory.add_items([]), [])
        entries = [{"scope": "dept:eng", "kind": "lesson", "content": f"batch lesson {i} about widgets",
                    "provenance": "work:run_batch"} for i in range(5)]
        out = self.k.memory.add_items(entries)
        self.assertEqual([o["action"] for o in out], ["created"] * 5)
        again = self.k.memory.add_items(entries)
        self.assertEqual([a["action"] for a in again], ["reinforced"] * 5,
                         "the batch path must dedup exactly like add_item")
        self.assertEqual([a["id"] for a in again], [o["id"] for o in out],
                         "an exact duplicate reinforces the row it duplicates, never a new one")

    def test_a_run_writes_its_memory_all_or_nothing(self):
        """The observable half of M-3. Behaviour is identical either way, so the guard is atomicity:
        one transaction means a bad entry leaves nothing behind, where a transaction per item left
        the earlier ones written — which is exactly what parallel consolidations were doing to each
        other's partial state."""
        entries = [{"scope": "dept:eng", "kind": "lesson", "content": f"atomic lesson {i} about gaskets",
                    "provenance": "work:run_atomic"} for i in range(3)]
        before = self.k.mconn.execute("SELECT count(*) FROM items").fetchone()[0]
        with self.assertRaises(ValueError):
            self.k.memory.add_items([*entries, {"scope": "dept:eng", "kind": "not_a_kind",
                                                "content": "bad", "provenance": "work:run_atomic"}])
        after = self.k.mconn.execute("SELECT count(*) FROM items").fetchone()[0]
        self.assertEqual(after, before, "a batch that raised wrote part of itself")

    def test_a_never_surfaced_constraint_still_reaches_the_brief(self):
        m = self.k.memory
        # 30 incumbents with uses, all in one scope: the ordering that locked the section
        for i in range(30):
            it = m.add_item("dept:eng", "constraint", f"Incumbent constraint {i} about build hygiene rules",
                            "chair")
            for _ in range(100 + i):
                pass
            m.mark_used([it["id"]] * (200 - i))
        # deliberately shares no word with the task: only the novelty group can surface it, so the
        # assertion isolates the exploration term and not the bm25 relevance group beside it
        fresh = m.add_item("dept:eng", "constraint",
                           "Zephyr rotation supersedes the old pager scheme", "chair")
        t = self.add("Widget grouting standard", dept="eng", risk="low",
                     intent="confirm the widget grouting standard is met")
        stage = self.k.work.stages(t["id"])[0]
        md, meta = compile_context(self.home, self.k.work, self.k.memory, stage["id"])
        section = md[md.index("Constraints, decisions, preferences"):]
        section = section[:section.index("\n## ", 1)] if "\n## " in section[1:] else section
        self.assertIn(f"mem:{fresh['id']}", section,
                      "the novelty slot must spend itself on what popularity would never reach")
        self.assertLess(len([l for l in section.splitlines() if l.startswith("- [")]),
                        int(self.k.memory.steering_slots) + 1, "the budget is a budget")

    def test_another_departments_steering_content_does_not_cross_the_fence(self):
        m = self.k.memory
        # both live in a department this work does not belong to, and both match the task's words,
        # so the only difference between them is the kind — which is the whole assertion
        theirs = m.add_item("dept:community-loo", "constraint",
                            "The quarterly widget rollout must never page the on-call", "chair")
        travels = m.add_item("dept:community-loo", "fact",
                             "The quarterly widget rollout used the shared facts table", "agent")
        t = self.add("Quarterly widget audit", dept="eng", risk="low",
                     intent="audit the quarterly widget rollout")
        stage = self.k.work.stages(t["id"])[0]
        md, _ = compile_context(self.home, self.k.work, self.k.memory, stage["id"])
        self.assertIn("Possibly relevant (other projects)", md, "the section rendered at all")
        other = md[md.index("Possibly relevant (other projects)"):]
        self.assertNotIn(f"mem:{theirs['id']}", other,
                         "one department's binding constraint is not another's to follow")
        self.assertIn(f"mem:{travels['id']}", other, "a plain fact still travels")

    def test_a_fact_gets_a_review_date_and_a_lesson_does_not(self):
        self.k.memory.review_window_days = 30
        fact = self.k.memory.add_item("dept:eng", "fact", "The build cache lives under target/", "agent")
        lesson = self.k.memory.add_item("dept:eng", "lesson", "Warm the build cache before a long run", "agent")
        self.assertTrue(fact["review_by"], "a decaying kind is written with its review date")
        self.assertIsNone(lesson["review_by"], "a lesson is ratified when written; it does not decay")
        # the default is OFF: the machinery ships, the Chair names the number
        self.assertEqual(self.k.memory.review_window_days, 30)
        self.assertIsNone(self.k.memory.add_item("dept:eng", "decision",
                                                 "Warm the cache before a long run", "chair")["review_by"],
                          "and a decision does not either")

    def test_memory_logs_have_a_retention_window(self):
        from holon.integrity import gc as gc_mod
        k = self.k
        for i in range(3):
            k.memory.add_episode("dept:eng", f"an old episode {i}")
        # backdate them: a window collects what is OLDER than it, and an episode written this second
        # is not old, so a test that does not move the clock asserts nothing about collection
        k.mconn.execute("UPDATE episodes SET ts='2020-01-01T00:00:00.000000Z'")
        self.assertEqual(k.mconn.execute("SELECT count(*) FROM episodes").fetchone()[0], 3)
        self.assertEqual(k.memory.prune_logs({"episodes_days": 0})["episodes"],
                         {"days": 0, "rows": 0},
                         "0 is keep: an instance that named no window collects nothing")
        k.config["retention"]["episodes_days"] = 1
        k.config["retention"]["context_log_days"] = 1
        k.config["retention"]["recall_log_days"] = 1
        plan = gc_mod.plan(k)["memory_logs"]
        self.assertEqual(set(plan), {"episodes", "recall_log", "context_log", "usage_log"})
        self.assertEqual(plan["episodes"]["days"], 1)
        # the APPLY half, not only the plan. This test originally stopped at `plan()`, and the
        # apply path raised NameError on its first line for exactly as long as that gap existed: a
        # guard that never runs the destructive half is not a guard on the destructive half.
        (k.home.root / "backups").mkdir(parents=True, exist_ok=True)
        k.config["retention"]["backup_max_age_days"] = 0
        out = gc_mod.apply(k, gc_mod.plan(k), force=True)
        self.assertIn("memory_logs", out, "apply reports what it collected from memory")
        self.assertEqual(out["memory_logs"]["episodes"]["rows"], 3,
                         "the named window collected the episodes")
        self.assertEqual(k.mconn.execute("SELECT count(*) FROM episodes").fetchone()[0], 0)


def _trigger_names() -> list[str]:
    """The heartbeat loop names, read from the source rather than restated here.

    A test that hardcodes the list would pass when a loop is removed and a new one added, which is
    the drift this is meant to catch.
    """
    import inspect

    from holon.execution.service import Kernel

    src = inspect.getsource(Kernel.triggers)
    return re.findall(r'\(\s*"([a-z][a-z ]+)"\s*,', src)


class TheKeepSetIsBoundedBeforeItCompetes(unittest.TestCase):
    """The guard the red team found missing (docs/design/2026-11-17-memory-tranche-red-team.md, R1/R8).

    Every earlier memory-bundle test builds a bundle whose keep set fits inside the budget, so every
    one of them passed while the live defect persisted: 9 of the 15 bundles after M-8 shipped with
    `truncated 'Relevant memory'`, because role + task + 25 steering items + 10 recall items already
    exceeded 24,000 chars. Reserving a size that does not fit reserves nothing. These two tests are
    the shapes the suite never had.
    """

    def _crowded(self, k, items=30, size=700):
        for i in range(items):
            k.memory.add_item("dept:eng", "constraint",
                              f"Constraint {i} about build hygiene. " + ("y" * size), "chair")

    def test_a_steering_section_as_large_as_the_budget_does_not_starve_the_rest(self):
        from tests.helpers import KernelCase

        case = KernelCase()
        case.setUp()
        try:
            k = case.k
            k.memory.steering_chars = 6000
            self._crowded(k)
            t = case.add("A crowded department", dept="eng", risk="low",
                         intent="the plan must survive the constraints")
            stage = k.work.stages(t["id"])[0]
            md, meta = compile_context(case.home, k.work, k.memory, stage["id"], budget=24000,
                                       recall_floor=3600,
                                       extra=[("Playbook: a long protocol", "x" * 13000)])
            self.assertNotIn("truncated 'Relevant memory'", meta["degraded"],
                             f"the recall family was cut mid-content again: {meta['degraded']}")
            body = md[md.index("Constraints, decisions, preferences"):]
            body = body[:body.index("\n## ", 1)] if "\n## " in body[1:] else body
            self.assertLessEqual(len(body), 6200, "the steering section ignored its character cap")
            # the point of the cap: the playbook was NOT sacrificed either. Before it, the steering
            # section's ~11,100 chars left no room for stage material and memory was truncated anyway.
            self.assertIn("Playbook: a long protocol", md,
                          f"stage material was starved for no reason: {meta['degraded']}")
            self.assertFalse([d for d in meta["degraded"] if "Playbook" in d], meta["degraded"])
        finally:
            case.tearDown()

    def test_when_the_keep_set_alone_exceeds_the_budget_the_gap_block_says_so(self):
        """The limit of the fix, stated rather than hidden: memory cannot survive a keep set larger
        than the whole budget, and the agent must be told which section it lost."""
        from tests.helpers import KernelCase

        case = KernelCase()
        case.setUp()
        try:
            k = case.k
            k.memory.steering_chars = 0          # no cap: the pathological shape
            self._crowded(k, items=40, size=900)
            t = case.add("An impossible department", dept="eng", risk="low",
                         intent="nothing can fit here")
            stage = k.work.stages(t["id"])[0]
            md, meta = compile_context(case.home, k.work, k.memory, stage["id"], budget=4000,
                                       recall_floor=1200)
            self.assertIn("Context gaps", md, "a bundle that lost a section must lead with the gap")
            self.assertLess(md.index("Context gaps"), md.index("## Constraints"),
                            "gaps lead, they do not trail")
            # which section is lost depends on the order the budget runs out in; the property is that
            # the loss is NAMED rather than silent
            self.assertTrue(any(d.startswith(("truncated '", "budget exhausted before '"))
                                for d in meta["degraded"]), meta["degraded"])
        finally:
            case.tearDown()


class MemoryFailuresReachTheAgent(unittest.TestCase):
    """R3 and R4 from docs/design/2026-11-17-memory-tranche-red-team.md.

    R4: two of the three M-1/M-2 guards appended their note after the bundle string was already
    assembled, so the only reader was a caller who asked for `meta`. The comment above them claimed
    the gap block carried them. A guard whose only record is a list nobody reads reports success.
    R3: `gold` was hardcoded to 0, so a bundle that rendered a gold standard logged none.
    """

    def test_every_memory_failure_reaches_the_gap_block(self):
        from tests.helpers import KernelCase

        case = KernelCase()
        case.setUp()
        try:
            k = case.k
            t = case.add("Failures must be visible", dept="eng", risk="low", intent="see the gaps")
            stage = k.work.stages(t["id"])[0]
            calls = {"n": 0}
            real = k.memory.log_context

            def boom(*a, **kw):
                calls["n"] += 1
                raise sqlite3.OperationalError("disk I/O error")

            with unittest.mock.patch.object(type(k.memory), "log_context", boom), \
                 unittest.mock.patch.object(type(k.memory), "log_recall", boom):
                md, meta = compile_context(case.home, k.work, k.memory, stage["id"], run_id="run_r4")
            self.assertEqual(calls["n"], 2, "both writes were attempted")
            self.assertIn("Context gaps", md, "the agent was told nothing")
            self.assertIn("memory: context not logged", md,
                          f"the failure never reached the brief: {meta['degraded']}")
            self.assertIn("memory: recall not logged", md,
                          f"the failure never reached the brief: {meta['degraded']}")
            self.assertLess(md.index("Context gaps"), md.index("## Task"),
                            "the gap must lead, or an agent reads the loss as normal")
        finally:
            case.tearDown()

    def test_a_bundle_that_rendered_a_gold_standard_logs_one(self):
        """R3: `gold` was hardcoded to 0, so a brief that carried a gold standard logged none.

        `gold_standard` is stubbed rather than earned with two full work cycles: this test is about
        the count the sensor receives, not about how a gold standard is produced. The assertion is
        two-sided — the section must render AND the row must say 1 — so a fixture that quietly
        rendered nothing cannot pass.
        """
        from tests.helpers import KernelCase

        case = KernelCase()
        case.setUp()
        try:
            k = case.k
            w = case.add("Gold is counted", dept="eng", risk="low", task_class="ops",
                         intent="a verified result exists for this work")
            # the gold section is rendered on execute/verify only, so the fixture needs one
            case.plan_and_approve(w, planner=case.hod, assignee=case.dev1,
                                  writes=[str(case.workdir / "g.md")])
            v = k.work.latest(w["id"], "execute")
            self.assertIsNotNone(v, "no execute stage to compile")
            fake = {"work_id": "tsk_gold000", "summary": "did it well", "documentation": "# Result"}
            with unittest.mock.patch.object(type(k.work), "gold_standard", lambda self, t: fake):
                md, _ = compile_context(case.home, k.work, k.memory, v["id"], run_id="run_r3")
            self.assertIn("Gold standard", md, "the fixture never rendered one, so the count proves nothing")
            row = k.mconn.execute("SELECT gold FROM recall_log WHERE question LIKE 'bundle:%'"
                                  " ORDER BY ts DESC LIMIT 1").fetchone()
            self.assertIsNotNone(row, "the bundle logged no recall")
            self.assertEqual(row[0], 1, f"a rendered gold standard logged {row[0]}")
        finally:
            case.tearDown()



class MemoryCanSayWhatHasExpired(unittest.TestCase):
    """R2 from docs/design/2026-11-17-memory-tranche-red-team.md.

    M-7 shipped the writer half: every fact and open question gets a `review_by`. The reader half
    did not ship, so the field was populated on decaying items and read by nothing — memory could
    represent "expired" and no mechanism could ask which ones are.
    """

    def test_only_past_due_decaying_items_are_reported(self):
        from tests.helpers import KernelCase

        case = KernelCase()
        case.setUp()
        try:
            k = case.k
            m = k.memory
            old = m.add_item("dept:eng", "fact", "An old fact about the build cache", "agent")
            new = m.add_item("dept:eng", "fact", "A current fact about the build cache", "agent")
            m.conn.execute("UPDATE items SET review_by='2020-01-01T00:00:00.000000Z' WHERE id=?", (old["id"],))
            m.conn.execute("UPDATE items SET review_by='2999-01-01T00:00:00.000000Z' WHERE id=?", (new["id"],))
            lesson = m.add_item("dept:eng", "lesson", "A ratified lesson does not decay", "agent")

            due = [i["id"] for i in m.due_for_review()]
            self.assertEqual(due, [old["id"]], "only the past-due decaying item is reported")
            self.assertNotIn(lesson["id"], [i["id"] for i in m.due_for_review()])

            # the CLI reads the same method, so the command and the capability cannot disagree
            out = subprocess.run([sys.executable, "-m", "holon", "--home", str(case.home.root),
                                  "memory", "review"], capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr[-800:])
            self.assertIn("An old fact", out.stdout)
            self.assertNotIn("A current fact", out.stdout)
        finally:
            case.tearDown()


class TheRetentionPolicyHasOneHome(unittest.TestCase):
    """R5/L1 from docs/design/2026-11-17-memory-tranche-red-team.md.

    The three memory-log windows were enumerated in three places — the delete in
    `Memory.prune_logs`, the count in `gc._memory_log_plan`, and the guard in `gc.apply` — so
    `gc` could report zero rows to collect while `prune_logs` deleted them. They now read one
    tuple, and this asserts the config table knows every key in it.
    """

    def test_every_log_window_is_a_documented_config_key(self):
        from holon.capabilities.memory import LOG_WINDOWS
        from holon.execution.service import DEFAULT_CONFIG

        retention = DEFAULT_CONFIG["retention"]
        for table, _column, key in LOG_WINDOWS:
            self.assertIn(key, retention,
                          f"{table}'s window {key} is not in [retention]: a window nothing "
                          "documents is a window an operator cannot set")

    def test_the_plan_and_the_delete_walk_the_same_tables(self):
        """The property is equality of the two sets, not a literal: a plan that reports three
        tables while the delete collects two is the drift this replaces, and only comparing them
        catches it."""
        from datetime import datetime as _dt, timedelta as _td, timezone as _tz

        from tests.helpers import KernelCase

        from holon.capabilities import memory as mem
        from holon.integrity import gc as gc_mod

        case = KernelCase()
        case.setUp()
        try:
            k = case.k
            for i in range(2):
                k.memory.add_episode("dept:eng", f"old episode {i}")
            case.k.mconn.execute("UPDATE episodes SET ts='2020-01-01T00:00:00.000000Z'")
            r = {key: 1 for _t, _c, key in mem.LOG_WINDOWS}
            k.config["retention"].update(r)

            planned = gc_mod._memory_log_plan(k, r, _dt.now(_tz.utc))
            collected = k.memory.prune_logs(r)
            self.assertEqual(set(planned), set(collected),
                             "the plan and the delete disagree about which tables have a window")
            self.assertEqual(set(planned), {t for t, _c, _k in mem.LOG_WINDOWS})
            self.assertEqual(planned["episodes"]["rows"], 2, "the plan did not see the old episodes")
            self.assertEqual(collected["episodes"]["rows"], 2, "the delete did not collect them")
            self.assertEqual(k.mconn.execute("SELECT count(*) FROM episodes").fetchone()[0], 0)
        finally:
            case.tearDown()


class HybridRankingIsMeasuredBeforeItIsTurnedOn(unittest.TestCase):
    """memory-wire 0.10's two-stream RRF, adopted into Holon and measured here.

    docs/design/2026-11-17-memory-wire-comparison.md. The kernels and their constants are borrowed
    (RRF_K 60, overlap weight 0.25, `eval/SWEEP_FUSION.md`); whether they help is a local question,
    and `eval/recall_eval.py` answers it. These tests pin the properties that must hold either way:
    a zero weight means no stream, fusion reorders rather than filters, and the default is off.
    """

    def test_a_zero_weight_is_not_a_stream(self):
        from holon.capabilities.memory import rrf_fuse

        fused = rrf_fuse([["a", "b", "c"], ["c", "a"]], [1.0, 0.0], 3)
        self.assertEqual([k for k, _ in fused], ["a", "b", "c"],
                         "a zero-weighted stream must contribute neither score nor entry")

    def test_fusion_reorders_when_the_streams_disagree(self):
        from holon.capabilities.memory import rrf_fuse

        bm25 = ["a", "b", "c"]
        overlap = ["c"]
        self.assertEqual([k for k, _ in rrf_fuse([bm25, overlap], [1.0, 0.0], 3)], bm25)
        fused = [k for k, _ in rrf_fuse([bm25, overlap], [1.0, 0.25], 3)]
        self.assertNotEqual(fused, bm25, "the second stream changed nothing")
        # and it moves the row BOTH streams found: c is bm25's rank 3 but the only overlap hit, so
        # 1/63 + 0.25/61 beats a's 1/61. Worth pinning because it is the whole mechanism -- and the
        # reason fusion reorders aggressively enough to need the eval before it is turned on.
        self.assertEqual(fused[0], "c", "the row both streams found did not rise")

    def test_fusion_reorders_and_never_filters(self):
        from tests.helpers import KernelCase

        case = KernelCase()
        case.setUp()
        try:
            m = case.k.memory
            for i in range(6):
                m.add_item("dept:eng", "lesson",
                           f"Lesson {i}: the widgets pipeline needs a warm build cache before a long run",
                           "agent")
            m.add_item("dept:eng", "lesson", "Unrelated: penguins tobogganing on their bellies", "agent")
            plain = [i["id"] for i in m.search("widgets pipeline warm build cache", limit=4, fuse=False)]
            fused = [i["id"] for i in m.search("widgets pipeline warm build cache", limit=4, fuse=True)]
            self.assertEqual(set(plain), set(fused),
                             "fusion reordered the pool into a different candidate set")
            self.assertEqual(len(plain), len(fused))
        finally:
            case.tearDown()

    def test_search_defaults_to_the_measured_winner(self):
        """The default is ON because the corrected eval says so (MRR 0.5093 -> 0.6917, up 10/down 2
        of 18). This pins the direction so a later flip is a deliberate edit with a number behind it,
        not an accident of a signature change."""
        import inspect

        from holon.capabilities.memory import Memory

        sig = inspect.signature(Memory.search)
        self.assertTrue(sig.parameters["fuse"].default,
                        "fusion must be on by default; the usage_log basis measured it ahead")
        from tests.helpers import KernelCase

        case = KernelCase()
        case.setUp()
        try:
            m = case.k.memory
            m.add_item("dept:eng", "lesson", "Alpha about widgets and the build cache", "agent")
            fused = [i["id"] for i in m.search("widgets build cache", limit=3, fuse=True)]
            plain = [i["id"] for i in m.search("widgets build cache", limit=3, fuse=False)]
            self.assertEqual(set(fused), set(plain),
                             "fusion reordered the pool into a different candidate set")
        finally:
            case.tearDown()

    def test_the_trim_truncates_and_never_drops(self):
        from holon.capabilities.memory import trim_to_budget

        items = [{"content": "a" * 100}, {"content": "b" * 100}, {"content": "c" * 100}]
        out = trim_to_budget(items, 150)
        self.assertEqual([len(i["content"]) for i in out], [100, 50],
                         "the tail item was dropped instead of truncated")
        self.assertTrue(out[1]["content"].endswith("…[truncated]"), "the cut is not marked")
        self.assertEqual(trim_to_budget(items, 0), items, "0 means no budget, not no memory")

    def test_the_trim_measures_what_the_caller_renders(self):
        from holon.capabilities.memory import trim_to_budget

        # a renderer that adds 10 chars of provenance around every item: the budget must be spent on
        # the emitted bytes, not on the content alone, or the section overflows the allowance it was
        # given by exactly the overhead it ignored
        cost = lambda it: len(it["content"]) + 10
        out = trim_to_budget([{"content": "x" * 50}, {"content": "y" * 50}], 80, measure=cost)
        self.assertEqual(sum(cost(i) for i in out) <= 80, True, f"overspent: {out}")

    def test_usage_is_attributed_to_the_run_that_read_it(self):
        from tests.helpers import KernelCase

        case = KernelCase()
        case.setUp()
        try:
            m = case.k.memory
            item = m.add_item("dept:eng", "lesson", "Attribution makes relevance measurable", "agent")
            m.mark_used([item["id"]], run_id="run_attr1")
            edges = m.usage_edges()
            self.assertEqual([(e["item_id"], e["run_id"]) for e in edges],
                             [(item["id"], "run_attr1")], "the reader edge is not recorded")
        finally:
            case.tearDown()

    def test_a_preview_does_not_mark_memory_as_read(self):
        """A2 of the red team. `holon memory context` compiles a bundle to show a human what a stage
        WOULD get, with no run behind it. It passed `run_id=None`, so `mark_used` still incremented
        `uses` while writing no `usage_log` row: previewing memory permanently moved the counter that
        `never_used` (M-5's novelty slot) and the `uses DESC` incumbent ordering both read. Nobody
        had read the item; the organization's memory said it had been surfaced."""
        from tests.helpers import KernelCase

        case = KernelCase()
        case.setUp()
        try:
            k = case.k
            item = k.memory.add_item("dept:eng", "lesson", "A preview is not a read", "agent")
            self.assertEqual(item["uses"], 0)
            t = case.add("Previewed not run", dept="eng", risk="low", intent="a human looks at this")
            stage = k.work.stages(t["id"])[0]
            compile_context(case.home, k.work, k.memory, stage["id"])      # no run_id: a preview
            self.assertEqual(k.memory.get_item(item["id"])["uses"], 0,
                             "a preview incremented the use counter")
            self.assertEqual(k.memory.usage_edges(), [], "a preview recorded a reader")
        finally:
            case.tearDown()


class MemoryExpiresAndCanBeRestored(unittest.TestCase):
    """F4 of docs/design/2026-11-18-the-two-drives-in-tandem.md.

    The immune system pruned logs and never touched items, so the substrate where outdated VIEWS live
    had no expiry at all: measured live, 2,374 live items with 1,795 (76%) never recalled, 43 retired,
    and `review_by` populated on 0 because the window defaulted off. `gc` had a retention window for
    every log table and none for `items`.

    The Chair's ruling on G9 governs the shape: **quarantine rather than unlink.** An expired item is
    superseded and recoverable, never deleted, because a fact that has aged out is a candidate for
    retirement rather than a row to destroy. Every act is reversible, logged and bounded -- the three
    tests the autonomous-operation constraint asks for.
    """

    def _aged(self, m, kind="fact", days=400, pinned=False, uses=0):
        item = m.add_item("dept:eng", kind, f"An aged {kind} about the widget pipeline", "agent",
                          pinned=pinned)
        m.conn.execute("UPDATE items SET valid_from=?, uses=? WHERE id=?",
                       ((datetime.now(timezone.utc) - timedelta(days=days))
                        .strftime("%Y-%m-%dT%H:%M:%S.%fZ"), uses, item["id"]))
        return item

    def test_an_aged_unused_decaying_item_is_quarantined_not_deleted(self):
        from tests.helpers import KernelCase

        case = KernelCase()
        case.setUp()
        try:
            k = case.k
            old = self._aged(k.memory)
            out = k.memory.expire_stale(days=365)
            self.assertEqual([r["id"] for r in out], [old["id"]])
            row = k.mconn.execute("SELECT superseded_by FROM items WHERE id=?", (old["id"],)).fetchone()
            self.assertEqual(row[0], "expired", "the item was deleted rather than quarantined")
            self.assertIsNotNone(k.mconn.execute("SELECT 1 FROM items WHERE id=?", (old["id"],)).fetchone(),
                                 "the row must survive so the act is reversible")
        finally:
            case.tearDown()

    def test_what_the_immune_system_must_not_expire(self):
        """Bounded in four directions at once. A sweep that ages out a ratified constraint, or
        something an agent used last week, is worse than the bloat it removes."""
        from tests.helpers import KernelCase

        case = KernelCase()
        case.setUp()
        try:
            m = case.k.memory
            pinned = self._aged(m, pinned=True)
            recent = self._aged(m, days=1)
            ratified = self._aged(m, kind="decision")      # not a decaying kind
            used = self._aged(m, uses=5)
            fresh = m.add_item("dept:eng", "fact", "A brand new fact", "agent")

            out = {r["id"] for r in m.expire_stale(days=30)}
            for name, item in (("pinned", pinned), ("recently used", recent),
                               ("a ratified decision", ratified), ("previously recalled", used),
                               ("fresh", fresh)):
                self.assertNotIn(item["id"], out, f"the sweep expired {name}")
        finally:
            case.tearDown()

    def test_the_sweep_is_reversible(self):
        from tests.helpers import KernelCase

        case = KernelCase()
        case.setUp()
        try:
            m = case.k.memory
            old = self._aged(m)
            m.expire_stale(days=365)
            m.restore(old["id"])
            row = m.conn.execute("SELECT superseded_by FROM items WHERE id=?", (old["id"],)).fetchone()
            self.assertIsNone(row[0], "restore did not lift the quarantine")
            self.assertIn(old["id"], [i["id"] for i in m.live_items(["dept:eng"], limit=100)])
        finally:
            case.tearDown()

    def test_restore_does_not_un_retire_a_human_decision(self):
        """`restore` must be scoped to the expiry sentinel. An unscoped UPDATE would let an
        unattended sweep undo a Chair's retirement -- the same act with a different owner."""
        from tests.helpers import KernelCase

        case = KernelCase()
        case.setUp()
        try:
            m = case.k.memory
            item = m.add_item("dept:eng", "fact", "A fact the Chair retired on purpose", "agent")
            m.retire(item["id"])
            # `restore` REFUSES a retired item rather than silently doing nothing. A silent no-op
            # still left it retired, so the old assertion passed while the caller was told nothing:
            # measured 2026-11-19, when this test began erroring on the refusal added in 3a17690 and
            # nobody had run test_core since. The refusal is the stronger behaviour -- it says why.
            with self.assertRaises(ValueError):
                m.restore(item["id"])
            self.assertEqual(m.get_item(item["id"])["superseded_by"], "retired",
                             "restore undid a human retirement")
        finally:
            case.tearDown()

    def test_a_zero_window_is_off_not_expire_everything(self):
        from tests.helpers import KernelCase

        case = KernelCase()
        case.setUp()
        try:
            m = case.k.memory
            old = self._aged(m)
            self.assertEqual(m.expire_stale(days=0), [], "0 must mean no expiry, never all of it")
            self.assertIsNone(m.conn.execute("SELECT superseded_by FROM items WHERE id=?",
                                             (old["id"],)).fetchone()[0])
        finally:
            case.tearDown()

    def test_a_dry_run_reports_without_writing(self):
        from tests.helpers import KernelCase

        case = KernelCase()
        case.setUp()
        try:
            m = case.k.memory
            old = self._aged(m)
            out = m.expire_stale(days=365, dry_run=True)
            self.assertEqual([r["id"] for r in out], [old["id"]], "a dry run must still say what it would do")
            self.assertIsNone(m.conn.execute("SELECT superseded_by FROM items WHERE id=?",
                                             (old["id"],)).fetchone()[0])
        finally:
            case.tearDown()

    def test_the_heartbeat_actually_runs_the_sweep(self):
        """A capability with no caller is the defect class this whole audit keeps finding. The sweep
        must be reachable from `triggers()`, not only from a test."""
        from tests.helpers import KernelCase

        case = KernelCase()
        case.setUp()
        try:
            k = case.k
            self.assertIn("expiry", [n for n, _ in
                                     [(name, None) for name in _trigger_names()]],
                          "the sweep is not a heartbeat loop")
            k.config["memory"]["expire_days"] = 365
            m = k.memory
            old = m.add_item("dept:eng", "fact", "An aged fact the loop should collect", "agent")
            m.conn.execute("UPDATE items SET valid_from='2020-01-01T00:00:00.000000Z' WHERE id=?",
                           (old["id"],))
            fired = [t for t in k.triggers([]) if t.get("trigger") == "expiry"]
            self.assertTrue(fired, "the heartbeat did not run the sweep")
            self.assertEqual(fired[0]["quarantined"], 1)
        finally:
            case.tearDown()


class TheWriteScanSaysHowPartialItIs(unittest.TestCase):
    """G7 (docs/design/2026-11-16-self-healing-and-self-evolution-architecture.md §8).

    The cap was a constant, so every script run in a large tree reported PARTIAL — and PARTIAL did
    not distinguish "6,000 files and I saw 5,000" from "5,000 files and I saw all of them". Those
    call for opposite responses, and a reader holding one of them had to guess which it was.
    """

    def setUp(self):
        import tempfile

        from tests.helpers import KernelCase

        self.case = KernelCase()
        self.case.setUp()
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-scan-"))

    def tearDown(self):
        import shutil

        self.case.tearDown()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _tree(self, n: int) -> Path:
        for i in range(n):
            (self.tmp / f"f{i:05d}.txt").write_text("x")
        return self.tmp

    def test_a_tree_over_the_cap_reports_the_count_it_stopped_at(self):
        from holon.execution import service as svc

        self._tree(60)
        rows, capped = svc._snapshot([self.tmp], cap=50, max_depth=4)
        self.assertTrue(capped, "the cap was reached and not reported")
        self.assertEqual(len(rows), 50, "the snapshot overran its own bound")

    def test_a_tree_under_the_cap_reports_a_complete_scan(self):
        from holon.execution import service as svc

        self._tree(40)
        rows, capped = svc._snapshot([self.tmp], cap=50, max_depth=4)
        self.assertFalse(capped, "a complete scan read as partial")
        # the root's own timestamp is recorded too: it is the only trace a file created and then
        # REMOVED inside it leaves, and a file diff cannot see a file that is gone
        self.assertEqual(len(rows), 41, "40 files and the root")

    def test_the_partiality_is_visible_in_what_was_measured(self):
        """The record's guard, in substance: a capped scan measures LESS, and says by how much.

        Asserting the prose template would be asserting the f-string; this asserts the behaviour the
        prose describes, which is that a write past the cap is not reported as seen.
        """
        from holon.execution import service as svc

        self._tree(60)
        before, _ = svc._snapshot([self.tmp], cap=500, max_depth=4)
        (self.tmp / "written.txt").write_text("y")
        full, full_capped = svc._snapshot([self.tmp], cap=500, max_depth=4)
        capped, capped_hit = svc._snapshot([self.tmp], cap=50, max_depth=4)
        self.assertFalse(full_capped)
        self.assertTrue(capped_hit)
        self.assertLess(len(capped), len(full),
                        "a capped scan measured no less than a complete one")
        # WHICH files fall out is not deterministic -- os.walk yields a flat directory in whatever
        # order the filesystem holds, so a first cut of this test asserted that the newly written
        # file specifically would be missed, and it flaked in a combined run when the file happened
        # to land inside the first fifty entries. The claim that is always true is the one above:
        # a partial scan sees strictly less.
        self.assertTrue(svc._writes_between(before, full, [self.tmp]),
                        "the uncapped scan saw the write and reported nothing")


class AnExpiredItemCanBeRestoredFromTheCommandLine(unittest.TestCase):
    """Audit finding 4: an unattended expiry was reversible only from a Python prompt.

    `_memory_expiry` quarantines aged items on the heartbeat and the design says the sweep is
    reversible by construction -- `Memory.restore` clears the marker. But the `memory` command had no
    `restore` subcommand and no MCP tool either, so "reversible" was true for whoever can open a
    Python shell, which is not who gets paged.

    The door is chair-actor, like `retire` and `promote`: the loop acts unattended, the undo is a
    deliberate human act.
    """

    def setUp(self):
        from tests.helpers import KernelCase

        self.case = KernelCase()
        self.case.setUp()
        self.k = self.case.k
        self.case.k.auth.init_chair_key()

    def tearDown(self):
        self.case.tearDown()

    def _expired(self):
        """One item the expiry sweep would quarantine."""
        import holon.capabilities.memory as M

        item = self.k.memory.add_item("org", "fact", "the deploy step is manual",
                                      "expiry-probe", confidence="medium")
        self.k.mconn.execute("UPDATE items SET superseded_by=? WHERE id=?",
                             (M.Memory.EXPIRED, item["id"]))
        self.k.mconn.commit()
        return item["id"]

    def _args(self, **kw):
        import types

        base = {"as_": None, "json": False, "home": None, "token": None, "mode": "rw",
                "help": False, "dry_run": False}
        base.update(kw)
        return types.SimpleNamespace(**base)

    def test_restore_clears_the_expiry_marker(self):
        from holon.cli import cmd_memory_restore

        iid = self._expired()
        cmd_memory_restore(self._args(item_id=iid), self.k)
        row = self.k.mconn.execute("SELECT superseded_by FROM items WHERE id=?", (iid,)).fetchone()
        self.assertIsNone(row[0], "the expiry marker is still set")

    def test_restore_refuses_an_item_that_was_retired_on_purpose(self):
        from holon.cli import cmd_memory_restore

        item = self.k.memory.add_item("org", "fact", "a superseded fact", "retire-probe")
        self.k.memory.retire(item["id"])
        with self.assertRaises(Exception):
            cmd_memory_restore(self._args(item_id=item["id"]), self.k)

    def test_the_command_is_registered_as_chair(self):
        from holon import cli

        row = next((c for c in cli.manifest() if c["command"] == "restore"), None)
        self.assertIsNotNone(row, "memory restore is not in the registry")
        self.assertEqual(row["actor"], "chair",
                         "undoing an unattended expiry is a deliberate human act")


class TheUsageLineMayCarryACost(KernelCase):
    """A run's cost must be reachable from what the harness actually prints.

    `metrics.unpriced` reports 10 departments whose runs carry no cost, so
    `cost_per_verified_result` has no sample and its bound can never fire. MEASURED: 2360 runs,
    0 with a cost. The writers are wired; the gap is that `usage_from_lines` hardcodes
    `"cost": None`, and `drivers.run` takes cost ONLY from the JSON envelope when per-call lines
    matched -- so a harness stopped before its summary (the documented case) yields tokens and no
    cost, every time.
    """

    def test_the_usage_line_may_carry_a_cost(self):
        from holon.execution import drivers
        text = "in=100 out=50 cost=0.0123\nin=200 out=60 cost=0.0200\n"
        got = drivers.usage_from_lines(
            r"in=(?P<tokens_in>[0-9]+) out=(?P<tokens_out>[0-9]+) cost=(?P<cost>[0-9.]+)", text)
        self.assertIsNotNone(got)
        self.assertEqual(got["tokens_in"], 300)
        self.assertEqual(got["tokens_out"], 110)
        self.assertAlmostEqual(got["cost"], 0.0323, places=6)


class AUsageLineMayReportOneTotal(KernelCase):
    """A harness that prints ONE cumulative figure gets `tokens_total`, not a faked split.

    Measured live 2026-12-22: a `codex exec` run ends with `tokens used\\n228,704` — one
    session total, no in/out split — and `runs.tokens_in`/`tokens_out` stayed NULL forever,
    so every token surface read the run as unmeasured. `tokens_total` (migration 0051)
    records the harness's own figure; `tokens_in`/`tokens_out` stay honestly NULL rather
    than being invented by splitting the total.
    """

    def test_a_single_total_line_records_tokens_total_alone(self):
        from holon.execution import drivers
        text = "working...\ndone\ntokens used\n228,704\n"
        got = drivers.usage_from_lines(
            r"tokens used\s*(?P<tokens_total>[0-9,]+)", text, cumulative=True)
        self.assertEqual(got["tokens_total"], 228704)
        self.assertIsNone(got["tokens_in"], "no split is reported; none is invented")
        self.assertIsNone(got["tokens_out"])

    def test_a_split_plus_total_line_records_all_three(self):
        """The stream-json terminal event carries the harness's own total alongside the split."""
        from holon.execution import drivers
        line = ('{"type": "result", "session_id": "s", "exit_code": 0, "text": "...", '
                '"tokens": {"input": 1200, "output": 300, "total": 1500, '
                '"cache_read": 0, "cache_write": 0}, "duration_ms": 5}')
        got = drivers.usage_from_lines(
            r'"type":\s*"result".*"tokens":\s*\{\s*"input":\s*(?P<tokens_in>[0-9]+)\s*,'
            r'\s*"output":\s*(?P<tokens_out>[0-9]+)\s*,\s*"total":\s*(?P<tokens_total>[0-9]+)',
            "noise\n" + line + "\n")
        self.assertEqual((got["tokens_in"], got["tokens_out"], got["tokens_total"]),
                         (1200, 300, 1500))

    def test_a_total_only_pattern_needs_no_split_groups(self):
        """`from_toml` accepts tokens_total alone — and still refuses a pattern with no usage."""
        from holon.execution.drivers import Driver, DriverError
        base = ('name = "t"\ncommand = "x {briefing}"\n'
                'usage_line = \'tokens used\\s*(?P<tokens_total>[0-9,]+)\'\n')
        self.assertEqual(Driver.from_toml(base, "t").usage_line,
                         r"tokens used\s*(?P<tokens_total>[0-9,]+)")
        with self.assertRaises(DriverError):
            Driver.from_toml(base.replace("tokens_total", "other"), "t")

    def test_posture_args_take_the_same_placeholders_as_the_command(self):
        """`--add-dir {brief_dir}` inside act_args must resolve per-run, not sit literal."""
        from holon.execution import drivers
        d = drivers.Driver.from_toml(
            'name = "t"\ncommand = "x {read_only}{act_args} {briefing}"\n'
            'act_args = "--sandbox workspace-write --add-dir {brief_dir}"\n', "t")
        tmp = Path(tempfile.mkdtemp())
        (tmp / "brief.md").write_text("do it")
        brief = {"stage": "execute", "brief_md": str(tmp / "brief.md"),
                 "context_md": str(tmp / "c.md"), "identity_md": None,
                 "result_path": str(tmp / "result.json"), "workdir": str(tmp),
                 "run_id": "run_1", "task_id": "task_1", "holon": "/bin/holon",
                 "employee_id": "e", "employee_slug": "e", "scope": {"name": "org"}}
        cmd, _ = drivers.render(d, brief)
        self.assertIn(f"--add-dir {tmp}", cmd)
        self.assertNotIn("{brief_dir}", cmd)


class AnAbsentLogSaysSo(KernelCase):
    """A run with no log must read differently from a log that says nothing.

    `classify_log(None)` returned `("unknown", "")` -- the same answer as a log that exists and
    matches no pattern. MEASURED 2026-11-24: 13 failed runs on the live estate have `log_path`
    NULL (they died before `set_run_paths`) and no `stdout_tail` column exists to fall back on, so
    the operator could not tell "the harness never wrote a log" from "the log says nothing".
    The other branch already makes this distinction for a missing FILE; the absent PATH did not.
    """

    def test_an_absent_log_says_so(self):
        from holon.execution import failure
        cls, evidence = failure.classify_log(None)
        self.assertEqual(cls, "unknown")
        self.assertTrue(evidence, "an absent log must say why it has no answer")
        self.assertIn("no log", evidence.lower())


class TheKernelsOwnRefusalIsClassifiable(KernelCase):
    """A refusal the kernel wrote must classify, not read as an unknown failure.

    MEASURED 2026-11-24: 13 failed runs carry a 222-byte `driver.log` whose entire content is the
    kernel's own refusal -- "REFUSED: its command does not resolve on this machine" -- and no
    pattern matched it, so `classify_log` returned ("unknown", "") and the runs counted as
    unclassifiable. The kernel wrote the evidence itself; the classifier just did not know its own
    words.
    """

    def test_the_kernels_own_refusal_is_classifiable(self):
        import tempfile
        from holon.execution import failure
        with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
            fh.write("$ some cmd\nREFUSED: its command does not resolve on this machine: for\n")
            path = fh.name
        cls, evidence = failure.classify_log(path)
        self.assertEqual(cls, "missing_dependency")
        self.assertTrue(evidence)


class AnAdoptedUnitStatesWhyItHasNoWrites(KernelCase):
    """The adopted-unit branch says it states the reason, then returns no reason.

    MEASURED 2026-11-24 (review round 3, CONFIRMED against the tree): `measured_writes` has an
    adopted-unit branch whose own comment reads "the reason is stated rather than a zero being
    reported", and the dict it returns has no `reason` key -- only outputs/by_kind/has_run/
    runs_seen/tokens. A reader cannot tell "an adopted unit has no runs to count" from "a subject
    that ran and wrote nothing", which is the distinction the function exists to preserve.
    """

    def test_an_adopted_unit_states_why_it_has_no_writes(self):
        import tempfile
        from holon.core.paths import Home
        from holon.execution import dossier
        k = Kernel(Home(Path(tempfile.mkdtemp()) / "home"))
        got = dossier.measured_writes(k, "sys:some-adopted-unit.timer")
        self.assertFalse(got["has_run"])
        self.assertIn("reason", got, "the branch's own comment says the reason is stated")
        self.assertIn("adopted", got["reason"].lower())



if __name__ == "__main__":
    unittest.main()
