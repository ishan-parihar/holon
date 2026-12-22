"""Task rows a human can read over a phone, and the incident prose that opens them.

Measured on the live instance (2026-11-18), the Chair opened an incident and got, verbatim:

    tsk_01M7K2PXXQG9JQ3Y4C1NFT15HM  work     [done] P1  Incident: doctor reports code.dirty

    `holon doctor` reports:
    - the heartbeat runs this working tree (/home/<operator>/holon) and it has 2 uncommitted changes ...
    ...

Three things are wrong, and the fix is three parts:

  1. `_line()` leads with a 30-character opaque id, a raw enum token in brackets and a bare
     `P1`. It is the shared row formatter (`task show`, `task list`, `task tree`, `objective`,
     the MCP contract), so it is NOT changed. `human_row` is added BESIDE it: the id moves to
     the footer, the status is a word, the priority is only shown when it changes a decision,
     and the title — the thing a reader actually wants — comes first.

  2. The incident's intent is DATA, not formatting: the host path and the raw shell command
     were written INTO the stored text when the incident was opened. `_doctor_incident_intent`
     now composes operator-facing prose: what is wrong, what it means, what to run.

  3. `task show` itself is a human surface (the Telegram board opens it), so its default text
     rendering is now the human one. The machine contract is `holon --json task show`, and it
     is byte-identical: that is what proves this change is additive.

The `_line()` function's output is provably unchanged: it is not edited at all, and the
`--json` payload for `task show` is golden-compared to what the kernel printed before this
change.
"""

import contextlib
import io
import json
import re
import unittest

from holon import cli
from holon.core import vocab

from tests.helpers import KernelCase

# a real ULID buys nothing by being real: the row contract is about shape, not about
# one particular id. `tsk_` + 26 Crockford-base32 characters is what `holon/core/ids.py` mints.
WORK_ID = "tsk_01M7K2PXXQG9JQ3Y4C1NFT15HM"
FOOTER = "🆔 tsk_01M7…FT15HM"          # first 8 + ellipsis + last 6
ULID_LIKE = re.compile(r"[0-9A-Z]{26}")


def _work(**over):
    row = {"id": WORK_ID, "stage": None, "status": "open", "priority": 1,
           "title": "Incident: doctor reports code.dirty", "outcome": None,
           "task_class": "incident", "blocked_reason": None}
    row.update(over)
    return row


class TheRowAPersonCanRead(unittest.TestCase):
    """A one-line projection: subject first, facts second, id last."""

    def test_the_id_appears_once_at_the_very_end_as_a_footer(self):
        row = cli.human_row(_work())
        self.assertNotIn(WORK_ID, row, "the sentence must not lead with (or contain) the full id")
        self.assertEqual(row.count("🆔"), 1)
        self.assertTrue(row.endswith(FOOTER), row)
        head = row[: row.index("🆔")]
        self.assertNotRegex(head, ULID_LIKE, "no base32 blob inside the sentence")

    def test_every_status_is_rendered_as_a_word_not_a_token(self):
        words = {"blocked": "stuck", "open": "in hand", "waiting": "waiting for someone",
                 "needs_input": "needs your answer", "done": "finished", "failed": "failed",
                 "cancelled": "stopped", "ready": "waiting for someone", "claimed": "being worked on"}
        statuses = list(vocab.WORK_STATUSES) + [s for s in vocab.STAGE_STATUSES
                                                if s not in vocab.WORK_STATUSES]
        self.assertEqual(set(statuses), set(words),
                         "a status was added to vocab.py that human_row does not render")
        for status in statuses:
            row = cli.human_row(_work(status=status))
            self.assertIn(words[status], row, status)
            self.assertNotIn(f"[{status}]", row, status)

    def test_priority_one_and_two_are_words_three_and_four_are_silent(self):
        self.assertIn("urgent", cli.human_row(_work(priority=1)))
        self.assertIn("high", cli.human_row(_work(priority=2)))
        for quiet in (0, 3, 4):
            row = cli.human_row(_work(priority=quiet))
            for leaked in ("urgent", "high", "P0", "P1", "P2", "P3", "P4"):
                self.assertNotIn(leaked, row, f"priority {quiet} leaked {leaked!r}")

    def test_a_question_says_it_needs_an_answer_an_incident_does_not(self):
        self.assertIn("needs your answer", cli.human_row(_work(task_class="question")))
        self.assertNotIn("needs your answer", cli.human_row(_work(task_class="incident")))

    def test_the_row_stays_within_the_phone_budget(self):
        for title in ("short", "Incident: " + "x" * 200, " ".join(["alpha"] * 60)):
            row = cli.human_row(_work(title=title))
            self.assertLessEqual(len(row), 120, row)

    def test_a_long_subject_is_clipped_at_a_word_boundary_not_mid_word(self):
        title = " ".join(["alpha", "bravo", "charlie", "delta", "echo"] * 20)
        row = cli.human_row(_work(title=title))
        head = row[: row.index(" — ")] if " — " in row else row.split("🆔")[0]
        self.assertTrue(head.rstrip("…").rstrip().endswith(("alpha", "bravo",
                                                            "charlie", "delta", "echo")),
                        f"the subject was cut mid-word: {head!r}")

    def test_the_blocked_reason_is_carried_in_words(self):
        self.assertIn("waiting on the approver",
                      cli.human_row(_work(status="blocked", blocked_reason="waiting on the approver")))


