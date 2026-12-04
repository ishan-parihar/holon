"""The command catalogue a remote surface reads: the manifest, and the configuration surface.

The Command Center's console (adapters/deepseek-harness/dashboard) builds its forms and its
argv from `holon help --json`, which is `cli.manifest()`. That makes the manifest a CONTRACT, not
a convenience: what it says about an argument is what a browser is allowed to send.

Two things are pinned here:

- **the danger markers.** A `path` argument names a file or directory the kernel opens, a `shell`
  argument is a command line the kernel executes, and a `text` argument may be resolved as
  `@file` or stdin. A browser must never be able to supply one, so every argument the kernel
  resolves that way has to carry the marker. The guard walks the kernel for the places these
  resolutions happen and checks each one is marked.
- **the configuration surface.** `holon config show` publishes every key the kernel reads;
  `holon config set` changes one, typed by the value already in force, and never writes a file
  that does not parse.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from holon import cli
from holon.core.paths import Home
from holon.execution import config as config_mod

REPO = Path(__file__).resolve().parents[1]


def _run(home: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "holon", "--home", str(home), "--json", *args],
        capture_output=True, text=True, cwd=REPO, timeout=120,
    )


class ManifestTest(unittest.TestCase):
    """The manifest is what a remote surface reads: it must carry the types and the fences."""

    def test_the_manifest_carries_the_typed_arguments_a_form_is_built_from(self) -> None:
        rows = {row["command"]: row for row in cli.manifest()}
        hire = rows["hr hire"]
        by_name = {arg["name"]: arg for arg in hire["args"]}
        self.assertEqual(by_name["name"]["kind"], "string")
        self.assertTrue(by_name["name"]["required"])
        self.assertEqual(by_name["max_concurrency"]["kind"], "integer")
        self.assertFalse(by_name["max_concurrency"]["required"])
        self.assertEqual(by_name["status"]["choices"], ["probation", "active"])
        self.assertEqual(by_name["head"]["kind"], "boolean")
        self.assertEqual(by_name["driver"]["required"], True)

    def test_the_manifest_does_not_publish_a_credential_or_an_impersonation_flag(self) -> None:
        for row in cli.manifest():
            names = {arg["name"] for arg in row["args"]}
            self.assertNotIn("as_", names, f"`holon {row['command']}` publishes --as to a remote surface")
            self.assertNotIn("intake_key", names,
                             f"`holon {row['command']}` publishes --intake-key to a remote surface")

    def test_the_console_never_offers_the_runtime_s_own_seat(self) -> None:
        """`kernel` is the heartbeat's seat: a browser must not drive it."""
        for row in cli.manifest():
            if row["actor"] == "kernel":
                self.assertFalse(row["offerable"],
                                 f"`holon {row['command']}` is the runtime's own seat and must not be "
                                 f"offered to a browser")

    def test_a_command_that_prints_a_credential_is_not_offered(self) -> None:
        for row in cli.manifest():
            if row["command"] in ("hr key", "intake key", "init", "mcp"):
                self.assertFalse(row["offerable"],
                                 f"`holon {row['command']}` prints or mints a credential; a browser "
                                 f"must not reach it")

    def _commands_and_the_arguments_they_resolve(self) -> dict:
        """{command: {argument name: "text" | "path"}}, read from the SOURCE, not the manifest.

        The manifest says what a command DECLARES; the body says what it RESOLVES. The gap
        between them is the whole defect class: an argument the body reads as a file but the
        declaration does not mark is one the console offers the browser.

        So the two are read side by side, per command. The pairing is by AST, not by name: the
        first version of this guard matched an `_text_arg(args.X)` call site against ANY
        command's argument named X, and `task add --acceptance` (read as a file by its body)
        passed because a DIFFERENT command declared a text-marked `--acceptance`. That is the
        blind spot the 2026-11-07 red team walked through.
        """
        import ast
        # W1-3: `holon/cli.py` became `holon/cli/` (a package) on 2026-12-04, so this reads
        # every module in it. The guard is unchanged; only the file it looks at moved.
        tree = ast.parse("".join(
            p.read_text() for p in sorted((REPO / "holon" / "cli").glob("*.py"))))
        out: dict = {}
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef):
                continue
            command, declared = None, {}
            for dec in node.decorator_list:
                if not isinstance(dec, ast.Call) or getattr(dec.func, "id", "") != "command":
                    continue
                command = dec.args[0].value if dec.args else None
                for a in dec.args[1:]:
                    if not isinstance(a, ast.Call) or getattr(a.func, "id", "") != "arg":
                        continue
                    name = a.args[0].value if a.args else None
                    kind = None
                    for kw in a.keywords:
                        if kw.arg == "text" and getattr(kw.value, "value", False):
                            kind = "text"
                        if kw.arg == "path" and getattr(kw.value, "value", False):
                            kind = "path"
                    if name:
                        declared[name.lstrip("-").replace("-", "_")] = kind
            if not command:
                continue
            resolved = {}
            for sub in ast.walk(node):
                if not isinstance(sub, ast.Call):
                    continue
                fn = getattr(sub.func, "id", "")
                if fn not in ("_text_arg", "_read"):
                    continue
                if (sub.args and isinstance(sub.args[0], ast.Attribute)
                        and isinstance(sub.args[0].value, ast.Name)
                        and sub.args[0].value.id == "args"):
                    resolved[sub.args[0].attr] = "text" if fn == "_text_arg" else "path"
            out[command] = {"declared": declared, "resolved": resolved}
        return out

    def test_every_argument_the_kernel_resolves_as_a_file_is_marked(self) -> None:
        """The `_text_arg` calls are where a value becomes a file read or stdin.

        Measured 2026-11-05: `holon task add --intent @/etc/passwd` pasted a file into the work
        graph. The console refuses a `@`-prefixed value, but only if the manifest says the argument
        is file-resolvable — so every `_text_arg` call site has to carry the marker, ON THE
        COMMAND THAT RESOLVES IT.

        Measured 2026-11-07: `task add --acceptance` resolved its value as a file (a `@`-prefixed
        value was read from disk) while the declaration left it unmarked, and the console —
        which refuses a file-resolvable argument only if the manifest says so — offered the
        browser a file read. The first version of this guard matched by NAME across commands and
        passed it, because a different command declared a text-marked `--acceptance`.
        """
        for command, body in self._commands_and_the_arguments_they_resolve().items():
            for name, kind in body["resolved"].items():
                if kind != "text":
                    continue
                self.assertEqual(
                    body["declared"].get(name), "text",
                    f"`holon {command} --{name.replace('_', '-')}` resolves its value as a file or "
                    f"stdin (`_text_arg`), but the argument does not carry the `text` marker; the "
                    f"console would accept a value the kernel reads as a file",
                )

    def test_every_argument_the_kernel_executes_is_marked(self) -> None:
        """A `shell` argument is a command line. The D-01 red team made one of these reachable."""
        marked = {(row["command"], arg["name"]) for row in cli.manifest() for arg in row["args"] if arg["shell"]}
        self.assertIn(("adapter test", "supervisor"), marked,
                      "`holon adapter test --supervisor CMD` runs CMD through a shell; it must carry "
                      "the `shell` marker")
        self.assertIn(("operation add", "command"), marked,
                      "`holon operation add --command` is the script lane: the kernel runs it")

    def test_every_argument_that_names_a_path_is_marked(self) -> None:
        marked = {(row["command"], arg["name"]) for row in cli.manifest() for arg in row["args"] if arg["path"]}
        for command, name in (("backup", "to"), ("dept export", "to"), ("restore", "path"),
                              ("dept import", "archive"), ("skill fork", "file"),
                              ("contract schemas", "write"), ("isolation plan", "write")):
            self.assertIn((command, name), marked,
                          f"`holon {command} --{name}` names a path; it must carry the `path` marker")

    def test_every_argument_the_kernel_reads_as_a_file_is_marked_as_a_path(self) -> None:
        """The other half of the same fence, and the half a fixed list could not see.

        Measured 2026-11-07: `holon submit --file` read the path the body was given (`_read`)
        while the declaration left it unmarked, so the console offered the browser a file read —
        the same escape as the `--acceptance` one, reached through a different door. The list
        above names the paths a person remembered; this one reads every `_read(args.X)` call
        site in the source and checks the command that owns it.
        """
        for command, body in self._commands_and_the_arguments_they_resolve().items():
            for name, kind in body["resolved"].items():
                if kind != "path":
                    continue
                self.assertEqual(
                    body["declared"].get(name), "path",
                    f"`holon {command} --{name.replace('_', '-')}` reads the path it is given "
                    f"(`_read`), but the argument does not carry the `path` marker; the console "
                    f"would offer the browser a file read",
                )


