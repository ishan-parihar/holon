"""A demotion must re-derive the approvers of the approvals already waiting on the demoted one.

THE SHAPE, AGAIN. `approver` is a snapshot written once, at mint, by `resolve_approver`. A peer
session fixed the GRANT side: `reroute_approvals` re-derives every ready approval from the authority
table, because granting the CEO G3 and the eight HODs G2 left 392 of 392 rows still naming the Chair.
That fix has exactly one caller, `holon hr reroute` -- and a DEMOTION does not call it.

Measured live 2026-11-24: `_earned_authority` writes the class-specific authority on an audit
`disagree`, and the two approvals already addressed to the demoted approver stay pointed at them:

    tsk_01M85Y89PF5CFFJQ8VRGCX3334  -> Ops Lead, improvement, grade 2, ceiling 1
    tsk_01M85YYNNZFXZ25S7HT45KH59B  -> Ava,     improvement, grade 3, ceiling 2

So an audit judge records "this approver failed a verification, drop them a grade", the grade drops,
and the very plan that would have needed their prior grade is still theirs to sign. They cannot sign
it -- `authority_of` returns 1 against grade 2 -- so the row waits forever on an approver who is no
longer entitled to approve it, and nothing reports it. The narrower is the sharper half of this:
a widening eventually gets picked up by the next mint, while a demotion leaves a live row whose only
possible resolution is a manual release or a manual re-route.

WHY IT IS NOT CAUGHT BY THE GRANT TEST. That test widens a head and asserts the queued plan moves.
Widening and narrowing are the same reader defect with opposite consequences, and only one side has
a caller -- which is the recurring shape in this file (a mechanism whose arm has no caller), now on
the authority side rather than the breaker side.
"""
from __future__ import annotations

import unittest

from holon.execution import service
from datetime import datetime, timedelta, timezone

from tests.helpers import KernelCase


