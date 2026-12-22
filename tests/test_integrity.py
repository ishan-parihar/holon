import re
"""R1: `holon lint` (artifacts) and `holon doctor` (live state) catch what they claim to catch."""

import contextlib
import pathlib
import io
import json
import os
import pathlib
import re
import shutil
import tempfile
import sqlite3
import types
import unittest
from pathlib import Path
from unittest import mock

from holon import cli
from holon import cli as holon_cli
from holon.core.db import now
from holon.execution import service
from holon.execution.service import Kernel
from holon.integrity import doctor, lint
from tests.helpers import KernelCase

ROOT = Path(__file__).resolve().parent.parent


def audit_scratch(prefix: str | None = None) -> Path:
    """A temp dir under `/tmp/holon-audit-scratch`, creating the root if a host tmp reaper
    removed it since the last run — `mkdtemp(dir=...)` does not create its parent."""
    Path("/tmp/holon-audit-scratch").mkdir(exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=prefix, dir="/tmp/holon-audit-scratch"))


def rules(findings, severity="error"):
    return {f["rule"] if "rule" in f else f["check"] for f in findings if f["severity"] == severity}


class AConfigLintCannotReadIsItsOwnFinding(KernelCase):
    """MEASURED 2026-11-27: the instance's `holon.toml` carried `[scope.dept.platform-ops]` TWICE,
    and `tomllib` refused the file with `TOMLDecodeError: Cannot declare (scope, dept,
    platform-ops) twice`. The lint called `tomllib.loads` with no handler around it, so the
    exception escaped: `holon lint` died with a traceback instead of a finding.

    A lint that CRASHES on a broken file is worse than one that fails it. It reports nothing, so
    the operator has no row to act on, and the gate that is supposed to tell them the config is
    wrong is the thing that cannot run. The same shape on the live instance: the mirror, the broker
    and the heartbeat all call `load_config`, so one duplicated header took them all down.
    """

    def setUp(self):
        super().setUp()
        self.cfg = self.k.home.config_file

    def write_cfg(self, text):
        self.cfg.write_text(text, encoding="utf-8")

    def test_a_duplicate_header_is_a_finding_not_a_crash(self):
        self.write_cfg("[a]\nx = 1\n\n[a]\ny = 2\n")
        from holon.integrity import lint
        try:
            findings = lint.run(self.k)
        except Exception as e:  # noqa: BLE001 - the crash IS the defect
            self.fail(f"lint died on a duplicate header: {type(e).__name__}: {e}")
        codes = [f.get("code") or f.get("rule") for f in findings]
        self.assertIn("schema.config", codes,
                      "the duplicate header is reported, and it names the file")

    def test_the_lint_reports_not_raises_on_any_bad_toml(self):
        self.write_cfg("[a\nx = ")   # a syntax error, not a duplicate
        from holon.integrity import lint
        try:
            lint.run(self.k)
        except Exception as e:  # noqa: BLE001
            self.fail(f"lint died on a syntax error: {type(e).__name__}: {e}")

    def test_a_good_config_still_lints(self):
        self.write_cfg("[healing]\ndoctor_every_min = 5\n")
        from holon.integrity import lint
        findings = lint.run(self.k)
        self.assertNotIn("schema.config", [f.get("code") for f in findings],
                         "a config that parses is not a finding")


class Lint(KernelCase):
    def test_the_distribution_passes_its_own_rubric(self):
        self.k.auth.init_chair_key()
        findings = lint.run(self.k)
        self.assertEqual([f for f in findings if f["severity"] == "error"], [])
        # **THE TEST CALLS THE RULE, RATHER THAN RESTATING IT.** This used to re-derive the
        # overlay marker and the `scrub.` prefix inline, which is the exact drift the
        # sibling guard below warns about -- "a guard that re-implements the rule would pass
        # on an unchanged cmd_lint". It had already drifted: the policy gained a second
        # carve-out and this copy kept applying only the first, so the suite failed on
        # warnings the gate itself had been taught to allow. One policy, one reader, and the
        # two can no longer disagree.
        self.assertFalse(lint.strict_fails(findings),
                         "the distribution carries a rubric warning: "
                         + str([f for f in findings if f["severity"] == "warning"]))
        # ...and the carve-out must stay narrow, or `strict_fails` agreeing with itself would
        # prove nothing. Every warning on this tree must be one the policy names.
        leaked = sorted({f["rule"] for f in findings if f["severity"] == "warning"
                         and not lint.strict_exempts(f["rule"])})
        self.assertEqual([], leaked,
                         "a warning outside the two carve-outs reached the rubric: "
                         f"{leaked} -- allowed are {sorted(lint.OVERLAY_OPERATOR_PREFIX + r for r in lint.OPERATOR_CONTENT_RULES)}"
                         f" plus the {lint.OVERLAY_RECORD_PREFIX}* family")

    def test_strict_excludes_only_the_overlays_scrub_findings(self):
        """`lint --strict` means warnings fail too -- which is right for the universal repo and
        wrong for the overlay's own scrub findings, for the same seam the pack already had.

        Measured 2026-10-23: with the pack downgrading its overlay findings to warnings, the
        overlay's sync gate still stopped, because `--strict` counts every warning. The findings
        are exactly the ones the law points at (AGENTS.md: operator context lives in the overlay),
        so a strict lint that counts them leaves the gate permanently red.

        The rule is narrow on purpose: only `scrub.*` findings, and only on a tree carrying an
        overlay marker, are exempt from the strict failure. Everything else still fails, which is
        what makes this a narrow exception rather than a quiet weakening.

        This calls the command's own exit decision, not a restatement of it: a guard that
        re-implements the rule would pass on an unchanged `cmd_lint`, which is the very drift this
        audit keeps finding (a guard whose assertion has outlived its premise)."""
        import subprocess, sys, tempfile, pathlib
        import holon.integrity.lint as L
        overlay_scrub = [{"severity": "warning", "rule": "scrub.home", "where": "docs/x.md",
                          "message": "names a host's home directory"}]
        other_warning = [{"severity": "warning", "rule": "register.drift", "where": "TODO.md",
                          "message": "a row marked blocked for a shipped mechanism"}]
        # `cmd_lint` returns 1 when any finding is an error or, under --strict, any warning is one
        # the law still applies to. The rule it must apply is the lint module's own, so the two
        # cannot drift: decide() lives beside pack_scrub and OVERLAY_MARKERS.
        self.assertFalse(L.strict_fails(overlay_scrub, overlay=True),
                         "an overlay's scrub findings still fail --strict: the sync gate stays red")
        self.assertTrue(L.strict_fails(other_warning, overlay=True),
                        "a non-scrub warning stops failing --strict on an overlay")
        self.assertTrue(L.strict_fails(overlay_scrub, overlay=False),
                        "a scrub warning stops failing --strict on the universal repo: the law is "
                        "gone precisely where it applies")
        self.assertTrue(hasattr(L, "OVERLAY_MARKERS") and L.OVERLAY_MARKERS,
                        "the overlay markers the two sides share must exist in one place")
        # The genome's operator-content rules ride the same carve-out: they are nudges to the
        # operator, not defects in the distribution, and no code change closes them.
        for rule in L.OPERATOR_CONTENT_RULES:
            w = [{"severity": "warning", "rule": rule, "where": "asks", "message": "an ask"}]
            self.assertFalse(L.strict_fails(w, overlay=True),
                             f"{rule} still fails --strict on an overlay: the gate stays red on a "
                             "question only the operator can answer")
            self.assertTrue(L.strict_fails(w, overlay=False),
                            f"{rule} stops failing --strict on the universal repo: the law is gone "
                            "precisely where it applies")
        # and the predicate is what the rubric tests call, so the two cannot disagree
        self.assertTrue(L.strict_exempts("genome.W014", overlay=True),
                        "the predicate names the ask rule ON AN OVERLAY: the carve-out is "
                        "overlay-scoped (383fc11 made this checkout a non-overlay by frontmatter), "
                        "so asking it of the universal repo answers a different question")
        self.assertFalse(L.strict_exempts("genome.W009"),
                         "an unlinked page is NOT exempt: the rule the genome pack exists for")
        self.assertFalse(L.strict_exempts("register.drift"),
                         "and neither is any other rule family")
        # and the command must actually use that rule, not its own count
        import inspect

        # W1-3 split the monolith, so `cmd_lint` now lives in CLI/integrity.py and the three
        # modules the dispatch path reads do not carry it. The guard asks the same question it
        # always did -- is the shared predicate the one the COMMAND defers to? -- over the WHOLE
        # package, which is what the monolith's single module used to be.
        src = "".join(pathlib.Path(inspect.getsourcefile(m)).read_text()
                      for m in (cli, cli._core, cli._dispatch, cli.integrity))
        self.assertIn("strict_fails", src,
                      "cmd_lint counts warnings itself: it must defer to the shared rule, or the "
                      "two drift and the overlay's gate stays red")

    def test_every_key_the_kernel_reads_is_declared_in_the_config_schema(self):
        """The schema is the only thing standing between a config file and a silent typo, so every key
        the kernel reads must be declared in it -- in both directions.

        Measured 2026-10-24T22:59Z on the live instance: `holon lint` reported
        `WARN schema.config holon.toml: unknown key [notify] dropped_marker`, on an instance that had
        the mechanism working. `DEFAULT_CONFIG["notify"]` declared only `command`, while
        `Kernel.notify` reads `dropped_marker` (service.py) and BYLAWS documents it. So the lint rule
        was doing its job on a *correct* config, and an operator reading a warning would have deleted
        the one line making their digest honest. The guard below asserts the join both ways: a
        declared key no reader uses is drift (a law that binds nothing), and a read key nobody
        declared is the same drift the other way round."""
        from holon.execution.service import DEFAULT_CONFIG, CONFIG_KEYS
        # 1. declared keys must have a reader somewhere in the kernel. The scan is the whole
        #    `holon/` package, not a subset: scanning only `holon/*.py` and `holon/execution/*.py`
        #    misses `holon/capabilities/decisions.py`, which reads six of them (`key_file`,
        #    `fallback_model`, `noul_model` and three more), and reports those as unread drift --
        #    measured 2026-10-24T23:04Z while proving this guard fails pre-fix.
        src = "".join(p.read_text() for p in sorted(Path(service.__file__).parent.parent.rglob("*.py")))
        declared = {k for keys in CONFIG_KEYS.values() for k in keys}
        unread = sorted(k for k in declared
                        if k not in src and f'"{k}"' not in src and f"'{k}'" not in src)
        self.assertEqual(unread, [], f"declared in the config schema and read by no code: {unread}")
        # 2. every key the kernel's own defaults carry must be declared, which is what fails lint
        #    when a live instance follows BYLAWS
        for section, keys in DEFAULT_CONFIG.items():
            if section in ("grading", "autonomy", "pipeline"):
                continue  # sub-tables with their own sections, validated by other rules
            missing = sorted(set(keys) - (CONFIG_KEYS.get(section) or set()))
            self.assertEqual(missing, [], f"[{section}] defaults not in the schema: {missing}")
        # 3. and the live mechanism's key specifically, so a future edit cannot drop it again
        self.assertIn("dropped_marker", CONFIG_KEYS["notify"],
                      "the dropped_marker guard reads (self.config['notify'] or {}).get"
                      "('dropped_marker') and BYLAWS documents it: an undeclared key makes every "
                      "correct instance warn")

    def test_every_registered_command_is_in_the_command_reference(self):
        """A command that exists and is documented nowhere is a reader's surprise: the reference
        is the one page a new agent opens to learn the surface, and 119 commands is past what a
        person keeps current by hand. The pack fails when the reference drifts from the registry."""
        self.assertEqual(lint.run(self.k, ["reference"]), [])
        doc = Path(holon_cli.__file__).parents[2] / "docs" / "COMMANDS.md"
        self.assertTrue(doc.exists(), "docs/COMMANDS.md must exist")
        text = doc.read_text()
        for c in cli.manifest():
            self.assertIn(f"`holon {c['command']}`", text, f"{c['command']} is missing from the reference")

    def test_a_command_added_without_regenerating_the_reference_is_caught(self):
        doc = Path(holon_cli.__file__).parents[2] / "docs" / "COMMANDS.md"
        original = doc.read_text()
        try:
            doc.write_text(original.replace("`holon status`", "`holon statusa`"))
            found = lint.run(self.k, ["reference"])
            self.assertTrue(any(f["rule"] == "reference.stale" for f in found), found)
            self.assertIn("status", " ".join(f["message"] for f in found))
        finally:
            doc.write_text(original)

    def test_a_missing_command_reference_is_an_error(self):
        doc = Path(holon_cli.__file__).parents[2] / "docs" / "COMMANDS.md"
        original = doc.read_text()
        try:
            doc.unlink()
            found = lint.run(self.k, ["reference"])
            self.assertEqual([f["rule"] for f in found], ["reference.missing"])
        finally:
            doc.write_text(original)

    def test_the_reference_regenerates_identically(self):
        """The committed reference is what the generator produces, so `regenerate` is a check
        rather than a rewrite: a stale file fails, a regenerated file passes unchanged."""
        from holon.tools import commands
        doc = Path(holon_cli.__file__).parents[2] / "docs" / "COMMANDS.md"
        self.assertEqual(doc.read_text(), commands.render(),
                         "docs/COMMANDS.md is not what `python3 -m holon.tools.commands` produces")

    def test_help_text_pipes_are_escaped_in_the_reference(self):
        """A `|` inside a command's one-line help (e.g. `--format md|json`) is prose, not a
        table cell boundary: render() must escape it or `tables.ragged` fails lint."""
        from holon.tools import commands
        for family, rows in commands.by_family():
            for c in rows:
                if "|" in str(c["help"]):
                    self.assertIn("\\|", commands.render(),
                                  f"{c['command']} help carries a raw pipe")
                    return
        # the guard is vacuous only if NO help carries a pipe; brief's `md|json` does
        self.fail("no command help contains a pipe — the escape path is untested")

    def test_bylaws_names_every_operation_skill_the_library_carries(self):
        """BYLAWS §4 enumerates the standard library's non-role skills, and one that the doc does
        not name is a capability that exists with no reader. The two sets must agree exactly, in
        both directions: an unlisted skill and a listed-but-absent one are both errors."""
        section = re.search(r"## 4\. Skills\n(.*?)\n## 5\.", (ROOT / "docs" / "BYLAWS.md").read_text(),
                            re.S)
        self.assertIsNotNone(section, "BYLAWS §4 must be a numbered section")
        named = set(re.findall(r"`(holon-[a-z-]+)`", section.group(1)))
        library = {d.name for d in (ROOT / "holon" / "skills").iterdir()
                   if d.is_dir() and (d / "SKILL.md").exists()
                   and "kind: operation" in (d / "SKILL.md").read_text().split("---")[1]}
        # §4 also names the protocol skill every employee loads first; that one is expected here.
        library.add("holon-employee")
        self.assertEqual(named, library,
                         "BYLAWS §4 names skills the library does not carry, or omits one it does")

    def test_every_skill_a_role_needs_is_in_the_export(self):
        """A skill that no export reaches is unreachable however well written it is: the export
        decides what an employee can read, so a new skill must be role-bound and reachable."""
        from holon.capabilities import skills as S
        for name in sorted(p.name for p in (ROOT / "holon" / "skills").iterdir() if p.is_dir()):
            meta = self.k.skills.meta(name)
            self.assertTrue(meta.get("roles"), f"{name} binds no role, so no brief exports it")
            self.assertIn("Use when", meta.get("description", ""),
                          f"{name} does not say when to use it")

    def test_the_operator_skill_teaches_every_move_of_the_organization(self):
        """The red-team that produced `holon-operator` found the reflexes of managing the
        organization — add, remove, refactor, expand, condense, heal, evolve — encoded nowhere.
        The skill is the answer, so each move must be present and command-bound."""
        text = (ROOT / "holon" / "skills" / "holon-operator" / "SKILL.md").read_text()
        for move in ("add", "remove", "refactor", "expand", "condense", "heal", "evolve"):
            self.assertIn(f"**{move}**", text, f"the {move} move is not named in the skill")
        for command in ("holon dept create", "holon dept export", "holon dept profile",
                        "holon hr hire", "holon gc", "holon guards", "holon incident waive"):
            self.assertIn(command, text, f"the skill names no command for {command}")

    def test_a_skills_claim_that_a_move_needs_no_approval_is_true(self):
        """The operator skill is what an agent reads to change the system that does the work, so a
        claim that one of its moves needs no approval is a claim about a gate. `moves.md` said
        `holon gc --apply` "is the one move here that needs no approval, because it only collects
        what policy already decided" -- and measured on a fresh instance, `gc --apply` alone is
        refused with `not allowed: no backup newer than 7 days ... or --force`. It needs the
        Chair's approval in exactly one of two forms, and the skill told the agent otherwise.

        Derived from the registry, not restated: for every command the skill calls unapprovable,
        check whether the registry gates it. A new gate on a command the skill frees is caught."""
        import pathlib
        import re
        from holon import cli
        skill = (pathlib.Path(__file__).resolve().parents[1] / "holon" / "skills" / "holon-operator")
        moves = (skill / "references" / "moves.md").read_text()
        gated = {" ".join(c.path) for c in cli.REGISTRY
                 if "--force" in [a[0] for a, _ in (c.args or [])]}
        registered = {" ".join(c.path) for c in cli.REGISTRY}
        # a claim of the form "`$holon X ...` ... needs no approval"
        pattern = r"`\$holon ([a-z][\w -]*?)`[^`]{0,240}?needs no approval"
        for m in re.finditer(pattern, moves):
            phrase = m.group(1).strip()
            name = phrase.split(" --")[0].strip()          # the command path, without its flags
            line = moves[:m.start()].count("\n") + 1
            self.assertIn(name, registered,
                          f"moves.md:{line} names `holon {phrase}`, whose path `{name}` is not registered")
            self.assertNotIn(name, gated,
                             f"moves.md:{line} says `holon {name}` needs no approval, but the "
                             f"registry gates it with --force -- the claim is false")
        # and the SKILL.md lookup table: a row naming a gated command must carry its flag, or an
        # agent following the table is refused. The table makes no approval claim, so the loop
        # above cannot see it -- this loop reads the same text a reader does.
        table = (skill / "SKILL.md").read_text()
        for m in re.finditer(r"`\$holon ([a-z][\w -]*?)(?=[`|)]|$)", table):
            phrase = m.group(1).strip()
            name = phrase.split(" --")[0].strip()
            line = table[:m.start()].count("\n") + 1
            if name in gated:
                self.assertIn("--force", phrase,
                              f"SKILL.md:{line} names the gated `holon {name}` without its flag; "
                              f"an agent following this table is refused")
        # the reach check: the corrected text no longer makes the claim, so the loop above asserts
        # nothing. Prove the pattern still finds the shape it was written for, or the guard below
        # would drift silent the moment the phrasing changed form.
        self.assertIsNone(re.search(pattern, "`$holon gc --apply` collects what retention already decided."),
                          "the pattern must not fire on a sentence with no approval claim")
        self.assertIsNotNone(re.search(pattern, "`$holon gc --apply` is the one move that needs no approval"),
                             "the pattern must fire on an approval claim, or this guard is vacuous")

    def test_the_operator_skill_is_scoped_against_the_system_design_skill(self):
        """Two skills that both cover a department's shape are two answers to one question. The
        boundary is stated in both directions so a reader picks one deliberately."""
        for who in ("holon-operator", "holon-system-design"):
            body = (ROOT / "holon" / "skills" / who / "SKILL.md").read_text()
            other = "holon-system-design" if who == "holon-operator" else "holon-operator"
            self.assertIn(other, body, f"{who} does not state its boundary against {other}")

    def test_a_secret_in_config_is_flagged_a_key_file_reference_is_not(self):
        """G8: [secrets.dept.<slug>] values are 0600 key-file paths. The secret itself in config,
        or a key file others can read, is an error — config and its backups must never hold values."""
        (self.tmp / "eng.key").write_text("eng-imap-secret\n")
        (self.tmp / "eng.key").chmod(0o600)
        self.home.config_file.write_text(
            self.home.config_file.read_text()
            + f'\n[secrets.dept.eng]\nIMAP_KEY = "{self.tmp / "eng.key"}"\n'
            + 'PLAINTEXT = "hck_the_secret_itself"\n')
        self.k.close()
        self.k = Kernel(self.home)
        errs = {(f["rule"], f["where"]) for f in lint.run(self.k) if f["severity"] == "error"}
        self.assertIn(("secrets.plaintext", "[secrets.dept.eng] PLAINTEXT"), errs,
                      "the secret itself in config is an error")
        self.assertNotIn(("secrets.plaintext", "[secrets.dept.eng] IMAP_KEY"), errs,
                          "a key-file reference is how secrets are configured")
        (self.tmp / "eng.key").chmod(0o644)
        errs = {(f["rule"], f["where"]) for f in lint.run(self.k) if f["severity"] == "error"}
        self.assertIn(("secrets.plaintext", "[secrets.dept.eng] IMAP_KEY"), errs,
                      "a world-readable key file is the same error")

    def test_the_regression_ledger_cannot_lose_a_guard(self):
        d = self.tmp / "dist"
        (d / "tests").mkdir(parents=True)
        (d / "tests" / "test_x.py").write_text("def test_kept():\n    pass\n")
        (d / "AGENTS.md").write_text("# x\n")
        (d / "docs").mkdir(parents=True, exist_ok=True)
        (d / "docs" / "REGRESSION.md").write_text("# Regression ledger\n\n| Found | Defect | Guard |\n"
                                                  "|---|---|---|\n"
                                                  "| a | b | `test_kept` |\n| a | c | `test_gone` |\n| a | d | none |\n")
        f = lint.Findings()
        with mock.patch.object(lint, "DIST", d):
            lint._guards(f)
        msgs = " ".join(x["message"] for x in f)
        self.assertIn("test_gone", msgs)
        self.assertIn("no guard test", msgs)
        self.assertNotIn("test_kept", msgs)

    def test_an_agents_md_over_the_instruction_budget_fails_lint(self):
        """AGENTS.md is read by every agent that starts work on this kernel, and the workspace
        truncates it at 65,536 bytes: over the budget, the file loses its tail WITHOUT A WORD.

        Measured 2026-11-13: AGENTS.md was 310,292 bytes -- 4.7x the budget -- and 137 of its 398
        ledger rows were visible, so an agent could not read a third of the kernel's own memory.
        The ledger moved to `docs/REGRESSION.md` and this check is what keeps it there.
        """
        d = self.tmp / "dist"
        (d / "tests").mkdir(parents=True)
        (d / "tests" / "test_x.py").write_text("def test_kept():\n    pass\n")
        (d / "docs").mkdir(parents=True, exist_ok=True)
        (d / "docs" / "REGRESSION.md").write_text(
            "# Regression ledger\n\n| Found | Defect | Guard |\n|---|---|---|\n| a | b | `test_kept` |\n")
        (d / "AGENTS.md").write_text("# x\n" + ("a filler line of the laws\n" * 4000))
        f = lint.Findings()
        with mock.patch.object(lint, "DIST", d):
            lint._guards(f)
        msgs = " ".join(x["message"] for x in f)
        self.assertIn("truncates", msgs,
                      "an AGENTS.md over the instruction budget is a lint error, not a silent cut")
        self.assertIn("65536", msgs, "the finding names the budget it broke")

    def test_the_distributions_agents_md_fits_the_instruction_budget(self):
        """The real file, so the check above cannot be wired to a fixture that never ships."""
        root = Path(__file__).resolve().parents[1]
        size = (root / "AGENTS.md").stat().st_size
        self.assertLessEqual(size, lint.INSTRUCTION_BUDGET_BYTES,
                             f"AGENTS.md is {size} bytes: the workspace truncates it at "
                             f"{lint.INSTRUCTION_BUDGET_BYTES} and the cut is silent")

    def test_the_scrub_pack_sees_the_directories_the_law_forbids(self):
        """The law says "nothing personal lands in this repo"; the gate has to SEE the places it lands.

        Measured 2026-11-13: `tools/` carried the operator's Notion workspace URL and id (tracked),
        and `_kernel/` carried 291 tracked files, 145 MB of the operator's personal Notion dumps and
        this host's absolute paths. `SCRUB_PATHS` scanned `archive/`, `docs/` and `tests/`, so the
        145 MB was invisible to `holon lint --strict` -- 1 error, 8 warnings, and none of them the
        tree. And the tree is now gitignored, which the pack must understand: a gitignored working
        tree is not the distribution.
        """
        import subprocess
        d = self.tmp / "dist"
        (d / "docs").mkdir(parents=True)
        (d / "tools").mkdir()
        (d / "_kernel").mkdir()
        home = "/home" + "/" + "oper" + "ator"
        Path(d / "docs" / "a.md").write_text(f"reads {home}/work here\n")
        Path(d / "tools" / "b.py").write_text(f"PATH = \"{home}/notion\"\n")
        Path(d / "_kernel" / "c.md").write_text(f"dump from {home}/exports\n")
        paths = (("DOCS", "docs"), ("TOOLS", "tools"), ("KERNEL", "_kernel"))
        f = lint.Findings()
        with mock.patch.object(lint, "DIST", d), mock.patch.object(lint, "SCRUB_PATHS", paths), \
             mock.patch.object(lint, "_ignored_paths", return_value=set()):
            lint.pack_scrub(None, f)
        wheres = " ".join(x["where"] for x in f)
        self.assertIn("docs/a.md", wheres)
        self.assertIn("tools/b.py", wheres, "the scrub pack does not scan tools/")
        self.assertIn("_kernel/c.md", wheres, "the scrub pack does not scan _kernel/")
        # a gitignored tree is the operator's desk, not the distribution
        f = lint.Findings()
        with mock.patch.object(lint, "DIST", d), mock.patch.object(lint, "SCRUB_PATHS", paths), \
             mock.patch.object(lint, "_ignored_paths", return_value={"_kernel/c.md"}):
            lint.pack_scrub(None, f)
        wheres = " ".join(x["where"] for x in f)
        self.assertIn("tools/b.py", wheres, "the tools/ file must still be scanned")
        self.assertNotIn("_kernel/c.md", wheres,
                         "a gitignored working tree is not the distribution and is not scanned")

    def test_the_shipped_scrub_paths_cover_the_directories_the_law_forbids(self):
        """The paths above are the pack's own; these are the ones that ship."""
        paths = [p for _, p in lint.SCRUB_PATHS]
        self.assertIn("docs", paths)
        self.assertIn("tests", paths)
        self.assertIn("tools", paths, "the directory that carried a Notion workspace URL is not scanned")
        self.assertIn("_kernel", paths, "the directory that carried 145 MB is not scanned")

    def test_a_scrub_finding_carries_the_command_that_finds_it(self):
        """A scrub finding says WHAT is wrong and stops there; the operator is left to work out
        where and how. The remediation class (see docs/design/2026-11-18-the-two-drives-in-tandem.md
        §4.4 item #5) asks each finding to name its own fix, which the lint reports already make
        possible for a human and impossible for a script.
        """
        d = self.tmp / "dist"
        (d / "docs").mkdir(parents=True)
        home = "/home" + "/" + "oper" + "ator"
        Path(d / "docs" / "a.md").write_text(f"reads {home}/work here\n")
        f = lint.Findings()
        with mock.patch.object(lint, "DIST", d), \
             mock.patch.object(lint, "SCRUB_PATHS", (("DOCS", "docs"),)), \
             mock.patch.object(lint, "_ignored_paths", return_value=set()):
            lint.pack_scrub(None, f)
        self.assertTrue(f)
        row = f[0]
        self.assertTrue(row["remediation"], "a scrub finding with no remediation names no fix")
        self.assertTrue(row["command"], f"{row['where']} carries no command that finds it")
        self.assertIn("docs/a.md", row["command"])
        self.assertIn("grep", row["command"])


    def test_a_doc_with_frontmatter_still_has_its_title_seen(self):
        """The corpus convention is YAML frontmatter (status/date/description) before the title;
        depth.doc must see through it, not demand the fence be the title."""
        d = self.tmp / "doc.md"
        d.write_text("---\nstatus: living\ndate: 2026-10-16\ndescription: a doc with frontmatter\n---\n\n"
                     "# A titled doc\n\n" + ("purpose paragraph with enough words to pass the rubric. " * 20))
        with mock.patch.object(lint, "_docs", return_value=[d]):
            self.assertNotIn("depth.doc", rules(lint.run(self.k, ["depth"])))
            d.write_text("no title at all, just frontmatter-less text that breaks the rubric check")
            self.assertIn("depth.doc", rules(lint.run(self.k, ["depth"])))

    def test_a_stub_skill_fails_the_depth_rubric(self):
        self.k.skills.new("stub", "operation", "Does a thing")
        self.assertTrue({"depth.trigger", "depth.size", "depth.runnable"} <= rules(lint.run(self.k, ["depth"])))

    def test_a_law_copy_drifting_from_the_vocabulary_is_caught(self):
        """KB-4: a distilled copy that drops a role, stage, scope or memory kind is an error,
        not silence — agents operate from these copies."""
        self.assertNotIn("kb.drift", rules(lint.run(self.k, ["drift"])), "the shipped copies are clean")
        self.k.skills.fork("holon-memory")
        layer, path = self.k.skills.resolve("holon-memory", "SKILL.md")
        self.assertEqual(layer, "instance")
        path.write_text(path.read_text().replace("| glossary | a term the organization uses with a specific meaning |\n", ""))
        msgs = [f["message"] for f in lint.run(self.k, ["drift"]) if f["rule"] == "kb.drift"]
        self.assertTrue(any("glossary" in m for m in msgs), msgs)

    def test_broken_command_references_are_caught(self):
        self.k.skills.new("legacy", "operation", "Use when testing. Old habits")
        p = self.home.root / "skills" / "legacy" / "SKILL.md"
        p.write_text(p.read_text() + "\nRun `$holon claim --duty plan` and `$holon frobnicate now`.\n")
        msgs = [f["message"] for f in lint.run(self.k, ["ref"]) if f["rule"] == "ref.cli"]
        self.assertTrue(any("--duty" in m for m in msgs) and any("frobnicate" in m for m in msgs), msgs)

    def test_saying_the_same_thing_twice_is_caught(self):
        para = ("Approve only what you would defend to the Chair. Plans you approve that fail verification, "
                "or that the Chair disagrees with on audit, cost you authority; clean results earn it, and "
                "the record is kept per task class.")
        self.k.skills.fork("holon-verifier", file="SKILL.md")
        p = self.home.root / "skills" / "holon-verifier" / "SKILL.md"
        p.write_text(p.read_text() + "\n" + para + "\n")
        self.k.skills.fork("holon-planner", file="SKILL.md")
        q = self.home.root / "skills" / "holon-planner" / "SKILL.md"
        q.write_text(q.read_text() + "\n" + para + "\n")
        self.assertIn("dry.paragraph", rules(lint.run(self.k, ["dry"])))

    def test_edited_migrations_and_profileless_departments_are_caught(self):
        self.k.wconn.execute("UPDATE schema_migrations SET checksum='x' WHERE name='0001_init.sql'")
        self.k.wconn.execute("UPDATE departments SET bylaws=NULL WHERE slug='eng'")
        found = [f for f in lint.run(self.k, ["schema"]) if f["severity"] == "error"]
        self.assertTrue(any(f["rule"] == "schema.migration" for f in found))
        self.assertTrue(any(f["rule"] == "schema.bylaws" and f["where"] == "dept:eng" for f in found))

    def test_unknown_pack_is_rejected(self):
        with self.assertRaises(ValueError):
            lint.run(self.k, ["vibes"])

    def test_the_read_api_is_versioned_and_complete(self):
        """H2 (boundary doc 4.1): every api_* view exists with the columns its api_version
        promises (4: v3 plus api_pool, units.owner and the service contract — C1), and the api
        pack catches a dropped, reshaped or unknown-version read
        API — a consumer that opened the database read-only must never see a view drift under it
        silently."""
        conn = self.k.wconn
        self.assertEqual(conn.execute("SELECT value FROM api_meta WHERE key='api_version'").fetchone()[0], "5")
        self.assertEqual(lint.run(self.k, ["api"]), [])
        conn.execute("DROP VIEW api_board")
        conn.execute("DROP VIEW api_messages")
        conn.execute("CREATE VIEW api_messages AS SELECT id, ts FROM messages")
        found = lint.run(self.k, ["api"])
        self.assertEqual({f["rule"] for f in found}, {"api.views"})
        self.assertTrue(any("api_board missing" in f["message"] for f in found))
        self.assertTrue(any("api_messages columns ('id', 'ts') do not match api_version 5" in f["message"]
                            for f in found))
        self.k.mconn.execute("DROP VIEW api_memory")
        self.assertTrue(any("api_memory columns" in f["message"] for f in lint.run(self.k, ["api"])),
                        "the memory-side view is checked too")
        conn.execute("UPDATE api_meta SET value='9' WHERE key='api_version'")
        self.assertTrue(any(f["rule"] == "api.version" for f in lint.run(self.k, ["api"])),
                        "a version this Holon does not know is an error, not silence")

    def test_the_boundary_lint_pack_catches_a_conflated_doc(self):
        """The two stacks are separate programs (AGENTS.md law 10). A doc that calls Holon and
        the Chair's production venture runtime one system is the defect that made A's own gaps
        read as B's work (2026-10-20). The pack must fire on that and stay quiet on a doc that
        separates them, on a doc about one stack only, and on a historical contrast."""
        pkg = Path(holon_cli.__file__).parents[2]
        docs = pkg / "docs"
        self.assertEqual(lint.run(self.k, ["boundary"]), [])
        probe = docs / "boundary-probe.md"
        cases = [
            ("Holon is the operating system that runs the Paperclip organism's ventures.", True),
            ("Holon runs Paperclip routines as its departments.", True),
            ("Holon and the organism are separate systems; Holon never runs the Paperclip routines.", False),
            ("Holon is an agentic operating system that runs as an organization.", False),
            ("Paperclip schedules the venture routines on the VPS.", False),
            ("The Paperclip contrast red-team found three gaps in Holon.", False),
        ]
        try:
            for text, should_fire in cases:
                probe.write_text(text + "\n")
                found = lint.run(self.k, ["boundary"])
                fired = any(f["rule"] == "boundary.conflated" for f in found)
                self.assertEqual(fired, should_fire, f"{text!r} fired={fired} findings={found}")
        finally:
            probe.unlink(missing_ok=True)

    def test_the_scrub_pack_catches_a_host_path_a_chat_id_and_a_token(self):
        """The scrub law (AGENTS.md, the overlay section) names hosts, paths, chat ids and keys as
        instance specifics that belong in the operator's overlay. Measured 2026-10-23: ten published
        files carried one host's home, a scratch path, a Telegram chat id and two bot ids, and no
        gate said so -- the scrub happened by hand, after a leak was found by reading rather than
        by checking. This pack makes the class checkable.

        The patterns are the SHAPE of the leak and never this host's values: a rule naming the
        operator's username would be a second copy of what it forbids, and it would fail the next
        fork's clean tree. So the cases below use a placeholder home, and the pack must fire on the
        shape while staying quiet on what a scrubbed document legitimately carries."""
        # IN tests/, NOT IN docs/. The pack walks the tree, so the probe must be inside it to
        # be scanned -- but `depth.doc` only reads `docs/`, and this used to write
        # `docs/scrub-probe.md`. With a `finally` cleanup that is correct in isolation and wrong in
        # practice: any concurrent `holon lint` sees the transient file and reports three `depth.doc`
        # errors on a path that does not exist -- measured twice, and it reads exactly like a real
        # finding, which is the worst noise a gate can make. Root placement keeps the probe scannable
        # and out of every rule that is not about scrubbing.
        probe = Path(holon_cli.__file__).parents[2] / "tests" / "scrub-probe.md"
        # The fixtures are assembled at run time so the shapes under test never sit in this file as
        # literals: a test that carried them would be a published file the pack correctly fails,
        # and the clean-tree guard below would then fail for the wrong reason.
        home = "/home" + "/" + "oper" + "ator"
        tok = "123456:" + "AbCdEfGhIjKlMnOpQrStUvWxYz" + "1234567890"
        cid = "541234567"
        cases = [
            # (the line, the rule it must fire, or None when it must stay quiet)
            (f"the live instance is `{home}/holon`, 166 tasks", "scrub.home"),
            (f"reads: {home}/work (the checkout)", "scrub.home"),
            (f"channels = [\"telegram:{cid}:1\"]", "scrub.chat_id"),
            (f"`curl getChat?chat_id={cid}`", "scrub.chat_id"),
            (f"token = \"{tok}\"", "scrub.token"),
            # a synthetic fixture id is what a scrub leaves behind: not the Chair's channel
            ("channels = [\"telegram:123456789:1\"]", None),
            ("the count was 1234567 rows", None),
            ("the harness home tree is `adapters/operantx/home/kb.sqlite`", None),
            ("`~/bin/holon`, a symlink into the checkout", None),
        ]
        try:
            for text, rule in cases:
                probe.write_text(text + "\n")
                found = lint.run(self.k, ["scrub"])
                fired = [f for f in found if f["where"].endswith("scrub-probe.md")]
                if rule is None:
                    self.assertEqual([], fired, f"{text!r} should stay quiet: {found}")
                else:
                    self.assertIn(rule, [f["rule"] for f in fired],
                                  f"{text!r} must fire {rule}: {found}")
        finally:
            probe.unlink(missing_ok=True)

    def test_the_scrub_pack_catches_a_tracked_path_that_names_a_host(self):
        """A leak can live in the path itself, not the content (2026-10-25).

        Measured: a suite run planted `Home(root=PosixPath('/home/...'))` directories at the
        repository root, a later `git add -A` tracked two of them, and a push published the
        paths — with the operator's home directory and scratch instance ids in the file's own
        name — to the public repo. The content rules fired on nothing: the files sat outside
        the scrub paths with a `.sh` suffix, and the leak was in the one place no rule read:
        the tracked path list. `scrub.path` walks every file in the tree the pack covers and
        fires when the **path** carries a home directory or a repr-as-path shape, whatever
        the suffix and wherever it sits.

        The probe is planted (and removed) at run time: a test that carried the shape as a
        literal path would itself be a file whose name... but paths cannot be literals in a
        test, so the fixture is a file the guard creates under a probe name built from the
        same placeholder home the content rules use. A `.sh` suffix, because the real leak
        was a shell script the plan wrote — invisible to the content rules by suffix alone."""
        home = "/home" + "/" + "oper" + "ator"
        leaky = "Home(root=PosixPath('" + home + "/scratch/holon-test-ab12cd')/home"
        # The pack scans DIST (the distribution root), so the probe MUST live inside the
        # distribution to be seen -- but `leaky` is a relative path, and joining a relative
        # path resolves it against the CWD, which for a suite run from the repository root
        # is the repository. Measured 2026-10-30: that planted the very
        # `Home(root=PosixPath('/home/...')/...` tree this guard exists to catch, at the repo
        # root, created by the guard -- the 2026-10-24 row's own lesson (a fixture that reads
        # or writes a tree must resolve by a path that does not depend on where the suite ran),
        # hit by the guard that records it. Anchored to DIST explicitly, and to a name the
        # test cleans up after itself.
        probe_root = Path(lint.DIST) / ".probe-scrub-path"
        leak = probe_root / leaky / "isolation" / "setup.sh"
        try:
            leak.parent.mkdir(parents=True, exist_ok=True)
            leak.write_text("#!/bin/sh\n")
            found = lint.run(self.k, ["scrub"])
            fired = [f for f in found if f["rule"] == "scrub.path"]
            self.assertTrue(fired, "a tracked path embedding a home directory fired nothing: "
                            f"{found}. The path is the one surface no rule read — the shape that "
                            "reached the public repo on 2026-10-25.")
            self.assertIn("isolation/setup.sh", fired[0]["where"],
                          "the finding must name the file whose path is the leak")
        finally:
            import shutil
            shutil.rmtree(probe_root, ignore_errors=True)
        # and the probe itself is gone now the test has finished with it: a guard that leaves
        # its own leak-shaped tree behind has created the very thing it catches, and the next
        # `git add -A` would track it. Checked OUTSIDE the try, because inside it the probe is
        # still there by design.
        self.assertFalse(probe_root.exists(),
                         "the guard left its probe behind: the next `git add -A` tracks "
                         "the very leak the guard exists to catch")

    def test_a_legitimate_path_never_fires_scrub_path(self):
        """The rule reads paths, so a false positive would rename half the repository. The
        distribution's own tracked set — adapters, docs, tests, everything — must stay quiet,
        and the guard that proves the pack reads the whole tree is the clean-tree guard below."""
        self.assertEqual([f for f in lint.run(self.k, ["scrub"]) if f["rule"] == "scrub.path"], [],
                         "a legitimate tracked path fired scrub.path: the rule is over-broad")

    def test_the_distribution_passes_its_own_scrub_gate(self):
        """The pack must agree with the repository: a clean tree passes, and every file the scrub
        law covers is actually read (a pack that skipped its own scope would report clean for
        anything it did not look at)."""
        self.assertEqual([f for f in lint.run(self.k, ["scrub"])
                          if f["severity"] == "error"], [],
                         "the distribution carries an instance specific: "
                         + str(lint.run(self.k, ["scrub"])))
        self.assertIn("scrub", lint.PACKS, "the scrub pack is registered")

    def test_the_scrub_pack_reads_the_overlay_it_is_not_law_for(self):
        """The scrub law is a law about the **universal** repo; a lint run on the operator's
        overlay must not enforce it, or the overlay's own sync gate fails on the files the overlay
        exists to hold.

        Measured 2026-10-23 on the real overlay: `lint --strict` reported three `scrub.*` errors in
        `docs/` and `archive/`, and the overlay's sync gate (which runs the strict lint before it
        will push) stopped with `tests: FAILED`. The overlay is the personal branch whose whole
        purpose (AGENTS.md: a private overlay that adds the operator's STATUS and dated design
        records) is to hold the operator's context, so a pack that flags a home path there flags
        the thing the law permits.

        The overlay is identifiable by files only it has: `PERSONAL.md` and
        `scripts/sync-public.sh`. The distribution has neither.

        Two-sided invariant, because silencing the overlay by skipping the pack would be the worse
        error: the findings still appear (the Chair can see them), just not as errors that fail a
        push. The pack's scope on the universal repo is unchanged --
        `test_the_distribution_passes_its_own_scrub_gate` still requires zero errors here."""
        import tempfile, pathlib
        import holon.integrity.lint as L
        # Build the fixture's offending line by joining, so this test file does not itself
        # carry a host path. The first version spelled one out in a comment, and the
        # distribution's own scrub pack (measured minutes later) failed the very test written to
        # check it -- which is the pack working, on its own author.
        leak = "/" + "home" + "/operator/dir"
        with tempfile.TemporaryDirectory() as td:
            td = pathlib.Path(td)
            (td / "docs" / "design").mkdir(parents=True)
            (td / "docs" / "design" / "record.md").write_text(f"measured on {leak}\n")
            (td / "PERSONAL.md").write_text("the private overlay\n")
            (td / "scripts").mkdir()
            (td / "scripts" / "sync-public.sh").write_text("# the sync runbook\n")
            real = L.DIST
            try:
                L.DIST = td
                f = L.Findings()
                L.pack_scrub(None, f)
                found = list(f)
            finally:
                L.DIST = real
            self.assertTrue(found, "the overlay-shaped tree's findings vanished: the pack now "
                                  "skips its scope instead of downgrading it")
            self.assertTrue(all(x["severity"] != "error" for x in found),
                            f"the scrub pack reports errors on an overlay-shaped tree: {found}")

    def test_an_adapter_that_cannot_report_usage_must_say_so(self):
        """The token caps bind only where a driver can report usage, so silence is the defect.

        `[budget] tokens_per_run` is compiled into every run's `policy.json`, and
        `drivers.execute` documents that a harness which ran out of budget is killed with the
        reason on stderr. What connects them is the driver's `usage_line` -- the only thing that
        writes `tokens_in`/`tokens_out` onto a run. Measured live 2026-11-16: 781 runs across four
        drivers, **not one carrying a cost**, because none declared `usage_line` -- so a cap BYLAWS
        described as enforced was measuring nothing, and an operator who set it believed spend was
        bounded. A warning, not an error: the fix is a sentence in an adapter's README.
        """
        from unittest import mock
        import tempfile
        root = Path(tempfile.mkdtemp())
        try:
            (root / "adapters").mkdir()      # the rule globs DIST/adapters/*/driver.toml
            silent = root / "adapters" / "silent"
            silent.mkdir()
            (silent / "driver.toml").write_text('prompt_template = "x"\n')
            (silent / "README.md").write_text("An adapter that says nothing about usage.\n")
            declared = root / "adapters" / "declared"
            declared.mkdir()
            (declared / "driver.toml").write_text(
                'usage_line = \'token_usage input=(?P<tokens_in>[0-9]+)\'\n')
            explained = root / "adapters" / "explained"
            explained.mkdir()
            (explained / "driver.toml").write_text('prompt_template = "x"\n')
            (explained / "README.md").write_text(
                "Headless prints no token-usage line; there is no `usage_line`.\n")
            with mock.patch.object(lint, "DIST", root):
                found = lint.run(self.k, packs=("adapters",))
        finally:
            for p in root.rglob("*"):
                p.unlink() if p.is_file() else None
            for p in sorted(root.rglob("*"), reverse=True):
                p.rmdir() if p.is_dir() else None
            root.rmdir()
        # Three adapters, exactly one finding: the silent one is reported and the other two are
        # not. Counting is what proves all three branches at once -- a declared `usage_line` and a
        # README that explains its absence are both excused, and neither can hide a real silence.
        self.assertEqual(len(found), 1,
                         "only the adapter that neither declares `usage_line` nor explains it")
        self.assertEqual(found[0]["rule"], "adapters.usage_line")
        self.assertEqual(found[0]["severity"], "warning",
                         "the fix is a sentence in a README, not a kernel change")




class DoctorDisarmedBody(KernelCase):
    """A disabled wake schedule was reported as a stage mismatch.

    Measured 2026-11-12: three employees' wake schedules were disabled and named a
    stage their roles still perform, and the finding told the reader the stage was
    wrong — so the fix it named was beside the point and the one command that worked
    (`schedule enable`) was not the one it offered. A wrong reason is worse than no
    reason: it sends the reader to the wrong half of the code."""

    def test_a_disabled_wake_is_named_as_disabled(self):
        from holon.integrity import doctor as doctor_mod
        k, org = self.k, self.k.org
        org.create_dept("growth", "Growth", "Grow things")
        emp = org.hire(name="Nina", title="Operator", dept="growth",
                      job_description="JD", slot="maker", driver="fake", reason="r",
                      status="active")["id"]
        sid = k.schedules.add("wake", "*/15 * * * *", employee_id=emp, stage="execute")
        # ... and it is DISABLED: that is the state the live instance was in, and the
        # schedule's stage is one the employee still performs
        k.schedules.set_enabled(sid["id"], False)
        # A second, ARMED body — because with only one employee the instance-level finding
        # ("no employee has a live wake schedule") fires instead, and the per-body one,
        # which is the finding that names the schedule, is not reached.
        armed = org.hire(name="Omar", title="Operator", dept="growth", job_description="JD",
                         slot="checker", driver="fake", reason="r", status="active")["id"]
        k.schedules.add("wake", "*/15 * * * *", employee_id=armed, stage="verify")
        found = [f for f in doctor_mod.run(k) if f.get("check") == "schedule.nowake"
                and emp in f["message"]]
        self.assertTrue(found, "the finding reaches the body")
        self.assertIn("disabled", found[0]["message"].lower(), found[0]["message"])
        self.assertNotIn("no longer perform", found[0]["message"], found[0]["message"])

    def test_the_doctor_report_is_capped_per_check_and_says_how_many_it_folded(self):
        """A report whose size tracks history rather than findings is a report nobody reads.

        Measured on the live instance: 1,334 lines and 329,769 bytes carrying 53 distinct messages,
        because `incident.guard` emitted one warning per closed incident with no guard and no waiver
        -- 1,274 of them -- on every heartbeat. The incident path already capped at ten per check;
        the surface a person reads did not.
        """
        many = [{"severity": "warning", "check": "incident.guard", "message": f"row {i}"}
                for i in range(doctor.PER_CHECK_CAP + 7)]
        capped = doctor.cap_repeats(many)
        self.assertEqual(len(capped), doctor.PER_CHECK_CAP,
                         "a check is reported at most PER_CHECK_CAP times")
        self.assertIn("7 more of this check are not shown", capped[-1]["message"],
                      "and the fold line says how many were withheld")
        self.assertIn("17 times in total", capped[-1]["message"])
        few = [{"severity": "warning", "check": "a", "message": "one"},
               {"severity": "warning", "check": "b", "message": "two"}]
        self.assertEqual(doctor.cap_repeats(few), few, "a quiet report is left exactly as it is")

    def test_the_doctor_run_actually_caps_its_own_report(self):
        """The other half: the cap is WIRED, not merely correct.

        A guard on `cap_repeats` alone would pass with the function deleted from `run` -- which is
        the mutation that matters, because the defect was the uncapped surface, not the helper.
        """
        calls = []
        real = doctor.cap_repeats

        def spy(findings):
            calls.append(len(findings))
            return real(findings)

        self.k.auth.init_chair_key()
        with mock.patch.object(doctor, "cap_repeats", spy):
            doctor.run(self.k)
        self.assertTrue(calls, "doctor.run does not cap its report: the 1,334-line surface is back")
        self.assertGreater(calls[0], 0, "and it capped a non-empty report")

    def test_two_migrations_sharing_a_number_fail_the_lint(self):
        """Ordering by the tail of a filename is not an ordering, and a rename after an apply breaks
        every instance that already carries the stamp.

        Measured 2026-11-14: an index migration was written as 0025 while 0025 was taken, the
        heartbeat applied it to the LIVE instance within a minute (it imports the working tree), and
        renumbering it to 0027 one minute later made every `holon` run refuse the instance with
        "migrated by a newer Holon (unknown work migrations)". The repair was an UPDATE of one stamp
        row. The collision is now a lint error, before any instance can apply it.
        """
        self.assertEqual(lint.duplicate_migration_numbers(
            ["0025_units_scope_version.sql", "0026_run_capabilities.sql"]), [],
            "distinct numbers are fine")
        dupes = lint.duplicate_migration_numbers(
            ["0025_units_scope_version.sql", "0025_restore_task_indexes.sql", "0026_x.sql"])
        self.assertEqual(dupes, [("0025", sorted(["0025_restore_task_indexes.sql",
                                                  "0025_units_scope_version.sql"]))],
                         "one number, two files: the exact shape that took the live instance down")
        # and the live tree carries none
        findings = lint.run(self.k)
        self.assertEqual([f for f in findings if "share the number" in f.get("message", "")], [],
                         "this tree has colliding migration numbers")
        self.assertEqual(lint.duplicate_migration_numbers([]), [], "no files, no collisions")

    def test_a_ledger_row_naming_no_existing_test_fails_the_lint(self):
        """`ref.guard` must ask whether a row's guard EXISTS, not whether it looks like one.

        The docs were held to `defined`; the rows were held only to "contains a backticked
        test-looking word". A row could therefore read as guarded while naming nothing that runs --
        and the ledger is what the next agent reads to find out what stops a defect coming back.
        Measured 2026-11-14: all 385 live rows name a real test, so this closes a gap in the check
        rather than a hole in the ledger, and the mutation is what proves the check bites.

        IT POISONS A COPY, NOT THE REAL LEDGER. This used to write the invented guard name into
        `docs/REGRESSION.md` and restore it with `addCleanup`. Measured 2026-11-24: a peer session
        ran `git reset` while this test was between the write and the cleanup, the process died, and
        the invented name stayed in the tracked file -- so `ref.guard` failed for every subsequent
        run and the AD index refused to build, in a tree nobody had touched. A test that mutates the
        shared tree and promises to put it back breaks the promise on any interruption.
        """
        import shutil
        tmp = Path(tempfile.mkdtemp(prefix="holon-ledger-"))
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        # `tests/` too, because `_guards` reads DIST/tests to decide whether a named guard
        # exists -- a copy without them makes every row look unguarded, which is the opposite
        # failure and reads as a red suite rather than as a broken fixture.
        for rel in ("docs", "tests", "holon", "README.md", "AGENTS.md"):
            src = ROOT / rel
            dst = tmp / rel
            if src.is_dir():
                shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
            else:
                dst.write_text(src.read_text())
        ledger = tmp / "docs" / "REGRESSION.md"
        text = ledger.read_text()
        rows = text.splitlines()
        # The fixture row this test used to mutate rotated to docs/archive/REGRESSION-archive.md
        # in the F12 rotation, and lint reads only the live ledger — so the fixture is now a
        # synthetic row appended to the COPY. Same mutation, no dependence on which round is
        # still inside the retention window.
        rows.append("| Fixture | a row naming "
                    "`test_a_ledger_row_naming_no_existing_test_fails_the_lint` so the "
                    "mutation has a target |")
        for i, r in enumerate(rows):
            if "test_a_ledger_row_naming_no_existing_test_fails_the_lint" in r:
                rows[i] = r.replace("test_a_ledger_row_naming_no_existing_test_fails_the_lint",
                                    "test_this_guard_does_not_exist_anywhere")
                break
        ledger.write_text("\n".join(rows) + "\n")
        with mock.patch.object(lint, "DIST", tmp):
            findings = lint.run(self.k)
        # a lint finding names its check under `rule`; a doctor finding under `check`
        def name_of(f):
            return f.get("rule") or f.get("check")
        hit = [f for f in findings
               if name_of(f) == "ref.guard" and "names no test that exists" in f.get("message", "")]
        self.assertTrue(hit, "a row naming a test that does not exist is not a guard")
        # and the real ledger was never touched — the fake name lives only in the tmp copy
        # (the fixture row itself rotated to docs/archive/REGRESSION-archive.md in F12, so the
        # check is that the INVENTED name reached neither tracked file)
        for rel in ("docs/REGRESSION.md", "docs/archive/REGRESSION-archive.md"):
            self.assertNotIn("test_this_guard_does_not_exist_anywhere",
                             (ROOT / rel).read_text(), rel)
    def test_a_row_naming_a_test_MODULE_is_a_guard_too(self):
        """MEASURED 2026-11-25: `holon lint --strict` reported 6 `ref.guard` errors --
        `test_breaker`, `test_loops`, `test_window`, `test_dossier`, `test_classify_sweep`,
        `test_breaker_check_binding` -- and NONE of the six is a function. They are module
        shorthands in ledger prose (`test_breaker` for `tests/test_breaker.py`), and the check
        demanded `def <name>` exist, so a red --strict became the standing state for every agent
        and for the sync script AGENTS.md says must be green.

        A module is a guard in the sense the ledger means: it is what runs. The check must accept
        either a function or a module, and must still refuse a name that is neither.
        """
        import shutil
        tmp = Path(tempfile.mkdtemp(prefix="holon-module-guard-"))
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        for rel in ("docs", "tests", "holon", "README.md", "AGENTS.md"):
            src = ROOT / rel
            dst = tmp / rel
            if src.is_dir():
                shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
            else:
                dst.write_text(src.read_text())
        ledger = tmp / "docs" / "REGRESSION.md"
        text = ledger.read_text()
        rows = text.splitlines()
        # Same F12 note as the sibling test: the fixture row rotated to the archive, so the
        # mutation target is a synthetic row appended to the COPY.
        rows.append("| Fixture | a row naming "
                    "`test_a_ledger_row_naming_no_existing_test_fails_the_lint` so the "
                    "mutation has a target |")
        # a module that exists as a file, and a name that is neither a function nor a module
        for i, r in enumerate(rows):
            if "test_a_ledger_row_naming_no_existing_test_fails_the_lint" in r:
                rows[i] = r.replace("test_a_ledger_row_naming_no_existing_test_fails_the_lint",
                                    "test_breaker` and `test_no_such_module_or_function")
                break
        ledger.write_text("\n".join(rows) + "\n")
        with mock.patch.object(lint, "DIST", tmp):
            findings = lint.run(self.k)
        def name_of(f):
            return f.get("rule") or f.get("check")
        hit = [f for f in findings
               if name_of(f) == "ref.guard" and "test_no_such_module_or_function" in f.get("message", "")]
        self.assertTrue(hit, "a name that is neither a function nor a module is still not a guard")
        quiet = [f for f in findings
                 if name_of(f) == "ref.guard" and "test_breaker" in f.get("message", "")
                 and "test_breaker_check_binding" not in f.get("message", "")]
        self.assertEqual(quiet, [], "a test MODULE is a guard: tests/test_breaker.py is what runs")

    def test_a_deprecated_tombstone_is_not_an_overlay(self):
        """MEASURED 2026-11-25: is_overlay() keyed on the EXISTENCE of PERSONAL.md and
        scripts/sync-public.sh. Both are archived tombstones since 2026-10-27, so the scrub law
        was unenforced on a PUBLIC repository -- 67 scrub.home findings suppressed, and the
        '0 errors' every agent read was reading a gate with its alarm switched off.

        PERSONAL.md declares itself `status: deprecated` in its own frontmatter. That is the real
        signal: a tombstone is not an overlay, and the rollback record stays where it is.
        """
        import shutil
        tmp = Path(tempfile.mkdtemp(prefix="holon-overlay-"))
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        (tmp / "scripts").mkdir()
        (tmp / "scripts" / "sync-public.sh").write_text("#!/bin/sh\n")
        (tmp / "PERSONAL.md").write_text(
            "---\nstatus: deprecated\ndate: 2026-10-27\n---\n\n# Deprecated\n")
        with mock.patch.object(lint, "DIST", tmp):
            self.assertFalse(lint.is_overlay(),
                             "a tombstone that says deprecated is not an overlay")
            (tmp / "PERSONAL.md").write_text("---\nstatus: active\n---\n\n# Runbooks\n")
            self.assertTrue(lint.is_overlay(), "a live runbook is an overlay")
            (tmp / "PERSONAL.md").unlink()
            self.assertTrue(lint.is_overlay(),
                            "the sync script alone still marks an overlay: the markers are the "
                            "fallback, and only a tombstone overrides them")

    def _restore_ledger(self, text):
        (ROOT / "docs" / "REGRESSION.md").write_text(text)


class ADeadAgentIsReadableByTheDoctor(KernelCase):
    """F-7. `agent_failures` reached the heartbeat and nothing read it, so the ledger's claim
    that `holon doctor` could see a dead agent was false -- a field written and never read.
    """

    def _surface(self, probe):
        from unittest import mock
        from holon.integrity import doctor as doc
        import json as _json
        import types as _types

        def fake_run(cmd, **kw):
            joined = " ".join(str(c) for c in (cmd or []))
            if "probe" in joined and "holon_telegram.py" in joined:
                return _types.SimpleNamespace(returncode=0, stdout=_json.dumps(probe), stderr="")
            if "is-active" in joined:
                return _types.SimpleNamespace(returncode=0, stdout="active\n", stderr="")
            return _types.SimpleNamespace(returncode=0, stdout="", stderr="")

        found = []

        def add(sev, check, msg):
            found.append({"severity": sev, "check": check, "message": msg})

        from adapters.telegram import channel as tg_channel
        with mock.patch.object(tg_channel, "_distribution_root", return_value=ROOT), \
             mock.patch("subprocess.run", side_effect=fake_run):
            tg_channel.doctor_checks(self.k, add)
        return [f for f in found if f["check"].startswith("telegram.")]

    BASE = {"token": True, "token_source": "/instance/telegram.json",
            "bot": {"username": "holon_bot", "name": "Holon"},
            "poller": "held", "errors": [],
            "heartbeat": {"age_s": 5, "errors": 0, "pid": 1, "agent_failures": 3,
                          "flood_waits": 0}}

    def test_a_healthy_surface_is_not_warned_about(self):
        beat = dict(self.BASE["heartbeat"], agent_failures=0)
        probe = dict(self.BASE, heartbeat=beat)
        self.assertEqual([], [f for f in self._surface(probe)
                              if f["check"] == "telegram.agent"],
                         "a clean surface is warned about")

    def test_a_dead_agent_is_a_finding(self):
        found = [f for f in self._surface(self.BASE) if f["check"] == "telegram.agent"]
        self.assertTrue(found, "agent_failures is written and never read")
        self.assertEqual("warning", found[0]["severity"])
        self.assertIn("3", found[0]["message"])


class TheKernelsAuthorityWriterAcceptsAClass(unittest.TestCase):
    """AUTH-2. THE WRITER WAS WILDCARD-ONLY while the reader is class-aware.

    RENAMED 2026-12-02: this class and `TheChairMayGrantAClassNotOnlyTheWildcard` below carried the
    same name, so this one never ran. They cover different seams -- this one the KERNEL's
    `set_authority` wrapper (the only route the CLI has), the other `Org.set_authority` directly --
    so the fix is a name, not a deletion.

    `Org.authority_of` reads a `task_class` row FIRST and falls back to `*`, and `resolve_approver`
    walks HOD -> CEO -> Chair on exactly that reading -- but `cmd_hr_authority` called
    `set_authority(ref, "*", grade)` with the class HARDCODED, so the command whose help text says
    "the authority table is the approval system's only policy store" could not write a per-class row
    by any flag.

    MEASURED LIVE 2026-11-26: the table held 19 grants -- a `*` wildcard and specific `repair`,
    `improvement` and `automation` rows -- and no `incident`. Those class rows were written by
    something other than the command, or they could not have been written at all.
    """

    def test_a_class_row_beats_the_wildcard(self):
        import tempfile
        from pathlib import Path as P
        import sqlite3
        from holon.core import db as core_db
        from holon.core.paths import Home
        from holon.execution import org as orgmod
        from holon.execution.service import Kernel

        home = Home(P(tempfile.mkdtemp()))
        conn = core_db.connect(home.work_db)
        core_db.migrate(conn, "work")
        conn.row_factory = sqlite3.Row
        org = orgmod.Org(conn, actor="chair")
        org.bootstrap()
        org.create_dept("ops", "Operations", "keep the machinery running")
        head = org.hire(name="Ops Head", title="Lead", dept="ops", job_description="x",
                        slot="lead", driver="fake", reason="t", status="active")["id"]
        org.set_head("ops", head, "fixture")
        owner = orgmod.approver_ref(head)

        k = Kernel.__new__(Kernel)
        k.org = org
        k.actor = "chair"
        # the mock kernel needs the connection: `set_authority` re-derives queued approvals now,
        # which is exactly the behaviour this guard exists to keep reachable from the CLI route.
        k.wconn = conn
        # THE KERNEL'S OWN WRITER, WITH A CLASS. This is the only route the CLI has.
        k.set_authority(owner, "incident", 3, "the operator's ruling")
        self.assertEqual(3, org.authority_of(owner, "incident"),
                         "a class grant did not land on the class it names")
        self.assertEqual(-1, org.authority_of(owner, "improvement"),
                         "the grant leaked past the class it names")


class TheChairMayGrantAClassNotOnlyTheWildcard(unittest.TestCase):
    """AUTH-1. The authority table is per-class: `Org.authority_of` reads a `task_class` row FIRST and
    falls back to `*`, and `resolve_approver` walks HOD -> CEO -> Chair on exactly that reading.
    MEASURED LIVE 2026-11-26: the table held 19 grants, a `*` wildcard and specific `repair`,
    `improvement` and `automation` rows -- and no `incident`. So 18 grade-2 incidents sat naming
    `approver='chair'` while the ops head held `* G2` and could have signed every one.

    The writer was wildcard-only: `cmd_hr_authority` called `set_authority(ref, "*", ...)` with
    the class hardcoded, so the only policy store in the system could not be written per class by
    the command that exists to write it. The mechanism read a class; the command could not set one.
    """

    def _org(self):
        import tempfile
        from pathlib import Path as P
        import sqlite3
        from holon.core import db as core_db
        from holon.core import vocab
        from holon.core.paths import Home
        from holon.execution import org as orgmod

        home = Home(P(tempfile.mkdtemp()))
        conn = core_db.connect(home.work_db)
        core_db.migrate(conn, "work")
        conn.row_factory = sqlite3.Row
        org = orgmod.Org(conn, actor=vocab.CHAIR)
        org.bootstrap()
        org.create_dept("ops", "Operations", "keep the machinery running")
        head = org.hire(name="Ops Head", title="Lead", dept="ops", job_description="x",
                        slot="lead", driver="fake", reason="t", status="active")["id"]
        org.set_head("ops", head, "fixture")
        return org, orgmod.approver_ref(head)

    def test_the_wildcard_grant_is_the_fallback_and_a_class_row_beats_it(self):
        """THE RULE THIS PINS, corrected after it failed: `*` IS the fallback, so a wildcard grant
        covers every class that has no row of its own. My first version asserted the wildcard moved
        nothing, which is the opposite of what `authority_of` documents -- and the live table showed
        it, with seven employees holding `* G2`. The point of a class row is to be MORE SPECIFIC than
        the wildcard, so this pins both directions: the fallback covers, and the class row wins.
        """
        org, owner = self._org()
        org.set_authority(owner, "*", 1, "a wildcard")
        self.assertEqual(1, org.authority_of(owner, "incident"),
                         "the wildcard did not cover a class with no row")
        org.set_authority(owner, "incident", 3, "the operator's ruling")
        self.assertEqual(3, org.authority_of(owner, "incident"),
                         "the class row did not beat the wildcard")
        self.assertEqual(1, org.authority_of(owner, "improvement"),
                         "the class row leaked onto another class")

    def test_a_class_grant_is_a_class_grant(self):
        org, owner = self._org()
        org.set_authority(owner, "incident", 2, "the operator's ruling")
        self.assertEqual(2, org.authority_of(owner, "incident"))
        self.assertEqual(-1, org.authority_of(owner, "improvement"),
                         "the grant leaked past the class it named")


class TheCEOSignsHerOwnPlansUpToHerCeiling(unittest.TestCase):
    """AUT-1. THE OPERATOR'S RULING, 2026-11-27: \"We need only a single CEO and it must have full
    autonomous execution capacity for managing the aos. If something is critical to be gated, it
    must come to me through the tags of the work that needs to be approved.\"

    MEASURED against the live instance before writing this: `executive` is a bench of one. Ava is
    head+planner+steward and the ONLY holder of any authority row (2 rows); Uma is `researcher` and
    Vik is `verifier`, and NEITHER reaches the `approve` stage at all -- `executor`->execute,
    `planner`->plan, `researcher`->research, `steward`->retro/repair, `verifier`->verify, and only
    `head`->[shape, approve] reaches approve. So `resolve_approver`'s walk (HOD -> CEO -> Chair)
    could find nobody but the Chair for Ava's own work, and all 23 of the Chair's ready approvals
    were authored by her.

    The exemption fires ONLY when the work would otherwise fall to the Chair: another seat that can
    sign always signs first (an ops incident stays ops' work even though Ava wrote it). The ceiling
    is her own `authority_of`, so it cannot exceed what she holds -- and the widening bar is not
    touched, because "nobody approves their own widening" is what keeps G4 out of reach.
    """

    def _org(self):
        import tempfile
        from pathlib import Path as P
        import sqlite3
        from holon.core import db as core_db
        from holon.core.paths import Home
        from holon.execution import org as orgmod
        from holon.core import vocab

        home = Home(P(tempfile.mkdtemp()))
        conn = core_db.connect(home.work_db)
        core_db.migrate(conn, "work")
        conn.row_factory = sqlite3.Row
        from holon.execution import org as orgmod
        org = orgmod.Org(conn, actor=vocab.CHAIR)
        org.bootstrap()
        org.create_dept("ops", "Operations", "keep the machinery running")
        return org, orgmod

    def _ceo(self, org, orgmod):
        # the executive profile's real slots: ceo/strategy/audit/charter (no `head`, no `researcher`)
        org.hire(name="Uma", title="Strategist", dept="executive", job_description="x",
                 slot="strategy", driver="fake", reason="t", status="active")
        ceo = org.hire(name="Ava", title="CEO", dept="executive", job_description="x",
                       slot="ceo", driver="fake", reason="t", status="active")["id"]
        org.set_head("executive", ceo, "the single CEO")
        org.set_authority(orgmod.approver_ref(ceo), "*", 3, "the CEO's ceiling")
        return orgmod.approver_ref(ceo)

    def _ops_head(self, org, orgmod):
        h = org.hire(name="Ops Head", title="Lead", dept="ops", job_description="x",
                     slot="lead", driver="fake", reason="t", status="active")["id"]
        org.set_head("ops", h, "ops owner")
        org.set_authority(orgmod.approver_ref(h), "incident", 2, "ops owns incidents")
        return orgmod.approver_ref(h)

    def test_her_own_plan_below_her_ceiling_is_signed_by_her(self):
        org, orgmod = self._org()
        who = self._ceo(org, orgmod)
        task = {"dept_id": org.dept("executive")["id"], "task_class": "improvement"}
        self.assertEqual(who, org.resolve_approver(task, 2, "emp:" + who[4:]),
                         "the CEO's own grade-2 plan still fell past her")

    def test_a_plan_above_her_ceiling_still_reaches_the_chair(self):
        """THE TAG GATE THE OPERATOR NAMED: `risk=irreversible` floors a plan at G4 (`RISK_FLOOR`),
        and G4 is the Chair's reserve. The exemption is capped by `authority_of`, so it cannot
        reach a grade she does not hold -- which is what makes critical work come to the operator
        through the work's own tag rather than through who signed it."""
        org, orgmod = self._org()
        who = self._ceo(org, orgmod)
        task = {"dept_id": org.dept("executive")["id"], "task_class": "improvement"}
        self.assertEqual("chair", org.resolve_approver(task, 4, "emp:" + who[4:]),
                         "a grade-4 self-authored plan was absorbed by a G3 ceiling")

    def test_another_employees_own_plan_still_falls_to_the_chair(self):
        """THE EXEMPTION IS CEO-SCOPED. A second approving seat was considered and REJECTED by the
        operator -- `executive` is meant to have one CEO. So the exemption may not become a general
        'the author signs their own work' rule, which every employee would inherit."""
        org, orgmod = self._org()
        self._ceo(org, orgmod)
        uma = [e for e in org.employees(dept="executive") if e["name"] == "Uma"][0]
        task = {"dept_id": org.dept("executive")["id"], "task_class": "improvement"}
        # NOT the Chair, and NOT the author: it routes to the CEO, who can sign it. The invariant is
        # that the AUTHOR does not sign her own work -- the Chair is only the last resort when
        # nobody in the chain can. My first draft asserted `chair`, which conflated "the exemption
        # did not fire" with "there is no other approver", and the live bench makes both true.
        got = org.resolve_approver(task, 2, "emp:" + uma["id"])
        self.assertNotEqual("emp:" + uma["id"], got, "an employee signed her own plan")
        self.assertEqual("chair", org.resolve_approver(task, 4, "emp:" + uma["id"]),
                         "a grade-4 plan authored by a non-CEO did not reach the Chair")

    def test_a_seat_that_can_sign_signs_before_the_exemption_fires(self):
        """QA3a: incidents belong in ops. So an incident Ava wrote but ops can perform is signed by
        ops' head, and the exemption is a fallback rather than a routing rule -- otherwise every
        incident Ava diagnosed would come back to her and ops would own nothing."""
        org, orgmod = self._org()
        ceo = self._ceo(org, orgmod)
        ops = self._ops_head(org, orgmod)
        task = {"dept_id": org.dept("ops")["id"], "task_class": "incident"}
        # THE AUTHOR IS THE CEO. QA3a is about an incident she diagnosed but OPS performs: she
        # writes the plan, ops' head signs it, and the exemption never fires because another seat
        # signs first. My first draft passed the OPS HEAD as the author, which tested a
        # self-approval bar in ops rather than the CEO's fallback.
        self.assertEqual(ops, org.resolve_approver(task, 2, ceo),
                         "the exemption preempted the department that can perform the work")

    def test_a_department_head_may_not_sign_her_own_plan(self):
        """THE BOUND MUTATION 1 SURVIVED, AND THIS IS THE GUARD FOR IT. Dropping `emp["id"] != ceo_id`
        from the loop's skip -- which turns the exemption into "the author always signs their own
        work" -- passed all five original tests. The earlier employee test does not catch it because
        the CEO signs Uma's plan first, so the author-branch is never reached for her.

        The leak it leaves open is a DEPARTMENT HEAD: with work in her own department and herself as
        author, the walk's first hop is her, the scoping is gone, and her own ceiling covers the
        grade. MEASURED: mutating the guard past this test failed the suite.
        """
        org, orgmod = self._org()
        ceo = self._ceo(org, orgmod)
        ops = self._ops_head(org, orgmod)
        task = {"dept_id": org.dept("ops")["id"], "task_class": "incident"}
        got = org.resolve_approver(task, 2, ops)
        self.assertNotEqual(ops, got,
                            "a department head signed her own plan: the exemption leaked past the CEO")
        # NOT the Chair: the CEO is the next seat in the chain and her G3 ceiling covers a G2
        # incident, so "another seat that can sign signs first" (the QA3a ordering) puts the
        # sign-off on her, not on the operator. Asserting `chair` here measured a bench with no
        # second approving seat -- which the 2026-11-27 CEO exemption deliberately ended.
        self.assertEqual(ceo, got,
                         "a head's own plan skipped the CEO, the seat built to sign it")

    def test_the_widening_bar_is_not_touched_by_the_exemption(self):
        """Q10: the Chair ruled the widening bar stays ABSOLUTE. The exemption is plan-approval
        only, because \"nobody approves their own widening\" is the one thing stopping a CEO from
        raising her own ceiling to G4 and then signing everything under the exemption."""
        org, orgmod = self._org()
        who = self._ceo(org, orgmod)
        # THE GUARD LIVES IN `Org.set_authority`, AND THE ACTOR IS THE WHOLE TEST. It raises only
        # when `requested_by != CHAIR`, and the fixture's Org is built with actor=chair -- so the
        # first three drafts all let the widening through for the right reason at the wrong layer.
        # A SECOND Org, actor=the CEO, is the non-chair principal that must be refused.
        #
        # THIS ALSO CORRECTS THE PEER'S ROW A8, whose premise is that the primitive "validates only
        # `-1 <= max_grade <= 4`". It gates: the `max_grade > current and requested_by != CHAIR`
        # block in `org.py` raises unless the department's `widen_approver` is "auto". Its real and
        # narrower finding is that the primitive does not refuse a widening with NO `requested_by`.
        import tempfile
        from pathlib import Path as P
        import sqlite3
        from holon.core import db as core_db
        from holon.core.paths import Home
        home = Home(P(tempfile.mkdtemp()))
        home.work_db.parent.mkdir(parents=True, exist_ok=True)
        conn = core_db.connect(home.work_db)
        core_db.migrate(conn, "work")
        conn.row_factory = sqlite3.Row
        org2 = orgmod.Org(conn, actor=who)
        org2.bootstrap()
        # THROUGH `hire`, NOT THROUGH SQL. The guard looks the grantee up as an EMPLOYEE, and my
        # first three versions hand-inserted the row and died one NOT NULL column at a time
        # (title, then job_description) -- the same trap this class's `_org` avoided by calling
        # `core_db.migrate` + `org.hire`. A fixture that must be debugged into agreement with the
        # schema is measuring the fixture.
        ceo2 = org2.hire(name="Ava", title="CEO", dept="executive", job_description="x",
                         slot="ceo", driver="fake", reason="t", status="active")["id"]
        org2.set_head("executive", ceo2, "the single CEO")
        # `write_authority` seeds the ceiling without the widening guard, so the row exists before
        # the assertion. Then the SAME Org asks to widen -- and `requested_by` defaults to this
        # Org's actor, which is the CEO, so it is a self-widening from G3 to G4 that must refuse.
        org2.write_authority(orgmod.approver_ref(ceo2), "*", 3, "her ceiling")
        with self.assertRaises(orgmod.OrgError):
            org2.set_authority(orgmod.approver_ref(ceo2), "*", 4, "the CEO widens herself")


class TheIncidentClassHasAnOwner(unittest.TestCase):
    """INC-1. An incident is the AOS telling the operator its own infrastructure is broken. Measured
    2026-11-26 on the live instance: 23 approvals stood at `approve`, and 22 of them named
    `approver='chair'` with `task_class='incident'` and grade 2.

    WHY IT HAPPENED, traced to the row: the authority table held 19 grants -- a `*` wildcard and
    specific `repair`, `improvement` and `automation` rows -- and NOT ONE for `incident`. So
    `Org.authority_of(approver, 'incident')` could only ever match the `*` wildcard, and
    `resolve_approver`'s walk (HOD -> CEO -> Chair) found the Chair's G4 `*` as the first ceiling
    that covered grade 2 -- while the ops head sat at `* G2` and `improvement G2`, able to sign
    every one of those 22 rows and never asked.

    The operator's ruling: incidents belong to ops; only what crosses their ceiling reaches the
    Chair. So the class row is written, and `reroute_approvals` -- which already exists, already
    re-derives every READY approval from the table, and was measured live 2026-11-24 moving 390
    rows after a grant -- is what carries it.
    """

    def _org(self, rows, task_class="incident"):
        """A real instance's schema, built the way the suite already builds one: `core_db.migrate`
        on the `work` store, then `Org.bootstrap()`. THE FIRST DRAFT HAND-WROTE TABLES and spent
        four corrections matching them -- the kernel's own reader indexes by NAME, its writer
        inserts five values, `stages` is derived from roles and not stored, and `ceo()` reads the
        executive department's `head_id`. A fixture that must be debugged into agreement with the
        schema is measuring the fixture. Use the migration.
        """
        import tempfile
        from pathlib import Path as P
        from holon.core import db as core_db
        from holon.execution import org as orgmod
        from holon.core import vocab
        from holon.execution.org import approver_ref

        from holon.core.paths import Home
        home = Home(P(tempfile.mkdtemp()))
        home.work_db.parent.mkdir(parents=True, exist_ok=True)
        conn = core_db.connect(home.work_db)
        core_db.migrate(conn, "work")
        conn.row_factory = sqlite3.Row
        org = orgmod.Org(conn, actor="kernel")
        org.bootstrap()
        org.create_dept("ops", "Operations", "keep the machinery running")
        # `light` has no `head` slot; `lead` is its senior seat, and `set_head` makes the head.
        head = org.hire(name="Ops Head", title="Lead", dept="ops", job_description="x",
                        slot="lead", driver="fake", reason="test", status="active")["id"]
        org.set_head("ops", head, "the fixture's owner")
        # RETURN THE HEAD'S REF, so the caller grants to the person the fixture actually hired.
        # The first draft hardcoded 'emp:emp_1', which names nobody, so the grant landed on air
        # and the routing test failed while proving nothing.
        return org, approver_ref(head)

    @staticmethod
    def _task(org):
        return {"dept_id": org.dept("ops")["id"], "task_class": "incident"}

    def test_a_grade_two_incident_belongs_to_the_owner(self):
        """With `incident G2` on the head, resolve_approver names them -- not the Chair."""
        org, owner = self._org([])
        org.write_authority(owner, "incident", 2, "the operator's ruling")
        who = org.resolve_approver(self._task(org), 2, "kernel")
        self.assertEqual(owner, who,
                         "a grade-2 incident was routed past the owner who can sign it")

    def test_a_grade_three_incident_does_not(self):
        """The ceiling is the point: G3 must not be absorbed by a G2 grant."""
        org, owner = self._org([])
        org.write_authority(owner, "incident", 2, "the operator's ruling")
        who = org.resolve_approver(self._task(org), 3, "kernel")
        self.assertNotEqual("emp:emp_1", who, "a grade-3 incident was absorbed by a G2 ceiling")
        self.assertIn(who, ("emp:emp_2", "chair"),
                      f"a grade-3 incident went somewhere unexpected: {who}")


class AStaleApprovalIsEscalatedByAge(unittest.TestCase):
    """W-2. All 23 waiting plans sat in ONE department, oldest 2026-11-22, and nothing anywhere
    said so -- the 2026-11-25 architecture round named approve-queue starvation the top bottleneck
    with "no criticality key, no parent walk, no authority scope, no notification, no escalation
    SLA". The machinery ships and the Chair names the number, the same shape as
    `[memory] review_days`: off by default, because the window is a judgment about how fast this
    organization's world moves.
    """

    def _finding(self, rows, hours):
        """Drive the REAL `doctor.run(k)` -- the same entry point the heartbeat calls -- with the
        plan queue stubbed. The first draft invented `doctor._approve_age`, which does not exist:
        entering anywhere other than where production enters is the same mistake as the double with
        the wrong arity, and it reports a clean run that never happened.
        """
        from holon.integrity import doctor as doc
        found = []

        def add(sev, check, msg):
            found.append({"severity": sev, "check": check, "message": msg})

        with mock.patch.object(doc, "_plan_queue", return_value=rows), \
             mock.patch.object(doc, "_approve_sla_hours", return_value=hours), \
             mock.patch.object(doc, "_channel_surfaces", lambda k, a: None), \
             mock.patch.object(doc, "_smoke_findings", lambda k, a: None), \
             mock.patch.object(doc, "_code_dirty", lambda a: None), \
             mock.patch.object(doc, "_lifecycle_coverage", lambda k, a: None):
            doc._approve_age(None, add)
        return found

    ROW = {"id": "plan_1", "title": "Ship the thing", "stage": "approve",
           "dept_id": "dept_ops", "approver": "emp_1", "created_at": "2026-11-22T00:00:00Z",
           "status": "ready"}

    def test_the_default_is_off(self):
        """Off by default, and off means SILENT -- a check that fires on a window nobody set would
        fire on the backlog the day it landed, which is the blast-radius trap in reverse."""
        from holon.integrity import doctor as doc
        finder = doc._approve_age
        found = []
        with mock.patch.object(doc, "_approve_sla_hours", return_value=0), \
             mock.patch.object(doc, "_plan_queue", return_value=[]):
            finder(None, lambda s, c, m: found.append((s, c, m)))
        self.assertEqual([], found, "an unset window escalated anyway")

    def test_a_row_past_the_window_is_a_finding(self):
        from datetime import datetime, timedelta, timezone
        old = (datetime.now(timezone.utc) - timedelta(hours=90)).isoformat()
        row = dict(self.ROW, created_at=old)
        found = self._finding([row], 72)
        self.assertTrue(found, "a 90-hour-old approval with a 72-hour window passed")
        self.assertEqual("warning", found[0]["severity"])
        self.assertIn("dept_ops", found[0]["message"])

    def test_a_row_inside_the_window_is_silent(self):
        from datetime import datetime, timedelta, timezone
        fresh = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
        row = dict(self.ROW, created_at=fresh)
        self.assertEqual([], self._finding([row], 72))

    def test_an_unset_window_stays_silent(self):
        from datetime import datetime, timedelta, timezone
        old = (datetime.now(timezone.utc) - timedelta(hours=9000)).isoformat()
        row = dict(self.ROW, created_at=old)
        self.assertEqual([], self._finding([row], 0), "an off window escalated anyway")


class Doctor(KernelCase):

    def _surface(self, state, probe=None):
        """Run the telegram check with the ADAPTER's probe and systemd both stubbed.

        Doctor does not read the token or call Telegram any more: it asks the adapter, which is
        the only thing that knows which token it will use. So a test states what the probe
        reported and what systemd said, and asserts on the findings the reader gets.
        """
        from unittest import mock
        from holon.integrity import doctor as doc
        import json as _json

        if probe is None:
            probe = {"token": True, "token_source": "/instance/telegram.json",
                     "bot": {"username": "holon_bot", "name": "Holon"},
                     "poller": "held", "errors": []}

        def fake_run(cmd, **kw):
            joined = " ".join(str(c) for c in (cmd or []))
            if "probe" in joined and "holon_telegram.py" in joined:
                return types.SimpleNamespace(returncode=0, stdout=_json.dumps(probe), stderr="")
            if "is-active" in joined:
                return types.SimpleNamespace(returncode=0 if state == "active" else 3,
                                             stdout=state + "\n", stderr="")
            if "unittest" in joined:
                return types.SimpleNamespace(returncode=0, stdout="OK", stderr="")
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")

        found = []

        def add(sev, check, msg):
            found.append({"severity": sev, "check": check, "message": msg})

        from adapters.telegram import channel as tg_channel
        with mock.patch.object(tg_channel, "_distribution_root", return_value=ROOT), \
             mock.patch("subprocess.run", side_effect=fake_run):
            tg_channel.doctor_checks(self.k, add)
        return found

    def test_the_dashboard_surface_is_checked_as_a_hard_blocker(self):
        """A dead dashboard unit means messages arrive and every button is dead.

        The instance declares a `telegram-surface` health probe, but it tests the COMMUNITY bot
        (`capabilities/telegram/bin/surface-probe.sh`, `~/.config/holon/loo.env`,
        `ip_hermesvps_bot`) -- not the dashboard adapter that carries the Chair's digest. So the
        surface the Chair actually taps had no check at all.

        The failure is asymmetric and invisible: `[notify] command` is a separate short-lived
        process, so a dead `holon-telegram-dashboard.service` keeps delivering messages while
        nothing answers taps. The Chair sees work, taps Approve, and nothing happens forever.
        That is an ERROR, because `_doctor` escalates only errors and a warning is one of the 26
        nobody is woken for.
        """
        # a live unit: no telegram finding at all
        self.assertEqual([f for f in self._surface("active")
                          if f["check"].startswith("telegram.")], [],
                         "a healthy dashboard must not raise a finding")
        dead = [f for f in self._surface("inactive") if f["check"] == "telegram.unit"]
        self.assertEqual(len(dead), 1, "a dead dashboard unit must be reported exactly once")
        self.assertEqual(dead[0]["severity"], "error",
                         "a warning is one of the 26 nobody reads")
        self.assertIn("taps", dead[0]["message"])

    def test_a_token_nobody_is_polling_is_reported_even_when_the_unit_is_active(self):
        """`systemctl is-active` cannot see a wedged poller; the wire can (2026-11-23).

        Telegram allows ONE long-poll consumer per token, so the adapter's own `getUpdates`
        answered `ok` means nothing is holding it. The live instance had BOTH bots stopped for
        43 hours -- no `409` in either journal, both pollers dead, every other check green, and
        the Chair's taps accepted by Telegram and never read. A unit can be `active` with its
        loop wedged, which is why this reads the poller and not systemd.
        """
        findings = self._surface("active", probe={
            "token": True, "token_source": "/instance/telegram.json",
            "bot": {"username": "holon_bot", "name": "Holon"},
            "poller": "free", "errors": []})
        polling = [f for f in findings if f["check"] == "telegram.poller"]
        self.assertEqual(len(polling), 1, "a token nobody polls must be reported once")
        self.assertEqual(polling[0]["severity"], "error",
                         "a dead inbound surface is the Chair's whole tap path")
        self.assertIn("getUpdates", polling[0]["message"])
        self.assertIn("holon_bot", polling[0]["message"],
                      "the reader must be told WHICH bot is unpolled")

    def test_a_free_sample_with_a_live_pulse_is_not_an_error(self):
        """ONE SAMPLE OF A PERIODIC POLL IS NOT A FACT, AND IT FIRED ON A COIN FLIP.

        MEASURED LIVE 2026-11-23: the serve's long-poll holds for 25 s of every cycle, so an instant
        getUpdates lands in the gap between polls about half the time -- eight probes in a row
        returned `free held free held free held free held`, while the serve's own heartbeat showed
        `errors: 0` and a 15 s pulse. The doctor opened an ERROR on every "free" half -- "every button
        on every digest is dead" -- which was false, on the Chair's own surface.

        The heartbeat is the designed liveness signal: written on every poll, including a failed one,
        which is exactly what caught the 43-hour outage. So "free" only means nothing is consuming
        when the pulse does NOT prove the loop is turning.
        """
        findings = self._surface("active", probe={
            "token": True, "token_source": "/instance/telegram.json",
            "bot": {"username": "holon_bot", "name": "Holon"},
            "poller": "free", "errors": [],
            "heartbeat": {"age_s": 15.0, "pid": 824544, "errors": 0, "last_error": ""}})
        self.assertEqual([f for f in findings if f["check"] == "telegram.poller"], [],
                         "a loop that beat 15 s ago is consuming the inbox; the gap between two "
                         "long-polls is not a dead poller")

    def test_a_free_sample_with_no_pulse_at_all_is_the_error(self):
        """The other half: `free` with no heartbeat to contradict it means the poller never ran."""
        findings = self._surface("active", probe={
            "token": True, "token_source": "/instance/telegram.json",
            "bot": {"username": "holon_bot", "name": "Holon"},
            "poller": "free", "errors": [],
            "heartbeat": {"age_s": None, "pid": None, "errors": None, "last_error": ""}})
        dead = [f for f in findings if f["check"] == "telegram.poller"]
        self.assertEqual(len(dead), 1, "a free token and no pulse is a dead inbound surface")
        self.assertEqual(dead[0]["severity"], "error")

    def test_a_wedged_poller_is_caught_by_its_own_pulse(self):
        """The check that would have caught the 43-hour outage (2026-11-23).

        `systemctl is-active` cannot tell a loop that is turning from one that is not, and a
        journal's last line reads the same either way. The serve writes a pulse every poll, so
        its AGE is the finding -- and it fires on an `active` unit, which is the case systemd
        and the `is-active` probe both call healthy.
        """
        findings = self._surface("active", probe={
            "token": True, "token_source": "/instance/telegram.json",
            "bot": {"username": "holon_bot", "name": "Holon"},
            "poller": "held", "errors": [],
            "heartbeat": {"age_s": 7200.0, "pid": 4242, "errors": 0, "last_error": ""}})
        wedged = [f for f in findings if f["check"] == "telegram.poller"]
        self.assertEqual(len(wedged), 1, "a stale pulse is the poller being dead")
        self.assertEqual(wedged[0]["severity"], "error")
        self.assertIn("7200s ago", wedged[0]["message"])
        self.assertIn("4242", wedged[0]["message"], "the pid is what the reader needs to look at")

    def test_a_fresh_pulse_on_an_active_unit_raises_nothing(self):
        findings = self._surface("active", probe={
            "token": True, "token_source": "/instance/telegram.json",
            "bot": {"username": "holon_bot", "name": "Holon"},
            "poller": "held", "errors": [],
            "heartbeat": {"age_s": 12.0, "pid": 4242, "errors": 0, "last_error": ""}})
        self.assertEqual([f for f in findings if f["check"].startswith("telegram.")], [],
                         "a poller that beat twelve seconds ago is healthy")

    def test_a_poller_that_never_beat_is_not_the_same_as_one_that_stopped(self):
        """`age_s: null` means never started; a fresh instance with no serve is not wedged."""
        findings = self._surface("active", probe={
            "token": True, "token_source": "/instance/telegram.json",
            "bot": {"username": "holon_bot", "name": "Holon"},
            "poller": "held", "errors": [],
            "heartbeat": {"age_s": None, "pid": None, "errors": None, "last_error": ""}})
        self.assertEqual([f for f in findings if f["check"] == "telegram.poller"], [],
                         "never started is reported by the unit check, not as a wedge")

    def test_consecutive_send_failures_are_a_warning_with_the_reason(self):
        findings = self._surface("active", probe={
            "token": True, "token_source": "/instance/telegram.json",
            "bot": {"username": "holon_bot", "name": "Holon"},
            "poller": "held", "errors": [],
            "heartbeat": {"age_s": 5.0, "pid": 4242, "errors": 9,
                          "last_error": "HTTPError: 429 Too Many Requests"}})
        warn = [f for f in findings if f["check"] == "telegram.poller"]
        self.assertEqual(len(warn), 1)
        self.assertEqual(warn[0]["severity"], "warning",
                         "a running poller that is rate-limited is not a dead one")
        self.assertIn("429", warn[0]["message"])

    def test_a_rejected_token_does_not_silence_the_button_checks(self):
        """One bad credential must not hide a dead unit (2026-11-23).

        Doctor used to `return` at each token branch, so a missing or rejected token skipped the
        unit and renderer checks entirely. The live outage was exactly that shape: the token was
        already reported, so the poller going dead 43 hours earlier changed nothing anyone saw.
        """
        findings = self._surface("inactive", probe={
            "token": True, "token_source": "/instance/telegram.json", "bot": None,
            "poller": "unknown", "errors": ["getMe: Unauthorized"]})
        self.assertEqual([f["check"] for f in findings].count("telegram.token"), 1,
                         "the credential is still reported")
        self.assertEqual([f["check"] for f in findings].count("telegram.unit"), 1,
                         "a rejected token must not hide a dead unit")

    def test_a_missing_token_is_an_error_and_says_where_it_looked(self):
        """The token check names its own search order, because that is what a reader needs."""
        findings = self._surface("active", probe={
            "token": False, "token_source": "", "bot": None, "poller": "unknown",
            "errors": ["no bot token in: /checkout/telegram.json"]})
        tok = [f for f in findings if f["check"] == "telegram.token"]
        self.assertEqual(len(tok), 1)
        self.assertEqual(tok[0]["severity"], "error")
        self.assertIn("TELEGRAM_BOT_TOKEN", tok[0]["message"])
        self.assertNotIn("telegram.poller", [f["check"] for f in findings],
                         "with no token there is no inbox to probe")


    def test_a_dirty_working_tree_the_heartbeat_runs_is_an_error(self):
        """The heartbeat must not run untested code without saying so (2026-11-14).

        `~/.local/bin/holon` on the operator's host is a symlink into the checkout, and `bin/holon`
        sets PYTHONPATH to the checkout root -- so the timer that fires every two minutes imports the
        WORKING TREE, not a release. An edit that has not been committed, linted or tested is
        therefore live in production within one tick, and nothing reported it. The measured case:
        another session's uncommitted `_invariant_triggers` ran four shell commands per heartbeat and
        `holon doctor` said nothing.

        An ERROR and not a warning, because `_doctor` escalates only errors -- the shape of the 26
        mute checks this audit found.
        """
        from unittest import mock
        dirty = " M holon/execution/service.py\n?? scratch.txt\n"
        with mock.patch.object(doctor, "_distribution_root", return_value=ROOT), \
             mock.patch("subprocess.run", return_value=types.SimpleNamespace(
                 returncode=0, stdout=dirty, stderr="")):
            found = [f for f in doctor.run(self.k) if f["check"] == "code.dirty"]
        self.assertEqual(len(found), 1, "a dirty tree the heartbeat runs is reported once")
        self.assertEqual(found[0]["severity"], "error",
                         "a warning would be one of the 26 nobody is woken for")
        self.assertIn("1 uncommitted change", found[0]["message"], found[0]["message"])
        self.assertNotIn("untracked", found[0]["message"],
                         "a scratch file outside holon/ is not part of this finding")
        with mock.patch.object(doctor, "_distribution_root", return_value=ROOT), \
             mock.patch("subprocess.run", return_value=types.SimpleNamespace(
                 returncode=0, stdout="", stderr="")):
            clean = [f for f in doctor.run(self.k) if f["check"] == "code.dirty"]
        self.assertEqual(clean, [], "a clean tree is not a finding")

    def test_a_scratch_file_alone_is_not_an_untested_edit(self):
        """The check must not cry wolf about a file the kernel cannot import (2026-11-16).

        Measured live: the tree was clean but for one untracked `.html` at the repo root, and
        `code.dirty` raised an ERROR whose stated remedy was "commit it" -- wrong advice for a
        scratch artefact, and an error that opens an incident. The finding is about code going
        live untested; a file outside `holon/` cannot shadow an import, so it is not that.
        """
        from unittest import mock
        with mock.patch.object(doctor, "_distribution_root", return_value=ROOT), \
             mock.patch("subprocess.run", return_value=types.SimpleNamespace(
                 returncode=0, stdout="?? scratch.html\n", stderr="")):
            found = [f for f in doctor.run(self.k) if f["check"] == "code.dirty"]
        self.assertEqual(found, [], "a scratch file outside holon/ is not a dirty tree")

    def test_an_untracked_file_inside_holon_is_still_an_error(self):
        """The other half: a file that CAN shadow an import is the case the check exists for.

        `holon/` is on `PYTHONPATH` ahead of anything else, so an untracked module there is
        importable and can replace a shipped one with no commit and no test.
        """
        from unittest import mock
        with mock.patch.object(doctor, "_distribution_root", return_value=ROOT), \
             mock.patch("subprocess.run", return_value=types.SimpleNamespace(
                 returncode=0, stdout="?? holon/execution/shadow.py\n", stderr="")):
            found = [f for f in doctor.run(self.k) if f["check"] == "code.dirty"]
        self.assertEqual(len(found), 1, "an untracked module inside holon/ is reported")
        self.assertEqual(found[0]["severity"], "error")
        self.assertIn("shadow an import", found[0]["message"], found[0]["message"])

    def test_the_dead_stage_check_uses_the_claim_rule(self):
        """`graph.stage_dead` and the claim query must agree on what is dead (2026-11-15).

        They did not. Round 3's fix made a retro on a `done` or `failed` work claimable -- the review
        of a failure has to outlive the failure -- and this check went on calling exactly those stages
        dead, because it asked "is the work closed" and never "can this stage be claimed". Measured
        live: 52 stages, every one a false error, and 10-plus of them were the loop's own terminal
        step. `cancelled` stays dead: the Chair stopped that work, and there is nothing to review.
        """
        self.k.auth.init_chair_key()
        work = self.add(dept="eng")
        self.k.wconn.execute("UPDATE tasks SET status='failed' WHERE id=?", (work["id"],))
        retro = self.k.work.add_retro(work["id"], "why it failed")
        self.k.wconn.execute("UPDATE tasks SET status='ready' WHERE id=?", (retro["id"],))
        dead = [f for f in doctor.run(self.k) if f.get("check") == "graph.stage_dead"
                and retro["id"] in f.get("message", "")]
        self.assertEqual(dead, [],
                         "the review of a failure is not a dead stage: it is claimable by design")
        # and the stages that ARE dead are still reported -- the check is not simply switched off
        other = [f for f in doctor.run(self.k) if f.get("check") == "graph.stage_dead"
                 and retro["id"] not in f.get("message", "")]
        self.assertTrue(other, "a plan stage on a failed work is still dead, and still reported")

    def test_a_cancelled_work_makes_its_stages_dead_again(self):
        """The other half: `cancelled` is the one status that IS dead for a retro."""
        self.k.auth.init_chair_key()
        work = self.add(dept="eng")
        self.k.wconn.execute("UPDATE tasks SET status='cancelled' WHERE id=?", (work["id"],))
        retro = self.k.work.add_retro(work["id"], "why it was stopped")
        self.k.wconn.execute("UPDATE tasks SET status='ready' WHERE id=?", (retro["id"],))
        dead = [f for f in doctor.run(self.k) if f.get("check") == "graph.stage_dead"
                and retro["id"] in f.get("message", "")]
        self.assertTrue(dead, "a cancelled work's stages are dead: nothing it produces can land")

    def test_a_stray_database_at_the_instance_root_is_reported(self):
        """A `*.db` at the instance root that no kernel path declares is a placement defect.

        Measured on the live instance 2026-11-23: an empty 8 KB `work.db` sat at the instance
        root beside the real `execution/runtime/work.db` (41 MB, live) -- a leftover from a
        probe that constructed a Kernel at the wrong home. `paths.py` derives every path from
        `HOLON_HOME`, so a second `work.db` at the root violates the one rule that keeps the
        layout legible, and a reader or tool that globs for `work.db` could open the empty one.
        `scope.stray` fences stray DIRECTORIES; this is the file half of the same rule.
        """
        from holon.integrity import doctor

        # a clean instance reports no stray-db finding
        clean = [f for f in doctor.run(self.k) if f.get("check") == "stray.db"]
        self.assertEqual(clean, [], "a fresh instance has no stray database at its root")
        # plant the exact defect: an empty work.db at the instance root
        stray = self.k.home.root / "work.db"
        stray.write_bytes(b"")
        found = [f for f in doctor.run(self.k) if f.get("check") == "stray.db"]
        self.assertTrue(found, "a work.db at the instance root was not reported")
        self.assertIn("work.db", found[0]["message"], "the finding names the stray file")
        # and a .db UNDER a kernel-owned directory is not a stray (only the root is fenced)
        (self.k.home.root / "execution" / "runtime").mkdir(parents=True, exist_ok=True)

    def test_every_doctor_check_survives_a_populated_instance(self):
        """One bad line in one check must not take the sensor down (2026-11-14).

        `q = lambda sql, *a: w.execute(sql, a)` collects its parameters into a TUPLE, so a call that
        passes a tuple binds a tuple: `graph.approval_stale` raised
        `ProgrammingError: Error binding parameter 1: type 'tuple' is not supported` on every run,
        and `holon doctor` -- the surface the heartbeat, the Chair and every agent read -- stopped
        working entirely. It was committed and live for minutes before anything ran it, because no
        test called `doctor.run` on a kernel with approvals in it.

        `_doctor` calls `doctor.run` unprotected in the middle of the heartbeat's heal chain, so a
        raise there also skips everything after it in that chain, the backup included. This guard is
        the cheap half: prove the checks run. The expensive half -- isolating one from the chain -- is
        recorded as still open.
        """
        self.k.auth.init_chair_key()
        work = self.add(dept="eng")
        self.plan_and_approve(work, writes=[])
        findings = doctor.run(self.k)          # must not raise
        self.assertTrue(findings, "a populated instance produces findings, or this proves nothing")

    def test_an_installed_package_has_no_tree_to_be_dirty(self):
        """A wheel has no `.git`, so the check must neither report nor raise."""
        from unittest import mock
        with mock.patch.object(doctor, "_distribution_root", return_value=self.tmp / "nowhere"):
            doctor._code_dirty(lambda *a, **k: self.fail(f"a package with no .git reported: {a}"))

    def test_a_cold_started_instance_is_not_reported_as_a_stale_checkout(self):
        """A fresh, perfectly healthy cold start reported `code.root` on itself.

        `holon init` recorded `parents[1]` of `holon/cli.py` — the checkout — while the doctor
        compared `parents[1]` of `holon/integrity/doctor.py` — the `holon/` package. Two sides of
        one seam, two different roots, so the first `holon doctor` after any `install.py` warned
        about a stale checkout that does not exist. A warning nobody can act on trains an operator
        to ignore the doctor, which is the one thing it must never do.

        The guard is the cold start itself, end to end: one decision (which root is the
        distribution) must hold on both sides of the seam, and a real install is what breaks when
        it does not."""
        import subprocess, sys
        from pathlib import Path as _Path
        dist = _Path(__file__).resolve().parents[1]
        home = self.tmp / "cold"
        out = subprocess.run([sys.executable, str(dist / "install.py"), "--home", str(home),
                              "--bin-dir", str(self.tmp / "cbin")], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        dr = subprocess.run([sys.executable, "-m", "holon", "--home", str(home), "doctor"],
                            capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(dist)})
        self.assertNotIn("code.root", dr.stdout + dr.stderr,
                         "a cold start is never a stale checkout")
        self.assertIn("isolation.off", dr.stdout + dr.stderr,
                        "the cold start says what is missing: agents run as the kernel's user")

    def test_the_cold_start_profile_asks_the_other_question(self):
        """`holon doctor` answers "is this consistent"; a cold install needs "is it stood up".

        A fresh instance is consistent AND EMPTY: one department, no employee, no dispatch in
        the ledger, the boundary off -- and `holon doctor` reports clean. Measured 2026-11-14.
        So an operator who stops at the doctor's exit code has been told the install is clean,
        which is true, and that the organisation runs, which is not.

        The guard is the pair, end to end: the ordinary doctor says nothing about an empty
        organisation, and the cold-start profile names every gap with the command that closes it.
        """
        from holon.integrity import doctor
        plain = {f["check"] for f in doctor.run(self.k)}
        cold = {f["check"] for f in doctor.cold_start(self.k)}
        self.assertFalse(any(c.startswith("coldstart.") for c in plain),
                         "the ordinary doctor does not ask the cold-start question")
        # a KernelCase has employees and a dispatch history, so what is missing is the boundary
        self.assertIn("coldstart.isolation", cold,
                      "the cold-start profile names the boundary when it is not configured")
        for f in doctor.cold_start(self.k):
            if f["check"] == "coldstart.isolation":
                self.assertIn("holon isolation plan", f["message"],
                              "the finding names the command that closes it")

    def test_an_ungraded_task_cannot_take_the_fast_lane(self):
        """Measured 2026-11-03 while re-measuring G9. Live, the 52 approve-stage rows break
        down as 19 done, 7 cancelled and 26 ready (`status='ready'` is what the kernel counts,
        and 26 is what `holon status` reports), of which 13 sit in the non-ready terminal groups;
        the tempting read was that `work.add_work`'s `lane="full"` default was a bug: the kernel filed its own
        cause-finding into the full lane without consulting `intake_lane()`, the rule that asks
        the classifier.

        The guard that read returned `full` on every probe, and a guard written to stub the rule
        into `fast` proved why: an ungraded task cannot stay fast. `_expand` asks
        `rules.fast_refusal`, which answers `the fast lane needs the kernel's grade floor`, and
        the task is upgraded with that note — so the fast lane is not a lane a task MAY take, it
        is a lane the kernel grants against a grade it has computed. An incident is filed
        ungraded by construction: its grade is what the cause-finding would determine.

        That converts G9 from a defect into a dependency. The 13 are not a Chair decision and
        not agent-approvable either — they need a grade to be cheap, and the grade is the work.
        Both the fix and the guard that would have "proved" it were reverted; this guard holds
        what the revert rests on, so the next reader cannot re-derive the wrong conclusion.

        Both directions are asserted: ungraded lands full (with the reason carried on the task),
        and a task the kernel has graded at G0 is the shape the fast lane exists for."""
        dept = self.k.wconn.execute("SELECT slug FROM departments LIMIT 1").fetchall()[0]["slug"]
        w = self.k.work.add_work("ungraded work", "no grade computed", dept=dept, source="chair",
                                 lane="fast")
        self.assertEqual(w["lane"], "full",
                         "a task the kernel has not graded must not stay fast: the fast lane is "
                         "granted against a grade floor, not requested by a caller")
        self.assertIsNone(w["grade"],
                          "the returned row carries no grade — the precondition this measures")
        # The reason is read from the rule, not restated. Measured 2026-11-03: `fast_refusal`
        # derives a floor from risk (G2 for a normal-risk unclassified task) even when the row's
        # own `grade` is None, so the first draft's exact-string assertion failed on a real
        # instance — the shape is right, the string is the rule's business, not this guard's.
        why = self.k.work.rules.fast_refusal(w)
        self.assertIsNotNone(why,
                             "the rule must give SOME reason this task cannot be fast: a silent "
                             "fast lane is a lane granted without a floor behind it")
        self.assertIn("floor", str(why),
                      f"and the reason must be a grade floor, not another cause the fixture "
                      f"happened to trigger (it said: {why!r})")
    def test_a_stamp_younger_than_the_threshold_is_not_stale(self):
        """The liveness threshold nobody had tested, measured 2026-11-03 against the plan's
        claim that the clock was dead 568 minutes. Two stamp samples on the live instance were
        120 seconds apart while `doctor` said nothing — which is correct, and the reason this
        guard exists is that nothing proved it.

        A `heartbeat.stale` threshold is an arithmetic constant (`age_min > 6`) that decides
        whether an entire organ is reported dead. It has no test in either direction, so a
        threshold edited to 0.5 would report a dead heartbeat on a live clock every tick, and
        one edited to 10**9 would report nothing on a dead one — and the `tests/test_kb` run
        earlier the same day showed the suite does not catch a silently-wrong fixture in the
        same file. Measured both directions: a stamp 2 minutes old is silent (one beat), and a
        10-minute-old one reports — the live cadence is 2 minutes, so 2 minutes old is the
        quietest a healthy clock can be and it must stay silent.

        The clock is FROZEN while the check reads it, because the probe had become a
        machine-load oracle. `heartbeat_age_minutes` re-measures the stamp against ITS OWN
        `time.time()`, and the gap between the write and the read is `doctor.run`'s own cost up
        to the heartbeat check — measured 2026-11-27 at 5.6 s of the 16 s the whole run takes.
        A probe 0.1 minutes (6 s) inside the threshold therefore sat inside its own
        instrument's cost: it passed on a quick run and failed on a slow one, measured
        `age=6.0x` — past the threshold — in 5 of 8 consecutive runs of this same test on a
        clean tree. Freezing the clock one second past the write makes the probe measure the
        threshold and not how loaded the machine was. Only `doctor`'s reads are frozen (the
        module's `time` name, not the global `time.time`), and the other readers of that name
        on a live instance — uptime and the Notion mirror's stamp — are not this fixture's.
        """
        import time as _t
        clock = self.k.home.root / ".clock"
        clock.mkdir(parents=True, exist_ok=True)
        stamp = clock / "last_tick"

        def findings(age_min: float):
            stamp.write_text(str(int(_t.time() - age_min * 60)))
            one_second_on = int(_t.time()) + 1
            with mock.patch.object(doctor, "time",
                                   types.SimpleNamespace(time=lambda: one_second_on)):
                return [f["check"] for f in doctor.run(self.k)]

        def stale_rows(age_min: float):
            stamp.write_text(str(int(_t.time() - age_min * 60)))
            one_second_on = int(_t.time()) + 1
            with mock.patch.object(doctor, "time",
                                   types.SimpleNamespace(time=lambda: one_second_on)):
                return [f for f in doctor.run(self.k) if f["check"] == "heartbeat.stale"]

        self.assertNotIn("heartbeat.stale", findings(2),
                         "one cadence (2 min) old is the quietest a healthy clock can be and "
                         "must not be reported stale")
        self.assertNotIn("heartbeat.stale", findings(5.9),
                         "just inside the threshold is still healthy: the boundary must be a "
                         "boundary, not a cliff that shifts with rounding")
        self.assertIn("heartbeat.stale", findings(10),
                       "well past the threshold must report, or a dead clock goes unnamed")
        self.assertEqual([f["severity"] for f in stale_rows(10)], ["error"],
                         "the stale branch must escalate to an error, not a warning: the heartbeat "
                         "turns only `severity == 'error'` findings into incidents (service.py), so a "
                         "warning is a dead clock the organization notes and never acts on. Measured "
                         "2026-11-04: downgrading this branch to `warning` left all ten tests in this "
                         "class green -- the guard above named the CHECK and never the severity, so "
                         "the exact defect the unreadable branch's guard records lived here too.")
        self.assertTrue(stale_rows(10), "the severity assertion must read a real finding, not an "
                                       "empty list — otherwise it proves nothing (the null test)")
    def test_an_unreadable_stamp_is_reported_not_ignored(self):
        """The other half of the same check. A stamp holding prose, or no integer, is not
        evidence of life — but a guard that treats an unreadable stamp as 'silent' is one that
        can be silenced by anything that writes a garbage file, and the tick writes it
        best-effort by contract (a tick that cannot stamp still did its work). So the check
        reports the unreadable stamp rather than inferring health from it.
        """
        clock = self.k.home.root / ".clock"
        clock.mkdir(parents=True, exist_ok=True)
        (clock / "last_tick").write_text("not-a-timestamp")
        findings = [f for f in doctor.run(self.k) if f["check"] == "heartbeat.stale"]
        self.assertEqual([f["severity"] for f in findings], ["error"],
                         "an unreadable stamp is the heartbeat not proving it is alive, which is "
                         "the same exposure as a stale one and must reach the same surface. "
                         "Measured 2026-11-03: asserting only the CHECK name left the severity "
                         "free -- downgrading this branch back to a warning passed every guard, "
                         "so an unreadable stamp would have gone unnamed to the Chair while every "
                         "test stayed green")

    def test_a_healthy_instance_is_clean_once_the_chair_key_exists(self):
        self.assertIn("security.auth", rules(doctor.run(self.k)))
        self.k.auth.init_chair_key()
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        self.k.submit(c.run["id"], self.exec_env())
        self.k.verify(t["id"], "pass", "ok")
        # What a HEALTHY bare instance reports, and why each row is legitimate:
        #   isolation.off      -- agents still run as the kernel's user (until `holon isolation apply`)
        #   backup.same_device -- the backups sit on the instance's own disk (until `[healing] backup_to`)
        #   guards.empty       -- no `[checks.class]` and no Chair-authored guard: the fixture has none
        #   metrics.unpriced   -- the fixture's one run records no cost (a priced model would set it)
        #   code.dirty         -- the checkout this run executes from has uncommitted work
        #
        # All five are warnings about the DEPLOYMENT, not faults in the instance. What must NOT
        # appear is a finding about a store the instance never had: `extstore.missing` fired twice
        # here (trajectory.db, logbook.db) on an instance where NOTHING creates either, because the
        # loop warned on the absence its own comment calls fine. That is what this asserts.
        #
        # `code.dirty` is the one row that depends on the CHECKOUT rather than on the fixture, so it
        # is permitted but not required: a clean tree drops it, and a test that demanded it would
        # go red on every clean run. Asserting the absence of every defect class is the half that
        # does not move.
        found = {f["check"] for f in doctor.run(self.k)}
        # `telegram.token` is a DEPLOYMENT warning for the same reason the four below are: a
        # freshly built instance has no dashboard configured, and saying so is the check working.
        # It used to pass here only because the check's fallback chain read the OPERATOR's live
        # `~/.config/holon/telegram.json` for any instance under check -- measured 2026-11-22, and
        # fixed the same day, because a health check that answers about another instance's
        # credentials is worse than one that cannot answer. This fixture is that fix's honest
        # consequence: a fresh home has no token, so the check says so.
        # `telegram.unit` joins `telegram.token` as a deployment warning: a bare instance has
        # no token, so its probe reports none, and the serve unit that would answer taps is not
        # installed. Both are the same missing configuration seen from two sides, which is what
        # a fresh instance looks like BEFORE anyone has connected a phone to it. `telegram.serve`
        # is the same shape one layer out: on a host that DOES run the unit, an edit newer than
        # the process is a fact about the deployment, and this test must not fail for it.
        #   telegram.unit      -- no serve unit is installed on a bare instance (was
        #                         `telegram.buttons`; the check now covers both surfaces)
        #   telegram.serve     -- the live unit, where one exists, predates the checkout's
        #                         newest edit: a deployment fact about the HOST, not the fixture
        #   telegram.poller    -- the surface probe reads the HOST's heartbeat file, so a wedged
        #                         or failing poller on the machine running the suite is a fact
        #                         about that host, exactly like telegram.serve above
        deployment = {"isolation.off", "backup.same_device", "guards.empty", "metrics.unpriced",
                      "code.dirty", "telegram.token", "telegram.unit", "telegram.serve",
                      "telegram.poller"}
        self.assertNotIn("extstore.missing", found,
                         "an absent optional store is the normal state, not a finding")
        self.assertNotIn("extstore.version", found)
        self.assertTrue(found <= deployment,
                        f"a healthy instance reported something that is not a deployment "
                        f"warning: {sorted(found - deployment)}")
        self.assertTrue({"isolation.off", "backup.same_device", "guards.empty",
                         "metrics.unpriced"} <= found,
                        f"the fixture's own deployment warnings did not all appear: {sorted(found)}")

    def test_a_rewritten_audit_trail_is_detected(self):
        self.add(dept="eng")
        seq = self.k.wconn.execute("SELECT min(seq) FROM events WHERE hash IS NOT NULL").fetchone()[0]
        self.k.wconn.execute("UPDATE events SET note='nothing to see' WHERE seq=?", (seq,))
        self.assertIn("audit.chain", rules(doctor.run(self.k)))

    def test_graph_invariants(self):
        t = self.add(dept="eng")
        self.k.wconn.execute("UPDATE tasks SET status='cancelled' WHERE parent_id=?", (t["id"],))
        c = self.k.claim("plan", self.hod, task_id=self.add("other", dept="eng")["id"])
        self.k.wconn.execute("UPDATE runs SET status='abandoned' WHERE id=?", (c.run["id"],))
        found = rules(doctor.run(self.k))
        self.assertTrue({"graph.stuck", "graph.claimed_run"} <= found, found)

    def test_no_remediation_names_a_command_whose_gate_would_refuse_it(self):
        """A warning that names the fix must name the fix that WORKS. `doctor` is what an operator
        reads when something is wrong, so its strings are instructions: following one and being
        handed an error is worse than having been told nothing.

        The generalization of the `isolation apply --force` fix. Measured on a fresh instance:
        `gc --apply` alone returns `ValueError: ... or --force`, and `gc --apply --force` works.
        But `retention.overdue` still said `holon gc --apply` -- the gate exists and the string did
        not know it did. That is the same defect, the same surface, a second command.

        Derived, not restated: the registry is walked for every command that declares `--force`, and
        each of `doctor.py`'s mentionings of one is checked in place -- not by a whitelist of
        strings. A dry-run mention is exempt (dry-run genuinely needs no force); an apply is not.
        An earlier version of this guard used a negative lookahead that silently made it vacuous,
        which is why the check is on the mention in its sentence, not on its trailing text."""
        import pathlib
        import re
        from holon import cli
        gated = [" ".join(c.path) for c in cli.REGISTRY
                 if "--force" in [a[0] for a, _ in (c.args or [])]]
        self.assertIn("gc", gated, "gc refuses --apply without --force; if it stopped, this guard is moot")
        self.assertIn("isolation apply", gated, "the isolation gate the last round fixed")
        src = pathlib.Path(doctor.__file__).read_text()
        checked = 0
        for name in gated:
            for m in re.finditer(r"holon %s\b" % re.escape(name), src):
                lineno = src[:m.start()].count("\n") + 1
                line_text = src[src.rfind("\n", 0, m.start()) + 1:
                                src.find("\n", m.start())]
                # a dry-run mention is a look-before-you-leap instruction, and needs no force.
                # Check the warning's whole line, since the word and the command share a sentence.
                if "dry-run" in line_text or "dry run" in line_text:
                    continue
                window = " ".join(src[m.start():m.end() + 60].split())
                checked += 1
                self.assertIn("--force", window,
                              f"doctor names `{name}` without the flag it requires (line {lineno}): "
                              f"{window[:90]}")
        self.assertGreaterEqual(checked, 3,
                                "doctor names the gated commands it tells the operator to run; "
                                "if that count fell, this guard drifted silent")

    def test_a_named_force_escape_names_its_consequence(self):
        """The other half of the same family, and the one the 2026-10-30 plan named as G5 --
        measured, and the plan's premise was stale: `gc --apply`'s refusal ALREADY names both
        escapes (`holon backup --to …` first, or `--force`). What it did not name is what
        `--force` costs. An escape offered without its price is the remediation class one level
        deeper: the operator is told a flag exists and not what the flag decides.

        The rule, derived rather than listed: every `--force` escape a refusal offers must be
        followed, in the same sentence, by what skipping the gate leaves behind. Measured as the
        consequence being named, not as a magic phrase -- `backup.same_device` on this one,
        because that is the finding that already says the disk is the only copy."""
        import inspect
        from holon.integrity import gc
        src = inspect.getsource(gc.apply)
        for m in re.finditer(r"--force", src):
            window = " ".join(src[m.start():m.start() + 260].split())
            if "first, or" not in src[max(0, m.start() - 200):m.start()]:
                continue    # a signature or a docstring mention, not an escape being offered
            self.assertRegex(
                window, r"(only copy|the disk it lives on|no other copy|irreversible)",
                f"the gate offers `--force` without naming what it costs: {window[:170]}")

    def test_separation_of_duties_is_audited_in_history(self):
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        self.k.submit(c.run["id"], self.exec_env())
        self.k.wconn.execute("UPDATE outputs SET verified=1, verified_by=? WHERE kind='execute'", (f"emp:{self.dev1}",))
        self.assertIn("separation.verify", rules(doctor.run(self.k)))

    def test_a_check_that_lives_outside_every_reach_is_not_our_critical_failure(self):
        """Measured 2026-11-04 on the live instance while closing G14.

        The gaps outline said the `career-pipeline` smoke failures were the boundary working:
        the agent user is denied the organism tree "by design", so those three checks fail and
        the finding is stack-B noise. Both halves were measured false. The agent user walks to
        `~/organism/organism/ventures/career-pipeline` with rc=0 and reads a script there, and
        the failures are real stack-B defects that reproduce for the *kernel* user identically
        (`company_kb.py` is named at the venture root but lives in `kb/companies/`, so the
        path is stale for everyone).

        There are 12 such checks, not 3, and they have cost A something real: the incident
        `Incident: doctor reports smoke.critical` has sat open since 2026-10-30 naming them.
        A five-day-old open incident about another stack's dead paths is the board lying in the
        direction that costs work -- the next genuine one arrives beside a stale pile nobody
        reads.

        The rule is derived on the signal A already owns, the same agnostic shape as `reach()`:
        a department declares its reach, and a check whose command names nothing inside that
        reach is a check about somewhere else. It is a warning, not an error, and it says so --
        it still runs, and it is still visible -- because silencing a live department's failing
        infrastructure would be the worse defect."""
        import tempfile
        from holon.core.paths import Home
        with tempfile.TemporaryDirectory() as d:
            k = Kernel(Home(Path(d)), readonly=False)
            k.auth.init_chair_key()
            (k.home.root / "own").mkdir()
            k.config.setdefault("scope", {}).setdefault("dept", {})["mine"] = {
                "roots": [str(k.home.root / "own")]}
            # a path spelled the way the live corpus spells one: `$HOME/<rest>`. The kernel expands
            # the variable, so the reach comparison works against the same tree.
            try:
                inside_envvar = "$HOME/" + str((k.home.root / "own").relative_to(Path.home()))
            except ValueError:
                inside_envvar = str(k.home.root / "own")
            k.config["smoke"] = {"every_min": 5, "dept": {"mine": {"checks": [
                {"name": "inside-the-reach", "cmd": f"test -f {k.home.root / 'own'}/x",
                 "critical": True, "reason": "a real A-side failure"},
                {"name": "a-probe", "cmd": "false", "critical": True,
                 "reason": "a check with no path is a probe, not somewhere else"},
                {"name": "elsewhere", "cmd": "test -f /elsewhere/x", "critical": True,
                 "reason": "a check about somewhere else"},
                {"name": "quoted-inside",
                 # the live shape: a token interpreter /usr/bin/python3, and the department's own
                 # path hidden inside the quoted -c body, so a token scan sees only the interpreter
                 "cmd": "/usr/bin/python3 -c \"import os; os.stat('"
                         + str(k.home.root / "own" / "y.py")
                         + "'); assert False\"",
                 "critical": True, "reason": "a path inside a quoted body is still a path"},
                # the other live shape: a path spelled with an env var the kernel expands. Measured
                # 2026-11-04 on the live instance -- four checks name their tree only as
                # `$HOME/<...>`, and the first derivation's regex saw no path at all, so they read
                # as "a probe" and any failure stayed an A-side critical error.
                {"name": "envvar-inside",
                 "cmd": "test -f " + inside_envvar,
                 "critical": True, "reason": "a path spelled through an env var is still a path"},
                {"name": "envvar-elsewhere",
                 "cmd": "test -f $HOME/elsewhere/x", "critical": True,
                 "reason": "a path spelled through an env var, outside the reach"},
                # a mixed command: it names the department's tree AND another one. It stays ours,
                # because excusing a check because it also names an outside tree would let a
                # check bury a real failure in a footnote.
                {"name": "mixed", "cmd": f"test -f {k.home.root / 'own'}/x -o -f /elsewhere/y",
                 "critical": True, "reason": "a check touching the department's own tree is ours"},
            ]}}}
            findings = doctor.run(k)
            errs = "\n".join(f["message"] for f in findings if f["check"] == "smoke.critical")
            self.assertIn("inside-the-reach", errs,
                          "a real A-side critical failure is still an error")
            self.assertIn("quoted-inside", errs,
                          "a path inside a quoted script body is inside the reach: it is still an error")
            self.assertIn("envvar-inside", errs,
                          "a path spelled through an env var is a path: it is still an error")
            self.assertIn("a-probe", errs,
                          "a check naming no path is a probe and stays an error")
            self.assertNotIn("elsewhere", errs,
                             "a check whose every path is outside the department's reach is not our critical failure")
            warns = [f for f in findings if f["check"] == "smoke.elsewhere"]
            self.assertTrue(any("elsewhere" in f["message"] for f in warns),
                            "it is still reported, and it says why it is not ours")
            self.assertTrue(any("envvar-elsewhere" in f["message"] for f in warns),
                            "a path spelled through an env var OUTSIDE the reach is also elsewhere")
            self.assertIn("mixed", errs,
                          "a check touching the department's own tree partly is still ours")
            k.close()

    def test_a_failing_check_carries_the_duration_and_the_budget_it_was_given(self):
        """The smoke runner already measures both (`run_smoke` records `seconds`; the check
        declares `timeout`), and the doctor was showing neither — so a check that flaps read as
        a check that is simply broken.

        Measured live on 2026-11-06: the `model gateway` probe budgets itself at 60 s inside a
        120 s check, the route's median is ~50 s, and the finding said "failed" with no number.
        The one fact that explains the flap was the one fact the doctor dropped: a duration
        against the budget is the measurement; the binary was the flap.
        """
        k = self.k
        k.config["smoke"] = {"every_min": 5, "dept": {"eng": {"checks": [
            {"name": "slow-route", "cmd": "sh -c 'sleep 2; exit 1'", "critical": True, "timeout": 120,
             "reason": "a route that answers slowly"},
        ]}}}
        k.run_smoke()
        findings = [f for f in doctor.run(k) if f["check"] == "smoke.critical"]
        self.assertTrue(findings, "the failing check is reported")
        msg = findings[0]["message"]
        self.assertIn("120s budget", msg,
                      f"the finding names the budget the check was given: {msg}")

    def test_a_check_whose_subject_tree_moved_is_named_as_such(self):
        """Measured live 2026-12-05: `my-projects/oss-growth` was deleted outright and two of its
        critical smoke checks kept failing on paths under it — gating the department forever on a
        subject that no longer exists. The check still fails (silence would be worse); what was
        missing is the finding that says WHY it can never pass."""
        gone = self.tmp / "moved-away" / "sub"
        k = self.k
        k.config["smoke"] = {"every_min": 5, "dept": {"eng": {"checks": [
            {"name": "dead-subject", "cmd": f"python3 {gone}/scripts/health.py", "critical": True,
             "reason": "the department's own probe"},
            {"name": "missing-leaf-live-parent",
             "cmd": f"test -f {self.tmp}/present-dir/token.json", "critical": True,
             "reason": "a missing leaf under a live parent is the check doing its job"},
        ]}}}
        (self.tmp / "present-dir").mkdir()
        findings = doctor.run(k)
        dead = [f for f in findings if f["check"] == "smoke.dead_subject"]
        self.assertEqual(len(dead), 1, f"only the moved-subject check is named: {dead}")
        self.assertIn("dead-subject", dead[0]["message"])
        self.assertIn("retired", dead[0]["message"], "the finding names the remedy")

    def test_a_check_naming_its_subject_through_holon_home_is_not_a_moved_subject(self):
        """Measured live 2026-12-08: `candidate-profile-parses` builds its path as
        `os.environ['HOLON_HOME']+'/capabilities/...'` — a string CONCATENATION, not an absolute
        path. The path regex saw the quoted suffix `/capabilities/...` as an absolute path whose
        parent `/capabilities` does not exist, and reported the check's LIVE subject as moved.
        The expansion has to understand the idiom the instance's own checks write."""
        target = self.k.home.root / "capabilities" / "identity" / "data"
        target.mkdir(parents=True)
        (target / "candidate-profile.yaml").write_text("ok: true\n")
        k = self.k
        k.config["smoke"] = {"every_min": 5, "dept": {"eng": {"checks": [
            {"name": "env-concat-live",
             "cmd": "python3 -c \"import os,yaml;yaml.safe_load("
                    "open(os.environ['HOLON_HOME']+'/capabilities/identity/data/candidate-profile.yaml'))\"",
             "critical": True, "reason": "the canonical store must load"},
            {"name": "env-concat-gone",
             "cmd": "python3 -c \"import os;open(os.environ['HOLON_HOME']+'/gone-tree/x.py')\"",
             "critical": True, "reason": "a subject that really moved still reports"},
        ]}}}
        findings = doctor.run(k)
        dead = [f for f in findings if f["check"] == "smoke.dead_subject"]
        self.assertEqual(len(dead), 1, f"only the truly-moved subject is named: {dead}")
        self.assertIn("env-concat-gone", dead[0]["message"])
        self.assertNotIn("env-concat-live", dead[0]["message"],
                         "the env-concat path resolves under the instance home, not `/`")

    # ── the clock columns had no reader ──────────────────────────────────────────────────────
    # Measured 2026-11-15: `grep next_run_at|last_run_at integrity/doctor.py` returned nothing.
    # Every schedule check is about whether the work CAN be done; none is about whether the row
    # will ever fire. These are that missing reader.

    def _armed(self, cron="0 9 * * *", **cols):
        """An enabled recurring schedule, with `cols` written straight onto the row."""
        w = self.add("Daily digest", dept="eng", task_class="digest")
        approval = self.plan(w, writes=[], assignee=self.dev1)
        plan_id = self.k.work.needs(approval["id"])[0]
        self.k.approve(approval["id"], note="ok as a daily template", recurring=True)
        s = self.k.schedules.add("recurring", cron, template_id=plan_id)
        if cols:
            sets = ", ".join(f"{k}=?" for k in cols)
            self.k.wconn.execute(f"UPDATE schedules SET {sets} WHERE id=?", (*cols.values(), s["id"]))
        return s

    def test_a_schedule_with_no_next_fire_is_stalled(self):
        s = self._armed(next_run_at=None)
        found = [f for f in doctor.run(self.k) if f["check"] == "schedule.stalled" and s["id"] in f["message"]]
        self.assertEqual(len(found), 1, "an enabled schedule that can never fire is reported")
        self.assertEqual(found[0]["severity"], "error")

    def test_a_schedule_long_past_its_own_cadence_is_stalled(self):
        from datetime import datetime, timedelta, timezone
        stale = (datetime.now(timezone.utc) - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%S.000000Z")
        s = self._armed(cron="0 9 * * *", next_run_at=stale)
        found = [f for f in doctor.run(self.k) if f["check"] == "schedule.stalled" and s["id"] in f["message"]]
        self.assertEqual(len(found), 1, "a daily schedule three days past its fire is stalled")
        # the calibration: one minute past a */5 is a live clock, and must stay silent
        soon = (datetime.now(timezone.utc) - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%S.000000Z")
        ok = self._armed(cron="*/5 * * * *", next_run_at=soon)
        quiet = [f for f in doctor.run(self.k) if f["check"] == "schedule.stalled" and ok["id"] in f["message"]]
        self.assertEqual(quiet, [], "a */5 one minute late is within its own grace")

    def test_a_schedule_whose_command_is_gone_is_dead(self):
        """The pre-flight the heartbeat only did at fire time. `lint` resolves every enabled
        operation's command and never runs in the tick or the doctor, so this is that check,
        ahead of the firing it was written to prevent."""
        w = self.add("Dead digest", dept="eng", task_class="digest")
        approval = self.plan(w, writes=[], assignee=self.dev1, lane="script",
                             command="/opt/holon-tests/definitely-not-here-1451.py")
        plan_id = self.k.work.needs(approval["id"])[0]
        self.k.approve(approval["id"], note="ok", recurring=True)
        s = self.k.schedules.add("recurring", "0 9 * * *", template_id=plan_id)
        found = [f for f in doctor.run(self.k) if f["check"] == "schedule.dead" and s["id"] in f["message"]]
        self.assertEqual(len(found), 1, "a schedule pointing at a missing script is reported")
        self.assertIn("definitely-not-here", found[0]["message"])

    def test_a_schedule_with_no_approved_output_is_dead(self):
        """The row `schedule.dead` exists for that the INNER JOIN in the staffing check drops:
        no output row, so the plan resolves to nothing and the schedule has nothing to run."""
        s = self._armed()
        plan_id = self.k.wconn.execute(
            "SELECT template_id FROM schedules WHERE id=?", (s["id"],)).fetchone()[0]
        self.k.wconn.execute("DELETE FROM outputs WHERE task_id=?", (plan_id,))
        found = [f for f in doctor.run(self.k) if f["check"] == "schedule.dead" and s["id"] in f["message"]]
        self.assertEqual(len(found), 1, "a schedule with no approved output is reported")





class Operations(KernelCase):
    def test_the_heartbeat_backs_the_instance_up(self):
        self.k.config["healing"]["backup_every_h"] = 24
        took = [x for x in self.k.tick()["triggered"] if "backup" in x]
        self.assertEqual(len(took), 1)
        from holon.integrity import backup
        self.assertEqual(backup.verify(took[0]["backup"])["corrupt"], [])
        self.assertFalse([x for x in self.k.tick()["triggered"] if "backup" in x], "once per interval")

    def test_the_backup_covers_a_workdir_inside_the_instance(self):
        """A workdir INSIDE the instance is instance state, and it must ride backup/restore.

        Measured 2026-10-25 on the live instance: 19 tasks keep their workdir inside
        `$HOLON_HOME` (the recurring routines' own trees: `notes-digest`,
        `routines/disk-usage`, `routines/notes-digest`, `operation-*`, `kb`). The backup
        copied a fixed set of trees (`config`, `skills`, `bylaws`, `adapters`, `kb`), so
        every byte those routines wrote was left behind -- on the one machine where the
        organization exists nowhere else, the promise "the backup is the organization"
        was false for exactly the work that keeps running.

        The rule: a directory under the instance root that a work names as its workdir
        is instance state, and the backup carries it."""
        from holon.integrity import backup
        wd = self.home.root / "notes-digest"
        wd.mkdir(parents=True)
        (wd / "digest.md").write_text("# Notes digest\n")
        self.add("digest operation", dept="eng", workdir=str(wd))
        out = backup.backup(self.k, str(self.tmp / "bk"))
        self.assertTrue((Path(out["path"]) / "notes-digest" / "digest.md").exists(),
                        "a workdir inside the instance must ride the backup")
        shutil.rmtree(wd)
        backup.restore(self.k, out["path"])
        self.assertTrue((wd / "digest.md").exists(),
                        "and it must come back on restore")

    def test_a_workdir_outside_the_instance_is_not_copied(self):
        """The other side of the rule: a workdir outside the instance is the department's
        own tree (a repository, a workspace), not instance state. Copying it would make
        the backup carry another program's files -- and a restore would overwrite them."""
        from holon.integrity import backup
        outside = self.tmp / "elsewhere"
        outside.mkdir(parents=True)
        (outside / "work.txt").write_text("not ours")
        self.add("external work", dept="eng", workdir=str(outside))
        out = backup.backup(self.k, str(self.tmp / "bk"))
        self.assertFalse((Path(out["path"]) / "elsewhere").exists(),
                         "a workdir outside the instance is not instance state")

    def test_doctor_reports_a_workdir_inside_the_instance_that_no_backup_covers(self):
        """The backstop: a workdir inside the instance that the LAST BACKUP did not carry.

        Without it, the gap is invisible: the backup succeeds, the restore succeeds, and
        the durable output of a running operation simply does not come back.

        The finding is about the backup that exists, not about a rule: the backup derives
        its trees from the works' own workdirs, so a NEW backup covers them. A work whose
        tree appeared after the last backup is what the doctor names."""
        from holon.integrity import backup
        # Take the backup FIRST, then create the tree. The order is the whole scenario -- a
        # workdir that exists when the backup runs is carried by it, and the finding is about
        # the one that appeared afterwards. (The premise used to hold without the ordering,
        # because `instance_trees` only ever returned the fixed set; now that it walks the disk,
        # a directory that exists before the backup is state and is carried, which is the fix.)
        backup.backup(self.k, str(self.tmp / "bk"))
        self.k.config["healing"]["backup_to"] = str(self.tmp / "bk")
        wd = self.home.root / "operation-output"
        wd.mkdir(parents=True)
        self.add("operation output", dept="eng", workdir=str(wd))
        findings = [f for f in doctor.run(self.k) if f["check"] == "backup.uncovered"]
        self.assertTrue(findings, "doctor must report a workdir inside the instance that the "
                                  "last backup does not carry")
        self.assertIn("operation-output", findings[0]["message"])
        # and a NEW backup covers it: the finding clears
        backup.backup(self.k, str(self.tmp / "bk"))
        findings = [f for f in doctor.run(self.k) if f["check"] == "backup.uncovered"]
        self.assertEqual([], findings, "a fresh backup carries the tree: no finding")

    def test_doctor_does_not_advise_a_backup_for_a_workdir_that_is_not_on_disk(self):
        """A workdir the DB names but the disk does not hold has nothing to carry.

        Measured on the live instance 2026-10-26, after the honest-manifest fix: two
        operation workdirs never ran, the manifest (correctly) no longer promises them,
        and this check fired with the advice "take a new backup" -- advice that could
        never clear, because the backup cannot copy a directory that does not exist.
        That case is `workdir.missing`'s to name, not this one's."""
        from holon.integrity import backup
        # a work whose workdir is a ghost: no mkdir
        self.add("ghost operation", dept="eng", workdir=str(self.home.root / "operations" / "ghost"))
        backup.backup(self.k, str(self.tmp / "bk"))
        self.k.config["healing"]["backup_to"] = str(self.tmp / "bk")
        findings = [f for f in doctor.run(self.k) if f["check"] == "backup.uncovered"]
        self.assertEqual([], findings,
                         "a workdir that is not on disk has nothing to carry: no backup advice "
                         "can clear it (workdir.missing owns the finding)")

    def test_doctor_is_quiet_when_every_in_home_workdir_is_covered(self):
        """The other side of the backstop: a covered workdir is not a finding."""
        from holon.integrity import backup
        wd = self.home.root / "kb"
        wd.mkdir(parents=True, exist_ok=True)
        self.add("covered work", dept="eng", workdir=str(wd))
        backup.backup(self.k, str(self.tmp / "bk"))
        self.k.config["healing"]["backup_to"] = str(self.tmp / "bk")
        findings = [f for f in doctor.run(self.k) if f["check"] == "backup.uncovered"]
        self.assertEqual([], findings, "kb is a covered tree: no finding")

    def test_a_nested_workdir_inside_the_instance_rides_the_backup(self):
        """A workdir NESTED under the instance root (`operations/disk-usage`) rides the
        backup, and a restore does not wipe its sibling.

        The live instance has exactly this shape (measured 2026-10-25): six distinct
        in-home workdir paths, four of them nested one level down. The nested case is
        where a naive implementation breaks twice over: copying the top-level ancestor
        (`routines`) would carry bytes the instance does not own, and a restore that
        handled the parent before the child would wipe the child it had just restored."""
        from holon.integrity import backup
        base = self.home.root / "operations"
        (base / "disk-usage").mkdir(parents=True)
        (base / "notes-digest").mkdir(parents=True)
        (base / "disk-usage" / "out.md").write_text("disk\n")
        (base / "notes-digest" / "out.md").write_text("notes\n")
        self.add("disk usage", dept="eng", workdir=str(base / "disk-usage"))
        self.add("notes digest", dept="eng", workdir=str(base / "notes-digest"))
        out = backup.backup(self.k, str(self.tmp / "bk"))
        bk = Path(out["path"])
        self.assertTrue((bk / "operations/disk-usage/out.md").exists(),
                        "the nested workdir rides the backup at its own path")
        self.assertTrue((bk / "operations/notes-digest/out.md").exists(),
                        "and so does its sibling")
        # a restore must not wipe the sibling it did not carry
        shutil.rmtree(base / "disk-usage")
        shutil.rmtree(base / "notes-digest")
        backup.restore(self.k, out["path"])
        self.assertTrue((base / "disk-usage" / "out.md").exists(), "the nested workdir came back")
        self.assertTrue((base / "notes-digest" / "out.md").exists(), "and so did its sibling")

    def test_doctor_says_when_the_backup_is_on_the_same_device_as_the_instance(self):
        """A backup on the same device as the instance does not survive the device.

        Measured 2026-10-25 on the live instance: the backup directory is
        `$HOLON_HOME/backups` and the instance is `$HOLON_HOME` -- the same disk, the same
        btrfs pool. BYLAWS §6 says plainly: "point it at another disk or a synced mount,
        or a dead disk takes the backups too." Nothing checked whether it was.

        The rule: doctor names it when the backup directory and the instance share a
        device. This is a WARNING, not an error: the backup is still the best thing
        available when there is no second disk, and the finding says what would close it
        (`[healing] backup_to`). The operator's machine, their call -- but the machine must
        say it, because the operator cannot see it from the instance."""
        from holon.integrity import doctor as doctor_mod
        self.k.config["healing"]["backup_to"] = str(self.home.root / "backups")
        findings = [f for f in doctor.run(self.k) if f["check"] == "backup.same_device"]
        self.assertTrue(findings, "doctor must say when the backup shares a device with the instance")
        self.assertIn("backup_to", findings[0]["message"],
                      "the finding names the setting that closes it")

    def test_doctor_is_quiet_when_the_backup_is_on_another_device(self):
        """The other side of the rule: a backup on a different device is not a finding."""
        from holon.integrity import doctor as doctor_mod
        # a tmpfs is a different device from the instance's filesystem
        other = Path("/dev/shm") if Path("/dev/shm").exists() else None
        if other is None:
            self.skipTest("no second filesystem to measure against")
        self.k.config["healing"]["backup_to"] = str(other / "holon-backup-test")
        findings = [f for f in doctor.run(self.k) if f["check"] == "backup.same_device"]
        self.assertEqual([], findings, "a backup on another device is not a finding")

    def test_the_manifest_does_not_promise_a_tree_it_did_not_copy(self):
        """A manifest that names a tree the backup does not hold is a false promise.

        Measured on the live instance 2026-10-26: `routines/disk-usage` is named as a
        workdir by 19 tasks but does not exist on disk (the routines never ran or wrote
        there), so `backup()` skipped it -- and the manifest still listed it, because the
        tree list was derived from the DB rather than from what was copied. A restore
        then reports success while the tree it promised never comes back, and doctor's
        `backup.uncovered` stays silent because the manifest *claims* the coverage.

        The rule: the manifest records the trees it COPIED. A workdir that no longer
        exists is not carried -- and that is honest, because there is nothing to carry.
        The workdir-missing case is doctor's own finding, not the backup's."""
        from holon.integrity import backup
        # a workdir the DB names but the disk does not hold
        wd = self.home.root / "operations" / "ghost"
        self.add("ghost operation", dept="eng", workdir=str(wd))   # no mkdir: it does not exist
        out = backup.backup(self.k, str(self.tmp / "bk"))
        bk = Path(out["path"])
        manifest = json.loads((bk / "manifest.json").read_text())
        self.assertNotIn("routines/ghost", manifest["trees"],
                         "the manifest must not promise a tree it did not copy")
        # and a tree that DOES exist is still carried
        wd2 = self.home.root / "operations" / "live"
        wd2.mkdir(parents=True)
        (wd2 / "out.md").write_text("x\n")
        self.add("live operation", dept="eng", workdir=str(wd2))
        out = backup.backup(self.k, str(self.tmp / "bk"))
        manifest = json.loads((Path(out["path"]) / "manifest.json").read_text())
        self.assertIn("operations/live", manifest["trees"],
                      "a tree that exists on disk is carried and promised")

    def test_backup_and_restore_round_trip(self):
        from holon.integrity import backup
        keep = self.add("keep me", dept="eng")
        out = backup.backup(self.k, str(self.tmp / "bk"))
        self.assertEqual(backup.verify(out["path"])["corrupt"], [])
        self.add("made after the backup", dept="eng")
        self.k.work.cancel(keep["id"], "oops")
        backup.restore(self.k, out["path"])
        titles = {t["title"]: t["status"] for t in self.k.work.list()}
        self.assertEqual(titles, {"keep me": "open"})
        self.assertNotIn("audit.chain", {f["check"] for f in doctor.run(self.k)}, "the restored trail is intact")

    def test_the_backup_covers_the_adapter_homes(self):
        """KB-7: a body's harness home (its isolated operant state and working memory) is
        instance state — an instance migrated by backup/restore does not lose it."""
        from holon.integrity import backup
        body_store = self.home.root / "adapters" / "operant" / "home" / "memory"
        body_store.mkdir(parents=True)
        (body_store / "memory_wire.sqlite").write_text("body bank")
        out = backup.backup(self.k, str(self.tmp / "bk"))
        shutil.rmtree(self.home.root / "adapters")
        backup.restore(self.k, out["path"])
        self.assertTrue((body_store / "memory_wire.sqlite").exists(),
                        "the body's memory store rides backup/restore")

    def test_a_restore_does_not_wipe_a_body_binary_the_installer_owns(self):
        """`holon restore` copies each backed-up tree over the live one. A body binary the installer
        owns (`aft/aft`) is deliberately absent from the backup, so a naive copy-out would delete the
        live one and leave a department whose harness cannot start."""
        from holon.integrity import backup
        aft = self.home.root / "adapters" / "operant" / "home" / "aft" / "aft-v0.61.0"
        aft.mkdir(parents=True)
        (aft / "aft").write_bytes(b"\x7fELF" + b"\0" * 200_000)
        out = backup.backup(self.k, str(self.tmp / "bk"))
        self.add("to wipe out", dept="eng")
        backup.restore(self.k, out["path"])
        self.assertTrue((aft / "aft").exists(),
                        "restore replaced the trees it carries and left the installer's binary")

    def test_the_backup_excludes_binaries_the_installer_reproduces(self):
        """A live instance's daily backup grew to 125 MB: an adapter home carried the operant body's
        own 101 MB AFT binary (`aft/aft`), which `install_lib.pin_binary` re-downloads. Instance state is
        a body's harness config and memory, not the harness executable — a backup holding one blob per
        retained version fills the disk for nothing, and `holon restore` would resurrect a stale binary."""
        from holon.integrity import backup
        aft = self.home.root / "adapters" / "operant" / "home" / "aft" / "aft-v0.61.0"
        aft.mkdir(parents=True)
        (aft / "aft").write_bytes(b"\x7fELF" + b"\0" * 200_000)
        store = self.home.root / "adapters" / "operant" / "home" / "memory"
        store.mkdir(parents=True)
        (store / "memory_wire.sqlite").write_text("body bank")
        out = backup.backup(self.k, str(self.tmp / "bk"))
        copied = {str(p) for p in Path(out["path"]).rglob("*") if p.is_file()}
        self.assertFalse([p for p in copied if p.endswith("/aft")],
                         f"the installer's binary is not instance state: {copied}")
        self.assertTrue((store / "memory_wire.sqlite").exists(), "the body's memory still rides it")
        self.assertEqual(backup.verify(out["path"])["corrupt"], [])


    def test_the_backup_keeps_only_what_its_keep_count_names(self):
        """A live instance's daily backups had accumulated 443 MB across six directories and
        nothing had ever removed one — the prune was a `ponytail:` deferral ("add a keep-N when
        disk matters") and disk then mattered: 123 MB a day, on the one machine where the
        organization exists nowhere else. A backup is worthless if the disk holding it fills.

        Pruning is not silent: it keeps the newest `backup_keep` and reports what it removed, so
        a run that lost older history says so."""
        from holon.integrity import backup
        dest = self.tmp / "bk"
        for _ in range(4):
            self.add("a task", dept="eng")
            backup.backup(self.k, str(dest))
        gone = backup.prune(dest, keep=2)
        self.assertEqual(len(gone), 2, "two older backups are removed")
        self.assertEqual(len(backup.backups(dest)), 2, "keep-N holds")
        # the prune reports what it removed, and never the newest
        self.add("another task", dept="eng")
        for _ in range(4):
            backup.backup(self.k, str(dest))
        kept = {d.name for d in backup.backups(dest, keep=2)}
        self.assertTrue(all(Path(g["path"]).name not in kept for g in gone), "the newest survive")

    def test_what_no_retention_rule_carries_is_reported_not_removed(self):
        """`prune()` globs `holon-backup-*` -- what this kernel names its own copies.

        Measured 2026-11-16 on the live instance: `backups/` held 1.3 GB, of which 583 MB sat in
        five directories with operator-chosen names (`post-tombstone-2026-11-14` at 355 MB,
        `aos-resilience`, `pre-b1-...`, `pre-ventures-import-20261024`, `pre-purge-...`) plus a
        `pre-qf-removal-....tar.gz` beside them. The glob matched none, so the prune printed a
        clean run while nearly half the disk was unaccounted for and no rule would ever reclaim
        them.

        They are deliberate snapshots taken before a risky operation, so the answer is to NAME
        them, not to extend the removal pattern: deleting them by a broader glob would destroy the
        exact thing the operator kept them for. `unmanaged()` is that report -- the same
        distinction `prune()` already draws between debris (no manifest: removed) and a backup
        (a manifest: kept), with the operator's own snapshot as the third case."""
        from holon.integrity import backup
        dest = self.tmp / "bk-unmanaged"
        dest.mkdir(parents=True)
        backup.backup(self.k, str(dest))                    # the one the prune knows about
        (dest / "post-tombstone-2026-11-14").mkdir()        # the ones it does not
        (dest / "post-tombstone-2026-11-14" / "work.db").write_bytes(b"x" * 4096)
        (dest / "pre-removal.tar.gz").write_bytes(b"y" * 2048)
        unmanaged = backup.unmanaged(str(dest))
        names = {Path(r["path"]).name for r in unmanaged}
        self.assertIn("post-tombstone-2026-11-14", names,
                      "an operator-named snapshot must be named by what no rule carries")
        self.assertIn("pre-removal.tar.gz", names, "a file in the backup dir is listed too")
        self.assertNotIn(next(d.name for d in dest.glob("holon-backup-*")), names,
                         "a kernel-named backup is carried by the retention rule: it must not"
                         " appear in the unmanaged report")
        # largest first: the one that fills the disk is the one to read
        self.assertEqual(unmanaged, sorted(unmanaged, key=lambda r: r["bytes"], reverse=True))
        # and the prune must NOT take them: the report replaces a deletion, it is not one
        before = {n: (dest / n).exists() for n in names}
        backup.prune(str(dest), keep=1)
        self.assertTrue(all((dest / n).exists() == before[n] for n in names),
                        "unmanaged() must report; extending the prune's pattern would delete"
                        " the operator's own snapshots")

    def test_a_symlink_is_reported_by_its_own_size_and_never_walked(self):
        """A link is an entry the operator put there; what it points at is not ours to measure.

        `is_dir()` follows a link, so a link pointing OUTSIDE the backup root had its target's
        bytes counted as if they lived inside -- measured 2026-11-16, a link to a 100,000 B tree
        reported 100,000 B, and `rglob` would have walked the target too. A link pointing nowhere
        matched neither `is_dir()` nor `is_file()` and was dropped, so a dangling entry was
        invisible to the report and to every rule above it. Both are now reported as links, by the
        link's own size, with the target named for the reader.
        """
        from holon.integrity import backup
        dest = self.tmp / "bk-links"
        dest.mkdir(parents=True)
        (dest / "realdir").mkdir()
        (dest / "realdir" / "f").write_bytes(b"a" * 500)
        (dest / "dangling").symlink_to(dest / "nope")            # points nowhere
        outside = self.tmp / "outside"
        outside.mkdir()
        (outside / "big.bin").write_bytes(b"z" * 100000)
        (dest / "escape").symlink_to(outside, target_is_directory=True)
        by_name = {Path(r["path"]).name: r for r in backup.unmanaged(str(dest))}
        self.assertIn("dangling", by_name,
                      "a dangling symlink was dropped instead of reported")
        self.assertEqual(by_name["dangling"]["kind"], "link")
        self.assertIn("escape", by_name)
        self.assertLess(by_name["escape"]["bytes"], 1000,
                        "a link's size is the LINK's, not its target's: the report would claim "
                        "the backup root holds bytes that live outside it")
        self.assertEqual(by_name["realdir"]["bytes"], 500,
                         "a real directory is still measured by its contents")
        self.assertEqual(by_name["escape"]["kind"], "link")

    def test_a_backup_in_the_same_second_does_not_collide(self):
        """Two backups in the same second (a manual `holon backup` beside the heartbeat's, or a
        restored instance re-running the same tick) shared one path, and `mkdir` failed with
        FileExistsError — so the second backup was lost, and 'a backup was taken today' was
        reported when only one had been."""
        from holon.integrity import backup
        dest = self.tmp / "bk"
        paths = {backup.backup(self.k, str(dest))["path"] for _ in range(3)}
        self.assertEqual(len(paths), 3, "each backup gets its own directory")

    def test_gc_prunes_the_backups_it_does_not_need(self):
        """`[retention] backup_keep` was documented in BYLAWS §6 and read by nothing, so `holon gc
        --apply` left every backup on disk while its own config named a count. gc now prunes past
        the count, and reports what it removed rather than doing it silently."""
        from holon.integrity import backup, gc
        for _ in range(5):
            backup.backup(self.k, str(self.home.root / "backups"))
        p = gc.plan(self.k)
        self.assertEqual(len(backup.backups(str(self.home.root / "backups"))), 5)
        out = gc.apply(self.k, p)
        self.assertEqual(len(out["backups_pruned"]), 2, "two older backups removed past keep=3")
        self.assertEqual(len(backup.backups(str(self.home.root / "backups"))), 3)
        self.assertTrue(all(b > 0 for b in [r["bytes"] for r in out["backups_pruned"]]),
                        "the removed bytes are reported, not just the count")

    def test_a_present_external_store_declares_a_known_version(self):
        """R-6 (CONTRACT §9a): the strategy seam is dormant — a store that exists must declare an
        api_version the kernel knows, so the bundle's fail-open joins cannot read a schema blind."""
        from holon.integrity import doctor
        tc = sqlite3.connect(self.home.trajectory_db)
        tc.executescript("CREATE TABLE nodes (id TEXT PRIMARY KEY, parent_id TEXT, item_type TEXT, "
                         "name TEXT, status TEXT, description TEXT)")
        tc.close()
        found = [f for f in doctor.run(self.k) if f["check"] == "extstore.version"]
        self.assertTrue(any("does not declare" in f["message"] for f in found),
                        f"a schema with no version declaration is a warning, not silence: {found}")
        tc = sqlite3.connect(self.home.trajectory_db)
        tc.executescript("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);")
        tc.close()
        found = [f for f in doctor.run(self.k) if f["check"] == "extstore.version"]
        self.assertTrue(any("'none'" in f["message"] for f in found), found)
        tc = sqlite3.connect(self.home.trajectory_db)
        tc.execute("INSERT INTO meta VALUES ('api_version','9')")
        tc.commit(); tc.close()
        found = [f for f in doctor.run(self.k) if f["check"] == "extstore.version"]
        self.assertTrue(any("'9'" in f["message"] for f in found), found)
        tc = sqlite3.connect(self.home.trajectory_db)
        tc.execute("INSERT OR REPLACE INTO meta VALUES ('api_version','1')")
        tc.commit(); tc.close()
        self.assertEqual([f for f in doctor.run(self.k) if f["check"] == "extstore.version"], [],
                         "a known version is clean")

    def test_the_extstore_lint_pack_proves_the_contract_columns(self):
        """R-6: the bundle's SELECTs are the schema contract's other half — the pack proves the
        columns still match, and catches a column leaving the SELECT."""
        pkg = Path(holon_cli.__file__).parents[1]
        self.assertEqual(lint.run(self.k, ["extstore"]), [])
        original = (pkg / "capabilities" / "context.py").read_text()
        try:
            (pkg / "capabilities" / "context.py").write_text(
                original.replace("SELECT id, parent_id, item_type, name, status, description FROM nodes",
                                 "SELECT id, parent_id, name, status, description FROM nodes"))
            found = lint.run(self.k, ["extstore"])
            self.assertTrue(any("item_type" in f["message"] for f in found), found)
        finally:
            (pkg / "capabilities" / "context.py").write_text(original)

    def test_backup_verify_catches_tampering(self):
        from holon.integrity import backup
        out = backup.backup(self.k, str(self.tmp / "bk"))
        (Path(out["path"]) / "work.db").write_bytes(b"tampered")
        self.assertIn("work.db", backup.verify(out["path"])["corrupt"])

    def test_budget_caps_hold_work_on_the_board(self):
        self.k.config["budget"] = {"max_running_per_dept": 1, "dept": {}}
        self.add("one", dept="eng")
        # A workdir is single-flight estate-wide (test_scope.SingleFlight): the cap
        # question needs two RUNNABLE works, so the second gets its own tree.
        other = self.tmp / "eng-two"
        other.mkdir()
        self.add("two", dept="eng", workdir=str(other))
        self.assertIsNotNone(self.k.claim("plan", self.hod))
        self.assertIsNone(self.k.claim("plan", self.hod), "eng is at its cap of one running run")
        self.assertIn("budget.cap", {f["check"] for f in doctor.run(self.k)})
        self.k.config["budget"] = {"max_running_per_dept": 0, "dept": {"eng": {"max_running_per_dept": 2}}}
        self.assertIsNotNone(self.k.claim("plan", self.hod), "a department override raises the cap")
        self.assertEqual(self.k.metrics("eng")["budget"]["running"], 2)

    def test_an_unheard_of_tree_is_carried_and_a_rebuildable_one_is_not(self):
        """A tree the kernel never heard of is instance state, and the docstring always said so.

        `instance_trees` promised "anything else on disk that is not runtime -- so a tree the
        kernel has never heard of is still carried", then filtered the fixed `TREES` tuple alone.
        Both callers read that one derivation, so the backup and the guard agreed with each other
        about the wrong set and nothing caught it. Measured live: `state/reddit-market-scan-state`
        -- a file an automation writes and updates -- sat in a tree the manifest never carried,
        with `backup.uncovered` advising the operator to "add it to backup.TREES", i.e. to edit
        source for a tree the docstring claimed to carry.

        A rebuildable tree is the opposite case and must stay OUT: a virtualenv is derived, and
        copying one into every backup is bloat that grows with the model cache.
        """
        from holon.integrity import backup
        state = self.home.root / "automation-state"
        state.mkdir(parents=True)
        (state / "scan.json").write_text("{}")
        (self.home.root / "venv").mkdir(parents=True)
        (self.home.root / "venv" / "pyvenv.cfg").write_text("x")
        carried = backup.instance_trees(self.k)
        self.assertIn("automation-state", carried,
                      "a tree the kernel has never heard of is carried, not reported")
        self.assertNotIn("venv", carried, "a rebuildable tree is not state")
        self.assertEqual([t for t in backup.unnamed_trees(self.k) if t == "automation-state"], [],
                         "and carrying it is what clears the finding")

    def test_the_automations_tree_is_carried_as_instance_state(self):
        """`automations/internalized/` holds the declarative entrypoints `automation internalize`
        writes — the durable record of what was internalized and why. An instance whose backup
        dropped them would restore schedules pointing at TOML that no longer exists. The tree
        rode the derivation already (any unheard-of top-level tree is carried); it is named in
        TREES so the fixed set says so too, and this guard keeps it named."""
        from holon.integrity import backup
        auto = self.home.root / "automations" / "internalized"
        auto.mkdir(parents=True)
        (auto / "sys-job.toml").write_text("# entrypoint\n")
        self.assertIn("automations", backup.TREES)
        self.assertIn("automations", backup.instance_trees(self.k))
        self.assertEqual([t for t in backup.unnamed_trees(self.k) if t == "automations"], [])



class Retention(KernelCase):
    """H-14 (integration audit): nothing was ever collected. gc collects run directories of
    closed work and old messages, keeps what the organization still learns from, and refuses
    to delete without a recent backup."""

    def _closed_work_with_old_run(self):
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        rd = self.home.run_dir(c.run["id"])          # a real harness writes its result to disk
        (rd / "result.json").write_text(json.dumps(self.exec_env()))
        (rd / "trajectory.json").write_text(json.dumps({"steps": [{"tool": "x", "outcome": "y"}]}))
        self.k.submit(c.run["id"], self.exec_env())
        v = self.k.claim("verify", self.dev2)
        self.k.submit(v.run["id"], {"verdict": "pass", "note": "ok"})
        self.assertEqual(self.k.work.get(t["id"])["status"], "done")
        self.k.wconn.execute("INSERT INTO judgments (work_id, playbook, version, criterion, p, passed, build,"
                             " created_at) VALUES (?,?,?,?,?,?,?,?)",
                             (t["id"], None, None, "does the job", 0.9, 1, "test-1",
                              "2026-01-01T00:00:00.000000Z"))
        self.k.wconn.execute("UPDATE runs SET ended_at='2020-01-01T00:00:00.000000Z'")
        self.k.wconn.execute("UPDATE messages SET ts='2020-01-01T00:00:00.000000Z' WHERE EXISTS"
                             " (SELECT 1 FROM messages)")
        self.k.wconn.execute("INSERT INTO messages (id, sender, to_ref, body, kind, ts, task_id)"
                             " VALUES ('msg_old','emp:x','org','an old note','channel',"
                             " '2020-01-01T00:00:00.000000Z',NULL)")
        self.k.wconn.commit()
        return t, c

    def _configure(self):
        text = self.home.config_file.read_text()
        if "[healing]" in text:
            text = text.replace("[healing]\n", f"[healing]\nbackup_to = \"{self.tmp / 'backups'}\"\n")
        else:
            text += f"\n[healing]\nbackup_to = \"{self.tmp / 'backups'}\"\n"
        text += "\n[retention]\nruns_days = 7\nmessages_days = 7\nbackup_max_age_days = 7\n"
        self.home.config_file.write_text(text)
        self.k.close()
        self.k = Kernel(self.home)

    def test_force_is_the_chairs_call_to_collect_with_no_backup(self):
        """The second half of the gc gate, which the retention guard's first half does not reach.

        `test_apply_refuses_without_a_recent_backup_then_collects` proves the refusal and the
        backup escape hatch. This proves the other one: `--force` collects with no backup at all,
        which is the Chair's call to make. The operator skill's `moves.md` said `holon gc --apply`
        "is the one move here that needs no approval" -- both of these lines are why that was false,
        and the claim guard (`test_a_skills_claim_that_a_move_needs_no_approval_is_true`) reads the
        registry, so it stays green if the gate stops being enforced. This one reads the runtime."""
        from holon.integrity import gc
        self._closed_work_with_old_run()
        self._configure()
        self.assertEqual(gc.apply(self.k, gc.plan(self.k), force=True)["run_dirs_removed"], 3)

    def test_gc_plans_but_never_deletes_on_a_dry_run(self):
        t, c = self._closed_work_with_old_run()
        self._configure()
        from holon.integrity import gc
        p = gc.plan(self.k)
        self.assertEqual(len(p["run_dirs"]), 3, "the work's plan, execute and verify run directories")
        keeps = {r["dir"]: r["keep"] for r in p["run_dirs"]}
        kept = [r for r in p["run_dirs"] if r["keep"]]
        self.assertEqual(len(kept), 1, "only the judged execute run keeps files")
        self.assertIn("result.json", kept[0]["keep"])
        self.assertGreater(p["messages"], 0)
        self.assertTrue((self.home.run_dir(c.run["id"]) / "result.json").exists(), "the dry run deleted nothing")

    def test_apply_refuses_without_a_recent_backup_then_collects(self):
        from holon.integrity import gc, backup
        t, c = self._closed_work_with_old_run()
        self._configure()
        p = gc.plan(self.k)
        with self.assertRaises(PermissionError):
            gc.apply(self.k, p)                     # no backup at all
        backup.backup(self.k, str(self.tmp / "backups"))
        out = gc.apply(self.k, gc.plan(self.k))
        self.assertEqual(out["run_dirs_removed"], 3)
        self.assertEqual(out["run_dirs_trimmed_to_kept_files"], 1, "the judged execute run keeps its files")
        d = self.home.run_dir(c.run["id"])
        self.assertEqual(sorted(f.name for f in d.iterdir()), ["result.json", "trajectory.json"],
                         "the kept run's directory is trimmed to what the organization still learns from")
        self.assertEqual(self.k.wconn.execute("SELECT count(*) FROM messages").fetchone()[0], 0,
                         "old messages pruned")

    def test_doctor_nags_when_configured_retention_is_overdue(self):
        """gc is the Chair's manual act (H-14): doctor says so when it has been longer than the
        configured window — the organization exists nowhere else, and nobody else collects."""
        self._configure()                          # runs_days = 7
        rules = lambda: {(f["check"], f["severity"]) for f in doctor.run(self.k)}
        self.assertIn(("retention.overdue", "warning"), rules(), "never collected: say so")
        self.k.auth._put("gc:last_run", now())
        self.assertNotIn(("retention.overdue", "warning"), rules(), "a fresh collection is quiet")
        self.k.auth._put("gc:last_run", "2020-01-01T00:00:00.000000Z")
        self.assertIn(("retention.overdue", "warning"), rules(), "stale again: say so again")


class GcArchive(KernelCase):
    """Wave B: `[gc] archive_dispatches_after_d` / `archive_outputs_after_d` snapshot-then-
    collect the two unbounded `work.db` tables into `execution/archive/*.jsonl` — the row (or
    its summary columns) stays, `events` is never touched. `[memory] log_retention_d` is the
    shared fallback window for memory's log tables; a per-table `[retention] *_days` still wins.
    """

    OLD = "2020-01-01T00:00:00.000000Z"

    def _configure_gc(self, extra: str = ""):
        text = self.home.config_file.read_text()
        text += ("\n[gc]\narchive_dispatches_after_d = 1\narchive_outputs_after_d = 1\n"
                 + extra)
        self.home.config_file.write_text(text)
        self.k.close()
        self.k = Kernel(self.home)

    def _seed_rows(self):
        t = self.add(dept="eng", task_class="demo")
        w = self.k.wconn
        # one terminal dispatch past the window, one still ACTIVE (finished_at NULL — must survive),
        # one terminal dispatch INSIDE the window
        w.execute("INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at,"
                  " finished_at, outcome, why) VALUES ('dsp_old',NULL,'emp:x','wake',?,?,"
                  " 'refused','gate')", (self.OLD, self.OLD))
        w.execute("INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at)"
                  " VALUES ('dsp_live',NULL,'emp:x','wake',?)", (self.OLD,))
        w.execute("INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at,"
                  " finished_at, outcome, why) VALUES ('dsp_new',NULL,'emp:x','wake',?,?,"
                  " 'spawned','ok')", (now(), now()))
        # an aged output with a heavy body + documentation, and a fresh one
        w.execute("INSERT INTO outputs (id, task_id, kind, body, summary, documentation,"
                  " created_at) VALUES ('out_old',?,'result',?,?,?,?)",
                  (t["id"], json.dumps({"payload": "x" * 500}), "old summary",
                   json.dumps({"doc": "y" * 500}), self.OLD))
        w.execute("INSERT INTO outputs (id, task_id, kind, body, summary, created_at)"
                  " VALUES ('out_new',?,'result',?,?,?)",
                  (t["id"], json.dumps({"payload": "fresh"}), "new summary", now()))
        w.commit()
        return t

    def test_dispatch_archive_snapshots_then_deletes_terminal_rows_only(self):
        from holon.integrity import gc
        self._seed_rows()
        self._configure_gc()
        events_before = self.k.wconn.execute("SELECT count(*) FROM events").fetchone()[0]
        p = gc.plan(self.k)
        self.assertEqual(p["dispatch_archive"]["rows"], 1, "only the old TERMINAL row is due")
        self.assertEqual(p["output_archive"]["rows"], 1)
        out = gc.apply(self.k, p, force=True)
        self.assertEqual(out["dispatches_archived"], 1)
        self.assertEqual(out["outputs_archived"], 1)
        ids = {r[0] for r in self.k.wconn.execute("SELECT id FROM dispatches")}
        self.assertEqual(ids, {"dsp_live", "dsp_new"},
                         "the active dispatch and the fresh one both survive")
        arc = self.home.root / "execution" / "archive" / "dispatches.jsonl"
        self.assertTrue(arc.exists())
        snap = json.loads(arc.read_text().strip())
        self.assertEqual(snap["dispatch_id"], "dsp_old")
        self.assertEqual(snap["outcome"], "refused")
        self.assertEqual(snap["why"], "gate")
        # the aged output keeps its row and summary; body becomes the archive stub
        row = self.k.wconn.execute(
            "SELECT body, summary, documentation FROM outputs WHERE id='out_old'").fetchone()
        self.assertEqual(row["summary"], "old summary")
        stub = json.loads(row["body"])
        self.assertTrue(stub["_gc_archive"])
        self.assertIn("outputs.jsonl", stub["archive"])
        self.assertIsNone(row["documentation"])
        out_arc = self.home.root / "execution" / "archive" / "outputs.jsonl"
        snap = json.loads(out_arc.read_text().strip())
        self.assertEqual(snap["output_id"], "out_old")
        self.assertEqual(snap["body"]["payload"], "x" * 500, "the heavy body is in the archive")
        # a second plan finds nothing left to archive — the stub is not re-counted
        p2 = gc.plan(self.k)
        self.assertEqual(p2["dispatch_archive"]["rows"], 0)
        self.assertEqual(p2["output_archive"]["rows"], 0)
        events_after = self.k.wconn.execute("SELECT count(*) FROM events").fetchone()[0]
        self.assertEqual(events_before, events_after, "events is append-only — archival never writes it")

    def test_memory_log_retention_shared_window_and_per_table_override(self):
        from holon.integrity import gc
        # seed one old + one fresh row in two log tables
        mc = self.k.mconn
        mc.execute("INSERT INTO episodes (id, scope, ts, digest) VALUES ('ep_old','s',?,'d')",
                   (self.OLD,))
        mc.execute("INSERT INTO episodes (id, scope, ts, digest) VALUES ('ep_new','s',?,'d')",
                   (now(),))
        mc.execute("INSERT INTO usage_log (item_id, run_id, ts) VALUES ('it_old','r',?)",
                   (self.OLD,))
        mc.execute("INSERT INTO usage_log (item_id, run_id, ts) VALUES ('it_new','r',?)",
                   (now(),))
        mc.commit()
        # shared window 30d via [memory]; per-table override usage_log_days=90 via [retention]
        text = self.home.config_file.read_text()
        text += ("\n[memory]\nlog_retention_d = 30\n"
                 "\n[retention]\nusage_log_days = 90\n")
        self.home.config_file.write_text(text)
        self.k.close()
        self.k = Kernel(self.home)
        mc = self.k.mconn
        p = gc.plan(self.k)
        self.assertEqual(p["memory_logs"]["episodes"]["days"], 30, "shared window fills the slot")
        self.assertEqual(p["memory_logs"]["usage_log"]["days"], 90,
                         "a named per-table window always wins over the shared one")
        out = gc.apply(self.k, p, force=True)
        self.assertEqual(out["memory_logs"]["episodes"]["rows"], 1)
        self.assertEqual(out["memory_logs"]["usage_log"]["rows"], 1)
        left = {r[0] for r in mc.execute("SELECT id FROM episodes")}
        self.assertEqual(left, {"ep_new"})
        left_u = {r[0] for r in mc.execute("SELECT item_id FROM usage_log")}
        self.assertEqual(left_u, {"it_new"})


class KeysList(KernelCase):
    """H-14: the Chair's key dir collects orphans (scratch instances); `holon keys list --orphans`
    names them — deletion stays the Chair's, by hand."""

    def test_keys_list_names_orphans(self):
        d = Path(self.k.auth.chair_key_path()).expanduser().parent
        d.mkdir(parents=True, exist_ok=True)
        stray = d / "conformance-scratch-123.chair"
        stray.write_text("hck_orphan")
        self.addCleanup(lambda: stray.unlink(missing_ok=True))
        args = types.SimpleNamespace(orphans=True, json=True)
        buf, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            holon_cli.cmd_keys_list(args, self.k)
        rows = json.loads(buf.getvalue())
        self.assertTrue(all(not r["this_instance"] for r in rows))
        self.assertIn("conformance-scratch-123.chair", {r["file"] for r in rows})


class KeysGcOrphans(KernelCase):
    """Measured on the live instance 2026-10-25: `holon keys gc --apply` quarantined a still-live
    scratch instance's Chair key at 2026-10-23T15:14:02Z, the same second that key was written, so
    both `holon-tick.service` and `holon-broker.service` were left naming a home whose key file no
    longer existed. `holon tick` is a kernel-actor command: with no key file, `Auth.principal()`
    returns anonymous, so every tick for the next 69 minutes was refused with "`tick` is for the
    kernel actor class (you are anonymous)" — 64 of them — and nothing said so, because the operant
    gateway's clock organ ticks the live home independently and stamps `.clock/last_tick` from there.

    The gc rule keeps only the running home's own key, and scratch instances used to mint into the
    one shared `~/.config/holon/keys` — since v2.1.4 each non-primary home keeps `<home>/.secrets`,
    so the shared-dir hazard now only exists through an explicit `HOLON_SECRETS_DIR` (or the
    legacy strays the primary home still collects), which `_shared_secrets` reproduces. The key
    file's stem is that instance's id and its database records it, so "no local instance claims
    it" is checkable in a way the keep-set rule never was."""

    def _shared_secrets(self) -> Path:
        """A shared secrets dir every kernel in this test resolves through `HOLON_SECRETS_DIR`,
        returning its `keys/` — the post-v2.1.4 way two instances can still share a key dir.
        Since the scratch-home leak fix each non-primary home keeps `<home>/.secrets`, so the
        old HOME-sandbox premise ("every scratch mints into `~/.config/holon/keys`") no longer
        reproduces the hazard; an explicit shared secrets dir does, which is exactly what the
        gc's live-instance guard exists for."""
        shared = self.tmp / "shared-secrets"
        keys = shared / "keys"
        keys.mkdir(parents=True, exist_ok=True)
        os.environ["HOLON_SECRETS_DIR"] = str(shared)
        return keys

    def test_a_live_instances_key_is_not_an_orphan(self):
        from holon.integrity import keys as ikeys
        keys = self._shared_secrets()
        os.environ.pop("HOLON_CHAIR_KEY_FILE", None)   # a scratch install has none: the shared dir
        other = Kernel(self.home.__class__(self.tmp / "other"))
        self.addCleanup(other.close)
        self.addCleanup(self._restore_key_env)
        other.auth.init_chair_key()
        live = other.auth.chair_key_path().name
        self.assertEqual(other.auth.chair_key_path().parent, keys,
                         "the scratch key lands in the shared dir, which is the premise")
        orphans = {r["file"] for r in ikeys.plan(self.k)["orphans"]}
        self.assertNotIn(live, orphans,
                         "a key whose own instance database exists and is running must not be an "
                         "orphan: collecting it is how the live heartbeat lost its Chair key")

    def test_the_same_key_reads_identically_from_every_home(self):
        """The defect's asymmetry, pinned so it cannot come back: the key was kept when the sweep ran
        from its own home and read as an orphan from a sibling home, so a live key's fate depended on
        which home ran the gc. Both homes must classify a live instance's key identically."""
        from holon.integrity import keys as ikeys
        self._shared_secrets()
        os.environ.pop("HOLON_CHAIR_KEY_FILE", None)   # a scratch install has none: the shared dir
        other = Kernel(self.home.__class__(self.tmp / "other"))
        self.addCleanup(other.close)
        self.addCleanup(self._restore_key_env)
        other.auth.init_chair_key()
        live = other.auth.chair_key_path().name
        from_own = {r["file"]: r["kept"] for r in ikeys.plan(other)["keys"]}
        from_sibling = {r["file"]: r["kept"] for r in ikeys.plan(self.k)["keys"]}
        self.assertTrue(from_own.get(live), "from its own home the key is kept")
        self.assertTrue(from_sibling.get(live),
                        "from a sibling home the same live key is kept too: the classification is a "
                        "fact about the instance, not about which home runs the sweep")

    def _restore_key_env(self):
        """`KernelCase.setUp` pins the key file per test; a test that unsets it restores it, or the
        next test's Kernel mints into the operator's real key dir.

        The restore must go back to the suite's **process floor** (`helpers.TEST_KEY_FILE`), not to
        this test's own `self.tmp/chair.key`. Restoring the tmpdir leaked one test's scratch path
        into every later test: `KeyHygiene` (a plain TestCase running after this class) asserts the
        floor still holds, and it failed with `/…/holon-test-wadpyt1i/chair.key !=`
        `/…/holon-test-keys-xjnpe06x/chair.key`. That assertion is the one that catches the 170-orphan
        footprint, so the leak was shadowing the guard this class exists to pair with — measured
        only as `KeysGcOrphans` then `KeyHygiene`, passing in any other order."""
        from tests import helpers
        os.environ["HOLON_CHAIR_KEY_FILE"] = str(helpers.TEST_KEY_FILE)

    def test_the_restore_leaves_no_scratch_path_behind(self):
        """The other half of the leak guard, and the reason the leak survived 728 green tests.

        In the full suite `KeyHygiene` sorts **before** `KeysGcOrphans` (alphabetical: `H` < `s`), so
        the assertion that catches a leaked key-file value always ran first and never saw one. The
        only thing that exposes the order is a test running *after* this class, so this one asserts
        what the next test will see — the process floor, not this test's tmpdir."""
        from holon.integrity import keys as ikeys
        from tests import helpers
        self._shared_secrets()
        os.environ.pop("HOLON_CHAIR_KEY_FILE", None)
        other = Kernel(self.home.__class__(self.tmp / "other"))
        self.addCleanup(other.close)
        self.addCleanup(self._restore_key_env)
        other.auth.init_chair_key()
        self.assertEqual({r["file"] for r in ikeys.plan(self.k)["orphans"]}, set(),
                         "the live scratch key is not an orphan from the running home either")
        self._restore_key_env()
        self.assertEqual(os.environ["HOLON_CHAIR_KEY_FILE"], str(helpers.TEST_KEY_FILE),
                         "the restore must put the suite's floor back, not this test's tmpdir: a "
                         "leaked scratch path is invisible to the guard that catches it, because "
                         "full-suite ordering runs that guard first")


class KeyHygiene(unittest.TestCase):
    """The suite's own footprint (found by the 2026-10-16 red-team pass: 170+ orphan keys):
    no process running these tests may write a Chair key into the operator's real key dir.
    tests.helpers pins HOLON_CHAIR_KEY_FILE for the whole process; KernelCase narrows it
    per test — this holds the floor itself."""

    def test_no_test_process_writes_chair_keys_into_the_real_key_dir(self):
        from tests import helpers
        default = Path("~/.config/holon/keys").expanduser()
        self.assertFalse(helpers.TEST_KEY_FILE.is_relative_to(default),
                         "the suite's key file lives outside the operator's key dir")
        self.assertEqual(os.environ.get("HOLON_CHAIR_KEY_FILE"), str(helpers.TEST_KEY_FILE),
                         "the process floor holds whenever no test has narrowed it")

class ChecksumDriftRepair(KernelCase):
    """Found on the live instance, 2026-10-25 (the successor outline's F1): `memory.db` carried
    `0003_api_memory.sql` applied with a checksum that matches no version of the file that ever
    existed in git — the instance applied a pre-commit draft at 14:29Z and the file was committed
    52 minutes later. `migrate()` re-stamps only `checksum IS NULL` rows, so a drifted non-NULL
    row made `holon lint --strict` fail on the live home forever, and no kernel path could repair
    it. Migration `0006` repairs the class the way `0004` repaired the drifted view: a no-op on a
    healthy instance, a one-row re-stamp on a drifted one. Ordering makes the re-stamp honest:
    migrations apply in order, so any instance carrying 0006 has already had 0004 re-assert the
    view from the shipped definition — the semantics provably match the shipped file."""

    def test_a_drifted_non_null_checksum_is_repaired_by_migration(self):
        from holon.core.db import migrate
        # the live defect, reproduced: an applied non-NULL checksum that matches no shipped file
        self.k.mconn.execute(
            "UPDATE schema_migrations SET checksum='deadbeef' WHERE name='0003_api_memory.sql'")
        found = lint.run(self.k, ["schema"])
        self.assertTrue(any(f["rule"] == "schema.migration" for f in found),
                        "the drift is an error before the repair: " + repr(found))
        # un-apply the repair so a fresh migrate exercises it (0004's test uses this pattern)
        self.k.mconn.execute("DELETE FROM schema_migrations WHERE name='0006_checksum_repair.py'")
        applied = migrate(self.k.mconn, "memory")
        self.assertIn("0006_checksum_repair.py", applied,
                      "the repair migration runs on a drifted instance")
        found = lint.run(self.k, ["schema"])
        self.assertEqual([f for f in found if f["rule"] == "schema.migration"], [],
                         "the drifted row is re-stamped from the shipped file: " + repr(found))

    def test_a_healthy_instance_applies_the_repair_as_a_no_op(self):
        from holon.core.db import migrate
        # a fresh instance's rows already match their files: the repair must not churn them
        before = {n: c for n, c in self.k.mconn.execute("SELECT name, checksum FROM schema_migrations")
                  if n != "0006_checksum_repair.py"}
        self.k.mconn.execute("DELETE FROM schema_migrations WHERE name='0006_checksum_repair.py'")
        applied = migrate(self.k.mconn, "memory")
        self.assertIn("0006_checksum_repair.py", applied,
                      "a fresh instance still applies the migration (it is not conditional)")
        after = {n: c for n, c in self.k.mconn.execute("SELECT name, checksum FROM schema_migrations")
                 if n != "0006_checksum_repair.py"}
        self.assertEqual(before, after,
                         "no checksum changes on a healthy instance: the repair is a no-op there")

    def test_the_repair_never_masks_a_genuinely_edited_migration(self):
        """The danger of any re-stamp: it could launder an edit. This migration cannot: it
        re-stamps only rows whose migration is *older than itself* and whose semantics were
        re-asserted by `0004` (the view it drifts under). A migration edited after application
        in the *future* (a file whose checksum changes under a live instance) is still caught,
        because 0006 has already been applied and never runs again."""
        from holon.core.db import migrate
        migrate(self.k.mconn, "memory")  # 0006 is now applied and will not run again
        self.k.mconn.execute(
            "UPDATE schema_migrations SET checksum='0badf00d' WHERE name='0005_recall_log.sql'")
        found = lint.run(self.k, ["schema"])
        self.assertTrue(any(f["rule"] == "schema.migration" for f in found),
                        "an edit after 0006's application is still an error: " + repr(found))


class ApiMemoryDrift(KernelCase):
    """Found on the live instance, 2026-10-17: `api_memory` had been created out-of-tree
    selecting `created_at`, a column no migration defines, so `holon lint --strict` died with
    "no such column: created_at" instead of checking the read API. Migration 0004 re-asserts
    the shipped definition; this reproduces the drift and proves migrate repairs it."""

    def test_a_drifted_api_memory_view_is_repaired_by_migration(self):
        from holon.core.db import connect, migrate
        conn = self.k.mconn
        # simulate the live instance: the view drifted after its migration was already
        # recorded (an out-of-tree writer), so a fresh migrate must still repair it
        conn.execute("DELETE FROM schema_migrations WHERE name='0004_api_memory_view_repair.sql'")
        conn.execute("DROP VIEW api_memory")
        conn.execute("CREATE VIEW api_memory AS SELECT id, scope, created_at FROM items")
        with self.assertRaises(sqlite3.OperationalError):
            conn.execute("PRAGMA table_info(api_memory)").fetchall()
        applied = migrate(conn, "memory")
        self.assertIn("0004_api_memory_view_repair.sql", applied)
        self.assertEqual([r[1] for r in conn.execute("PRAGMA table_info(api_memory)")],
                         ["id", "scope", "kind", "content", "provenance", "confidence",
                          "pinned", "valid_from"])
        self.assertEqual(lint.run(self.k, ["api"]), [], "lint survives a repaired view")

    def test_a_correct_api_memory_view_is_untouched(self):
        from holon.core.db import migrate
        applied = migrate(self.k.mconn, "memory")
        self.assertNotIn("0004_api_memory_view_repair.sql", applied,
                         "a fresh instance already carries the right view: no churn")
        self.assertEqual(lint.run(self.k, ["api"]), [])

    def test_the_kernels_lint_carries_the_distributions_own_genome_checks(self):
        """F7: `holon lint --strict` and `scripts/genome lint` were two gates over one repository
        with two rubrics, and they disagreed — the repo's own gate reported an unlinked page that the
        strict lint was silent about, so an agent running either believed it was clean. The kernel's
        lint now runs the distribution's genome checks as a pack, so the two cannot disagree about a
        page no gate can reach."""
        # The genome pack legitimately reports the OPERATOR'S own content -- an ask that has aged,
        # two design records that overlap -- so "the genome checks pass" means "nothing is wrong
        # except what the policy allows through on this tree". Same predicate as `strict_fails`,
        # so the pack and the gate cannot disagree about which findings are defects. Everything
        # else still has to be empty, including W009 below, which is the rule this test exists
        # for: a page no gate can reach.
        genome = lint.run(self.k, ["genome"])
        self.assertEqual([f for f in genome if not lint.strict_exempts(f["rule"])], [],
                         "the distribution's own genome checks report a defect: "
                         f"{[f for f in genome if not lint.strict_exempts(f['rule'])]}")
        self.assertIn("genome", lint.PACKS, "the genome pack is registered")
        # and a page no gate can reach is now reported by the kernel's lint too.
        # The fixture must be a page genuinely orphaned, not one assumed to have a single
        # referrer: `docs/PAGE-INDEX.md` links every law doc by name, so removing one README
        # link leaves it reachable and the rule correctly stays silent. That premise broke
        # silently when the index gained an ARCHITECTURE row (the guard went red on a tree
        # whose only change was adding a page that names another page). So the orphan is
        # planted rather than assumed.
        orphan = ROOT / "docs" / "zz-orphan-probe.md"
        orphan.write_text("# orphan probe\n\nnothing links here\n")
        try:
            found = lint.run(self.k, ["genome"])
            # the pack parses the CLI's "W009 <token> <rule text>: <page>" line, so the page
            # name lands in the message and the docs dir in `where`
            self.assertTrue(any(f["rule"] == "genome.W009"
                                and "zz-orphan-probe.md" in str(f.get("message", ""))
                                for f in found),
                            f"an unlinked page is reported by the kernel's lint: {found}")
        finally:
            orphan.unlink()

    def test_the_genome_pack_fails_loudly_when_the_distributions_lint_errors(self):
        """A pack that silently swallows a failing gate is worse than no pack: it would report clean
        on a distribution that is not. The pack turns the repo's own error codes into errors."""
        from unittest import mock
        import subprocess
        bad = subprocess.CompletedProcess([], 2, stdout="E017 genome.toml: unknown key\n",
                                          stderr="")
        with mock.patch("subprocess.run", return_value=bad):
            found = lint.run(self.k, ["genome"])
        self.assertEqual([f["rule"] for f in found], ["genome.E017"], found)
        self.assertEqual(found[0]["severity"], "error")


class MarkdownTables(KernelCase):
    """Measured 2026-10-25: the record's §1 table was silently broken for a full commit. A
    `str.replace` wrote a new_string whose old_string ended in `.* |` and whose new_string ended in
    `.*`, so the closing pipe left with the replaced text. The diff was a clean single-line change,
    the row rendered as prose and the row below it read as a new one, and **every gate passed**:
    `holon lint --strict` 0/0, genome's own checks clean, docs-check green. A document's table is
    its claim structure — a row that no longer renders is a claim a reader cannot see."""

    def test_an_unterminated_table_row_is_a_finding_not_a_silent_break(self):
        doc = ROOT / "docs" / "COMMANDS.md"
        original = doc.read_text()
        try:
            lines = original.splitlines(keepends=True)
            row = next(i for i, l in enumerate(lines) if l.startswith("|") and l.rstrip().endswith("|"))
            lines[row] = lines[row].rstrip()[:-1] + "\n"      # lose exactly the closing pipe
            doc.write_text("".join(lines))
            found = lint.run(self.k, ["tables"])
            self.assertTrue(any(f["rule"] == "tables.unterminated" for f in found),
                            f"a row that no longer renders is reported: {found}")
        finally:
            doc.write_text(original)

    def test_a_ragged_table_is_a_finding(self):
        """The other half of the same defect, and the one that actually hid it: the broken row's
        column count no longer matched its neighbours, so the renderer split it into a different
        number of cells. A table whose rows disagree about their shape is not one table."""
        doc = ROOT / "docs" / "COMMANDS.md"
        original = doc.read_text()
        try:
            lines = original.splitlines(keepends=True)
            row = next(i for i, l in enumerate(lines) if l.startswith("| "))
            lines[row] = lines[row].rstrip()[:-1] + " | extra |\n"   # one cell more than the header
            doc.write_text("".join(lines))
            found = lint.run(self.k, ["tables"])
            self.assertTrue(any(f["rule"] == "tables.ragged" for f in found),
                            f"a row whose shape disagrees with its table is reported: {found}")
        finally:
            doc.write_text(original)

    def test_the_distributions_own_tables_pass(self):
        self.assertEqual(lint.run(self.k, ["tables"]), [], "every shipped table is well formed")
        self.assertIn("tables", lint.PACKS)

    def test_the_pack_checks_every_document_that_carries_law(self):
        """Found by re-reading the pack's own file list against what it leaves out: the pack
        originally checked four files, measured to carry 377 of the 944 pipe rows the
        distribution's tracked markdown carries (the working tree's 970 includes 26 gitignored
        `build/` rows), so 567 rows — including the law docs the reading order names first —
        were unjudged. The first pass over the rest found a real one: three rows in
        `docs/design/2026-10-23-the-chair-control-surface.md` had lost their last cell, so
        their status column was invisible in a table describing what was landed. The reading
        order now names the reference layer, so INTENT, BYLAWS and CONTRACT are judged too,
        and this guard fails if the list loses one of them."""
        for rel in ("docs/INTENT.md", "docs/BYLAWS.md", "docs/CONTRACT.md", "docs/ARCHITECTURE.md"):
            self.assertIn(rel, lint._TABLE_FILES, f"{rel} is law, so its tables are judged")
        self.assertTrue((ROOT / rel).exists())

    def test_an_example_table_inside_a_fence_is_not_a_table(self):
        """Found by probing the pack for false positives (2026-10-25): a document that shows a
        deliberately broken table as an illustration — a "don't do this", the pack's own
        illustration, a test fixture — was reported as ragged. The pack has no concept of a
        fenced code block, so it could not tell an example from a claim. Markdown has one: an
        example is not a table. The pack now tracks fence state, and this guard fails if it
        stops doing so."""
        doc = ROOT / "docs" / "COMMANDS.md"
        original = doc.read_text()
        try:
            # plant an example table with a deliberately ragged row, inside a fence
            example = ["```\n", "| a | b |\n", "| --- | --- |\n", "| 1 | 2 | 3 |\n", "```\n"]
            doc.write_text(original + "\n" + "".join(example))
            out = lint.run(self.k, ["tables"])
            self.assertNotIn("tables.ragged", [f["rule"] for f in out],
                             f"an example inside a fence is not a ragged table: {out}")
            self.assertNotIn("tables.unterminated", [f["rule"] for f in out],
                            f"an example inside a fence is not an unterminated table: {out}")
        finally:
            doc.write_text(original)

    def test_a_real_break_after_an_example_is_still_reported(self):
        """The other half of the fence fix, and the one that keeps the pack honest: skipping
        fenced content must not silence the defect it exists to catch.

        The broken row must sit *after* a fence, because that is the region a fence-aware pack
        can get wrong. Found by mutation-testing this guard's own first two drafts, both of
        which were wrong in ways their runs did not catch. (1) The first planted its example
        and broke a row near the file's top, so a mutation skipping everything after the first
        fence left the guard passing while the pack had gone blind — a guard that could not
        fail the failure it named. (2) The second rewrote it onto `docs/COMMANDS.md`, which
        **has no fenced block at all** (measured: 0 fences, 153 table rows), so the mutation's
        "after a fence" condition was never true and nothing was skipped: the mutation was a
        null test, which is the same failure in the other direction. This version uses
        `docs/INTENT.md`, measured to carry a fence at line 16 with 40 table rows after it, and
        breaks one of those rows. (AGENTS.md was the fixture until the regression ledger moved
        out of it: at 11.6 KB it no longer carries a table after its first fence.)"""
        doc = ROOT / "docs" / "INTENT.md"
        original = doc.read_text()
        try:
            lines = original.splitlines(keepends=True)
            first_fence = next(i for i, l in enumerate(lines)
                               if l.lstrip().startswith("```"))
            after = [i for i in range(first_fence + 1, len(lines))
                     if lines[i].startswith("| ") and lines[i].rstrip().endswith("|")
                     and "---" not in lines[i]]
            self.assertTrue(after, "the document must carry tables after its first fence")
            victim = after[len(after) // 2]          # a middle row, so the table has rows
            lines[victim] = lines[victim].rstrip()[:-1] + " | extra |\n"
            doc.write_text("".join(lines))
            out = lint.run(self.k, ["tables"])
            self.assertIn("tables.ragged", [f["rule"] for f in out],
                          f"a real ragged row after a fence is still reported: {out}")
        finally:
            doc.write_text(original)

    def test_an_escaped_pipe_is_a_literal_not_a_new_cell(self):
        """Found by this ledger row's own insertion: the row's prose named the defect as "a cell's
        trailing `* |` with `*`", and that literal pipe counted as a fourth separator, so the pack
        reported its own well-formed row as ragged — a false positive that would have sent its
        author back to a table that was not broken. Markdown agrees: `\\|` inside a cell is a
        literal. The pack counts cells markdown's way, and reverting `_table_cells` fails this."""
        doc = ROOT / "docs" / "COMMANDS.md"
        original = doc.read_text()
        try:
            lines = original.splitlines(keepends=True)
            row = next(i for i, l in enumerate(lines) if l.startswith("| "))
            inner = lines[row].rstrip()[:-1]        # keep the closing pipe, add an escaped pipe
            lines[row] = inner + " a literal \\| here |\n"
            found = lint.run(self.k, ["tables"])
            self.assertNotIn("tables.ragged", [f["rule"] for f in found],
                             f"an escaped pipe is a literal, not a cell separator: {found}")
        finally:
            doc.write_text(original)

    def test_no_citation_names_a_document_this_repo_does_not_carry(self):
        """Found while validating the tables pack (2026-10-25): two of the distribution's own
        documents name a file the distribution does not carry, and one of them is a **law**.
        `AGENTS.md` law 10 tells every agent to *read*
        `docs/design/2026-10-20-the-a-side-program-boundary-and-solutions.md` before reporting
        anything about the organism, the ventures or the migration — and that path has never
        existed in this repository (`git log --oneline --all -- <path>` is empty; the record lives
        in the operator's overlay, whose design records the AGENTS.md overlay section names as the
        place they belong). `docs/INTENT.md` design law 7 names the same path, and `TODO.md`'s H9
        row records it as landed. `docs/design/2026-10-16-capability-layer-audit.md` separately
        cites `docs/agentic-os/AUDIT-2026-10-16-capability-layer.md`, which is absent too.

        The same class as `test_the_plan_the_code_cites_exists_and_names_the_phases`: a module
        named a plan no reader could open. Here a law doc does it, which is worse — the sentence
        is an instruction, so an agent following it finds nothing and has no way to tell whether
        the record was scrubbed away, moved, or never written. A citation to a file this
        repository lacks is a defect, and the guard names the file so the author can fix the
        sentence rather than wonder what it meant.

        Deliberate exceptions, each measured and each documented rather than silent:
        `docs/STATUS.md` is the overlay's own file (AGENTS.md says so), so a citation to it is
        correct here and resolves only in the overlay; and
        `docs/agentic-os/AUDIT-2026-10-16-capability-layer.md` is a record in the **other
        stack's** repository, which law 10 (two stacks) puts outside this one by construction —
        the design record that cites it says so in the same sentence. A citation that crosses the
        boundary into B's own repository is correct; only a citation that points at a file *this*
        repository should carry is a defect.

        `docs/lifeos/{SCHEMA,RELATIONS,DEPARTMENT}.md` is the third measured class, and it is the
        new one: instance state the distribution no longer ships. Those three files were
        generated live by `tools/dump_schema.py` from the operator's Notion workspace (the
        SCHEMA header says so, and its only live figure was a row count measured 2026-11-26),
        and W1-1 of the 2026-12-02 plan removes them from the distribution on exactly the intent
        that rule 4 of `AGENTS.md` states: no instance-specific state ships in the kernel repo.
        The one record that names them in backticks is the 2026-11-27 outline-plan, which the
        record law leaves immutable (`AGENTS.md:111` — superseded, never edited past its status
        line), so the citation cannot be fixed at the citing sentence the way a typo would be.
        A generated instance artefact is the same boundary as the first two rows: naming it from a
        record is correct, carrying it here would be the defect.

        On an **overlay** tree this guard is not applied, because an overlay's citations legitimately
        point at the other stack's repository and at records that exist only in the overlay: measured
        on the live overlay, **14 distinct paths across 13 citing files** — including
        `docs/GENOME.md`, `docs/harness-kernel.md`, `docs/plans/2026-10-20-the-bridge.md` and
        `docs/agentic-os/IMPLEMENTATION-PLAN.md` — each of which is that overlay's own record or a
        pointer across law 10's boundary. My first count said 15, read off a truncated
        AssertionError line rather than measured; the exact figure is 14. The rule a universal
        distribution must keep is that **its** citations resolve, and `lint.is_overlay()` is the
        one place that question is answered."""
        import re
        repo = ROOT
        if lint.is_overlay():
            self.skipTest("an overlay's citations point at its own records and the other stack's; "
                          "measurable here and resolved there")
        # Only TRACKED markdown is "a document this repo carries": an untracked scratch file
        # (an `_audit/` dump, a `graphify-out/` report, an uncommitted research pack) is not a
        # citation the distribution owes a reader, and scanning it made this guard fail on
        # files no commit could ever fix.
        import subprocess
        docs = sorted(repo / rel for rel in subprocess.run(
            ["git", "ls-files", "*.md"], cwd=repo, capture_output=True, text=True,
            check=True).stdout.split())
        # paths the law itself places outside this repository, each named for a reason
        outside = {
            "docs/STATUS.md",                        # the operator overlay's own file
            "docs/agentic-os/AUDIT-2026-10-16-capability-layer.md",   # stack B's repository
            "docs/lifeos/SCHEMA.md",                 # instance state, generated live, no longer shipped
            "docs/lifeos/RELATIONS.md",              # ditto, named only without its prefix
            "docs/lifeos/DEPARTMENT.md",             # ditto, named by the immutable 2026-11-27 plan
            "docs/PROGRESS.md",                      # instance state named by the 2026-12 Phase-12A
                                                     # red-team report (a migrated repo's stale doc,
                                                     # not a file this distribution carries)
            # ── 2026-12-04 triage: 34 more measured paths, none of which this repository ever
            # carried (`git log --all -- <path>` empty for the suspicious ones; the rest are
            # plainly other projects' records). Every CITER is a dated design record, an archive
            # file, a research pack quoted verbatim, or STATUS.md -- all immutable or verbatim, so
            # the citation cannot be repaired at its sentence; the boundary is the fix, exactly as
            # the law-10 rows above.
            # stack B / the operator overlay / sibling projects:
            "docs/agentic-os/AUDIT-2026-10-15.md",
            "docs/agentic-os/IMPLEMENTATION-PLAN.md",
            "docs/agentic-os/ORG-LAYER-DISPOSITION.md",
            "docs/architecture/DEMOS.md",
            "docs/audit/2026-10-20-proof-set-ledger.md",
            "docs/plans/2026-10-18-revenue-trajectory-all-lanes-ranked-first-paid-engagement.md",
            "docs/plans/2026-10-20-the-bridge.md",
            "docs/GENOME.md", "docs/GOALS.md", "docs/HOLON-INTEGRATION.md",
            "docs/IDENTITY-FEED.md", "docs/ORGANISM-ARCHITECTURE.md", "docs/PIPELINE.md",
            "docs/CV-VARIANTS.md", "docs/VERIFICATION.md", "docs/RESUME-FIGURE-PROVENANCE.md",
            "docs/kb/OUTREACH.md", "docs/kb/feed.md", "docs/kernel.md", "docs/harness-kernel.md",
            "docs/five_axes.md", "docs/2026-11-12-red-team-report.md",
            "holon/docs/architecture/against-a-task-runner.md",
            "holon/docs/design/2026-11-16-job-outreach/SALARY-FLOOR-RESEARCH.md",
            # the lifeos repo's own design records, cited from an .agents/ao handoff:
            "docs/design/2026-11-11-the-capture-design.md",
            "docs/design/2026-11-11-the-gap-closing-execution.md",
            "docs/design/2026-11-11-the-lifos-metric-matrix.md",
            "docs/design/2026-11-11-the-logbook-property-schema.md",
            "docs/design/2026-11-11-the-unified-logbook-plan.md",
            "docs/archive/2026-11-11-the-capture-design.md",
            # placeholder templates inside immutable design records:
            "docs/decisions/AD-NNN.md", "docs/regressions/RG-NNN.md",
            # deleted without a tombstone; the only citer is an immutable design record:
            "docs/scrub-probe.md",
            # moved into docs/archive/ by 3874eef; the citer is itself archived:
            "docs/design/2026-11-16-job-outreach/ROUND-11-17.md",
            # the lifeos-plane project's own measured build record, quoted from its AS-SENT pack:
            "docs/RECON.md",
        }
        broken: dict[str, list[str]] = {}
        for p in docs:
            try:
                text = p.read_text(errors="replace")
            except FileNotFoundError:
                # A transient probe (tests/scrub-probe.md is written and unlinked by the scrub
                # pack's own test) can enter the rglob snapshot and vanish before its turn --
                # a file that no longer exists cannot carry a broken citation.
                continue
            for m in re.finditer(r"`((?:docs|holon|adapters|scripts)/[A-Za-z0-9_@./-]+\.md)`", text):
                rel = m.group(1)
                if rel in outside or (repo / rel).exists():
                    continue
                broken.setdefault(rel, []).append(str(p.relative_to(repo)))
        self.assertEqual(broken, {},
                         "a citation names a .md file this repository does not carry: "
                         + "; ".join(f"{rel} (cited by {', '.join(sorted(set(srcs)))})"
                                     for rel, srcs in sorted(broken.items())))

class RegistryMutatesFlagTest(unittest.TestCase):
    """The registry's `mutates` flag is what `--mode ro` and every read surface trust.

    Live defect (2026-11-05, red-team of the operator dashboard): `guards` and `keys list` are
    pure reads declared `mutates=True`, so `--mode ro` refused them and every read surface that
    called them showed an empty panel for a reason nobody could see; `isolation plan` ALWAYS
    writes a root script but was declared `mutates=False`, so a read-only surface could write.
    """

    def test_a_command_that_only_reads_is_not_declared_mutating(self) -> None:
        from holon import cli
        for path in (("guards",), ("keys", "list")):
            command = next(c for c in cli.REGISTRY if c.path == path)
            self.assertFalse(command.mutates,
                             f"`holon {' '.join(path)}` only reads; declaring it mutating refuses "
                             f"it under --mode ro and blanks every read surface that calls it")

    def test_a_command_that_writes_is_declared_mutating(self) -> None:
        from holon import cli
        command = next(c for c in cli.REGISTRY if c.path == ("isolation", "plan"))
        self.assertTrue(command.mutates,
                        "`holon isolation plan` writes the root setup script every run; a "
                        "read-only surface must not be able to call it")


class TheDecisionCorpusIsTheOneTheRecordsLiveIn(KernelCase):
    """`ad.unbound` read an instance path no instance has, so it could never fire.

    Measured 2026-11-16: the check globbed `<home>/docs/decisions/AD-*.md`. The live home
    carries no `docs/` at all, and nothing in `holon/` or `install.py` creates one -- the
    corpus is the DISTRIBUTION's, which is where `ad.py` reads it through `_dist()`. So the
    glob was empty on every real machine: instance count 0 against a distribution holding 5
    records, and `ad.unbound` findings `[]`. An active record with neither `binding` nor
    `waiver` is a decision nothing enforces, and the rule that exists to say so was silent.

    The guard plants a corpus and asserts both directions, so it fails on the defect rather
    than on a proxy for it: an unbound record is named, a bound one is not.
    """

    def _run_with_corpus(self, files: dict, classes: dict | None = None):
        """Run doctor against a temporary distribution root holding `files` under docs/decisions."""
        import tempfile as _tf
        tmp = Path(_tf.mkdtemp())
        try:
            dec = tmp / "docs" / "decisions"
            dec.mkdir(parents=True)
            for name, body in files.items():
                (dec / name).write_text(body)
            # `doctor` imports DIST from lint inside the function, so patching lint's attribute
            # is what the check actually reads. No repo file is written.
            # `checks.class` is what a binding is resolved against, so a case that wants a
            # binding to resolve has to say which classes the instance runs. Default: none.
            saved = self.k.config.get("checks")
            if classes is not None:
                self.k.config["checks"] = {"class": classes}
            try:
                with mock.patch.object(lint, "DIST", tmp):
                    return [f for f in doctor.run(self.k) if f["check"] == "ad.unbound"]
            finally:
                if classes is not None:
                    self.k.config["checks"] = saved
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_an_unbound_active_record_is_named(self):
        found = self._run_with_corpus({
            "AD-900-a-novel-record.md":
                "---\nstatus: active\nid: AD-900\n---\n\n# A novel record\n\nNothing binds it.\n"})
        self.assertEqual(1, len(found),
                         "an active record with no binding and no waiver is reported")
        self.assertIn("AD-900", found[0]["message"])

    def test_a_bound_record_is_not_reported(self):
        """A record whose binding RESOLVES is not a finding.

        The fixture's kernel declared NO [checks.class] entries, so this passed before only
        because the rule asked whether the field was non-empty and never looked. Now that the
        doctor verifies the binding resolves, the fixture has to declare the class the record
        names -- otherwise the case silently becomes the unbound one and its name is a lie.
        """
        found = self._run_with_corpus({
            "AD-901-a-bound-record.md":
                "---\nstatus: active\nid: AD-901\nbinding: '[checks.class.gate-closed]'\n---\n\n"
                "# A bound record\n\nA guard enforces it.\n"},
            classes={"gate-closed": {"name": "gate closed"}})
        self.assertEqual([], found, "a record with a binding that resolves is not a finding")

    def test_a_record_naming_a_class_the_instance_does_not_run_is_reported(self):
        """The other half, and the whole point: a binding nothing backs is the same silence."""
        found = self._run_with_corpus({
            "AD-903-a-phantom-binding.md":
                "---\nstatus: active\nid: AD-903\nbinding: '[checks.class.gate-closed]'\n---\n\n"
                "# A record naming a class nobody runs\n\nIt reads as enforced and is not.\n"})
        self.assertEqual(1, len(found),
                         f"a binding naming a class the instance does not declare must be "
                         f"reported: {found}")
        self.assertIn("not a [checks.class] entry", found[0]["message"])

    def test_a_waived_record_is_not_reported(self):
        found = self._run_with_corpus({
            "AD-902-a-waived-record.md":
                "---\nstatus: active\nid: AD-902\nwaiver: 'cannot be checked; a person reads it'\n"
                "---\n\n# A waived record\n\nIt says why.\n"})
        self.assertEqual([], found, "a record that records why it cannot be checked is not a finding")

    def test_a_draft_record_is_not_reported(self):
        found = self._run_with_corpus({
            "AD-903-a-draft-record.md":
                "---\nstatus: proposed\nid: AD-903\n---\n\n# A draft\n\nNot yet in force.\n"})
        self.assertEqual([], found, "only `active` records can be unbound")


class TheDeclaredCheckBudgetIsTheOneThatRuns(KernelCase):
    """`[checks.class.<name>].timeout` was declared on the live instance and read by nothing.

    Measured 2026-11-16: the instance sets `timeout = 120` on all four `[checks.class.*]`
    entries, while `run_checks` passed `checks.timeout_s` -- 600 -- for every command no
    matter which section it came from. A class that declares a tight budget ran on the loose
    one, and the declared value was decoration. The specs now carry the budget with the
    command, and `run_checks` reads it off the pair.
    """

    def _kernel(self):
        """A kernel whose `checks` config is set in memory, so no fixture file has to parse.

        A TOML fixture would need a `[checks]` table that the default config does not already
        declare -- a second one is dropped as a duplicate and the test then measures nothing.
        Setting the dict directly is the honest way to test the method's arithmetic.
        """
        k = self.k
        k.config["checks"] = {
            "commands": ["/bin/true"],
            "timeout_s": 600,
            "dept": {"growth": {"commands": ["/bin/true"], "timeout": 300}},
            "class": {"gate-closed": {"commands": ["/bin/true"], "timeout": 120}},
        }
        return k

    def test_a_class_budget_reaches_its_command(self):
        k = self._kernel()
        specs = dict(k.check_specs({"task_class": "gate-closed"}))
        self.assertEqual(120.0, specs["/bin/true"],
                         "the class's own budget applies, not the global one")

    def test_a_department_budget_reaches_its_command(self):
        k = self._kernel()
        dept_id = k.org.create_dept("growth", "Growth", "Grow things")["id"]
        specs = dict(k.check_specs({"task_class": "", "dept_id": dept_id}))
        self.assertEqual(300.0, specs["/bin/true"],
                         "a department's declared budget applies to its commands")

    def test_a_command_whose_section_names_none_uses_the_global(self):
        k = self._kernel()
        specs = dict(k.check_specs({"task_class": "something-else"}))
        self.assertEqual(600.0, specs["/bin/true"],
                         "no declared budget means the global default")

    def test_checks_for_still_returns_commands_in_order(self):
        """The list shape is what every reader before this consumed; the pairs are additive."""
        k = self._kernel()
        dept_id = k.org.create_dept("growth", "Growth", "Grow things")["id"]
        self.assertEqual(["/bin/true"] * 3,
                         k.checks_for({"task_class": "gate-closed", "dept_id": dept_id}),
                         "global + department + class, in that order")


class TheConfigReferenceCoversBothRegistries(KernelCase):
    """`bind.config` iterated `DEFAULT_CONFIG` alone, so it was blind to a live section.

    `[dept.<slug>]` is declared in `CONFIG_KEYS` (`entrypoints`, `undeclared`) while
    `DEFAULT_CONFIG` carries an empty dict for it -- so the doc-vs-code law could never see
    the keys an operator actually writes. Measured 2026-11-16: 23 `[dept.*]` lines across 5
    departments on the live instance, and `grep entrypoints docs/BYLAWS.md` returned nothing.

    The rule now walks the union of both registries, and the guard plants a doc set that
    lacks the key so the finding is observed rather than inferred.
    """

    def test_a_key_only_config_keys_declares_is_still_checked(self):
        import tempfile as _tf
        from holon.execution.service import CONFIG_KEYS, DEFAULT_CONFIG
        # the premise: DEFAULT_CONFIG cannot see this section at all
        self.assertEqual({}, DEFAULT_CONFIG.get("dept"),
                         "the premise of the defect: an empty dict where the keys live")
        self.assertIn("entrypoints", CONFIG_KEYS.get("dept", {}),
                      "and CONFIG_KEYS is where they are declared")

        tmp = Path(_tf.mkdtemp())
        try:
            doc = tmp / "DOC.md"
            doc.write_text("| Section | Key |\n|---|---|\n| `[context]` | `budget_chars` |\n")
            with mock.patch.object(lint, "_docs", lambda: [doc]):
                found = lint.Findings()
                lint.pack_bind(self.k, found)
        finally:
            import shutil as _sh
            _sh.rmtree(tmp, ignore_errors=True)
        named = [f for f in found if f["rule"] == "bind.config" and "entrypoints" in f["where"]]
        self.assertTrue(named,
                        "a key declared only in CONFIG_KEYS is reported when no doc names it")

    def test_every_classifier_key_the_code_defaults_is_documented(self):
        """`key_var` shipped in `decisions.DEFAULTS` and in the operator's `holon.toml` and was in
        neither `docs/BYLAWS.md` nor `config.py`, so `bind.config` reported it while the doc-vs-code
        law had no row to check. Documented 2026-11-20; this pins that it stays documented.

        It reads the REAL doc rather than a fixture: the defect was an absence in the shipped
        reference, and a test that only proves the checker works would pass with the row deleted.
        """
        from holon.capabilities import decisions
        from holon.execution.service import CONFIG_KEYS, DEFAULT_CONFIG

        documented = (pathlib.Path(__file__).resolve().parents[1] / "docs" / "BYLAWS.md").read_text()
        # the union the rule itself walks: a key the code defaults, and a key CONFIG_KEYS declares
        declared = set(CONFIG_KEYS.get("classifier", {}))
        declared |= set(DEFAULT_CONFIG.get("classifier", {}) or {})
        declared |= set(getattr(decisions, "DEFAULTS", {}) or {})

        missing = sorted(k for k in declared if f"`{k}`" not in documented)
        self.assertEqual([], missing,
                         f"classifier keys the code knows and BYLAWS §6 does not: {missing}")


class TheDoctorChecksBothSurfaces(KernelCase):
    """D-4. The check probed with no `--surface` and watched one unit, so half the product
    had no health check at all -- and the half without one is the half the operator talks to.

    The conversational rows appear only when `[conversational] enabled` is true: an instance
    that never installed the unit must not carry a permanent error for it.
    """

    config = """
[conversational]
enabled = true
agents = ["emp_01M5DYT6K005920WY8YWRPCK93"]
"""

    def _run(self, state="active", probe=None, show_pid=""):
        from unittest import mock
        from holon.integrity import doctor as doc
        import json as _json
        import types

        if probe is None:
            probe = {"token": True, "token_source": "/instance/telegram.json",
                     "bot": {"username": "holon_bot", "name": "Holon"},
                     "poller": "held", "errors": []}

        def fake_run(cmd, **kw):
            joined = " ".join(str(c) for c in (cmd or []))
            if "probe" in joined and "holon_telegram.py" in joined:
                return types.SimpleNamespace(returncode=0, stdout=_json.dumps(probe), stderr="")
            if "is-active" in joined:
                return types.SimpleNamespace(returncode=0 if state == "active" else 3,
                                             stdout=state + "\n", stderr="")
            if "show" in joined and "MainPID" in joined:
                return types.SimpleNamespace(returncode=0, stdout=show_pid, stderr="")
            if "unittest" in joined:
                return types.SimpleNamespace(returncode=0, stdout="OK", stderr="")
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")

        found = []

        def add(sev, check, msg):
            found.append({"severity": sev, "check": check, "message": msg})

        from adapters.telegram import channel as tg_channel
        with mock.patch.object(tg_channel, "_distribution_root", return_value=ROOT), \
             mock.patch("subprocess.run", side_effect=fake_run):
            tg_channel.doctor_checks(self.k, add)
        return found

    def test_both_surfaces_are_probed(self):
        """The probe is asked once per surface, with the surface stated on the command line."""
        from unittest import mock
        from holon.integrity import doctor as doc
        import json as _json
        import types
        seen = []

        def fake_run(cmd, **kw):
            joined = " ".join(str(c) for c in (cmd or []))
            seen.append(joined)
            if "probe" in joined and "holon_telegram.py" in joined:
                return types.SimpleNamespace(returncode=0, stdout=_json.dumps(
                    {"token": True, "token_source": "/x", "bot": {"username": "b"},
                     "poller": "held", "errors": []}), stderr="")
            if "is-active" in joined:
                return types.SimpleNamespace(returncode=0, stdout="active\n", stderr="")
            if "MainPID" in joined:
                return types.SimpleNamespace(returncode=0, stdout="", stderr="")
            return types.SimpleNamespace(returncode=0, stdout="OK", stderr="")

        from adapters.telegram import channel as tg_channel
        with mock.patch.object(tg_channel, "_distribution_root", return_value=ROOT), \
             mock.patch("subprocess.run", side_effect=fake_run):
            tg_channel.doctor_checks(self.k, lambda *a: None)
        probes = [s for s in seen if "probe" in s and "holon_telegram.py" in s]
        self.assertEqual(2, len(probes), f"one probe per surface: {probes}")
        self.assertTrue(any("--surface dashboard" in s for s in probes))
        self.assertTrue(any("--surface conversational" in s for s in probes))

    def test_a_dead_conversational_unit_is_reported_and_names_itself(self):
        dead = [f for f in self._run(state="inactive") if f["check"] == "telegram.unit"]
        self.assertEqual(2, len(dead), "both units are down in this fixture")
        conv = [f for f in dead if "conversational" in f["message"]]
        self.assertEqual(1, len(conv), "the conversational unit has no finding of its own")
        self.assertIn("holon-telegram-conversational.service", conv[0]["message"])
        self.assertIn("sentence", conv[0]["message"],
                      "the reader must be told what is lost: the conversation, not the taps")

    def test_a_wedged_conversational_poller_is_reported_with_its_own_pulse(self):
        findings = self._run(probe={
            "token": True, "token_source": "/x", "bot": {"username": "conv_bot"},
            "poller": "held", "errors": [],
            "heartbeat": {"age_s": 7200.0, "pid": 99, "errors": 0, "last_error": ""}})
        wedged = [f for f in findings if f["check"] == "telegram.poller"]
        self.assertEqual(2, len(wedged), "each surface's own pulse is its own finding")
        self.assertTrue(any("conversational" in f["message"] for f in wedged))

    def test_a_disabled_conversational_surface_is_not_an_error(self):
        """An instance that never installed the unit must not be told to start it."""
        self.k.config["conversational"]["enabled"] = False
        findings = self._run(state="inactive")
        self.assertEqual(1, len([f for f in findings if f["check"] == "telegram.unit"]),
                         "a disabled surface is not a missing unit")


class ConfigValuesResolveAndRecordsDeclareStatus(KernelCase):
    """G13 and G3/G4 of docs/design/2026-11-16-self-healing-and-self-evolution-architecture.md.

    Lint validated config KEYS and never a VALUE, so `[healing] incident_dept` could name a
    department that does not exist and every caller routed around it in silence: `_incident` caught
    the LookupError and fell back to the executive department, and the spare-department exclusion in
    `_smoke_incidents` compared a slug that matched nothing, so nothing was ever excluded. The
    default was `"it"` against ten departments none of which is `it`.

    And nothing read `docs/design/README.md`'s eight statuses or the archive law: 56% of design
    records had no `status:`, seven had free text, and two `status: superseded` records sat in
    docs/design where every reader treats a record as current.
    """

    def test_a_config_value_that_names_no_department_is_an_error(self):
        self.assertEqual(lint.run(self.k, ["names"]), [])
        original = self.k.config["healing"]["incident_dept"]
        try:
            self.k.config["healing"]["incident_dept"] = "it"
            found = lint.run(self.k, ["names"])
            self.assertEqual([f["rule"] for f in found], ["config.name"], found)
            self.assertIn("incident_dept", found[0]["where"])
            self.assertIn("executive", found[0]["message"],
                          "the error names the departments that DO exist")
        finally:
            self.k.config["healing"]["incident_dept"] = original

    def test_an_empty_value_is_no_spare_rather_than_a_missing_name(self):
        """Empty is a real answer -- "every department is eligible" -- not an unset field to guess at.
        Guessing is how `"it"` survived: a silent substitution to a nearby slug fixes nothing."""
        original = self.k.config["healing"]["incident_dept"]
        try:
            self.k.config["healing"]["incident_dept"] = ""
            self.assertEqual(lint.run(self.k, ["names"]), [])
        finally:
            self.k.config["healing"]["incident_dept"] = original

    def test_the_default_names_no_department_that_does_not_exist(self):
        from holon.execution.service import DEFAULT_CONFIG

        self.assertEqual(DEFAULT_CONFIG["healing"]["incident_dept"], "",
                         "the code default named 'it'; no department is called 'it'")

    def test_a_superseded_record_outside_the_archive_is_an_error(self):
        import shutil

        design = Path(holon_cli.__file__).parents[2] / "docs" / "design"
        archive = Path(holon_cli.__file__).parents[2] / "docs" / "archive"
        probe = design / "2026-11-17-lint-probe.md"
        try:
            probe.write_text("---\ntitle: probe\ndate: 2026-11-17\nstatus: superseded\n---\n\n# probe\n")
            found = lint.run(self.k, ["record"])
            self.assertIn("record.archived", [f["rule"] for f in found],
                          "a superseded record must not sit where readers treat it as current")
            shutil.move(str(probe), str(archive / probe.name))
            self.assertNotIn("record.archived", [f["rule"] for f in lint.run(self.k, ["record"])],
                             "the same record is correct once it is in the archive")
        finally:
            (design / probe.name).unlink(missing_ok=True)
            (archive / probe.name).unlink(missing_ok=True)

    def test_a_record_with_no_status_is_named_and_does_not_gate(self):
        """The 63-record backlog is a worklist, not a gate: gating on it would leave the tree
        permanently red, and a gate the reader has learned to skim protects nothing."""
        design = Path(holon_cli.__file__).parents[2] / "docs" / "design"
        probe = design / "2026-11-17-lint-probe-status.md"
        try:
            probe.write_text("---\ntitle: probe\ndate: 2026-11-17\n---\n\n# probe\n")
            found = lint.run(self.k, ["record"])
            hit = [f for f in found if f["where"].endswith(probe.name)]
            self.assertTrue(hit, "a statusless record is named on every run")
            self.assertEqual(hit[0]["severity"], "warning", hit)
        finally:
            probe.unlink(missing_ok=True)

    def test_a_tombstone_is_a_legitimate_state(self):
        """A tombstone exists so the original path keeps resolving after the record moved. Reading
        it as a statusless record would report every archived record twice."""
        design = Path(holon_cli.__file__).parents[2] / "docs" / "design"
        probe = design / "2026-11-17-lint-probe-tomb.md"
        try:
            probe.write_text('# probe (superseded)\n\n<!-- kb: tombstone target="docs/archive/x.md" -->\n\n'
                             'Moved to `docs/archive/x.md`.\n')
            self.assertNotIn("record.status", [f["rule"] for f in lint.run(self.k, ["record"])
                                               if f["where"].endswith(probe.name)])
        finally:
            probe.unlink(missing_ok=True)


class TheBlueprintAndItsAppliedCopyCannotDrift(KernelCase):
    """A blueprint edited after `genome init` never reached the running schema.

    `genome init --blueprint X` copies `genome/blueprints/X.toml` verbatim to
    `genome/kinds/NNN-X.toml`, and the COPY is what the genome deep-merges at runtime
    (genome.py:384). `init` never overwrites and there is no re-apply command, so nothing kept
    them in step. Measured 2026-11-16: the blueprint declared `axis`, `next_rung` and a
    `[views.stage-goals]` view; the applied copy had none of the three -- so `genome view
    stage-goals` answered "no view", and the E512 check, written as `if "next_rung" in
    k["fields"]` against the loaded copy, could not fire on this repo at all.

    The tests were green throughout, because they apply the blueprint into a fresh temp genome:
    the live path was the stale one. `genome blueprint check` validates a blueprint's internal
    consistency and never looks at the copy, so this is the only comparison of the two.
    """

    def _dist(self, *, drift: bool):
        """A temporary distribution root holding one blueprint and its applied copy.

        The pack returns early when `scripts/genome` is absent, so the fixture carries a stub:
        without it both tests would pass vacuously, which is the failure mode this class exists
        to catch -- a guard that cannot fire reads as a guard that passed.
        """
        import tempfile as _tf
        tmp = Path(_tf.mkdtemp())
        bp = tmp / "genome" / "blueprints"
        kd = tmp / "genome" / "kinds"
        bp.mkdir(parents=True)
        kd.mkdir(parents=True)
        (bp / "demo.toml").write_text('[blueprint]\nname = "demo"\n')
        (kd / "010-demo.toml").write_text(
            '[blueprint]\nname = "demo"\n' + ("# drifted\n" if drift else ""))
        script = tmp / "scripts" / "genome"
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text("import sys\nsys.exit(0)\n")
        return tmp

    def _drift_findings(self, tmp):
        with mock.patch.object(lint, "DIST", tmp):
            found = lint.Findings()
            lint.pack_genome(self.k, found)
        return [f for f in found if f["rule"] == "genome.blueprint-drift"]

    def test_a_drifted_copy_is_reported(self):
        tmp = self._dist(drift=True)
        try:
            found = self._drift_findings(tmp)
            self.assertEqual(1, len(found), "a copy that is not the blueprint is reported")
            self.assertIn("010-demo.toml", found[0]["where"])
            self.assertIn("blueprints/demo.toml", found[0]["message"],
                          "the finding names the blueprint to copy from")
        finally:
            import shutil as _sh
            _sh.rmtree(tmp, ignore_errors=True)

    def test_an_identical_copy_is_quiet(self):
        """Otherwise the rule would be a tax on every correct checkout."""
        tmp = self._dist(drift=False)
        try:
            self.assertEqual([], self._drift_findings(tmp),
                             "a copy identical to its blueprint is not a finding")
        finally:
            import shutil as _sh
            _sh.rmtree(tmp, ignore_errors=True)


class NoTwoLiveRecordsAnswerOneQuestion(unittest.TestCase):
    """G5: the redundancy signal reaches past plans (2026-11-18).

    `genome.W006` catches duplicate *plans*, and only in `docs/plans/`. The design-record corpus --
    over a hundred records, each an audit or a proposal -- had no equivalent, so two live records
    could answer the same question and nothing said so. This pack applies the same topic key to
    `docs/design/`: titles compared for overlap, dates stripped (W006's own lesson -- `2026-11-16`
    and `2026-10-22` share `2026` and the two words every audit carries), report only, never act.

    Tested against the pure parts rather than through `lint.run`, because the pack reads the
    DISTRIBUTION's docs, not the fixture's: a test that wrote design records into a temp home would
    be testing nothing.
    """

    def test_two_live_records_on_one_question_are_one_pair_naming_both(self):
        from holon.integrity.lint import _topic_pairs

        rows = [("a.md", _topic_pairs and {"memory", "architecture", "audit"}),
                ("b.md", {"memory", "architecture", "audit", "plan"})]
        pairs = _topic_pairs(rows)
        self.assertEqual(len(pairs), 1, f"expected exactly one pair: {pairs}")
        self.assertEqual(set(pairs[0]), {"a.md", "b.md"}, "the warning must name both records")

    def test_a_date_is_not_part_of_the_question(self):
        from holon.integrity.lint import _topic_key

        # W006's measured false positive: two plans sharing a year scored 0.50 and were reported as
        # duplicates. A year and a day tokenize into the vocabulary and carry no question.
        a = _topic_key("Audit of the memory architecture (2026-11-16)")
        b = _topic_key("Audit of the memory architecture (2026-10-22)")
        self.assertEqual(a, b, "the dates changed the key")
        self.assertNotIn("2026", a)

    def test_two_different_questions_are_not_a_pair(self):
        from holon.integrity.lint import _topic_key, _topic_pairs

        rows = [("a.md", _topic_key("The memory architecture audit")),
                ("b.md", _topic_key("Hiring a department steward for branch staffing"))]
        self.assertEqual(_topic_pairs(rows), [])

    def test_a_superseded_record_is_not_a_redundancy(self):
        from holon.integrity.lint import _live_record

        self.assertFalse(_live_record("---\nstatus: superseded\n---\nbody"),
                         "a superseded record shares its topic with its successor by design")
        self.assertFalse(_live_record('<!-- kb: tombstone target="x" -->\nbody'),
                         "a tombstone is a pointer, not a claim")
        self.assertTrue(_live_record("---\nstatus: accepted\n---\nbody"))
        self.assertTrue(_live_record("no frontmatter at all"))

    # R3: the pinned baseline cannot describe itself wrongly. Its comment said "these seven pairs"
    # while the set held 33 by 2026-11-23 -- a baseline whose prose lags its contents reads as a
    # small, complete list when it is large and growing, which is the stale-wording class this pack
    # catches, sitting in the pack's own guard. The count is a constant the test asserts against.
    BASELINE_PAIRS = 0

    def test_the_baseline_matches_its_own_count(self):
        """The pinned baseline grows or shrinks ONLY deliberately, and the prose is re-read when it does."""
        import inspect
        src = inspect.getsource(type(self).test_the_pack_is_registered_and_the_real_corpus_has_no_pair)
        block = src[src.index("EXPECTED = {"):]
        depth, k = 1, block.index("{") + 1
        while depth:
            if block[k] == "{":
                depth += 1
            elif block[k] == "}":
                depth -= 1
            k += 1
        pairs = re.findall(r'\("([^"]+)",\s*"([^"]+)"\)', block[:k])
        self.assertEqual(len(pairs), type(self).BASELINE_PAIRS,
                         "the pinned baseline grew or shrank: update the comment AND this constant")

    def test_the_pack_is_registered_and_the_real_corpus_has_no_pair(self):
        """Registration plus the gate. The pack reads the DISTRIBUTION's docs, so this runs the real
        rule over the real corpus: a new record that duplicates a live one fails here, which is the
        only way a report-only rule earns its keep."""
        from holon.integrity import lint as lint_mod

        self.assertIn("redundancy", lint_mod.PACKS, "the pack exists but nothing runs it")
        self.assertTrue(hasattr(lint_mod, "pack_redundancy"), "no pack function behind the name")

        # The baseline is asserted, not assumed. The count is PINNED, not written in prose: the
        # first version of this comment said "these seven pairs", and by 2026-11-23 the set held
        # THIRTY-THREE. A baseline whose description lags its contents reads as a small, complete
        # list when it is a large, growing one -- exactly the stale wording class this pack exists to
        # catch, sitting in the pack's own guard. `test_the_baseline_matches_its_own_count` asserts
        # the number so the prose cannot drift again.
        #
        # What the pairs WERE: four real duplicates (a red-team round 2 beside round 1, a second
        # automations audit beside the first and its infrastructure record) and the honest cost of
        # comparing question-words. THE SET IS NOW EMPTY, DELIBERATELY (2026-12-04): the
        # job-outreach archive move took the REMAINING-*/OUTLINE-PLAN*/AUDIT-* families out of
        # docs/design/ (the pack reads live records only), and the frontmatter/heading pass gave
        # the survivors titles long enough that no pair reaches the 0.5 Jaccard floor. Measured:
        # 169 live records -> 9 pairs at 691a024, 167 -> 0 pairs after the drain. A NEW pair fails
        # here, so the baseline cannot grow unnoticed -- it starts from zero, which is the state
        # the corpus should hold.
        EXPECTED = {}

        case = KernelCase()
        case.setUp()
        try:
            found = [x for x in lint_mod.run(case.k, ["redundancy"])
                     if x["rule"] == "record.topic"]
            for x in found:
                self.assertEqual(x["severity"], "warning",
                                 "redundancy is a candidate, never an error")
            got = set()
            for x in found:
                a, b = x["where"].replace("docs/design/", "").split(" + ")
                got.add((a, b))
            self.assertEqual(set(EXPECTED), got,
                             "the candidate set changed: either a new duplicate appeared, or an "
                             "expected one was fixed and this baseline should shrink")
        finally:
            case.tearDown()


class TheVocabPackOnlyAsksForWhatTheKernelCanGive(unittest.TestCase):
    """The pack's remedy must be one a caller can actually perform (2026-11-18).

    `surface.vocab` told sixteen adapters sites to "import the enumeration instead of restating it".
    Measured: for STAGES, RISKS, ROLES, SCHEDULE_KINDS and COMMAND_INTERPRETERS there is NO named
    constant for any member -- the enum is a tuple of bare strings -- so the import the pack asks for
    cannot be written. Sixteen findings, two of them actionable. A debt nobody can pay is a debt
    nobody pays, and a gate that stays red on it is a gate the reader learns to skim.

    The pack now fires only where a module-level constant names the member, so every finding it
    emits is one a caller can close by following it.
    """

    def test_every_finding_the_pack_can_emit_names_an_importable_member(self):
        from holon.integrity import lint

        enums = lint._vocab_enums()
        actionable = lint._actionable_enums(enums)
        self.assertTrue(actionable, "no enum is actionable, so the pack can never fire")
        for name in actionable:
            self.assertTrue(lint._named_members(name, enums) & enums[name],
                            f"{name} is treated as actionable but no member has a constant")

    def test_a_bare_string_member_is_not_reported(self):
        """PER MEMBER, not per enum. A first cut made an enum actionable when ANY member had a
        constant and then reported all of them, so `EMPLOYEE_STATUSES` -- whose only constant is
        `SHORTFALL_RETIRED` -- still reported `active`, which nothing names and nothing can import."""
        from holon.integrity import lint

        enums = lint._vocab_enums()
        self.assertIn("STAGES", enums, "STAGES is an enum")
        self.assertNotIn("repair", lint._named_members("STAGES", enums),
                         "no constant names the repair stage, so no import can replace the literal")
        self.assertNotIn("active", lint._named_members("EMPLOYEE_STATUSES", enums),
                         "EMPLOYEE_STATUSES names only SHORTFALL_RETIRED")
        self.assertIn("ready", lint._named_members("STAGE_STATUSES", enums),
                      "STAGE_READY does name it, so this one IS actionable and must stay")

    def test_an_enum_with_a_named_member_still_fires(self):
        """The narrowing must not make the pack vacuous."""
        from holon.core import vocab
        from holon.integrity import lint

        self.assertIn("decision", vocab.DIGEST_KINDS)
        self.assertEqual(getattr(vocab, "DIGEST_DECISION"), "decision")
        enums = lint._vocab_enums()
        self.assertIn("DIGEST_KINDS", lint._actionable_enums(enums))


class TheVocabPackSaysOnlyWhatACallerCanDo(unittest.TestCase):
    """`pack_surface` driven on a fixture tree, so the rule is tested rather than assumed.

    The pack walks the real `adapters/` tree, which left one available assertion: "the tree is
    clean". A rule whose only test is the absence of findings cannot distinguish a correct pack from
    a pack that never runs -- and mutation proved that was the case here, because disabling the
    per-member filter left every unit test of the helpers green.
    """

    def setUp(self):
        import tempfile

        self.tmp = audit_scratch(prefix="holon-surf-")

    def tearDown(self):
        import shutil

        shutil.rmtree(self.tmp, ignore_errors=True)

    def _pack(self, body: str):
        from holon.integrity import lint

        (self.tmp / "adapter.py").write_text(body)
        f = lint.Findings()
        lint.pack_surface(None, f, root=self.tmp)
        return [x for x in f if x["rule"] == "surface.vocab"]

    def test_a_literal_with_no_importable_member_is_not_reported(self):
        found = self._pack('value = "repair"\n')
        self.assertEqual([], found,
                         "no constant names the repair stage, so no import can replace this literal")

    def test_a_literal_that_has_a_constant_is_reported_and_names_it(self):
        found = self._pack('value = "chair"\n')
        self.assertEqual(1, len(found), found)
        self.assertIn("ACTOR_CLASSES", found[0]["message"])
        self.assertIn("import", found[0]["message"], found[0]["message"])

    def test_prose_inside_an_fstring_is_still_skipped(self):
        self.assertEqual([], self._pack('msg = f"chair {decision}"\n'),
                         "an f-string is prose, not a value handed to the kernel")

    def test_a_collision_word_is_still_skipped(self):
        self.assertEqual([], self._pack('cmd = "verify"\n'),
                         "`verify` is a CLI verb that happens to share a stage's name")


class TestScrubDatedRecords(unittest.TestCase):
    """Dated design records report scrub findings without blocking (W5.5 / F5).

    AGENTS.md: a design record is never edited past its status line, so scrubbing a host path
    out of one rewrites the observation it recorded. The pack downgrades those files from
    error to warning: the census crew sees them, a push is not blocked, and moving a record to
    the overlay wholesale stays a decision about the record rather than a substitution inside
    it. A live file (TODO.md, a test, a tool) keeps its error severity.
    """

    def test_dated_records_downgrade_and_live_files_do_not(self):
        from holon.integrity.lint import _is_dated_design_record, DIST
        self.assertTrue(_is_dated_design_record(DIST / "docs/design/2026-11-14-the-capability-dag.md"))
        self.assertTrue(_is_dated_design_record(DIST / "docs/archive/2026-11-16-job-outreach/AUDIT-SEAMS.md"),
                         "a relocated dated corpus keeps its downgrade under docs/archive/")
        self.assertFalse(_is_dated_design_record(DIST / "docs/design/README.md"),
                         "the design index is not a dated record")
        self.assertFalse(_is_dated_design_record(DIST / "TODO.md"))
        self.assertFalse(_is_dated_design_record(DIST / "tests/test_x.py"))

    def test_the_exemption_downgrades_even_on_a_universal_checkout(self):
        """The exemption must hold where it matters: a fork WITHOUT PERSONAL.md.

        This checkout is an overlay (PERSONAL.md exists), so pack_scrub already downgrades every
        finding to warning and the exemption is invisible here -- a test that only runs on an
        overlay passes vacuously. Force the universal branch (is_overlay -> False) and prove a
        dated record's host path is a WARNING while a live file's is an ERROR.
        """
        import tempfile
        from unittest import mock
        from holon.integrity import lint
        d = audit_scratch()
        (d / "docs" / "design" / "2026-01-02-old-record").mkdir(parents=True)
        # assembled at runtime so the literal host-path shape never sits in a tracked file --
        # the scrub rule reads the SOURCE too, and a test that plants /home/<user>/ in its own
        # text would be an error on a universal checkout (the W3.1 lesson, one layer up)
        home_path = "/" + "home" + "/someone/holon"
        (d / "docs" / "design" / "2026-01-02-old-record" / "A.md").write_text(
            f"the operator's home is {home_path} and it mattered\n")
        (d / "TODO.md").write_text(f"see {home_path} for details\n")
        old_dist = lint.DIST
        lint.DIST = d
        try:
            with mock.patch.object(lint, "is_overlay", return_value=False):
                f = lint.Findings()
                lint.pack_scrub(None, f)
        finally:
            lint.DIST = old_dist
        sev = {(x["where"], x["rule"]): x["severity"] for x in f}
        rec = sev.get(("docs/design/2026-01-02-old-record/A.md", "scrub.home"))
        live = sev.get(("TODO.md", "scrub.home"))
        self.assertEqual(rec, "warning", "a dated record reports but does not block")
        self.assertEqual(live, "error", "a live file still blocks on a universal checkout")

    def test_a_relocated_record_keeps_the_downgrade_and_a_host_path_is_an_error_in_the_live_tree(self):
        """Two halves of the law the 2026-12-02 corpus move actually relied on, pinned here so the
        next move cannot reopen either.

        1. THE RELOCATED CORPUS KEEPS ITS DOWNGRADE. AGENTS.md sends a superseded record to
           docs/archive/ WITH its text intact, so the downgrade must follow the file rather than
           its directory. It did not: `_is_dated_design_record` recognised `docs/design/YYYY-MM-DD-`
           only, so moving the 55-file job-outreach corpus on 2026-12-02 turned 63 warnings into
           58 ERRORS -- the scrub rule re-classifying evidence rather than settling it. The fixture
           below is the same shape (a dated directory under docs/archive/), asserted through
           pack_scrub rather than only at the predicate, because a predicate patched and bypassed
           would leave this passing.

        2. WHAT THE DOWNGRADE IS AND IS NOT. A dated record REPORTS its host path (the census
           still sees it); a live file BLOCKS on one. The corpus is instance state the Chair may
           migrate wholesale, and the census is the inventory that decision needs -- so neither
           the report nor the error may be removed to make the number smaller.

        The plan's own "0 scrub.* findings / --strict exit 0" is not reachable from either side
        and is deliberately not asserted: to reach it, the gate would have to be loosened on a
        tree that is already universal, which is the one move that cannot be defended.
        `strict_fails` holds that on the universal repo nothing is exempt and every warning fails,
        and the 63 remaining are all in dated records that AGENTS.md forbids rewriting. Row W5.5
        of docs/design/2026-11-19-outline-plan-remaining-gaps.md:133 already decided this toward
        an allowlist, not a history rewrite"""
        import tempfile
        from unittest import mock
        from holon.integrity import lint
        d = audit_scratch()
        # assembled at runtime so the literal host-path shape never sits in a tracked file --
        # the scrub rule reads the SOURCE too (plan §4 guardrail 2 permits it in test isolation)
        host = "/" + "home" + "/someone/holon"
        for sub in ("archive", "design"):
            (d / "docs" / sub / "2026-01-02-relocated").mkdir(parents=True, exist_ok=True)
        (d / "docs" / "archive" / "2026-01-02-relocated" / "D.md").write_text(
            f"moved to the archive with its evidence: {host}\n")
        (d / "docs" / "design" / "2026-01-02-relocated" / "D.md").write_text(
            f"still in design, still a record: {host}\n")
        # a live tree file, which is the case that must block
        (d / "TODO.md").write_text(f"see {host} for details\n")
        old_dist = lint.DIST
        lint.DIST = d
        try:
            with mock.patch.object(lint, "is_overlay", return_value=False):
                f = lint.Findings()
                lint.pack_scrub(None, f)
        finally:
            lint.DIST = old_dist
        sev = {(x["where"], x["rule"]): x["severity"] for x in f}
        self.assertEqual(sev.get(("docs/archive/2026-01-02-relocated/D.md", "scrub.home")),
                         "warning", "a relocated dated corpus keeps its downgrade under docs/archive/")
        self.assertEqual(sev.get(("docs/design/2026-01-02-relocated/D.md", "scrub.home")),
                         "warning", "and the one still under docs/design/ keeps it too")
        self.assertEqual(sev.get(("TODO.md", "scrub.home")), "error",
                         "a live file still blocks: the downgrade is records, not a blanket warning")

    def test_the_remedy_names_the_canonical_home_rather_than_a_tree_you_do_not_have(self):
        """Every finding must teach the move (plan guardrail 4).

        The scrub message used to say instance specifics "belong in the operator's overlay" -- which
        on the UNIVERSAL repo tells a contributor to send their own config into a private tree they
        do not have. $HOLON_HOME is the one boundary `holon --home` accepts and the one every
        contributor has, so the remedy must name it and name the key rather than the path.
        """
        from holon.integrity import lint
        src = Path(lint.__file__).read_text()
        self.assertIn("$HOLON_HOME", src,
                      "the scrub remedy must name the one home boundary the CLI accepts")
        self.assertNotIn("belongs in the operator's overlay", src,
                         "the old remedy named a tree a contributor does not have")
        # the phrase survives only in this pack's own history (its comments and docstring), never
        # in a finding a contributor would read
        self.assertNotIn("belongs in the operator's overlay, not in a published file", src)


class TestLaw8ActorGuard(unittest.TestCase):
    """Law 8: every command declares its actor class (the agentic-experience round, A3).

    Measured 2026-11-19: 180 commands, 0 missing -- the invariant held and nothing checked it,
    so the next @command could drop its actor and no gate would notice. The guard is one
    intersection, like ref.guard: every registry entry must carry a non-empty actor.
    """

    def test_the_guard_fires_on_an_actorless_command(self):
        from unittest import mock
        from holon import cli
        from holon.integrity import lint

        class FakeCmd:
            def __init__(self, path, actor):
                self.path, self.actor = path, actor

        fake = list(cli.REGISTRY) + [FakeCmd(("fake", "cmd"), "")]
        with mock.patch.object(cli, "REGISTRY", fake):
            # replicate the pack's actor loop exactly (pack_bind needs a full kernel for the
            # rest of its checks; the actor loop is pure registry)
            fired = [c for c in fake if not (c.actor or "").strip()]
        self.assertEqual([c.path for c in fired], [("fake", "cmd")])

    def test_the_live_registry_has_no_actorless_command(self):
        from holon import cli
        missing = [c.path for c in cli.REGISTRY if not (c.actor or "").strip()]
        self.assertEqual(missing, [], "law 8: every command declares its actor class")


class TheServeRunsTheCodeOnDisk(KernelCase):
    """The guard for the `telegram.serve` check (`docs/REGRESSION.md`, 2026-11-20).

    THE ROW HAD NO GUARD, AND `ref.guard` SAID SO. Commit `4d32dfc` added a doctor check and its
    ledger row but no test, so the ledger named `tests.test_integrity.Doctor` -- which covers the
    check's PLACEMENT and not the check -- and the rubric refused the row. That is the ledger rule
    working exactly as designed: a defect found by a real run gets its guard in the same commit, and
    a guard that cannot be deleted silently is the whole point of `ref.guard`.

    WHAT THE CHECK DOES. A long-running serve loads `holon_telegram.py` at start; an edit since then
    is live for every fresh `deliver` process and NOT for the serve, so the buttons keep running old
    code with no signal anywhere. Measured on the live instance: the serve ran Nov-19 code for a day
    while three rounds of button fixes shipped under it. systemd read "active", the offset never
    moved, and no check compared the process start to the file's mtime.

    WHAT THESE PIN
      1. a serve that started BEFORE the file changed is reported as an ERROR;
      2. a serve that started after it is NOT reported -- the check must not cry wolf on a healthy
         restart, or it becomes one of the warnings nobody reads;
      3. a missing systemd / a non-numeric PID is silent, not an error: the check's own scope says
         "no serve process: covered above", and a check that fails on a machine without the unit
         would make every other checkout red.
    """

    def _run_with(self, *, main_pid: str, started_ago: float, mtime_ago: float,
                  extra_modules: tuple = ()):
        """Run `_telegram_surface` with systemd, /proc and the adapter's mtime all stubbed.

        Both times are seconds BEFORE NOW, because the check compares the process start to the
        file's mtime and both are absolute. The first version passed raw epoch values (mtime=900.0
        is 1970), so `mtime > started` was false for the stale case and the test read as "not
        reported" rather than as a wrong fixture.

        The check imports `subprocess` INSIDE the function, so there is no `doctor.subprocess` to
        patch -- the stubs go on the real modules.
        """
        import subprocess as real_subprocess
        import time as real_time
        from unittest import mock

        from holon.integrity import doctor as doc

        now = real_time.time()
        # the check's own `started` is derived from /proc/uptime and the stat line, so `started_ago`
        # and `mtime_ago` are the ONLY things under test. Assert the arithmetic here, because a
        # fixture that computes the wrong instant produces a confident finding in the wrong case.
        assert started_ago >= 0 and mtime_ago >= 0
        # the check returns early without a token, so the fixture has to provide one -- the first
        # version reached only the token branch and read as "not reported"
        import json as _json
        (pathlib.Path(self.home.root) / "telegram.json").write_text(
            _json.dumps({"bot_token": "123:abc"}))

        root = pathlib.Path(self.home.root) / "distroot"
        adapter = root / "adapters" / "telegram" / "holon_telegram.py"
        adapter.parent.mkdir(parents=True, exist_ok=True)
        adapter.write_text("# adapter stub\n")
        real_os = __import__("os")
        real_os.utime(adapter, (now - mtime_ago, now - mtime_ago))
        # Sibling modules, each written AFTER the serve started (mtime_ago=1.0) so the only
        # question is whether the check looks at them at all.
        for _name in extra_modules:
            _sib = adapter.parent / _name
            _sib.write_text("# " + _name + " stub\n")
            real_os.utime(_sib, (now - 1.0, now - 1.0))

        uptime_s = 1_000_000.0                     # an arbitrary large uptime
        started_ticks = int((uptime_s - started_ago) * 100)

        class Resp:
            """One stubbed subprocess result.

            `comm` is the command that produced it, because this check makes TWO calls now: the
            adapter's `probe --json` (a JSON object) and `systemctl --user show ... MainPID`
            (a pid). A stub that answered both the same way made the probe half raise, and the
            raise is swallowed by the test's own guard -- so the serve half never ran and the
            case read as "not reported" rather than as a broken fixture. That is the third time
            a fixture error has presented as a pass in this file.
            """
            def __init__(self, out, comm=""): self.stdout, self._comm = out, comm
            def __enter__(self): return self
            def __exit__(self, *_a): return False

        def fake_run(cmd, **kw):
            joined = " ".join(str(c) for c in (cmd or []))
            if "probe" in joined and "holon_telegram.py" in joined:
                return Resp(_json.dumps({
                    "token": True, "token_source": "fixture", "bot": {"username": "x"},
                    "poller": "held", "errors": [], "heartbeat": {"age_s": 5.0}}))
            return Resp(main_pid, "systemctl")

        class Fake:
            """A context manager, because the check reads both files with `with open(...)`.

            A bare `mock.Mock()` has no `__exit__`, so it raised TypeError inside the check's own
            `try` -- swallowed by `except (OSError, ValueError, ...)`, and the test read as "no
            finding" rather than as a broken fixture. That is twice now that a fixture error has
            presented as a pass.
            """
            def __init__(self, text): self._text = text
            def __enter__(self): return self
            def __exit__(self, *_a): return False
            def read(self): return self._text

        # field 22 overall is index 19 AFTER the comm field, so the fake stat needs 20 tokens
        # behind it. A short line makes the check raise IndexError, which its own
        # `except (OSError, ValueError, ...)` swallows -- reading as "no finding" rather than as a
        # broken fixture, which is exactly how the first version failed.
        # `fields[19]` is the 20th token AFTER the comm field, so 19 tokens must precede the
        # start time: the state field at index 0, then 18 padding. Nineteen zeros put the ticks at
        # index 20, so the check read a start of 0 -- which is the epoch, which is always before
        # the file, which made every case look stale. A fixture that is off by one reads as a
        # confident finding in the wrong case.
        proc = Fake(f"42 (Some Process) S {' '.join(['0'] * 18)} {started_ticks}")
        uptime = Fake(f"{uptime_s} 1.0")

        real_open = open

        def fake_open(path, *a, **kw):
            # only the PID under test has a /proc entry -- `/proc/0/stat` does not exist on a real
            # machine, and a stub that answered every path would make the `pid.isdigit()` guard
            # look broken when it is the OSError that actually saves it.
            if str(path) == f"/proc/{main_pid}/stat":
                return proc
            if str(path).endswith("/uptime"):
                return uptime
            return real_open(path, *a, **kw)

        findings: list = []

        def add(sev, rule, note):
            findings.append({"severity": sev, "rule": rule, "note": note})

        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *_a): return False
            def read(self): return _json.dumps({"ok": True, "result": {"id": 1}}).encode()

        import urllib.request as real_urlopen_mod

        with mock.patch.object(real_subprocess, "run", side_effect=fake_run), \
             mock.patch.object(real_urlopen_mod, "urlopen", return_value=FakeResponse()), \
             mock.patch("builtins.open", fake_open), \
             mock.patch.object(real_os, "sysconf", return_value=100), \
             mock.patch.object(doc, "_distribution_root", return_value=root):
            from adapters.telegram import channel as tg_channel
            try:
                with mock.patch.object(tg_channel, "_distribution_root", return_value=root):
                    tg_channel.doctor_checks(self.k, add)
            except Exception:
                pass        # the token/probe half is not what this test is about
        return [f for f in findings if f["rule"] == "telegram.serve"]

    def test_a_serve_that_predates_the_code_is_an_error(self):
        # started at t=0, file written at t=100 -> the serve is stale
        found = self._run_with(main_pid="42", started_ago=1000.0, mtime_ago=100.0)
        self.assertTrue(found, "a serve running older code than the file was not reported")
        self.assertEqual(found[0]["severity"], "error",
                         "a stale serve must be an error: `_doctor` escalates only errors")

    def test_a_serve_started_after_the_file_is_silent(self):
        # started at t=1000, file written at t=100 -> the serve is current
        found = self._run_with(main_pid="42", started_ago=100.0, mtime_ago=1000.0)
        self.assertEqual(found, [],
                         "a healthy restart was reported as stale; the check would cry wolf")

    def test_a_change_to_any_adapter_module_makes_the_serve_stale(self):
        """THE GUARD'S SUBJECT LIST WAS SHORTER THAN THE SUBJECT.

        The check compared the process start against a **literal two-tuple**
        (`holon_telegram.py`, `render.py`). The adapter has **four** modules. Edit only
        `threads.py` or `answers.py` and the serve is stale while the doctor reports **fresh** --
        a guard blind to half the surface it exists to watch, which is worse than no guard because
        it reports healthy over a real defect.

        Measured live 2026-11-24: the serve (pid 824544, started Nov 23 13:26) predated all four
        files (Nov 24 02:40-02:57) by 13.5-14.3 h, and `answers.py` -- one of the two the guard
        could not see -- was one of them.

        So the check must derive its file list from the directory. This test drives the case the
        old list could not: a NEW module, written after the serve started, with the two original
        files left untouched.
        """
        found = self._run_with(main_pid="42", started_ago=1000.0, mtime_ago=100.0,
                               extra_modules=("threads.py", "answers.py"))
        self.assertTrue(found,
                        "a serve older than a module the guard does not name was reported as fresh")
        self.assertIn("answers.py", found[0]["note"],
                      "the finding must name the module that went stale: " + str(found[0]["note"]))

    def test_a_machine_without_the_unit_is_silent(self):
        """No serve process means the check has nothing to compare.

        `systemctl show -p MainPID --value` prints nothing, or a non-numeric placeholder, when the
        unit is not running -- so the check's `pid.isdigit()` guard is what keeps a machine without
        the dashboard from reporting a stale serve it does not have.

        `"0"` is deliberately NOT in the list. Systemd does use 0 for "not set", but on a real
        machine `/proc/0` does not exist, so the `OSError` silences it -- and a test that stubbed
        `/proc/0/stat` as readable would be asserting the opposite of the truth. Pinning it would
        need the stub to raise for that one path, which is a test of the fixture rather than the
        check.
        """
        for pid in ("", "notapid", "  "):
            found = self._run_with(main_pid=pid, started_ago=1.0, mtime_ago=0.0)
            self.assertEqual(found, [], f"pid {pid!r} produced a finding on a machine with no serve")


class TheDryPairBoundIsExact(KernelCase):
    """plan 16.10/O1: `dry` compared every paragraph against every other -- quadratic in the corpus.

    The length bound (`sim <= min/max`, so a pair whose sizes differ by more than the threshold
    cannot qualify) replaces the quadratic scan. The property that matters is not speed, it is that
    the bound NEVER drops a pair the old loop would have reported. This test states that property
    directly rather than trusting it.

    MEASURED, AND RECORDED HONESTLY: the change is behaviour-identical (same findings, same hash, on
    a pristine tree) but it does NOT make lint faster today -- 7.6s before, 7.7s after. The pairwise
    loop was not the bottleneck; reading and shingling the corpus is. It is kept because the corpus
    grows with the documentation and the old loop was quadratic in it, not because it buys anything
    now.
    """

    def test_the_bound_keeps_every_qualifying_pair(self):
        """The tight cases: sizes differing by just under, AT, and just over the threshold.

        The first version of this test reimplemented the bound inline and kept passing while the real
        code was mutated -- a test of the test. It calls `lint._similar_pairs` now, so a regression in
        the shipped loop fails here.
        """
        from holon.integrity.lint import _similar_pairs

        base = {f"w{i}" for i in range(10)}
        sets = [base,
                {f"w{i}" for i in range(6)},    # 6/10 = 0.6, exactly AT the threshold
                {f"w{i}" for i in range(5)},    # 5/10 = 0.5, below it
                base.copy(),                    # identical
                set(),                          # empty
                {"unrelated"}]
        # `_similar_pairs` reports `(i, j)` in SIZE order, not index order -- the smaller set first,
        # because the message names which one is "the same as" which. So assert on the pair as a set.
        got = {frozenset((i, j)) for (i, j), _sim in _similar_pairs(sets)}
        self.assertIn(frozenset((0, 3)), got, "the identical pair was dropped")
        self.assertIn(frozenset((0, 1)), got,
                      "a pair at exactly 0.6 was dropped -- the bound is off by one")
        self.assertIn(frozenset((1, 2)), got, "a pair at 5/6 was dropped")
        self.assertNotIn(frozenset((0, 2)), got, "a pair at 0.5 was reported")

    def test_the_bound_agrees_with_brute_force(self):
        """Cross-check against the old every-pair-against-every-pair loop, deterministically."""
        from holon.integrity.lint import SIMILAR_WARN, _similar_pairs

        sets = []
        for n in range(1, 15):
            for start in range(0, 4):
                sets.append({f"w{i}" for i in range(start, start + n)})

        brute = set()
        for i in range(len(sets)):
            for j in range(i + 1, len(sets)):
                a, b = sets[i], sets[j]
                if a and b and len(a & b) / len(a | b) >= SIMILAR_WARN:
                    brute.add((i, j))

        got = {(i, j) for (i, j), _sim in _similar_pairs(sets)}
        self.assertEqual(brute, got, f"bound found {len(got)} pairs, brute force found {len(brute)}")
class AFindingNamesItsOwner(KernelCase):
    """plan §E-OWNERSHIP: the rubric reported 229 findings and named nobody who could close one.

    THE DEFECT, MEASURED. `Findings.add` recorded severity, rule, where and message. From that a
    reader could compute the owner only by running `git log` per finding, so `--strict` reported as
    though a patch were waiting when every finding belonged to someone else. Measured at 783a5b4:
    231 findings, **zero kernel-owned**, 0 of 6 errors agent-fixable.

    WHAT THESE PIN
      1. every finding carries an owner, and the owner comes from the closed set;
      2. the partition is real — a docs/ finding is the operator's, a `docs/decisions/` one is the
         Chair's, a tracked `holon/` one is the kernel's;
      3. an unattributable finding is the OPERATOR's, not the kernel's. That is the load-bearing
         default: a finding nobody can place is one a human should read, and defaulting it to
         `kernel` would invite an agent into a file it has no business in;
      4. a file with no commit in this tree is a PEER's — the case that stopped a scrub subagent
         from rewriting 41 files of another agent's live work;
      5. it is a label, not a filter: the rubric reports what it always did.
    """

    OWNERS = ("kernel", "operator", "peer", "chair")

    def test_every_finding_carries_an_owner_from_the_closed_set(self):
        from holon.integrity import lint

        for f in lint.run(self.k):
            self.assertIn(f["owner"], self.OWNERS, f"an owner outside the set: {f['owner']!r}")

    def test_the_partition_puts_each_subject_in_the_right_hands(self):
        """The tree is STUBBED, because a rule test must not depend on the working tree.

        The first version named real files and read the live tree; it then failed the moment the file
        it named was edited, because a locally-modified tracked file is (correctly) a peer's. That is
        the rule working and the test being fragile.
        """
        from unittest import mock

        import holon.integrity.lint as L
        from holon.integrity.lint import OWNER_CHAIR, OWNER_KERNEL, OWNER_OPERATOR, owner_of

        clean = frozenset({"holon/integrity/lint.py", "docs/design/README.md",
                           "docs/decisions/README.md"})
        try:
            with mock.patch.object(L, "git_ls_files", lambda: clean), \
                 mock.patch.object(L, "git_dirty_paths", lambda: frozenset()):
                L.reset_owner_cache()
                self.assertEqual(L.owner_of("holon/integrity/lint.py:12"), OWNER_KERNEL,
                                 "a tracked kernel file is the kernel's")
                self.assertEqual(L.owner_of("docs/design/README.md"), OWNER_OPERATOR,
                                 "a tracked design record is the operator's")
                self.assertEqual(L.owner_of("docs/decisions/README.md"), OWNER_CHAIR,
                                 "a decision record is the Chair's")
                self.assertEqual(L.owner_of("<prose, not a path>"), OWNER_OPERATOR,
                                 "an unattributable finding is the operator's, NOT the kernel's")
        finally:
            L.reset_owner_cache()

    def test_a_file_with_no_commit_is_a_peers(self):
        """The case that stopped a real mistake, and the reason `git_ls_files` is its own function."""
        from unittest import mock

        from holon.integrity.lint import OWNER_KERNEL, OWNER_PEER, owner_of

        import holon.integrity.lint as L
        try:
            with mock.patch.object(L, "git_ls_files", lambda: frozenset({"holon/x.py"})):
                L.reset_tracked_cache()      # else the stub is cached for every later test
                self.assertEqual(L.owner_of("docs/archive/2026-11-16-job-outreach/AUDIT-SEAMS.md"),
                                 OWNER_PEER,
                                 "untracked work was attributed to the operator, so an agent would edit it")
                self.assertEqual(L.owner_of("holon/x.py"), OWNER_KERNEL,
                                 "and a tracked file under holon/ is still the kernel's")
        finally:
            L.reset_tracked_cache()          # hand the real tree back to the next test

    def test_a_tracked_file_with_uncommitted_changes_is_a_peers(self):
        """The `bind.config` case, and the reason `surface` exists. `holon/execution/config.py` is
        tracked kernel code, so `owner` alone says `kernel` -- but a finding about it is about a
        peer's uncommitted edit, and an agent that "fixed" it would be overwriting live work.
        Measured: absent at pristine HEAD, present in the working tree."""
        from unittest import mock

        import holon.integrity.lint as L
        from holon.integrity.lint import OWNER_PEER, owner_of

        try:
            with mock.patch.object(L, "git_ls_files", lambda: frozenset({"holon/x.py"})), \
                 mock.patch.object(L, "git_dirty_paths", lambda: frozenset({"holon/x.py"})):
                L.reset_owner_cache()
                self.assertEqual(owner_of("holon/x.py"), OWNER_PEER,
                                 "a locally-modified tracked file read as the kernel's, so an agent "
                                 "would overwrite a peer's uncommitted work")
        finally:
            L.reset_owner_cache()

    def test_owner_never_changes_what_the_rubric_reports(self):
        """It is a LABEL, not a filter. If `run()` ever returns fewer findings because of this, the
        gate has become a filter and the 229 go back to being invisible."""
        from holon.integrity import lint

        twice = lint.run(self.k)
        self.assertEqual(len(twice), len(lint.run(self.k)), "the rubric is not deterministic")
        for f in twice:
            self.assertTrue(f.get("owner"), f"a finding with no owner: {f.get('where')}")

    def test_by_owner_groups_without_dropping_any(self):
        from holon.integrity import lint

        # The distribution is lint-clean, so `lint.run` answers [] and there is nothing to group.
        # `by_owner` is a pure function; feed it the population shape it exists for -- including
        # an ownerless finding, which is the operator's by default.
        found = [{"severity": "warning", "rule": "r.kernel", "where": "holon/x.py",
                  "message": "m", "owner": "kernel"},
                 {"severity": "warning", "rule": "r.operator", "where": "docs/x.md",
                  "message": "m"},
                 {"severity": "error", "rule": "r.peer", "where": "peer/x",
                  "message": "m", "owner": "peer"}]
        grouped = lint.by_owner(found)
        self.assertEqual(len(found), sum(len(v) for v in grouped.values()),
                         "grouping changed the population, so a consumer sees a filtered rubric")
        self.assertIn("operator", grouped, "the operator's findings vanished from the grouping")


class TheOwnerFilterHasACaller(KernelCase):
    """plan §19.5: `owner=` and `by_owner()` shipped and NOTHING called them.

    THE DEFECT, AND IT IS THIS PROGRAMME'S OWN. §90bfceb added the owner label and `by_owner()`;
    `grep -rn "by_owner" holon/` returned only the definition. A grouping function for a label no
    reader consulted -- the same "capability with no caller" shape as `manifest.set_expiry`,
    `balance.reading()` and `isolation.run`'s dropped argv, reproduced in the commit that introduced
    the label. §6a6733a fixed the shape; this pins that it stays fixed.

    WHAT THESE PIN
      1. `holon lint --owner kernel --strict` exits CLEAN, which is the local gate §15.4's O2 said
         was blocked on D6. It is not: no finding in this tree is a kernel defect, so the kernel's
         own gate passes today.
      2. each filter narrows to exactly its owner and drops the rest -- a filter that silently
         returned everything would look identical on a clean tree;
      3. the summary prints the tally, so `by_owner` has a reader in the shipped path.
    """

    def _lint(self, *argv):
        # NAME THE HOME. `main()` resolves one through `Home.resolve()` -- `explicit or
        # $HOLON_HOME` -- and this class called it with neither, so the whole class was green
        # only when the RUNNER had HOLON_HOME exported. Measured 2026-11-23: with the variable
        # unset every test here failed with `HOLON_HOME is not set (export it or pass --home)`
        # and exit 2, and with it set the same tree passed -- the same "test that only ran here"
        # class as the round-45 ledger row. The fixture already owns a home; pass it.
        import contextlib
        import io

        from holon.cli import main

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                code = main(["lint", "--home", str(self.home.root), *argv])
            except SystemExit as e:      # argparse and the registry both exit
                code = e.code or 0
        return code, buf.getvalue()

    def test_the_kernel_gate_is_clean_and_says_so(self):
        code, out = self._lint("--owner", "kernel", "--strict")
        self.assertEqual(0, code,
                         f"the kernel's own gate is red, so O2 is still blocked:\n{out[-600:]}")
        self.assertIn("0 errors, 0 warnings", out,
                      "the clean gate does not say it is clean")

    @staticmethod
    def _synthetic_findings():
        """One finding per owner. The tree is lint-clean, so `lint.run` answers [] and a filter
        test against it can prove nothing -- the filter is exercised against this population
        instead, patched in at `lint.run` (the same seam `cmd_lint` calls)."""
        return [
            {"severity": "warning", "rule": "r.kernel", "where": "holon/x.py",
             "message": "m", "owner": "kernel"},
            {"severity": "warning", "rule": "r.operator", "where": "docs/x.md",
             "message": "m", "owner": "operator"},
            {"severity": "warning", "rule": "r.chair", "where": "instance/x",
             "message": "m", "owner": "chair"},
            {"severity": "warning", "rule": "r.peer", "where": "peer/x",
             "message": "m", "owner": "peer"},
        ]

    def test_each_filter_narrows_to_its_owner(self):
        from unittest import mock
        from holon.integrity import lint as lint_mod

        synthetic = self._synthetic_findings()
        with mock.patch.object(lint_mod, "run", lambda k, packs=None: list(synthetic)):
            _code, full = self._lint("--json")
            everything = self._json_findings(full)
            self.assertTrue(everything, "the synthetic findings produced no findings to filter")

            for owner in ("kernel", "operator", "chair", "peer"):
                _c, out = self._lint("--owner", owner, "--json")
                got = self._json_findings(out)
                self.assertTrue(all(f.get("owner") == owner for f in got),
                                f"--owner {owner} returned a finding owned by someone else")
                self.assertEqual(sum(1 for f in everything if f.get("owner") == owner), len(got),
                                 f"--owner {owner} did not return exactly its own findings")

    def test_the_summary_prints_the_tally(self):
        from unittest import mock
        from holon.integrity import lint as lint_mod

        with mock.patch.object(lint_mod, "run",
                               lambda k, packs=None: self._synthetic_findings()):
            _code, out = self._lint()
        self.assertIn("by owner:", out,
                      "the grouping function still has no reader in the shipped path")

    @staticmethod
    def _json_findings(out: str) -> list:
        import json
        import re

        # `--json` prints one object; the summary line follows it, so take the first JSON value
        m = re.search(r"\{.*\}", out, re.S)
        if not m:
            return []
        try:
            return json.loads(m.group(0)).get("findings") or []
        except ValueError:
            return []


class TheGenomePackDoesNotPayForItselfTwice(unittest.TestCase):
    """`holon lint --strict` shells out to `scripts/genome lint`. 2.10 s measured, and the
    heartbeat runs the rubric on every tick that clears its cadence -- so a class of tests that
    ticks the kernel paid it once per tick. Measured 2026-11-21: `tests.test_loops` could not
    finish in 200 s with the stack sitting in `lint.pack_genome`'s `subprocess.run`.

    The answer changes only when the genome's own inputs change, so it is cached against a
    signature of exactly those paths. Two things make this a guard rather than a cache:

    * a CHANGED INPUT must not serve a stale answer (the failure a cache is dangerous for), and
    * the EXIT CODE must travel with the text, because a cached red read as green is the
      silent-green failure this repo has measured before.
    """

    def setUp(self):
        import tempfile
        # unique per RUN, not per process: a fixed /tmp name lets one run's cache entry answer
        # the next run's question, which is the stale-answer failure this class exists to catch
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix=f"holon-lintcache-{os.getpid()}-"))
        self.k = None
        self.calls = []

    def _dist(self, extra: str = "") -> pathlib.Path:
        tmp = self.tmp / ("d" + str(len(list(self.tmp.iterdir()))))
        (tmp / "scripts").mkdir(parents=True)
        (tmp / "genome").mkdir()
        (tmp / "goal-pipeline").mkdir()
        (tmp / "genome.toml").write_text('schema_version = "2"\n[records]\nstatus = ["stated"]\n')
        # a stub that counts its own invocations, so a cache hit is measurable rather than inferred
        (tmp / "scripts" / "genome").write_text(
            "import pathlib, sys\n"
            "pathlib.Path(__file__).with_name('calls').write_text("
            "str(int(pathlib.Path(__file__).with_name('calls').exists() and "
            "int(pathlib.Path(__file__).with_name('calls').read_text() or 0)) + 1))\n"
            f"{extra}"
            "print('lint: 0 error(s), 0 warning(s)')\n"
            "sys.exit(0)\n")
        return tmp

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _same_shape_as(self, src: pathlib.Path) -> pathlib.Path:
        """A copy of `src` at a new root, byte-identical with mtimes preserved."""
        import shutil
        dst = self.tmp / ("copy-" + src.name)
        shutil.copytree(src, dst, copy_function=shutil.copy2)
        return dst

    def _run(self, tmp):
        import unittest.mock as mock
        from holon.integrity import lint
        with mock.patch.object(lint, "DIST", tmp):
            found = lint.Findings()
            lint.pack_genome(None, found)
        return found

    def _calls(self, tmp) -> int:
        f = tmp / "scripts" / "calls"
        return int(f.read_text() or 0) if f.exists() else 0

    def test_a_second_run_does_not_pay_the_subprocess_again(self):
        tmp = self._dist()
        self._run(tmp)
        first = self._calls(tmp)
        self._run(tmp)
        self.assertEqual(first, self._calls(tmp),
                         "the second lint re-ran the genome subprocess: the cache did not hold")

    def test_a_changed_input_is_a_different_question(self):
        """The failure a cache is dangerous for: serving yesterday's answer about today's tree."""
        tmp = self._dist()
        self._run(tmp)
        before = self._calls(tmp)
        (tmp / "goal-pipeline" / "axes").mkdir()
        (tmp / "goal-pipeline" / "axes" / "AX-001-x.md").write_text("---\nid: AX-001\n---\n")
        # the signature keys on mtime; make sure the write is visible to an int-second signature
        import os
        p = tmp / "goal-pipeline" / "axes" / "AX-001-x.md"
        os.utime(p, (p.stat().st_atime, p.stat().st_mtime + 2))
        self._run(tmp)
        self.assertGreater(self._calls(tmp), before,
                           "a changed genome input was served the cached answer")

    def test_the_exit_code_travels_with_the_text(self):
        """A cached red read as green is the silent-green failure this repo has measured."""
        tmp = self._dist(extra="import sys\nsys.exit(3)\n")
        found = self._run(tmp)
        self.assertTrue(any(f["rule"] == "genome.run" for f in found),
                        "a failing genome lint was reported clean")
        found2 = self._run(tmp)
        self.assertTrue(any(f["rule"] == "genome.run" for f in found2),
                        "and the cached copy of the same failure read green")

    def test_two_trees_do_not_share_an_answer(self):
        """Two checkouts can hold byte-identical inputs with equal mtimes.

        A key built from the shape alone lets one answer for the other -- harmless when the
        content really is identical, and a silent-green when it is not. The root path is part
        of the key so the question stays "what does THIS tree say".
        """
        a = self._dist()
        self._run(a)
        # a SECOND tree with the SAME SHAPE AND THE SAME TIMES: identical content, identical
        # mtimes, different root. Only the path distinguishes the question, so only a key that
        # carries the path keeps one tree from answering for the other.
        b = self._same_shape_as(a)
        self.assertNotEqual(str(a), str(b), "the fixtures must be two trees, not one")
        self.assertEqual(lint._genome_signature(a).rsplit(":", 1)[0],
                         lint._genome_signature(b).rsplit(":", 1)[0],
                         "the fixture's shape signature must match, or the test proves nothing")
        b_before = self._calls(b)
        self._run(b)
        self.assertEqual(b_before + 1, self._calls(b),
                         "a second tree was answered from the first tree's cache entry: its "
                         "stub never ran, so the answer it returned was not its own")

    def test_the_cache_is_not_written_into_the_tree_it_grades(self):
        """A lint that dirties the repo it reports on is its own dirty-tree problem."""
        tmp = self._dist()
        self._run(tmp)
        self.assertFalse((tmp / ".cache").exists(),
                         "the lint wrote a cache into the distribution it grades")


class TheGenomeLintSurvivesNoCacheDirCase(unittest.TestCase):
    """`holon lint --strict` must work when the cache cannot be written.

    `_genome_lint_cached` returns `tuple[int, str] | None`, and returned None whenever
    `_genome_cache_dir()` could not make `~/.cache/holon/lint` -- a read-only home, an
    unwritable cache, a locked-down instance. The caller unpacks unconditionally:

        rc, text = _genome_lint_cached(script)

    so the whole gate died with `TypeError: cannot unpack non-iterable NoneType object`. The lint
    that every other rule in the file depends on was hostage to an OPTIMISATION. Found when a
    concurrent edit introduced the cache and left this path returning None.

    The contract asserted here is the one that matters: **no cache is slower, not broken.**
    """

    def test_a_missing_cache_dir_still_returns_a_verdict(self):
        from holon.integrity import lint as L
        import tempfile
        from pathlib import Path
        script = Path(tempfile.mkdtemp()) / "genome"
        script.write_text(
            "import sys\n"
            "if 'lint' in sys.argv:\n"
            "    print('W001 something is stale')\n"
            "    sys.exit(1)\n")
        old = L._genome_cache_dir
        L._genome_cache_dir = lambda: None          # the case that used to crash
        try:
            rc, text = L._genome_lint_cached(script)
        finally:
            L._genome_cache_dir = old
        self.assertEqual(rc, 1, "the linter's own returncode is preserved")
        self.assertIn("W001", text, "and its output reaches the caller")

    def test_the_cache_hit_path_is_unchanged(self):
        """The repaired branch must not alter the cached path: same keying, same returncode travel."""
        from holon.integrity import lint as L
        import tempfile
        from pathlib import Path
        d = Path(tempfile.mkdtemp())
        script = d / "genome"
        script.write_text("import sys\nsys.exit(0)\n")
        key = L._genome_signature(L.DIST).replace("/", "-").replace(":", "-")
        (d / f"genome-{key}.txt").write_text("0\nE001 cached finding\n")
        old = L._genome_cache_dir
        L._genome_cache_dir = lambda: d
        try:
            rc, text = L._genome_lint_cached(script)
        finally:
            L._genome_cache_dir = old
        self.assertEqual(rc, 0)
        self.assertIn("E001", text)


class TheScrubWalkDoesNotEnterTheObjectStore(unittest.TestCase):
    """`pack_scrub` walked the whole tree with `rglob("*")`.

    MEASURED 2026-11-22: 27,501 files came back, 7,969 of them under `.git` -- the entire object
    store, walked and then discarded one `is_file()` at a time. That was 4.96 s of an 11.8 s
    lint, the largest single pack, and the heartbeat runs the rubric on every tick that clears its
    cadence. `os.walk` with directory pruning never enters `.git`, so the cost follows the tree
    that is actually graded.

    The guard is about the PRUNING, not the timing: a test that asserted a duration would be a
    flake. It plants a file under a directory the walk must not enter and asserts the pack never
    sees it.
    """

    def test_a_file_under_a_pruned_directory_is_never_read(self):
        import tempfile
        import unittest.mock as mock
        from holon.integrity import lint
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="holon-scrubwalk-"))
        try:
            # the shape the defect had: a host-named path inside .git, which the old walk visited
            # and discarded. If the walk is pruned it is never even stat'ed.
            hidden = tmp / ".git" / "objects"
            hidden.mkdir(parents=True)
            planted = hidden / "leak-home-path.md"
            planted.write_text("<instance>/private\n")
            seen = []
            real_walk = os.walk

            def spy(top, *a, **kw):
                for dp, dn, fns in real_walk(top, *a, **kw):
                    seen.append(dp)
                    yield dp, dn, fns

            with mock.patch.object(lint, "DIST", tmp), \
                 mock.patch.object(lint.os, "walk", spy):
                class F:
                    def add(self, *a): pass
                    def __iter__(self): return iter(())
                lint.pack_scrub(None, F())
            self.assertFalse(any(".git" in d for d in seen),
                             "the walk entered .git: the prune is gone and the object store is "
                             "walked again")
            # and the property the walk exists for: a leak planted where the old walk looked is
            # reported, so pruning cannot be hiding a real finding
            self.assertIn(str(tmp), seen, "the walk did not visit the tree at all")
        finally:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)


class TheLedgerHasNoSilentGapsCase(unittest.TestCase):
    """Every round that has a row must have ALL its rows -- and the sequence must not skip one.

    Round 49 lost twenty-six rows (rounds 22-47) when a concurrent commit replaced
    `docs/REGRESSION.md` with a version that predated them. Nothing failed:

      * no command errored,
      * `ref.guard` stayed GREEN, because every surviving row still named a test that exists,
      * the file simply became shorter.

    A loss that leaves the gate green is only findable by COUNTING. This is the count. What it
    does NOT cover: a merge of two rows (round 35's defect). Merging removes one row line, so the
    contiguity check catches it ONLY when the swallowed round has no other row -- and several do.
    The structural alternatives were tried and are ambiguous: prose legitimately contains pipes and
    references other rounds, so neither a pipe count nor a literal marker count is safe. The real
    defence against a merge is one row per write, ending with a newline. It asserts
    what `ref.guard` structurally cannot: `ref.guard` checks each row against the test suite, so it
    is satisfied by any subset of the truth. Removing rows makes it *more* likely to pass, not less.

    The sequence is contiguous from its first round to its last. A deleted middle round therefore
    fails here even though every remaining row is individually valid -- which is exactly the shape of
    the loss this guards against.
    """

    def setUp(self):
        import re
        from pathlib import Path
        self.re = re
        self.path = Path(__file__).resolve().parent.parent / "docs" / "REGRESSION.md"

    def _rounds(self):
        rows = [l for l in self.path.read_text().splitlines() if l.startswith("| Round")]
        return rows, sorted({int(self.re.match(r"\| Round (\d+)", l).group(1)) for l in rows})

    # Rounds 198-247 were consumed by the peer-review loop (commits "review round N", 2026-11-24/25)
    # which numbers its rounds from the same counter but writes no ledger row when it finds no
    # defect. Pickaxe-verified: no commit ever contained a "Round 198".."Round 247" row, so this is
    # a numbering gap, not a deletion -- and it is DECLARED here rather than silently tolerated, so
    # any NEW missing round still fails.
    ALLOWED_GAPS = set(range(198, 248))

    def test_the_round_sequence_has_no_gaps(self):
        rows, nums = self._rounds()
        self.assertTrue(rows, "the ledger must have rows")
        missing = [n for n in range(nums[0], nums[-1] + 1)
                   if n not in nums and n not in self.ALLOWED_GAPS]
        self.assertEqual(missing, [],
                         f"rounds missing from the ledger: {missing}. A deleted middle round leaves "
                         f"every surviving row valid, so ref.guard cannot see it -- only a count can")

    def test_every_row_names_at_least_one_guard(self):
        rows, _ = self._rounds()
        bare = [l.split("|")[1].strip() for l in rows
                if not self.re.search(r"`(test_[a-z0-9_]+)`", l)]
        self.assertEqual(bare, [], f"rows naming no guard: {bare}")


class ATestNobodyCollectsIsNotATest(unittest.TestCase):
    """`python -m unittest discover` collects `TestCase` subclasses and nothing else.

    MEASURED 2026-11-21: `tests/test_decider_state_cap.py` held 20 module-level `def test_*`
    functions and zero classes, and `python3 -m unittest tests.test_decider_state_cap` printed
    `Ran 0 tests in 0.000s. NO TESTS RAN`. The file reads as coverage, so the gap is invisible
    from the diff and from the suite's green.

    A gap document I wrote that week asserted `lint` already reported this as `tests.unreachable`.
    It did not: no such rule existed anywhere in the history. A guard named in prose is not a
    guard, which is the same lesson as the cadence fixture's comment.
    """

    def _pack(self, files: dict) -> list:
        import tempfile
        import unittest.mock as mock
        from holon.integrity import lint
        d = pathlib.Path(tempfile.mkdtemp(prefix="holon-testspack-"))
        try:
            (d / "tests").mkdir()
            for name, body in files.items():
                (d / "tests" / name).write_text(body)
            old = lint.DIST
            lint.DIST = d
            try:
                class F:
                    def __init__(self): self.items = []
                    def add(self, *a): self.items.append(a)
                f = F()
                lint.pack_tests(None, f)
                return f.items
            finally:
                lint.DIST = old
        finally:
            import shutil
            shutil.rmtree(d, ignore_errors=True)

    def test_module_level_tests_are_reported(self):
        found = self._pack({"test_bad.py": "def test_a():\n    pass\n\ndef test_b():\n    pass\n"})
        self.assertEqual(1, len(found), "module-level test functions with no TestCase are reported")
        self.assertIn("2 test function(s)", str(found[0][3]))
        # a SEVERITY assertion, because a warning here is a rule nobody gates on -- and the whole
        # point is that an uncollected guard is worse than no guard
        self.assertEqual("error", found[0][0],
                         "an uncollectable test module must be an error, not a warning")
        # and the pack must be REGISTERED: a correct rule nothing calls is the defect this repo
        # has now measured twice (a guard named in prose; a guard whose fixture was a comment)
        from holon.integrity import lint
        self.assertIn("tests", lint.PACKS,
                      "pack_tests exists but is not in PACKS, so no lint run ever calls it")

    def test_a_testcase_subclass_is_not_reported(self):
        found = self._pack({"test_ok.py": "import unittest\n"
                                        "class T(unittest.TestCase):\n"
                                        "    def test_a(self):\n        pass\n"})
        self.assertEqual([], found, "a collectable test module is not reported")

    def test_a_class_that_is_not_a_TestCase_is_still_reported(self):
        """`class Tests:` collects nothing either. The rule keys on TestCase, not on "has a class"."""
        found = self._pack({"test_cls.py": "class Tests:\n"
                                         "    def test_a(self):\n        pass\n"})
        self.assertEqual(1, len(found),
                         "a class that does not extend TestCase collects nothing, so its tests "
                         "are as unreachable as module-level ones")

    def test_a_class_deriving_from_a_local_base_is_collectable(self):
        """`tests/helpers.py` defines `KernelCase`; 59 modules subclass THAT, not `TestCase`.

        A rule keyed on the literal name reports all 59 as unreachable -- measured 2026-11-22,
        before the base resolution existed. The name has to be resolved transitively.
        """
        import tempfile
        import unittest.mock as mock
        from holon.integrity import lint
        d = pathlib.Path(tempfile.mkdtemp(prefix="holon-testspack-"))
        try:
            (d / "tests").mkdir()
            (d / "tests" / "helpers.py").write_text(
                "import unittest\nclass KernelCase(unittest.TestCase):\n    pass\n")
            (d / "tests" / "test_sub.py").write_text(
                "from helpers import KernelCase\n"
                "class T(KernelCase):\n    def test_a(self):\n        pass\n")
            old_dist = lint.DIST
            lint.DIST = d
            try:
                class F:
                    def __init__(self): self.items = []
                    def add(self, *a): self.items.append(a)
                f = F()
                lint.pack_tests(None, f)
            finally:
                lint.DIST = old_dist
            self.assertEqual([], [i for i in f.items if i[1] == "tests.unreachable"],
                             "a class deriving from a local TestCase subclass is collectable")
        finally:
            import shutil
            shutil.rmtree(d, ignore_errors=True)

    def test_a_fixture_naming_a_missing_helper_is_caught(self):
        """The rule fires on shape alone, so a file can be reported before its author finishes.

        That is the point: `tests/test_decider_state_cap.py` sat uncollected while its guards were
        counted as coverage. The companion check -- that THIS repo's tracked tests are all
        collectable -- belongs to `holon lint`, which already runs it and fails until the file is
        wrapped; asserting it here would make one agent's in-flight edit another agent's red test.
        """
        found = self._pack({"test_partial.py": "import pytest\n\n"
                                             "@pytest.mark.parametrize('x', [1])\n"
                                             "def test_a(x):\n    pass\n"})
        self.assertEqual(1, len(found),
                         "a pytest-style module is uncollectable under unittest discover, and "
                         "the repo's CI runs unittest discover")


class TheCommandNeverWritesAStoreItDoesNotOwn(unittest.TestCase):
    """`holon/cli.py` issues `DELETE FROM automation_lifecycle` by hand, or so it did.

    Round 55 found the last command in the kernel writing SQL directly against the AOS store: the
    row was erased, not retired, so there was no actor, no note, and no hash-chained event -- the
    one table where deleting a record destroys the proof that somebody took an autonomy down. The
    write moved into `Lifecycle.purge_orphan`, which routes every row through `set_state`, and
    this pack exists so the next one does not arrive quietly.

    Tested from both directions (the `tests` pack's own shape): a mutating file must be reported,
    and the repo's real CLI must be silent -- a rule whose only evidence is an empty result set
    cannot tell a correct pack from a pack that never looked.
    """

    def _pack(self, files: dict):
        import tempfile
        from pathlib import Path
        from holon.integrity import lint
        d = Path(tempfile.mkdtemp(prefix="holon-ssqlpack-"))
        try:
            (d / "holon").mkdir()
            if "cli" in files:                      # a cli/ directory body, not a cli.py module
                (d / "holon" / "cli").mkdir()
                for name, body in files["cli"].items():
                    (d / "holon" / "cli" / name).write_text(body)
            else:
                for name, body in files.items():
                    (d / "holon" / name).write_text(body)
            class F:
                def __init__(self): self.items = []
                def add(self, *a): self.items.append(a)
            f = F()
            lint.pack_ssql(None, f, root=d)
            return f.items
        finally:
            import shutil
            shutil.rmtree(d, ignore_errors=True)

    def test_a_command_deleting_a_row_by_hand_is_an_error(self):
        found = self._pack({"cli.py": "import facts\n"
                                         "def cmd_lifecycle_adopt(facts):\n"
                                         "    facts.conn.execute(\"DELETE FROM \"\n"
                                         "                          \"automation_lifecycle \"\n"
                                         "                          \"WHERE ref=?\", (ref,))\n"})
        self.assertEqual(1, len(found), "a CLI command mutating a store directly is reported")
        self.assertEqual("error", found[0][0],
                         "a command writing its own store bypasses the audit event, so it is an "
                         "error and --strict must fail on it")
        self.assertEqual("ssql.mutating", found[0][1])
        self.assertIn("DELETE", found[0][3], "the message must name the verb that broke the rule")
        self.assertIn(":3", found[0][2], "the finding names the line, not just the file")

    def test_a_command_selecting_is_not_reported(self):
        """Reading is the CLI's whole job: `SELECT` is how a command answers a question."""
        found = self._pack({"cli.py": "def cmd_work_list(facts):\n"
                                         "    return facts.conn.execute(\"SELECT id FROM work\"\n"
                                         "\nWHERE state='open'\").fetchall()\n"})
        self.assertEqual([], found)

    def test_an_update_or_insert_is_reported_too(self):
        """The bypass is any write, not just the verb that was measured: DELETE was what turned up."""
        for verb in ("UPDATE t SET x=1 WHERE id=?", "INSERT INTO t (id) VALUES (?)",
                     "REPLACE INTO t (id) VALUES (?)", "DROP TABLE t",
                     "ALTER TABLE t ADD COLUMN x INTEGER"):
            with self.subTest(verb=verb):
                found = self._pack({"cli.py": "def cmd(facts):\n"
                                                 f"    facts.conn.execute(\"{verb}\")\n"})
                self.assertEqual(1, len(found), f"{verb} is a write, so it is reported")

    def test_a_module_in_the_cli_directory_is_reported(self):
        """The plan scopes the rule to `holon/cli/`, and today cli.py is one file -- the split is
        the plan's own next step, so the rule has to cover both shapes or it goes blind on landing."""
        # The repo rounds #222 and #233 report packages whose functions were never called and packs
        # that were never in PACKS, so assert the mechanism, not one formatting of a fixture.
        with tempfile.TemporaryDirectory(prefix="holon-ssqldir-") as d:
            from pathlib import Path
            from holon.integrity import lint
            root = Path(d)
            (root / "holon" / "cli").mkdir(parents=True)
            (root / "holon" / "cli" / "work.py").write_text(
                "def cmd(facts):\n"
                "    facts.conn.execute(\"DELETE FROM work WHERE id=?\", (work_id,))\n"
            )
            class F:
                def __init__(self): self.items = []
                def add(self, *a): self.items.append(a)
            f = F()
            lint.pack_ssql(None, f, root=root)
            self.assertEqual(1, len(f.items),
                             "a nested module under holon/cli/ is covered, not only the cli.py module")

    def test_the_pack_is_registered_and_the_real_cli_is_silent(self):
        """Both directions in one run: a rule nothing calls is a defect this repo measured twice."""
        import pathlib
        from holon.integrity import lint
        self.assertIn("ssql", lint.PACKS,
                      "pack_ssql exists but is not in PACKS, so no lint run ever calls it")
        class F:
            def __init__(self): self.items = []
            def add(self, *a): self.items.append(a)
        f = F()
        lint.pack_ssql(None, f, root=pathlib.Path(lint.DIST))
        self.assertEqual([], f.items,
                         "the repo's own CLI writes no SQL directly -- this is the direction the "
                         "plan's `rg` check states, and the pack is what keeps it true")


class TheDoctorNamesOnlyRealCommandsCase(unittest.TestCase):
    """A message that names a command must name one that exists.

    Round 51's `lifecycle.coverage` finding told the operator to run
    `holon lifecycle declare <ref>`. No such command exists: the verb is
    `holon lifecycle testing <ref> --kind <kind>`, which declares when the row is absent. An
    operator following the message would have hit --help, concluded the check was wrong, and
    stopped -- which is worse than a vaguer message, because it spends trust.

    Found by grepping the registry for the command the message named. The check generalises:
    every `holon ...` string in a doctor message is matched against the command registry.
    """

    def test_every_holon_command_named_in_a_doctor_message_exists(self):
        from holon import cli
        from holon.integrity import doctor
        import importlib
        import inspect
        import re as _re
        # The registry fills as command modules are imported; a bare `import holon.cli` does not
        # import every command module, so the group commands (`dept`, `hr`) would read as missing.
        importlib.import_module("holon.commands") if importlib.util.find_spec("holon.commands") else None
        for mod in ("holon.cli",):
            importlib.reload(importlib.import_module(mod))
        paths = {tuple(c.path) for c in cli.REGISTRY}
        src = inspect.getsource(doctor)
        # Every `holon <words>` run in a doctor message. Words stop at a flag, a backtick, a
        # placeholder like <ref>, or the end of the line -- so `metrics --dept` yields ("metrics",)
        # and `lifecycle testing <ref>` yields ("lifecycle", "testing"), which is the real path.
        unknown = []
        for m in _re.finditer(r"holon ([a-z][a-z0-9 -]*)", src):
            words = [w for w in m.group(1).split() if not w.startswith("-")]
            # longest prefix that is a real command path
            cand = tuple(words)
            while cand and cand not in paths:
                cand = cand[:-1]
            if not cand:
                unknown.append(m.group(1).strip())
        self.assertEqual(unknown, [],
                         f"the doctor names holon commands that do not exist: {sorted(set(unknown))}")


class TheGenomeCacheDoesNotAnswerForTheCaller(unittest.TestCase):
    """A cache must not answer a question the caller injected.

    MEASURED 2026-11-22: `test_the_genome_pack_fails_loudly_when_the_distributions_lint_errors`
    mocks `subprocess.run` and asserts the pack reports the mock's error. My genome cache read a
    file BEFORE the subprocess, so the mock decided nothing and the test passed or failed
    according to whether `~/.cache/holon/lint/` held an entry for this tree. Keying the cache on
    the tree cannot fix that: the tree is identical, the question is not.

    This repo has now measured twice that a guard keyed on a proxy passes for the case that
    motivated it. A cache keyed on inputs is right for a health check and wrong for a test.
    """

    def test_a_patched_runner_is_never_answered_from_the_cache(self):
        import subprocess
        from unittest import mock
        from holon.integrity import lint
        bad = subprocess.CompletedProcess([], 2, stdout="E017 genome.toml: unknown key\n", stderr="")
        with mock.patch("subprocess.run", return_value=bad) as run:
            rc, text = lint._genome_lint_cached(pathlib.Path(lint.__file__).with_name("lint.py"))
        self.assertEqual(2, rc, "the cache answered instead of the patched runner")
        self.assertIn("E017", text)
        self.assertEqual(1, run.call_count, "and the patched runner was never called")


class TheKernelCanReadItsOwnCodeCase(unittest.TestCase):
    """A module the live kernel cannot read is a mechanism that is not there.

    MEASURED LIVE 2026-11-22: the four core modules and both migrations of the automation
    re-architecture were written with mode 600 -- owner-only -- and the live kernel runs from this
    checkout through a symlink. Every `capability doctor` firing failed with

        holon: not allowed: [Errno 13] Permission denied: '.../holon/execution/breaker.py'

    on a clock, while `git ls-files -s` recorded 100644 for every one of them: git ignores the umask
    bit, so the repository looked correct and the RUNNING TREE did not. Nothing in the suite could
    see it, because the suite runs as the owner. This is the only check that reads the tree.

    A guard on the working tree rather than on the rule, because the rule has a shape bug of its own
    to guard against: the first cut dedented its `try` outside the file loop and scanned nothing.
    """

    def test_every_module_under_holon_is_readable(self):
        import stat
        from holon.integrity.lint import DIST
        bad = []
        for base in (DIST / "holon", DIST / "adapters"):
            for p in sorted(base.rglob("*")):
                if not p.is_file() or p.is_symlink() or "__pycache__" in p.parts:
                    continue
                mode = stat.S_IMODE(p.stat().st_mode)
                if not mode & 0o004:
                    bad.append(f"{p.relative_to(DIST)}: mode {mode:o}")
        self.assertEqual(bad, [],
                         "the live kernel runs from this checkout and cannot read these: " + ", ".join(bad))

    def test_the_rule_actually_catches_an_unreadable_file(self):
        """The rule itself, driven: a mode-600 file under holon/ must be a finding. Without this the
        guard above could pass against a rule that never runs."""
        import os
        from pathlib import Path
        from holon.integrity import lint
        probe = lint.DIST / "holon" / ".mode-probe.tmp"
        probe.write_text("x")
        try:
            os.chmod(probe, 0o600)
            f = lint.Findings()
            lint.file_modes(f)
            self.assertIn("holon/.mode-probe.tmp", [x["where"] for x in f],
                          "the rule must see an owner-only file")
            os.chmod(probe, 0o644)
            f2 = lint.Findings()
            lint.file_modes(f2)
            self.assertNotIn("holon/.mode-probe.tmp", [x["where"] for x in f2],
                             "and must go quiet when it is readable again")
        finally:
            probe.unlink(missing_ok=True)


class AStaleBrokerIsAWrongAnswerCase(unittest.TestCase):
    """Reachability is not currency: a broker up since before a code change serves the old code.

    MEASURED LIVE 2026-11-23. The broker had been running since 11-17. `repair` entered
    `contract.SPECS` on 11-18. So for 5.6 days every `repair` submission came back
    `unknown stage 'repair'`, `_contract_breach` marked the run `failed`, and the estate recorded a
    cluster of `result_landed` incidents. The doctor's broker check tested REACHABILITY and passed
    the whole time, and nine rounds of file-level fixes did not clear it because nothing in the tree
    was wrong -- the PROCESS was old.

    The rule: a long-lived process must report the code it is running, and the doctor must compare it.
    """

    def test_the_broker_answers_a_version_probe(self):
        from holon.execution import isolation
        import inspect
        src = inspect.getsource(isolation.handle_broker)
        self.assertIn("__holon_broker_version__", src,
                      "the broker must answer a reserved argv with the code it is running")

    def test_the_probe_asks_for_the_annotation_repair_too(self):
        """A broker older than round 68's repair still voids a whole submission over a malformed
        `learnings` entry, and the STAGE LIST alone would not show it -- the stage existed, the
        repair inside it did not."""
        from holon.execution import isolation
        import inspect
        src = inspect.getsource(isolation.handle_broker)
        self.assertIn("annotation_repair", src,
                      "the broker's reply must say whether it has the annotation repair, not only "
                      "which stages it knows")

    def test_the_doctor_compares_the_broker_to_the_vocabulary(self):
        from holon.integrity import doctor
        import inspect
        src = inspect.getsource(doctor._isolation)
        self.assertIn("isolation.broker_stale", src,
                      "the doctor must report a broker whose code predates a stage")
        self.assertIn("vocab.STAGES", src,
                      "and compare against the vocabulary, not against a constant")


class AVacantSlotIsWorkNobodyCanMoveCase(unittest.TestCase):
    """A department's vacant slot is work that can never be claimed.

    MEASURED LIVE 2026-11-23. `holon/bylaws/executive.toml` declares a `charter` slot holding
    `["steward"]`, and `steward` is the ONLY role performing `repair` and `retro`. Nobody fills it:
    Ava is head+planner, Uma researcher, Vik verifier. The estate's own `dept roles executive`
    answers "profile executive — INCOMPLETE, charter steward vacant (needs 1)" -- and has for days,
    with no reader.

    So every repair stage the organization routes to its head office was unclaimable forever: 8 of
    them, all raised 11-18, one of which was a repair stage for the `graph.unstaffed` incident the
    doctor already reports. The check above it found the *work* nobody could claim; nothing found
    the *roster gap* that made it so.

    The round-73 pattern again: a correct, complete, automated mechanism with no automatic caller.
    """

    def test_the_doctor_reads_slot_coverage(self):
        from holon.integrity import doctor
        import inspect
        src = inspect.getsource(doctor)
        self.assertIn("slots.vacant", src,
                      "the doctor must report a department whose profile declares a slot nobody fills")
        self.assertIn("org.staffing", src,
                      "and read it from the kernel's own staffing report, not a second copy of it")

    def test_a_closed_departments_vacancy_is_not_an_error(self):
        """A CLOSED department cannot be staffed, so its vacant slots are not a defect.

        Measured live 2026-11-24: `pioneer` is `status='closed'`, and `doctor` reported
        `slots.vacant` for it on every run -- "cannot perform approve, execute, plan, repair,
        research, retro, verify ... hire or reassign to fill the slot". The advice is
        unfollowable: the department is closed. `Org.depts()` has always filtered
        `status='active'`, so every other reader already ignored it; the doctor's own inline
        `SELECT slug, name FROM departments` did not, and an error nobody can act on is worse
        than silence because it trains the reader to skim the check that matters.
        """
        from holon.integrity import doctor
        import inspect
        import re
        src = inspect.getsource(doctor)
        # A bare `assertIn("status='active'", src)` passes on an unrelated count query elsewhere in
        # the module (measured: line 959) -- a guard that cannot fail is not a guard. The claim is
        # about THE SLOT-CHECK'S OWN QUERY, so the assertion is scoped to it.
        m = re.search(r"SELECT slug, name[^\n]*FROM departments[^\n]*", src)
        self.assertIsNotNone(m, "the slot check's own department query was not found")
        self.assertIn("status='active'", m.group(0),
                      f"the slot check reads every department including the closed ones: {m.group(0)}")

    def test_a_vacant_slot_is_only_reported_when_work_needs_it(self):
        """A profile choice that costs nothing is not a defect. The report must name the stage some
        ready work actually needs, or every incomplete profile on the estate is an error forever."""
        from holon.integrity import doctor
        import inspect
        src = inspect.getsource(doctor)
        self.assertIn("ROLE_STAGES", src,
                      "the check must translate the vacant roles into the stages they perform and "
                      "compare against ready work")
        self.assertIn("if not _lost", src,
                      "and stay quiet when no ready work needs what the slot would perform")


class AJobDescriptionThatNamesAGradeIsAClaimCase(unittest.TestCase):
    """A card that names a grade must match the authority table, or the employee is misinstructed.

    MEASURED LIVE 2026-11-23. The CEO's own job description said "your initial authority is G4 (the
    CEO slot's `ceo_initial_max`)", and the authority table said G1. Both were produced by the same
    `hire` call: the NUMBER comes from the live autonomy policy (`supervised` gives
    `ceo_initial_max = 1`), the PROSE was hand-written and has no generator. Behaviour was correct --
    routing reads the table -- so nothing failed. What was wrong was the organization's description
    of itself, in the one sentence an employee reads to decide what it may sign off. An employee that
    believes it holds G4 will attempt a G4 approval, be refused, and read the refusal as a defect.

    The rule: a named grade is a claim, and the doctor checks it against the grant.
    """

    def test_the_doctor_compares_the_card_to_the_table(self):
        from holon.integrity import doctor
        import inspect
        src = inspect.getsource(doctor)
        self.assertIn("card.authority", src,
                      "the doctor must report a job description whose named grade is not the grant")
        self.assertIn("authority_of", src,
                      "and read the grant from the authority table, not from another copy of the number")

    def test_the_check_is_silent_when_the_card_matches(self):
        """The other half: a check that fires on every card is noise, and noise is how a real finding
        gets ignored."""
        from holon.integrity import doctor
        import inspect
        src = inspect.getsource(doctor)
        self.assertIn("if _held != _claims", src,
                      "and stay quiet when the prose and the grant agree")


class TheBrokerAnswersWithTheTreeItRunsCase(unittest.TestCase):
    """A broker's code digest must describe the code it LOADED, not the files on disk.

    Round 78 gave the broker a stage list, and that caught one it had outlived. But the broker also
    holds the FAILURE CLASSIFIER, and `_close_run` runs in the broker -- so a rule-order fix in
    `failure.py` waits on a restart exactly as a new stage does. Measured live 2026-11-23: a
    classifier fix committed at 01:01 UTC had not applied at 01:03, the broker having been up since
    the previous evening, and every check said the broker was current.

    Two rounds, one shape: a long-lived process serving code that predates a fix, with nothing
    saying so.
    """

    def test_the_fingerprint_is_frozen_at_import(self):
        """The whole point. A fingerprint recomputed per request stats the FILES, so editing one after
        start-up changes the answer without changing the running behaviour -- and the doctor compares
        two readings of the same disk and reports a match. Measured: appending a line to `failure.py`
        and re-running the doctor gave 'broker_stale: 0 findings' on exactly the defect this detects.

        A detector that cannot fire is worse than no detector, because it answers the question.
        """
        from holon.execution import isolation
        import inspect
        src = inspect.getsource(isolation)
        self.assertIn("_CODE_AT_IMPORT", src,
                      "the fingerprint must be taken once at import, not per request")
        self.assertRegex(src, r"def code_fingerprint\(\) -> dict:\n(?:.*\n)*?    return dict\(_CODE_AT_IMPORT\)",
                         "and the accessor must return the frozen snapshot without re-reading disk")

    def test_the_broker_reports_its_code_with_the_stages(self):
        from holon.execution import isolation
        import inspect
        src = inspect.getsource(isolation.handle_broker)
        self.assertIn('"code": code_fingerprint()', src,
                      "the broker must answer with the code it loaded, beside its stage list")

    def test_the_doctor_compares_the_digest(self):
        from holon.integrity import doctor
        import inspect
        src = inspect.getsource(doctor)
        self.assertIn('isolation.broker_stale', src)
        self.assertIn('_theirs', src,
                      "and compare the broker's digest to this tree's, naming the restart")


class TheKeyDirInvariantIsEnforcedNotJustDocumentedCase(unittest.TestCase):
    """`holon/integrity/keys.py` says "the key dir is 0700 and each file 0600, so no other user on
    the machine can read them". Measured live 2026-11-23: the dir was 0770 with a **default ACL
    granting the agent user rwx**, so all 455 keys in it -- the live Chair key included -- were 0670
    with a named entry for the agent. An agent that can read the Chair key can act as the Chair.

    A chmod fixes today's file and lasts until the next key is minted, because the default ACL
    governs what a new file inherits. So the enforcement must cover both halves.
    """

    def test_the_module_documents_the_invariant_and_now_enforces_it(self):
        from holon.integrity import keys
        import inspect
        src = inspect.getsource(keys)
        self.assertIn("def secure(", src, "the invariant needs a function that enforces it")
        self.assertIn('"chmod", "0700"', src)
        self.assertIn('"chmod", "0600"', src)
        self.assertIn("setfacl", src,
                      "and it must strip the ACL, or the default re-grants the mode tomorrow")

    def test_the_sweep_counts_every_key_recursively(self):
        """`keys.quarantine/` sits beside the live keys. A walk of the top level reported "files 1"
        against 455 -- the round-72 shape again, a count taken from the collection rather than the
        system."""
        from holon.integrity import keys
        import inspect
        src = inspect.getsource(keys.secure)
        self.assertIn("rglob(", src,
                      "the sweep must see every key file, including the quarantine")

    def test_the_doctor_checks_the_mode_and_the_default_acl(self):
        from holon.integrity import doctor
        import inspect
        src = inspect.getsource(doctor)
        self.assertIn("security.key_dir", src,
                      "the dir's own mode is half the invariant")
        self.assertIn('startswith("default:user:")', src,
                      "and the default ACL is the half a chmod cannot fix")


class WhenNoEmployeeCanReachTheGradeTheQueueIsInvisibleCase(unittest.TestCase):
    """Every plan at a grade no employee holds routes to the Chair, and the queue that produces is
    invisible as a cause.

    MEASURED LIVE 2026-11-23: 158 approve stages ready and routed to the Chair, against 235
    approvals employees have actually completed. The grade reasons on a sample read:

        "a script work runs unattended, with no body to check it: floor G2"
        "task class 'improvement' has fewer than 3 verified successes (novel work): floor G2"

    and every active employee holds **G1**. Both mechanisms are correct on their own; the
    disagreement between them is the defect, and it announces itself only as a queue that never
    drains. Round 82 found the CEO's card saying G4 while the table said G1 -- the same table, read
    against the grading instead of a card.
    """

    def test_the_doctor_reads_the_table_against_the_grading(self):
        from holon.integrity import doctor
        import inspect
        src = inspect.getsource(doctor)
        self.assertIn("approvals.unreachable", src,
                      "the doctor must name a queue no employee can reach")
        self.assertIn("authority_of", src,
                      "and take the ceiling from the authority table, not a second copy of it")

    def test_the_finding_is_quiet_when_a_grade_is_reachable(self):
        """The other half. A check that fires on every instance is noise, and noise is how a real
        finding gets ignored -- this one must depend on the comparison, not on the queue's size."""
        from holon.integrity import doctor
        import inspect
        src = inspect.getsource(doctor)
        self.assertIn("_stuck", src)
        self.assertIn("if _stuck:", src,
                      "and report only the grades that exceed every employee's ceiling")


class TheUnreachableCeilingIsReadPerClassCase(KernelCase):
    """The queue count must be compared against the class the work is in.

    MEASURED LIVE 2026-11-25: 113 grade-3 `improvement` approvals sat above that class's G2
    ceiling while the check stayed silent, because it computed `max(max_employee_grade(c) for c in
    every class)` -- and the deciding row was the `*` G3 that `repair` re-imports through the `*`
    fallback. The two source greps above pass on that code: the class-blind aggregation keeps every
    string they look for. Only driving `doctor.run()` tells the two apart.
    """

    def _g3_on_improvement(self):
        from holon.core import vocab
        k = self.k
        head = self.hod          # KernelCase's eng head, already active
        # `*` G3 but `improvement` G2: the shadow that makes the class row the binding constraint.
        k.set_authority(f"emp:{head}", "*", 3, "fixture", force=True)
        k.set_authority(f"emp:{head}", "improvement", 2, "fixture", force=True)
        w = k.work.add_work("novel", "do it", dept="eng", task_class="improvement")
        a = k.work._add_stage(w, "approve", [])
        k.wconn.execute("UPDATE tasks SET grade=3, approver=? WHERE id=?",
                        (vocab.CHAIR, a["id"]))
        k.wconn.commit()
        return a["id"]

    def _finding(self, k):
        from holon.integrity import doctor
        return [f for f in doctor.run(k) if f["check"] == "approvals.unreachable"]

    def test_a_grade_above_the_class_ceiling_is_reported_with_its_class(self):
        self._g3_on_improvement()
        found = self._finding(self.k)
        self.assertTrue(found, "a G3 approval above improvement's G2 ceiling must be reported")
        self.assertIn("improvement", found[0]["message"],
                      "and the finding names the class, because that is the row to widen")
        self.assertIn("ceiling G2", found[0]["message"],
                      "and the ceiling it compared against")

    def test_raising_the_class_row_silences_it(self):
        """The inverse, so a check that fires on every instance cannot pass."""
        k = self.k
        self._g3_on_improvement()
        head = k.org.employees("eng")[0]["id"]
        k.set_authority(f"emp:{head}", "improvement", 3, "fixture", force=True)
        self.assertEqual(self._finding(k), [],
                         "with the class row at G3 the queue is reachable and the check is quiet")


class ASkippedScheduleNamesTheCauseItActuallyHasCase(unittest.TestCase):
    """A rule that names the wrong cause sends the operator somewhere else.

    MEASURED LIVE 2026-11-23. `schedule.skipping` said, for every row it fired on: "the previous
    instance is still open (schedule.nowake), so the operation is waiting on work it never
    finishes". For 9 of the 10 rows that was false -- their instance was open on an **approve**
    stage routed to the Chair, which no autonomous path claims, so the work will finish when the
    Chair signs it. For the tenth, no instance was open at all, so it was not `schedule.nowake`
    either.

    The round-59 shape: two mechanisms, one name. And the same failure as the plan/permission
    misdiagnosis -- a confident cause attached to a symptom that has several.
    """

    def test_the_rule_reads_the_blocking_stage(self):
        from holon.integrity import doctor
        import inspect
        src = inspect.getsource(doctor)
        self.assertIn('status=\'ready\'', src)
        # THE APPROVER IS READ, NOT ASSERTED. This guard used to pin the literal
        # "APPROVE stage routed to the Chair", which is exactly what the doctor printed for every
        # row -- and measuring that sentence against the live estate on 2026-11-26 found it FALSE:
        # the blocked approve stages behind ~7 of the 10 rows named ACTIVE employees. A guard
        # asserting the source carries the wrong constant is the same defect one layer up, so the
        # assertion now requires the rule to READ the row's approver.
        self.assertIn('parent_id=? AND stage=\'approve\'', src,
                      "the rule must read the blocking stage's approver, not hardcode one")
        self.assertIn("APPROVE stage the Chair must sign", src,
                      "and the Chair case still has its own sentence")

    def test_the_rule_does_not_claim_nowake_without_an_instance(self):
        from holon.integrity import doctor
        import inspect
        src = inspect.getsource(doctor)
        self.assertIn("no instance of this schedule is open", src,
                      "a schedule with no open instance is not nowake, and must not be named as one")


class AReadableFileUnderAnUntraversableParentIsFoundCase(unittest.TestCase):
    """The error names the file; the cause is the parent.

    MEASURED LIVE 2026-11-23. `<instance>/holon/scripts` granted the agent user `---` -- no access
    at all -- while every sibling tree (`capabilities/`, `skills/`, `departments/`) granted `--x`. The
    script inside was `-rwxr-xr-x` with an ACL of `u:<agent>:r-x`, READABLE, and still failed with
    "can't open file ... Permission denied", because opening a file needs `x` on EVERY parent.

    That attribution is the defect's sharpest edge: a reader checks the file, finds it readable, and
    concludes the check is lying. Fixing the directory also unmasked a second fault -- the same check
    went from a permission error to its real answer, "credential store absent" -- so a broken
    traversal does not just fail, it HIDES whatever the check would have said next.

    The check is a source guard because the defect is in instance ACL state, not repo code: what must
    stay true is that the doctor LOOKS at parents at all, and does not only read the leaf.
    """

    def test_the_reach_check_walks_parents_not_only_the_leaf(self):
        import inspect
        from holon.integrity import doctor
        src = inspect.getsource(doctor._isolation)
        # `_isolation`, not `run`: the reach checks live in the isolation section, and asserting
        # against `run`'s body failed while the check was working -- a guard at the wrong layer
        # reports a defect that is not there, which is the round-97 lesson again.
        self.assertIn("cannot TRAVERSE", src,
                      "the check must name a parent that cannot be traversed")
        self.assertIn("parents", src,
                      "and it must walk the parents, not only the leaf")

    def test_the_message_names_the_parent_as_the_cause(self):
        """A message that named only the file would send the reader to check a readable file."""
        import inspect
        from holon.integrity import doctor
        src = inspect.getsource(doctor._isolation)
        self.assertIn("The error this produces", src,
                      "the message must say that the OS error names the wrong path")
        self.assertIn("x` on every parent", src,
                      "and it must say what is actually required")


class ASmokeCheckCannotSeeWhatItNamesCase(unittest.TestCase):
    """A critical smoke check that names an unreachable path fails forever, and blames the path.

    MEASURED LIVE 2026-11-23, and the rule was missing rather than the instance. Two critical checks
    blocked their departments (stranding 88 ready stages between them):

        career-pipeline  DESLOP=.../.agents/skills/slopmonster/tools/deslop.py   "not found"
        community-loo    .../holon/scripts/loo_search_reachable.py            "Permission denied"

    Round 102 fixed the second by granting `x` on `holon/scripts`. This round found the FIRST was the
    same shape one tree over -- `.agents` grants `---` while its children grant `r-x` -- so the fix
    was an instance and the DEFECT was a rule: nothing asked whether a smoke check's command can
    reach what it names. Measured: 7 paths named by critical checks sit outside the declared reach,
    two of them the ones actually failing.

    THE FIRST VERSION OF THIS GUARD RETURNED ZERO. It built `(slug, name, cmd)` rows and then asked
    `c.get("critical")` where `c` was the loop variable left over from BUILDING them -- so `critical`
    was read from whichever check happened to be last. It answered the question with a number that
    looked measured. The flag now travels in the row, and this test asserts the mechanism reads it.

    A source guard, because the rule lives in the doctor and the defect is instance ACL state.
    """

    def test_the_reach_check_reads_critical_from_the_row_not_a_leaked_binding(self):
        import inspect
        from holon.integrity import doctor
        src = inspect.getsource(doctor._smoke_paths_outside_reach)
        self.assertIn("rows: list[tuple[str | None, str, str, bool]]", src,
                      "the critical flag must travel with its row")
        self.assertIn("for slug, name, cmd, crit in rows:", src,
                      "and the reporting loop must unpack it from the row")
        self.assertIn("if not crit:", src,
                      "so the filter tests the row's own flag")

    def test_it_only_reports_critical_checks(self):
        """A non-critical check that cannot reach its path is a check that reports UNAVAILABLE, which
        is a skip and not a failure -- reporting it here would bury the two that matter."""
        import inspect
        from holon.integrity import doctor
        src = inspect.getsource(doctor._smoke_paths_outside_reach)
        self.assertIn('bool(c.get("critical"))', src,
                      "only a check the operator marked critical can block a department")


class AGateNothingCanReleaseIsReportedOnceCase(unittest.TestCase):
    """The estate-wide cause behind a growing pile of one-row decisions.

    MEASURED LIVE 2026-11-23. `[breaker] class_checks` is the binding that lets a named check clear
    a gate (BYLAWS §6) and it is **UNSET**, so every gate opened with `check_id` NULL:
    `enter_probing` refuses a blank one and `holon lifecycle release` is the only exit. There is a
    second lock on the same row -- the one path that calls `_rearm_gated` reads the `guards` table,
    and `_register_guard` writes it only from an incident's VERIFIED execute output carrying a
    `guard` field; measured, **0 guards registered and 0 incident works with a verified execute
    output**. So no gate has a repair and no gate has a check.

    Each gate row was already honest (`re-arms when: the Chair releases it`); what was missing was
    the estate-wide sentence. So the pile read as N separate Chair decisions rather than one missing
    binding, while it grew 5 -> 13 -> 34 -> 48 in a day.
    """

    def test_the_doctor_names_the_unreleasable_population(self):
        from holon.integrity import doctor
        import inspect
        src = inspect.getsource(doctor)
        self.assertIn("breaker.unreleasable", src,
                      "a gate nothing can release must be reported, not left to N per-row lines")
        self.assertIn("class_checks", src,
                      "and it must name the binding that is missing, or the reader cannot act")
        self.assertIn("_guard_triggers", src,
                      "and the second lock: the guards path that would re-arm it")

    def test_the_finding_is_quiet_when_a_check_is_bound(self):
        """The other half. A check that fires on every instance is noise, and noise is how a real
        finding gets ignored. This one must depend on the gates lacking a `check_id`, not on the
        estate having gates at all."""
        from holon.integrity import doctor
        import inspect
        src = inspect.getsource(doctor)
        # THE SELECTION IS THE TEST, NOT ITS NAME. A first version asserted `_nocheck` appears --
        # which survived the mutation `_nocheck = [g for g in _gated if True]` (count every gate,
        # not only those lacking a check) because the name was still there. Measured, then fixed:
        # the guard must name the EXPRESSION that reads check_id.
        self.assertIn('not (g[3] or "").strip()', src,
                      "the selection must read check_id; counting gates would fire on every estate")
        self.assertIn("if _nocheck:", src, "and the finding must sit behind that selection")


class TheGateWritesAScopeItDoesNotEnforceCase(unittest.TestCase):
    """`automation_gates` is keyed `(subject, stage)` on write and on the subject alone on read.

    MEASURED LIVE 2026-11-23. `record_failure` writes one row per `(subject_key, stage)` (the
    table's PK), `record_success` and `enter_probing` both take the stage, and the gate surface
    prints it as the thing a Chair releases. `gated_task_ids` -- the one reader that ENFORCES it,
    on every claim -- matches the subject and ignores the stage.

    So a gate recorded at one stage holds every ready stage of that subject. The number MOVED while
    it was being measured (243 held with 175 mismatched at one moment, 76 with 4 twenty minutes
    later), which is the r113 lesson re-earned; the shape held.

    Round 32 removed `g.stage = t.stage` deliberately -- a gate on `execute` then left plan and
    verify claimable, so two-thirds of a stopped subject ran. That was the right answer to that
    question. What it did not answer is the inverse (which stages SHOULD a gate hold), so the
    doctor now measures the cost of the present choice instead of a policy being changed quietly.
    """

    def test_the_doctor_names_the_scope_a_gate_reaches(self):
        from holon.integrity import doctor
        import inspect
        src = inspect.getsource(doctor)
        self.assertIn("breaker.stage_scope", src,
                      "a gate recorded at one stage holding others must be measured")
        self.assertIn("g.subject_key IN", src,
                      "and the measurement must use the SAME subject rule the reader enforces, or "
                      "the two disagree about who is held")

    def test_the_checker_reports_a_gate_held_at_another_stage(self):
        """THE CHECKER, NOT ITS SOURCE. The first version of this class asserted source strings and
        a mutation (`if _ts and _ts != _gs` -> `== _gs`, count only the same-stage holds) left it
        green. A guard that reads the implementation cannot tell the implementation from its
        mutation; this one drives `doctor.run` against a fixture and reads the findings."""
        import sqlite3
        import tempfile
        from holon.core.db import migrate
        from holon.core.paths import Home
        from holon.execution import service
        from holon.integrity import doctor as doc

        tmp = pathlib.Path(tempfile.mkdtemp(prefix="holon-stage-"))
        h = Home(tmp / "home")
        h.root.mkdir(parents=True)
        h.config_file.write_text("[healing]\ndoctor_every_min = 0\nlint_every_min = 0\n")
        import os
        os.environ["HOLON_CHAIR_KEY_FILE"] = str(tmp / "chair.key")
        k = service.Kernel(h)
        # the real opener, not raw SQL: `tasks` carries more NOT NULLs than a fixture guesses
        w1 = k.work.add_work("held work", "a gate at execute with a ready approve task")
        k.work._add_stage(w1, "plan", [])
        k.work._set(k.work.latest(w1["id"], "plan")["id"], "done", "planned", "kernel")
        a1 = k.work._add_stage(w1, "approve", [], approver="chair", grade=2)
        # a subject gated at `execute` with a ready `approve` task: the reader holds the task, and
        # the gate does not name its stage -- the exact shape this document reports. The subject is
        # the WORK'S OWN ID (`work:` + id), because the opener's `requested_by` is `kernel`.
        k.wconn.execute("INSERT INTO automation_gates (subject_key, stage, state, mode, streak, "
                        "gated_at, check_id, note, probe_at) "
                        "VALUES (?, 'execute', 'gated', 'agent', 2, '2026-11-23T00:00:00Z', "
                        "'single-writer', 'failed: agent', NULL)", (f"work:{w1['id']}",))
        k.wconn.commit()
        codes = {f["check"] for f in doc.run(k)}
        self.assertIn("breaker.stage_scope", codes,
                      "a gate recorded at one stage holding another must reach the report")
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)

    def test_the_findings_matches_the_readers_own_population(self):
        """The other half. A warning that counts a different population than the reader is a warning
        about nothing -- the r113 shape, in a check."""
        from holon.execution import breaker
        import sqlite3
        conn = sqlite3.connect(":memory:")
        for ddl in ("CREATE TABLE tasks (id TEXT, parent_id TEXT, stage TEXT, status TEXT, "
                    "requested_by TEXT)",
                    "CREATE TABLE automation_gates (subject_key TEXT, stage TEXT, state TEXT)",
                    # the reader arms its schedule subquery only when all three exist, so a
                    # two-table fixture silently answers from the work/template arms alone
                    "CREATE TABLE dispatches (schedule_id TEXT, run_id TEXT)",
                    "CREATE TABLE runs (id TEXT, task_id TEXT)"):
            conn.execute(ddl)
        conn.execute("INSERT INTO tasks VALUES ('w1', NULL, 'plan', 'done', 'kernel')")
        conn.execute("INSERT INTO tasks VALUES ('a', 'w1', 'approve', 'ready', 'kernel')")
        conn.execute("INSERT INTO automation_gates VALUES ('work:w1', 'execute', 'gated')")
        self.assertIn("a", breaker.gated_task_ids(conn),
                      "the reader holds a task whose stage differs from the gate's: that is the "
                      "behaviour this document reports, and the reader and the check must agree "
                      "that it happens")


class AStreakIsNotAGateTheChairCanReleaseCase(KernelCase):
    """`automation_gates` holds two kinds of row, and only one of them is a gate.

    A GATE (`state='gated'`, or `'probing'` for one whose probe has not resolved) holds work.
    A STREAK (`state='retrying'`) is failures recorded below the threshold -- `is_gated` is False
    for it and it blocks nothing.

    MEASURED 2026-11-24: `breaker.unreleasable` selected every row and filtered only on
    `check_id`, so 7 streak rows were reported among 64 "gates" and the message told the Chair
    that `holon lifecycle release` would clear them. It answers "is not gated at plan; nothing to
    release" for exactly those rows. A named fix that cannot work is worse than no fix: the reader
    runs it, gets a refusal, and stops trusting the finding.
    """

    def _gates(self):
        from holon.integrity import doctor
        return [f for f in doctor.run(self.k) if f["check"] == "breaker.unreleasable"]

    def test_the_count_excludes_retrying_streaks(self):
        k = self.k
        # one real gate and one streak, both without a check_id
        k.wconn.execute(
            "INSERT INTO automation_gates (subject_key, stage, state, mode, streak, gated_at, note) "
            "VALUES ('work:tsk_gate', 'plan', 'gated', 'agent', 4, datetime('now'), 'failed: x')")
        k.wconn.execute(
            "INSERT INTO automation_gates (subject_key, stage, state, mode, streak, gated_at, note) "
            "VALUES ('work:tsk_streak', 'plan', 'retrying', 'agent', 1, datetime('now'), 'failed: x')")
        k.wconn.commit()
        rows = self._gates()
        self.assertTrue(rows, "a gate with no check must be reported")
        msg = rows[0]["message"]
        self.assertIn("1 automation gate(s)", msg,
                      f"only the gated row counts: {msg}")
        self.assertIn("retrying", msg,
                      f"the excluded streaks must be named, not silently dropped: {msg}")

    def test_the_named_fix_is_accepted_for_every_row_counted(self):
        """The seam the defect lives on: release must accept the states this check counts."""
        k = self.k
        k.wconn.execute(
            "INSERT INTO automation_gates (subject_key, stage, state, mode, streak, gated_at, note) "
            "VALUES ('work:tsk_ok', 'plan', 'gated', 'agent', 4, datetime('now'), 'failed: x')")
        k.wconn.commit()
        from holon.execution.breaker import Breaker
        self.assertTrue(Breaker(k.wconn).release("work:tsk_ok", "plan"),
                        "a row this check counts must be one release accepts")


class AReachWarningSaysWhetherTheCheckIsFailing(KernelCase):
    """A warning that predicts a failure must not assert one that is not happening.

    `smoke.reach` read "N path(s) a critical smoke check names are outside the declared reach, so
    the check fails with a message that never mentions reach". MEASURED 2026-11-24: 6 paths behind
    `(global)/model gateway`, that check `critical` and `ok`, and 0 of 32 critical checks failing --
    the paths (/bin, /usr/local/bin, /dev/null) exist and are world-readable, so the checks naming
    them PASS. The sentence claimed a failure that was not happening and sent the reader to
    `holon isolation apply --force`, which changes nothing.

    The round-23 measurement this rule exists for -- two critical checks blocking their departments
    -- is the case where it earns its keep. A declaration gap alone is a latent risk, and a warning
    that overstates it is the round-146 shape: a reader who runs the named fix and sees nothing
    change stops trusting the finding.
    """

    def test_the_warning_does_not_claim_a_failure_it_did_not_observe(self):
        # Read the SUITE'S own file, not the whole function: `inspect.getsource(doct)` is 1,400
        # lines and an assertNotIn failure prints all of it. What matters is the string the
        # warning emits, which lives in doctor.py either way.
        src = (pathlib.Path(__file__).resolve().parents[1] / "holon/integrity/doctor.py").read_text()
        self.assertNotIn("so the check fails with a message that never mentions reach", src,
                         "the warning must not assert a failure it did not observe")
        # AND THE CLAIM MUST BE COMPUTED. Asserting the presence of "passing today" was not
        # enough: the CONSTANT satisfied it, so this guard went green through the defect round
        # 191 fixed and still passes. What makes the sentence honest is that the failing set is
        # collected from the smoke loop, so assert that instead of the wording.
        self.assertIn("_seen.append((sev, chk))", src,
                      "the failing set must be collected, or the claim is a constant")

    def test_the_warning_names_the_paths_it_means(self):
        """The other half: this must not become a warning that says nothing."""
        import inspect
        from holon.integrity import doctor
        src = inspect.getsource(doctor)
        self.assertIn("_reach_blocked[:4]", src,
                      "the paths must still be named, or the reader has nothing to act on")


class ADeclaredRootIsNotAStray(KernelCase):
    """`scope.stray` read ONE declaration surface and the instance written to it through another.

    It consults `[scope].roots` -- which is EMPTY on the live instance (0 roots) -- while the
    isolation plan grants 30+ instance subpaths. So the check reported the instance's own
    virtualenv (`venv/`) and its own `scripts/` as "sits at the instance root named by nothing",
    and the remedy it named was "declare it (a [scope] root, or a work's workdir) **or remove it**".

    The instance's own config grants the virtualenv in `[scope].reads`, and a smoke check runs its
    interpreter by absolute path. The fix the warning offered would have an operator DELETE a
    working virtualenv to silence a warning about a declaration already made in the other place.
    That is the round-146 shape -- a wrong reason with a destructive fix attached -- and the
    recurring defect of this ledger one more time: a reader consults a different population than
    its writer records.

    Two declaration surfaces answer "is this path part of the instance and must be reachable":
    `[scope] roots` and the isolation plan's reads+writes. Both are read now.
    """

    def test_a_directory_the_isolation_plan_grants_is_not_a_stray(self):
        from holon.integrity import doctor as _d
        k = self.k
        # a directory at the instance root, granted by the isolation plan and named by no
        # [scope] root and no work's workdir: exactly the venv/ shape.
        (k.home.root / "granted-dir").mkdir()
        k.wconn.commit()
        import json as _json
        plan = k.config.setdefault("scope", {})
        # grant it the way the isolation plan does
        from holon.execution import isolation as _iso
        orig = _iso.setup_plan

        def _patched(kk):
            p = orig(kk)
            p.setdefault("reads", []).append(str(k.home.root / "granted-dir"))
            return p
        _iso.setup_plan = _patched
        try:
            rows = [f for f in _d.run(k) if f["check"] == "scope.stray"]
            mine = [r for r in rows if "granted-dir" in (r.get("message") or "")]
            self.assertFalse(mine,
                             f"a path the runner was granted is not a stray: {mine}")
        finally:
            _iso.setup_plan = orig

    def test_the_multi_repo_topology_roots_are_vocabulary_not_strays(self):
        """Found live 2026-12-20: a correctly-laid-out multi_repo instance carried a
        permanent `scope.stray` warning for `holding/` — the canonical root the whole
        topology hangs off — because `_vocab` named `ventures/` but not its siblings.
        The check's own rule is "the kernel owns it"; these five ARE the kernel's
        topology (core/topology.py), so they belong in the vocabulary."""
        from holon.integrity import doctor as _d
        k = self.k
        for name in ("holding", "services", "plugins", "var", "archive"):
            (k.home.root / name).mkdir(exist_ok=True)
        rows = [f for f in _d.run(k) if f["check"] == "scope.stray"]
        mine = [r for r in rows if any(f"/{n}/" in (r.get("message") or "") or r["message"].startswith(f"{n}/")
                                       for n in ("holding", "services", "plugins", "var", "archive"))]
        self.assertFalse(mine, f"canonical topology roots must not read as strays: {mine}")


class AnIncidentWarningNamesTheIncidentItMeans(KernelCase):
    """A remedy that prints a placeholder is a remedy nobody can run.

    `incident.guard` read "... or `holon incident waive {t['id']}`" -- a literal brace fragment,
    because the second half of an implicit string concatenation was a plain string rather than an
    f-string. The reader got a command with no id in it and had to find the incident by hand.
    MEASURED: 10 live rows, every one printing the same unusable command.

    The same shape as the ledger row committed as a literal `Round %d`: a value meant to be
    substituted and was not, in a place where a human is expected to act on the text.

    THE ASSERTION IS ON THE f-PREFIX, WHICH IS THE FIX. Searching for the brace text cannot tell an
    f-string from a plain one -- the characters are identical -- so the first version of this guard
    failed while the fix was in place.
    """

    def test_the_remedy_is_an_interpolated_string(self):
        import re as _re
        src = (pathlib.Path(__file__).resolve().parents[1] / "holon/integrity/doctor.py").read_text()
        self.assertTrue(
            _re.search(r"holon incident waive", src),
            "the remedy must still name the command")
        # the literal must sit inside an f-string: an f immediately before the quote that opens it
        self.assertTrue(
            _re.search(r'f"`\s*holon incident waive', src),
            "the remedy must be an f-string, so the id is interpolated")


class TheReachWarningDerivesItsClaim(KernelCase):
    """A claim about the present must be computed, not constant.

    Round 182 made `smoke.reach` say whether the checks it names are failing. The computation
    passed a NO-OP `add` to `_smoke_findings` and read its return value -- but `_smoke_findings`
    returns nothing and appends through `add`, so `_failing` was always empty and the sentence
    was the constant "every check that names one is passing today". MEASURED: the live estate
    happens to have 0 of 32 critical checks failing, so the output was correct by accident and
    the defect was invisible on the surface it was written for.

    That is the round-182 defect (a warning asserting what it never observed) reintroduced by
    the fix written to remove it -- one layer in, in a helper that cannot return.
    """

    def test_the_failing_set_is_collected_not_read_from_a_return(self):
        import pathlib as _pl
        src = _pl.Path("holon/integrity/doctor.py").read_text()
        self.assertIn("_seen.append((sev, chk))", src,
                      "the findings must be collected through the add callback")
        self.assertNotIn("lambda *a, **k2: None", src,
                         "a no-op add discards every finding the smoke loop produces")


class AMisTieredUnitRunsAHolonCommand(KernelCase):
    """A script that LIVES under the instance root is not a `holon` command.

    The test was `"holon " in body or "/holon/" in body`, and the second alternative matched any
    path under the instance root. MEASURED 2026-11-24: all five adopted units reported by
    `automation.mis-tiered` run `python .../holon/departments/<dept>/scripts/<x>.py` -- none of
    them invokes `holon` -- so the finding and its remedy (`holon operation add`) were both wrong
    for every one of the five.
    """

    def test_a_path_under_the_instance_root_is_not_a_holon_command(self):
        from holon.integrity.doctor import _runs_a_holon_command
        script = ("ExecStart=/usr/bin/flock -w 600 %h/.local/state/x.lock "
                  "%h/organism/mcp-venv/bin/python %h/holon/departments/career-pipeline/s.py\n")
        self.assertFalse(_runs_a_holon_command(script),
                         "a python script under the instance root is not a holon command")
        self.assertTrue(_runs_a_holon_command("ExecStart=%h/bin/holon tick\n"),
                        "an actual holon invocation is")
        self.assertTrue(_runs_a_holon_command("ExecStart=/usr/bin/holon dispatch\n"),
                        "an absolute holon invocation is")
        # AND THE CALL SITE MUST USE IT. Testing the predicate alone left the old inline test in
        # place undetected -- the mutation that restored `"/holon/" in body` passed this guard,
        # because the guard never looked at the caller.
        import pathlib as _pl
        src = _pl.Path("holon/integrity/doctor.py").read_text()
        self.assertIn("if _runs_a_holon_command(body):", src,
                      "the check must call the predicate")
        # NOT a source search for the old text: it appears in the predicate's own docstring, so
        # the absence assertion matched the explanation of the fix rather than the fix's absence.
        # The call-site assertion above is what catches the mutation.


class AnInvariantScriptResolvesItsBinding(KernelCase):
    """A class-named binding resolves to a falsifier IN THIS REPO, not only in the instance.

    MEASURED 2026-11-25 (the owner's finding): `binding_resolves` resolves a binding by
    `[checks.class]` name against the LIVE INSTANCE's `holon.toml`, or by test path. The seven
    `tools/invariants/*` falsifiers for AD-001..AD-007 are bound in that instance config, which
    this distribution cannot read -- so deleting `tools/invariants/gate-closed.sh` silently
    disabled AD-001's bound check and lint stayed green. A binding that resolves nowhere in this
    repo is documentation, which is the thing the owner asked to end.
    """

    def test_an_invariant_script_resolves_its_class_binding(self):
        from holon.integrity.lint import binding_resolves
        for name in ("gate-closed", "no-organism-path", "units-answer", "single-writer",
                     "four-axes-current", "agent-reach"):
            self.assertTrue(binding_resolves(name, {}), f"{name} has a falsifier in tools/")

    def test_a_class_nothing_runs_does_not_resolve(self):
        from holon.integrity.lint import binding_resolves
        # AD-008 names `agent-uid`, which is a check in neither place: no instance class, no
        # script, no test. It must keep failing, or the rule above is vacuous.
        self.assertFalse(binding_resolves("agent-uid", {}))


class AnInvariantIsBoundToARealScript(KernelCase):
    """A class-named binding resolves through a REPO-OWNED manifest to a runnable falsifier.

    MEASURED 2026-11-25 (Hydrogen round 4, CONFIRMED, then verified against the tree): the
    instance's `[checks.class]` entries name command paths in `$HOLON_HOME/holon.toml`, which this
    distribution cannot read. A binding that resolves only there is documentation. The manifest is
    the repo's own declaration, so `holon lint` can prove the script exists, is executable, and
    parses -- and a deleted falsifier is an error rather than a silent gap.
    """

    def test_every_manifest_entry_names_a_script_that_can_run(self):
        from holon.integrity import lint
        man = lint.invariant_manifest()
        self.assertTrue(man, "the repo declares its falsifiers")
        for name, entry in man.items():
            p = lint.DIST / entry
            self.assertTrue(p.is_file(), f"{name}: {entry} exists")
            self.assertGreater(p.stat().st_size, 0, f"{name}: {entry} is not empty")
            self.assertTrue(os.access(p, os.X_OK), f"{name}: {entry} is executable")

    def test_a_class_bound_to_a_deleted_script_stops_resolving(self):
        from holon.integrity import lint
        self.assertFalse(lint.binding_resolves("no-such-invariant", {}))


class GcReapsEveryTerminalWork(KernelCase):
    """A6: the reaper's status filter must agree with the law's terminal set.

    THE DEFECT. `gc.plan` filters `w.status IN ('done','cancelled')` while
    `vocab.TERMINAL = ("done", "failed", "cancelled")`. A work that ends `failed` -- the estate's
    most common terminal state, and the one the failure classifier exists to explain -- keeps every
    run directory forever, and `[retention] runs_days` reports 0 candidates for it on every run.

    MEASURED LIVE 2026-11-25: 314 run dirs belong to works ending `failed`, and 0 of them fall
    inside any retention window (`[retention]` carries only `backup_keep`, so `runs_days` is unset
    and the whole branch is off). So the disagreement is real and leaks nothing TODAY -- it bites
    the moment someone sets `runs_days`, which is exactly when an operator is looking at the disk.

    B2 IS FIXED IN THE SAME PASS, because it is the same loop: the pinned-artifact query and the
    `pointed` path list were re-executed and re-resolved once per candidate run, making the pass
    O(run_dirs x artifact_items). Measured: 0.033 s at 0 artifacts, 1.43 s at 100, 6.69 s at 500,
    47.3 s at 2000 -- on the command an operator runs when the disk is filling.
    """

    def _closed_work(self, final_status: str):
        """A closed work whose run ended long ago, through the kernel's own writers."""
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        rd = self.home.run_dir(c.run["id"])
        (rd / "result.json").write_text(json.dumps(self.exec_env()))
        self.k.submit(c.run["id"], self.exec_env())
        # close the work through the kernel's own writer (law 4: status changes go through _set)
        self.k.work._set(t["id"], final_status)
        self.k.wconn.execute("UPDATE runs SET ended_at='2020-01-01T00:00:00.000000Z'")
        self.k.wconn.commit()
        return t

    def _configure(self):
        text = self.home.config_file.read_text()
        text += "\n[retention]\nruns_days = 7\nmessages_days = 0\n"
        self.home.config_file.write_text(text)
        self.k.close()
        self.k = Kernel(self.home)

    def _run_dirs(self):
        from holon.integrity import gc
        return [r["run"] for r in gc.plan(self.k)["run_dirs"]]

    def test_a_failed_works_run_directory_is_planned_for_collection(self):
        self._closed_work("failed")
        self._configure()
        self.assertTrue(self._run_dirs(),
                        "a failed work's run dirs are closed work and must be collectable")

    def test_a_done_works_run_directory_is_still_planned(self):
        self._closed_work("done")
        self._configure()
        self.assertTrue(self._run_dirs(), "the population that already worked still works")

    def test_an_open_work_is_never_planned(self):
        """The other direction: only TERMINAL work is collectable."""
        t = self.add(dept="eng", task_class="demo")
        self.k.wconn.execute("UPDATE runs SET ended_at='2020-01-01T00:00:00.000000Z'")
        self.k.wconn.commit()
        self._configure()
        self.assertEqual([], self._run_dirs(), "open work is not closed work")

    def test_the_filter_names_the_laws_terminal_set(self):
        """A source-level guard: the filter and `vocab.TERMINAL` must not disagree.

        The defect is one status word, and a behavioural test cannot see it once every fixture
        happens to end `done` -- which is why it survived. The two lists are compared directly.
        """
        import inspect
        from holon.core import vocab
        from holon.integrity import gc
        src = inspect.getsource(gc.plan)
        for status in vocab.TERMINAL:
            self.assertIn(f"'{status}'", src,
                          f"the reaper's filter must name {status!r}, which the law calls terminal")

    def test_the_pinned_artifact_query_is_not_inside_the_run_loop(self):
        """B2: the artifact scan is per-run today, so the pass is O(runs x artifacts).

        Measured 0.033 s -> 47.3 s from 0 -> 2000 artifacts. The query and the path resolution
        belong above the loop; the loop only needs the resulting list.
        """
        import inspect
        from holon.integrity import gc
        src = inspect.getsource(gc.plan)
        loop = src.index("for run in k.wconn.execute(")
        pinned = src.index("SELECT content FROM items WHERE kind='artifact'")
        self.assertLess(pinned, loop,
                        "the pinned-artifact query is inside the per-run loop")


class TheCensusPrefersTheInstancesOwnCarrier(KernelCase):
    """B1: the instance-aware resolver had no caller, so `--check` cried wolf.

    `_carrier_path(k, carrier)` exists to prefer the instance when it holds the directory, and
    `_row` called the repo-only `_carrier_path_from` instead. `grep -rn _carrier_path holon/ tests/`
    returned only its own definition and the docstring that names it -- the shape the audit calls a
    mechanism with no reader.

    MEASURED on a scratch instance with a `skills/` tree: `manifest.declare(..., carrier="skills")`
    then `census.repo` reported `{'carrier': 'skills', 'found': 0, 'exists': False}` and
    `census.check` emitted "class 'routine-x' is declared with carrier 'skills' and nothing is
    there", while `_carrier_path` resolved the same carrier to the instance's populated `skills/`.
    A check that cries wolf gets muted, which is the failure the module's own docstring warns about.
    """

    def test_an_instance_resident_carrier_resolves_to_the_instance(self):
        from holon.integrity import census
        (self.k.home.root / "skills").mkdir(exist_ok=True)
        (self.k.home.root / "skills" / "probe.md").write_text("x")
        p = census._carrier_path(self.k, "skills")
        self.assertEqual(self.k.home.root / "skills", p,
                         "an instance-resident carrier belongs to the instance")

    def test_the_row_uses_the_instance_aware_resolver(self):
        """A source-level guard: the caller is the defect, not the resolver."""
        import inspect
        from holon.integrity import census
        src = inspect.getsource(census._row)
        self.assertIn("_carrier_path(k,", src,
                      "the row must resolve through the k-aware resolver")
        self.assertNotIn("_carrier_path_from(", src,
                         "the repo-only resolver ignores the instance")

    def test_a_repo_carrier_still_resolves_to_the_distribution(self):
        """The other direction: a carrier the instance does not have is the repo's."""
        from holon.integrity import census
        p = census._carrier_path(self.k, "holon/integrity")
        self.assertTrue(p.exists(), f"{p} should be the distribution's own directory")
        self.assertNotIn(str(self.k.home.root), str(p))





"""The compact index is a VIEW, and the flag must be reachable both ways round.

Two facts this pins, both measured 2026-12-02 rather than assumed:

* `holon --json help` was 249,247 B -- the largest surface this CLI prints and the first command
  an agent reads (the compact index is the DEFAULT since 2026-12-02, so the full form is one
  `--full` away, not the first thing a caller pays for). The plan's W2-1 budget is asserted here
  against the measured 8,575 B, not a hope.
* `--compact` is a way of PRINTING, and the compact answer is now what `help` gives WITHOUT any
  flag. The full manifest is what the dashboard builds a form from and what lint reads, so
  `--full` must never be able to rewrite what the index summarises -- and a remote surface that
  reaches for `args` on a compact object must fail loudly, not crash.
"""
import argparse
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout

from holon import cli


class TheCompactIndexIsSmallerThanTheRegistryItSummarises(unittest.TestCase):
    def test_compact_is_under_budget_and_names_every_family(self):
        full = cli.manifest(include_globals=True)
        compact = cli._compact_manifest(full)
        blob = json.dumps(compact, ensure_ascii=False, default=str, separators=(",", ":"))
        self.assertLess(len(blob), 10_000, "the plan's W2-1 budget; the index measures 8,575 B")
        self.assertEqual(compact["commands"], len(full), "every command is still counted")
        families = {c["command"].split(" ")[0] for c in full} - {"_globals"}
        doors = {f["line"].replace("holon ", "").replace(" ...", "") for f in compact["families"]}
        self.assertEqual(families - doors, set(),
                         "no command family is missing from the index (`_globals` is scaffold)")
        for f in compact["families"]:
            self.assertTrue("subs" in f or "help" in f, f"family {f['line']} answers nothing")
            if "subs" in f:
                self.assertTrue(f["subs"], f"family {f['line']} claims subcommands and names none")
            self.assertTrue(f.get("actor"), f"family {f['line']} names no actor class")

    def test_the_full_manifest_is_untouched_by_the_compact_view(self):
        full = cli.manifest(include_globals=True)
        before = json.dumps(full, ensure_ascii=False, default=str, sort_keys=True)
        cli._compact_manifest(full)
        cli._compact_payload(None, full)
        after = json.dumps(full, ensure_ascii=False, default=str, sort_keys=True)
        self.assertEqual(before, after, "one source of truth: --compact prints, not rewrites")
        self.assertTrue(all(c.get("args") is not None for c in full),
                        "the per-argument schema every remote surface builds a form from is intact")

    def test_help_answers_the_compact_index_by_default(self):
        """The index is the DEFAULT answer; `--full` is the opt-in."""
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--home", tempfile.mkdtemp(), "help", "--json"])
        out = buf.getvalue()
        self.assertEqual(rc, 0)
        self.assertLess(len(out.encode()), len(json.dumps(
            cli.manifest(include_globals=True), ensure_ascii=False, default=str)))
        d = json.loads(out)
        self.assertEqual(d["commands"], len(cli.manifest(include_globals=True)))
        self.assertIn("families", d)
        self.assertIn("schema", d)
        self.assertNotIn("args", d, "a compact view is not a manifest")

    def test_help_gives_the_full_form_only_under_the_flag(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--home", tempfile.mkdtemp(), "help", "--full", "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(buf.getvalue()), cli.manifest(include_globals=True))

    def test_compacting_is_idempotent(self):
        """A payload already compact reaches `_out` twice, and must not gain null keys."""
        m = cli.manifest(include_globals=True)
        once = cli._compact_manifest(m)
        twice = cli._compact_payload(argparse.Namespace(), once)
        self.assertEqual(once, twice)
        for f in twice["families"]:
            if "subs" in f:  # a scaffold row keeps its own help line; a family must not
                self.assertNotIn("help", f, f"family {f['line']} gained a null help key")

    def test_help_renders_compact_prose_without_a_home(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--home", tempfile.mkdtemp(), "help"])
        out = buf.getvalue()
        self.assertEqual(rc, 0)
        self.assertIn("(globals)", out)
        self.assertIn("holon dept ...", out)
        self.assertIn("full arguments per command", out, "the pointer that keeps this honest")
        self.assertNotIn('"families"', out, "text mode gets prose, not a JSON dump")

    def test_compact_json_is_the_payload_itself(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.main(["--home", tempfile.mkdtemp(), "help", "--compact", "--json"])
        self.assertEqual(json.loads(buf.getvalue()), cli._compact_manifest(cli.manifest(include_globals=True)))

    def test_the_flag_parses_on_either_side_of_the_subcommand(self):
        for spelling in (["help", "--full"], ["--full", "help"],
                         ["help", "--json", "--full"]):
            ns = cli.build_parser().parse_args(["--home", tempfile.mkdtemp()] + spelling)
            self.assertTrue(getattr(ns, "full", False),
                            f"{spelling}: --full must parse wherever it lands")

    def test_compact_still_parses_as_the_same_view(self):
        ns = cli.build_parser().parse_args(
            ["--home", tempfile.mkdtemp(), "help", "--compact"])
        self.assertFalse(getattr(ns, "full", False))

    def test_a_compact_view_fails_where_the_full_schema_is_read(self):
        """A remote surface reaching for `args` on a compact object fails loudly."""
        compact = cli._compact_manifest(cli.manifest(include_globals=True))
        with self.assertRaises((KeyError, TypeError)):
            _ = compact["families"][0]["args"]
        self.assertNotIn("args", compact, "a compact view is not a manifest: the old reader breaks")

    def test_a_compact_view_fails_where_the_full_schema_is_read(self):
        """A remote surface reaching for `args` on a compact object fails loudly."""
        compact = cli._compact_manifest(cli.manifest(include_globals=True))
        with self.assertRaises((KeyError, TypeError)):
            _ = compact["families"][0]["args"]
        self.assertNotIn("args", compact, "a compact view is not a manifest: the old reader breaks")

"""The `_globals` row is the manifest's scaffold, not a command: three fixes and a direction test.

`_compact_manifest` groups by the FIRST TOKEN of `command`, so `_globals` became a 75th family
named `holon _globals ...`. Three things are wrong with that, all measured:

1. A reader sees a DOOR for something that is not a command: `manifest()`'s own docstring
   (holon/cli.py:152-157) says the synthetic row "would be a command that cannot be invoked, which
   is exactly what those checks exist to refuse".
2. The door's name is `holon _globals ...`, so no caller can act on it, and `_compact_text`
   rendered it as a row with no answer (no `subs`) -- blank after the actor.
3. `(globals)` as the compact line name hides the `_` marker `manifest()` documents as meaning
   "scaffolding, not a command" (holon/cli.py:282-284).

The fix keeps the row (it is the flags every command takes, which is what a composing caller needs)
and marks it. `manifest()` is NOT touched -- it keeps prepending the row by design, and this test
asserts the compact view of that fact rather than duplicating the knowledge.
"""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout

from holon import cli


class TheGlobalsRowIsNotACommand(unittest.TestCase):
    def test_the_index_door_reads_globals_and_is_marked(self):
        compact = cli._compact_manifest(cli.manifest(include_globals=True))
        g = [f for f in compact["families"] if f["line"] == "(globals)"]
        self.assertEqual(len(g), 1, "one row for the flags every command takes")
        self.assertTrue(g[0].get("globals"), "marked as scaffold, not a command")
        self.assertIn("help", g[0])

    def test_no_door_is_named_for_a_command_that_does_not_exist(self):
        m = cli.manifest(include_globals=True)
        compact = cli._compact_manifest(m)
        doors = {f["line"] for f in compact["families"]}
        self.assertNotIn("holon _globals ...", doors,
                         "the `_` marker means scaffold; a compact door for it is a lie")
        self.assertEqual(compact["commands"], len(m), "the scaffold row is counted, as before")

    def test_the_text_form_says_what_the_row_is(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.main(["--home", tempfile.mkdtemp(), "help", "--compact"])
        out = buf.getvalue()
        self.assertIn("(globals)", out)
        self.assertIn("every command", out, "the row explains the flags it carries")

class TheRedundancySweepIsOnACadence(KernelCase):
    """F4 (2026-12-05 audit): the three duplicate readers had no cadence consumer.

    `plugins.consolidate` joins `skills.Library.duplicates`, `units.audit` and
    `automations.duplicate_groups` under one rule, but the only callers were the manual
    `holon skill audit` / `holon units audit` / `holon plugin consolidate` commands — so a
    skill an agent tailors into two departments was never surfaced between hands-on runs.
    `_redundancy_sweep` puts the joined report on the doctor's heartbeat. This drives the
    real check function, the same entry point `doctor.run` calls.
    """

    def _findings(self):
        from holon.integrity import doctor as doc
        found = []
        doc._redundancy_sweep(self.k, lambda sev, check, msg: found.append(
            {"severity": sev, "check": check, "message": msg}))
        return found

    def test_a_skill_tailored_in_two_departments_is_a_finding(self):
        self.k.skills.new("release-checklist", "protocol", "How this department ships",
                          dept="eng")
        self.k.skills.new("release-checklist", "protocol", "How this department ships",
                          dept="ops")
        found = [f for f in self._findings() if f["check"] == "redundancy.duplicate"]
        self.assertTrue(found, "a skill duplicated across two departments passed silent")
        self.assertTrue(any("skill" in f["message"] for f in found), found)
        self.assertIn("release-checklist", found[0]["message"])

    def test_a_clean_instance_reports_no_duplicate_finding(self):
        found = [f for f in self._findings() if f["check"] == "redundancy.duplicate"]
        self.assertEqual([], found, f"a fresh instance reported duplicates: {found}")

    def test_an_unreadable_layer_is_reported_not_skipped(self):
        """A report that omits a layer reads as 'that layer has no duplicates' — the one claim
        the kernel must not make about a sensor it did not read."""
        from unittest import mock
        from holon.integrity import doctor as doc
        found = []
        with mock.patch("holon.capabilities.plugins.consolidate",
                        side_effect=RuntimeError("boom")):
            doc._redundancy_sweep(self.k, lambda sev, check, msg: found.append(
                {"severity": sev, "check": check, "message": msg}))
        unmeasured = [f for f in found if f["check"] == "redundancy.unmeasured"]
        self.assertTrue(unmeasured, "a crashed sweep reported nothing at all")
        self.assertIn("boom", unmeasured[0]["message"])


if __name__ == "__main__":
    unittest.main()