class GroupHelpNamesEverythingInsideIt(unittest.TestCase):
    """A group's help line must agree with its own choice list.

    `_group_help` was written because `holon kb --help` rendered `blueprint   blueprint commands`
    -- a nested group reading as a leaf that does something called "blueprint commands". The fix
    named the group's children, but only the LEAF commands directly beneath it, so the same help
    printed `kb commands: seed, list, run` while its choice list read `{seed,list,run,blueprint}`:
    two lines of one output disagreeing, and the line written to be authoritative the one that
    left `blueprint` out. Measured 2026-11-16 -- `kb` is the only group with a subgroup, which is
    exactly why a hand-written check of the other 30 groups would have missed it.
    """

    def test_every_group_help_line_names_all_of_its_direct_children(self) -> None:
        groups = {c.path[:i] for c in cli.REGISTRY for i in range(1, len(c.path))}
        for key in sorted(groups):
            expected = {c.path[len(key)] for c in cli.REGISTRY
                        if len(c.path) > len(key) and c.path[:len(key)] == key}
            line = cli._group_help(key)
            for child in expected:
                self.assertIn(
                    child, line,
                    f"`holon {' '.join(key)} --help` does not name {child!r}, which is one of its "
                    f"own children: {line!r}. The choice list shows it and the help line does not, "
                    f"so the reader trusts the line that is missing it.")

    def test_a_nested_group_is_marked_as_a_group_not_listed_as_a_leaf(self) -> None:
        """Naming it is not enough: among leaves it reads as a command that does something."""
        groups = {c.path[:i] for c in cli.REGISTRY for i in range(1, len(c.path))}
        nested = {g for g in groups if len(g) > 1}
        self.assertTrue(nested, "the registry is expected to hold at least one nested group")
        for key in sorted(groups):
            for child in nested:
                if len(child) == len(key) + 1 and child[:len(key)] == key:
                    self.assertIn(
                        f"{child[-1]} (group)", cli._group_help(key),
                        f"a nested group must be marked in its parent's help line, or a reader "
                        f"takes it for a leaf: {cli._group_help(key)!r}")


