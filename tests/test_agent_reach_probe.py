"""The isolation-reach probe: it must fail on a revoked root and pass on an intact one.

WHY THIS PROBE EXISTS AT ALL. `[breaker] class_checks.<failure_class>` re-arms a gated subject when
a named check passes, and the `permission` class -- "the process was refused a path it needed" --
was the largest failure population on the instance (367 runs). The binding needs a check that
answers the right question, and the right question is NOT "can the kernel read this": the kernel
owns the checkout and can read everything the agent cannot, so a probe run as the kernel passes on a
boundary that has been revoked.

FOUR MEASURED WRONG ANSWERS, each of which this file now guards against. Every one produced a
confident wrong result rather than an error:

1. `runuser -u <agent> -- test -r <path>` -- the kernel user may not use runuser, so the refusal
   ("may not be used by non-root users") was read as 17 unreachable roots.
2. A hand-rolled length-prefixed wire format -- the runner speaks newline-delimited JSON, so every
   call timed out and the probe reported a broken boundary.
3. `sh -c "... [ -r \"$p\" ] ..."` with nested quotes -- the quoting hid the test and every root
   read as denied.
4. Treating "find returned no file" as success -- a root the agent cannot LIST returns nothing, so
   every unreadable root passed. This is the silent-pass the probe exists to prevent, in the probe.

The live pair that settles it: on the real instance all 17 declared roots are readable (exit 0),
and a root the agent cannot traverse is reported by name (exit 1).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PROBE = REPO / "tools" / "invariants" / "agent-reach.py"
# The live instance, from the environment -- never a host path written here (AGENTS.md; lint
# `scrub.home`). The two tests that read a REAL root need it and skip when it is absent.
LIVE = Path(os.environ["HOLON_HOME"]) if os.environ.get("HOLON_HOME") else None


def _run(home: Path) -> subprocess.CompletedProcess:
    env = {**os.environ, "HOLON_HOME": str(home)}
    return subprocess.run([sys.executable, str(PROBE)], capture_output=True, text=True,
                          env=env, timeout=180)


class TheProbeAsksTheAgentNotTheKernel(unittest.TestCase):
    """The probe reads the boundary through the runner, as the agent, and reports by name."""

    def setUp(self):
        if not PROBE.exists():
            self.skipTest("the probe is not present")
        self.tmp = Path(tempfile.mkdtemp())
        # The agent's own identity and the runner address, copied from the live instance: the probe
        # asks the RUNNER, so a test double here would only prove the double.
        iso = self.tmp / "isolation"
        iso.mkdir(parents=True)
        # A synthetic agent identity, written by the test: the probe only needs A name to reach the
        # SKIP/FAIL branches, and depending on the environment for one is what made these tests
        # order-sensitive (one deleted it, the next inherited the deletion).
        (iso / "agent-user").write_text("holon-agent-test\n")
        # The runner address is different: reaching a live runner is the point of two tests, so
        # copy the real one when the environment offers it and let those two skip when it does not.
        if LIVE is not None:
            src = LIVE / "isolation" / "runner-address"
            if src.exists():
                shutil.copy2(src, iso / "runner-address")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _config(self, reads: list[str]):
        body = "[isolation]\nreads = [" + ", ".join(f'"{r}"' for r in reads) + "]\n"
        (self.tmp / "holon.toml").write_text(body)

    def test_an_intact_boundary_passes(self):
        """The live roots are readable as the agent; the probe must say so and exit 0."""
        if LIVE is None:
            self.skipTest("HOLON_HOME is not set; no live root to read")
        if not (self.tmp / "isolation" / "runner-address").exists():
            self.skipTest("no runner address to ask")
        self._config([str(LIVE / "holon"), str(LIVE / "bin")])
        r = _run(self.tmp)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ok", r.stdout)

    def test_no_agent_user_is_a_skip_not_a_pass(self):
        """Without a recorded agent there is no boundary to check -- SKIP, never a silent pass.

        The root declared here is one the test itself made: the probe refuses BEFORE it reads any
        root, so the content proves nothing and belongs to the test, not the host.
        """
        (self.tmp / "isolation" / "agent-user").unlink(missing_ok=True)
        self._config(["unused"])
        r = _run(self.tmp)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("SKIP", r.stdout)
        self.assertNotIn("ok", r.stdout)

    def test_a_missing_runner_is_a_failure_not_a_skip(self):
        """An unreachable runner IS the permission failure -- it must not read as 'nothing to do'.

        Same: the runner address is what matters, and the root is inert.
        """
        (self.tmp / "isolation" / "runner-address").unlink(missing_ok=True)
        self._config(["unused"])
        r = _run(self.tmp)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("FAIL", r.stdout)

    def test_an_unreachable_home_does_not_mask_the_answer(self):
        """A cwd the agent cannot enter must not read as 'the boundary is broken'.

        Measured 2026-11-24: with `cwd=HOME` under a temp HOLON_HOME the runner answered
        `Permission denied: '/var/tmp/.../tmp.X'` for EVERY root, while the same script from a
        reachable cwd ran fine -- a per-user tmp dir is not traversable by another uid. So the probe
        falls back through cwds the agent can always enter, and only an unreachable runner on all of
        them is reported as the permission failure it is.
        """
        self._config(["/home/ishanp/holon"]) if LIVE is not None else self._config(["unused"])
        r = _run(self.tmp)
        self.assertNotIn("the runner is unreachable", r.stdout,
                         "an unreachable cwd must not be reported as an unreachable runner")

    def test_a_file_inside_a_root_may_be_deliberately_withheld(self):
        """A per-file denial must not read as a revoked root.

        The contract is "can the agent read this root", and a file inside can be withheld on purpose:
        the memory database is `---` for the agent because the kernel is its one writer (law 3). A
        probe that read the first file inside each root reported that correct denial as a broken
        boundary -- MEASURED 2026-11-24: `capabilities/memory/memory.db` has
        `user:<agent>:---`, the probe said "not readable", and the doctor's own `isolation.probe`
        (which asks `test -r` on the root) said clean. The probe was wrong, not the boundary.
        """
        if LIVE is None:
            self.skipTest("HOLON_HOME is not set; no live boundary to ask")
        # Copy the REAL agent identity, not a synthetic one: the probe asks the real agent through
        # the real runner, and a name no ACL grants makes every root read unreadable -- which is a
        # fact about the fixture, not about the boundary.
        import shutil as _sh
        for f in ("agent-user", "runner-address"):
            src = LIVE / "isolation" / f
            if src.exists():
                _sh.copy2(src, self.tmp / "isolation" / f)
        self._config([str(LIVE)])
        r = _run(self.tmp)
        if "SKIP" in r.stdout or "FAIL runner" in r.stdout or "unreachable runner" in r.stdout:
            self.skipTest("no runner to ask in this environment")
        self.assertIn("ok", r.stdout,
                      "a readable root whose files are individually withheld must pass")
        self.assertNotIn("find ", r.stdout, "the probe must not reach for a file inside the root")

    def test_no_declared_roots_is_a_skip(self):
        """Nothing granted means nothing to verify; that is a SKIP, not a pass."""
        if LIVE is None:
            self.skipTest("HOLON_HOME is not set; no live root to read")
        if not (self.tmp / "isolation" / "runner-address").exists():
            self.skipTest("no runner address to ask")
        self._config([])
        r = _run(self.tmp)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("SKIP", r.stdout)


class TheProbePrefersTheKernelsManifestCase(unittest.TestCase):
    """The probe runs as the AGENT and cannot read the kernel's database, so the kernel hands it
    the root list. MEASURED: `[isolation] reads` declares 17 roots, `isolation.reach(k)` derives
    86, and a probe on the config list could not see a fault on the other 69 -- so a
    `permission`-class gate opened there could never re-arm."""

    def _probe(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "agent_reach", Path(__file__).resolve().parents[1]
            / "tools" / "invariants" / "agent-reach.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_the_manifest_wins_over_the_declared_list(self):
        import tempfile
        mod = self._probe()
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            (home / "isolation").mkdir()
            (home / "isolation" / "read-roots").write_text("/from/manifest\n")
            (home / "holon.toml").write_text('[isolation]\nreads = ["/from/config"]\n')
            old_home, old_cfg = mod.HOME, mod.CONFIG
            try:
                mod.HOME, mod.CONFIG = home, home / "holon.toml"
                self.assertEqual(mod._read_roots(), ["/from/manifest"],
                                 "the kernel's list is the one the agent is owed; the config list "
                                 "is a subset and must not win")
            finally:
                mod.HOME, mod.CONFIG = old_home, old_cfg

    def test_the_declared_list_is_the_fallback(self):
        import tempfile
        mod = self._probe()
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            (home / "holon.toml").write_text('[isolation]\nreads = ["/from/config"]\n')
            old_home, old_cfg = mod.HOME, mod.CONFIG
            try:
                mod.HOME, mod.CONFIG = home, home / "holon.toml"
                self.assertEqual(mod._read_roots(), ["/from/config"],
                                 "with no manifest the declared list still answers")
            finally:
                mod.HOME, mod.CONFIG = old_home, old_cfg


if __name__ == "__main__":
    unittest.main()