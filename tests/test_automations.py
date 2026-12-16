"""One registry over every automation on the machine, whatever clock runs it.

The kernel already owned the clock for anything that is work. What it did not own was the other
estate — the systemd timers and crontab entries — so an agent asked "what runs here?" needed two
schedulers, three formats and a manual join, and a job that existed in BOTH at once (a Holon
schedule failing a hundred times beside the unit that replaced it) read as two healthy rows.

These guards hold the registry's three rules: a native row is derived and never copied, an adopted
row records an observation rather than assuming one, and a foreign unit that is really WORK is
reported as mis-tiered rather than quietly adopted.
"""

import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from holon.execution import automations
from holon.integrity import doctor
from tests.helpers import KernelCase


class Recurring(KernelCase):
    """The fixture every class here needs: an approved recurring plan and its armed schedule."""

    def _recurring(self, title="Daily digest", command=None):
        w = self.add(title, dept="eng", task_class="digest")
        approval = self.plan(w, writes=[], assignee=self.dev1, lane="script" if command else None,
                             **({"command": command} if command else {}))
        plan_id = self.k.work.needs(approval["id"])[0]
        self.k.approve(approval["id"], note="ok", recurring=True)
        return self.k.schedules.add("recurring", "0 9 * * *", template_id=plan_id)


class TheRegistry(Recurring):

    def test_every_schedule_is_a_row_with_no_second_store(self):
        """The native half is DERIVED. A copy would drift from `schedules` on the first change, which
        is the failure the whole registry exists to end."""
        s = self._recurring("Native digest")
        rows = automations.list_all(self.k)
        row = next(r for r in rows if r["ref"] == s["id"])
        self.assertEqual(row["tier"], "native")
        self.assertEqual(row["title"], "Native digest")
        self.assertEqual(row["state"], "on")
        # and it follows the source: disable the schedule, the registry says so on the next call
        self.k.schedules.set_enabled(s["id"], False)
        again = next(r for r in automations.list_all(self.k) if r["ref"] == s["id"])
        self.assertEqual(again["state"], "off", "no cached copy to go stale")

    def test_an_adopted_unit_round_trips_through_the_registry(self):
        r = automations.adopt(self.k, backend="systemd-user", unit="unit-a.timer",
                              purpose="Backs up the thing", owner="ishanp", cadence="0 3 * * *")
        self.assertEqual(r["tier"], "adopted")
        self.assertEqual(r["backend"], "systemd-user")
        self.assertEqual(r["state"], "unknown", "nothing has observed it yet")
        again = automations.show(self.k, "sys:unit-a.timer")
        self.assertEqual(again["purpose"], "Backs up the thing")
        self.assertEqual(again["owner"], "ishanp")
        self.assertIn("journalctl --user -u unit-a.timer", again["log"],
                      "the log destination is NAMED, not faked: the kernel does not read journald")

    def test_a_crontab_ref_is_derived_from_its_text(self):
        """A crontab entry has no name, so an edited cronline must be a DIFFERENT automation — never
        a silent overwrite of the old one's record."""
        a = automations.adopt(self.k, backend="crontab", unit="*/5 * * * * docker exec x y",
                              purpose="Fires the routines")
        b = automations.adopt(self.k, backend="crontab", unit="*/6 * * * * docker exec x y",
                              purpose="Fires the routines")
        self.assertNotEqual(a["ref"], b["ref"])
        self.assertTrue(a["ref"].startswith("cron:"))

    def test_an_adopt_without_a_purpose_is_refused(self):
        """A row with no purpose is a name in a table. The purpose is the whole point of adopting."""
        with self.assertRaises(ValueError):
            automations.adopt(self.k, backend="systemd-user", unit="u.timer", purpose="   ")
        with self.assertRaises(ValueError):
            automations.adopt(self.k, backend="at", unit="u", purpose="x")

    def test_reconcile_observes_and_writes_what_it_saw(self):
        automations.adopt(self.k, backend="systemd-user", unit="unit-b.timer", purpose="Watches a disk")
        with mock.patch.object(automations, "_systemctl_show", return_value="active"), \
             mock.patch.object(automations, "_cron_daemon_running", return_value=False):
            out = automations.reconcile(self.k)
        self.assertEqual(out["observed"], 1)
        row = automations.show(self.k, "sys:unit-b.timer")
        self.assertEqual(row["state"], "active")
        self.assertIsNotNone(row["last_seen_at"])

    def test_a_unit_that_cannot_be_reached_keeps_its_previous_answer(self):
        """One failed probe is not a dead unit. Marking it dead on a transient failure is how a
        registry trains its reader to ignore it."""
        automations.adopt(self.k, backend="systemd-user", unit="unit-c.timer", purpose="Flaky probe")
        with mock.patch.object(automations, "_systemctl_show", return_value="active"):
            automations.reconcile(self.k)
        with mock.patch.object(automations, "_systemctl_show", return_value=None):
            automations.reconcile(self.k)
        row = automations.show(self.k, "sys:unit-c.timer")
        self.assertEqual(row["state"], "unknown", "it says it does not know, not that it is dead")


