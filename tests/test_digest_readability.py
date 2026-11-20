"""The digest line tells the Chair what to decide and how to act on it.

Measured live 2026-10-30, the Chair's Telegram: 14 lines of

    approve? Operation: reddit-karma-lane-weekly-hod-audit (holon plan show tsk_01M5QXZ6MY437S0VFQN1KVCW2Y)

Three things are wrong with that, and all three cost the Chair time:
1. **The id is not typable.** 27 Crockford-base32 characters, case-sensitive, with no way to
   recover from one wrong character — and the command it names does an exact lookup, so a
   near-miss reads as "not found" rather than "did you mean".
2. **The line names no consequence.** The Chair is being asked to authorise an unattended
   operation that runs forever on a schedule. Whether it needs an agent or a command, how often
   it fires, and whether it reaches people outside the organization are all in the row and none
   were rendered — so every line looks the same and all 14 must be opened to be distinguished.
3. **`approve? Operation: X` reads as a question about a operation.** What is being approved is a
   plan, and the Chair's command is `plan approve`.

The digest's twin rows (the buttons a chat surface renders) are parsed from the prose, so the
line's shape is load-bearing: `digest_rows` reads the trailing `(command ref)` for a button's
id and verb. These guards therefore hold both the prose a human reads and the row a button
renders, because changing one without the other silently drops the button.
"""

import re
import shutil
import tempfile

from tests.helpers import KernelCase