class ConfigSurfaceTest(unittest.TestCase):
    """`holon config show` and `holon config set`: the configuration the Chair cannot otherwise see."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-config-"))
        self.home = Home(self.tmp / "home")
        self.home.root.mkdir(parents=True)
        self.home.config_file.write_text(
            "# the operator's comments must survive a change\n"
            "[context]\nbudget_chars = 24000\n\n"
            "[notify]\ndropped_marker = \"\"\n"
            "[autonomy]\n# supervised | delegated | autonomous\nmode = \"supervised\"\n"
            "[chair]\nchannels = []\n")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_every_key_the_kernel_reads_is_published_with_its_source(self) -> None:
        value = config_mod.read(self.home)
        self.assertEqual(value["sections"]["context"]["budget_chars"]["source"], "file")
        self.assertEqual(value["sections"]["context"]["budget_chars"]["value"], 24000)
        self.assertEqual(value["sections"]["retention"]["runs_days"]["source"], "default")
        self.assertIn("autonomy", value["sections"])

    def test_a_key_the_file_carries_and_the_kernel_does_not_read_is_reported(self) -> None:
        self.home.config_file.write_text("[context]\nbudget_chars = 24000\nnonsense = 1\n")
        value = config_mod.read(self.home)
        unknown = {(row["section"], row["key"]) for row in value["unknown"]}
        self.assertIn(("context", "nonsense"), unknown,
                      "a key the kernel does not read is a typo or a setting from another version; "
                      "the Chair must be able to see it")

    def test_a_nested_table_is_not_reported_as_an_unknown_key(self) -> None:
        """[scope.dept.<slug>] is a table the kernel reads, not a typo."""
        self.home.config_file.write_text(
            "[scope]\nroots = []\n\n[scope.dept.eng]\nroots = [\"/srv/eng\"]\n")
        value = config_mod.read(self.home)
        self.assertEqual(value["unknown"], [],
                         "a nested table was reported as an unknown key")
        self.assertIn("scope.dept.eng", value["nested"])
        self.assertEqual(value["sections"]["scope"]["dept"]["type"], "table")

    def test_a_data_section_is_not_reported_as_an_unknown_key(self) -> None:
        """[classes] maps a department slug to a list: the keys are data, not settings."""
        self.home.config_file.write_text("[classes]\norg = [\"research\"]\n")
        value = config_mod.read(self.home)
        self.assertEqual(value["unknown"], [])

    def test_a_change_is_typed_by_the_value_already_in_force(self) -> None:
        config_mod.set_key(self.home, "context", "budget_chars", "32000")
        self.assertIn("budget_chars = 32000", self.home.config_file.read_text())
        with self.assertRaises(config_mod.ConfigError):
            config_mod.set_key(self.home, "context", "budget_chars", "abc")
        self.assertIn("budget_chars = 32000", self.home.config_file.read_text())

    def test_a_change_keeps_the_comments_of_the_file(self) -> None:
        config_mod.set_key(self.home, "autonomy", "mode", "delegated")
        text = self.home.config_file.read_text()
        self.assertIn("# supervised | delegated | autonomous", text)
        self.assertIn('mode = "delegated"', text)

    def test_a_key_the_kernel_does_not_read_is_refused(self) -> None:
        with self.assertRaises(config_mod.ConfigError):
            config_mod.set_key(self.home, "context", "nonsense", "1")
        with self.assertRaises(config_mod.ConfigError):
            config_mod.set_key(self.home, "nonsense", "key", "1")

    def test_a_nested_table_is_not_settable_from_the_command(self) -> None:
        """[scope.dept.<slug>] belongs to a department's archive, not to one key edit."""
        self.home.config_file.write_text("[scope.dept.eng]\nroots = []\n")
        with self.assertRaises(config_mod.ConfigError):
            config_mod.set_key(self.home, "scope.dept.eng", "roots", "[]")

    def test_the_legacy_authority_section_is_known_but_not_settable(self) -> None:
        """KNOWN and SETTABLE are different questions, and this is the one place they differ.

        `[authority]` is the pre-autonomy spelling of `[autonomy]`. `autonomy.policy` still reads
        it as a fallback, and `holon lint` names it precisely ("legacy: move its keys to
        `[autonomy]`") -- so a checkout carrying one is not malformed and a reader asking "is this
        a section at all?" must say yes. But its keys are read for one generation and never
        written, so `config set` must refuse: treating it as current would send an operator to edit
        a section the kernel has stopped owning.

        Three readers computed this by hand before it was one derivation (`service.config_owners`
        vs `service.known_sections`), which is how the two questions got answered with one set.
        """
        from holon.execution.service import config_owners, known_sections

        self.assertIn("authority", known_sections(), "the schema reader must recognise it")
        self.assertNotIn("authority", config_owners(), "and nothing may set it")
        with self.assertRaises(config_mod.ConfigError):
            config_mod.set_key(self.home, "authority", "mode", "supervised")

    def test_the_command_answers_json_and_changes_the_file(self) -> None:
        out = _run(self.home.root, "config", "show")
        self.assertEqual(out.returncode, 0, out.stderr)
        payload = json.loads(out.stdout)
        self.assertIn("sections", payload)
        self.assertIn("context", payload["sections"])
        out = _run(self.home.root, "config", "set", "context", "budget_chars", "32000")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("budget_chars = 32000", self.home.config_file.read_text())


