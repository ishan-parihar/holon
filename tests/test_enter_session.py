"""Sprint 6 Task 6.2 — `holon enter <driver>` governed session wrapper.

A fake harness (a stdlib script, zero LLM) is launched through the REAL
`holon enter` path: session artifacts land under `var/sessions/` (never the
repo), `HOLON_*` env reaches the child, `sessions.jsonl` is appended, an
allowed in-scope write passes clean (no false `deny:empty`), and a denied-path
tamper is quarantined + byte-reverted by `enforce_guardrail_snapshot`.
`--dry-run` resolves argv/env without writing or spawning; `--print-brief`
prints the compiled brief. Law 2: zero harness names under `holon/`.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from holon.cli import main as cli_main
from holon.execution import session as sessions
from holon.planes.platform.topology_scaffold import init_workspace, scaffold_venture

REPO = Path(__file__).resolve().parents[1]

FAKE_HARNESS = """#!/usr/bin/env python3
import os, sys, pathlib, json
out = {"argv": sys.argv[1:], "env": {k: os.environ.get(k) for k in
       ("HOLON_HOME","HOLON_SESSION_ID","HOLON_ACTOR_ALTITUDE","HOLON_DEPT",
        "HOLON_PROCESS","HOLON_BRIEF_PATH","HOLON_POLICY_PATH") if k in os.environ}}
pathlib.Path(os.environ["HOLON_SESSION_ID"] + ".child.json").write_text(
    json.dumps(out))
wd = os.getcwd()
mode = os.environ.get("FAKE_MODE", "clean")
pathlib.Path(wd, "var/tmp").mkdir(parents=True, exist_ok=True)
pathlib.Path(wd, "var/tmp/session-note.txt").write_text("allowed write")
if mode == "tamper":
    pathlib.Path(wd, "guards/checks.toml").write_text("TAMPERED")
    pathlib.Path(wd, "guards/evil.py").write_text("x = 1")
