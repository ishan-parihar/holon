"""Knowledge bases (plan docs/plans/2026-10-19-holon-knowledge-layer.md, K1 to K4): seeding, the seat policy,
commits, drafts, the CLI and MCP surfaces, and the department's context section."""

import hashlib
import io
import json
import os
import shutil
import subprocess
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from holon import cli, mcp
from holon.capabilities import context, kb
from holon.integrity import backup
from holon.execution.security import Principal
from holon.execution.service import Kernel
from tests.helpers import KernelCase


class KnowledgeBases(KernelCase):
    def setUp(self):
        super().setUp()
        self.chair = Principal("chair")
        self.cy = Principal("employee", self.dev1)  # eng
        self.ada = Principal("employee", self.ceo)  # executive
        self.slug = "pipeline"
        kb.seed(self.k, self.chair, "venture-pipeline", self.slug, "eng")

    def git_log(self, n: int) -> list[str]:
        repo = self.home.root / "kb" / self.slug
        out = subprocess.run(["git", "log", f"-{n}", "--format=%an|%s"], cwd=repo, capture_output=True, text=True)
        return out.stdout.splitlines()

    def cli(self, *argv) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = cli.main(["--home", str(self.home.root), *argv])
        return rc, out.getvalue(), err.getvalue()

    def test_kb_list_renders_org_scope_bases(self):
        # an org-scope KB has dept=None; the text table must not crash on it
        kb.seed(self.k, self.chair, "software", "orgwide", None)
        rc, out, _ = self.cli("kb", "list")
        self.assertEqual(rc, 0)
        self.assertIn("orgwide", out)
        self.assertIn("org", out)

    def test_seed_binds_to_one_department(self):
        self.assertEqual(kb.listing(self.k, self.cy)[self.slug]["dept"], "eng")
        self.assertEqual(kb.listing(self.k, self.ada), {})
        self.assertIn(self.slug, kb.listing(self.k, self.chair))
        self.assertIn("lint: clean", kb.run(self.k, self.cy, self.slug, "lint", []))
        with self.assertRaises(PermissionError):
            kb.run(self.k, self.ada, self.slug, "lint", [])

    def test_a_write_is_a_commit_by_the_seat_that_made_it(self):
        kb.run(self.k, self.cy, self.slug, "new", ["application", "--title", "Staff engineer", "--set", "employer=Acme"])
        self.assertEqual(self.git_log(1), [f"emp:{self.dev1}|new application --title Staff engineer --set employer=Acme"])

    def test_human_moves_are_refused_by_holon_including_prefixes(self):
        before = self.git_log(1)
        for flag in ("--human", "--hum", "--human=Ishan"):
            with self.assertRaises(PermissionError):
                kb.run(self.k, self.cy, self.slug, "move", ["x", "closed-won", flag, "Ishan"])
        self.assertEqual(self.git_log(1), before)

    def test_genome_refuses_a_human_only_state_without_sign_off(self):
        ou = json.loads(kb.run(self.k, self.cy, self.slug, "new", ["outcome", "--set", "venture=job"]))["id"]
        with self.assertRaisesRegex(kb.KbError, "human-only"):  # `won` is human-only: no sign-off, no move
            kb.run(self.k, self.cy, self.slug, "move", [ou, "won"])

    def test_two_writers_at_once_both_land(self):
        errors = []

        def write(title: str) -> None:
            k = Kernel(self.home)  # sqlite connections are per thread
            try:
                kb.run(k, self.cy, self.slug, "new", ["application", "--title", title, "--set", f"employer={title}"])
            except Exception as e:  # reported by the assertion below
                errors.append(e)
            finally:
                k.close()

        threads = [threading.Thread(target=write, args=(f"Role {i}",)) for i in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(self.git_log(10)), 3)  # the seed and the two writes

    def test_drafts_are_checked_and_only_the_chair_promotes(self):
        self.assertTrue(kb.draft(self.k, self.cy, "pipeline-lite", "venture-pipeline")["pass"])
        self.assertTrue(kb.check(self.k, self.cy, "pipeline-lite")["pass"])
        with self.assertRaises(PermissionError):
            kb.promote(self.k, self.cy, "pipeline-lite")
        with self.assertRaises(PermissionError):
            kb.draft(self.k, Principal("anonymous"), "other-lite", "venture-pipeline")
        promoted = kb.promote(self.k, self.chair, "pipeline-lite")
        self.assertTrue(Path(promoted["file"]).exists())
        kb.seed(self.k, self.chair, "pipeline-lite", "lite", "eng")
        self.assertIn("lite", kb.listing(self.k, self.chair))

    def test_the_department_wake_stays_within_the_cap(self):
        # measured: a fresh venture-pipeline `genome wake` is 558 chars, under WAKE_CAP
        text = kb.wake_for_dept(self.home, "eng")
        self.assertIn(f"### kb/{self.slug}\n", text)
        self.assertLessEqual(len(text.split(f"### kb/{self.slug}\n", 1)[1]), kb.WAKE_CAP)
        self.assertEqual(kb.wake_for_dept(self.home, "executive"), "")

    def test_context_adds_the_section_and_degrades_on_a_broken_registry(self):
        bundle = context.Bundle()
        context._kb(self.home, "eng", bundle)
        self.assertEqual([t for t, _ in bundle.sections],
                         ["Knowledge bases (routing, your department, then the organization)"])
        broken = Path(self.home.root / "kb" / "registry.json")
        broken.write_text("{")
        bundle = context.Bundle()
        context._kb(self.home, "eng", bundle)
        self.assertEqual(bundle.sections, [])
        self.assertIn("knowledge bases unavailable", bundle.degraded[0])

    def test_the_routing_map_names_every_kb_and_its_one_call_hint(self):
        rows = kb.routing(self.home)
        self.assertEqual([r["slug"] for r in rows], [self.slug])
        self.assertEqual(rows[0]["dept"], "eng")
        bundle = context.Bundle()
        context._kb(self.home, "eng", bundle)
        body = bundle.sections[0][1]
        self.assertIn(f"kb/{self.slug} [eng", body)
        self.assertIn(f"holon kb run {self.slug} ask", body)

    def test_search_answers_from_the_department_and_org_scopes_only(self):
        # seed writes an `application` entity; ask --index over the dept KB must surface it,
        # and a department the task does not belong to must contribute nothing.
        kb.run(self.k, self.cy, self.slug, "new", ["application", "--title", "Staff engineer",
                                                 "--set", "employer=Acme"])
        hits = kb.search(self.home, "staff engineer application", dept="eng")
        self.assertTrue(any(h["kb"] == self.slug and h["kind"] == "entity" for h in hits),
                        f"expected an entity hit from kb/{self.slug}: {hits}")
        self.assertTrue(all(h["scope"] in ("eng", "org") for h in hits))
        self.assertEqual(kb.search(self.home, "staff engineer application", dept="executive"), [])

    def test_search_is_fail_open_on_a_kb_without_an_index_or_config(self):
        repo = self.home.root / "kb" / self.slug
        (repo / "genome.toml").unlink()
        self.assertEqual(kb.search(self.home, "anything", dept="eng"), [])

    def test_search_queries_kbs_on_a_bounded_parallel_pool(self):
        """Wave B: `genome ask --index` per KB ran SERIALLY — N KBs meant up to N×20s inside
        every context compile. The fan-out now runs on a bounded pool; this pins both the
        concurrency (two KBs in flight at once) and the deterministic registry-order output."""
        import time
        kb.seed(self.k, self.chair, "software", "orgwide", None)   # second candidate KB
        inflight = {"now": 0, "max": 0}
        lock = threading.Lock()

        def fake_ask(repo, query, timeout):
            with lock:
                inflight["now"] += 1
                inflight["max"] = max(inflight["max"], inflight["now"])
            time.sleep(0.15)
            with lock:
                inflight["now"] -= 1
            return {"hits": [{"path": "a.md", "start": 1, "end": 2, "heading": "H"}],
                    "entities": []}

        with mock.patch.object(kb, "_ask_index", side_effect=fake_ask):
            hits = kb.search(self.home, "q", dept="eng", k=10)
        self.assertEqual(inflight["max"], 2, "the two KBs must be queried concurrently")
        self.assertEqual([h["kb"] for h in hits], ["orgwide", self.slug],
                         "hits stay in registry order regardless of completion order")

    def test_a_stage_in_the_department_compiles_with_its_kb(self):
        t = self.add("Ship the pipeline", dept="eng")
        stage = self.k.work.stages(t["id"])[0]
        md, meta = context.compile_context(self.home, self.k.work, self.k.memory, stage["id"])
        self.assertIn(f"### kb/{self.slug}", md)
        self.assertIn("Knowledge bases (routing, your department, then the organization)",
                      meta["sections"])

    def test_the_instance_backup_carries_the_kbs(self):
        out = backup.backup(self.k, str(self.tmp / "backups"))["path"]
        self.assertTrue((Path(out) / "kb" / self.slug / "genome.toml").exists())
        self.assertEqual(backup.verify(out)["corrupt"], [])

    def test_the_actor_classes_hold_on_the_cli_and_mcp(self):
        key = self.k.auth.issue_employee_key(self.dev1)
        with mock.patch.dict(os.environ, {"HOLON_KEY": key, "HOLON_HOME": str(self.home.root)}):
            self.assertEqual(self.cli("kb", "seed", "venture-pipeline", "other", "--dept", "eng")[0], cli.FORBIDDEN)
            self.assertEqual(self.cli("kb", "blueprint", "promote", "x")[0], cli.FORBIDDEN)
            self.assertEqual(self.cli("kb", "list")[0], 0)
            self.assertEqual(self.cli("kb", "run", self.slug, "move", "x", "closed-won", "--human", "Ishan")[0],
                             cli.FORBIDDEN)
            kb.run(self.k, self.cy, self.slug, "new", ["application", "--title", "Acme Corp", "--set", "employer=Acme Corp"])
            is_error, text = mcp.call("holon_kb_run", {"slug": self.slug, "verb": "find", "tokens": ["application"]})
            self.assertFalse(is_error, text)
            self.assertIn("Acme Corp", text)
        # FLOOR of what any employee's stage opens: `kb run` is the door an employee at any
        # posture is sent through, and `kb list` is the read beside it. Everything else in the
        # family is a write, so an observe stage's `kb` door carries `list` and no `run`.
        # MEASURED 2026-12-02 the observe filter was a no-op: `kb run` (mutating) reached every
        # posture, and this test asserted the family existed rather than that its action enum
        # respected the posture. It now checks the doctrine the door must keep.
        names = {t["name"] for t in mcp.tools()}
        self.assertIn("holon_kb", names)
        self.assertNotIn("holon_kb_seed", names)
        self.assertNotIn("holon_kb_blueprint_promote", names)
        observe = {t["name"]: t for t in mcp.tools(stage="observe")}
        kb_observe = observe["holon_kb"]["inputSchema"]["properties"]["action"]["enum"]
        self.assertNotIn("run", kb_observe, "an observe stage's kb door carries no write")
        self.assertNotIn("holon_kb_blueprint_promote", names)


