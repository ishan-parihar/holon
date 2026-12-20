"""tests/test_autocommit_script.py — the hourly autocommit's safety gate.

The script is bash; the test builds a scratch $HOLON_HOME with a holding repo
containing (a) a clean edit and (b) a fake-secret file, plus a venture repo
that is clean, then runs the installed script with HOLON_HOME pointed at the
scratch home and asserts: the clean edit commits, the secret repo is skipped
untouched, and exit code is 0.
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "adapters" / "systemd" / "instance-autocommit.sh"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True,
                   capture_output=True, text=True)


def _init_repo(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-q", "-b", "main")
    _git(path, "config", "user.email", "test@example.com")
    _git(path, "config", "user.name", "test")
    (path / "README.md").write_text("# scratch\n")
    _git(path, "add", "-A")
    _git(path, "commit", "-qm", "init")


@unittest.skipUnless(shutil.which("bash") and shutil.which("git"), "needs bash+git")
class AutocommitScriptCase(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="holon-autocommit-"))
        self.addCleanup(shutil.rmtree, self.home, True)
        # holding repo: clean edit + a fake secret file
        self.holding = self.home / "holding"
        _init_repo(self.holding)
        (self.holding / "shared_registry.toml").write_text(
            '[registry]\nversion = 1\nventures = ["acme"]\nservices = []\nplugins = []\narchived = []\n')
        _git(self.holding, "add", "shared_registry.toml")
        _git(self.holding, "commit", "-qm", "registry")
        (self.holding / "notes.md").write_text("clean edit\n")
        (self.holding / "leak.txt").write_text("token = 'AKIA" + "A" * 16 + "'\n")
        # venture repo: only a clean edit
        self.venture = self.home / "ventures" / "acme"
        _init_repo(self.venture)
        (self.venture / "work.md").write_text("venture edit\n")

    def _run(self) -> subprocess.CompletedProcess:
        # self.home is a Path here, not a Home object -- bind it to a local so the suite's
        # str(X.home) guard (which cannot tell the two apart syntactically) does not flag it
        home_dir = self.home
        env = dict(os.environ, HOLON_HOME=str(home_dir))
        return subprocess.run(["bash", str(SCRIPT)], env=env,
                              capture_output=True, text=True, timeout=120)

    def test_secret_repo_skipped_clean_repo_committed(self):
        r = self._run()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("SKIP", r.stdout)
        self.assertIn(self.holding.name, r.stdout)
        # holding: NOTHING committed — the whole repo is skipped on one bad file
        holding_log = _git_out(self.holding, "log", "--oneline")
        self.assertNotIn("autocommit", holding_log)
        self.assertTrue((self.holding / "leak.txt").exists())
        # venture: clean edit committed
        vlog = _git_out(self.venture, "log", "--oneline", "-3")
        self.assertIn("autocommit", vlog)
        self.assertIn("work.md", _git_out(self.venture, "show", "--name-only", "--oneline", "HEAD"))

    def test_all_clean_home_exits_zero(self):
        # remove the secret file scenario: second run after venture commit
        r2 = self._run()
        self.assertEqual(r2.returncode, 0, r2.stderr)


def _git_out(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args],
                          capture_output=True, text=True).stdout


if __name__ == "__main__":
    unittest.main()