class TheAdoptContract(Recurring):
    def test_a_department_slug_resolves_to_the_id_the_table_references(self):
        """`--dept` takes the slug — the convention every other command uses — and `dept_id`
        references `departments(id)`. Passing the slug straight through raised a raw
        `IntegrityError: FOREIGN KEY constraint failed` on the registry's own documented flag."""
        dept = self.k.wconn.execute("SELECT id, slug FROM departments WHERE slug='eng'").fetchone()
        if not dept:
            self.skipTest("no eng department in this fixture")
        r = automations.adopt(self.k, backend="systemd-user", unit="dept-linked.timer",
                              purpose="Belongs to eng", dept=dept[1])
        self.assertEqual(r["dept"], dept[0], "the id is stored, not the slug")

    def test_an_unknown_department_names_the_ones_that_exist(self):
        """A refusal that names the fix must name the fix that works — the same rule the hire note
        follows. A foreign-key error names nothing."""
        with self.assertRaises(ValueError) as caught:
            automations.adopt(self.k, backend="systemd-user", unit="bad-dept.timer",
                              purpose="No such department", dept="never-existed")
        msg = str(caught.exception)
        self.assertIn("no department", msg)
        self.assertIn("departments:", msg)

    def test_retire_removes_the_row_and_keeps_the_history(self):
        """`adopt` had no inverse, so a mistaken adoption was permanent and only a hand edit of the
        store could undo it — the thing the registry exists to end."""
        r = automations.adopt(self.k, backend="systemd-user", unit="retire-me.timer",
                              purpose="Goes away")
        self.assertEqual(automations.retire(self.k, r["ref"])["retired"], True)
        self.assertEqual([x for x in automations.list_all(self.k, tier="adopted")
                          if x["ref"] == r["ref"]], [])
        notes = [e["note"] for e in self.k.work.events(r["ref"], 10)]
        self.assertIn("retired", " ".join(n for n in notes if n))

    def test_retire_refuses_a_native_schedule_and_names_the_verb(self):
        """A native schedule is retired through its own lifecycle, and the refusal says so rather
        than deleting a row it does not own."""
        s = self._recurring("Native that stays")
        with self.assertRaises(ValueError) as caught:
            automations.retire(self.k, s["id"])
        self.assertIn("schedule disable", str(caught.exception))

    def test_reconcile_if_due_does_nothing_while_the_answer_is_fresh(self):
        """The automatic caller shares its threshold with the check, so it cannot disagree with it.
        A reconcile on every tick would be a subprocess per adopted row per two minutes."""
        automations.adopt(self.k, backend="systemd-user", unit="fresh-due.timer", purpose="Just seen")
        with mock.patch.object(automations, "_systemctl_show", return_value="active"):
            automations.reconcile(self.k)
        with mock.patch.object(automations, "reconcile",
                               side_effect=AssertionError("reconciled while fresh")) as never:
            self.assertIsNone(automations.reconcile_if_due(self.k))
            never.assert_not_called()


