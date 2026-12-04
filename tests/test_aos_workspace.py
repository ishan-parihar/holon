"""Tests for Slice 1: per-run git worktrees, three-dot attribution, path claims, and worker fence."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from holon import cli
from holon.core import vocab
from holon.core.paths import Home
from holon.execution import drivers, service
from tests.helpers import KernelCase


def _git(cwd: Path, *args: str) -> str:
    res = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True)
    return res.stdout.strip()


def _init_repo(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    _git(root, "init", "-b", "main")
    _git(root, "config", "user.email", "test@holon.local")
    _git(root, "config", "user.name", "Holon Test")
    (root / "app.py").write_text("x = 1\n")
    _git(root, "add", "app.py")
    _git(root, "commit", "-m", "init")
    return root


class WorktreeAndThreeDotAttributionTests(unittest.TestCase):
    def test_isolated_worktree_links_deps_excludes_links_and_computes_three_dot_changeset(self):
        from holon.execution import workspace

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = _init_repo(tmp_path / "repo")
            # Heavy untracked/gitignored dependency dir
            (repo / ".gitignore").write_text(".venv/\n")
            _git(repo, "add", ".gitignore")
            _git(repo, "commit", "-m", "gitignore")
            venv = repo / ".venv" / "bin"
            venv.mkdir(parents=True)
            (venv / "python").write_text("#!/bin/sh\n")

            state_root = tmp_path / "state"
            wt = workspace.create_isolated_worktree(str(repo), "run_01TEST", state_root)
            wt_path = Path(wt["worktree"])
            self.assertTrue(wt_path.is_dir())
            self.assertEqual(wt["branch"], "holon/run-run_01TEST")
            self.assertTrue((wt_path / ".venv").is_symlink())
            exclude = (repo / ".git" / "info" / "exclude").read_text()
            self.assertIn("/.venv", exclude)

            # Advance main concurrently (adds other.py) while run branch modifies app.py
            (repo / "other.py").write_text("other = True\n")
            _git(repo, "add", "other.py")
            _git(repo, "commit", "-m", "main advance")

            (wt_path / "app.py").write_text("x = 2\n")
            _git(wt_path, "add", "app.py")
            _git(wt_path, "commit", "-m", "worker edit")

            cs = workspace.resolve_change_set(repo, wt["branch"], integration_branch="main")
            paths = {p.path: p.change_type for p in cs.paths}
            # Three-dot MUST only attribute app.py, NOT report other.py as deleted!
            self.assertEqual(paths, {"app.py": "modified"})

            workspace.cleanup_worktree(wt)
            self.assertFalse(wt_path.exists())
            # Unmerged branch is preserved by default
            branches = _git(repo, "branch", "--list", wt["branch"])
            self.assertIn(wt["branch"], branches)

    def test_unresolved_branch_fails_closed_instead_of_empty_changeset(self):
        from holon.execution import workspace

        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_repo(Path(tmp) / "repo")
            with self.assertRaises(workspace.ChangeSetUnresolved):
                workspace.resolve_change_set(repo, "holon/run-does-not-exist", integration_branch="main")


class PathClaimAndWriteIntentTests(unittest.TestCase):
    def test_write_intent_derives_from_vocab_posture(self):
        from holon.execution import workspace

        for st in vocab.STAGES:
            self.assertEqual(workspace.stage_may_write(st), vocab.POSTURE[st] == "act")

    def test_observe_stage_cannot_claim_ambient_writes(self):
        from holon.execution import workspace

        self.assertEqual(workspace.attributed_writes("plan", ["a.py"]), [])
        self.assertEqual(workspace.attributed_writes("verify", ["a.py"]), [])
        self.assertEqual(workspace.attributed_writes("execute", ["a.py"]), ["a.py"])

    def test_path_claims_fence_overlapping_ancestors_and_release_by_token(self):
        from holon.execution import workspace

        with tempfile.TemporaryDirectory() as tmp:
            reg = workspace.PathClaimRegistry(Path(tmp) / "claims.sqlite3")
            claims = reg.acquire_many(tmp, ["src/pkg", "src/pkg/mod.py"], owner="run_1", ttl_s=60.0)
            self.assertEqual(len(claims), 1)
            self.assertEqual(claims[0].path, "src/pkg")

            with self.assertRaises(workspace.PathClaimConflict):
                reg.acquire_many(tmp, ["src/pkg/sub/file.py"], owner="run_2", ttl_s=60.0)

            self.assertFalse(reg.release(tmp, "src/pkg", "wrong-token"))
            self.assertTrue(reg.release(tmp, "src/pkg", claims[0].claim_id))
            claims2 = reg.acquire_many(tmp, ["src/pkg/sub/file.py"], owner="run_2", ttl_s=60.0)
            self.assertEqual(claims2[0].owner, "run_2")


class WorkerRecursionFenceTests(unittest.TestCase):
    def test_driver_run_env_stamps_worker_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = Home(Path(tmp) / "home")
            h.ensure()
            brief = {
                "run_id": "run_1", "task_id": "tsk_1", "stage": "execute",
                "brief_md": str(h.run_dir("run_1") / "BRIEF.md"),
                "result_path": str(h.run_dir("run_1") / "result.json"),
            }
            env = drivers.run_env(h, brief, token="hrt_tok")
            self.assertEqual(env.get("HOLON_WORKER"), "1")

    def test_worker_fence_blocks_recursive_orchestration_commands_in_cli(self):
        from holon.execution import workspace

        blocked = workspace.nested_start_blocked("tick", {"HOLON_WORKER": "1"})
        self.assertIsNotNone(blocked)
        self.assertIsNone(workspace.nested_start_blocked("tick", {"HOLON_WORKER": "1", "HOLON_ALLOW_NESTED": "1"}))
        self.assertIsNone(workspace.nested_start_blocked("msg request", {"HOLON_WORKER": "1"}))

        with tempfile.TemporaryDirectory() as tmp:
            h = Home(Path(tmp) / "home")
            k = service.Kernel(h)
            k.close()
            with mock.patch.dict(os.environ, {"HOLON_WORKER": "1"}, clear=False):
                rc = cli.main(["--home", str(h.root), "tick"])
                self.assertEqual(rc, cli.FORBIDDEN)


class ParallelPromotionStressTests(unittest.TestCase):
    """Wave A acceptance: 20+ concurrent isolated worktrees, no lock errors, no lost edits."""

    def _spawn(self, repo: Path, state: Path, run_id: str) -> dict:
        from holon.execution import workspace
        return workspace.create_isolated_worktree(str(repo), run_id, state)

    def test_twenty_disjoint_worktrees_all_promote_under_concurrency(self):
        from concurrent.futures import ThreadPoolExecutor
        from holon.execution import workspace

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _init_repo(tmp / "repo")
            state = tmp / "state"
            runs = [self._spawn(repo, state, f"run_{i:02d}") for i in range(24)]
            for i, wt in enumerate(runs):
                (Path(wt["worktree"]) / f"file_{i:02d}.py").write_text(f"value = {i}\n")

            def promote(wt):
                return workspace.promote_worktree(wt, runtime_dir=state)

            with ThreadPoolExecutor(max_workers=24) as pool:
                results = list(pool.map(promote, runs))

            failed = [r for r in results if not r.get("promoted")]
            self.assertEqual(failed, [], msg=f"promotions that did not land: {failed}")
            self.assertFalse((repo / ".git" / "index.lock").exists())
            for i in range(24):
                self.assertTrue((repo / f"file_{i:02d}.py").is_file(), f"lost edit {i}")

    def test_overlapping_worktrees_serialise_and_report_conflicts_not_lost_work(self):
        from concurrent.futures import ThreadPoolExecutor
        from holon.execution import workspace

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _init_repo(tmp / "repo")
            state = tmp / "state"
            runs = [self._spawn(repo, state, f"run_{i:02d}") for i in range(20)]
            for i, wt in enumerate(runs):
                (Path(wt["worktree"]) / "app.py").write_text(f"x = {i}  # body {i}\n")

            def promote(wt):
                return workspace.promote_worktree(wt, runtime_dir=state)

            with ThreadPoolExecutor(max_workers=20) as pool:
                results = list(pool.map(promote, runs))

            promoted = [r for r in results if r.get("promoted")]
            conflicts = [r for r in results if r.get("reason") == "conflict"]
            self.assertEqual(len(promoted), 1, f"expected exactly one clean merge, got {results}")
            self.assertEqual(len(conflicts), 19)
            self.assertFalse((repo / ".git" / "index.lock").exists())

    def test_critical_diff_is_routed_to_the_auditor_and_lands_only_on_approval(self):
        from holon.execution import workspace

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _init_repo(tmp / "repo")
            state = tmp / "state"
            (repo / "holon" / "core").mkdir(parents=True)
            (repo / "holon" / "core" / "guard.py").write_text("GUARD = 1\n")
            _git(repo, "add", "holon/core/guard.py")
            _git(repo, "commit", "-m", "guard")

            wt = self._spawn(repo, state, "run_crit")
            (Path(wt["worktree"]) / "holon" / "core" / "guard.py").write_text("GUARD = 2\n")

            promo = workspace.promote_worktree(wt, runtime_dir=state)
            self.assertEqual(promo["reason"], "audit_required")
            self.assertIn("holon/core/guard.py", promo["paths"])
            # the shared branch did NOT move
            self.assertIn("GUARD = 1", (repo / "holon" / "core" / "guard.py").read_text())
            queued = workspace.list_merge_audits(state, status="pending")
            self.assertEqual(len(queued), 1)

            workspace.decide_merge_audit(state, queued[0]["id"], approve=True, actor="chair")
            self.assertIn("GUARD = 2", (repo / "holon" / "core" / "guard.py").read_text())

    def test_rebase_reverifies_the_rebased_tree_and_refuses_a_failing_check(self):
        from holon.execution import workspace

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _init_repo(tmp / "repo")
            state = tmp / "state"
            wt = self._spawn(repo, state, "run_check")
            (Path(wt["worktree"]) / "worker.py").write_text("ok = True\n")
            # advance main so the promotion must rebase
            (repo / "upstream.py").write_text("up = 1\n")
            _git(repo, "add", "upstream.py")
            _git(repo, "commit", "-m", "advance")

            calls = []
            def failing_check():
                calls.append(True)
                return [{"ok": False, "command": "false", "exit_code": 1, "tail": ""}]

            promo = workspace.promote_worktree(wt, runtime_dir=state, checks=failing_check)
            self.assertTrue(calls, "the post-rebase check must run when HEAD moved")
            self.assertEqual(promo["reason"], "checks")
            self.assertFalse((repo / "worker.py").exists())


class KernelWorktreeIntegrationTests(KernelCase):
    config = "[isolation]\nworktrees = true\npath_claims = true\n"

    def test_kernel_claim_creates_isolated_worktree_and_fences_overlapping_writes(self):
        repo = _init_repo(self.workdir / "repo")
        w1 = self.add("Work 1", workdir=str(repo), dept="eng")
        w2 = self.add("Work 2", workdir=str(repo), dept="eng")
        for w in (w1, w2):
            self.plan_and_approve(w, writes=["app.py"], grade=0)

        c1 = self.k.claim(stage="execute", employee_id=self.dev1)
        self.assertIsNotNone(c1)
        # Claim 1 wrote worktree.json and briefed the worktree path instead of main repo
        wt_file = self.home.run_dir(c1.run["id"]) / "worktree.json"
        self.assertTrue(wt_file.is_file())
        brief = json.loads((c1.brief_dir / "brief.json").read_text())
        self.assertNotEqual(brief["workdir"], str(repo))

        # Second concurrent executor targeting the same `app.py` write is fenced by path_claims
        c2 = self.k.claim(stage="execute", employee_id=self.dev2)
        self.assertIsNone(c2)

        # Submit c1 -> releases path claim so c2 can now proceed
        out = self.k.submit(c1.run["id"], {"outcome": "success", "summary": "done",
                                            "documentation": "edited", "writes": ["app.py"]})
        self.assertIn("change_set", out)
        c2_after = self.k.claim(stage="execute", employee_id=self.dev2)
        self.assertIsNotNone(c2_after)

    def test_grade_flows_into_the_promotion_so_a_non_protected_diff_can_be_critical(self):
        """A G2 approved plan outside the protected prefixes still routes to the auditor.

        `promote_worktree` is called with the work's EFFECTIVE grade (`is_critical_change` accepts
        `G2+` as its own trigger), so a two-file change to `notes/` under a G2 plan is held -- and
        the same diff under a G0/G1 plan auto-merges, which is the discriminator.
        """
        repo = _init_repo(self.workdir / "repo")
        w = self.add("Edit notes", workdir=str(repo), dept="eng")
        self.plan_and_approve(w, writes=["notes/data.txt"], grade=2)

        c = self.k.claim(stage="execute", employee_id=self.dev1)
        self.assertIsNotNone(c)
        wt = c.run["workdir"] if c.run.get("workdir") else json.loads(
            (self.home.run_dir(c.run["id"]) / "worktree.json").read_text())["worktree"]
        (Path(wt) / "notes").mkdir()
        (Path(wt) / "notes" / "data.txt").write_text("edited notes\n")
        self.write_result(c.run["id"], self.exec_env(writes=["notes/data.txt"]))
        out = self.k.submit(c.run["id"], self.exec_env(writes=["notes/data.txt"]))

        self.assertEqual(out["promotion"]["reason"], "audit_required",
                         "a G2 plan outside the protected prefixes must still be held")
        # the held work is blocked and its verify stage is cancelled
        self.assertEqual(self.status(w), "blocked")
        self.assertFalse((repo / "notes" / "data.txt").exists())
        stages = self.pipeline_of(w)
        self.assertIn(("verify", "cancelled"), stages)

        # THE CONTROL MUST SIT BELOW G2 ON THE KERNEL'S OWN ARITHMETIC, not merely propose
        # G0: `risk="low"` gives the risk floor 0, the class must have earned its novelty
        # exemption (3 verified execute outputs -- the floor is a surcharge on UNPROVEN
        # classes, and `repair` has none yet), and only then does the planner's `grade=0`
        # stand. Drop any one and an unrelated rule floors the control at G2, which would
        # prove nothing.
        for i in range(3):
            seed = self.add(f"seed repair {i}", dept="eng", risk="low", task_class="repair")
            self.plan_and_approve(seed, writes=[f"notes/s{i}.txt"], grade=2)
            cs = self.k.claim(stage="execute", employee_id=self.dev1)
            self.k.submit(cs.run["id"], self.exec_env(writes=[f"notes/s{i}.txt"]))
            self.k.verify(seed["id"], "pass", "ok")
        repo2 = _init_repo(self.workdir / "repo2")
        w2 = self.add("Edit notes again", workdir=str(repo2), dept="eng", risk="low",
                      task_class="repair")
        self.plan_and_approve(w2, writes=["notes/data.txt"], grade=0)
        c2 = self.k.claim(stage="execute", employee_id=self.dev1)
        wt2 = c2.run["workdir"] if c2.run.get("workdir") else json.loads(
            (self.home.run_dir(c2.run["id"]) / "worktree.json").read_text())["worktree"]
        (Path(wt2) / "notes").mkdir()
        (Path(wt2) / "notes" / "data.txt").write_text("plain notes\n")
        out2 = self.k.submit(c2.run["id"], self.exec_env(writes=["notes/data.txt"]))
        self.assertNotIn("audit_required", [out2["promotion"].get("reason")])
        self.assertTrue((repo2 / "notes" / "data.txt").exists())

    def test_promotion_failure_releases_the_runs_path_claims_immediately(self):
        """A terminal run holds its path claims for the whole 3600 s lease -- starved by design.

        A promotion that cannot land (a conflict) releases the run, so the paths it claimed must
        be free the same instant: the next claim for the same path succeeds without waiting.
        """
        import sqlite3
        repo = _init_repo(self.workdir / "repo")
        w = self.add("Conflict work", workdir=str(repo), dept="eng")
        self.plan_and_approve(w, writes=["app.py"], grade=0)
        c = self.k.claim(stage="execute", employee_id=self.dev1)
        self.assertIsNotNone(c)
        wt = c.run["workdir"] if c.run.get("workdir") else json.loads(
            (self.home.run_dir(c.run["id"]) / "worktree.json").read_text())["worktree"]
        (Path(wt) / "app.py").write_text("x = 2\n")

        # a competing edit lands on main behind the run's back, so its rebase conflicts
        (repo / "app.py").write_text("x = 3\n")
        _git(repo, "add", "app.py")
        _git(repo, "commit", "-m", "upstream")

        self.write_result(c.run["id"], self.exec_env(writes=["app.py"]))
        out = self.k.submit(c.run["id"], self.exec_env(writes=["app.py"]))
        self.assertEqual(out.get("outcome"), "promotion_failed")

        claims_db = self.home.runtime_dir / "claims.sqlite3"
        self.assertTrue(claims_db.is_file(), "claims must be recorded to be released")
        held = sqlite3.connect(f"file:{claims_db}?mode=ro", uri=True).execute(
            "SELECT COUNT(*) FROM path_claims WHERE owner=?", (c.run["id"],)).fetchone()[0]
        self.assertEqual(held, 0, f"run {c.run['id']} still holds {held} path claims")

        # the fence lifts on the failure, which is what the claim count cannot show: a new run
        # for the same repo+path claims immediately instead of being fenced out
        w2 = self.add("Same path again", workdir=str(repo), dept="eng")
        self.plan_and_approve(w2, writes=["app.py"], grade=0)
        c2 = self.k.claim(stage="execute", employee_id=self.dev2)
        self.assertIsNotNone(c2)

    def test_merge_audit_approval_collects_the_worktree_and_clears_the_pointer(self):
        """Approving a critical merge lands the branch AND collects its checkout.

        Without the cleanup the held worktree and its branch survive the approval, and
        `work_workdir:<work_id>` still points the next run at a directory that is gone.
        """
        repo = _init_repo(self.workdir / "repo")
        w = self.add("Audited edit", workdir=str(repo), dept="eng")
        self.plan_and_approve(w, writes=["app.py"], grade=2)
        c = self.k.claim(stage="execute", employee_id=self.dev1)
        self.assertIsNotNone(c)
        wt = c.run["workdir"] if c.run.get("workdir") else json.loads(
            (self.home.run_dir(c.run["id"]) / "worktree.json").read_text())["worktree"]
        wt_path = Path(wt)
        (wt_path / "app.py").write_text("x = 42\n")
        out = self.k.submit(c.run["id"], self.exec_env(writes=["app.py"]))

        promo = out["promotion"]
        self.assertEqual(promo["reason"], "audit_required")
        audit_id = promo["audit"]["id"]
        self.assertTrue(wt_path.is_dir(), "the held worktree must still exist before approval")
        self.assertTrue(self.home.runtime_dir.joinpath("merge-audit", f"{audit_id}.json").is_file())

        item = self.k.resolve_merge_audit(audit_id, approve=True, actor="chair")
        self.assertIn("x = 42", (repo / "app.py").read_text(), "the approval must land the diff")
        self.assertFalse(wt_path.exists(), "the approved worktree must be collected")
        _git(repo, "worktree", "prune")
        self.assertTrue(_git(repo, "worktree", "list").strip() == "" or
                        wt_path.name not in _git(repo, "worktree", "list"),
                        "the worktree must be unregistered from the repo")

        row = self.k.wconn.execute("SELECT value FROM settings WHERE key=?",
                                   (f"work_workdir:{w['id']}",)).fetchone()
        self.assertIsNone(row, "the work_workdir pointer must be cleared")

        # the work was reopened for verify rather than left blocked on a merge that already landed
        self.assertEqual(self.status(w), "open")
        self.assertTrue((repo / ".git" / "index.lock").exists() is False)


if __name__ == "__main__":
    unittest.main()