class TheDigestNamesWhatItAsks(KernelCase):
    config = "[grading]\nnovelty_min_verified = 0\n[autonomy]\nverify_sample_rate = 0\n"

    def _routine_line(self, **kw):
        kw.setdefault("dept", "eng")
        kw.setdefault("cron", "0 7 * * *")
        kw.setdefault("intent", "Summarise the inbox and file it")
        a = self.k.add_operation(kw.pop("title", "notes-digest"), **kw)
        lines = self.k.pending_for_chair(0)
        return [x for x in lines if a["id"] in x or a["title"].replace("Operation: ", "") in x][0], a

    def test_the_line_says_what_is_being_approved_not_just_its_name(self):
        line, _ = self._routine_line(title="notes-digest", cron="0 7 * * *")
        self.assertTrue(line.startswith("approve? "), line)
        self.assertIn("notes-digest", line)
        # what the Chair is actually deciding, in words a reader can act on
        self.assertRegex(line, r"(?i)(once a day|times a day|on demand|every|hourly)",
                         "the cadence is what makes a operation worth reading about")

    def test_a_routine_that_reaches_outside_says_so_on_the_line(self):
        """The Chair's standing rule: an outside-reach operation lands disabled and is enabled
        per job. A line that cannot show that hides the consequence of approving it."""
        line, _ = self._routine_line(
            title="send-applicant-reply",
            intent="Email each applicant a personalised reply about their application.")
        self.assertRegex(line, r"(?i)(outside|third part|reaches)",
                         f"outside reach is the fact the approver needs: {line}")

    def test_the_cadence_reads_like_something_a_person_says(self):
        """`1 times a day` for an hourly job was the first render of this: the count is right and
        the sentence is wrong, and a reader who sees it trusts the rest of the line less."""
        from holon.execution.service import Kernel
        cases = {
            "0 7 * * *": "once a day",
            "30 * * * *": "hourly",
            "*/5 * * * *": "288 times a day",
            "0 */6 * * *": "4 times a day",
            "0 */12 * * *": "2 times a day",
            "0 */2 * * *": "12 times a day",
            "0 6 * * 1": "once a day",
            "0 8,20 * * *": "2 times a day",
            "": "on demand (no cron: you fire it)",
            "not a cron": "on schedule `not a cron`",
        }
        for cron, expected in cases.items():
            self.assertEqual(Kernel._cadence(cron), expected, cron)

    def test_the_lane_the_routine_will_run_in_is_named(self):
        """A script lane runs a command an unattended cron can execute; a full lane plans,
        approves, executes and verifies. That is the difference between a line of config and
        an agent session on every firing."""
        line, _ = self._routine_line(title="notes-digest", command="true")
        self.assertIn("script", line, line)

    def test_the_id_stays_but_the_command_decides_the_same_thing(self):
        """The id is not shortened — a short id needs a resolver, a schema change and a migration,
        and the ULIDs stay 27 characters either way. What changes is that the command beside the
        id is now the one that DECIDES it (`plan approve`), so the line names both the subject and
        the action, instead of naming a read-only `plan show` that answers nothing."""
        line, a = self._routine_line(title="notes-digest")
        self.assertIn(a["id"], line, "the full id is the machine route and must survive")
        self.assertIn("holon plan approve", line, "and the verb is the decision, not a lookup")

    def test_the_button_twin_still_gets_its_id_and_verb(self):
        """The rows a chat surface renders are derived from the same lines. A line that no
        longer ends in a resolvable `(command ref)` loses its button, and the Chair is back
        to typing 27 characters."""
        self._routine_line(title="notes-digest")
        rows = self.k.digest_rows(0)
        decide = [r for r in rows if r["kind"] == "decision"]
        self.assertTrue(decide, f"no decision row: {rows}")
        self.assertIsNotNone(decide[0]["id"], decide[0])
        self.assertTrue(decide[0]["action"], decide[0])
        self.assertTrue(decide[0]["id"].startswith("tsk_"), decide[0]["id"])
        # and the prose the row rides beside is the same line, not a second description
        self.assertIn("notes-digest", decide[0]["text"])

    def test_an_incident_line_says_what_failed_once(self):
        """`incident: Incident: runs keep failing on tsk_...` stutters the word Incident —
        the kind label and the title's own prefix say the same thing — and names an id with
        no subject. The subject is the work that keeps failing, and it must be reachable."""
        self.install_fake_driver("fake", mode="garbage")
        self.add(dept="eng")
        for _ in range(4):
            self.k.dispatch(self.hod, "plan")
        # the heartbeat's own order: the sweep finds the failures and opens the incident, and only
        # then does the digest name it
        self.k.triggers()
        owed = self.k.pending_for_chair(0)
        line = [x for x in owed if x.startswith("incident")]
        self.assertTrue(line, f"the incident reaches the Chair; owes={owed}")
        line = line[0]
        self.assertNotIn("incident: Incident:", line, "the label and the title stutter")
        self.assertRegex(line, r"(?i)incident", "it is still recognisable as one")
        self.assertRegex(line, r"(?i)(runs|stage|harness|model|brief)",
                         "it names the class of failure")
        self.assertRegex(line, r"(?i)(task show|holon task)",
                         "and how to look at it")


    def test_a_schedule_incident_names_the_schedule_not_its_id(self):
        """The subject of the sentence is the thing to go and fix. A hash is not a thing.

        Measured live 2026-11-13: the digest the Chair received carried 32 incident lines, and
        12 of them read `incident: schedule sch_01M6NGN9S4GH2B62JQBFQ5BSXH keeps failing`. The
        id was the subject. A schedule has no title column, so the name is built from what it
        fires: WHO it wakes and WHEN.
        """
        from holon.core.db import write_txn
        sc = self.k.schedules.add("wake", "0 7 * * *", employee_id=self.hod, stage="plan")
        # a schedule that has failed enough times to open an incident
        with write_txn(self.k.wconn):
            self.k.wconn.execute("UPDATE schedules SET failure_streak=? WHERE id=?",
                                 (int(self.k.config["healing"]["schedule_failures_for_incident"]), sc["id"]))
        self.k.triggers()
        owed = self.k.pending_for_chair(0)
        line = [x for x in owed if "keeps failing" in x]
        self.assertTrue(line, f"the failing schedule reaches the Chair; owes={owed}")
        line = line[0]
        self.assertNotIn(sc["id"], line,
                         "the digest names the schedule by what it does, not by its id")
        self.assertRegex(line, r"(?i)(wake|job|scheduled)",
                         "and says what kind of thing it is")
        self.assertRegex(line, r"(?i)(day|hour|minute|week|month|on demand|weekday|morning|"
                               r"evening|night|monday|tuesday|wednesday|thursday|friday|"
                               r"saturday|sunday|UTC)",
                         "and WHEN it fires, because the clock is what makes it actionable")

    def test_an_incident_is_not_a_question(self):
        """A channel rendering buttons must not offer to 'answer' an incident.

        Measured live 2026-11-13: `digest_rows` classified **35 of 36** digest lines as
        `question`, including 32 incidents. Every incident in the organisation would have
        carried a reply affordance, promising the Chair an answer to a thing that needs
        fixing, not answering.
        """
        rows = self.k.digest_rows(0)
        for r in rows:
            if r["text"].startswith(("incident:", "failed:", "lane breach")):
                self.assertEqual(r["kind"], "incident",
                                 f"an incident is not a question: {r['text'][:90]}")
            if r["text"].startswith("approve?"):
                self.assertEqual(r["kind"], "decision")
            if r["text"].startswith("question on"):
                self.assertEqual(r["kind"], "question")

    def test_the_prose_never_contradicts_the_rendered_inbox(self):
        """THE OPERATOR SAW ONE MESSAGE SAY TWO OPPOSITE THINGS.

        Measured 2026-11-20 on both bots:

            Holon needs you:
            - incident: doctor reports dispatch.crashed ...

            Nothing needs you.

            No decisions or questions are waiting for you.

        Two populations rendered into one message: the kernel's prose (unfiltered, incidents
        included) above the renderer's inbox (filtered to decisions and questions,
        `OWED_KINDS`). `deliver` now sends the RENDERER'S view whenever it has rows, and the
        prose only where the renderer has nothing to show -- so the two can no longer be
        spliced together. This pins that structure, because it is what ends the
        contradiction: the prose is a fallback for an empty render, never a second opinion
        beside it."""
        from holon.core.db import write_txn

        sc = self.k.schedules.add("wake", "0 7 * * *", employee_id=self.hod, stage="plan")
        with write_txn(self.k.wconn):
            self.k.wconn.execute("UPDATE schedules SET failure_streak=? WHERE id=?",
                                 (int(self.k.config["healing"]["schedule_failures_for_incident"]),
                                  sc["id"]))
        self.k.triggers()
        rows = self.k.digest_rows(0)
        self.assertTrue(rows, "the incident produces digest rows")

        # the rendered view of those rows is what the phone gets
        from adapters.telegram import render as _render
        text, _keys = _render.screen("inbox", rows)
        # The inbox shows what is OWED (decisions and questions). An incident-only digest owes
        # nothing there, so it correctly says so and points at Incidents -- the contradiction
        # the operator saw was the kernel's prose spliced in ABOVE this text, claiming the
        # opposite. The guard is that the prose never rides beside it.
        self.assertNotIn("Holon needs you:", text,
                         "the rendered inbox must not wear the prose's claim")
        if "Nothing needs you." in text:
            self.assertIn("No decisions or questions", text,
                          "the empty state says what is empty, not that nothing happened")


if __name__ == "__main__":
    import unittest
    unittest.main()
