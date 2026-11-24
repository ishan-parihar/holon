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
from tests.helpers import KernelCase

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

    def test_a_widening_needs_the_explicit_reroute(self):
        """Pin the seam: `set_authority` writes the table and re-derives nothing."""
        k = self.k
        planner = k.org.hire(name="Planner Two", title="Planner", dept="eng", job_description=JD,
                             roles=["planner"], driver="fake", reason="fixture")["id"]
        w = self.add("planner two", dept="eng", task_class="improvement")
        a = self.plan(w, planner=planner)
        k.set_authority(f"emp:{self.hod}", "*", 1, "four tiers", "chair", force=True)
        self.assertEqual(k.work.get(a["id"])["approver"], "chair")
        k.set_authority(f"emp:{self.hod}", "*", 3, "four tiers", "chair", force=True)
        self.assertEqual(k.work.get(a["id"])["approver"], "chair",
                         "a grant alone leaves the snapshot frozen -- the explicit reroute is the "
                         "only re-derivation, which is why the demotion path must call it too")
        moved = k.reroute_approvals(actor="chair")
        self.assertEqual(len(moved), 1, "and the explicit reroute does re-derive it")
        self.assertEqual(k.work.get(a["id"])["approver"], f"emp:{self.hod}")


if __name__ == "__main__":
    unittest.main()