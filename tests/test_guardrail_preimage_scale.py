"""C-13 — the guardrail wall's scale bomb, symlink loop, and timeout/lease seam.

Measured live: `guardrail_preimage` + `_snapshot` walked EVERY file under the
workdir — `.git` objects, `var/`, `node_modules`, venvs — calling the glob
matcher on each, twice per run (pre + post). On a 10k-file venture that was
seconds of stat per dispatch for a denied surface of a few dozen files.

These tests pin the four properties the fix must keep while making it cheap:

* the git fast path enumerates through `git ls-files` (tracked + untracked +
  ignored) and still sees 100% of the denied surface — including a denied file
  inside a GITIGNORED directory and `.git/hooks`;
* the preimage skips `.git`/`var`/`node_modules`/caches/venvs unconditionally;
* symlinked directories cannot loop the walk ((st_dev, st_ino) visited set);
* `deadline_for` honours the driver's own budget — the lease is renewed by the
  run's heartbeat, so a slow agentic run never loses its lease mid-flight.
"""

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from holon.execution import policy as run_policy
from holon.execution import staleness
from holon.execution.drivers import Driver, deadline_for
from holon.execution.kernel_lib import _snapshot
from tests.helpers import KernelCase


def _git(repo: Path, *args):
    return subprocess.run(["git", "-C", str(repo), *args],
                          check=True, capture_output=True, text=True)


