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

        This uses lint's OWN rule (`ref.cli`), which is stronger than a second implementation of
        it: it reads the longest command path the registry holds (three words), it checks the
        OPTIONS against the command, and it catches a mention with or without the `$`. A first
        version of this guard re-implemented a weaker subset — unknown group only — so a
        misspelled subcommand, a misspelled flag and a three-word path all passed it.
        """
        from holon.integrity.lint import _cli_refs, _skill_files
        from holon.integrity.lint import Findings

        class F:
            def __init__(self):
                self.rows = []

            def add(self, level, code, where, msg):
                self.rows.append(f"{code} {where}: {msg}")

        findings = F()
        for name, file, path in _skill_files(self.k):
            _cli_refs(path.read_text(), f"skill {name}/{file}", findings)
        self.assertFalse(findings.rows,
                         "a skill names a command that does not work: " + " | ".join(findings.rows))

    def test_every_command_form_a_skill_prints_can_actually_run(self):
        """A printed FORM is a claim about how to run a command. If it shows an option but omits
        a REQUIRED one, the form cannot run — and this repo records that as its own defect class:
        "a message that names the fix must name the fix that works".

        Measured before the fix: all three of the operator's automate commands were printed
        without their required arguments, so `holon task script --command "echo hi"` failed with
        "the following arguments are required: title, --intent, --dept" — in all three places
        the command appears.
        """
        cmds = {c.path: c for c in REGISTRY}
        # The three commands this change introduced. The check is scoped to them because argparse's
        # required-ness does not know about ALTERNATIVE forms: `hr hire` declares `--dept` required
        # but also accepts `--slot`, so a general "required option" rule would call a correct
        # `--slot` form unrunnable. These three have one way to be written.
        automate = [("task", "script"), ("operation", "add"), ("bylaws", "draft")]
        bad = []
        for f in sorted(SKILLS.rglob("*.md")):
            for m in re.finditer(r"`(?:\$holon|holon) ([a-z][a-z-]*(?: [a-z][a-z-]*)?)([^`]*)`", f.read_text()):
                words = m.group(1).split()
                key = next((tuple(words[:n]) for n in (3, 2, 1) if tuple(words[:n]) in cmds), None)
                if key is None or key not in automate:
                    continue
                printed = set(re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", m.group(2)))
                # A bare command NAME is not a form: "`holon task script`" says the command exists,
                # not how to run it. A form shows an option or a `<placeholder>`, and it must then
                # carry every required option of that command.
                if not printed and not re.search(r"<[^>]+>", m.group(2)):
                    continue
                required = [o for a, kw in cmds[key].args if kw.get("required") for o in a if o.startswith("-")]
                missing = [o for o in required if o not in printed]
                if missing:
                    bad.append(f"{f.name}: `holon {' '.join(key)}` is printed without {missing}")
        self.assertFalse(bad, "a skill prints a command form that cannot run: " + " | ".join(bad))
