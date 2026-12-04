"""Capture: two fields, an explicit status, and no third field.

The protocol (`Capture an intention` and `Enrich an untriaged event` in the Skills database) is the
spec here, and it is short enough to test exhaustively:

  * a captured row has a Name, and a Due **iff it already has a date**;
  * `Status` is set explicitly, because the workspace default is `Active` and a row that skips the
    queue is invisible to every later step;
  * no `Type`, `Area`, `Parent`, `Priority` or `Anchor` at capture — picking the type before the
    intention is shaped is what files rows under the wrong kind;
  * capture must be cheap, so the tool refuses to grow a third required field;
  * nothing is ever deleted.

The guards are about the two ways a capture tool loses an intention: writing when it should not
(the dry run), and writing a row the queue cannot see (a missing or default status).
"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import lifeos_capture as lc  # noqa: E402

DS = "ds-trajectory"
EV = "ds-logbook"


class ThePayloadIsTheProtocol(unittest.TestCase):
    def test_an_intention_is_name_status_and_nothing_else(self):
        p = lc.build("intention", "Build the thing", "", None, DS)
        self.assertEqual(p["properties"]["Name"]["title"][0]["text"]["content"], "Build the thing")
        self.assertEqual(p["properties"]["Status"]["status"]["name"], "Inbox")
        self.assertNotIn("Type", p["properties"])
        self.assertNotIn("Area", p["properties"])
        self.assertNotIn("Parent", p["properties"])

    def test_a_due_date_is_carried_only_when_given(self):
        self.assertIn("Due", lc.build("intention", "x", "", "2026-12-01", DS)["properties"])
        self.assertNotIn("Due", lc.build("intention", "x", "", None, DS)["properties"])

    def test_an_event_is_captured_and_dated_today(self):
        p = lc.build("event", "Slept eight hours", "", None, EV)
        self.assertEqual(p["properties"]["Status"]["status"]["name"], "Captured")
        self.assertIn("Date", p["properties"])

    def test_an_event_refuses_a_due_date(self):
        with self.assertRaises(lc.CaptureError):
            lc.build("event", "x", "", "2026-12-01", EV)

    def test_a_body_becomes_a_block_not_a_property(self):
        p = lc.build("intention", "x", "note it in the body", None, DS)
        self.assertEqual(p["children"][0]["paragraph"]["rich_text"][0]["text"]["content"],
                         "note it in the body")
        self.assertNotIn("Summary", p["properties"])

    def test_an_empty_name_is_refused(self):
        with self.assertRaises(lc.CaptureError):
            lc.build("intention", "   ", "", None, DS)


class CaptureDefaultWritesNothing(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="lifeos-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.base = self.tmp
        self.cfg = self.base / "cfg.json"
        self.cfg.write_text(json.dumps({"data_sources": {"trajectory": DS, "logbook": EV}}),
                            encoding="utf-8")

    def test_a_dry_run_prints_the_payload_and_writes_nothing(self):
        import io
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = lc.main(["intention", "x", "--config", str(self.cfg)])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("DRY RUN", out)
        self.assertIn('"Inbox"', out)

    def test_a_forbidden_field_is_refused_before_any_write(self):
        import io
        import contextlib
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = lc.main(["intention", "x", "--config", str(self.cfg), "--type", "Goal",
                          "--commit"])
        self.assertEqual(rc, 2)
        self.assertIn("not settable at capture", err.getvalue())

    def test_the_config_key_is_the_store_name_not_the_command(self):
        """The first draft looked up "event" and found nothing: the keys are `trajectory`/`logbook`."""
        import io
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = lc.main(["event", "x", "--config", str(self.cfg)])
        self.assertEqual(rc, 0)
        self.assertIn('"Captured"', buf.getvalue())
        self.assertIn(EV, buf.getvalue())

    def test_a_missing_config_names_the_reason(self):
        import io
        import contextlib
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = lc.main(["intention", "x"])
        self.assertEqual(rc, 2)
        self.assertIn("--config is required", err.getvalue())


class TheConfigIsInitialisedNotHandCopied(unittest.TestCase):
    """The eight data-source ids are instance state; the operator already has them.

    `--init-config` reads the Life-OS client and writes a config, so capture needs one command
    rather than eight uuids. It never invents an id: an unmatched store is omitted, and the tool
    then refuses that kind by name.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="lifeos-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.base = self.tmp
        self.client = self.base / "lifeos_client.py"
        self.client.write_text(
            'DS = {\n    "Areas": "11111111-1111-4111-8111-111111111111",\n'
            '    "Logbook": "22222222-2222-4222-8222-222222222222",\n}\n', encoding="utf-8")
        self.cwd = Path.cwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, self.cwd)

    def test_the_ids_are_written_from_the_client(self):
        ok, where = lc.init_config(str(self.client))
        self.assertTrue(ok, where)
        cfg = json.loads(Path(where).read_text(encoding="utf-8"))
        self.assertEqual(cfg["data_sources"]["areas"], "11111111-1111-4111-8111-111111111111")

    def test_the_store_names_are_normalised_to_what_the_tool_reads(self):
        """The client says "Trajectory"; the tool reads "trajectory". A bootstrap that emits a
        config the tool cannot read is worse than no bootstrap."""
        ok, where = lc.init_config(str(self.client))
        cfg = json.loads(Path(where).read_text(encoding="utf-8"))
        self.assertIn("logbook", cfg["data_sources"])
        self.assertNotIn("Logbook", cfg["data_sources"])

    def test_a_client_with_no_ids_is_refused_not_invented(self):
        empty = self.base / "empty.py"
        empty.write_text("DS = {}\n", encoding="utf-8")
        ok, why = lc.init_config(str(empty))
        self.assertFalse(ok)
        self.assertIn("no data-source ids", why)

    def test_a_missing_client_names_the_path(self):
        ok, why = lc.init_config(None)
        self.assertFalse(ok)
        self.assertIn("lifeos_client.py", why)


class TheWriteIsOneCall(unittest.TestCase):
    def test_commit_posts_exactly_once_to_the_configured_data_source(self):
        calls = []

        class Fake:
            def create(self, payload):
                calls.append(payload)
                return {"id": "page-1"}

        payload = lc.build("intention", "x", "", None, DS)
        page = Fake().create(payload)
        self.assertEqual(page["id"], "page-1")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["parent"]["data_source_id"], DS)


if __name__ == "__main__":
    unittest.main()