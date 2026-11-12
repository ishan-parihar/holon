"""The cost rule in the layer agents read: the skills.

The audit finding this guards: the discipline was implemented in the kernel and encoded in no skill
and no brief. `holon-operator` — the skill an agent reads when it changes the system the work runs
in — had a moves table with add/remove/refactor/expand/condense/heal/evolve and **no automate**,
and `holon-steward`'s evolution protocol could only ever change a SKILL FILE, so a department doing
the same job weekly with a body had no protocol for stopping.

Two guards:
- the two skills carry the rule (the operator has the move; the steward has the fourth step);
- **every command a skill names is a real command.** This repo records that class as its own
  defect — "a message that names the fix must name the fix that works" — and a skill is a message
  an agent acts on.
"""

import re
from pathlib import Path

from holon.cli import REGISTRY
from tests.helpers import KernelCase

# The tree under test, named absolutely: a cwd-relative path reads nothing when the guard runs
# from anywhere else (tests/test_no_fixture_in_the_repo.py).
SKILLS = Path(__file__).resolve().parents[1] / "holon/skills"


class TheRuleIsInTheSkills(KernelCase):
    def test_the_operator_has_an_automate_move(self):
        """The move that turns a job into a command, with the commands that do it."""
        text = (SKILLS / "holon-operator/SKILL.md").read_text()
        self.assertIn("**automate** it", text, "the moves table has no automate row")
        for cmd in ("holon task script", "holon operation add", "holon bylaws draft"):
            self.assertIn(cmd, text, f"the automate row does not name {cmd}")
        moves = (SKILLS / "holon-operator/references/moves.md").read_text()
        self.assertIn("## automate", moves, "moves.md has no automate section")
        self.assertIn("no body is woken", moves, "the section does not say what the move buys")

    def test_the_steward_can_evolve_a_skill_into_a_command(self):
        """The steward's change step named a skill file and nothing else, so a repeating job had
        no protocol for becoming a command."""
        text = (SKILLS / "holon-steward/references/evolution.md").read_text()
        self.assertIn("Automate", text, "the evolution protocol has no automate step")
        self.assertIn("the change is a COMMAND", text,
                      "the fourth step does not say that repetition means a command, not a file")
        for cmd in ("holon task script", "holon operation add", "holon bylaws draft"):
            self.assertIn(cmd, text, f"the automate step does not name {cmd}")

    def test_the_cost_rule_is_stated_in_the_skill_that_changes_the_system(self):
        """The rule is in every brief (the kernel states it once, where the body reads); the
        operator is the one who changes the system's shape, so it carries the rule too."""
        text = (SKILLS / "holon-operator/SKILL.md").read_text()
        self.assertIn("Cost decides the lane", text)
        self.assertIn("repeated work becomes a command", text)

    def test_every_command_a_skill_names_is_a_real_command(self):
        """A skill is a message an agent acts on, and this repo records that a message naming a
        command that does not work is its own defect class.

        Measured across the whole library today: zero unknown commands. This guard keeps it that
        way — it is the one that would have caught a skill naming a command before it shipped.
        """
        paths = [c.path for c in REGISTRY]
        known = {" ".join(p) for p in paths}
        first = {p[0] for p in paths}
        unknown = []
        for f in sorted(SKILLS.rglob("*.md")):
            text = re.sub(r"\s+", " ", f.read_text())
            for m in re.finditer(r"\$holon ([a-z][a-z-]*(?: [a-z][a-z-]*)?)", text):
                words = m.group(1).split(" ")
                if " ".join(words) in known or words[0] in first:
                    continue
                unknown.append(f"{f}: $holon {m.group(1)}")
        self.assertEqual(unknown, [], "a skill names a command that does not exist: " + "; ".join(unknown))
