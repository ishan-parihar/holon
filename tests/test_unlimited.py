"""Disarming the ceilings: one switch, all of them, nothing deleted.

Guards for the 2026-11-21 automation re-architecture
(`docs/design/2026-11-21-automation-rearchitecture.md` §3.6).

THE CHAIR'S RULING (R3): "no run ceiling and no active budget enforcement. The infrastructure for it
can remain, but everything must be limitless, and autonomous."

So the requirement is precise and easy to get wrong in two opposite directions:

  * leaving the ceilings armed but undocumented is disobedience;
  * DELETING them is also wrong -- R3 says the infrastructure remains.

What is wanted is one switch that makes every ceiling read as unlimited, with the numbers still
present so the Chair can re-arm any of them by changing a value. `[budget] unlimited = true` is that
switch.

WHY IT IS NEEDED AT ALL. `over_budget()` already treats 0 as "no cap", so an instance whose config
declares nothing is already unlimited -- but a real instance declares numbers, and disarming it meant
editing the global block AND every `[budget.dept.<slug>]` override. The live instance has two such
places; a third would have been added the first time someone shaped a department.

Mutation-verified: ignoring the flag, applying it only to the global block, or deleting the ceiling
keys each turn a test red.
"""

from __future__ import annotations

import unittest

from holon.execution import service
from holon.execution.work import Claimant as _Claimant
from tests.helpers import KernelCase


class UnlimitedDefaultCase(unittest.TestCase):
    def test_an_instance_that_declares_nothing_is_unlimited(self):
        self.assertEqual(service.DEFAULT_CONFIG["budget"]["max_running_per_dept"], 0)
        self.assertEqual(service.DEFAULT_CONFIG["budget"]["max_runs_per_dept_per_day"], 0)
        self.assertEqual(service.DEFAULT_CONFIG["budget"]["max_results_per_dept_per_day"], 0)

    def test_the_switch_exists_and_defaults_to_false(self):
        # Off by default: a kernel upgrade must not silently disarm a ceiling the Chair set.
        self.assertFalse(service.DEFAULT_CONFIG["budget"]["unlimited"])


