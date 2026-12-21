"""Wave-3 B.2 — mediated Telegram `/as` ACP sessions + `/approvals` router reason.

Before this, a `/as <emp>` conversation reached the agent runtime with NO brief, NO
policy, NO altitude and NO record — the same capability `holon enter` wraps a driver
launch in, minus every layer that makes it governed. The mediation attaches the
compiled brief v2 + `policy.json` as the session's first-prompt context, arms the
same guardrail wall (`guardrail_preimage` → per-turn `enforce_guardrail_snapshot`),
and logs start/end to `var/sessions/sessions.jsonl` tagged `surface="telegram_acp"`.

`/approvals` rows now carry the 4-tier router's reason (`decision_note` on the
pending approve row) so the Chair sees WHY an item parked, not only WHO must sign.
"""

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "adapters" / "telegram"))

import holon_telegram as _adapter                       # noqa: E402
from holon_telegram import Bot, FakeApi, Holon          # noqa: E402
from adapters.telegram import acp_client as acp         # noqa: E402
from tests.helpers import KernelCase as _KernelCase, JD as _JD  # noqa: E402


def _scratch(tag: str) -> Path:
    return Path(tempfile.mkdtemp(prefix=f"holon-acpmed-{tag}-"))


class _FakeRpc:
    """The smallest runtime that satisfies session() + turn(): ids for requests,
    queued notifications for the turn's chunks, and a hook that runs DURING the
    prompt — where a real agent's tool calls write files."""

    def __init__(self, chunks=(), during=None):
        self.calls = []
        self._chunks = list(chunks)
        self._during = during
        self._asked = False
        self._n = 0

    def request(self, method, params=None, timeout=120.0):
        self.calls.append(("request", method, params))
        if method == "session/new":
            self._n += 1
            return {"sessionId": f"rt_{self._n}"}
        if method == "session/prompt" and self._during is not None:
            self._during()
        self._asked = True
        return {"stopReason": "end_turn"}

    def notify(self, method, params=None):
        self.calls.append(("notify", method, params))

    def respond(self, mid, result):
        pass

    def drain_notifications(self):
        if not self._asked or not self._chunks:
            return []
        out, self._chunks = self._chunks, []
        return out


def _chunk(text: str) -> dict:
    return {"method": "session/update",
            "params": {"sessionUpdate": "agent_message_chunk",
                       "content": {"type": "text", "text": text}}}


