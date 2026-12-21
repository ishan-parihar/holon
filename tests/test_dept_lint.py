"""Sprint 3 Task 3.2/3.4 — dept_lint: genome JSON wrap, declarative checks.toml
(all 7 kinds, zero eval), ADR guard binding, runtime snapshot, v2 non-regression."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from holon.integrity import dept_lint


def _w(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _repo(tmp: Path, slug: str = "demo", schema: int = 3) -> Path:
    root = tmp / "ventures" / slug
    _w(root / "genome.toml",
       f'[genome]\nschema_version = {schema}\nmodules = ["core", "objective", "dept"]\n')
    _w(root / "venture.toml", f'name = "{slug}"\n')
    return root


class GenomeWrap(unittest.TestCase):
    def test_findings_wrapped_in_envelope(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = _repo(tmp)
            _w(repo / "README.md", "# demo\n")
            out = dept_lint.genome_findings(repo, "demo", "venture:demo")
            self.assertTrue(out, "expected at least one genome finding on a bare repo")
            f = out[0]
            for key in ("severity", "rule_id", "scope", "path", "objective_id",
                        "process_id", "adr_id", "message", "why", "fix_hint", "context_refs"):
                self.assertIn(key, f)
            self.assertTrue(f["rule_id"].startswith("dept.demo."))
            self.assertEqual(f["scope"], "venture:demo")

    def test_missing_genome_config_reports_absent(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "bare"
            repo.mkdir()
            out = dept_lint.genome_findings(repo, "bare", "venture:bare")
            self.assertEqual(len(out), 1)
            self.assertIn("absent", out[0]["rule_id"])


class GenomeLintCache(unittest.TestCase):
    """C-07: `_GENOME_LINT_CACHE` + stale-while-revalidate — repeat scans over
    an unchanged repo spawn ZERO extra `genome lint` subprocesses; a changed
    repo serves stale findings instantly and refreshes in the background."""

    def test_fingerprint_hit_and_swr_refresh(self):
        with tempfile.TemporaryDirectory() as td:
            repo = _repo(Path(td))
            calls = []

            def fake_run(*a, **kw):
                calls.append(1)
                return subprocess.CompletedProcess(
                    a, 0, stdout=json.dumps({"findings": []}), stderr="")

            dept_lint._GENOME_LINT_CACHE.clear()
            with mock.patch.object(dept_lint.subprocess, "run",
                                   side_effect=fake_run):
                dept_lint.genome_findings(repo, "demo", "venture:demo")
                dept_lint.genome_findings(repo, "demo", "venture:demo")
                self.assertEqual(len(calls), 1,
                                 "unchanged fingerprint must not respawn lint")
                # Mutate a lint input → this call serves stale + refreshes async.
                new_rec = repo / "objectives" / "OB-9.md"
                _w(new_rec, "---\nid: OB-9\n---\n")
                st = new_rec.stat()
                os.utime(new_rec, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))
                dept_lint.genome_findings(repo, "demo", "venture:demo")
                self.assertEqual(len(calls), 1,
                                 "stale-while-revalidate must not block the caller")
                deadline = time.time() + 10
                while len(calls) < 2 and time.time() < deadline:
                    time.sleep(0.05)
                self.assertEqual(len(calls), 2,
                                 "background refresh must recompute once")
                # Now the cache holds the NEW fingerprint: free again.
                dept_lint.genome_findings(repo, "demo", "venture:demo")
                self.assertEqual(len(calls), 2)


class ChecksToml(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)
        self.repo = _repo(self.tmp)

    def tearDown(self):
        self._td.cleanup()

    def _lint(self):
        return dept_lint.checks_toml_findings(self.repo, "demo", "venture:demo")

    def test_all_seven_kinds(self):
        _w(self.repo / "guards" / "checks.toml", """
[[checks]]
id = "readme-guard"
kind = "file_exists"
paths = ["README.md"]

[[checks]]
id = "scripts-present"
kind = "glob_nonempty"
pattern = "scripts/*.py"
min_count = 1

[[checks]]
id = "entry"
kind = "entrypoint_exists"
path = "scripts/run.py"
executable = true

[[checks]]
id = "fm"
kind = "required_frontmatter"
glob = "objectives/*.md"
fields = ["id", "state"]