class UnlimitedCase(KernelCase):
    """The switch must disarm every ceiling, including a department's own override."""

    config = """
[budget]
max_running_per_dept = 2
max_runs_per_dept_per_day = 40
max_results_per_dept_per_day = 12
[budget.dept.eng]
max_running_per_dept = 3
max_runs_per_dept_per_day = 40
"""

    def _over(self):
        return self.k.over_budget()

    def _one_running_body(self, slug="eng"):
        """Open a real run so the department is AT its running cap.

        Without a live run the cap is untested: a department with nothing in flight is under any
        ceiling, so the assertion would pass for the wrong reason.
        """
        k = self.k
        w = k.add_script_work("job", "do it", "echo hi", dept=slug,
                              workdir=str(self.workdir), author="emp:" + self.hod)
        k.work.decide(w["approval"]["id"], "approve", "fine")
        node = k.work.latest(w["work"]["id"], "execute")
        got = k.work.claim(_Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)
        self.assertIsNotNone(got, "the claim must succeed so a body can be in flight")
        return k.org.dept(slug)["id"]

    def test_with_the_switch_off_the_ceilings_are_live(self):
        self.k.config["budget"]["unlimited"] = False
        dept = self._one_running_body()
        # A cap of 1 and one body in flight is AT the cap, so the department is over budget.
        self.k.config["budget"]["dept"]["eng"]["max_running_per_dept"] = 1
        self.assertIn(dept, self._over(), "a department at its running cap is over budget")

    def test_the_switch_disarms_a_department_override(self):
        # A body must be IN FLIGHT, or the department is under any cap and the assertion passes for
        # the wrong reason -- which is exactly how the first version of this test let a mutation
        # (ignoring the flag) survive: with nothing running, over_budget() returns [] either way.
        self.k.config["budget"]["unlimited"] = True
        self._one_running_body()
        self.k.config["budget"]["dept"]["eng"]["max_running_per_dept"] = 1
        self.assertEqual(self._over(), [], "the switch must reach a department's own numbers")

    def test_the_switch_disarms_the_attempt_ceiling(self):
        self.k.config["budget"]["unlimited"] = True
        self._one_running_body()          # runs_last_24h is now 1
        self.k.config["budget"]["dept"]["eng"]["max_runs_per_dept_per_day"] = 1
        self.assertEqual(self._over(), [], "one run at a cap of one is AT it, not over")

    def test_the_switch_disarms_the_results_ceiling(self):
        self.k.config["budget"]["unlimited"] = True
        self._one_running_body()
        self.k.config["budget"]["dept"]["eng"]["max_results_per_dept_per_day"] = 1
        self.assertEqual(self._over(), [])

    def test_the_ceilings_really_are_live_without_the_switch(self):
        """The control for the three tests above.

        Without it, every "the switch disarms X" assertion is vacuous: a department with no run in
        flight is under every ceiling whether the flag is set or not, so the test passes when the
        switch is broken. This pins the state those tests depend on.
        """
        self.k.config["budget"]["unlimited"] = False
        self._one_running_body()
        self.k.config["budget"]["dept"]["eng"]["max_runs_per_dept_per_day"] = 1
        self.assertIn(self.k.org.dept("eng")["id"], self._over(),
                      "one run at an attempt cap of one is over budget when nothing disarms it")

    def test_the_numbers_are_still_there_to_be_re_armed(self):
        # R3: the infrastructure remains. Disarming must not erase the values.
        self.k.config["budget"]["unlimited"] = True
        self.assertEqual(self.k.budget("eng")["max_runs_per_dept_per_day"], 40,
                         "the ceiling is still declared; only the enforcement is off")

    def test_a_zero_ceiling_means_no_cap_with_or_without_the_switch(self):
        # The pre-existing rule, unchanged: 0 has always meant unlimited.
        self.k.config["budget"]["unlimited"] = False
        self.k.config["budget"]["dept"]["eng"]["max_running_per_dept"] = 0
        self.k.config["budget"]["dept"]["eng"]["max_runs_per_dept_per_day"] = 0
        self.k.config["budget"]["dept"]["eng"]["max_results_per_dept_per_day"] = 0
        self.assertEqual(self._over(), [])

    def test_a_department_cannot_raise_the_organizations_ceiling(self):
        """A department override may TIGHTEN a ceiling; it may never LOOSEN it.

        THE DEFECT. `Kernel.budget` merged the department block with `dict.update`, so for a
        ceiling "last write wins" meant the LAST of the two decided -- and the department's value
        came last. The organization sets `[budget] max_running_per_dept = 2` to bound total load
        across the estate; one department declares 5, and the estate reads 5. A per-target override
        that can only ever loosen a shared bound is not an override, it is an escape.

        WHAT THIS DOES NOT CLAIM: `0` still means no cap, and that is a documented decision this
        test does not touch -- `test_a_zero_ceiling_means_no_cap_with_or_without_the_switch` pins
        it and its comment records it as "the pre-existing rule, unchanged". The Chair's escape
        hatch stays open; a department's ability to RAISE the org's number does not.
        """
        self.k.config["budget"]["unlimited"] = False
        self.k.config["budget"]["max_runs_per_dept_per_day"] = 2
        self.k.config["budget"]["dept"]["eng"]["max_runs_per_dept_per_day"] = 5
        self.assertEqual(self.k.budget("eng")["max_runs_per_dept_per_day"], 2,
                         "a department may not raise the organization's ceiling: min(global, dept)")

    def test_a_department_can_still_tighten_the_organizations_ceiling(self):
        """The other half, or the fix would simply disable the override entirely."""
        self.k.config["budget"]["unlimited"] = False
        self.k.config["budget"]["max_runs_per_dept_per_day"] = 40
        self.k.config["budget"]["dept"]["eng"]["max_runs_per_dept_per_day"] = 1
        self.assertEqual(self.k.budget("eng")["max_runs_per_dept_per_day"], 1,
                         "a department may lower its own ceiling, which is what the override is for")

    def test_the_script_spawn_ceiling_is_disarmed_too(self):
        # It is a ceiling like the others (a burst bound), so the switch reaches it. Assert the
        # reader the TICK calls, not a restated rule: a helper the tick does not use is dead code,
        # and a test that only exercises the helper proves nothing about the behaviour.
        self.k.config["budget"]["unlimited"] = True
        self.k.config["budget"]["max_script_spawns_per_tick"] = 1
        self.assertEqual(self.k.script_spawn_cap(), 0,
                         "unlimited must reach the per-tick spawn cap, not just the daily ones")

    def test_the_spawn_cap_is_live_without_the_switch(self):
        """The control: with the switch off, the same value still bounds the tick."""
        self.k.config["budget"]["unlimited"] = False
        self.k.config["budget"]["max_script_spawns_per_tick"] = 1
        self.assertEqual(self.k.script_spawn_cap(), 1,
                         "a bound that reads as 0 whether or not it is set is not a bound")

    def test_the_tick_uses_the_shared_reader(self):
        """A source-level guard: the tick must not restate the rule.

        Two copies of one bound mean the copy nobody runs is the one that drifts -- and the first
        version of this feature had exactly that: a tested `script_spawn_cap()` the tick ignored.
        """
        import inspect
        from holon.execution import service as svc
        src = inspect.getsource(svc.Kernel._tick_locked)
        self.assertIn("script_spawn_cap()", src,
                      "the tick must ask the shared reader rather than recompute the cap")
        self.assertNotIn("max_script_spawns_per_tick", src,
                         "the tick must not restate the rule the reader owns")