class TheDoctorsEstateChecks(Recurring):
    def test_a_never_observed_row_is_reported(self):
        automations.adopt(self.k, backend="systemd-user", unit="never-seen.timer", purpose="Unwatched")
        found = [f for f in doctor.run(self.k) if f["check"] == "automation.unseen"]
        self.assertEqual(len(found), 1, "the registry must not report an assumption as a fact")
        self.assertIn("never-seen.timer", found[0]["message"])
        self.assertIn("reconcile", found[0]["message"], "the finding names the fix")

    def test_an_hour_without_an_observation_is_stale(self):
        """The grace is the OBSERVATION's cadence, not the automation's. The first version used a
        flat 24 hours, so a one-minute timer reconciled six hours ago read as healthy."""
        automations.adopt(self.k, backend="systemd-user", unit="hour-old.timer", purpose="Unwatched")
        stale = (datetime.now(timezone.utc) - automations.UNSEEN_GRACE
                 - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%S.000000Z")
        self.k.wconn.execute("UPDATE adopted_automations SET last_seen='active', last_seen_at=? "
                             "WHERE unit=?", (stale, "hour-old.timer"))
        found = [f for f in doctor.run(self.k) if f["check"] == "automation.unseen"
                 and "hour-old.timer" in f["message"]]
        self.assertEqual(len(found), 1)

    def test_a_recently_observed_row_is_silent(self):
        """The calibration: the same check must stay quiet on a row it has just seen, or it cries
        wolf on every heartbeat and is muted by its own noise."""
        automations.adopt(self.k, backend="systemd-user", unit="fresh.timer", purpose="Watched")
        with mock.patch.object(automations, "_systemctl_show", return_value="active"):
            automations.reconcile(self.k)
        found = [f for f in doctor.run(self.k) if f["check"] == "automation.unseen"
                 and "fresh.timer" in f["message"]]
        self.assertEqual(found, [])

    def test_a_native_schedule_matching_an_adopted_purpose_is_reported(self):
        """The design says the check spans the TIERS. Comparing adopted rows to adopted rows misses
        the exact case the registry exists for: a Holon schedule beside the unit that replaced it."""
        self._recurring("Same job as the unit")
        automations.adopt(self.k, backend="systemd-user", unit="dupe-cross.timer",
                          purpose="Same job as the unit")
        found = [f for f in doctor.run(self.k) if f["check"] == "automation.duplicate"
                 and "dupe-cross.timer" in f["message"]]
        self.assertEqual(len(found), 1, "one purpose across two tiers is one finding")
        self.assertRegex(found[0]["message"], r"sch_")

    def test_one_job_at_two_clock_times_is_not_a_duplicate(self):
        """THE DESIGN'S OWN PATTERN, AND THE FIRST VERSION FLAGGED IT. The daily quotes are ONE
        approved plan fired at 00:30 AND 15:30; the script picks `day-start` before noon and
        `day-end` after, so two fires are the whole point. Keying on the title reported it as a
        duplicate — and on the live instance 4 of the 5 groups it named were this shape."""
        row = self._recurring("One job, two fires")   # -> the schedule row
        self.k.schedules.add("recurring", "30 15 * * *", template_id=row["template_id"])
        found = [f for f in doctor.run(self.k) if f["check"] == "automation.duplicate"
                 and "one job, two fires" in f["message"]]
        self.assertEqual(found, [], "one job at two clock times is by design")

    def test_two_plans_with_one_purpose_are_reported(self):
        """And the case it exists for: the SAME job approved twice, under two plans."""
        self._recurring("Same job twice")
        self._recurring("Same job twice")
        found = [f for f in doctor.run(self.k) if f["check"] == "automation.duplicate"
                 and "same job twice" in f["message"]]
        self.assertEqual(len(found), 1)
        self.assertIn("different jobs", found[0]["message"])

    def test_two_automations_with_one_purpose_are_reported(self):
        """The exact shape the registry exists to catch: the same job in two schedulers, each
        looking healthy in its own."""
        automations.adopt(self.k, backend="systemd-user", unit="dupe-a.timer", purpose="The same job")
        automations.adopt(self.k, backend="systemd-user", unit="dupe-b.timer", purpose="The same job")
        found = [f for f in doctor.run(self.k) if f["check"] == "automation.duplicate"]
        self.assertEqual(len(found), 1, "one purpose, two automations, one finding")
        self.assertIn("dupe-a.timer", found[0]["message"])
        self.assertIn("dupe-b.timer", found[0]["message"])

    def test_work_parked_in_a_unit_file_is_reported_as_mis_tiered(self):
        """A systemd unit that calls the kernel is an operation wearing a unit file: no approval, no
        ledger, no isolation. It is work, and the registry says so instead of adopting it quietly."""
        d = self.systemd_user
        d.mkdir(exist_ok=True)
        timer, service = d / "zz-doctest-holon.timer", d / "zz-doctest-holon.service"
        try:
            # THE COMMAND LIVES IN THE SERVICE. The first version wrote it into the TIMER, where
            # `ExecStart` never appears, so the guard passed a shape that does not occur and stayed
            # silent on the real one — measured: loo-events-notify.timer names no `holon`,
            # loo-events-notify.service names the command.
            timer.write_text("[Timer]\nOnUnitActiveSec=10min\n")
            # `holon ` in the body is what the check matches, so a repo-relative path exercises
            # the same branch without naming a host's home (scrub.home).
            service.write_text("[Service]\nExecStart=/opt/holon/bin/holon tick\n")
            automations.adopt(self.k, backend="systemd-user", unit=timer.name, purpose="Parked work")
            found = [f for f in doctor.run(self.k) if f["check"] == "automation.mis-tiered"
                     and timer.name in f["message"]]
            self.assertEqual(len(found), 1, "the SERVICE unit is read, so the check fires")
            self.assertIn("kernel's tier", found[0]["message"])
        finally:
            timer.unlink(missing_ok=True)
            service.unlink(missing_ok=True)

    def test_a_permanent_disposition_is_the_answer_not_a_finding(self):
        """The N-1 backstop runs `holon` on purpose — it MUST sit outside the plane it guards.
        Once `classify` records `permanent-watchdog`, mis-tiered stops re-arguing the decided
        question every doctor run; only an internalize-candidate is still asked it."""
        d = self.systemd_user
        timer = d / "zz-permanent.timer"
        service = d / "zz-permanent.service"
        timer.write_text("[Timer]\nOnUnitActiveSec=5min\n")
        service.write_text("[Service]\nExecStart=/opt/holon/bin/holon watchdog\n")
        automations.adopt(self.k, backend="systemd-user", unit=timer.name, purpose="the N-1")
        automations.classify(self.k, "sys:zz-permanent.timer", "permanent-watchdog",
                             reason="it must outlive the service it guards")
        found = [f for f in doctor.run(self.k)
                 if f["check"] == "automation.mis-tiered" and timer.name in f["message"]]
        self.assertEqual(found, [], "a recorded permanent disposition is not re-litigated")

    def test_the_mis_tiered_message_names_the_command_that_fixes_it(self):
        """A finding that says "this work is in the wrong tier" must name the door to the right one.

        The governed tier has exactly one entrance -- `holon operation add --lane script` -- and the
        message described the destination in prose ("an approved operation with a ledger, a lane and
        isolation") while naming no command, so the reader had to find the door themselves. Every
        other check in this family names its fix: `schedule.nowake` names `schedule enable`,
        `schedule.nowork` names the check. The ledger's law is that a message naming a fix names the
        fix that WORKS; this one named none at all.

        The flags asserted are the ones `operation add` actually requires (measured against a real
        instance: `--cron`, `--lane script`, `--command`, `--intent`, `--dept`, and the title), so a
        future rename of the command fails here instead of leaving a message that sends the reader
        to a form the parser refuses.
        """
        d = self.systemd_user
        d.mkdir(exist_ok=True)
        timer, service = d / "zz-doctest-tier.timer", d / "zz-doctest-tier.service"
        try:
            timer.write_text("[Timer]\nOnUnitActiveSec=10min\n")
            # `holon ` in the body is what the check matches, so a repo-relative path exercises
            # the same branch without naming a host's home (scrub.home).
            service.write_text("[Service]\nExecStart=/opt/holon/bin/holon tick\n")
            automations.adopt(self.k, backend="systemd-user", unit=timer.name,
                              purpose="Parked work")
            found = [f for f in doctor.run(self.k) if f["check"] == "automation.mis-tiered"
                     and timer.name in f["message"]]
            self.assertEqual(len(found), 1)
            msg = found[0]["message"]
            self.assertIn("holon operation add", msg, "the door to the governed tier, named")
            for flag in ("--lane script", "--command", "--intent", "--dept", "--cron"):
                self.assertIn(flag, msg, f"the command the message names needs {flag}")
            self.assertIn("Parked work", msg, "and it carries THIS unit's purpose, not a template")
        finally:
            timer.unlink(missing_ok=True)
            service.unlink(missing_ok=True)

class AnAdoptedAutomationSaysWhoAdoptedItAndWhen(unittest.TestCase):
    """The registry stores who adopted an automation and when, and its own reader drops both.

    `automations._adopted` SELECTs `adopted_at` and `adopted_by` explicitly -- they are columns 8
    and 9 of the row -- and the mapper that follows reads `r[10]` and `r[11]` (`state`,
    `last_seen_at`) and never `r[8]` or `r[9]`. So the two columns are fetched on every read and
    thrown away on every read.

    WHY IT MATTERS, NOT JUST COSMETICALLY: "which automation did the Chair adopt, and when" is the
    question the adoption record exists to answer. It is stored at adoption (`:280` writes both),
    and it is unrecoverable from every reader. An operator asking when a thing entered the registry
    gets nothing, because the answer was in the SELECT the reader already made.
    """

    def _adopted_row(self):
        import sqlite3
        from holon.execution import automations
        from holon.core.db import now
        # the registry's own shape, adopted through its own writer
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE adopted_automations (id TEXT, backend TEXT, unit TEXT, "
                     "purpose TEXT, dept_id TEXT, owner TEXT, cadence TEXT, health TEXT, "
                     "adopted_at TEXT, adopted_by TEXT, last_seen TEXT, last_seen_at TEXT, "
                     "notes TEXT, disposition TEXT, disposition_reason TEXT, "
                     "disposition_at TEXT, disposition_by TEXT)")
        conn.execute("INSERT INTO adopted_automations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     ("auto1", "systemd-user", "u1", "the purpose", None, None, "* * * * *",
                      "healthy", "2026-11-19T00:00:00.000000Z", "emp:chair", "healthy",
                      "2026-11-19T00:00:00.000000Z", "", "internalize-candidate", None, None, None))
        rows = automations._adopted(conn)
        self.assertTrue(rows, "the fixture must adopt something")
        return rows[0]

    def test_the_row_carries_who_and_when(self):
        row = self._adopted_row()
        self.assertIn("adopted_at", row,
                      "the reader fetches `adopted_at` and drops it: the column is in the SELECT "
                      "and not in the row, so the answer is thrown away on every read")
        self.assertIn("adopted_by", row,
                      "the reader fetches `adopted_by` and drops it: which automation did the "
                      "Chair adopt is stored at adoption and unreadable ever since")