class GenomePin(unittest.TestCase):
    """The vendored CLI a KB runs and the distribution's own scripts/genome must be the same build.

    They drifted once: scripts/genome was re-pinned twice while holon/vendor/genome.py stayed on the
    previous release, so `holon kb run <slug> lint` linted with older rules than `scripts/genome lint`
    — a KB could pass Holon's check and fail the repo's own gate. The checksum pin catches a
    hand-edited vendored copy; this test catches the two copies drifting apart.
    """

    def test_the_vendored_cli_is_the_same_build_as_scripts_genome(self):
        """The distribution's own entry point reads the one copy of the CLI.

        This test started life asserting two byte-identical files, which every re-pin re-
        duplicated: a rule engine whose only job is to keep a copy of another rule engine
        in sync is entropy with a test around it. The copy is gone now -- `scripts/genome`
        is a symlink to `holon/vendor/genome.py` -- so what this asserts is that the link
        still resolves and still reads the same bytes. A re-pin is one write."""
        repo = Path(__file__).resolve().parents[1]
        vendored = repo / "holon" / "vendor" / "genome.py"
        shipped = repo / "scripts" / "genome"
        self.assertTrue(vendored.exists(), "the vendored CLI is missing")
        self.assertTrue(shipped.exists(), "scripts/genome is missing")
        self.assertEqual(vendored.resolve(), shipped.resolve(),
                         "scripts/genome no longer resolves to the vendored CLI: the one copy of "
                         "the genome is at holon/vendor/genome.py, and this must point at it")
        self.assertEqual(vendored.read_bytes(), shipped.read_bytes(),
                         "scripts/genome does not read the vendored CLI's bytes: the symlink is "
                         "broken or a second copy was dropped back into place")

    def test_the_recorded_version_matches_the_vendored_cli(self):
        """The provenance comment named a build three re-vendors stale (2026-11-16).

        `kb.py` records which upstream build was vendored. It said "genome 2026.10.27-13 (the
        outline family, vendored in 6c3542c)" while the tree had been re-vendored four times and
        `VERSION` inside the file said 2026.11.05-15 -- so the one line naming the baseline for a
        re-vendor named a build three versions old. Nothing checked it, and the checksum pin cannot:
        the pin moves WITH the file, so it is always consistent with a stale comment.

        A checksum answers "is this the file I pinned". It cannot answer "is the record of where
        this file came from still true". That is a second fact, and it needs its own check.
        """
        import re
        from holon.capabilities import kb
        m = re.search(r'^VERSION = "([^"]+)"', kb.GENOME.read_text(), re.M)
        self.assertIsNotNone(m, "the vendored CLI must declare a VERSION")
        # Only the PROVENANCE LINE is checked, not the whole preamble. A note that explains the
        # history quotes the version it replaced, so a substring search over the paragraph passes
        # on a stale baseline -- which is exactly the state this guard exists to catch. The first
        # `# genome <version>` line is the one that names the baseline a re-vendor starts from.
        line = next((ln for ln in Path(kb.__file__).read_text().splitlines()
                     if ln.startswith("# genome ")), None)
        self.assertIsNotNone(line, "kb.py must record which genome build was vendored")
        self.assertIn(m.group(1), line,
                      f"the provenance line must name the vendored VERSION {m.group(1)}; it reads "
                      f"{line!r}, so a re-vendor would start from the wrong baseline")

    def test_the_pinned_checksum_matches_the_vendored_cli(self):
        digest = hashlib.sha256(kb.GENOME.read_bytes()).hexdigest()
        self.assertEqual(digest, kb.GENOME_SHA256,
                         f"the vendored CLI's checksum moved: update GENOME_SHA256 (now {digest})")

    def test_a_re_vendor_has_not_wiped_the_local_rules(self):
        """A re-vendor drops the rules upstream does not carry, and nothing says so.

        Measured 2026-11-03: the vendored CLI was re-pinned three times inside three hours,
        and each time the F1 rules (the W00A/W00B suppression audit and its helpers) and the
        W006 date strip vanished with it. `holon lint` never opens `holon/vendor/`, so the
        distribution's strict gate reported 0 errors and 0 warnings while 21 of 27 of this
        module failed -- the gate everyone runs was blind and the gate nobody runs was red.

        This guard closes that seam: the LOCAL rules must be present in the vendored copy, so
        the next re-vendor is caught by one fast test instead of an eight-minute suite. The
        repair is `scripts/genome_apply_f1.py`, whose --check mode reports this same state."""
        src = kb.GENOME.read_text()
        rules = {
            "the W00A/W00B suppression audit": "W00A",
            "the reasoned-entry helper": "def _reasoned_entries(",
            "the reason predicate": "def _is_reasoned(",
            "the W006 date strip": "The dates are not part of the question",
        }
        missing = sorted(name for name, marker in rules.items() if marker not in src)
        self.assertEqual([], missing,
                         f"a re-vendor dropped the rules this distribution adds locally: "
                         f"{missing}. Re-apply them with "
                         f"`python3 scripts/genome_apply_f1.py` (use --check to confirm first)")
        # the audit must read the config's RAW text: the rebuilt Cfg carries no `cfg_file`
        # attribute, so the call the 2026-10-28 build used would leave `raw_cfg` empty on
        # every run -- exempting nothing and firing on every live repo, the exact
        # false-positive class this rule exists to end.
        self.assertIn("read_text(", src,
                      "the suppression audit must read the config's raw text from disk: the "
                      "parser strips inline comments, so parsed entries look unexplained and "
                      "every live repo's reasoned suppression would fire")
        self.assertNotIn("cfg.cfg_file", src,
                         "the rebuilt Cfg carries no cfg_file: this call silently reads nothing")

    def test_a_stale_pointer_ignore_is_finding_w00a(self):
        """F1 (2026-10-27 gaps outline-plan): a `pointer_ignore` suppression whose path NOW
        EXISTS suppresses nothing but still hides the check it once excused.

        Measured during the two-repo consolidation: a pointer_ignore list carried names the
        repo itself also carried, and the failures it was excusing -- archive files with no
        INDEX rows, an orphan STATUS page -- were both invisible for two days and both real
        defects. The guard reads the rule's own source the way `DuplicateQuestionRule` does,
        so it cannot silently pass if the rule moves or is dropped.
        """
        import re
        src = kb.GENOME.read_text()
        # Upstream 2026.12.06-2 ported the F1 rule as `lint_pointer_ignore(cfg)`, a named
        # function lint_core calls — same coverage, different shape than the grafted block
        # this test first read. The property under test is unchanged: the audit reads the
        # config's RAW text (the parser strips inline comments, so parsed entries look
        # unexplained and every live repo's reasoned suppression would fire), and it runs
        # for every repo, not only ones with the ops module.
        lo = src.index("def lint_pointer_ignore(")
        hi = src.index("\ndef ", lo + 10)
        block = src[lo:hi]
        self.assertIn("W00A", block)
        self.assertIn("W00B", block)
        # bare names and instance paths are exempt: nothing on disk can be checked against them
        self.assertIn('if "/" not in rel', block)
        self.assertIn('token.startswith(("$", "~"))', block)
        # and an entry carrying an inline reason is exempt: the audit reads the raw file,
        # and a reasoned suppression is a dated decision a reviewer can read. Measured
        # 2026-10-28: without this arm the rule fired on all four live genome repos,
        # every one of which carries reasons -- the fourth false-positive class.
        self.assertIn("read(", block,
                      "the audit must read the config's raw text from disk; the parser strips "
                      "inline comments, so parsed entries look unexplained and every live "
                      "repo's reasoned suppression would fire")
        self.assertIn("_reasoned_entries(raw_cfg", block)
        self.assertIn("_is_reasoned(token, reasoned)", block)
        # and the suppression list is consulted from lint_core, not only lint_ops: the
        # consolidation's own repo runs [agents, core, records], so a rule living only in
        # lint_ops would never fire on it
        core_lo = src.index("def lint_core")
        core_hi = src.index("\ndef ", core_lo + 10)
        self.assertIn("lint_pointer_ignore(cfg)", src[core_lo:core_hi],
                      "the stale-suppression rule must be called from lint_core, which "
                                     "runs for every repo; a rule in lint_ops only runs for "
                                     "repos that carry the ops module")

    def test_w00a_fires_and_w00b_fires_and_a_bare_name_does_not(self):
        """The rule discriminates: W00A for a stale suppression, W00B for a half-alive one,
        silence for a bare name and for any entry carrying an inline reason. Proven on a
        synthetic tree: docs/PRESENT.md exists (W00A), docs/absent.md's directory exists but
        the file does not (W00B), BRIEF.md is bare, and cron-jobs/*.md is BOTH reasoned (exempt)
        and glob-matched against a real file it suppresses."""
        import subprocess
        import sys
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs").mkdir()
            (root / "cron-jobs").mkdir()
            (root / "docs" / "PRESENT.md").write_text("# present\n")
            (root / "cron-jobs" / "real.md").write_text("# job\n")
            (root / "genome.toml").write_text(
                '[genome]\nmodules = ["core"]\n\n[core]\n'
                'pointer_ignore = [\n'
                '  "docs/PRESENT.md",\n'
                '  "docs/absent.md",\n'
                '  "BRIEF.md",\n'
                '  "cron-jobs/*.md",     # arch cron-sync owned\n'
                ']\n')
            out = subprocess.run(
                [sys.executable, str(kb.GENOME), "lint"],
                cwd=root, capture_output=True, text=True)
            self.assertIn("W00A", out.stdout)
            self.assertIn("docs/PRESENT.md", out.stdout)
            self.assertIn("W00B", out.stdout)
            self.assertIn("docs/absent.md", out.stdout)
            self.assertNotIn("`BRIEF.md`", out.stdout,
                             "a bare name has no directory to check against: it must not fire")
            self.assertNotIn("cron-jobs", out.stdout,
                             "an entry with an inline reason is an auditable decision, not an "
                             "unexplained suppression: it is exempt even when it suppresses "
                             "real files (a false positive here is the fourth entry in the "
                             "ledger, and trains operators to disregard the pack)")

    def test_the_plan_the_code_cites_exists_and_names_the_phases(self):
        """`holon/capabilities/kb.py` cites `docs/plans/2026-10-19-holon-knowledge-layer.md` as
        its plan. The citation pointed at a file that did not exist: the module's own docstring
        named a plan no reader could open, and the phases it names (K1 to K4) were only in the
        code's section comments. The document exists, and its claims are checked against the
        code — a plan nobody can open is not a plan."""
        repo = Path(__file__).resolve().parents[1]
        plan = repo / "docs" / "plans" / "2026-10-19-holon-knowledge-layer.md"
        self.assertTrue(plan.exists(), "the plan the KB module cites is missing")
        text = plan.read_text()
        for phase in ("K1", "K2", "K3", "K4"):
            self.assertIn(f"**{phase}**", text, f"the plan does not describe {phase}")
        # the verbs the plan names are the ones the kernel accepts
        for verb in kb.READ_VERBS + kb.WRITE_VERBS:
            self.assertIn(verb, text, f"the plan does not name the verb {verb!r}")
        # and the plan's own claims about the seat policy hold
        self.assertIn("The seat policy", text)


