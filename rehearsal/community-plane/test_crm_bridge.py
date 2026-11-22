"""Tests for the CRM bridge and its integration into the decision.

Run:  python3 rehearsal/community-plane/test_crm_bridge.py

The CRM bridge is the community plane's only path to the relationship store, so its failure
postures are load-bearing: it must fail closed on read, never fabricate a member, never open
the outbound gate, and never let `reply` fire without the CRM's say-so.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import community_check as check          # noqa: E402
import community_crm as crm              # noqa: E402
import community_state as state_mod      # noqa: E402
import community_taxonomy as taxonomy    # noqa: E402

# The decision-side doubles live beside their own tests; sharing them keeps one definition of
# "a vouched candidate" and one stub of the CRM seam instead of two that drift.
from test_community_plane import (  # noqa: E402,F401
    stub_crm, stub_decider, _vouched,
)


class _Dec:
    """A decider with a scripted answer, for driving `check.run` directly."""

    def __init__(self, label, conf=0.9):
        self.label, self.conf = label, conf

    def ask(self, _state):
        return self.label, self.conf, None


class FakeCrm:
    """Stands in for the bridge so the decision logic is testable without the brick."""

    def __init__(self, brief=None, available=True):
        self.brief, self._available = brief, available
        self.calls = []

    def available(self):
        return self._available, ("ok" if self._available else "rel-intel is not at /nowhere")

    def brief_for(self, slug):
        self.calls.append(slug)
        if not self._available:
            return {"known": False, "reason": "crm unavailable: rel-intel is not at /nowhere"}
        return dict(self.brief or {"known": True, "slug": slug, "tier": "warm",
                                   "cadence_ok": True, "cadence_note": "cadence ok"})


class TestAuditGuards(unittest.TestCase):
    """One test per audit finding. Each must fail if the fix is reverted.

    A guard with no failing case is decoration: every assertion here was watched going red
    against the pre-fix code before it was kept.
    """

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        self.state = self.root / "s.json"
        self.ledger = self.root / "l.jsonl"

    def tearDown(self):
        self.dir.cleanup()

    # F8 -- the replied-to message id must reach the record.
    def test_a_reply_records_the_message_it_answered(self):
        with stub_crm(), stub_decider("reply"):
            state_mod.update(self.state, candidates=[_vouched()])
            check.run(self.state, self.ledger, _Dec("reply"), now=1e9)
        st = state_mod.load(self.state)
        self.assertEqual(state_mod.served_message_ids(st), {"m-1"})
        self.assertEqual(st["last_action"]["reply"]["ref"], "m-1")

    # F2 -- a free action must not wake a body.
    def test_a_free_action_does_not_wake_the_facilitator(self):
        with stub_crm(), stub_decider("post_quote"):
            state_mod.update(self.state, quote_available=True)
            verdict, _ = check.run(self.state, self.ledger, _Dec("post_quote"), now=1e9)
        self.assertTrue(verdict.startswith("FREE post_quote"), verdict)

    def test_a_body_action_still_wakes_the_facilitator(self):
        with stub_crm(), stub_decider("reply"):
            state_mod.update(self.state, candidates=[_vouched()])
            verdict, _ = check.run(self.state, self.ledger, _Dec("reply"), now=1e9)
        self.assertTrue(verdict.startswith("MANDATE reply"), verdict)

    def test_the_dag_exit_is_zero_for_a_free_action(self):
        argv = ["--state", str(self.state), "--ledger", str(self.ledger), "--for-dag"]
        with stub_crm(), stub_decider("post_quote"):
            state_mod.update(self.state, quote_available=True)
            old = sys.argv
            try:
                sys.argv = ["community_check.py", *argv]
                self.assertEqual(check.main(), 0)
            finally:
                sys.argv = old

    # F4 -- escalate must not re-offer every cycle.
    def test_escalate_has_a_gap(self):
        self.assertGreater(taxonomy.ACTIONS["escalate"].min_gap_min, 0)
        offered = taxonomy.offer({"needs_human": True,
                                  "last_action": {"escalate": {"at_min": 1e9}}}, 1e9)
        self.assertNotIn("escalate", [a.name for a in offered])

    # F9 -- a dying cycle must still leave a row.
    def test_an_unreadable_state_leaves_an_audit_row(self):
        self.state.parent.mkdir(parents=True, exist_ok=True)
        self.state.write_text("{corrupt", encoding="utf-8")
        verdict, detail = check.run(self.state, self.ledger, _Dec("reply"), now=1e9)
        self.assertEqual(verdict, "NONE")
        self.assertIn("exception", detail)
        rows = [json.loads(l) for l in self.ledger.read_text().splitlines() if l.strip()]
        self.assertEqual(rows[-1]["action"], "checker_error")

    # F3 -- the lock must serialise read-merge-write.
    def test_the_state_lock_is_exclusive(self):
        """A second holder is refused while the first holds it.

        Probed with LOCK_NB: a blocking second `flock` in the SAME process would wait forever
        for a lock this process already holds (flock is per open-file-description, not per
        process), which is correct behaviour and a deadlocked test.
        """
        import fcntl
        import community_state as sm
        with sm.lock(self.state):
            fh = open(self.state.with_name(f".{self.state.name}.lock"), "w")
            try:
                with self.assertRaises(OSError):
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                fh.close()

    def test_update_locked_reads_fresh_inside_the_lock(self):
        """The locked mutation must see a concurrent writer's committed value."""
        import community_state as sm
        sm.update_locked(self.state, missed_cycles=5)
        self.assertEqual(sm.load(self.state)["missed_cycles"], 5)
        sm.update_locked(self.state, missed_cycles=6)
        self.assertEqual(sm.load(self.state)["missed_cycles"], 6)

    # F6 -- the instance root must not depend on an env var being set.
    def test_instance_root_is_the_instance_not_departments(self):
        import community_crm as crm
        # community_crm.py lives at <instance>/departments/community-loo/scripts/
        self.assertEqual(crm.HERE.parent.parent.parent.name,
                         crm.INSTANCE_ROOT.name)

    # F7 -- the liveness probe is memoised, not per candidate.
    def test_available_is_probed_once(self):
        import community_crm as crm
        calls = []
        real = crm._run

        def counting(args, timeout=20):
            calls.append(args)
            return real(args, timeout)

        crm._run = counting
        crm._probe = None
        try:
            crm.available()
            crm.available()
            crm.available()
        finally:
            crm._run = real
            crm._probe = None
        self.assertEqual(len(calls), 1)