class TheTwoPlaneDisposition(Recurring):
    """The trust-plane law (BYLAWS §11): the disposition, the internalize refusal and the
    credential preflight are guarded by tests/test_trust_disposition.py. What remains here is
    the preflight's ONE conservative direction: a declared input that does not exist cannot be
    proven unreachable — that is the unit's own defect, reported by its own health, not ours."""

    def test_a_missing_env_file_is_the_units_own_defect_not_a_block(self):
        secret_dir = self.tmp / "secrets"
        secret_dir.mkdir()
        script = self.tmp / "job3.py"
        script.write_text(f'ENV = "{self.tmp}/does-not-exist.env"\n')
        import sys as _sys
        (self.systemd_user / "plane-missing.timer").write_text("[Timer]\nOnCalendar=daily\n")
        (self.systemd_user / "plane-missing.service").write_text(
            f"[Service]\nExecStart={_sys.executable} {script}\n")
        automations.adopt(self.k, backend="systemd-user", unit="plane-missing.timer", purpose="x")
        plan = automations.internalize_plan(self.k, "sys:plane-missing.timer")
        self.assertEqual(plan["preflight_blocks"], [])


class TheDualPairGuard(Recurring):
    """One job, two clocks: the enable/insert guard and doctor's pair finding are guarded by
    tests/test_trust_disposition.py. What remains here is the retirement half of the contract:
    once the adopted row is gone, nothing owns the job but the native schedule."""

    def test_a_shared_interpreter_is_not_a_shared_job(self):
        """MEASURED LIVE 2026-12-08: the day `automation.dual_pair` shipped it raised ten errors,
        every one a native schedule and an adopted unit that merely shared
        `mcp-venv/bin/python` — the interpreter was collected as a 'script path' and substring-
        matched every Python command on the estate. The job's identity is the payload script,
        never the runtime."""
        (self.systemd_user / "interp-a.timer").write_text("[Timer]\nOnCalendar=daily\n")
        (self.systemd_user / "interp-a.service").write_text(
            "[Service]\nExecStart=/opt/venv/bin/python /opt/jobs/job_a.py --go\n")
        automations.adopt(self.k, backend="systemd-user", unit="interp-a.timer", purpose="job a")
        self._recurring("Unrelated python job",
                        command="/opt/venv/bin/python /opt/jobs/job_b.py --go")
        self.assertEqual(automations.dual_pairs(self.k), [],
                         "two Python jobs sharing an interpreter are not a dual pair")
        conn = self.k.wconn
        self.assertEqual(automations.adopted_owners_of_command(
            conn, "/opt/venv/bin/python /opt/jobs/job_b.py --go"), [],
            "the shadow guard must not refuse a schedule over a shared interpreter either")
        owners = automations.adopted_owners_of_command(
            conn, "/opt/venv/bin/python /opt/jobs/job_a.py --go")
        self.assertEqual([o["ref"] for o in owners], ["sys:interp-a.timer"],
                         "the real twin still owns its job")

    def test_retiring_the_adopted_row_frees_the_native_schedule(self):
        (self.systemd_user / "pair-job.timer").write_text("[Timer]\nOnCalendar=daily\n")
        (self.systemd_user / "pair-job.service").write_text(
            "[Service]\nExecStart=/opt/jobs/pair_job.py --go\n")
        automations.adopt(self.k, backend="systemd-user", unit="pair-job.timer", purpose="the pair")
        row = self._recurring("Pair job", command="python3 /opt/jobs/pair_job.py --go")
        sid = row["id"]
        self.k.schedules.set_enabled(sid, False)
        automations.classify(self.k, "sys:pair-job.timer", "permanent-systemd",
                             reason="operator credentials")
        with self.assertRaises(ValueError):
            self.k.schedules.set_enabled(sid, True, _cap_only=True)
        automations.retire(self.k, "sys:pair-job.timer")
        self.k.schedules.set_enabled(sid, True, _cap_only=True)
        self.assertTrue(self.k.schedules.get(sid)["enabled"],
                        "with the adopted row gone nothing owns the job but the native schedule")