class OrgScope(KernelCase):
    """F5 and F6 (2026-10-21 reachability audit): the organization's own knowledge base.

    A KB bound to no department is the distribution's law and history rather than one department's
    material. Every employee must be able to read it — a rule an agent is judged against but cannot
    read is the defect F3 measured — and none may write it, because what every employee reads as law
    is the Chair's to widen.
    """

    def setUp(self):
        super().setUp()
        self.chair = Principal("chair")
        self.cy = Principal("employee", self.dev1)  # eng
        self.ada = Principal("employee", self.ceo)  # executive: another department entirely

    def seed_org(self, slug="org"):
        return kb.seed(self.k, self.chair, "software", slug, None)

    def test_an_org_scoped_kb_is_readable_by_every_employee_and_writable_by_none(self):
        self.seed_org()
        entry = kb._entry(self.home, "org")
        self.assertIsNone(entry["dept"], "an organization KB binds to no department")
        # every principal reads it: the read verb returns without a PermissionError
        for who in (self.cy, self.ada, self.chair):
            kb.run(self.k, who, "org", "ask", ["scope"])
        # and an employee may not write it, at any write verb
        with self.assertRaises(PermissionError):
            kb.run(self.k, self.cy, "org", "new", ["note", "title", "body"])

    def test_an_employee_may_not_write_the_organizations_kb(self):
        self.seed_org()
        for verb in kb.WRITE_VERBS:
            with self.subTest(verb=verb):
                try:
                    kb.run(self.k, self.cy, "org", verb, ["x", "y"])
                except PermissionError as e:
                    self.assertIn("Chair", str(e))
                else:
                    self.fail(f"{verb} on an org KB must be the Chair's alone")

    def test_a_department_kb_stays_bound_to_its_department(self):
        """The fix is scoped, not a widening: a department's KB is still invisible to other
        departments. Widening the org scope must not have widened a department's."""
        kb.seed(self.k, self.chair, "software", "eng", "eng")
        with self.assertRaises(PermissionError):
            kb.run(self.k, self.ada, "eng", "ask", ["scope"])
        kb.run(self.k, self.cy, "eng", "ask", ["scope"])   # its own department, fine

    def test_a_unique_slug_prefix_resolves_so_one_call_is_enough(self):
        """F3's second half: `kb run org ask "…"` must be one call. The resolution is a unique
        prefix, and an ambiguous one is refused rather than silently picking."""
        self.seed_org()
        self.assertEqual(kb._entry(self.home, "o")["blueprint"], "software")
        self.assertEqual(kb._entry(self.home, "org")["blueprint"], "software")
        kb.seed(self.k, self.chair, "software", "ops-notes", "eng")
        with self.assertRaises(kb.KbError):
            kb._entry(self.home, "o")   # org and ops-notes both start with `o`
        with self.assertRaises(LookupError):
            kb._entry(self.home, "nope")

    def test_the_brief_carries_the_organizations_own_wake(self):
        """F6: `genome wake`'s register and health line — the highest-value context for a body
        working in this repository — was computed for free and carried by no brief."""
        self.seed_org()
        bundle = context.Bundle()
        context._kb(self.home, "eng", bundle)
        titles = [t for t, _ in bundle.sections]
        self.assertTrue(any("the organization" in t for t in titles), titles)
        body = dict(bundle.sections)["Knowledge bases (routing, your department, then the organization)"]
        self.assertIn(f"### kb/org", body)

    def test_recall_joins_the_law_the_distribution_states(self):
        """F3: `recall` joined memory, episodes, skills, playbooks and gold standards, and reached
        none of the documents that state the rules an agent is audited against. It now answers both
        halves of one question in one call."""
        self.seed_org()
        docs = self.home.root / "kb" / "org" / "docs"
        docs.mkdir(parents=True, exist_ok=True)
        src = Path(__file__).resolve().parents[1] / "docs" / "BYLAWS.md"
        shutil.copyfile(src, docs / "BYLAWS.md")
        # `ask` scans the files the agent contract points at, so the KB names its law there
        agents = self.home.root / "kb" / "org" / "AGENTS.md"
        agents.write_text("| what a department may reach | `docs/BYLAWS.md` |\n")
        hits = self.k.kb_search("what a department may reach")
        self.assertTrue(hits, "the KB search found nothing")
        self.assertIn("docs/BYLAWS.md:", hits[0])
        self.assertRegex(hits[0], r"\d+-\d+")
        # and through the CLI surface an agent actually calls
        from holon import cli
        out = io.StringIO()
        with redirect_stdout(out):
            cli.main(["--home", str(self.home.root), "--json", "recall", "what a department may reach"])
        markdown = json.loads(out.getvalue())["markdown"]
        self.assertIn("Knowledge bases", markdown)
        self.assertIn("BYLAWS.md:", markdown)

    def test_recall_degrades_to_silence_when_no_kb_is_seeded(self):
        """A KB is optional context, never a dependency: recall must still answer from memory,
        episodes and skills with none seeded, and with none it says so."""
        self.assertEqual(self.k.kb_search("anything"), [])
        from holon import cli
        out = io.StringIO()
        with redirect_stdout(out):
            cli.main(["--home", str(self.home.root), "--json", "recall", "greeting"])
        self.assertNotIn("Knowledge bases", out.getvalue())


