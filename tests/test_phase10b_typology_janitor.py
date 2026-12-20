"""Phase 10B tests: genome 2026.12.20-1 re-vendor, unified secrets core, layout manifest,
scoped janitor, categorize/rollback, scaffold compile parity, MCP exposure & compact index."""

from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from holon import cli, mcp
from holon.capabilities import brief, kb, memory
from holon.core import secrets, topology
from holon.integrity import admit, imports
from holon.planes.governance import board
from holon.planes.immune import incidents
from holon.planes.platform import control_config, git_sync, janitor, layout_manifest, topology_scaffold

# genome 2026.12.20-6 upstream (sha256 854fa570…) plus the vendored_cli_patch f-string
# rewrite for Python 3.11 -- the pinned bytes are the PATCHED file, see kb.GENOME_SHA256.
EXPECTED_GENOME_SHA256 = "4d7ea67b2593a426d820d3ee02b8f7e939aaba97c2d5de84abbcc7105a3d06bb"


def _git(cwd: Path, *argv: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-c", "user.name=test", "-c", "user.email=test@localhost", *argv],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


class TestPhase10BTypologyJanitor(unittest.TestCase):
    def test_01_vendored_genome_sha256_exact_match(self) -> None:
        digest = hashlib.sha256(kb.GENOME.read_bytes()).hexdigest()
        self.assertEqual(digest, EXPECTED_GENOME_SHA256)
        self.assertEqual(kb.GENOME_SHA256, EXPECTED_GENOME_SHA256)

    def test_02_unified_secrets_core_and_all_surfaces(self) -> None:
        # Path matching never strips dotfile leading dots.
        for bad in (".env", "./.env", ".env.local", "sub/.env.prod", "a.key", "b.pem", "api.secret.json", "secrets/x", ".netrc", "web_auth.json", "telegram_bot.json"):
            hit, reason = secrets.is_sensitive_path(bad)
            self.assertTrue(hit, f"expected sensitive: {bad}")
            self.assertTrue(reason)
            self.assertTrue(topology.SECRET_FILENAME_RE.search(bad), f"regex missed: {bad}")
        for ok in (".env.example", ".env.sample", ".env.template", "./.env.example", "docs/readme.md", "scripts/run.py"):
            hit, _ = secrets.is_sensitive_path(ok)
            self.assertFalse(hit, f"false positive: {ok}")
            self.assertFalse(topology.SECRET_FILENAME_RE.search(ok), f"regex false positive: {ok}")

        # Idempotent redaction across memory + incidents (runtime-assembled tokens!).
        api_tok = "sk-" + "proj" + "0123456789abcdef" * 2
        url_pw = "sec" + "ret99"
        raw = f"key={api_tok} url=postgres://app:{url_pw}@db.local/main secret = hunter2026"
        once = secrets.redact_secrets(raw)
        twice = secrets.redact_secrets(once)
        self.assertEqual(once, twice)
        self.assertNotIn(api_tok, once)
        self.assertNotIn(url_pw, once)
        self.assertNotIn("hunter2026", once)
        self.assertIn("[REDACTED:password]", once)
        self.assertIn("[REDACTED:secret]", once)
        self.assertIsNone(secrets.secret_violation(once))
        self.assertEqual(memory.scrub_text(raw), once)
        self.assertIsNone(memory.secret_violation(once))
        self.assertNotIn(url_pw, incidents.sanitize_sample(raw))
        self.assertNotIn("hunter2026", incidents.sanitize_sample(raw))

        # Git-backed E310 parity across git_sync, janitor, admit, board, brief.
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            topology_scaffold.init_workspace(home, init_git=True)
            v = topology_scaffold.scaffold_venture(home, "sec-test", init_git=True)

            # Allowed example templates tracked cleanly.
            for name in (".env.example", ".env.sample", ".env.template"):
                (v / name).write_text("API_URL=https://example.invalid\n", encoding="utf-8")
            _git(v, "add", ".gitignore", ".env.example", ".env.sample", ".env.template")
            _git(v, "commit", "-q", "-m", "templates")
            # Properly gitignored local .env is allowed.
            (v / ".env").write_text("LOCAL_ONLY=1\n", encoding="utf-8")
            self.assertEqual(secrets.scan_repo_sensitive_files(v), [])

            # Tracked/staged/unignored sensitive files hard-fail E310.
            (v / "a.key").write_text("dummy\n", encoding="utf-8")
            (v / "b.pem").write_text("dummy\n", encoding="utf-8")
            (v / "api.secret.json").write_text("{}\n", encoding="utf-8")
            (v / "secrets").mkdir(exist_ok=True)
            (v / "secrets" / "x").write_text("dummy\n", encoding="utf-8")
            _git(v, "add", "-f", ".env", "a.key", "b.pem", "api.secret.json", "secrets/x")
            e310 = secrets.scan_repo_sensitive_files(v)
            flagged = {item["path"] for item in e310}
            for req in (".env", "a.key", "b.pem", "api.secret.json", "secrets/x"):
                self.assertIn(req, flagged)
            for ex in (".env.example", ".env.sample", ".env.template"):
                self.assertNotIn(ex, flagged)

            # git_sync blocks commit on E310.
            sync_res = git_sync.sync_repo(v, dry_run=True)
            self.assertEqual(sync_res["status"], "blocked_secret")
            self.assertTrue(any("E310" in s for s in sync_res["secrets"]))

            # janitor marks secrets ALERT_ONLY (never movable).
            jplan = janitor.scan_workspace(home, repo_filter="sec-test")
            sec_findings = {f.rel_path: f for f in jplan.findings if f.category == janitor.CAT_SECRET_IN_REPO}
            self.assertIn(".env", sec_findings)
            self.assertIn("a.key", sec_findings)
            self.assertIn("secrets/x", sec_findings)
            for sf in sec_findings.values():
                self.assertFalse(sf.auto_movable)

            # admit flags sensitive paths.
            admit_res = admit.admit_file(v / "a.key", home_root=home, skip_smoke=True)
            self.assertTrue(any(f["error_code"] == "plaintext_secret" for f in admit_res["findings"]))

            # board refuses reading sensitive file (E315 parity).
            with self.assertRaises(PermissionError):
                board._transition_objective_state(v / ".env", "approved")

            # brief refuses inlining sensitive file (E315 parity).
            self.assertEqual(brief._extract_compiled_block(v, ".env", "typology_map"), "")

    def test_03_layout_manifest_scope_and_anti_redundancy(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "demo"
            repo.mkdir()
            # Default entries load cleanly when layout.toml is absent.
            defaults, from_file = layout_manifest.load_layout_manifest(repo)
            self.assertFalse(from_file)
            self.assertTrue(any(e.path == "docs" for e in defaults))

            # emp can self-register under processes/<owned>/<subdir>.
            res = layout_manifest.register_dir(
                repo,
                layout_manifest.LayoutDirEntry(
                    path="processes/P-001/fixtures",
                    purpose="Deterministic sample fixtures for P-001 tests",
                    owner_role="emp",
                    doc_class="data",
                    linked_process="P-001",
                ),
                actor_altitude="emp",
                actor_scope="P-001",
            )
            self.assertEqual(res["action"], "registered")
            self.assertTrue((repo / "processes/P-001/fixtures/INDEX.md").is_file())
            self.assertTrue((repo / "layout.toml").is_file())

            # emp blocked from top-level, traversal, secrets, foreign process.
            for bad_path in ("random", "../escape", "secrets/tokens", ".env.dir", "processes/P-999/fixtures"):
                with self.assertRaises((PermissionError, ValueError)):
                    layout_manifest.register_dir(
                        repo,
                        {"path": bad_path, "purpose": "Should fail", "owner_role": "emp", "doc_class": "data"},
                        actor_altitude="emp",
                        actor_scope="P-001",
                    )

            # hod can register dept dir, blocked on synonym collision (`refs/` duplicating `docs/`).
            ok_hod = layout_manifest.register_dir(
                repo,
                {"path": "benchmarks", "purpose": "Performance benchmark baselines", "owner_role": "hod", "doc_class": "evidence"},
                actor_altitude="hod",
            )
            self.assertEqual(ok_hod["action"], "registered")

            with self.assertRaises(ValueError):
                layout_manifest.register_dir(
                    repo,
                    {"path": "refs", "purpose": "Canonical architecture documentation and references", "owner_role": "hod", "doc_class": "structure"},
                    actor_altitude="hod",
                )

            # Explicit override_reason permits bypass.
            ov = layout_manifest.register_dir(
                repo,
                {
                    "path": "refs",
                    "purpose": "External vendor reference specs",
                    "owner_role": "hod",
                    "doc_class": "structure",
                    "override_reason": "Distinct external vendor specs mirror",
                },
                actor_altitude="hod",
            )
            self.assertEqual(ov["action"], "registered")

            # control_config exposes new [janitor] defaults.
            cfg, errs = control_config.validate_control_config({})
            self.assertEqual(errs, [])
            self.assertTrue(cfg["janitor"]["respect_layout_manifest"])
            self.assertFalse(cfg["janitor"]["auto_categorize"])
            self.assertFalse(cfg["janitor"]["auto_archive"])
            self.assertEqual(cfg["janitor"]["default_max_flat_files"], 12)

    def test_04_janitor_tidy_scoped_protections_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            topology_scaffold.init_workspace(home, init_git=False)
            v = topology_scaffold.scaffold_venture(home, "alpha", init_git=False)
            pdir = v / "processes" / "P-001"
            pdir.mkdir(parents=True, exist_ok=True)
            stray = pdir / "notes.tmp"
            stray.write_text("scratch", encoding="utf-8")
            covered = pdir / "stamped.bak.md"
            covered.write_text("---\ncovers:\n  - src/\n---\n# Stamped\n", encoding="utf-8")
            pinned = pdir / "run_ext.bak.py"
            pinned.write_text("print('ok')\n", encoding="utf-8")
            (v / "external_actions.contract.toml").write_text(
                'schema_version = 1\nrepo = "alpha"\nmax_spend_usd = 0.0\ncontract_status = "active"\n\n'
                '[[clauses]]\nid = "EA-001"\nentry = "processes/P-001/run_ext.bak.py"\n'
                'allowed_processes = []\n',
                encoding="utf-8",
            )
            # emp refused outside processes/<owned>.
            with self.assertRaises(PermissionError):
                janitor.tidy_scoped(home, repo="alpha", actor_altitude="emp", scope_path="scripts")

            # Dry-run moves nothing.
            dry = janitor.tidy_scoped(home, repo="alpha", actor_altitude="emp", scope_path="processes/P-001", apply_changes=False)
            self.assertTrue(dry["dry_run"])
            self.assertTrue(stray.is_file())

            # Apply moves only unprotected stray file; protects covers & EA-* entry.
            applied = janitor.tidy_scoped(
                home, repo="alpha", actor_altitude="emp", scope_path="processes/P-001",
                apply_changes=True, batch_id="JT-TEST-1",
            )
            self.assertEqual(applied["moved_count"], 1)
            self.assertFalse(stray.exists())
            self.assertTrue(covered.is_file())
            self.assertTrue(pinned.is_file())

            rb = janitor.rollback_janitor_batch(home, "JT-TEST-1")
            self.assertTrue(rb["ok"])
            self.assertEqual(rb["restored_count"], 1)
            self.assertEqual(stray.read_text(encoding="utf-8"), "scratch")

    def test_05_janitor_categorize_15_dated_docs_skips_referenced_and_rolls_back(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            topology_scaffold.init_workspace(home, init_git=False)
            v = topology_scaffold.scaffold_venture(home, "beta", init_git=False)
            rdir = v / "docs" / "reports"
            rdir.mkdir(parents=True, exist_ok=True)
            for i in range(1, 16):
                month = "01" if i <= 8 else "02"
                (rdir / f"2026-{month}-{i:02d}-note-{i}.md").write_text(f"# Note {i}\n", encoding="utf-8")
            ref_file = "2026-01-03-note-3.md"
            (v / "docs" / "ref.md").write_text(f"See reports/{ref_file}\n", encoding="utf-8")

            dry = janitor.categorize_dir(home, repo="beta", target_dir="docs/reports", max_flat_files=12, apply_changes=False)
            self.assertTrue(dry["dry_run"])
            self.assertEqual(dry["planned_count"], 14)
            self.assertEqual(dry["skipped_count"], 1)

            applied = janitor.categorize_dir(
                home, repo="beta", target_dir="docs/reports", max_flat_files=12,
                apply_changes=True, batch_id="JC-TEST-1",
            )
            self.assertEqual(applied["moved_count"], 14)
            self.assertTrue((rdir / ref_file).is_file())
            self.assertTrue((rdir / "2026-01").is_dir())
            self.assertTrue((rdir / "2026-02").is_dir())
            self.assertTrue((rdir / "INDEX.md").is_file())

            rb = janitor.rollback_janitor_batch(home, "JC-TEST-1")
            self.assertTrue(rb["ok"])
            self.assertEqual(rb["restored_count"], 14)
            self.assertEqual(len(list(rdir.glob("2026-*.md"))), 15)

    def test_06_scaffolded_venture_passes_genome_compile_check_and_lint(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            topology_scaffold.init_workspace(home, init_git=True)
            v = topology_scaffold.scaffold_venture(home, "gamma", init_git=True)
            self.assertTrue((v / "layout.toml").is_file())
            self.assertTrue((v / "docs" / "ARCHITECTURE.md").is_file())
            self.assertTrue((v / "docs" / "PROGRESS.md").is_file())
            # Managed security block in .gitignore.
            gi = (v / ".gitignore").read_text(encoding="utf-8")
            self.assertIn(secrets.GITIGNORE_SECURITY_BEGIN, gi)
            self.assertIn("!.env.example", gi)
            # Compiled markers pass genome compile --check and genome lint cleanly.
            check = janitor.doc_check(home, repo="gamma")
            self.assertTrue(check["compile"]["ok"], f"compile --check failed: {check['compile']}")
            self.assertTrue(check["lint"]["ok"], f"genome lint failed: {check['lint']}")
            # brief consumes compiled marker content.
            b = brief.compile_brief(home, altitude="hod", scope="gamma")
            self.assertIn("compiled from `AGENTS.md`", b["markdown"])

    def test_07_mcp_surface_and_compact_cli_index_budget(self) -> None:
        _ = cli.manifest()
        cmds = {" ".join(p) for p in mcp.agent_commands()}
        for expected in (
            "brief",
            "graph validate",
            "graph tree",
            "graph qa",
            "janitor scan",
            "janitor tidy",
            "janitor categorize",
            "janitor register-dir",
            "janitor docs",
        ):
            self.assertIn(expected, cmds)
        for forbidden in ("janitor apply", "janitor rollback", "board decide", "permit sign"):
            self.assertNotIn(forbidden, cmds)
        for role in ("executor", "researcher", "planner", "verifier", "head", "steward"):
            rc = mcp.ROLE_COMMANDS[role]
            self.assertTrue({"brief", "graph", "janitor"}.issubset(rc))

        # Compact CLI index must remain strictly < 9,500 bytes.
        compact = cli._compact_manifest(cli.manifest(include_globals=True))
        blob = json.dumps(compact, ensure_ascii=False, default=str, separators=(",", ":"))
        self.assertLess(len(blob), 9500, f"compact CLI index exceeded 9,500 B: {len(blob)}")

        # Acyclic DAG invariants intact.
        self.assertEqual(imports.runtime_sccs(), [])
        self.assertEqual(imports.findings(), [])


if __name__ == "__main__":
    unittest.main()