class TheDoctorIncidentComposer(KernelCase):
    """`holon doctor`'s code.dirty incident, as the Chair reads it."""

    # spells the MINIMAL pipeline out with doctor enabled (a duplicate [healing] table is invalid TOML)
    pipeline = ("[pipeline]\nresearch = \"never\"\nshape = \"never\"\nretro = \"never\"\n"
                "[healing]\ndoctor_every_min = 30\nbackup_every_h = 0\nlint_every_min = 0\n")

    def test_the_intent_names_no_host_path_and_no_git_command(self):
        msg = ("the heartbeat runs this working tree (/home/<operator>/holon) "
               "and it has 2 uncommitted changes — an untested, unlinted edit is live in production on "
               "the next tick. Commit it, or point the launcher at a release "
               "(`git status --porcelain` names them)")
        intent = self.k._doctor_incident_intent("code.dirty", [msg])
        self.assertNotIn("/home/", intent)
        self.assertNotIn("git ", intent)

    def test_the_intent_states_the_consequence_and_the_remedy(self):
        intent = self.k._doctor_incident_intent("code.dirty", [
            "the heartbeat runs this working tree and it has 2 uncommitted changes — an untested, "
            "unlinted edit is live in production on the next tick"])
        text = intent.lower()
        self.assertTrue("untested" in text or "live" in text, intent)
        self.assertTrue("fix" in text or "commit" in text, intent)
        self.assertIn("doctor", text)

    def test_the_kernel_opens_a_doctor_incident_with_clean_prose(self):
        from holon.integrity import doctor

        msg = ("the heartbeat runs this working tree (/home/<operator>/holon) "
               "and it has 2 uncommitted changes — an untested, unlinted edit is live in production on "
               "the next tick. Commit it, or point the launcher at a release "
               "(`git status --porcelain` names them)")
        real = doctor.run
        doctor.run = lambda k: [{"severity": "error", "check": "code.dirty", "message": msg}]
        try:
            self.k._doctor()
        finally:
            doctor.run = real
        row = self.k.wconn.execute(
            "SELECT intent, title FROM tasks WHERE title='Incident: doctor reports code.dirty'"
        ).fetchone()
        self.assertIsNotNone(row, "the doctor incident did not open at all")
        # the title is the dedupe key (`incident_key`), so it must not have moved
        self.assertEqual(row["title"], "Incident: doctor reports code.dirty")
        self.assertNotIn("/home/", row["intent"])
        self.assertNotIn("git ", row["intent"])


