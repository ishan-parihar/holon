"""Sprint 8 Task 8.3 — janitor safe-tier auto-quarantine invariants.

The safe tier is strictly narrower than `auto_movable`: only unambiguous,
zero-reference, *untracked* ephemera / oversized debris may move, always into
reversible `var/quarantine/janitor/<batch>/` with SHA-256 journaling.
"""

from __future__ import annotations

import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path

from holon.core.topology import TopologyPaths
from holon.planes.platform import janitor
from holon.planes.platform.topology_scaffold import init_workspace, scaffold_venture


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(repo: Path, *argv: str) -> None:
    subprocess.run(["git", "-C", str(repo), *argv], check=True,
                   capture_output=True)


def _make_repo(tmp: Path) -> tuple[Path, Path]:
    home = tmp / "home"
    init_workspace(home)
    repo = scaffold_venture(home, "demo-venture", init_git=False)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "t")
    return home, repo


class SafeTierCandidates(unittest.TestCase):
    def test_only_untracked_zero_ref_ephemera_qualifies(self):
        with tempfile.TemporaryDirectory() as td:
            home, repo = _make_repo(Path(td))

            # Tracked ephemera — git index knows it, must NEVER auto-move.
            tracked = repo / "tracked.tmp"
            tracked.write_text("tracked scratch", encoding="utf-8")
            _git(repo, "add", "-f", "tracked.tmp")

            # Untracked ephemera — the only safe-tier shape.
            loose = repo / "scratch.tmp"
            loose.write_bytes(b"loose bytes")
            empty = repo / "orphan_empty"
            empty.mkdir()

            # Referenced untracked ephemera — blocked.
            ref = repo / "keep.bak"
            ref.write_text("referenced", encoding="utf-8")
            (repo / "scripts").mkdir(exist_ok=True)
            (repo / "scripts" / "use.py").write_text("X = 'keep.bak'\n", encoding="utf-8")

            # Protected / denied paths at any depth.
            obj_tmp = repo / "objectives"
            obj_tmp.mkdir(exist_ok=True)
            (obj_tmp / "note.tmp").write_text("x", encoding="utf-8")
            guard_tmp = repo / "guards"
            guard_tmp.mkdir(exist_ok=True)
            (guard_tmp / "rule.tmp").write_text("x", encoding="utf-8")
            checks = repo / "deep" / "checks.toml"
            checks.parent.mkdir(parents=True, exist_ok=True)
            checks.write_text("x = 1\n", encoding="utf-8")

            # Structural categories are never safe-tier.
            doc = repo / "STATUS-audit.md"
            doc.write_text("# status\n", encoding="utf-8")
            db = repo / "cache.db"
            db.write_bytes(b"SQLite format 3\x00" + b"\x00" * 64)

            # Oversized untracked debris qualifies; oversized tracked does not.
            big = repo / "dump.bin"
            big.write_bytes(b"\x00" * (6 * 1024 * 1024))
            _git(repo, "add", "-f", "dump.bin")  # now tracked -> excluded
            big2 = repo / "dump2.bin"
            big2.write_bytes(b"\x00" * (6 * 1024 * 1024))

            plan = janitor.scan_workspace(home, max_git_blob_mb=5.0,
                                          repo_filter="demo-venture")
            cands = janitor.safe_auto_quarantine_candidates(home, plan)
            rels = {f.rel_path for f in cands}

            self.assertIn("scratch.tmp", rels)
            self.assertIn("orphan_empty", rels)
            self.assertIn("dump2.bin", rels)
            self.assertNotIn("tracked.tmp", rels)
            self.assertNotIn("keep.bak", rels)
            self.assertNotIn("objectives/note.tmp", rels)
            self.assertNotIn("guards/rule.tmp", rels)
            self.assertNotIn("deep/checks.toml", rels)
            self.assertNotIn("STATUS-audit.md", rels)
            self.assertNotIn("cache.db", rels)
            self.assertNotIn("dump.bin", rels)

    def test_secret_flagged_never_candidate(self):
        with tempfile.TemporaryDirectory() as td:
            home, repo = _make_repo(Path(td))
            secret = repo / "notes.tmp"
            secret.write_text("token = 'sk-" + "a" * 30 + "'\n", encoding="utf-8")
            plan = janitor.scan_workspace(home, max_git_blob_mb=5.0,
                                          repo_filter="demo-venture")
            cands = janitor.safe_auto_quarantine_candidates(home, plan)
            self.assertNotIn("notes.tmp", {f.rel_path for f in cands})

    def test_quarantine_and_lossless_rollback(self):
        with tempfile.TemporaryDirectory() as td:
            home, repo = _make_repo(Path(td))
            loose = repo / "scratch.tmp"
            loose.write_bytes(b"payload-123")
            tracked = repo / "tracked.tmp"
            tracked.write_text("keep me", encoding="utf-8")
            _git(repo, "add", "-f", "tracked.tmp")

            plan = janitor.scan_workspace(home, max_git_blob_mb=5.0,
                                          repo_filter="demo-venture")
            res = janitor.quarantine_safe_tier(home, plan, batch_id="SJB-T1")
            self.assertEqual(res["moved_count"], 1)
            self.assertFalse(loose.exists())
            self.assertTrue(tracked.is_file())
            qdst = Path(res["moves"][0]["dst"])
            self.assertIn("quarantine", qdst.parts)
            self.assertEqual(_sha256(qdst), hashlib.sha256(b"payload-123").hexdigest())

            rb = janitor.rollback_janitor_batch(home, "SJB-T1")
            self.assertTrue(rb["ok"])
            self.assertTrue(loose.is_file())
            self.assertEqual(_sha256(loose), hashlib.sha256(b"payload-123").hexdigest())

    def test_non_git_repo_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            init_workspace(home)
            repo = scaffold_venture(home, "plain-venture", init_git=False)
            (repo / "loose.tmp").write_text("x", encoding="utf-8")
            plan = janitor.scan_workspace(home, max_git_blob_mb=5.0,
                                          repo_filter="plain-venture")
            cands = janitor.safe_auto_quarantine_candidates(home, plan)
            self.assertEqual(cands, [])