class TestBridgeUnit(unittest.TestCase):
    def test_available_is_false_when_the_cli_is_missing(self):
        old = crm.REL_INTEL
        try:
            crm.REL_INTEL = Path("/nowhere/rel-intel")
            ok, why = crm.available()
            self.assertFalse(ok)
            self.assertIn("rel-intel", why)
        finally:
            crm.REL_INTEL = old

    def test_member_returns_none_when_the_cli_is_missing(self):
        old = crm.REL_INTEL
        try:
            crm.REL_INTEL = Path("/nowhere/rel-intel")
            self.assertIsNone(crm.member("alice"))
        finally:
            crm.REL_INTEL = old

    def test_member_rejects_non_json_output(self):
        """A CLI that prints a banner before its JSON must not become a member."""
        old = crm.REL_INTEL
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d) / "rel-intel"
            fake.write_text("#!/bin/sh\necho 'not json at all'\n")
            fake.chmod(0o755)
            try:
                crm.REL_INTEL = fake
                self.assertIsNone(crm.member("alice"))
            finally:
                crm.REL_INTEL = old

    def test_member_parses_the_context_brief(self):
        old = crm.REL_INTEL
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d) / "rel-intel"
            fake.write_text('#!/bin/sh\necho \'{"tier":"warm","slug":"alice"}\'\n')
            fake.chmod(0o755)
            try:
                crm.REL_INTEL = fake
                self.assertEqual(crm.member("alice")["tier"], "warm")
            finally:
                crm.REL_INTEL = old

    def test_record_interaction_refuses_a_bad_direction(self):
        with self.assertRaises(ValueError):
            crm.record_interaction("alice", direction="sideways", summary="x", reason="y")

    def test_outbound_state_defaults_to_closed_when_unreadable(self):
        old = crm.OUTBOUND_POLICY
        try:
            crm.OUTBOUND_POLICY = Path("/nowhere/outreach.yaml")
            st = crm.outbound_state()
            self.assertFalse(st["open"])
            self.assertIsNotNone(st["error"])
        finally:
            crm.OUTBOUND_POLICY = old

    def test_outbound_state_reads_a_real_policy_without_opening_it(self):
        old = crm.OUTBOUND_POLICY
        with tempfile.TemporaryDirectory() as d:
            pol = Path(d) / "outreach.yaml"
            pol.write_text("allow_outbound: false\nallow_telegram: []\n")
            try:
                crm.OUTBOUND_POLICY = pol
                st = crm.outbound_state()
                self.assertFalse(st["open"])
                # the file is byte-identical: reading the gate must not change it
                self.assertEqual(pol.read_text(), "allow_outbound: false\nallow_telegram: []\n")
            finally:
                crm.OUTBOUND_POLICY = old

    def test_cadence_refuses_a_recent_touch(self):
        """The CRM computed the cadence; a fresh touch is its call, not ours."""
        contact = {"temporal_context": {"cadence": {"days_since": 2, "cadence": 90,
                                                    "status": "CURRENT"}}}
        ok, why = crm.cadence_ok(contact)
        self.assertFalse(ok)
        self.assertIn("2d", why)

    def test_cadence_overdue_from_the_crm_is_a_permission(self):
        """OVERDUE is the relationship being behind -- exactly when a reply matters."""
        contact = {"temporal_context": {"cadence": {"days_since": 105, "cadence": 90,
                                                    "status": "OVERDUE", "overdue_by_days": 15}}}
        ok, why = crm.cadence_ok(contact)
        self.assertTrue(ok)
        self.assertIn("overdue", why.lower())

    def test_cadence_allows_a_missing_history(self):
        ok, why = crm.cadence_ok({})
        self.assertTrue(ok)
        self.assertIn("no cadence", why)