class GitFastPath(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        _git(self.repo, "init", "-q")
        _git(self.repo, "config", "user.email", "t@t")
        _git(self.repo, "config", "user.name", "t")
        (self.repo / ".gitignore").write_text("var/\nnode_modules/\n")
        (self.repo / "guards").mkdir()
        (self.repo / "guards" / "checks.toml").write_text("RULES\n")
        (self.repo / "ok.py").write_text("x = 1\n")
        (self.repo / "var").mkdir()
        (self.repo / "var" / "policy.json").write_text("{}")   # gitignored, denied glob
        (self.repo / "node_modules").mkdir()
        (self.repo / "node_modules" / "checks.toml").write_text("x")  # gitignored, denied
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-qm", "base")
        # untracked + ignored denied files the run might create
        (self.repo / "objectives").mkdir()
        (self.repo / "objectives" / "OB-1.md").write_text("obj\n")

    def tearDown(self):
        self._td.cleanup()

    def test_worktree_files_sees_tracked_untracked_and_ignored(self):
        rels = run_policy.worktree_files(self.repo)
        self.assertIsNotNone(rels)
        s = set(rels)
        for expected in ("guards/checks.toml", "ok.py", "objectives/OB-1.md",
                         "var/policy.json", "node_modules/checks.toml"):
            self.assertIn(expected, s, expected)

    def test_denied_files_finds_gitignored_denied_paths(self):
        """`objectives/` is untracked, `guards/` tracked — both surface. The
        bulk dirs (`var/`, `node_modules/`) are skipped unconditionally even
        when a denied glob would match inside them: detection still happens in
        the post-run snapshot diff, the preimage just never stashes them."""
        got = {p.relative_to(self.repo).as_posix()
               for p in run_policy.denied_files(self.repo, "employee")}
        self.assertIn("guards/checks.toml", got)
        self.assertIn("objectives/OB-1.md", got)
        self.assertIn(".git/hooks/pre-commit.sample", got)
        self.assertNotIn("ok.py", got)
        self.assertNotIn("var/policy.json", got)
        self.assertNotIn("node_modules/checks.toml", got)

    def test_git_hooks_are_on_the_surface(self):
        hooks = self.repo / ".git" / "hooks"
        (hooks / "pre-commit").write_text("#!/bin/sh\n")
        rels = run_policy.worktree_files(self.repo)
        self.assertIn(".git/hooks/pre-commit", rels)
        snap, _ = _snapshot([self.repo], interesting=run_policy.surface_matcher("employee"),
                            followlinks=False)
        hit = [k for k in snap if k.endswith(".git/hooks/pre-commit")]
        self.assertTrue(hit, "a tampered git hook must appear in the guardrail snapshot")

    def test_snapshot_fast_path_matches_the_walk_on_denied_rels(self):
        """The git fast path and the full walk must agree on the denied surface —
        the wall's coverage may not depend on which enumerator ran."""
        match = run_policy.surface_matcher("employee")
        fast, _ = _snapshot([self.repo], interesting=match, followlinks=False)
        full, _ = _snapshot([self.repo])

        def denied_rels(snap):
            out = set()
            for p in snap:
                rel = Path(p).relative_to(self.repo).as_posix()
                if rel in ("", "."):
                    continue   # the root's own timestamp: container metadata, excluded at enforce
                if match(rel):
                    out.add(rel)
            return out

        # every denied path the walk saw must be in the fast snapshot
        self.assertEqual(denied_rels(fast), denied_rels(full))

    def test_tamper_still_caught_end_to_end_on_git_repo(self):
        match = run_policy.surface_matcher("employee")
        pre, _ = _snapshot([self.repo], interesting=match, followlinks=False)
        n = run_policy.guardrail_preimage([self.repo], "employee", self.root / "pre")
        self.assertGreaterEqual(n, 1)
        # the rogue run: weaken a tracked guard, forge an objective, drop a hook
        (self.repo / "guards" / "checks.toml").write_text("WEAKENED\n")
        (self.repo / "objectives" / "OB-2.md").write_text("forged\n")
        (self.repo / "var" / "policy.json").write_text('{"evil": true}')
        post, _ = _snapshot([self.repo], interesting=match, followlinks=False)
        breach = run_policy.enforce_guardrail_snapshot(
            "run_x", "employee", pre, post, self.repo, self.root / "q",
            roots=[self.repo], preimage_dir=self.root / "pre")
        self.assertIsNotNone(breach)
        rels = {v["rel"] for v in breach["violations"]}
        self.assertIn("guards/checks.toml", rels)
        self.assertIn("objectives/OB-2.md", rels)
        self.assertIn("var/policy.json", rels, "a gitignored denied write is still a breach")
        self.assertEqual((self.repo / "guards" / "checks.toml").read_text(), "RULES\n")


class PreimageSkipsAndSafety(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        self.wd = self.root / "wd"
        self.wd.mkdir()

    def tearDown(self):
        self._td.cleanup()

    def test_preimage_skips_bulk_dirs_but_keeps_denied_files(self):
        for d in (".git/objects", "var/runs", "node_modules/pkg", "__pycache__",
                  ".venv/lib", "guards", "scripts"):
            (self.wd / d).mkdir(parents=True, exist_ok=True)
        (self.wd / ".git" / "objects" / "ab").write_text("blob")
        (self.wd / "var" / "runs" / "policy.json").write_text("{}")
        (self.wd / "node_modules" / "pkg" / "checks.toml").write_text("x")
        (self.wd / "__pycache__" / "x.pyc").write_text("x")
        (self.wd / ".venv" / "pyvenv.cfg").write_text("x")
        (self.wd / "guards" / "checks.toml").write_text("RULES\n")
        (self.wd / "scripts" / "ok.py").write_text("ok\n")
        n = run_policy.guardrail_preimage([self.wd], "employee", self.root / "pre")
        stashed = {str(p.relative_to(self.root / "pre")) for p in (self.root / "pre").rglob("*") if p.is_file()}
        # preimage slots are per-root: index 0 is the first (only) root
        self.assertIn("0/guards/checks.toml", stashed)
        self.assertNotIn("scripts/ok.py", stashed)
        # the skip set: none of the bulk dirs' contents were copied
        for bad in (".git/objects/ab", "var/runs/policy.json",
                    "node_modules/pkg/checks.toml", "__pycache__/x.pyc", ".venv/pyvenv.cfg"):
            self.assertNotIn(bad, stashed, bad)

    def test_symlink_loop_terminates(self):
        """a -> b -> a must not hang the walk: (st_dev, st_ino) visited set."""
        (self.wd / "a").mkdir()
        (self.wd / "b").mkdir()
        os.symlink(self.wd / "b", self.wd / "a" / "link")
        os.symlink(self.wd / "a", self.wd / "b" / "link")
        (self.wd / "guards").mkdir()
        (self.wd / "guards" / "checks.toml").write_text("RULES\n")
        t0 = time.monotonic()
        n = run_policy.guardrail_preimage([self.wd], "employee", self.root / "pre")
        self.assertLess(time.monotonic() - t0, 10)
        self.assertGreaterEqual(n, 1)
        snap, _ = _snapshot([self.wd], interesting=run_policy.surface_matcher("employee"),
                            followlinks=False)
        self.assertTrue(any(k.endswith("guards/checks.toml") for k in snap))

    def test_big_file_fingerprint_is_head_tail_not_a_skip(self):
        """>5 MB files hash head+tail+size — O(1) I/O, and a same-size rewrite
        still moves the fingerprint (the old `big:size:mtime` could collide)."""
        big = self.root / "big.bin"
        big.write_bytes(b"A" * (6 * 1024 * 1024))
        h1 = staleness._hash_file(big)
        self.assertTrue(h1.startswith("bigc:"), h1[:20])
        # rewrite the MIDDLE only: same size, different content, same mtime_ns? —
        # mtime will differ anyway; force identical size and check content moved it
        data = bytearray(big.read_bytes())
        data[3 * 1024 * 1024] = ord("Z")
        big.write_bytes(bytes(data))
        os.utime(big, ns=(big.stat().st_atime_ns, big.stat().st_mtime_ns))
        h2 = staleness._hash_file(big)
        self.assertNotEqual(h1, h2, "a middle rewrite must move the fingerprint")


class TimeoutLeaseInvariant(KernelCase):
    """`deadline_for` returns the DRIVER's budget; the lease is renewed by the
    run's own heartbeat (`work.heartbeat` writes lease_until = now + LEASE_S),
    so a slow agentic run never loses its lease and double-dispatches."""

    def test_driver_budget_is_not_clamped_to_the_stage_lease(self):
        drv = Driver(name="slow", command="true", timeout_s=10000.0,
                     result="file", env={})
        self.assertEqual(deadline_for(drv, "execute"), 10000.0)
        # and the lease is the reclaim backstop, renewed while the harness lives
        c = self.k.claim("plan", self.hod, task_id=self.add(dept="eng")["id"])
        rid = c.run["id"]
        self.k.work.heartbeat(rid)
        lease = self.k.work.get_run(rid)["lease_until"]
        self.assertIsNotNone(lease)


if __name__ == "__main__":
    unittest.main()