def _later() -> str:
    """One minute in the future: strictly after the authority event the fixture just wrote."""
    return (datetime.now(timezone.utc) + timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")

JD = "Does host-layer work: plans and executes within the reach the department declares."


class ADemotionReRoutesTheApprovalsItDemoted(KernelCase):
    def _queued_at_g2(self, name: str, decider: str | None = None):
        """A G2 approval waited on `decider` (or, unset, on nobody -- the Chair signs G2)."""
        k = self.k
        planner = k.org.hire(name=name, title="Planner", dept="eng", job_description=JD,
                             roles=["planner"], driver="fake", reason="fixture")["id"]
        w = self.add(name.lower(), dept="eng", task_class="improvement")
        return k, self.plan(w, planner=planner), planner

    def _g3_plan_on_a_demoted_head(self):
        """A grade-3 approval whose approver the audit path then demotes below grade 3.

        The live shape: `hr reroute` re-derived the row to the head after the grant. The audit judge
        demotes the head one grade, and the row still names them -- with a ceiling of G2 under a
        grade of G3, so the row is a signature its own approver may no longer give.
        """
        k = self.k
        planner = k.org.hire(name="Planner One", title="Planner", dept="eng", job_description=JD,
                             roles=["planner"], driver="fake", reason="fixture")["id"]
        w = self.add("planner one", dept="eng", task_class="improvement")
        a = self.plan(w, planner=planner)
        with k.wconn:
            k.wconn.execute("UPDATE tasks SET grade=3 WHERE id=?", (a["id"],))
            k.wconn.commit()
        k.set_authority(f"emp:{self.hod}", "*", 3, "four tiers", "chair", force=True)
        k.reroute_approvals(actor="chair")
        self.assertEqual(k.work.get(a["id"])["approver"], f"emp:{self.hod}")
        self.assertEqual(k.work.get(a["id"])["grade"], 3)
        return k, a

    def test_a_demoted_approver_loses_the_plan_already_waiting_on_them(self):
        """The defect: a demotion must re-derive the approvals it demoted."""
        k, a = self._g3_plan_on_a_demoted_head()

        with k.wconn:
            k.wconn.execute("INSERT OR REPLACE INTO audit_samples (task_id, approver, sampled_at) "
                            "VALUES (?,?,?)", (a["id"], f"emp:{self.hod}", "2026-11-24T00:00:00Z"))
            k.wconn.commit()
        out = k.judge_sample(a["id"], "disagree", "the sign-off missed a real defect")
        self.assertEqual(out["authority_change"]["from"], 3, "the head is demoted")
        self.assertEqual(out["authority_change"]["to"], 2)

        after = k.work.get(a["id"])
        ceiling = k.org.authority_of(after["approver"], "improvement")
        self.assertGreaterEqual(ceiling, after["grade"],
                                f"the grade-{after['grade']} approval still names {after['approver']}, "
                                f"whose improvement ceiling is G{ceiling}: an approver below the grade "
                                f"cannot give the signature it is waiting for")

    def test_a_demotion_re_routes_to_whoever_can_now_sign(self):
        """The row lands on an approver who can actually sign it, and says so on its own trail."""
        k, a = self._g3_plan_on_a_demoted_head()
        with k.wconn:
            k.wconn.execute("INSERT OR REPLACE INTO audit_samples (task_id, approver, sampled_at) "
                            "VALUES (?,?,?)", (a["id"], f"emp:{self.hod}", "2026-11-24T00:00:00Z"))
            k.wconn.commit()
        k.judge_sample(a["id"], "disagree", "missed a defect")

        after = k.work.get(a["id"])
        self.assertNotEqual(after["approver"], f"emp:{self.hod}",
                            "the demoted approver must not keep the row")
        self.assertEqual(after["approver"], "chair",
                         "at grade 3 with no employee left at that ceiling, the Chair is right")
        ev = k.wconn.execute(
            "SELECT actor FROM events WHERE entity='task' AND entity_id=? "
            "AND note LIKE 're-routed after%' ORDER BY seq DESC LIMIT 1", (a["id"],)).fetchone()
        self.assertIsNotNone(ev, "a moved approval says so on its own trail")

    def test_the_command_says_which_approvals_moved(self):
        """The operator's surface must name the re-routed rows, not just the grade change.

        A demotion of one approver can re-address every plan they were holding. Reporting only
        `authority G3 -> G2` reads as one number moving, and the operator has no way to see that a
        hundred approvals changed hands.
        """
        from holon import cli
        k, a = self._g3_plan_on_a_demoted_head()
        with k.wconn:
            k.wconn.execute("INSERT OR REPLACE INTO audit_samples (task_id, approver, sampled_at) "
                            "VALUES (?,?,?)", (a["id"], f"emp:{self.hod}", "2026-11-24T00:00:00Z"))
            k.wconn.commit()

        class Args:
            ref, verdict, note, json, home, token, mode, as_ = a["id"], "disagree", "missed it", False, None, None, None, None
        import contextlib, io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                cli.cmd_audit_judge(Args(), k)
            except SystemExit:
                pass
        out = buf.getvalue()
        self.assertIn("re-routed", out,
                      f"the command must say approvals moved: {out!r}")
        self.assertIn(a["id"], out, "and name which ones")

    def test_a_grant_alone_re_derives_and_the_sweep_then_finds_nothing(self):
        """The boundary moved: every writer re-derives, so the explicit sweep is for a table that
        changed some other way -- not the thing that makes a grant take effect.

        This test used to pin the opposite ("a grant alone leaves the snapshot frozen"). That was
        the defect, so the assertion is inverted with the fix rather than deleted.
        """
        k = self.k
        planner = k.org.hire(name="Planner Two", title="Planner", dept="eng", job_description=JD,
                             roles=["planner"], driver="fake", reason="fixture")["id"]
        w = self.add("planner two", dept="eng", task_class="improvement")
        a = self.plan(w, planner=planner)
        k.set_authority(f"emp:{self.hod}", "*", 1, "four tiers", "chair", force=True)
        self.assertEqual(k.work.get(a["id"])["approver"], "chair")
        k.set_authority(f"emp:{self.hod}", "*", 3, "four tiers", "chair", force=True)
        self.assertEqual(k.work.get(a["id"])["approver"], f"emp:{self.hod}",
                         "a grant re-derives the rows it makes signable")
        self.assertEqual(k.reroute_approvals(actor="chair"), [],
                         "and the explicit sweep finds nothing left to move")


class AGrantMustMoveTheRowsItUnfreezes(KernelCase):
    """The other half of the frozen-snapshot rule, and the half that had no caller.

    `approver` is written once, at mint. Three paths change the authority table and only ONE
    re-derived the rows that snapshot froze: `_earned_authority` (a demotion, `b5b2cdd`). The
    Chair's direct grant (`set_authority`) and an approved widening proposal
    (`appliers["authority"]`) both wrote the table and stopped -- so a grant changed what people
    may sign, left every queued approval pointing at the old approver, and said nothing.

    MEASURED LIVE 2026-11-24: that is how 392 of 392 rows stayed on the Chair after the CEO
    reached G3 and eight HODs reached G2. The blast radius today is 0 rows, so this is preventive;
    18 authority events landed in the last 24h, so the path is live.

    The rival case, at full strength: the peer's design keeps `holon hr reroute` as an EXPLICIT
    command, so a grant is one act and a re-derivation is another, and the operator stays in
    control of a sweep that touches 350 rows. That argument holds for the full sweep -- which is
    why the command stays. It does not hold for the rows the grant itself just invalidated: those
    are not a sweep, they are the direct consequence of the act, and the demotion side already
    treats them that way.
    """

    def _g3_plan_on_a_head(self):
        """A grade-3 approval addressed to the head, with nobody else able to sign it."""
        k = self.k
        planner = k.org.hire(name="Planner One", title="Planner", dept="eng", job_description=JD,
                             roles=["planner"], driver="fake", reason="fixture")["id"]
        w = self.add("planner one", dept="eng", task_class="improvement")
        a = self.plan(w, planner=planner)
        with k.wconn:
            k.wconn.execute("UPDATE tasks SET grade=3 WHERE id=?", (a["id"],))
            k.wconn.commit()
        # at G3 nobody can sign, so the Chair is right at mint
        self.assertEqual(k.work.get(a["id"])["approver"], "chair")
        return k, a

    def test_a_grant_moves_the_approval_it_unfreezes_without_the_explicit_reroute(self):
        k, a = self._g3_plan_on_a_head()
        k.set_authority(f"emp:{self.hod}", "*", 3, "four tiers", "chair", force=True)
        self.assertEqual(k.work.get(a["id"])["approver"], f"emp:{self.hod}",
                         "the grant must re-derive the row it just made signable -- nobody should "
                         "have to know `hr reroute` exists")

    def test_the_moved_row_says_why_on_its_own_trail(self):
        k, a = self._g3_plan_on_a_head()
        k.set_authority(f"emp:{self.hod}", "*", 3, "four tiers", "chair", force=True)
        ev = k.wconn.execute(
            "SELECT actor, note FROM events WHERE entity='task' AND entity_id=? "
            "AND note LIKE 're-routed%' ORDER BY seq DESC LIMIT 1", (a["id"],)).fetchone()
        self.assertIsNotNone(ev, "a moved approval says so on its own trail")
        self.assertIn("G3", ev["note"], "and names the grade that moved it")

    def test_a_claimed_approval_is_left_alone_by_a_grant_too(self):
        """A live claim points at an agent; moving the approver under it would strand the claim."""
        k, a = self._g3_plan_on_a_head()
        k.set_authority(f"emp:{self.hod}", "*", 3, "four tiers", "chair", force=True)
        k.wconn.execute("UPDATE tasks SET status='claimed' WHERE id=?", (a["id"],))
        k.wconn.commit()
        before = k.work.get(a["id"])["approver"]
        k.set_authority(f"emp:{self.hod}", "*", 2, "narrowed again", "chair", force=True)
        self.assertEqual(k.work.get(a["id"])["approver"], before,
                         "a claimed approval is not re-routed")

    def test_the_explicit_sweep_still_works(self):
        """The peer's command keeps its job: a deliberate full re-derivation."""
        k, a = self._g3_plan_on_a_head()
        k.set_authority(f"emp:{self.hod}", "*", 3, "four tiers", "chair", force=True)
        moved = k.reroute_approvals(actor="chair")
        self.assertEqual(moved, [], "the grant already moved it, so the sweep finds nothing")



class AnUncorroboratedFailureDoesNotMoveAuthority(KernelCase):
    """The demotion half, at the rule itself — it had no direct guard at all.

    MEASURED LIVE 2026-11-26 by a red-team scan of the live estate: four HODs carry a demotion
    written with the reason string `demoted: 1 failed verification(s), 0 audit disagreement(s)`.
    A SINGLE failed verification, with the audit the reason quotes sitting at zero, dropped a
    head's per-class ceiling below their wildcard. Those four departments (tools, platform-ops,
    ops, opportunity-recon) produce almost entirely `improvement` work, so every approval left
    the department and landed on one person: the CEO held **225 of 372** ready approvals (61%).

    The rule's own reason string is the measurement: it names the corroboration and counts zero.
    So the rule reads both counts and asks whether there is a second one — a second failure, or an
    audit disagreement, which is an independent observer saying the same thing.

    What this preserves: a head who fails twice, or fails once and is contradicted by an audit,
    is still demoted at once. What it removes: a single uncorroborated verification.

    The record the rule reads is `approver_track_record` — the outcomes of the plans THIS
    approver APPROVED — so the fixture signs off a plan and then verifies its execute output, the
    real path, and not a stub of the query.
    """

    def _signed_off_plan(self, verified: int | None = None, grade: int = 2) -> None:
        """`_later` is strictly after this call's authority grant, because the record's window is
        `decided_at > since` and `since` is the grant's own timestamp -- an equal one is excluded."""
        self.k.set_authority(f"emp:{self.hod}", "*", grade, "fixture", "chair", force=True)
        """A plan the head approved, whose execute output landed in the given verification state."""
        k = self.k
        # THE BOUNDARY IS SET BEFORE THE RECORD, OR THE RECORD IS INVISIBLE. The rule reads the
        # approver's outcomes SINCE their authority last changed, so a fixture that grants
        # authority after writing the record has placed every row behind its own window and
        # gets an empty record back -- which reads as "nothing happened" and makes every guard
        # pass for the wrong reason.
        planner = k.org.hire(name="Pl", title="Planner", dept="eng", job_description=JD,
                             roles=["planner"], driver="fake", reason="fixture")["id"]
        w = k.work.add_work("chore", "demotion fixture", dept="eng")
        plan = k.work._add_stage(w, "plan", [])
        appr = k.work._add_stage(w, "approve", [plan["id"]])
        exe = k.work._add_stage(w, "execute", [plan["id"]])
        with k.wconn:
            k.wconn.execute("UPDATE tasks SET decided_by=?, outcome='approve', decided_at=?, "
                            "grade=? WHERE id=?",
                            (f"emp:{self.hod}", _later(), grade, appr["id"]))
            if verified is not None:
                k.wconn.execute(
                    # the insert carries every NOT NULL column the real writer sets: a stub with
                    # half the columns is a fixture that fails for the wrong reason.
                    "INSERT INTO outputs (id, task_id, kind, body, summary, documentation, "
                    "created_at, verified) VALUES (?,?, 'execute', ?,?,?,?,?)",
                    (f"out_{exe['id']}", exe["id"], "{}", "s", "d", _later(), verified))

    def _rule(self, current: int = 2):
        """The rule under test, on the record the fixture wrote. The authority grant already
        happened inside the fixture, so the boundary sits before the rows."""
        return self.k.org.earned_authority_change(f"emp:{self.hod}", None, 10, 2)

    def test_one_failed_verification_alone_demotes_no_one(self):
        self._signed_off_plan(verified=0)
        self.assertIsNone(self._rule(),
                          "a single failed verification, with no audit to corroborate it, "
                          "must not move a head's authority")

    def test_a_second_failure_is_corroboration(self):
        self._signed_off_plan(verified=0)
        self._signed_off_plan(verified=0)
        change = self._rule()
        self.assertIsNotNone(change, "two failures is a pattern, not an event")
        self.assertEqual(change["to"], 1, "and it demotes, as the rule always could")

    def test_an_audit_disagreement_is_corroboration(self):
        self._signed_off_plan(verified=0)
        k = self.k
        w = k.work.add_work("chore", "audit row", dept="eng")
        appr = k.work._add_stage(w, "approve", [k.work._add_stage(w, "plan", [])["id"]])
        with k.wconn:
            k.wconn.execute("INSERT INTO audit_samples (task_id, approver, sampled_at, verdict, "
                            "judged_at) VALUES (?,?,?,?,?)",
                            (appr["id"], f"emp:{self.hod}", _later(), "disagree", _later()))
        change = self._rule()
        self.assertIsNotNone(change,
                             "one failure plus one audit disagreement is a second observer "
                             "saying the same thing")
        self.assertEqual(change["to"], 1, "and demotes")

    def test_a_clean_record_promotes_as_before(self):
        """The control: the gate must not make the earned loop inert."""
        for _ in range(11):
            self._signed_off_plan(verified=1, grade=1)
        change = self._rule()
        self.assertIsNotNone(change, "a clean record still promotes — the gate is on demotions only")
        self.assertEqual(change["to"], 2, "and it promotes past the demotion floor")


if __name__ == "__main__":
    unittest.main()