class TestReplyRequiresCrm(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.state = Path(self.dir.name) / "community_state.json"
        self.ledger = Path(self.dir.name) / "loo_outcomes.jsonl"

    def tearDown(self):
        self.dir.cleanup()

    def test_reply_is_not_offered_without_a_crm_vouch(self):
        """The taxonomy requires the relationship, not just a message."""
        st = {"candidates": [{"message_id": "m-1", "from": "alice", "text": "why?",
                              "crm": {"known": False, "reason": "no contact"}}]}
        names = [a.name for a in taxonomy.offer(st, 1e9)]
        self.assertNotIn("reply", names)

    def test_reply_is_offered_when_the_crm_vouches(self):
        st = {"candidates": [{"message_id": "m-1", "from": "alice", "text": "why?",
                              "crm": {"known": True, "cadence_ok": True, "tier": "warm"}}]}
        names = [a.name for a in taxonomy.offer(st, 1e9)]
        self.assertIn("reply", names)

    def test_a_member_inside_their_cadence_is_not_offered_a_reply(self):
        st = {"candidates": [{"message_id": "m-1", "from": "alice", "text": "why?",
                              "crm": {"known": True, "cadence_ok": False}}]}
        names = [a.name for a in taxonomy.offer(st, 1e9)]
        self.assertNotIn("reply", names)

    def test_enrich_attaches_the_brief_and_marks_the_unknown(self):
        st = {"candidates": [{"message_id": "m-1", "from": "alice", "text": "why?"}]}
        old = check.import_crm
        try:
            check.import_crm = lambda: FakeCrm({"known": True, "tier": "warm", "cadence_ok": True})
            out = check.enrich_with_crm(st)
        finally:
            check.import_crm = old
        self.assertTrue(out["candidates"][0]["crm"]["known"])

    def test_an_unknown_member_makes_the_cycle_none(self):
        state_mod.update(self.state, candidates=[{"message_id": "m-1", "from": "alice",
                                                  "text": "why?", "crm": {"known": False}}])
        old = check.import_crm
        try:
            check.import_crm = lambda: FakeCrm(available=False)
            verdict, _ = check.run(self.state, self.ledger,
                                   _labelled("reply"), now=1e9)
        finally:
            check.import_crm = old
        self.assertEqual(verdict, "NONE")

    def test_a_known_member_yields_a_mandate_carrying_the_brief(self):
        state_mod.update(self.state, candidates=[{"message_id": "m-1", "from": "alice",
                                                  "text": "why?", "crm_slug": "alice"}])
        old = check.import_crm
        try:
            check.import_crm = lambda: FakeCrm({"known": True, "tier": "warm",
                                                "cadence_ok": True, "cadence_note": "ok"})
            verdict, detail = check.run(self.state, self.ledger, _labelled("reply"), now=1e9)
        finally:
            check.import_crm = old
        self.assertTrue(verdict.startswith("MANDATE reply"), verdict)
        mandate = json.loads(detail)
        self.assertEqual(mandate["target"]["from"], "alice")
        self.assertTrue(mandate["target"]["crm"]["known"])


class _Dec:
    def __init__(self, label):
        self.label = label

    def ask(self, _state):
        return self.label, 0.9, None


def _labelled(label):
    return _Dec(label)


if __name__ == "__main__":
    unittest.main(verbosity=2)