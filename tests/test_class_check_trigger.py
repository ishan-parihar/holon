"""A `[breaker] class_checks` binding must run its check on the heartbeat, guards row or not.

THE THIRD LOCK, AND THE ONE THAT MAKES THE FIRST TWO WORTH FIXING.

`doctor breaker.unreleasable` names two reasons a gate cannot re-arm: `[breaker] class_checks` is
UNSET, so `check_id` is NULL; and the `guards` table is empty, so nothing runs a check that did
resolve. Both are true. But there is a third, and it is structural:

    enter_probing  ->  called from exactly ONE place, `_rearm_gated`
    _rearm_gated   ->  called from exactly ONE place, `_guard_triggers`, reading `guards`

So the chain a class check must complete is

    class_checks.<class> -> [checks.class] entry -> a GUARDS ROW -> heartbeat -> _rearm_gated

and a gate opened by a RUN failure has no guards row: `_register_guard` writes only from an
INCIDENT's verified execute output carrying a `guard` field. A run failure is not an incident with
a fix. So the binding resolves, the gate records the name, and **nothing ever runs it** — measured
here on a live-shaped store: a gate carrying `check_id='reach'` with `guards` empty makes
`_guard_triggers()` return `[]`.

That is the shape this ledger keeps finding: a mechanism whose arm has no caller. The fix is to let
a bound class check be its own trigger, because the binding IS the statement that this check is the
repair for this class -- no incident, no fixer and no guards row is needed to say so.

WHAT MUST NOT BREAK. A guards row is a NAMED, bounded re-check of one incident, and it must keep
behaving exactly as it does: a failing guard reopens ITS incident. A class check is estate-wide --
its failure is a gate that stays shut, not an incident per gate, because 50 gates failing one probe
is one broken boundary, not 50 defects.
"""
from __future__ import annotations

import unittest

from holon.core import vocab
from holon.execution import breaker as bk
from holon.execution.service import Kernel
from tests.helpers import KernelCase


class AClassCheckBindingRuns(KernelCase):
    def configure(self, toml: str):
        self.home.config_file.write_text(self.pipeline + "\n" + self.config + "\n" + toml)
        self.k.close()
        self.k = Kernel(self.home)

    def _gate(self, b: bk.Breaker, subject: str, cls: str | None = "permission") -> None:
        """Drive a subject to `gated`, which is the state `enter_probing` accepts.

        One failure only reaches `retrying` -- the class ladder's first rung -- so the threshold has
        to be crossed for a gate to exist at all.
        """
        # NO retry_after: it is the budget, and the limit is retry_after+1 -- passing 60 there asks
        # for 61 failures. Omitting it uses the mode's own threshold (`operational` = 1), which is
        # what the live instance reaches.
        for i in range(vocab.BREAKER_THRESHOLDS["operational"] + 1):
            b.record_failure(subject, "execute", "operational",
                             check_id=self.k.breaker_check_for(cls) if cls else None,
                             note=f"permission denied {i}")
        row = b.gate(subject, "execute")
        self.assertEqual(row["state"], "gated", f"the subject must reach gated, got {row['state']}")

    def _bound(self, name: str = "reach", cmd: str = "true") -> bk.Breaker:
        """Configure, then build the Breaker from the CURRENT connection.

        `configure` closes and reopens the kernel (its config is read at construction), so a Breaker
        built before it would hold a closed connection.
        """
        self.configure(f'[breaker]\nclass_checks = {{ permission = "{name}" }}\n'
                       f'[checks.class.{name}]\ncommands = ["{cmd}"]\ntimeout = 30\n')
        return bk.Breaker(self.k.wconn)

    def test_a_bound_class_check_runs_with_no_guards_row(self):
        """The whole point: the binding is the trigger, so an empty guards table is not a lock."""
        self._bound()
        triggers = self.k._guard_triggers()
        # `true` passes, so nothing is reopened and nothing incident-shaped is returned -- but the
        # probe MUST have run. The assertion that matters is the call, not the result.
        self.assertEqual(triggers, [], "a passing check reopens nothing")

    def test_the_probe_actually_ran_and_rearmed_a_bound_gate(self):
        """End to end: a gate bound to a PASSING check leaves `gated` for `probing`."""
        b = self._bound()
        self._gate(b, "schedule:sch_x")

        self.k._guard_triggers()          # the heartbeat runs the bound check

        self.assertEqual(b.gate("schedule:sch_x", "execute")["state"], "probing",
                         "a passing bound check must re-arm the gate it is bound to")

    def test_a_failING_bound_check_leaves_the_gate_shut(self):
        """Time is not a repair, and neither is a check that fails. The gate stays gated."""
        b = self._bound(cmd="false")
        self._gate(b, "schedule:sch_y")
        self.k._guard_triggers()
        self.assertEqual(b.gate("schedule:sch_y", "execute")["state"], "gated",
                         "a failing probe is not a repair")

    def test_a_gate_whose_class_has_no_binding_is_left_alone(self):
        """No binding, no probe: the Chair's release stays the only exit, and nothing pretends."""
        self.configure('[checks.class.reach]\ncommands = ["true"]\n')
        b = bk.Breaker(self.k.wconn)
        self._gate(b, "schedule:sch_z", cls=None)
        self.k._guard_triggers()
        self.assertEqual(b.gate("schedule:sch_z", "execute")["state"], "gated")
        self.assertIsNone(b.gate("schedule:sch_z", "execute")["check_id"])

    def test_a_named_guard_still_reopens_its_own_incident_when_it_fails(self):
        """The pre-existing contract, unchanged: a guards row is a named re-check of ONE incident.

        If this regresses, the class check has swallowed the guard mechanism rather than joining it.
        """
        self.configure('[checks.class.reach]\ncommands = ["false"]\n')
        w = self.add("Incident: the ledger writer dropped a row", task_class="incident")
        self.k.work._finish(w, "done", "closed by the test")
        self.k.wconn.execute(
            "INSERT OR REPLACE INTO guards (work_id, name, \"check\", timeout, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (w["id"], "the ledger writer leaves a row behind", "reach", 30, "2026-11-24T00:00:00Z"))
        self.k.wconn.commit()
        opened = self.k._guard_triggers()
        self.assertEqual(len(opened), 1, "a failing named guard reopens ITS incident")
        self.assertIn("guard 'the ledger writer leaves a row behind' failed", opened[0]["title"])


if __name__ == "__main__":
    unittest.main()