[[checks]]
id = "no-secrets"
kind = "forbidden_pattern"
glob = "*.py"
regex = "sk-[A-Za-z0-9]{10,}"

[[checks]]
id = "test-ref"
kind = "test_ref_exists"
ref = "tests/test_demo.py::test_it_works"

[[checks]]
id = "obj-link"
kind = "linked_objective"
objective_id = "OB-001"
require_state = "draft"
""")
        # Satisfy every check.
        _w(self.repo / "README.md", "# demo\n")
        _w(self.repo / "scripts" / "run.py", "print('x')\n")
        (self.repo / "scripts" / "run.py").chmod(0o755)
        _w(self.repo / "objectives" / "OB-001.md",
           "---\nid: OB-001\nstate: draft\n---\n")
        _w(self.repo / "tests" / "test_demo.py", "def test_it_works():\n    pass\n")
        out = self._lint()
        self.assertEqual(out, [], f"all checks should pass: {out}")

    def test_failures_fire_with_envelope(self):
        _w(self.repo / "checks.toml", """
[[checks]]
id = "readme-guard"
kind = "file_exists"
paths = ["MISSING.md"]

[[checks]]
id = "no-secrets"
kind = "forbidden_pattern"
glob = "*.py"
regex = "sk-[A-Za-z0-9]{10,}"

[[checks]]
id = "test-ref"
kind = "test_ref_exists"
ref = "tests/test_demo.py::test_missing"
""")
        _w(self.repo / "evil.py", "KEY = 'sk-abcdefghij123'\n")
        _w(self.repo / "tests" / "test_demo.py", "def test_other():\n    pass\n")
        out = self._lint()
        rules = {f["rule_id"] for f in out}
        self.assertIn("dept.demo.check.readme-guard", rules)
        self.assertIn("dept.demo.check.no-secrets", rules)
        self.assertIn("dept.demo.check.test-ref", rules)
        f = next(x for x in out if x["rule_id"] == "dept.demo.check.readme-guard")
        self.assertEqual(f["severity"], "error")
        self.assertTrue(f["why"] and f["fix_hint"])

    def test_unknown_kind_reports_not_silent(self):
        _w(self.repo / "checks.toml", """
[[checks]]
id = "mystery"
kind = "eval_something"
""")
        out = self._lint()
        self.assertTrue(any("unknown-kind" in f["rule_id"] for f in out))

    def test_fallback_checks_toml_at_repo_root(self):
        _w(self.repo / "checks.toml", """
