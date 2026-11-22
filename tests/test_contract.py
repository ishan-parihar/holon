"""The result contract, and the one mercy it owes an agent.

An envelope is judged on what decides an OUTCOME -- `decision`, `note`, `summary`, an execute's
artifacts. Annotations (`learnings`, `decisions`, `proposals`) are the steward's: they steer memory
and routing and never decide anything, so an hour of agent work must not be discarded over their
shape. This file holds that line and guards both sides of it.
"""

import unittest

from holon.core import contract


class AnAnnotationCannotVoidTheResultCase(unittest.TestCase):
    """An unreadable ANNOTATION is dropped; an unreadable OUTCOME still breaches.

    THE DEFECT, measured live 2026-11-23. `learnings[].content` is required when the entry exists, so
    an agent writing `{"text": ...}` instead of `{"content": ...}` breached the WHOLE submission --
    while `_repair_annotations` already said "an hour of agent work must not be discarded over a
    label". The same mercy was not extended to a malformed entry.

    599 breach events on the live estate, dominated by:

        missing 'learnings[0].content'
        missing 'proposals[0].title'; missing 'proposals[0].intent'

    75 of the 80 affected runs reached `done` ANYWAY. The work landed, the breach was noise, and the
    agent spent its remaining budget RESUBMITTING to clear an advisory note until the harness killed
    it with "the run's result was already in" -- which the kernel then recorded as a failed run.
    """

    def test_a_learning_keyed_text_keeps_its_content(self):
        env = {"decision": "approve", "note": "ok",
               "learnings": [{"text": "use content, not text"}]}
        out = contract._repair_annotations(env)
        self.assertEqual(out["learnings"][0]["content"], "use content, not text",
                         "the annotation's PURPOSE is the text, not the key it arrived under")

    def test_a_malformed_learning_is_dropped(self):
        env = {"decision": "approve", "note": "ok",
               "learnings": [{"content": "good"}, {"kind": "fact"}, "not-a-dict"]}
        out = contract._repair_annotations(env)
        self.assertEqual([e["content"] for e in out["learnings"]], ["good"],
                         "entries with no readable text are dropped, not fatal")

    def test_a_malformed_proposal_is_dropped_not_fatal(self):
        env = {"decision": "approve", "note": "ok",
               "proposals": [{"title": "t", "intent": "i"}, {"title": "only"}]}
        out = contract._repair_annotations(env)
        self.assertEqual(len(out["proposals"]), 1,
                         "the unreadable proposal is dropped; the good one and the result survive")

    def test_a_clean_envelope_is_untouched(self):
        """The repair must not invent or reorder anything when there is nothing to repair."""
        env = {"decision": "approve", "note": "ok",
               "learnings": [{"content": "a", "kind": "lesson", "confidence": "high"}],
               "proposals": [{"title": "t", "intent": "i"}]}
        self.assertEqual(contract._repair_annotations(env), env)

    def test_an_outcome_field_still_breaches(self):
        """The other half, and the reason this is safe: annotations steer memory and routing, they
        never decide an outcome. Everything that does must stay strict."""
        # `decision` is the ONE field this stage cannot proceed without, and the strictness must
        # survive the annotation repair. (For `approve`, `note` is advisory -- so asserting on it
        # would have been asserting the contract is stricter than it is, which is its own defect.)
        env = {"note": "ok"}
        with self.assertRaises(contract.EnvelopeError, msg="dropping decision must still be a breach"):
            contract.validate("approve", env)
        # And a decision outside the vocabulary is not a decision at all.
        with self.assertRaises(contract.EnvelopeError, msg="an unknown decision must still breach"):
            contract.validate("approve", {"decision": "perhaps", "note": "ok"})

    def test_an_empty_outcome_field_still_breaches(self):
        # A different stage does require a note; the repair must not paper over it either.
        with self.assertRaises(contract.EnvelopeError,
                               msg="a REPLAN with no note says nothing the planner can act on"):
            contract.validate("replan", {"decision": "replan"})


if __name__ == "__main__":
    unittest.main()

class ADepartmentSuffixIsNotADepartmentNameCase(unittest.TestCase):
    """`max_running_per_dept` is measured PER department, it does not NAME one.

    MEASURED LIVE 2026-11-22: `[budget] max_running_per_dept = 2` produced the lint error
    "names department '2', which does not exist", and the rubric opened an incident about it every
    lint cycle. The rule selected keys named `dept` or `*_dept` and read the value as a slug -- but
    the declared type of `max_running_per_dept` in `DEFAULT_CONFIG["budget"]` is the INTEGER 0. The
    rule knew; it did not look.

    A department name is a slug: never an integer, in any notation.
    """

    def test_the_rules_own_default_carries_the_type(self):
        from holon.execution.service import DEFAULT_CONFIG
        declared = DEFAULT_CONFIG["budget"]["max_running_per_dept"]
        self.assertIsInstance(declared, int)
        self.assertFalse(isinstance(declared, str),
                         "if this ever becomes a string the rule below must be revisited")

    def test_an_integer_valued_key_is_not_read_as_a_slug(self):
        from holon.integrity import lint
        import inspect
        src = inspect.getsource(lint.pack_names)
        self.assertIn("isinstance(declared, str)", src,
                      "the rule must honour the declared type, not just the name")
        self.assertIn("isinstance(raw, str)", src,
                      "and must not stringify a non-string value into a fake slug")

    def test_a_real_misnamed_department_still_fires(self):
        """The other half: the fix must not silence the rule it was loosening."""
        import tempfile, shutil
        from pathlib import Path
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        from holon.integrity import lint
        root = Path(tempfile.mkdtemp())
        try:
            h = Home(root / "h")
            h.root.mkdir(parents=True)
            h.config_file.write_text('[healing]\nincident_dept = "no-such-dept"\n')
            k = Kernel(h)
            f = lint.Findings()
            lint.pack_names(k, f)
            self.assertTrue([x for x in f if x["rule"] == "config.name"],
                            "a department name that resolves to nothing must still be an error")
        finally:
            shutil.rmtree(root, ignore_errors=True)