class TheHumanTaskDetail(KernelCase):
    """`holon task show` as the Chair reads it, and the machine contract beside it."""

    INCIDENT = dict(title="Incident: doctor reports code.dirty",
                    intent=("The heartbeat runs this instance's code from a checkout, and that working "
                            "tree has 2 uncommitted changes.\n\nFind which change it is and commit it "
                            "or point the launcher at a release."),
                    acceptance="the cause is fixed and the failing path works again",
                    priority=1, task_class="incident", source="kernel", requested_by="kernel")

    def _make(self, **kw):
        kw = {**self.INCIDENT, **kw}
        return self.k.work.add_work(kw.pop("title"), kw.pop("intent"), **kw)

    @staticmethod
    def _show_text(home_root, task_id, *extra):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli.main(["--home", str(home_root), "task", "show", *extra, str(task_id)])
        return buf.getvalue()

    @staticmethod
    def _show_json(home_root, task_id, *extra):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli.main(["--home", str(home_root), "--json", "task", "show", *extra, str(task_id)])
        return buf.getvalue()

    def test_the_default_output_is_the_human_one_not_the_old_row(self):
        t = self._make()
        text = self._show_text(self.home.root, t["id"])
        self.assertNotIn(cli._line(t), text, "the old row is still what the default prints")
        self.assertIn("🆔", text)
        for token in ("[done]", "[open]", "[ready]", "P1 "):
            self.assertNotIn(token, text)

    def test_the_json_payload_is_byte_identical_to_before(self):
        """The machine contract: `holon --json task show` is untouched by this change.

        Golden-compared against the payload the kernel printed before the edit, with this
        run's ULIDs, timestamps and audit hashes normalised (the audit chain's sequence number is per-instance). If the JSON
        branch ever gains or loses a field, this fails.
        """
        t = self._make()
        raw = self._show_json(self.home.root, t["id"])
        norm = re.sub(r"[0-9A-Z]{26}", "<ulid>", raw)
        norm = re.sub(r"\d{4}-\d{2}-\d{2}T[0-9:.]+Z?", "<ts>", norm)
        norm = re.sub(r"[0-9a-f]{64}", "<hash>", norm)
        norm = re.sub(r'"seq": \d+', '"seq": <seq>', norm)
        self.assertEqual(norm, GOLDEN_TASK_SHOW_JSON)

    def test_a_long_intent_is_truncated_on_a_paragraph_boundary_with_a_marker(self):
        # numbered words: a cut mid-token is then visible as a short token like `w12`
        long_para = " ".join(f"w{i:03d}" for i in range(400))
        long_intent = ("First paragraph is kept whole.\n\n" + long_para
                       + "\n\nThird paragraph that never fits.")
        t = self._make(intent=long_intent, acceptance="hello.txt exists")
        text = self._show_text(self.home.root, t["id"])
        self.assertIn("[trimmed", text)
        self.assertIn("First paragraph is kept whole.", text)
        self.assertNotIn("Third paragraph that never fits.", text)
        body = text[: text.index("[trimmed")].rstrip()
        kept = body.rstrip("… \n\t")
        last = kept.split()[-1]
        self.assertRegex(last, r"^w\d{3}\.?$", f"a word was cut mid-token: {last!r}")

    def test_the_detail_never_prints_a_bare_absolute_host_path(self):
        t = self.add_incident_with_host_path()
        text = self._show_text(self.home.root, t["id"])
        self.assertNotIn("/home/", text)
        self.assertIn("the instance's", text)

    def add_incident_with_host_path(self):
        return self._make(intent=(
            "the heartbeat runs this working tree (/home/<operator>/holon)\n\n"
            "An untested edit is live on the next tick."))

    def test_acceptance_is_a_checklist(self):
        t = self._make(acceptance="the cause is fixed; the failing path works again")
        text = self._show_text(self.home.root, t["id"])
        self.assertIn("[ ] the cause is fixed", text)
        self.assertIn("[ ] the failing path works again", text)

    def test_the_pipeline_renders_stage_and_plain_status_with_no_repeated_ulids(self):
        t = self._make()
        text = self._show_text(self.home.root, t["id"])
        self.assertIn("pipeline:", text)
        stage_line = next(ln for ln in text.splitlines() if ln.strip().startswith("plan"))
        self.assertIn("waiting for someone", stage_line)
        self.assertNotRegex(stage_line, ULID_LIKE)
        # no 26-char base32 blob anywhere in the detail
        self.assertEqual(len(ULID_LIKE.findall(text)), 0, text)
        # the id is present once, shortened, as the footer
        self.assertEqual(len(re.findall(r"🆔 tsk_[0-9A-Z]{4}…[0-9A-Z]{6}", text)), 1, text)

    def test_the_first_line_is_the_consequence_not_the_id(self):
        t = self._make()
        text = self._show_text(self.home.root, t["id"])
        first = next(ln for ln in text.splitlines() if ln.strip())
        self.assertNotIn(WORK_ID, first)
        self.assertNotIn("🆔", first)


