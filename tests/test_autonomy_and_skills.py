"""Autonomy policy, the department bylaws (roles, profiles, slots), and the skills library."""

import io
import json
import re
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from holon import cli
from holon.core import vocab
from holon.execution import autonomy, bylaws
from holon.execution.org import OrgError
from tests.helpers import JD, KernelCase

STREAK = "[grading]\nnovelty_min_verified = 0\n[autonomy]\npromote_after = 2\n"


def streak(case, n=2):
    out = None
    for i in range(n):
        # `improvement` is HOD-altitude work: the 4-tier router sends its approval
        # to the department head — an employee decider whose verified record is
        # what earns the widening. The CEO authors the plan so the head is not
        # deciding their own work ("nobody decides their own plan").
        t = case.add(f"tidy {i}", dept="eng", task_class="improvement", risk="low",
                     assignee=case.ceo)
        c = case.k.claim("plan", case.ceo, task_id=t["id"])
        case.k.submit(c.run["id"], case.plan_env(grade="G1", writes=[], assignee=case.dev1))
        c = case.k.claim("approve", case.hod)
        case.k.submit(c.run["id"], {"decision": "approve", "note": "fine"})
        c = case.k.claim("execute", case.dev1)
        case.k.submit(c.run["id"], case.exec_env())
        c = case.k.claim("verify", case.dev2)
        out = case.k.submit(c.run["id"], {"verdict": "pass", "note": "ok"})
    return out


class Policy(unittest.TestCase):
    def test_presets_layers_and_department_overrides(self):
        cfg = {"autonomy": {"verify_sample_rate": 0.5, "dept": {"ops": {"mode": "autonomous", "trusted_after": 3}}}}
        org = autonomy.policy(cfg)
        self.assertEqual((org["mode"], org["widen_approver"], org["verify_sample_rate"]), ("supervised", "chair", 0.5))
        ops = autonomy.policy(cfg, "ops")
        self.assertEqual((ops["mode"], ops["widen_approver"], ops["auto_promote_cap"], ops["trusted_after"]),
                         ("autonomous", "auto", 4, 3))
        self.assertEqual(autonomy.policy(cfg, "other")["mode"], "supervised")

    def test_legacy_authority_section_and_validation(self):
        self.assertEqual(autonomy.policy({"authority": {"promote_after": 4}})["promote_after"], 4)
        with self.assertRaises(ValueError):
            autonomy.policy({"autonomy": {"mode": "yolo"}})
        with self.assertRaises(ValueError):
            autonomy.policy({"autonomy": {"verify_sample_rate": 2}})

    def test_sampling_is_deterministic_and_close_to_rate(self):
        hits = sum(autonomy.sampled(f"k{i}", 0.2) for i in range(5000))
        self.assertTrue(900 < hits < 1100, hits)
        self.assertEqual(autonomy.sampled("x", 0.2), autonomy.sampled("x", 0.2))
        self.assertFalse(any(autonomy.sampled(f"k{i}", 0.0) for i in range(100)))


class AutonomousPromotion(KernelCase):
    config = STREAK + "mode = \"autonomous\"\n"

    def test_autonomous_mode_widens_without_a_proposal(self):
        before = self.k.org.authority_of(f"emp:{self.hod}", "improvement")
        change = streak(self)["authority_change"]
        self.assertTrue(change["applied"])
        self.assertEqual(change["to"], before + 1,
                         "autonomous: the head's verified record earns the next grade with no proposal")
        self.assertEqual(self.k.org.authority_of(f"emp:{self.hod}", "improvement"), before + 1)


class DelegatedWidening(KernelCase):
    config = "[autonomy]\nmode = \"delegated\"\n"

    def test_ceo_decides_widenings_but_never_its_own(self):
        hod = self.k.set_authority(f"emp:{self.hod}", "*", 2, "asked by the HOD", requested_by=f"emp:{self.hod}")
        self.assertEqual((hod["applied"], hod["approver"]), (False, f"emp:{self.ceo}"))
        ceo = self.k.set_authority(f"emp:{self.ceo}", "*", 3, "asked by the CEO", requested_by=f"emp:{self.ceo}")
        self.assertEqual(ceo["approver"], "chair")
        again = self.k.set_authority(f"emp:{self.hod}", "*", 2, "asked twice", requested_by=f"emp:{self.hod}")
        self.assertEqual(again["proposal"], hod["proposal"], "one pending proposal per change")
        narrowed = self.k.set_authority(f"emp:{self.ceo}", "*", 0, "incident", requested_by="kernel")
        self.assertTrue(narrowed["applied"], "narrowing never waits")
        self.k.reject(ceo["proposal"], "not yet")
        self.assertEqual(self.k.work.work_of(ceo["proposal"])["status"], "cancelled")