class ConfigKeyCase(unittest.TestCase):
    def test_the_key_is_documented_in_bylaws(self):
        from pathlib import Path
        bylaws = (Path(__file__).resolve().parents[1] / "docs" / "BYLAWS.md").read_text()
        rows = [l for l in bylaws.splitlines() if l.startswith("| `[budget]` | `unlimited` |")]
        self.assertTrue(rows, "bind.config fails lint without a BYLAWS row")

class UnlimitedKeepsBreakerLiveCase(unittest.TestCase):
    """The Chair's two flags together: ceilings off, safety on.

    The ruling behind `[budget] unlimited` is that nothing may be capped. That is a statement about
    BUDGETS, and the risk is that a reader treats the flag as a statement about every limit in the
    kernel -- which would silently disarm the class-aware circuit breaker and put the estate back to
    retrying a broken harness at every wake, the exact regression the breaker exists to prevent.

    Verified on the chair-configured shape (unlimited + breaker_enabled): `over_budget()` returns
    nothing, `script_spawn_cap()` returns 0, AND a gated subject is still excluded from the claim,
    AND the refusal still names the mode. The mechanisms are deliberately independent: `unlimited`
    short-circuits `over_budget()` only.
    """

    def _kernel(self):
        from tests.helpers import KernelCase
        import tempfile, os
        from pathlib import Path
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        root = Path(tempfile.mkdtemp())
        h = Home(root / "home"); h.root.mkdir(parents=True)
        h.config_file.write_text(
            'research="never"\nshape="never"\nretro="never"\n'
            '[healing]\ndoctor_every_min=0\nbackup_every_h=0\nlint_every_min=0\nbreaker_enabled=true\n'
            '[budget]\nunlimited=true\nmax_script_spawns_per_tick=8\n')
        os.environ["HOLON_CHAIR_KEY_FILE"] = str(root / "chair.key")
        k = Kernel(h); o = k.org
        o.hire(name="Ada", title="CEO", dept="executive", job_description="x", slot="ceo",
               driver="generic-shell", reason="r", status="active")
        o.create_dept("eng", "Engineering", "build")
        o.hire(name="Bo", title="Head", dept="eng", job_description="x",
               roles=["head", "planner", "verifier"], driver="generic-shell",
               reason="r", status="active")
        return k

    def test_unlimited_leaves_the_breaker_gating(self):
        from holon.execution import breaker
        k = self._kernel()
        w = k.work.add_work("firing", "do it", dept="eng", requested_by="recurring:tpl_x")
        k.work._add_stage(w, "execute", [])
        k.work.breaker.record_failure("template:tpl_x", "execute", "efficacy", note="exit 7")
        self.assertEqual(k.over_budget(), [], "the ceilings are disarmed")
        # Membership, not equality: `_add_stage` may add more than one task, and which one carries
        # the gate is the join's own business. The claim is that SOME ready task of this work is
        # excluded, which is what matters.
        self.assertIn(breaker.gated_task_ids(k.wconn)[0], _stage_ids(k, w),
                      "and the breaker still excludes: disarming budgets is not disarming safety")

    def test_unlimited_leaves_the_refusal_naming_the_mode(self):
        k = self._kernel()
        w = k.work.add_work("firing", "do it", dept="eng", requested_by="recurring:tpl_x")
        k.work._add_stage(w, "execute", [])
        k.work.breaker.record_failure("template:tpl_x", "execute", "efficacy", note="exit 7")
        emp = k.org.employees("eng")[0]
        why = k._refusal_reason(emp, emp["id"])
        self.assertIn("circuit breaker", why)
        self.assertIn("efficacy", why, "the mode names the repair, even with every ceiling off")