class SkillForkTraversalTest(unittest.TestCase):
    """`skill fork --file` copied a file from OUTSIDE the skill library into the instance.

    Measured 2026-11-05 while auditing the argument surface: `resolve` refuses a file name that
    climbs out of the skill, but `fork` built the paths by hand and did not — so the one reader
    that checked names did not check files, and `holon skill fork x --file ../../SECRET` copied
    whatever the kernel user could read.
    """

    def test_a_file_name_that_climbs_out_of_the_skill_is_refused(self) -> None:
        from holon.capabilities.skills import Library, SkillError
        tmp = Path(tempfile.mkdtemp(prefix="holon-fork-"))
        try:
            home = Home(tmp / "home")
            home.root.mkdir(parents=True)
            library = Library(home)
            # a stdlib of its own: the shipped library is the repository's own skills directory,
            # and a test must never write into it
            library.stdlib = tmp / "stdlib"
            (library.stdlib / "demo").mkdir(parents=True, exist_ok=True)
            (library.stdlib / "demo" / "SKILL.md").write_text("---\nname: demo\n---\nhello\n")
            (tmp / "SECRET.txt").write_text("not a skill\n")
            with self.assertRaises(SkillError):
                library.fork("demo", None, "../../SECRET.txt")
            self.assertFalse((home.root / "SECRET.txt").exists(),
                             "a file outside the library was copied into the instance")
            self.assertFalse((home.root / "skills" / "SECRET.txt").exists(),
                             "a file outside the library was copied into the instance")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class AWriterWithNoCommandIsNotReachable(unittest.TestCase):
    """A state the kernel can reach but no operator can is a state nobody can leave.

    THE DEFECT. `variation.retire(k, key, why)` is the ONLY writer of a shortfall's `retired`
    state -- `_experiment_due` has always opened with `if row["state"] == SHORTFALL_RETIRED`, and
    `record`/`link_experiment`/`open_trial` write `open` and `experimented` and nothing else. But no
    command called it: the census of `variation.retire` across `holon/`, `tests/` and `adapters/`
    returned one hit, and it was the test. So the `retired` state was unreachable in production,
    a shortfall whose breach had since been fixed stayed `open` forever, `record` bumped its
    `occurrences` on every cadence tick, and `unexperimented` counted it as permanent debt.
    MEASURED LIVE 2026-11-25: 582 stated shortfalls, 0 experiments, and no state any of them could
    leave.

    The writer existed; the DOOR did not. The behavioural half -- that the door reaches the writer
    -- lives beside the writer, in `tests/test_variation.py::test_variation_retire_reaches_a_state`.
    """

    def test_retiring_a_shortfall_is_reachable_from_the_command_line(self):
        import holon.cli as cli
        paths = {c.path for c in cli.REGISTRY}
        self.assertIn(("variation", "retire"), paths,
                      "the `retired` state's only writer has no command: a shortfall whose breach "
                      "is fixed cannot leave `open`, and the debt grows on every tick")

    def test_the_command_declares_its_actor_class(self):
        """Law 8: every command declares its actor class. Retiring a shortfall is a Chair call --
        it says a breach is gone, and only the Chair can say that."""
        import holon.cli as cli
        cmd = next(c for c in cli.REGISTRY if c.path == ("variation", "retire"))
        self.assertEqual("chair", cmd.actor,
                         "retiring a shortfall is the Chair's call, not a body's")