class GenomeSingleSource(unittest.TestCase):
    """One CLI, one copy. The genome is a 5893-line rule engine and it lives twice: the kernel's
    knowledge-base layer runs `holon/vendor/genome.py`, the distribution's own lint runs
    `scripts/genome`, and both are 350,867 bytes.

    The existing guard detects the drift but cannot prevent it, so it has been the wrong shape
    from the start: it asserts the two copies are equal, which every re-pin re-duplicates. A rule
    engine whose only job is to keep a copy of another rule engine in sync is entropy with a test.
    The 2026-10-20 ledger row it was written for is real, and the fix is not equality -- it is one
    path.

    The contract: the second copy does not exist as a second copy. One file holds the CLI and
    every consumer resolves it through `kb.GENOME`, so a re-pin is one write the kernel also sees.
    """

    def test_the_genome_cli_exists_exactly_once(self):
        repo = Path(__file__).resolve().parents[1]
        copies = [p for p in (repo / "holon" / "vendor" / "genome.py", (repo / "scripts" / "genome"))
                  if p.exists() and not p.is_symlink()]
        self.assertEqual(1, len(copies),
                         f"the genome CLI is duplicated: {[str(c) for c in copies]}. Keep the "
                         "vendored copy (kb.GENOME's path) and make the other a symlink or a "
                         "resolver, so a re-pin is one write")
        # Deleting the operator-facing path leaves exactly one copy, so the count above passes
        # and the thing went unnoticed: `scripts/genome` is the entry point the docs and F3/F4's
        # requirement rows command against (`python3 scripts/genome lint`), and a symlink that is
        # gone is a documented interface that answers "No such file". Measured 2026-10-24: with
        # the link removed this guard reported OK while `python3 scripts/genome --help` could not
        # open the file and the vendored path still worked -- silent breakage of one of two doors.
        # Both halves are now asserted: one real copy, and the documented alias resolving to it.
        entry = repo / "scripts" / "genome"
        self.assertTrue(entry.exists(),
                        "scripts/genome is gone: the entry point the docs name is broken "
                        "(restore the symlink to holon/vendor/genome.py)")
        self.assertEqual((repo / "holon" / "vendor" / "genome.py").resolve(),
                         entry.resolve(),
                         "scripts/genome no longer resolves to the vendored copy: a re-pin of "
                         "one is not a re-pin of the other")


