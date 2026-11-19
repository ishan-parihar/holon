"""Guards from the 2026-11-15 red-team pass: the four places the layer could lie about itself.

Each test here is the falsifier for one finding, written so it fails on the defect rather than on a
proxy for it. They live in their own file because they cross module boundaries (`rules`, `integrity`,
`bylaws.units`, `integrity.gc`) and belong to no single suite.

  1. a record file the parser cannot read must be COUNTED, not dropped -- the denominator is the
     number every other claim in the report is a ratio over
  2. `falsifies=` must be read, or a rule registered against the wrong record is undetectable
  3. `closure` and `impact` must take the same shape for the same parameter name
  4. the UTC stamper must convert, or a local datetime is written labelled `Z`
"""

import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.bylaws import units
from holon.integrity import gc, integrity, rules


class TheDenominatorIsTheCorpus(unittest.TestCase):
    """Finding 1: 13 of 121 record files carried lowercase `id:` and were dropped in silence."""

    def test_a_lowercase_id_field_still_parses(self):
        r = rules.parse_record('---\nid: X-RG-001\nTitle: "t"\nCheck: prose\n---\n', "p")
        self.assertIsNotNone(r, "a lowercase `id:` is the same field")
        self.assertEqual(r.id, "X-RG-001")

    def test_a_record_file_that_parses_to_nothing_is_collected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            dec = root / "capabilities" / "demo" / "decisions"
            dec.mkdir(parents=True)
            # a record by filename convention whose id field is malformed -> a broken record
            (dec / "X-RG-002-broken.md").write_text("---\nId X-RG-002\nCheck: prose\n---\n")
            (dec / "X-RG-003.md").write_text("---\nID: X-RG-003\nCheck: prose\n---\n")
            got = rules.records(root)
            self.assertEqual([r.id for r in got], ["X-RG-003"])
            self.assertEqual(len(rules.UNPARSED), 1,
                             "the file that did not parse is named, not dropped")
            self.assertTrue(rules.UNPARSED[0].endswith("X-RG-002-broken.md"))

    def test_a_body_check_line_does_not_bind_the_record(self):
        """A record whose frontmatter closes must never take a `Check:` from its body.

        The old fence regex was `^---\\n(.*?)\\n---\\n`. On CRLF bytes it did not match, the fallback
        head became the WHOLE FILE, and the record bound to a `Check:` that lived in its body --
        measured 2026-11-15: the CRLF file parsed with `check='crm.consumer_symlinks_resolve'` and
        the same bytes with LF endings parsed with `check=None`. The body is prose, not declaration.
        """
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            dec = root / "capabilities" / "demo" / "decisions"
            dec.mkdir(parents=True)
            (dec / "X-RG-010.md").write_bytes(
                b"---\r\nid: X-RG-010\r\ntitle: t\r\n---\r\n\r\nCheck: demo.a_rule\r\n")
            recs = rules.records(root)
            self.assertEqual([r.id for r in recs], ["X-RG-010"], "the CRLF record parses")
            self.assertIsNone(recs[0].check, "the body's Check: must not bind the record")

    def test_a_bom_and_a_leading_blank_do_not_swallow_a_record(self):
        """A record behind a BOM or a blank line must still be read, not silently dropped."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            dec = root / "capabilities" / "demo" / "decisions"
            dec.mkdir(parents=True)
            (dec / "X-RG-011.md").write_bytes(
                b"\xef\xbb\xbf---\nid: X-RG-011\nCheck: prose\n---\n")
            (dec / "X-RG-012.md").write_text("\n---\nid: X-RG-012\nCheck: prose\n---\n")
            self.assertEqual([r.id for r in rules.records(root)], ["X-RG-011", "X-RG-012"])
            self.assertEqual(rules.UNPARSED, [])

    def test_a_note_that_mentions_an_id_is_not_a_record(self):
        """A prose page whose sentence contains `id: AD-901` must not enter the corpus."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            dec = root / "capabilities" / "demo" / "decisions"
            dec.mkdir(parents=True)
            (dec / "notes.md").write_text(
                "---\ntitle: notes\n---\n\nThe next identifier will be `id: AD-901`.\n")
            (dec / "index.md").write_text(
                "---\ntitle: \"CRM decisions index\"\nstatus: active\n---\n\nNothing here.\n")
            (dec / "X-RG-013.md").write_text("---\nid: X-RG-013\nCheck: prose\n---\n")
            self.assertEqual([r.id for r in rules.records(root)], ["X-RG-013"])
            self.assertEqual(rules.UNPARSED, [],
                             "a note beside the records is neither a record nor a broken one")

    def test_an_index_beside_the_records_is_not_a_broken_record(self):
        """A README in `decisions/` must not page anyone.

        The first version of `UNPARSED` flagged every unparsed `.md` in these directories, so one
        index file made the daily gate exit 1 for documentation. Measured on a scratch home: "0 of 1
        records enforced ... 1 unparsed", exit 1. The discriminator is the frontmatter block: a file
        that never tried to be a record is not one.
        """
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            dec = root / "capabilities" / "demo" / "decisions"
            dec.mkdir(parents=True)
            (dec / "README.md").write_text("# Decisions\n\nNothing here is a record.\n")
            (dec / "X-RG-003.md").write_text("---\nID: X-RG-003\nCheck: prose\n---\n")
            self.assertEqual([r.id for r in rules.records(root)], ["X-RG-003"])
            self.assertEqual(rules.UNPARSED, [],
                             "a markdown file with no frontmatter is not a record attempt")

    def test_a_record_whose_id_does_not_parse_still_gates(self):
        """The case the counter exists for, and the one the README exemption must not swallow."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            dec = root / "capabilities" / "demo" / "decisions"
            dec.mkdir(parents=True)
            (dec / "broken.md").write_text("---\nId X-RG-004\nCheck: prose\n---\n")
            self.assertEqual(rules.records(root), [])
            self.assertEqual(len(rules.UNPARSED), 1)

    def test_the_live_corpus_reports_the_files_it_could_not_read(self):
        home = Path(os.environ.get("HOLON_TEST_INSTANCE", "/tmp/holon-test-instance"))
        if not (home / "capabilities").is_dir():
            self.skipTest("no instance on this machine")
        parsed = rules.records(home)
        total = len(parsed) + len(rules.UNPARSED)
        self.assertEqual(len(rules.UNPARSED), 0,
                         f"the corpus has {len(rules.UNPARSED)} file(s) that parse to nothing; "
                         "they are not counted as records, so the ratio lies")
        self.assertEqual(len(parsed), total)


class FalsifiesIsAnAssertion(unittest.TestCase):
    """Finding 3: two writes, zero reads -- the field could not catch a mis-registered rule."""

    def test_a_rule_naming_another_record_is_drifted(self):
        @rules.rule("audit.demo_for_another", falsifies="X-AD-999")
        def _r(k):
            """two plus two is four."""
            return []
        try:
            rec = rules.Record(id="X-RG-001", title="t", check="audit.demo_for_another",
                               falsified_by="two plus two is four", path="p", kind="RG")
            res = integrity._run_one(rec, None)
            self.assertEqual(res.state, "DRIFTED",
                             "the rule claims a different record than the one it guards")
            self.assertIn("x-ad-999", res.detail.lower(),
                          "the detail names the record the rule actually claims")
        finally:
            rules._REGISTRY.pop("audit.demo_for_another", None)
            rules._SOURCES.pop("audit.demo_for_another", None)

    def test_a_rule_naming_its_own_record_is_not_drifted_by_the_claim(self):
        @rules.rule("audit.demo_own", falsifies="X-RG-001")
        def _r(k):
            """two plus two is four."""
            return []
        try:
            rec = rules.Record(id="X-RG-001", title="t", check="audit.demo_own",
                               falsified_by="two plus two is four", path="p", kind="RG")
            self.assertEqual(integrity._run_one(rec, None).state, "HOLDS")
        finally:
            rules._REGISTRY.pop("audit.demo_own", None)
            rules._SOURCES.pop("audit.demo_own", None)

    def test_an_empty_id_does_not_mint_the_next_line(self):
        """`id:` with no value must be a defect, not a record named after whatever follows."""
        self.assertIsNone(rules.parse_record("---\nid:\ntitle: t\n---\n", "p"),
                          "an empty value must not run into the next line")

    def test_a_quoted_or_commented_id_is_cleaned(self):
        for raw, want in (("'X-AD-333'", "X-AD-333"),
                          ("X-AD-444 # minted 2026-11-15", "X-AD-444"),
                          ('"X-AD-1"', "X-AD-1")):
            self.assertEqual(rules._clean_id(raw), want, raw)

    def test_a_falsifier_written_as_a_sentence_still_names_its_record(self):
        """A prose falsifier is a claim like any other; failing to read it is a false DRIFTED."""
        self.assertEqual(rules.ID_IN_PROSE_RE.findall("guards CP-RG-008 only"), ["CP-RG-008"])

    def test_the_directory_name_is_the_declaration(self):
        """`decisions/` holds decisions; a documentation page beside them is not one.

        Four discriminators were tried before this one and each was a proxy that failed on an adjacent
        shape: "starts with `---`" (an index page with a block paged the gate), "the block declares an
        id/Check/Falsified-by" (a record whose fence will not parse declares nothing and VANISHED, and a
        README quoting a record in a code fence declared one and paged the gate), and a 4000-character
        raw-text scan (a record whose fields sit past the window vanished). The name is the one property
        the corpus actually has.
        """
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            dec = root / "capabilities" / "demo" / "decisions"
            dec.mkdir(parents=True)
            # documentation, in every shape a reader would write it
            (dec / "README.md").write_text("---\ntitle: idx\nstatus: active\n---\n")
            (dec / "notes.md").write_text("# n\n\n```\n---\nid: X-RG-1\nCheck: prose\n---\n```\n")
            # records, including the three shapes that used to vanish
            (dec / "X-RG-002.md").write_text("---\nid: X-RG-002\nCheck: prose\n---\n")
            (dec / "unclosed.md").write_text("---\nid: X-RG-003\nCheck: prose\nbody\n")
            (dec / "far.md").write_text(
                "---\ntitle: f\n" + "x" * 4200 + "\n...\nid: X-RG-004\nCheck: prose\n")
            (dec / "empty.md").write_text("---\n\n---\nbody\n")
            self.assertEqual([r.id for r in rules.records(root)], ["X-RG-002"])
            self.assertEqual({Path(p).name for p in rules.UNPARSED},
                             {"unclosed.md", "far.md", "empty.md"},
                             "every non-documentation file either parses or gates -- none vanishes")
            self.assertNotIn("README.md", [Path(p).name for p in rules.UNPARSED],
                             "a documentation page does not page the gate")

    def test_an_empty_id_does_not_mint_the_next_line(self):
        """`id:` with no value must be a defect, not a record named after whatever follows."""
        self.assertIsNone(rules.parse_record("---\nid:\ntitle: t\n---\n", "p"),
                          "an empty value must not run into the next line")

    def test_a_quoted_or_commented_id_is_cleaned(self):
        for raw, want in (("'X-AD-333'", "X-AD-333"),
                          ("X-AD-444 # minted 2026-11-15", "X-AD-444"),
                          ('"X-AD-1"', "X-AD-1")):
            self.assertEqual(rules._clean_id(raw), want, raw)

    def test_a_falsifier_written_as_a_sentence_still_names_its_record(self):
        """A prose falsifier is a claim like any other; failing to read it is a false DRIFTED."""
        self.assertEqual(rules.ID_IN_PROSE_RE.findall("guards CP-RG-008 only"), ["CP-RG-008"])


class OneNameOneShape(unittest.TestCase):
    """Finding 9: `closure` wanted the consumes map, `impact` wanted the graph."""

    def test_a_raw_consumes_map_is_refused_loudly(self):
        with self.assertRaises(ValueError) as cm:
            units.closure(None, "a", {"a": ["b"]})
        self.assertIn("graph", str(cm.exception))

    def test_the_graph_is_walked_dependencies_first(self):
        g = {"consumes": {"a": ["b"], "b": ["c"]}, "used_by": {"c": ["b"], "b": ["a"]}}
        # `_walk` is post-order: the deepest node is emitted first. For `closure` that is the
        # documented "dependencies first" (the substrate before the thing built on it). For `impact`
        # the same walk over `used_by` yields the most distant consumer first, which is a legitimate
        # order for a list whose readers test membership -- so the assertion is the set, not the
        # sequence, and only `closure` has a documented order worth pinning.
        self.assertEqual(units.closure(None, "a", g), ["c", "b", "a"])
        self.assertEqual(sorted(units.impact(None, "c", g)), ["a", "b"])


class TheStamperConverts(unittest.TestCase):
    """Finding 27: `gc._iso` was the one copy of three that omitted `astimezone`."""

    def test_a_local_aware_datetime_is_written_as_utc(self):
        ist = timezone(timedelta(hours=5, minutes=30))
        got = gc._iso(datetime(2026, 1, 1, 12, 0, tzinfo=ist))
        self.assertEqual(got, "2026-01-01T06:30:00.000000Z")
        self.assertTrue(got.endswith("Z"))


class TheDoctorPrintsEachProblemOnce(unittest.TestCase):
    """The text arm printed the whole problem list and then the broken subset again.

    Measured on a scratch home with one dead route: `bylaws.command` appeared on two identical lines, so
    the gate's most important row was the one a reader had learned to skip. The fix prints `_broken`
    once and `_backlog` once, and this asserts the property rather than the layout.
    """

    MANIFEST = """slug = "demo"
