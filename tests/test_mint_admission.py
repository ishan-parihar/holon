"""Package item 6 + roster guard (2026-12-16): per-generator mint admission at `_incident`,
and the seating-site roster guard in `Schedules.insert`/`set_enabled`.

The measured failure both guards answer: incident roots minted at 353/h with one subject
re-minting 29x/3h because `_incident` deduped only against OPEN incidents — a closed incident
re-opened on the next sweep — and recurring rows seated `enabled=1` by schema default in
`testing` state with `employee_id` NULL, regenerating the roster past its cap of 20.
"""

import json
import unittest
from datetime import datetime, timedelta, timezone

from holon.core.db import now, write_txn
from holon.execution.work import TransitionError
from tests.helpers import KernelCase


def _ago(hours: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class MintAdmission(KernelCase):
    config = "incident_mint_cooldown_h = 6\nincident_mints_per_cause_per_day = 3\n"

    def _mint(self, title: str):
        return self.k._incident(title, "the cause")

    def _close(self, inc: str) -> None:
        self.k.work._finish(self.k.work.get(inc), "done", "recovered", actor="kernel")

    def _setting(self, key: str):
        r = self.k.wconn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r[0] if r else None

    def test_a_closed_incident_does_not_remint_inside_the_cooldown(self):
        inc = self._mint("Incident: runs keep failing on tsk_cooldown")["incident"]
        self._close(inc)
        # The resolvers close on recovery; the admission persists ACROSS closure.
        self.assertIsNone(self._mint("Incident: runs keep failing on tsk_cooldown"))
        self.assertEqual(self._setting("mint_suppressed_total"), "1")

    def test_a_cause_mints_again_after_the_cooldown_expires(self):
        inc = self._mint("Incident: runs keep failing on tsk_again")["incident"]
        self._close(inc)
        key = self.k.incident_key("Incident: runs keep failing on tsk_again")
        with write_txn(self.k.wconn):
            self.k.wconn.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                                 (f"mint_last:{key}", _ago(7)))
        again = self._mint("Incident: runs keep failing on tsk_again")
        self.assertIsNotNone(again)

    def test_the_daily_cap_binds_even_after_the_cooldown(self):
        title = "Incident: runs keep failing on tsk_capped"
        key = self.k.incident_key(title)
        with write_txn(self.k.wconn):
            self.k.wconn.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                                 (f"mint_last:{key}", _ago(7)))
            self.k.wconn.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                                 (f"mint_ledger:{key}", json.dumps([_ago(7), _ago(7), _ago(7)])))
        self.assertIsNone(self._mint(title))
        self.assertEqual(self._setting(f"mint_suppressed:{key}"), "1")

    def test_a_different_cause_is_not_suppressed(self):
        self._mint("Incident: runs keep failing on tsk_alpha")
        other = self._mint("Incident: runs keep failing on tsk_beta")
        self.assertIsNotNone(other)


class MintAdmissionOff(KernelCase):
    """Both bounds 0 (the shipped default) is the pre-2026-12-16 shape: close -> re-mint."""

    config = "incident_mint_cooldown_h = 0\nincident_mints_per_cause_per_day = 0\n"

    def test_unbounded_remints_after_close(self):
        inc = self.k._incident("Incident: runs keep failing on tsk_off", "the cause")["incident"]
        self.k.work._finish(self.k.work.get(inc), "done", "recovered", actor="kernel")
        again = self.k._incident("Incident: runs keep failing on tsk_off", "the cause")
        self.assertIsNotNone(again)


class RosterGuard(KernelCase):
    def _recurring_plan(self, title: str) -> str:
        w = self.add(title, dept="eng", task_class="digest")
        approval = self.plan(w, writes=[], assignee=self.dev1, lane="script", command="true")
        plan_id = self.k.work.needs(approval["id"])[0]
        self.k.approve(approval["id"], note="ok", recurring=True)
        return plan_id

    def _seat(self, title: str) -> str:
        return self.k.schedules.add("recurring", "0 3 * * *",
                                    template_id=self._recurring_plan(title))["id"]

    def test_a_new_recurring_row_declares_testing_not_production(self):
        sid = self._seat("seat testing")
        row = self.k.wconn.execute(
            "SELECT state FROM automation_lifecycle WHERE kind='operation' AND ref=?",
            (sid,)).fetchone()
        self.assertEqual(row[0], "testing")

    def test_enable_refuses_an_unproven_row_by_name(self):
        sid = self._seat("unproven")
        with self.assertRaises(TransitionError) as cm:
            self.k.schedules.set_enabled(sid, True)
        self.assertIn("no production proof", str(cm.exception))

    def test_enable_refuses_above_the_cap_naming_it(self):
        sid = self._seat("capped")
        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "UPDATE automation_lifecycle SET state='production', changed_by='chair',"
                " note='proved' WHERE kind='operation' AND ref=?", (sid,))
            # every recurring row already enabled, at the cap of 20
            self.k.wconn.execute("UPDATE schedules SET enabled=1 WHERE kind='recurring'")
            n = self.k.wconn.execute(
                "SELECT count(*) FROM schedules WHERE kind='recurring' AND enabled=1").fetchone()[0]
            self.k.wconn.execute(
                "INSERT INTO schedules (id, kind, cron, created_at, enabled) VALUES ('sch_dummy', 'recurring', '0 4 * * *', ?, 1)",
                (now(),))
        self.assertGreaterEqual(n, 1)
        # push the enabled count to the cap with dummy rows, then the real enable must refuse
        with write_txn(self.k.wconn):
            have = self.k.wconn.execute(
                "SELECT count(*) FROM schedules WHERE kind='recurring' AND enabled=1").fetchone()[0]
            for i in range(20 - have):
                self.k.wconn.execute(
                    "INSERT INTO schedules (id, kind, cron, created_at, enabled) VALUES (?, 'recurring', '0 4 * * *', ?, 1)",
                    (f"sch_pad{i}", now()))
        with self.assertRaises(TransitionError) as cm:
            self.k.schedules.set_enabled(sid, True)
        self.assertIn("cap of 20", str(cm.exception))

    def test_force_is_the_chairs_recorded_escape(self):
        sid = self._seat("forced")
        out = self.k.schedules.set_enabled(sid, True, force=True)
        self.assertEqual(out["enabled"], 1)


if __name__ == "__main__":
    unittest.main()