def _context(employee="emp_x", altitude="employee", home=None, **kw):
    base = dict(session_id="ses_test1", employee=employee, altitude=altitude,
                scope="holding", dept="eng", surface="telegram_acp",
                brief_markdown="# Holon Brief v2 — EMPLOYEE\n\n- Altitude `employee`",
                brief_payload={"altitude": altitude, "markdown": "brief"},
                policy={"session_id": "ses_test1", "altitude": altitude,
                        "denied_write_globs": ["holon/**"],
                        "policy_path": "(test)", "enforce_guardrail": True},
                session_dir=str(_scratch("ses") / "ses_test1"),
                workdir="", guard_roots=[], home=str(home or _scratch("home")),
                started_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    base.update(kw)
    return acp.SessionContext(**base)


class MediationAttachesTheGovernanceSurface(unittest.TestCase):
    """The `/as` session carries what `holon enter` would have given a driver."""

    def test_session_context_is_injected_on_the_first_turn_only(self):
        home = _scratch("home")
        med = _context(home=home)
        med.session_dir = str(home / "var" / "sessions" / med.session_id)
        rpc = _FakeRpc([_chunk("hi")])
        c = acp.AcpClient(command=["runtime"], mediator=lambda *a: med, home=str(home))
        c._rpc = rpc
        s = c.session("7", "emp_x", ["executor"])
        s.turn("hello")
        prompt = next(p for m, mth, p in rpc.calls
                      if m == "request" and mth == "session/prompt")["prompt"][0]["text"]
        self.assertIn("HOLON_ACTOR_ALTITUDE=employee", prompt)
        self.assertIn("HOLON_SESSION_ID=ses_test1", prompt)
        self.assertIn("# Holon Brief v2", prompt)
        s.turn("again")
        prompts = [p for m, mth, p in rpc.calls
                   if m == "request" and mth == "session/prompt"]
        self.assertNotIn("# Holon Brief v2", prompts[1]["prompt"][0]["text"],
                         "the brief rode EVERY turn, not just the first")

    def test_artifacts_and_sessions_jsonl_are_written(self):
        home = _scratch("home")
        med = _context(home=home)
        med.session_dir = str(home / "var" / "sessions" / med.session_id)
        rpc = _FakeRpc([_chunk("ok")])
        c = acp.AcpClient(command=["runtime"], mediator=lambda *a: med, home=str(home))
        c._rpc = rpc
        s = c.session("7", "emp_x", ["executor"])
        s.turn("hi")
        s.close()
        sdir = Path(med.session_dir)
        self.assertTrue((sdir / "BRIEF.md").is_file())
        self.assertTrue((sdir / "policy.json").is_file())
        self.assertTrue((sdir / "session.json").is_file())
        policy = json.loads((sdir / "policy.json").read_text())
        self.assertEqual("employee", policy["altitude"])
        log = home / "var" / "sessions" / "sessions.jsonl"
        rows = [json.loads(l) for l in log.read_text().splitlines() if l.strip()]
        self.assertEqual("start", rows[0]["event"])
        self.assertEqual("end", rows[-1]["event"])
        for r in rows:
            self.assertEqual("telegram_acp", r["surface"])
            self.assertEqual("ses_test1", r["session_id"])
        rec = json.loads((sdir / "session.json").read_text())
        self.assertEqual(1, rec["turns"])
        self.assertIsNotNone(rec["ended_at"])

    def test_an_unmediated_client_is_unchanged(self):
        rpc = _FakeRpc([_chunk("ok")])
        c = acp.AcpClient(command=["runtime"])
        c._rpc = rpc
        s = c.session("7", "emp_x", ["executor"])
        self.assertIsNone(s.context)
        s.turn("hi")
        prompt = [p for m, mth, p in rpc.calls
                  if m == "request" and mth == "session/prompt"][0]["prompt"][0]["text"]
        self.assertEqual("hi", prompt)


class TheGuardrailWallRunsAroundEveryTurn(unittest.TestCase):
    """The same wall `holon enter` takes around a driver launch, per turn."""

    def _armed_session(self, repo: Path):
        home = _scratch("home")
        med = _context(home=home, guard_roots=[str(repo)],
                       workdir=str(repo))
        med.session_dir = str(home / "var" / "sessions" / med.session_id)
        rpc = _FakeRpc()
        c = acp.AcpClient(command=["runtime"], mediator=lambda *a: med, home=str(home))
        c._rpc = rpc
        s = c.session("7", "emp_x", ["executor"])
        self.assertIsNotNone(s.guard, "the wall did not arm on a mediated session")
        return c, s, rpc, med

    def test_a_denied_modify_is_reverted_and_reported(self):
        repo = _scratch("repo")
        guard = repo / "guards" / "checks.toml"
        guard.parent.mkdir(parents=True)
        guard.write_text("original-bytes")
        c, s, rpc, med = self._armed_session(repo)

        def tamper():
            guard.write_text("tampered-bytes")
        rpc._during = tamper
        reply = s.turn("change the guard")
        self.assertEqual("original-bytes", guard.read_text(),
                         "the wall did not restore the denied file")
        self.assertIn("Guardrail", reply)
        self.assertTrue(s.guardrail_breaches)
        # …and the preimage copy proves the wall, not luck, did it
        self.assertTrue((Path(med.session_dir) / "preimage").is_dir())

    def test_a_denied_create_is_quarantined(self):
        repo = _scratch("repo")
        (repo / "guards").mkdir()
        c, s, rpc, med = self._armed_session(repo)

        def create():
            (repo / "guards" / "new-rule.toml").write_text("sneaky")
        rpc._during = create
        reply = s.turn("add a guard")
        self.assertFalse((repo / "guards" / "new-rule.toml").exists(),
                         "a created denied file survived the wall")
        quarantine = list((Path(med.session_dir) / "quarantine").rglob("new-rule.toml"))
        self.assertTrue(quarantine, "the created file was deleted, not quarantined")
        self.assertIn("Guardrail", reply)

    def test_an_allowed_write_passes_clean(self):
        repo = _scratch("repo")
        (repo / "src").mkdir()
        c, s, rpc, med = self._armed_session(repo)

        def ok_write():
            (repo / "src" / "note.txt").write_text("fine")
        rpc._during = ok_write
        reply = s.turn("write a note")
        self.assertEqual("fine", (repo / "src" / "note.txt").read_text())
        self.assertNotIn("Guardrail", reply)
        self.assertEqual([], s.guardrail_breaches)

    def test_the_wall_is_per_turn_not_per_session(self):
        """A tamper on turn 2 is caught even though turn 1 was clean — the baseline
        re-anchors after enforcement, it does not freeze at session start."""
        repo = _scratch("repo")
        guard = repo / "guards" / "checks.toml"
        guard.parent.mkdir(parents=True)
        guard.write_text("v1")
        c, s, rpc, med = self._armed_session(repo)
        rpc._during = lambda: (repo / "src").mkdir(exist_ok=True)
        s.turn("one")
        rpc._during = lambda: guard.write_text("v2-tampered")
        reply = s.turn("two")
        self.assertIn("Guardrail", reply)
        self.assertEqual("v1", guard.read_text())

    def test_chair_altitude_arms_no_wall(self):
        repo = _scratch("repo")
        home = _scratch("home")
        med = _context(home=home, altitude="chair", guard_roots=[str(repo)])
        med.session_dir = str(home / "var" / "sessions" / med.session_id)
        c = acp.AcpClient(command=["runtime"], mediator=lambda *a: med, home=str(home))
        c._rpc = _FakeRpc()
        s = c.session("7", "emp_x", ["executor"])
        self.assertIsNone(s.guard, "chair was walled — the operator is never locked out")


class TheAdapterCompilesTheContext(unittest.TestCase):
    """`holon_telegram._acp_mediator` — the bridge from `/as` to `holon enter`'s surface."""

    def _bot(self, home: str, emp: dict):
        api = FakeApi()
        k = Holon(home=home, api=api)
        k.actor = lambda i: "chair"
        k.run = lambda *a: "ok"
        k.json = lambda *a: (emp if a[:2] == ("emp", "show") else [])
        bot = Bot(api, k, _scratch("off"), surface="conversational")
        bot.conversational_agents = {emp.get("id", "emp_x")}
        return bot

    def test_an_employee_gets_employee_altitude_and_a_policy(self):
        home = str(_scratch("home"))
        bot = self._bot(home, {"id": "emp_x", "dept": "eng", "is_head": False,
                               "roles": ["executor"]})
        med = bot._acp_mediator("emp_x", ["executor"], "7:emp_x")
        self.assertIsNotNone(med)
        self.assertEqual("employee", med.altitude)
        self.assertEqual("eng", med.dept)
        self.assertEqual("telegram_acp", med.surface)
        self.assertTrue(med.policy["denied_write_globs"])
        self.assertIn("HOLON_ACTOR_ALTITUDE", med.policy.get("note", ""))
        self.assertIn("# Holon Brief v2", med.brief_markdown)
        self.assertTrue(med.session_id.startswith("ses_"))

    def test_a_department_head_gets_hod_and_the_executive_head_gets_ceo(self):
        home = str(_scratch("home"))
        hod = self._bot(home, {"id": "emp_h", "dept": "eng", "is_head": True,
                               "roles": ["head"]})
        self.assertEqual("hod", hod._acp_mediator("emp_h", ["head"], "1") .altitude)
        ceo = self._bot(home, {"id": "emp_c", "dept": "executive", "is_head": True,
                               "roles": ["head", "planner"]})
        self.assertEqual("ceo", ceo._acp_mediator("emp_c", ["head"], "2").altitude)

    def test_a_kernel_that_cannot_answer_leaves_the_session_unmediated(self):
        api = FakeApi()
        k = Holon(home="/nonexistent-home-xyz", api=api)
        k.actor = lambda i: "chair"
        k.run = lambda *a: ""
        k.json = lambda *a: (_ for _ in ()).throw(RuntimeError("db down"))
        bot = Bot(api, k, _scratch("off"), surface="conversational")
        self.assertIsNone(bot._acp_mediator("emp_x", [], "1"))


class ApprovalsCarryTheRouterReason(unittest.TestCase):
    """`/approvals` shows WHY an item parked at chair, from the approve row's
    `decision_note` — the record `submit_plan` now writes for every routed plan."""

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: "chair"
        k.ok = True
        planq = [{"id": "tsk_1", "grade": 3, "work_title": "Promote the objective",
                  "approver": "chair", "mine": True,
                  "decision_note": "chair.objective_path: plan writes into objectives/: objectives/O-1.md"},
                 {"id": "tsk_2", "grade": 1, "work_title": "Plain work",
                  "approver": "chair", "mine": True,
                  "decision_note": None}]
        k.json = lambda *a: (planq if a[:2] == ("plan", "queue") else {})
        bot = Bot(api, k, _scratch("off"), surface="dashboard")
        return bot, api

    def _sends(self, api):
        return [c for c in api.sent if c.get("text")]

    def test_the_reason_renders_on_the_row(self):
        bot, api = self._bot()
        body, keys = bot._screen("approvals", chat_key=1)
        self.assertIn("chair.objective_path", body)
        self.assertIn("plan writes into objectives/", body)

    def test_a_row_without_a_reason_renders_as_before(self):
        bot, api = self._bot()
        body, keys = bot._screen("approvals", chat_key=1)
        self.assertIn("Plain work", body)
        # the reason suffix is additive: the unrouted row carries none
        line = next(l for l in body.splitlines() if "Plain work" in l)
        self.assertNotIn("chair.", line)


class TheRouteReasonIsPersistedOnTheApproveRow(_KernelCase):
    """The kernel half: `submit_plan` writes the router's why onto the pending
    approve row so EVERY surface reads one record."""

    config = '[autonomy]\nmode = "contract_scoped"\n'

    def setUp(self):
        super().setUp()
        self.ed = self.k.org.hire(
            name="Ed", title="Engineer", dept="eng", job_description=_JD,
            roles=["planner", "executor"], driver="fake", reason="capacity",
            status="active")["id"]

    def _submit(self, **env_over):
        work = self.add(dept="eng")
        c = self.k.claim("plan", self.ed, task_id=work["id"])
        return self.k.submit(c.run["id"], self.plan_env(**env_over))["approval"]

    def test_a_chair_routed_plan_carries_its_policy_rule(self):
        from holon.core import vocab
        a = self._submit(writes=["objectives/OB-001.md"])
        self.assertEqual(a["approver"], vocab.CHAIR)
        self.assertIn("chair.objective_path", a.get("decision_note") or "")

    def test_a_hod_routed_plan_carries_missing_writes_fingerprint(self):
        a = self._submit(writes=[])
        self.assertIn("policy_auto.missing_writes_fingerprint",
                      a.get("decision_note") or "")

    def test_the_decision_replaces_the_route_note(self):
        a = self._submit(writes=["objectives/OB-001.md"])
        self.k.approve(a["id"], "after review")
        row = self.k.work.get(a["id"])
        self.assertNotIn("chair.objective_path", row.get("decision_note") or "")


if __name__ == "__main__":
    unittest.main()