[[checks]]
id = "readme"
kind = "file_exists"
paths = ["README.md"]
""")
        out = self._lint()  # no README -> error via root fallback
        self.assertTrue(any(f["rule_id"] == "dept.demo.check.readme" for f in out))


class AdrGuard(unittest.TestCase):
    def test_active_adr_without_guard_or_waiver_errors(self):
        with tempfile.TemporaryDirectory() as td:
            repo = _repo(Path(td))
            _w(repo / "adrs" / "AD-001.md",
               "---\nid: AD-001\nstate: active\ntitle: A decision\n---\n")
            _w(repo / "adrs" / "AD-002.md",
               "---\nid: AD-002\nstate: active\ntitle: Guarded\nguards: tests/test_x.py::test_y\n---\n")
            _w(repo / "adrs" / "AD-003.md",
               "---\nid: AD-003\nstate: retired\ntitle: Old\n---\n")
            out = dept_lint.adr_guard_findings(repo, "demo", "venture:demo")
            adrs = {f["adr_id"] for f in out}
            self.assertEqual(adrs, {"AD-001"})
            self.assertEqual(out[0]["rule_id"], "dept.demo.adr.AD-001")


class RuntimeSnapshot(unittest.TestCase):
    def test_orphan_automation_and_unlinked_task(self):
        with tempfile.TemporaryDirectory() as td:
            repo = _repo(Path(td))
            _w(repo / "scripts" / "known.py", "print(1)\n")
            snap = {
                "adopted_automations": [{"unit": "rogue.timer"}],
                "schedules": [],
                "unlinked_tasks": [{"id": "tsk_1"}],
            }
            out = dept_lint.runtime_findings(repo, "demo", "venture:demo", snap)
            rules = {f["rule_id"] for f in out}
            self.assertIn("dept.demo.runtime.orphan-automation", rules)
            self.assertIn("dept.demo.runtime.unlinked-task-summary", rules)
            self.assertNotIn("dept.demo.runtime.unlinked-task", rules)

    def test_unlinked_tasks_roll_up_to_one_finding(self):
        """C-11: 500 unlinked tasks → ONE summary warning reporting count=500
        with a 5-id sample — never 200 truncated per-task warnings."""
        with tempfile.TemporaryDirectory() as td:
            repo = _repo(Path(td))
            snap = {"unlinked_tasks": [{"id": f"tsk_{i:04d}"} for i in range(500)]}
            out = dept_lint.runtime_findings(repo, "demo", "venture:demo", snap)
            rollups = [f for f in out
                       if f["rule_id"] == "dept.demo.runtime.unlinked-task-summary"]
            self.assertEqual(len(rollups), 1, out)
            self.assertIn("500", rollups[0]["message"])
            self.assertEqual(len(rollups[0]["context_refs"]), 5)
            self.assertEqual(rollups[0]["context_refs"][0], "tsk_0000")
            per_task = [f for f in out if f["rule_id"].endswith(".unlinked-task")]
            self.assertEqual(per_task, [])

    def test_unlinked_rollup_respects_scope_filter(self):
        with tempfile.TemporaryDirectory() as td:
            repo = _repo(Path(td))
            snap = {"unlinked_tasks": [
                {"id": "tsk_mine"},
                {"id": "tsk_theirs", "owner_scope": "venture:other"},
            ]}
            out = dept_lint.runtime_findings(repo, "demo", "venture:demo", snap)
            rollups = [f for f in out
                       if f["rule_id"] == "dept.demo.runtime.unlinked-task-summary"]
            self.assertEqual(len(rollups), 1)
            self.assertIn("1 active task", rollups[0]["message"])
            self.assertEqual(rollups[0]["context_refs"], ["tsk_mine"])

    def test_no_snapshot_no_findings(self):
        with tempfile.TemporaryDirectory() as td:
            repo = _repo(Path(td))
            self.assertEqual(dept_lint.runtime_findings(repo, "demo", "venture:demo", None), [])


class LintScope(unittest.TestCase):
    def test_scope_root_resolution(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _repo(tmp, "alpha")
            (tmp / "services" / "beta").mkdir(parents=True)
            (tmp / "holding").mkdir()
            root, slug = dept_lint.scope_root(tmp, "venture:alpha")
            self.assertEqual(slug, "alpha")
            self.assertTrue(str(root).endswith("ventures/alpha"))
            root, slug = dept_lint.scope_root(tmp, "dept:beta")
            self.assertTrue(str(root).endswith("services/beta"))
            with self.assertRaises(ValueError):
                dept_lint.scope_root(tmp, "bogus")

    def test_v2_repo_skips_v3_cleanly(self):
        """schema_version=2 repo: no OB/PR rule_ids, checks.toml still compiles."""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = _repo(tmp, "legacy", schema=2)
            _w(repo / "checks.toml", """
[[checks]]
id = "readme"
kind = "file_exists"
paths = ["README.md"]
""")
            _w(repo / "README.md", "# ok\n")
            res = dept_lint.lint_scope(tmp, "venture:legacy", run_genome=True)
            self.assertEqual(res["schema_version"], 2)
            v3_rules = [f for f in res["findings"]
                        if ".ob." in f["rule_id"] or ".pr." in f["rule_id"]]
            self.assertEqual(v3_rules, [])

    def test_lint_scope_envelope_and_counts(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = _repo(tmp, "demo")
            _w(repo / "checks.toml", """
[[checks]]
id = "readme"
kind = "file_exists"
paths = ["README.md"]
""")
            res = dept_lint.lint_scope(tmp, "venture:demo",
                                       runtime_snapshot={"adopted_automations": ["rogue"]})
            self.assertEqual(res["scope"], "venture:demo")
            self.assertIn("errors", res["counts"])
            rules = {f["rule_id"] for f in res["findings"]}
            self.assertIn("dept.demo.check.readme", rules)
            self.assertIn("dept.demo.runtime.orphan-automation", rules)


if __name__ == "__main__":
    unittest.main()