owner = "platform-ops"
pool_of = ["platform-ops"]
scope = "org"
roots = ["{root}/capabilities/demo/brick"]
category = "utility"
tier = 1
charter = "a scratch unit"

[[services]]
id = "dead-route"
command = "/nonexistent/binary --flag"
effect = "read"
"""

    def test_a_dead_route_is_printed_once(self):
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "bylaws" / "units").mkdir(parents=True)
            (root / "capabilities" / "demo" / "brick" / "bin").mkdir(parents=True)
            (root / "bylaws" / "units" / "demo.toml").write_text(
                self.MANIFEST.format(root=root))
            env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
            r = subprocess.run(
                [sys.executable, "-m", "holon", "--home", str(root), "capability", "doctor"],
                capture_output=True, text=True, env=env, timeout=120)
            self.assertEqual(r.returncode, 1, "a dead route is a broken problem and must gate")
            lines = [l for l in r.stdout.splitlines() if "bylaws.command" in l]
            self.assertEqual(len(lines), 1,
                             f"the dead route printed {len(lines)} times:\n" + r.stdout)
            # and the backlog, which is printed in full and then summarised, must not be doubled either
            summary = [l for l in r.stdout.splitlines() if l.strip().startswith("backlog (")]
            self.assertLessEqual(len(summary), 1, f"the backlog summary printed twice:\n" + r.stdout)


class TheUsageErrorKeepsTheJsonContract(unittest.TestCase):
    """A usage error must answer in the format the caller asked for.

    argparse writes its usage error to stderr and exits 2 whatever the output format, so a caller
    that asked for `--json` and parses stdout got an EMPTY STRING for the entire error class: a bad
    enum, a missing positional, an unknown flag, an unknown subcommand. It had to know to fall back
    to prose. Measured before the fix: `--json status --bogus` -> exit 2, stdout empty.

    Three assertions, because each is a separate way the contract can break: the JSON parses, it
    names the failure, and the exit code an agent branches on is unchanged. The last one is why this
    is not just "print something on stdout".
    """

    def _run(self, *argv):
        from holon import cli
        import io
        from contextlib import redirect_stdout, redirect_stderr
        out, err = io.StringIO(), io.StringIO()
        code = None
        with redirect_stdout(out), redirect_stderr(err):
            try:
                cli.main(["--home", "/nonexistent-holon-home-for-a-usage-error", *argv])
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def test_an_unknown_flag_under_json_answers_json(self):
        code, out, _ = self._run("--json", "status", "--bogus")
        self.assertEqual(code, 2, "the usage-error exit code must stay 2 whatever the format")
        payload = json.loads(out)          # the defect: this raised on an empty string
        self.assertEqual(payload["error"], "usage")
        self.assertIn("bogus", payload["message"])

    def test_plain_text_is_unchanged(self):
        # the same call without --json must not start printing to stdout, or a caller that reads
        # prose would find a JSON blob where a usage line used to be
        code, out, err = self._run("status", "--bogus")
        self.assertEqual(code, 2)
        self.assertEqual(out, "", "a non-JSON usage error must not write to stdout")
        self.assertIn("usage:", err)

    def test_an_unknown_subcommand_under_json_answers_json(self):
        code, out, _ = self._run("--json", "nosuchcommand")
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"], "usage")


class TheDueDateIsRefusedWhenItIsNotOne(unittest.TestCase):
    """`--due` must not accept a value that reads as a deadline and is not one.

    Measured 2026-11-15: `task add ... --due not-a-date` exited 0 and stored the string. The flag
    was a bare `arg("--due")` with no validation and no help, so the value landed in the work row
    and rendered by `task list` as if it were a date. Nothing compares `due` yet -- there is no
    `ORDER BY due` anywhere -- which is why the acceptance was silent rather than wrong.

    Asserted at the parse boundary, on the error text: an agent that typed a date-shaped value needs
    to be told the FORMAT, not that the argument was invalid.
    """

    def test_a_date_shaped_value_that_is_not_a_date_is_refused(self):
        from holon.cli import _due
        import argparse as ap
        with self.assertRaises(ap.ArgumentTypeError) as caught:
            _due("not-a-date")
        self.assertIn("ISO-8601", str(caught.exception),
                      "the refusal must name the accepted format, or a caller cannot correct it")

    def test_the_shapes_a_reader_would_type_are_accepted(self):
        from holon.cli import _due
        for good in ("2026-12-01", "2026-12-01T09:30:00", "2026-12-01T09:30:00+00:00"):
            self.assertEqual(_due(good), good, f"{good} is ISO-8601 and must be accepted")


if __name__ == "__main__":
    unittest.main()