sys.exit(int(os.environ.get("FAKE_EXIT", "0")))
"""


def _w(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class EnterSession(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        root = Path(self._td.name)
        self.home = root / "home"
        self.bin = root / "fakeharness"
        init_workspace(self.home, init_git=False)
        scaffold_venture(self.home, "oss-growth", init_git=False)
        v = self.home / "ventures" / "oss-growth"
        _w(v / "genome.toml", '[genome]\nschema_version = 3\nmodules = ["core"]\n')
        _w(v / "guards" / "checks.toml", "original checks\n")
        _w(v / "scripts" / "scan.py", "print('scan')\n")
        _w(v / "processes" / "PR-003.md",
           "---\nid: PR-003\nkind: process\nstate: active\ntitle: Guard cron writes\n"
           "mode: deterministic\nentrypoint: scripts/scan.py\n---\nBody.\n")
        self.bin.write_text(FAKE_HARNESS)
        self.bin.chmod(self.bin.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        drv = self.home / "config" / "drivers"
        drv.mkdir(parents=True, exist_ok=True)
        _w(drv / "fake.toml",
           'name = "fake"\ncommand = "true"\nresult = "stdout-json"\n\n'
           "[interactive]\n"
           f'command = "{self.bin} {{brief_path}} {{session_dir}}"\n'
           'brief_mode = "file"\n')

    def tearDown(self):
        self._td.cleanup()

    def _enter(self, *extra):
        home_dir = self.home
        return cli_main(["--home", str(home_dir), "enter", "fake", *extra])

    def test_dry_run_writes_nothing(self):
        before = set((self.home / "var" / "sessions").rglob("*")) \
            if (self.home / "var" / "sessions").exists() else set()
        rc = self._enter("--altitude", "employee", "--dept", "oss-growth",
                         "--process", "PR-003", "--dry-run")
        self.assertEqual(rc, 0)
        after = set((self.home / "var" / "sessions").rglob("*")) \
            if (self.home / "var" / "sessions").exists() else set()
        self.assertEqual(before, after)  # dry-run persists nothing

    def test_plan_enter_resolves_argv_env_scope(self):
        plan = sessions.plan_enter(
            self.home, "fake", altitude="employee", dept="oss-growth",
            process="PR-003", cwd=os.fspath(self.home))
        self.assertEqual(plan.altitude, "employee")
        self.assertEqual(plan.scope, "venture:oss-growth")
        self.assertEqual(plan.process_id, "PR-003")
        self.assertEqual(plan.workdir, self.home / "ventures" / "oss-growth")
        self.assertEqual(plan.guard_root, self.home / "ventures" / "oss-growth")
        self.assertEqual(plan.brief_mode, "file")
        self.assertIn("BRIEF.md", plan.argv[1])
        self.assertEqual(plan.env["HOLON_ACTOR_ALTITUDE"], "employee")
        self.assertEqual(plan.env["HOLON_PROCESS"], "PR-003")
        self.assertEqual(plan.env["HOLON_DEPT"], "oss-growth")
        self.assertTrue(plan.env["HOLON_SESSION_ID"].startswith("ses_"))
        rep = sessions.dry_run_report(plan)
        self.assertIn("argv", rep)
        self.assertGreater(rep["brief_chars"], 0)

    def test_real_session_artifacts_env_and_log(self):
        rc = self._enter("--altitude", "employee", "--dept", "oss-growth",
                         "--process", "PR-003")
        self.assertEqual(rc, 0)
        sdir = self.home / "var" / "sessions"
        sessions_dirs = [p for p in sdir.iterdir() if p.is_dir()]
        self.assertEqual(len(sessions_dirs), 1)
        sd = sessions_dirs[0]
        for name in ("BRIEF.md", "brief.json", "policy.json", "session.json"):
            self.assertTrue((sd / name).is_file(), name)
        # artifacts live under var/sessions — NEVER inside the venture repo
        self.assertFalse((self.home / "ventures" / "oss-growth" / "BRIEF.md").exists())
        brief_json = json.loads((sd / "brief.json").read_text())
        self.assertEqual(brief_json["altitude"], "employee")
        policy = json.loads((sd / "policy.json").read_text())
        self.assertIn("**/guards/**", policy["denied_write_globs"])
        self.assertTrue(policy["enforce_guardrail"])
        # the child saw the governed env — the fake harness drops its report at
        # <session_id>.child.json in its cwd (the venture repo); verified in
        # test_child_env_reaches_harness.
        rec = json.loads((sd / "session.json").read_text())
        self.assertEqual(rec["exit_code"], 0)
        self.assertEqual(rec["driver"], "fake")
        self.assertEqual(rec["altitude"], "employee")
        self.assertEqual(rec["guardrail_breaches"], [])
        log = (self.home / "var" / "sessions" / "sessions.jsonl").read_text().strip()
        rows = [json.loads(l) for l in log.splitlines()]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["session_id"], rec["session_id"])
        # allowed write inside the repo stayed (no false deny:empty breach)
        self.assertTrue((self.home / "ventures" / "oss-growth" / "var/tmp/session-note.txt").is_file())

    def test_child_env_reaches_harness(self):
        # The fake harness records the HOLON_* env it saw; locate its report
        # under the venture repo (its cwd) — session_id is in the filename.
        rc = self._enter("--altitude", "hod", "--dept", "oss-growth")
        self.assertEqual(rc, 0)
        repo = self.home / "ventures" / "oss-growth"
        reports = list(repo.glob("ses_*.child.json"))
        self.assertEqual(len(reports), 1)
        seen = json.loads(reports[0].read_text())
        self.assertEqual(seen["env"]["HOLON_ACTOR_ALTITUDE"], "hod")
        self.assertEqual(seen["env"]["HOLON_DEPT"], "oss-growth")
        self.assertIn("BRIEF.md", seen["argv"][0])
        reports[0].unlink()

    def test_denied_write_quarantined_and_byte_reverted(self):
        os.environ["FAKE_MODE"] = "tamper"
        try:
            rc = self._enter("--altitude", "employee", "--dept", "oss-growth",
                             "--process", "PR-003")
        finally:
            os.environ.pop("FAKE_MODE", None)
        # child exited 0 but breaches fail the session answer
        self.assertEqual(rc, 3)
        guard = self.home / "ventures" / "oss-growth" / "guards"
        self.assertEqual((guard / "checks.toml").read_text(), "original checks\n")
        self.assertFalse((guard / "evil.py").exists())
        sd = next(p for p in (self.home / "var" / "sessions").iterdir() if p.is_dir())
        breach_dir = next((sd / "quarantine").iterdir())
        self.assertTrue((breach_dir / "created" / "guards" / "evil.py").is_file())
        self.assertTrue((breach_dir / "breach.json").is_file())
        rec = json.loads((sd / "session.json").read_text())
        rules = {b["rule"] for b in rec["guardrail_breaches"]}
        self.assertTrue(any("guards" in r for r in rules))

    def test_print_brief_exits_zero(self):
        rc = self._enter("--altitude", "ceo", "--print-brief")
        self.assertEqual(rc, 0)

    def test_unknown_driver_clean_error(self):
        home_dir = self.home
        rc = cli_main(["--home", str(home_dir), "enter", "nosuchdriver"])
        self.assertEqual(rc, 2)

    def test_law2_zero_harness_names_under_holon(self):
        names = ("hermes", "devin", "jcode", "antigravity", "codex")
        hits = []
        for p in (REPO / "holon").rglob("*"):
            # vendor/genome.py is the published upstream genome blob — the one
            # sanctioned carve-out the sprint's Law-2 grep also excludes.
            if p.is_file() and "__pycache__" not in p.parts \
                    and "vendor" not in p.parts \
                    and p.suffix in (".py", ".toml", ".md"):
                try:
                    text = p.read_text(encoding="utf-8", errors="ignore").lower()
                except OSError:
                    continue
                for n in names:
                    if n in text:
                        hits.append(f"{p.relative_to(REPO)}:{n}")
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
