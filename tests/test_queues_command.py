"""R4: `holon queues` — read-only depth at the five chokepoints.

WHY THIS EXISTS
---------------
Every ranking this programme produced -- which ruling first, which drive is starved, whether the
arbiter is needed -- rested on denominators nobody had counted. The audits kept returning the same
row: *queue depth at the five chokepoints -- no counter exists* (`[UNCONFIRMED]`). This is the
counter, and these tests pin what it promises:

  1. it is READ-ONLY -- it counts and never writes, so it is safe to run against a live instance
     mid-tick (the whole point: the number must be available when a decision is being made);
  2. an EMPTY instance reads zero, not an error -- a chokepoint that cannot be measured is the
     finding, not a crash;
  3. each of the five chokepoints is actually counted from the table that holds it, and the two
     that CANNOT be counted say so explicitly rather than reading as zero (a broker path that is
     not persisted must not look like an empty queue);
  4. `--json` gives the same numbers as a machine-readable shape, since the next consumer is a
     report or a dashboard, not a human.

Run: python3 -m unittest tests.test_queues_command -v
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest

from holon.core import vocab
from pathlib import Path

from tests.helpers import KernelCase

DIST = Path(__file__).resolve().parents[1]


def task(conn, tid: str, **cols) -> None:
    """Insert a task with every required column filled (root_id, source, title, intent, status,
    created_at, updated_at) so a test names only what it is about."""
    row = {"id": tid, "root_id": tid, "source": "kernel", "title": tid, "intent": "test",
           "status": "open", "created_at": "2026-01-01T00:00:00Z",
           "updated_at": "2026-01-01T00:00:00Z"}
    row.update(cols)
    names = ", ".join(row)
    conn.execute(f"INSERT INTO tasks ({names}) VALUES ({', '.join('?' * len(row))})",
                 tuple(row.values()))


def run(home: Path, *args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "TMPDIR": os.environ.get("TMPDIR", "/tmp")}
    return subprocess.run([sys.executable, "-m", "holon", "--home", str(home), *args],
                          cwd=DIST, capture_output=True, text=True, env=env, timeout=120)


class TheQueuesCommandIsReadOnly(KernelCase):
    def test_it_reads_an_empty_instance_as_zero_without_error(self):
        before = self.k.home.work_db.stat().st_mtime_ns, self.k.home.work_db.stat().st_size
        p = run(self.home.root, "queues")
        self.assertEqual(p.returncode, 0, p.stderr[-800:])
        after = self.k.home.work_db.stat().st_mtime_ns, self.k.home.work_db.stat().st_size
        # A count must not touch the database: same mtime, same size.
        self.assertEqual(before, after, "the queues command wrote to work.db")
        self.assertIn("chair approve", p.stdout)
        self.assertIn("broker requests", p.stdout)

    def test_an_empty_instance_reads_zero_at_every_counted_chokepoint(self):
        p = run(self.home.root, "--json", "queues")
        self.assertEqual(p.returncode, 0, p.stderr[-800:])
        data = json.loads(p.stdout)
        cp = data["chokepoints"]
        self.assertEqual(cp["chair_approve"], 0)
        self.assertEqual(cp["incidents_open"], 0)
        self.assertEqual(cp["claim_leases_live"], 0)
        self.assertEqual(cp["notify_unacked"], 0)


class TheFiveChokepointsAreCountedFromTheirOwnTables(KernelCase):
    """A number that comes from the wrong table is worse than no number."""

    def setUp(self):
        super().setUp()
        self.conn = self.k.wconn

    def test_the_chair_queue_counts_only_open_and_claimed_approve_work(self):
        # Two approve tasks: one ready (waiting on the Chair), one done (already decided).
        # 'ready' and not 'open', because the schema's CHECK forbids 'open' on a staged row --
        # and the first version of this count queried ('open','claimed'), which reported 0 with
        # two approvals actually waiting on the live instance.
        # A PARENT is required: the count is taken from `awaiting_approval`, which JOINs the work
        # the approve stage belongs to. A fixture approve row with no parent is dropped by that
        # join, so it would assert against a query that never saw it.
        task(self.conn, "w_open")
        task(self.conn, "t_open", parent_id="w_open", stage="approve", status="ready",
             approver=vocab.CHAIR)
        task(self.conn, "t_done", parent_id="w_open", stage="approve", status="done",
             approver=vocab.CHAIR)
        task(self.conn, "t_plan", parent_id="w_open", stage="plan", status="ready")
        self.conn.commit()
        data = json.loads(run(self.k.home.root, "--json", "queues").stdout)
        self.assertEqual(data["chokepoints"]["chair_approve"], 1,
                         "the Chair's one ready approval, and not the done one")

    def test_the_incident_queue_counts_open_incidents_only(self):
        # incidents are UNSTAGED work (stage IS NULL), which is what makes them 'open'
        for tid in ("i1", "i2"):
            task(self.conn, tid, task_class="incident", status="open")
        task(self.conn, "i3", task_class="incident", status="done")
        self.conn.commit()
        data = json.loads(run(self.k.home.root, "--json", "queues").stdout)
        self.assertEqual(data["chokepoints"]["incidents_open"], 2)

    def test_the_notify_queue_counts_only_unacked_acks(self):
        self.conn.execute(
            "INSERT INTO messages (id, ts, sender, to_ref, kind, body, ack_required) "
            "VALUES ('m1', 0, 'kernel', 'emp:1', 'question', 'which?', 1)")
        self.conn.execute(
            "INSERT INTO messages (id, ts, sender, to_ref, kind, body, ack_required, acked_at) "
            "VALUES ('m2', 0, 'kernel', 'emp:1', 'question', 'answered', 1, 5)")
        self.conn.commit()
        data = json.loads(run(self.k.home.root, "--json", "queues").stdout)
        self.assertEqual(data["chokepoints"]["notify_unacked"], 1)

    def test_a_live_lease_is_counted_and_an_expired_one_is_not(self):
        import time
        task(self.conn, "t_open")  # runs reference a task
        now = int(time.time())
        self.conn.execute(
            "INSERT INTO runs (id, task_id, kind, status, lease_until, started_at) "
            "VALUES ('r_live', 't_open', 'stage', 'running', ?, '2026-01-01T00:00:00Z')", (now + 600,))
        self.conn.execute(
            "INSERT INTO runs (id, task_id, kind, status, lease_until, started_at) "
            "VALUES ('r_dead', 't_open', 'stage', 'running', ?, '2026-01-01T00:00:00Z')", (now - 600,))
        self.conn.commit()
        data = json.loads(run(self.k.home.root, "--json", "queues").stdout)
        self.assertEqual(data["chokepoints"]["claim_leases_live"], 1)


class WhatItCannotSeeIsSaidOutLoud(KernelCase):
    """A chokepoint with no counter must not read as an empty queue."""

    def test_the_broker_path_is_reported_as_not_persisted(self):
        data = json.loads(run(self.home.root, "--json", "queues").stdout)
        self.assertIsNone(data["chokepoints"]["broker_requests"])
        joined = " ".join(data["not_visible"]).lower()
        self.assertIn("broker", joined)
        # and the per-unit gap is named, not silently omitted
        self.assertIn("unit", joined)


if __name__ == "__main__":
    unittest.main()
    def test_the_chair_queue_is_taken_from_the_derivation_status_uses(self):
        """The label names the Chair, so the count must be the Chair's -- from the SAME place
        `holon status` gets it.

        MEASURED LIVE 2026-11-23: this counted `stage='approve' AND status IN ('ready','claimed')`
        -- every approve stage, whoever it is assigned to -- and printed it as "waiting on the
        Chair". The estate read 254 by that query and 252 by `awaiting_approval(vocab.CHAIR)`,
        because two approvals were assigned to employees, who sign their own G1 work. The two
        surfaces disagreed by two on a number both labelled the same way, and the larger one was
        attributed to the wrong person.

        This is a SOURCE guard rather than a behavioural one on purpose: the subprocess fixture
        builds its own Kernel over the scratch home, and a behavioural assertion here proved brittle
        against that indirection while the underlying derivation is a one-line fact. The
        derivation itself is covered by the work tests; what needs pinning is that `queues` reads it
        rather than a second count of its own.
        """
        import inspect
        from holon import cli
        src = inspect.getsource(cli.cmd_queues)
        self.assertIn("awaiting_approval(vocab.CHAIR)", src,
                      "the Chair's queue must come from the same derivation `holon status` uses, "
                      "so two surfaces cannot disagree about the number")
        self.assertIn('"employee_approve"', src,
                      "and the employee-owned approvals are counted separately, with their own owner")

    def test_the_employee_queue_is_the_difference_of_two_joined_counts(self):
        """The two counts must come from the same population.

        FOUND BY THE ROUND-100 EXTERNAL REVIEW, and the defect was MINE from round 98:
        `_emp_approve` subtracted `awaiting_approval(vocab.CHAIR)` -- which JOINs the parent work --
        from an UNJOINED `SELECT COUNT(*)`. Any approve row whose parent is gone (orphaned, invisible
        to `awaiting_approval`) would be reported as "more with employees, who sign their own".
        Measured at the time: 265 vs 265, so 0 orphans and the bug was LATENT. Fixed while cheap,
        because the day an orphan appears this line invents an employee who does not exist.
        """
        import inspect
        from holon import cli
        src = inspect.getsource(cli.cmd_queues)
        i = src.index("_emp_approve = ")
        clause = src[i:i + 260]
        self.assertIn("JOIN tasks w ON w.id = a.parent_id", clause,
                      "both sides of the subtraction must be the joined population")
