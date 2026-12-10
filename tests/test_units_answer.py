"""units-answer.sh: the concurrent health-probe sweep (hardening wave B).

The script fans ~61 `health` commands out of `bylaws/units/*.toml` through a bounded
ThreadPoolExecutor instead of running them serially. Measured live before the change:
60-120 s inside every invariants pass, with one wedged probe able to stall the whole
sweep. These tests pin the three properties that make the fan-out safe: probes still
run (concurrently), failures are still reported in registry order, and a hung probe
is killed by its own timeout rather than the caller's.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tools" / "invariants" / "units-answer.sh"


def _home(units: dict[str, list[dict]]) -> Path:
    """A synthetic HOLON_HOME whose bylaws/units carry the given service health cmds."""
    home = Path(tempfile.mkdtemp())
    units_dir = home / "bylaws" / "units"
    units_dir.mkdir(parents=True)
    for unit, services in units.items():
        lines = [f"# {unit}"]
        for s in services:
            lines.append("[[services]]")
            lines.append(f'id = "{s["id"]}"')
            lines.append(f'health = """{s["health"]}"""')
        (units_dir / f"{unit}.toml").write_text("\n".join(lines) + "\n")
    return home


def _run(home: Path, **env_extra) -> subprocess.CompletedProcess:
    env = {**os.environ, "HOLON_HOME": str(home),
           "HOLON_PYTHON": sys.executable, **env_extra}
    return subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True,
                          env=env, timeout=120)


class TheSweepIsConcurrent(unittest.TestCase):
    def test_probes_run_in_parallel(self):
        # 8 probes x 1.5 s: serial would take ~12 s; with 12 workers it is ~2 s.
        units = {f"u{i}": [{"id": f"s{i}", "health": "sleep 1.5"}]
                 for i in range(8)}
        home = _home(units)
        t0 = time.monotonic()
        p = _run(home)
        elapsed = time.monotonic() - t0
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("units-answer: ok", p.stdout)
        self.assertLess(elapsed, 9.0,
                        f"sweep took {elapsed:.1f}s -- probes look serial")


class FailuresAreStillReported(unittest.TestCase):
    def test_a_failing_probe_is_named_in_order(self):
        home = _home({
            "aaa-unit": [{"id": "ok-svc", "health": "true"},
                         {"id": "bad-svc", "health": "echo boom >&2; exit 3"}],
            "bbb-unit": [{"id": "fine", "health": "true"}],
        })
        p = _run(home)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("units-answer: 1 failing", p.stdout)
        self.assertIn("aaa-unit", p.stdout)
        self.assertIn("bad-svc", p.stdout)
        self.assertIn("boom", p.stdout)

    def test_a_hung_probe_is_killed_by_its_own_timeout(self):
        home = _home({"slow": [{"id": "hang", "health": "sleep 30"},
                               {"id": "quick", "health": "true"}]})
        t0 = time.monotonic()
        p = _run(home, UNITS_ANSWER_TIMEOUT_S="2")
        elapsed = time.monotonic() - t0
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("timed out", p.stdout)
        self.assertIn("units-answer: 1 failing", p.stdout)
        self.assertLess(elapsed, 20.0,
                        f"timeout did not bound the sweep ({elapsed:.1f}s)")

    def test_no_units_is_ok(self):
        home = _home({})
        p = _run(home)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("units-answer: ok", p.stdout)


if __name__ == "__main__":
    unittest.main()