class VerifySampling(KernelCase):
    config = "[grading]\nnovelty_min_verified = 0\n"

    def _g0(self, i, rate_hit=None):
        t = self.add(f"operation {i}", dept="eng", task_class="operation", risk="low")
        self.plan_and_approve(t, assignee=self.dev1, writes=[], grade="G0")
        # THE PRECONDITION, AND IT IS THE CHAIR'S. `_sample_verification` only consults the
        # department's sampling policy for a task whose automation is in `production`: the flip is
        # what grants the right to be sampled, and `lifecycle.state_of` returns None for a task no
        # row governs. These tests asserted sampling without declaring anything, so the kernel
        # correctly verified every result and the assertion read `False`.
        #
        # The guard is NOT weakened to suit them. What was stale was the fixture: it predates the
        # production gate (R4, and the round-34 split-brain closure named in the comment at
        # service.py:1893). Declaring the row here keeps the test about sampling, which is what it
        # was written to measure, instead of about who may flip a lifecycle.
        #
        # `probed=True` is the SAME move for R5, which landed after this fixture was written: only
        # `testing -> production` needs the twice-run regression probe (`lifecycle.set_state`), and
        # without it the flip raises -- measured 2026-11-23, these two tests errored with
        # "has a dossier attached but its twice-run regression probe never ran". The rule is
        # deliberate and stays; the fixture asserts the precondition instead of tripping over it.
        lc = self.k.lifecycle
        if lc is not None:
            lc.declare("operation", t["id"], actor="chair")
            lc.set_state("operation", t["id"], "testing", actor="chair")
            lc.set_state("operation", t["id"], "production", actor="chair", dossier="d", probed=True)
        c = self.k.claim("execute", self.dev1)
        return t, c, self.k.submit(c.run["id"], self.exec_env())

    def test_trusted_g0_is_verified_on_a_sample_only(self):
        self.k.config["autonomy"] = {"trusted_after": 2, "verify_sample_rate": 0.0}
        for i in range(2):  # build trust: verified passes
            t, _, out = self._g0(i)
            self.assertFalse(out["verification_skipped"])
            self.k.verify(t["id"], "pass", "ok")
        t, c, out = self._g0(9)
        self.assertTrue(out["verification_skipped"])
        self.assertEqual(self.status(t), "done")
        res = self.k.work.last_execute_output(t["id"])
        self.assertEqual((res["verified"], res["verified_by"]), (None, "sampling"))
        self.assertEqual(self.k.work.executor_streak(self.dev1, "operation"), 2, "unverified work earns no trust")

    def test_untrusted_or_graded_work_is_always_verified(self):
        self.k.config["autonomy"] = {"trusted_after": 0, "verify_sample_rate": 0.0}
        t = self.add("bigger", dept="eng", task_class="operation", risk="normal")
        self.plan_and_approve(t, assignee=self.dev1, writes=[], grade="G1")
        c = self.k.claim("execute", self.dev1)
        self.assertFalse(self.k.submit(c.run["id"], self.exec_env())["verification_skipped"])

    def test_a_refused_success_is_never_closed_by_sampling(self):
        """H-03, back half: the fold puts refusals in the stored result's blockers, and a result
        with blockers keeps its verifier — sampling may close trusted work, never a decision."""
        self.k.config["autonomy"] = {"trusted_after": 1, "verify_sample_rate": 0.0}
        t, _, out = self._g0(1)                       # build trust: one verified pass
        self.assertFalse(out["verification_skipped"])
        self.k.verify(t["id"], "pass", "ok")
        t2, _, out2 = self._g0(2)
        self.assertTrue(out2["verification_skipped"], "control: a clean trusted success closes unverified")
        t3 = self.add("operation refused", dept="eng", task_class="operation", risk="low")
        self.plan_and_approve(t3, assignee=self.dev1, writes=[], grade="G0")
        # THIS ONE MUST BE IN `production` TOO. It is built with `self.add` rather than `_g0`, so it
        # carried no lifecycle row -- and `_sample_verification` returns at the production gate
        # before it ever reads `blockers`. The test therefore passed with the H-03 check DELETED,
        # which is the definition of a guard that is not a guard: measured 2026-11-23 by removing
        # `or env.get("blockers")` and watching every test still pass. Same shape as the fixture
        # that predated the production gate, one row further down the file.
        lc = self.k.lifecycle
        if lc is not None:
            lc.declare("operation", t3["id"], actor="chair")
            lc.set_state("operation", t3["id"], "testing", actor="chair")
            lc.set_state("operation", t3["id"], "production", actor="chair", dossier="d", probed=True)
        c3 = self.k.claim("execute", self.dev1)
        out3 = self.k.submit(c3.run["id"], self.exec_env(
            refusals=[{"tool": "terminal", "reason": "rm -rf denied by policy", "rule": "writes"}]))
        self.assertFalse(out3.get("verification_skipped"), "a refused success keeps its verifier")
        self.assertEqual(self.status(t3), "open")
        self.assertEqual(self.pipeline_of(t3)[-1], ("verify", "ready"))


