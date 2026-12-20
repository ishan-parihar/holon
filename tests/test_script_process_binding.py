"""`task script --process`: the typed script-work route must carry the owned-process
binding the `contract_scoped` script-run gate reads.

Found by the Sprint-5 first-live-runs attempt: `plane_bridge.enforce_script_run_gate`
fails closed for an `emp` altitude unless the approved plan body names an owned
`process_id` — and `_script_work` had no way to write one, so EVERY script work filed
through `holon task script` / `add_script_work` was refused `DENY_FOREIGN_PROCESS` at
fire time under `contract_scoped`. The phase-8b wiring tests always injected
`process_id` into hand-built plan bodies; the typed route could not.
"""
from __future__ import annotations

from holon.planes.runtime_wiring import install_plane_hooks
from tests.helpers import KernelCase


class ScriptProcessBinding(KernelCase):
    config = '[autonomy]\nmode = "contract_scoped"\n'

    def setUp(self):
        super().setUp()
        install_plane_hooks(force=True)

    def _tool(self):
        p = self.workdir / "tool.py"
        p.write_text(
            "import sys\n"
            "from pathlib import Path\n"
            "if '--self-test' in sys.argv:\n"
            "    print('ok'); sys.exit(0)\n"
            "Path('marker.txt').write_text('ran')\n"
            "print('done')\n")
        return p

    def _approved_script_work(self, **kw):
        r = self.k.add_script_work("bound run", "run the tool", f"python3 {self._tool()}",
                                   dept="eng", workdir=str(self.workdir),
                                   author="emp:" + self.hod, **kw)
        self.k.approve(r["approval"]["id"], "ok")
        ex = [s for s in self.k.work.stages(r["work"]["id"]) if s["stage"] == "execute"][0]
        return r, ex

    def test_process_bound_script_runs_under_contract_scoped(self):
        r, ex = self._approved_script_work(process_id="PR-003")
        plan = self.k.work.approved_plan(r["work"]["id"])
        self.assertEqual(plan["output"]["body"].get("process_id"), "PR-003")
        res = self.k.run_script(ex["id"])
        self.assertIsNotNone(res)
        self.assertFalse(res.get("contract_denied"))
        self.assertTrue((self.workdir / "marker.txt").exists())

    def test_unbound_script_is_denied_under_contract_scoped(self):
        r, ex = self._approved_script_work()
        plan = self.k.work.approved_plan(r["work"]["id"])
        self.assertNotIn("process_id", plan["output"]["body"])
        res = self.k.run_script(ex["id"])
        self.assertTrue(res.get("contract_denied"))
        self.assertEqual(res["code"], "DENY_FOREIGN_PROCESS")
        self.assertFalse((self.workdir / "marker.txt").exists())