class TheRegistrysHostBlindSpots(Recurring):
    """doctor's two new probes: a live estate timer nobody adopted, and an adopted row whose
    host unit is dead. Both are facts only the host can give; 'cannot ask' is never 'dead'."""

    def test_an_untracked_estate_timer_is_reported(self):
        (self.systemd_user / "holon-zz-stray.timer").write_text("[Timer]\nOnCalendar=daily\n")
        (self.systemd_user / "holon-tick.timer").write_text("[Timer]\nOnCalendar=daily\n")
        found = [f for f in doctor.run(self.k) if f["check"] == "automation.untracked_timer"]
        self.assertEqual(len(found), 1)
        self.assertIn("holon-zz-stray.timer", found[0]["message"])
        self.assertNotIn("holon-tick.timer", found[0]["message"],
                         "the kernel's own units are known, not untracked")

    def test_an_adopted_row_names_itself_in_the_remediation(self):
        (self.systemd_user / "holon-zz-stray.timer").write_text("[Timer]\nOnCalendar=daily\n")
        found = [f for f in doctor.run(self.k) if f["check"] == "automation.untracked_timer"]
        self.assertIn("automation adopt", found[0]["message"])
        self.assertIn("automation classify", found[0]["message"])

    def test_an_adopted_unit_that_is_dead_on_the_host_is_drift(self):
        automations.adopt(self.k, backend="systemd-user", unit="dead-job.timer", purpose="gone")
        with mock.patch.object(automations, "host_state", return_value="inactive"):
            found = [f for f in doctor.run(self.k)
                     if f["check"] == "unit.adopted_inactive" and "dead-job.timer" in f["message"]]
        self.assertEqual(len(found), 1, "a registry row for a unit that does not fire is drift")
        self.assertIn("unadopt", found[0]["message"], "the finding names the fix")

    def test_an_active_adopted_unit_is_silent(self):
        (self.systemd_user / "live-job.timer").write_text("[Timer]\nOnCalendar=daily\n")
        automations.adopt(self.k, backend="systemd-user", unit="live-job.timer", purpose="runs")
        with mock.patch.object(automations, "host_state", return_value="active"):
            found = [f for f in doctor.run(self.k)
                     if f["check"] == "unit.adopted_inactive" and "live-job.timer" in f["message"]]
        self.assertEqual(found, [])

    def test_unknown_host_state_is_never_reported_as_dead(self):
        """systemctl declining to answer (no bus, a container) is 'unknown', not 'inactive': a
        check that cannot ask must not manufacture drift."""
        automations.adopt(self.k, backend="systemd-user", unit="maybe-job.timer", purpose="?")
        with mock.patch.object(automations, "host_state", return_value="unknown"):
            found = [f for f in doctor.run(self.k)
                     if f["check"] == "unit.adopted_inactive" and "maybe-job.timer" in f["message"]]
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