class Bylaws(KernelCase):
    def test_profiles_validate(self):
        for name in ("light", "standard", "executive"):
            bylaws.load_profile(name)
        with self.assertRaises(bylaws.BylawsError):
            bylaws.validate({"name": "x", "slots": [{"name": "a", "roles": ["executor", "verifier"]}]})
        with self.assertRaises(bylaws.BylawsError):
            bylaws.validate({"name": "x", "slots": [{"name": "a", "roles": ["head"]}]})

    def test_light_department_hires_into_slots(self):
        self.k.org.create_dept("ops", "Operations", "Run things", profile=bylaws.load_profile("light"))
        st = self.k.org.staffing("ops")
        self.assertEqual([s["slot"] for s in st["slots"]], ["lead", "maker", "checker"])
        self.assertFalse(st["complete"])
        lead = self.k.org.hire(name="L", title="Head of Ops", dept="ops", job_description=JD, driver="fake",
                               reason="r", slot="lead")
        self.assertTrue(lead["is_head"])
        # The light profile's lead is a head AND a steward, so its stages are the steward's
        # REVIEW stages. `repair` appears here once the vocabulary gains it -- the role is
        # unchanged, only the review queue differs (remediation, not failure analysis).
        self.assertEqual(lead["roles"], ["head", "steward"])
        self.assertEqual(lead["stages"], ["shape", "approve", "retro", "repair"])
        # ...and every stage named here exists in the vocabulary, so a typo cannot smuggle an
        # unknown stage into a department's staffing.
        self.assertTrue(all(s in vocab.STAGES for s in lead["stages"]))
        maker = self.k.org.hire(name="M", title="Ops engineer", dept="ops", job_description=JD, driver="fake",
                                reason="r", slot="maker")
        self.assertEqual(maker["stages"], ["plan", "execute"])
        self.assertIn("independent", self.k.org.staffing("ops")["warnings"][0])
        self.k.org.hire(name="C", title="Ops checker", dept="ops", job_description=JD, driver="fake",
                        reason="r", slot="checker")
        st = self.k.org.staffing("ops")
        self.assertTrue(st["complete"])
        self.assertEqual(st["warnings"], [])
        with self.assertRaises(OrgError):
            self.k.org.hire(name="X", title="X", dept="ops", job_description=JD, driver="fake", reason="r",
                            slot="nope")

    def test_profiles_keep_only_their_own_pipeline_keys(self):
        g = bylaws.validate({"name": "x", "pipeline": {"research": "always"}, "slots": [
            {"name": "a", "roles": ["head", "steward", "researcher"]}, {"name": "b", "roles": ["planner", "executor"]},
            {"name": "c", "roles": ["verifier"]}]})
        self.assertEqual(g["pipeline"], {"research": "always"})
        with self.assertRaises(bylaws.BylawsError):
            bylaws.validate({**g, "pipeline": {"research": "sometimes"}})
        self.assertEqual(self.k.org.dept("executive")["profile"], "executive")