class AReaderWithNoSurfaceIsNotASurface(unittest.TestCase):
    """A public reader whose docstring calls itself "the read surface's payload", read by nothing.

    THE DEFECT. `variation.readers.reading(k)` returns the ledger's counts AND the `unmeasured` list
    -- "each entry names a source and why it has no number, so a reader can tell an empty ledger
    from a blind sensor". Its only callers were tests: the census of `readers.reading` across
    `holon/`, `tests/` and `adapters/` returned the module and the suite, and no surface. It is also
    the last remaining production path that pays `collect()`'s capability-root walk -- measured at
    **0.861 s**, against `brief()`'s 0.004 s.

    THE ROW IS WIRING, NOT DELETING, BECAUSE A1 MEASURED WHY. The exploration-debt reading was
    wrong in BOTH directions for eight days and nothing said so: 390 rows no source stated any more,
    655 stated today that were never recorded, and two of six sources that had never once produced
    a row. The one reader that COULD have named the blind sources was the one with no surface. A
    reader that cannot be asked cannot be missed, but it also cannot help.

    So the command exists, and it prints `unmeasured` -- which is the whole reason the reader was
    written. Deleting it would have removed the only place the sensor's blindness could be SEEN.
    """

    def test_the_reading_is_reachable_from_the_command_line(self):
        import holon.cli as cli
        paths = {c.path for c in cli.REGISTRY}
        self.assertIn(("variation", "reading"), paths,
                      "the only reader that names a blind source has no surface: the sensor's "
                      "failure modes are the thing A1 could not see")

    def test_the_command_declares_its_actor_class(self):
        import holon.cli as cli
        cmd = next(c for c in cli.REGISTRY if c.path == ("variation", "reading"))
        self.assertIn(cmd.actor, ("any", "chair"),
                      f"reading the ledger is a reading, not a mutation: {cmd.actor!r}")



if __name__ == "__main__":
    unittest.main()