class AssignedSecretFalsePositives(unittest.TestCase):
    """Wave-1 Track 3: the 18/26 `assigned_secret` false positives go silent.

    Comment-only lines, bare env-var name references without an assigned value,
    and `*_cache.json` local path strings cannot hold a credential — while a
    real `api_key = "…"` (even inside a comment) and every specific token shape
    must still fire.
    """

    def test_comment_only_lines_do_not_fire(self):
        text = (
            "# set token: abcdef123456 here\n"
            "// password = hunter2hunter2\n"
            "/* secret: s3cr3ts3cr3t */\n"
            "normal line\n"
        )
        self.assertNotIn("assigned_secret", janitor._secret_alert_kinds(text))

    def test_bare_env_var_names_do_not_fire(self):
        text = (
            "API_KEY\n"
            "export TOKEN_NAME\n"
            "os.environ[\"DB_PASSWORD\"]\n"
            "$SERVICE_SECRET\n"
            "${ANOTHER_TOKEN}\n"
        )
        self.assertNotIn("assigned_secret", janitor._secret_alert_kinds(text))

    def test_cache_json_path_strings_do_not_fire(self):
        text = (
            "token = ./var/cache/session_cache.json\n"
            "secret: \"/data/x_cache.json\"\n"
            "password=/tmp/run_cache.json\n"
        )
        self.assertNotIn("assigned_secret", janitor._secret_alert_kinds(text))

    def test_call_expressions_and_keywords_do_not_fire(self):
        """Wave-2 residual sweep: `token = bot_token()` assigns a CALL, not a
        literal, and `if not token: return False` assigns a keyword — neither can
        hold a credential. Measured live 2026-12-21: 9 of the 15 remaining
        SECRET_IN_REPO hits were exactly these shapes."""
        text = (
            "token = lr.token_from(token_file)\n"
            "token = token.strip().upper()\n"
            "token = resolver()\n"
            "token = bot_token()\n"
            "goal, out, cac, token = goal_file(), exports(), cache(), token_file() or \"\"\n"
            "if not token: return False\n"
            "if not token:\n    return None\n"
        )
        self.assertNotIn("assigned_secret", janitor._secret_alert_kinds(text))

    def test_quoted_literals_and_url_params_still_fire(self):
        text = (
            "token = \"STRATEGY_ENUM = frozenset({\"\n"
            "api_key = \"abc123def456ghi789\"\n"
        )
        self.assertIn("assigned_secret", janitor._secret_alert_kinds(text))

    def test_real_assigned_secrets_still_fire(self):
        for text in (
            "api_key = \"abc123def456ghi789\"\n",
            "token: s3cr3t-value-123\n",
            "password=hunter2abc\n",
            "api_key: abc123def456ghi789\n",
        ):
            self.assertIn("assigned_secret", janitor._secret_alert_kinds(text), text)

    def test_specific_token_shapes_still_fire(self):
        self.assertIn("github_token",
                      janitor._secret_alert_kinds(
                          "# see ghp_" + "a" * 30 + " for details\n"))
        self.assertIn("bearer",
                      janitor._secret_alert_kinds(
                          "# Authorization: Bearer " + "b" * 30 + "\n"))

    def test_scan_workspace_secret_finding_reduced(self):
        """End-to-end: FP-shaped files no longer produce SECRET_IN_REPO."""
        with tempfile.TemporaryDirectory() as td:
            home, repo = _make_repo(Path(td))
            fp = repo / "notes.md"
            fp.write_text(
                "# token: rotate-me-prose-not-a-secret\n"
                "API_KEY\n"
                "cache = ./var/cache/session_cache.json\n",
                encoding="utf-8")
            plan = janitor.scan_workspace(home, max_git_blob_mb=5.0,
                                          repo_filter="demo-venture")
            hits = [f for f in plan.findings
                    if f.category == janitor.CAT_SECRET_IN_REPO]
            self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