class Vocabulary(unittest.TestCase):
    """The system-design skill's pointer index resolves to real files (measured 2026-10-26: the
    audit's "eight missing reference topics" were covered elsewhere in the library and unlinked,
    so the fix is a pointer index — and a pointer that does not resolve is worse than no
    pointer, because it sends a designer to a file that does not exist)."""
    def test_every_path_the_vocabulary_index_names_resolves(self):
        lib = Path(__file__).resolve().parents[1] / "holon" / "skills"
        index = lib / "holon-system-design" / "references" / "vocabulary.md"
        self.assertTrue(index.exists(), "the vocabulary index must exist")
        named = {m.group(1) for m in re.finditer(r"`([a-z][a-z0-9_./-]+\.md)`", index.read_text())}
        self.assertTrue(named, "the index names reference files")
        for rel in sorted(named):
            target = lib / rel if rel.startswith("holon-") else lib / "holon-system-design" / rel
            self.assertTrue(target.exists(), f"{index.name} names {rel}, which does not resolve")

    def test_every_pointer_the_vocabulary_index_names_carries_its_topic(self):
        """A pointer that resolves is not the same as a pointer that is TRUE.

        The index sent "Units and pooling" to `holon-operator/SKILL.md`, which resolved — and
        carried no unit content at all. A path check cannot see that: the file exists. The
        index's promise is "this is where you read this topic", so every file it names must
        actually carry the topic.
        """
        repo = Path(__file__).resolve().parents[1]
        lib = repo / "holon" / "skills"
        index = lib / "holon-system-design" / "references" / "vocabulary.md"
        stop = {"the", "and", "for", "with", "that", "this", "from", "what", "which", "when",
                "its", "are", "was", "one", "own", "per", "a", "an", "of", "to", "in", "on"}

        def resolve(rel):
            if rel.startswith("holon-"):
                return lib / rel
            if rel.startswith("docs/"):
                return repo / rel
            return lib / "holon-system-design" / rel

        checked = 0
        for line in index.read_text().splitlines():
            if not line.startswith("| ") or line.startswith("| Topic") or line.startswith("|---"):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 3:
                continue
            topic, where = cells[0], cells[1]
            words = [w.lower() for w in re.findall(r"[A-Za-z]+", topic)
                     if len(w) >= 4 and w.lower() not in stop]
            for rel in re.findall(r"`([A-Za-z][A-Za-z0-9_./-]*\.md)`", where):
                target = resolve(rel)
                text = rel.lower().replace("/", " ").replace(".md", " ")
                if target.exists():
                    text += " " + target.read_text().lower()
                checked += 1
                self.assertTrue(any(w.rstrip("s") in text for w in words),
                                f"{index.name} points {rel} at '{topic}', and that file carries no "
                                f"such content: it is a pointer that resolves and says nothing")
        self.assertTrue(checked, "the index has rows to check")

    def test_a_design_skill_cites_only_references_it_carries(self):
        lib = Path(__file__).resolve().parents[1] / "holon" / "skills"
        skill = lib / "holon-system-design"
        for m in re.finditer(r"`references/([a-z][a-z0-9_.-]+\.md)`", (skill / "SKILL.md").read_text()):
            self.assertTrue((skill / "references" / m.group(1)).exists(),
                            f"the skill cites references/{m.group(1)}, which it does not carry")


