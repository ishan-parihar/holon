"""Schema-skew resilience: read-only diagnostics survive `SchemaBehind`; writes stay refused.

MEASURED LIVE (the 2026-12-07 estate-integrity consolidation, M-MEASUREMENTS §5): a checkout
one migration ahead of the instance DB made EVERY `holon` command refuse — `doctor`, `status`,
`schedule list`, `dept list`, `task show`, `lint`, `automation list` included — because
`Kernel.__init__` raises `SchemaBehind` on any writable open and the read surfaces were never
given the read-only door `doctor` already had. Health visibility went blind at exactly the
moment it was needed (a migration lag).

The rule this file guards has three parts:

1. a READ-ONLY diagnostic command opens `mode=ro` and answers against a behind schema;
2. the same command emits `db.schema_behind` through `holon doctor` so the skew is a finding,
   not silence;
3. every WRITABLE command still refuses — the R7 gate is untouched for the paths that write.
"""
from __future__ import annotations

import contextlib
import io
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from holon import cli
from holon.core import db
from holon.core.paths import Home
from holon.execution.service import Kernel

from tests.helpers import KernelCase


def _cli(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = cli.main(list(args))
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else 0
    return rc, out.getvalue(), err.getvalue()


def _behind():
    """Patch `migration_files` so every database reports one pending migration."""
    real = db.migration_files
    shipped = {name: list(real(name)) for name in ("work", "memory")}

    def files(db_name):
        fake = types.SimpleNamespace(name="9999_pending.sql", read_text=lambda: "SELECT 1;")
        base = shipped.get(db_name) or list(real(db_name))
        return list(base) + [fake]

    return mock.patch.object(db, "migration_files", side_effect=files)


class ReadOnlyDiagnosticsSurviveSchemaBehind(KernelCase):
    """A scratch instance, then its DB falls one migration behind the checkout."""

    def setUp(self):
        super().setUp()
        self.k.close()                      # the fixture's writable kernel did its setup
        self._patch = _behind()
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def test_a_writable_kernel_still_refuses(self):
        with self.assertRaises(db.SchemaBehind):
            Kernel(self.home, actor="chair")

    def test_a_readonly_kernel_opens_the_behind_database(self):
        k = Kernel(self.home, actor="chair", readonly=True)
        try:
            self.assertIsNotNone(k.wconn)
        finally:
            k.close()

    def test_doctor_reports_db_schema_behind(self):
        from holon.integrity import doctor
        k = Kernel(self.home, actor="chair", readonly=True)
        try:
            findings = doctor.run(k)
        finally:
            k.close()
        hits = [f for f in findings if f["check"] == "db.schema_behind"]
        self.assertTrue(hits, "doctor must name the skew, not go blind")
        self.assertIn("holon migrate", hits[0]["message"])

    def test_read_only_commands_answer_against_the_behind_schema(self):
        base = ["--home", str(self.home.root)]
        for argv in (["status"], ["dept", "list"], ["schedule", "list"],
                     ["task", "list"], ["automation", "list"], ["plan", "queue"],
                     ["emp", "list"], ["operation", "list"]):
            rc, out, err = _cli(*(base + argv))
            self.assertNotIn("SchemaBehind", err,
                             f"`holon {' '.join(argv)}` must not refuse on a behind schema")
            self.assertEqual(rc, 0, f"`holon {' '.join(argv)}` rc={rc}: {err[:300]}")

    def test_lint_runs_against_the_behind_schema(self):
        rc, out, err = _cli("--home", str(self.home.root), "lint")
        self.assertNotIn("SchemaBehind", err)
        self.assertIn("error", out.lower(), "lint must actually run, not refuse")

    def test_doctor_cli_survives_and_names_the_finding(self):
        rc, out, err = _cli("--home", str(self.home.root), "doctor")
        self.assertNotIn("SchemaBehind", err)
        self.assertIn("db.schema_behind", out + err)

    def test_a_writable_command_still_refuses(self):
        rc, _out, err = _cli("--home", str(self.home.root), "operation", "add", "nightly",
                             "--intent", "do the thing", "--dept", "eng",
                             "--cron", "0 3 * * *", "--command", "echo hi")
        self.assertNotEqual(rc, 0, "a write must still fail closed on a behind schema")
        self.assertIn("SchemaBehind", err)


class ANewerSchemaStillRefusesEvenReadOnly(unittest.TestCase):
    """`check_known` is the OTHER direction and must keep firing for read-only opens too:
    reading a schema this checkout does not know is how a migration gets misread."""

    def test_a_readonly_kernel_refuses_a_newer_database(self):
        tmp = Path(tempfile.mkdtemp(prefix="holon-newer-"))
        try:
            home = Home(tmp / "home")
            home.root.mkdir(parents=True)
            home.config_file.write_text("")
            k = Kernel(home, actor="chair")
            k.wconn.close()
            k.mconn.close()
            # stamp a migration name this checkout does not ship
            for conn in (db.connect(home.work_db), db.connect(home.memory_db)):
                conn.execute("INSERT INTO schema_migrations(name, applied_at, checksum) "
                             "VALUES ('9999_from_the_future.sql','x','y')")
                conn.commit()
                conn.close()
            with self.assertRaises(RuntimeError) as cm:
                Kernel(home, actor="chair", readonly=True)
            self.assertIn("newer Holon", str(cm.exception))
        finally:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