def _stage_ids(k, w):
    return [t["id"] for t in k.wconn.execute(
        "SELECT id FROM tasks WHERE parent_id=?", (w["id"],))]


class AWakeRefusalNamesTheGateCase(unittest.TestCase):
    """A wake refused by a BREAKER GATE must name the gate, not the ladder.

    The claim path was fixed to say "held by the circuit breaker (<mode>: <subject>)" when a gate
    caused the exclusion and to fall back to the ladder sentence otherwise. The WAKE path was missed:
    it calls `backed_off()` but never `_gated_modes()`, so a body woken for a task whose subject is
    gated was told "backing off after repeated failures" -- the class-blind sentence for a class-aware
    stop. That sentence sends an operator to the retry ladder when the repair is a gate, a check, or
    a release.

    Objective 5 says every refusal is explained. This one was explained wrongly, which is worse than
    not at all: it names a cause that is not the cause.
    """

    def _kernel(self):
        import holon.execution.breaker as bk
        from tests.test_lifecycle_behaviour import _instance
        k = _instance()
        if k.work.breaker is None:
            k.work.breaker = bk.Breaker(k.wconn)
        return k

    def test_a_gate_caused_refusal_names_the_gate(self):
        """VACUOUS UNTIL NOW: `assertTrue(_gated_modes(backed) or not backed)` is true when
        `backed_off()` returns `[]`, which a fresh fixture always does -- so `_gated_modes` was never
        exercised and the guard passed whether the mode was named or not. A gate has to exist for a
        refusal to be explained by one, so the fixture opens one.

        THE GATE'S OWN SUBJECT KEY. `breaker.gated_task_ids` matches a gate to a task by resolving
        the task's WORK to its subject -- `'work:' || w.id`, or `'template:'` when the work was
        requested by a recurring schedule. So the fixture is exactly that triple: a work, a ready
        stage task under it, and a `gated` row naming that work. A gate on a schedule subject alone
        matches nothing here, which is the population measured live 2026-11-23 (1,682 refusals, every
        one naming a stop the breaker had already made).
        """
        import holon.execution.breaker as bk
        from tests.test_lifecycle_behaviour import _instance
        k = _instance()
        k.config["healing"]["breaker_enabled"] = True
        k.work.breaker = bk.Breaker(k.wconn)
        hod = [h for h in k.org.employees() if h["dept"] == "eng"][0]["id"]
        # a work, its ready stage task, and the gate that stops it
        w = k.work.add_work("gated thing", "do the gated thing", dept="eng",
                            task_class="improvement", workdir="/tmp",
                            acceptance="a file exists", requested_by="a recurring schedule firing")
        k.work._add_stage(w, "plan", [])
        # `operational` is the mode whose budget is 0 -- an environment fault gates on the FIRST
        # failure, no retry ladder to spend. A `agent`-mode failure arrives `retrying` and only
        # gates once its budget is spent, which would need four calls to reach the same state.
        k.work.breaker.record_failure("work:" + w["id"], "plan", "operational",
                                      note="a real failure on this subject")
        backed = k.backed_off()
        self.assertTrue(backed, "the fixture must open a gate or the assertions below mean nothing")
        modes = k._gated_modes(backed)
        self.assertTrue(modes,
                        "a gated subject must name its MODE: 'wait longer' and 'stopped' are "
                        "different refusals, and a reader sent to wait for a stop waits forever")

    def test_the_wake_path_asks_for_the_modes(self):
        """A source-level guard: the wake refusal arm must reach the gate the way the claim arm
        does. Two paths, one sentence -- the shape that has produced most of this project's
        defects, caught here before it can fire.

        REWRITTEN 2026-11-25 (round 271). The first version searched for `_gated_modes` in the
        1600 characters before the ladder sentence, which pinned a TEXT WINDOW rather than the
        contract: when the arm was unified to call `_refusal_reason` then `_refusal_sentence` --
        the same two helpers the claim arm uses -- the sentence moved into a helper and the window
        no longer contained the call, so the guard failed on a correct tree. The contract is the
        call chain, so that is what is asserted: the arm asks `_refusal_sentence`, and
        `_refusal_sentence` asks `_gate_holding_this_body`, which is the one place that consults
        `_gated_modes` and the only place that decides whether a gate held THIS body.

        REWRITTEN 2026-11-26 AGAIN, BECAUSE THE COUNT WAS THE ONLY THING THAT COULD GO. `assertIn`
        over `inspect.getsource(Kernel)` is satisfied by the claim arm alone: the call chain string
        appears twice, so deleting the wake arm's call -- the exact defect round 271 fixed -- leaves
        one occurrence and the guard still passes. "Both arms must finish through the one helper"
        is a statement about a NUMBER, and per-member validation cannot make it. Count the
        occurrences and require two.
        """
        import inspect
        from holon.execution.service import Kernel
        # F6: the arms live in the kernel_* mixins now, so the class body alone no
        # longer contains them -- walk the MRO and count across every source.
        whole = "".join(inspect.getsource(c) for c in Kernel.__mro__ if c is not object)
        self.assertEqual(2, whole.count("_refusal_sentence(emp, employee_id, stage, why)"),
                         "the refusal arms must BOTH finish through the one helper: the wake arm "
                         "at `if task_id is None:` and the claim arm -- two occurrences, or one of "
                         "them has drifted back into naming the estate's gated set")
        sentence = inspect.getsource(Kernel._refusal_sentence)
        self.assertIn("_gate_holding_this_body", sentence,
                      "and the sentence must ask the narrow question, not the estate's gated set")
        narrow = inspect.getsource(Kernel._gate_holding_this_body)
        self.assertIn("_gated_modes", narrow,
                      "the narrow question is the one that consults the gate rows")


class AnUnparseableCapDoesNotFailOpen(KernelCase):
    """A cap that will not parse keeps the DEFAULT, never 0.

    MEASURED 2026-11-25 (Hydrogen round 4, CONFIRMED): `script_spawn_cap` returned 0 on
    TypeError/ValueError. 0 is the operator's explicit "unbounded", so a typo in
    `max_script_spawns_per_tick` silently lifted the bound -- the fail-open direction the
    method's own docstring says it must not go.
    """

    def test_a_typo_in_the_cap_keeps_the_default(self):
        self.k.config["budget"]["max_script_spawns_per_tick"] = "eight"
        self.assertEqual(self.k.script_spawn_cap(), 8)

    def test_a_real_cap_is_still_honoured(self):
        self.k.config["budget"]["max_script_spawns_per_tick"] = 3
        self.assertEqual(self.k.script_spawn_cap(), 3)



if __name__ == "__main__":
    unittest.main()