class Skills(KernelCase):
    def test_stdlib_is_valid_and_covers_every_role(self):
        lib = self.k.skills
        self.assertEqual(lib.check(roles=list(bylaws.ROLES)), [])
        for role, spec in bylaws.ROLES.items():
            self.assertIn(spec["skill"], lib.names(), role)
            self.assertIn(role, lib.meta(spec["skill"])["roles"])

    def test_department_tailoring_reaches_the_brief(self):
        lib = self.k.skills
        lib.fork("holon-planner", dept="eng", file="briefs/plan.md")
        p = self.home.root / "skills" / "@eng" / "holon-planner" / "briefs" / "plan.md"
        p.write_text(p.read_text() + "\nENG HOUSE RULE: always cite a ticket.\n")
        self.assertEqual(lib.resolve("holon-planner", "briefs/plan.md", "eng")[0], "dept:eng")
        self.assertEqual(lib.resolve("holon-planner", "briefs/plan.md", "ops")[0], "stdlib")
        self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        self.assertIn("ENG HOUSE RULE", (c.brief_dir / "BRIEF.md").read_text())
        self.assertEqual(json.loads((c.brief_dir / "brief.json").read_text())["skill"], "holon-planner")

    def test_a_run_carries_its_departments_resolved_skills(self):
        """R-09: a body that loads skills from disk must see one resolved library — a department
        fork is the only version of its skill it is offered, never a standard twin beside it."""
        self.k.skills.fork("holon-planner", dept="eng")
        p = self.home.root / "skills" / "@eng" / "holon-planner" / "SKILL.md"
        p.write_text(p.read_text() + "\nENG FORK: this department's own planner skill.\n")
        self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        brief = json.loads((c.brief_dir / "brief.json").read_text())
        self.assertEqual(brief["skills"], str(c.brief_dir / "skills"))
        exported = Path(brief["skills"])
        self.assertIn("ENG FORK", (exported / "holon-planner" / "SKILL.md").read_text(),
                      "the run's copy is the department's fork, not the standard library")
        self.assertEqual([x.name for x in exported.glob("holon-planner*")], ["holon-planner"],
                         "one resolved holon-planner per run — no standard twin beside the fork")

    def test_invoke_renders_and_records_use(self):
        r = self.k.invoke_skill("holon-employee", employee_id=self.dev1)
        self.assertNotIn("$holon", r["text"])
        self.assertIn(str(self.home.root), r["text"])
        ev = self.k.work.events("holon-employee/SKILL.md")
        self.assertEqual((ev[0]["to_status"], ev[0]["actor"]), ("stdlib", f"emp:{self.dev1}"))

    def test_new_check_and_export(self):
        lib = self.k.skills
        lib.new("ops-runbook", "operation", "How ops restarts things", ["executor"], dept="eng")
        self.assertIn("ops-runbook", lib.names("eng"))
        self.assertNotIn("ops-runbook", lib.names())
        (self.home.root / "skills" / "@eng" / "ops-runbook" / "SKILL.md").write_text(
            "---\nname: ops-runbook\ndescription: d\nkind: operation\nroles: [wizard]\n---\nsee `references/x.md`\n")
        problems = lib.check("eng", list(bylaws.ROLES))
        self.assertTrue(any("wizard" in p for p in problems) and any("references/x.md" in p for p in problems))
        out = lib.export(self.tmp / "exported", {"holon": "holon --home X"}, ["holon-executor"])
        self.assertIn("holon --home X", (out[0] / "SKILL.md").read_text())
        self.assertTrue((out[0] / "briefs" / "execute.md").exists())

    def test_a_run_carries_only_the_skills_its_roles_hold(self):
        """M2 of the 2026-10-24 upgrade plan: the run's skills export was the whole library —
        measured 50,325 chars where an executor's own membership rule (the one `skill list --as`
        already computes and tests) names 13,303. Every skill the employee's roles do not hold
        is a token cost the brief never asked for, auto-loaded by any harness that trusts the
        directory. The export now applies the same rule `skill list --as` ships — no new policy,
        an existing one at one more site — and nothing is lost: `skill show` resolves from the
        library, not the export, so a denied skill stays readable by name."""
        w = self.add(dept="eng")
        self.plan_and_approve(w)
        c = self.k.claim("execute", self.dev1, task_id=w["id"])
        self.assertIsNotNone(c)
        exported = sorted(p.name for p in (c.brief_dir / "skills").iterdir())
        # dev1 holds roles=[executor]: the three protocol skills plus the executor's own
        self.assertIn("holon-executor", exported)
        self.assertIn("holon-employee", exported)
        self.assertIn("holon-collaboration", exported)
        self.assertIn("holon-memory", exported)
        # and not the five roles dev1 does not hold
        for absent in ("holon-planner", "holon-researcher", "holon-steward", "holon-verifier",
                       "holon-system-design"):
            self.assertNotIn(absent, exported, f"an executor's run does not carry {absent}")

    def test_a_head_still_carries_the_heads_skills(self):
        """The filter removes what the roles do not hold, never what they do: a head
        (head+planner+verifier) still sees the head skill, the planner skill and the verifier
        skill, and nothing a role does not hold.

        `holon-operator` and `holon-system-design` ARE in the head's set, and that is the fix, not
        a regression: they declare `roles: [head, steward]`, and until 2026-11-14 the export asked
        a DIFFERENT question from the catalog -- by skill NAME (`holon-<role>`) rather than by the
        skill's own frontmatter -- so `skill list --as head` listed them and no run directory ever
        contained them. The export and the catalog now ask one question."""
        self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        exported = sorted(p.name for p in (c.brief_dir / "skills").iterdir())
        for kept in ("holon-head", "holon-planner", "holon-verifier", "holon-employee",
                     "holon-collaboration", "holon-memory", "holon-operator",
                     "holon-system-design"):
            self.assertIn(kept, exported, f"the head's run keeps {kept}")
        self.assertNotIn("holon-researcher", exported, "eng has no researcher role")
        self.assertNotIn("holon-steward", exported,
                         "the steward skill names the steward role, which a head does not hold")

    def test_the_operators_moves_reach_the_roles_the_export_names(self):
        """`holon-operator` was never exported, so the one skill that said how to change the
        system's shape reached nobody — and not by `skill show` either, because an observer's
        fence is 31 POSIX read tools with no `holon` in it. Measured before the fix: a head's
        exported skills named no move at all, and the move table existed only in a file no run
        carried.

        The move material now travels in the two skills the export DOES produce for those roles
        (`holon-head`, `holon-steward`), and `holon-operator` is the reference copy for whoever
        lands the change. This guard reads the EXPORTED copy, not the library: a merge into a
        skill the export never produces would leave the defect exactly where it was.
        """
        self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        head = (c.brief_dir / "skills" / "holon-head" / "SKILL.md").read_text()
        for move in ("add", "remove", "refactor", "expand", "condense", "heal", "evolve", "automate"):
            self.assertIn(f"**{move}**", head, f"the head's exported skill names no {move} move")
        self.assertIn("repeated work becomes a command", head,
                      "the head's exported skill does not carry the rule")
        self.assertIn("holon-operator", head,
                      "the head's exported skill does not point at the operator's long form")

        steward = self.k.org.hire(name="Ed", title="Steward", dept="eng", job_description=JD,
                                  roles=["steward"], driver="fake", reason="capacity",
                                  status="active")["id"]
        w = self.k.work.add_work("Department retro: the week", "retro the week",
                                 dept=self.k.org.dept("eng")["id"], source="chair",
                                 requested_by="chair", task_class="retro")
        self.k.work.add_retro(w["id"], "a proposal arrived")
        retro = self.k.claim("retro", steward)
        self.assertIsNotNone(retro, "the retro stage should be claimable by the steward")
        stew = (retro.brief_dir / "skills" / "holon-steward" / "SKILL.md").read_text()
        for move in ("evolve", "automate", "heal"):
            self.assertIn(f"**{move}**", stew, f"the steward's exported skill names no {move} move")
        self.assertIn("repeated work becomes a command", stew,
                      "the steward's exported skill does not carry the rule")

    def test_the_stage_role_skill_is_never_filtered_out(self):
        """Whatever the roles, the brief's own role skill must survive the filter: a verifier's
        verify brief renders holon-verifier, and a filter that ate the brief's own skill would be
        a body told to load a file it was not given."""
        w = self.add(dept="eng")
        self.plan_and_approve(w)
        c = self.k.claim("execute", self.dev1, task_id=w["id"])
        self.k.submit(c.run["id"], self.exec_env())
        c = self.k.claim("verify", self.dev2, task_id=w["id"])
        self.assertIsNotNone(c)
        exported = sorted(p.name for p in (c.brief_dir / "skills").iterdir())
        self.assertIn("holon-verifier", exported, "the verify stage's role skill is exported")
        self.assertEqual(json.loads((c.brief_dir / "brief.json").read_text())["skill"], "holon-verifier")

    def test_cli_skill_commands(self):
        def run(*argv):
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli.main(["--home", str(self.home.root), *argv])
            return rc, buf.getvalue()
        rc, out = run("skill", "check")
        self.assertEqual(rc, 0, out)
        rc, out = run("skill", "list", "--as", self.dev1)
        self.assertIn("holon-executor", out)
        self.assertNotIn("holon-planner", out)
        rc, out = run("skill", "invoke", "holon-steward", "references/retro.md")
        self.assertIn("Retro", out)
        rc, out = run("dept", "roles", "eng")
        self.assertIn("profile light", out)
        rc, out = run("charter", "autonomy")
        self.assertIn("supervised", out)
        rc, out = run("skill", "export", "--to", str(self.tmp / "exp"), "--name", "holon-executor")
        text = (self.tmp / "exp" / "holon-executor" / "briefs" / "execute.md").read_text()
        self.assertIn("${HOLON:-holon} run heartbeat", text, "exported skills must not name one instance")
        self.assertNotIn(str(self.home.root), text)


if __name__ == "__main__":
    unittest.main()