# captured before the edit from `holon --json task show` on a scratch instance, normalised
GOLDEN_TASK_SHOW_JSON = """{
  "work": {
    "id": "tsk_<ulid>",
    "root_id": "tsk_<ulid>",
    "parent_id": null,
    "depth": 0,
    "stage": null,
    "dept_id": null,
    "assignee": null,
    "approver": null,
    "requested_by": "kernel",
    "source": "kernel",
    "title": "Incident: doctor reports code.dirty",
    "intent": "The heartbeat runs this instance's code from a checkout, and that working tree has 2 uncommitted changes.\\n\\nFind which change it is and commit it or point the launcher at a release.",
    "acceptance": "the cause is fixed and the failing path works again",
    "task_class": "incident",
    "project_ref": null,
    "workdir": null,
    "priority": 1,
    "risk": "normal",
    "status": "open",
    "outcome": null,
    "blocked_reason": null,
    "attempt": 1,
    "max_attempts": 2,
    "grade": null,
    "grade_floor": null,
    "grade_proposed": null,
    "grade_reasons": null,
    "decided_by": null,
    "decided_at": null,
    "decision_note": null,
    "recurring": 0,
    "due": null,
    "created_at": "<ts>",
    "updated_at": "<ts>",
    "lane": "full",
    "objective_id": null,
    "playbook": null,
    "playbook_version": null,
    "target_shard": null,
    "origin_shard": null,
    "origin_task_id": null,
    "delegation_status": null,
    "external_assignee_ref": null
  },
  "stages": [
    {
      "id": "tsk_<ulid>",
      "root_id": "tsk_<ulid>",
      "parent_id": "tsk_<ulid>",
      "depth": 1,
      "stage": "plan",
      "dept_id": null,
      "assignee": null,
      "approver": null,
      "requested_by": "kernel",
      "source": "kernel",
      "title": "plan: Incident: doctor reports code.dirty",
      "intent": "The heartbeat runs this instance's code from a checkout, and that working tree has 2 uncommitted changes.\\n\\nFind which change it is and commit it or point the launcher at a release.",
      "acceptance": "the cause is fixed and the failing path works again",
      "task_class": "incident",
      "project_ref": null,
      "workdir": null,
      "priority": 1,
      "risk": "normal",
      "status": "ready",
      "outcome": null,
      "blocked_reason": null,
      "attempt": 1,
      "max_attempts": 2,
      "grade": null,
      "grade_floor": null,
      "grade_proposed": null,
      "grade_reasons": null,
      "decided_by": null,
      "decided_at": null,
      "decision_note": null,
      "recurring": 0,
      "due": null,
      "created_at": "<ts>",
      "updated_at": "<ts>",
      "lane": "full",
      "objective_id": null,
      "playbook": null,
      "playbook_version": null,
      "target_shard": null,
      "origin_shard": null,
      "origin_task_id": null,
      "delegation_status": null,
      "external_assignee_ref": null,
      "output": null
    }
  ],
  "children": [],
  "needs": [],
  "messages": [],
  "events": [
    {
      "seq": <seq>,
      "ts": "<ts>",
      "entity": "task",
      "entity_id": "tsk_<ulid>",
      "from_status": null,
      "to_status": "open",
      "actor": "chair",
      "note": "work from kernel",
      "prev_hash": "<hash>",
      "hash": "<hash>",
      "trace_id": "tsk_<ulid>"
    }
  ]
}
"""


if __name__ == "__main__":
    unittest.main()