class DuplicateQuestionRule(unittest.TestCase):
    """W006 compares two plans' H1 headings by token overlap, and the date tokens it tokenized were
    noise: measured on this distribution, `# 2026-10-24: the outline-plan for the remaining
    implementation gaps` against `# 2026-10-17: the KB work — remaining implementation gaps
    (register)` scores exactly 0.50, which is the threshold, and four of those six tokens are
    `2026`, `implementation`, `remaining` and `gaps` -- a year and the two words every gap record
    shares. The two plans answer questions about the knowledge-base layer and about the whole
    distribution's remaining work, so the warning pointed the operator at a duplication that does
    not exist, on the one document pair a reader would most likely open.

    A false positive from this pack teaches every operator to disregard that pack, and this is the
    third of its class in the ledger (H10's five false `class.unstaffed` errors, `scope.stray`'s
    nested-workdir false positive). The rule must not count a date.

    The contract: heading tokens carry their year off the head, so what is compared is the
    question, and what the rule does when two plans genuinely ask one question is unchanged.
    """

    VOCAB = ("2026-10-24: the outline-plan for the remaining implementation gaps",
             "2026-10-17: the KB work — remaining implementation gaps (register)",
             "2026-10-24: the remaining implementation gaps")

    def _tokens(self, head):
        """Tokenize the way W006 does, as its own source is written today.

        A guard that re-implements the rule in its own words passes whether or not the rule
        changes -- the shape the entropy audit's rewritten guards were correcting, when a guard
        asserted a constant's value and survived every mutation of the behaviour. So this reads
        the rule: the regex it compiles, and whether it strips dates first, both taken from the
        W006 block itself rather than from a comment about it. If the rule moves, this guard
        cannot silently start passing.
        """
        import re
        src = (Path(__file__).resolve().parents[1] / "holon" / "vendor" / "genome.py").read_text()
        lo = src.index("duplicate-question plans")
        hi = src.index("out += lint_outward(cfg)", lo)
        block = src[lo:hi]
        m = re.search(r"set\(re\.findall\(r\"(.+?)\".*?\)\)\)", block, re.DOTALL)
        self.assertIsNotNone(m, "the W006 tokenizing expression is no longer where this guard "
                                "reads it: the rule moved, so this guard must be re-pointed")
        head_l = head.lower()
        if "re.sub" in block:                      # dates stripped before tokenizing
            head_l = re.sub(r"\b\d[\d-]*\d?\b", " ", head_l)
        return set(re.findall(m.group(1), head_l))

    def test_a_date_is_not_one_of_the_words_a_question_is_built_from(self):
        for head in self.VOCAB:
            tokens = self._tokens(head)
            self.assertNotIn("2026", tokens,
                             f"{head!r}: the year tokenized as one of the question's words; two "
                             "plans sharing only a year read as duplicates")
            for tok in tokens:
                self.assertFalse(tok.isdigit(),
                                 f"{tok!r} from {head!r} carries no part of a question")

    def test_two_plans_about_different_subjects_are_not_a_duplicate(self):
        # what W006 compares today, with the digits gone
        a = self._tokens(self.VOCAB[0]) - {t for t in self._tokens(self.VOCAB[0]) if t.isdigit()}
        b = self._tokens(self.VOCAB[1]) - {t for t in self._tokens(self.VOCAB[1]) if t.isdigit()}
        score = len(a & b) / len(a | b)
        self.assertLess(score, 0.5,
                        f"two plans about different subjects score {score:.2f}, at or over the "
                        "0.5 threshold: the rule reports a duplication that does not exist")

    def test_two_plans_that_do_ask_one_question_still_are(self):
        a = self._tokens(self.VOCAB[2])
        b = self._tokens(self.VOCAB[0]) - {t for t in self._tokens(self.VOCAB[0]) if t.isdigit()}
        # the self-comparison must still trip it: an unchanged rule, on a real duplication
        score = len(a & b) / len(b)
        self.assertGreaterEqual(score, 0.5,
                                "the rule no longer fires on two plans that really do ask the "
                                "same question")
