"""Phase 20A — the secret-root ACL guard.

Measured live 2026-12: `holon isolation plan` proposed
`setfacl -R -m u:<agent>:rwX ~/.config/holon` plus recursive default
ACLs and `m::rwx` mask repair — because `[scope.dept.community-loo] roots`
named the credential store itself as a WRITE root (the department needed
`loo.env`, so it named the whole directory). Applied, that plan hands the
sandboxed agent user read+write on `chair.key`, every `keys/*.chair`,
`telegram*.json`, `notion.token`, `model.key`, `.web-bootstrap-pw` and the
rest of the secret set.

These tests pin the constitutional invariants:

  * a single-FILE read inside the credential store yields traverse-only `x`
    on the directories and `r` on the file — never `-R`, never `rw`;
  * a DIRECTORY that is or contains the credential store is refused with
    `ISOLATION_REFUSED_SECRET_ROOT`, in reads AND in writes;
  * `assert_plan_safe` aborts any plan — generated or tampered — that grants
    the agent read/write/mask-widening on a credential.
"""

import getpass
import os
import unittest
from pathlib import Path

from holon.execution import isolation
from holon.execution.service import Kernel
from tests.helpers import KernelCase

USER = getpass.getuser()


def _specs_on(cmds, path: Path) -> list[str]:
    """Every `setfacl -m` spec a plan command applies to `path`."""
    out = []
    for cmd in cmds:
        if not cmd or cmd[0] != "setfacl" or "-m" not in cmd:
            continue
        i = list(cmd).index("-m")
        for p in cmd[i + 2:]:
            if str(p) == str(path):
                out.append(str(cmd[i + 1]))
    return out


def _agent_perms(spec: str) -> list[str]:
    """The `<agent>` user's own permission fields inside one (possibly
    multi-entry) spec — owner and mask entries are not the agent's grant."""
    out = []
    for entry in spec.split(","):
        parts = entry.split(":")
        if len(parts) >= 3 and parts[0] == "u" and parts[1] == USER:
            out.append(parts[2])
    return out


def _recursive_touching(cmds, path: Path) -> list[list]:
    return [c for c in cmds if "-R" in c and any(str(p) == str(path) for p in c[1:])]


class SecretStore(KernelCase):
    """A fake credential store at `<tmp>/cfg/holon/` — `keys/x.chair` plus the
    sibling secrets a real `~/.config/holon` carries. The Chair key env var is
    repointed so `_cred_dirs`/`secrets()` see THIS tree, never the fixture's
    default `<tmp>/keys`."""

    def setUp(self):
        super().setUp()
        self.store = self.tmp / "cfg" / "holon"
        (self.store / "keys").mkdir(parents=True)
        for rel in ("chair.key", "notion.token", "telegram.json", "model.key",
                    ".web-bootstrap-pw", "keys/x.chair", "loo.env"):
            f = self.store / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("fixture\n")
        self._old_key = os.environ.get("HOLON_CHAIR_KEY_FILE")
        os.environ["HOLON_CHAIR_KEY_FILE"] = str(self.store / "keys" / "x.chair")
        self.addCleanup(self._restore_key)

    def _restore_key(self):
        if self._old_key is None:
            os.environ.pop("HOLON_CHAIR_KEY_FILE", None)
        else:
            os.environ["HOLON_CHAIR_KEY_FILE"] = self._old_key

    def reconfigure(self, extra: str):
        self.home.config_file.write_text(self.pipeline + "\n" + self.config + "\n" + extra)
        self.k.close()
        self.k = Kernel(self.home)

    def plan(self):
        return isolation.setup_plan(self.k)

    def acl_text(self, plan):
        return [" ".join(map(str, c)) for c in plan["acl"]]


class SingleFileReadInsideTheStore(SecretStore):
    def test_loo_env_gets_traverse_and_read_only(self):
        """`reads = ["<store>/loo.env"]` — the community-loo shape — must emit
        `x` on the store dir (traverse, never read) and `r` on the file."""
        self.reconfigure(f'[isolation]\nagent_user = "{USER}"\n'
                         f'reads = ["{self.store / "loo.env"}"]\n')
        plan = self.plan()
        cmds = plan["acl"]
        self.assertIn(f"setfacl -m u:{USER}:r {self.store / 'loo.env'}",
                      self.acl_text(plan),
                      "the declared file gets exactly `r` — not rw, not rx, not -R")
        # traverse-only for the agent on the credential-store directory itself
        perms = [p for spec in _specs_on(cmds, self.store) for p in _agent_perms(spec)]
        self.assertTrue(perms, "the chain still traverses the store dir")
        for p in perms:
            self.assertFalse(set(p) & set("rwX"),
                             f"store dir grant `{p}` must be traverse-only (x or ---)")
        # NO recursive command names the store or anything above it with a grant
        for c in cmds:
            if "-R" not in c:
                continue
            for p in c[1:]:
                sp = Path(str(p))
                if sp == self.store or self.store in sp.parents or sp in self.store.parents:
                    for spec in _specs_on([c], sp):
                        for perm in _agent_perms(spec):
                            self.assertEqual(set(perm), {"-"},
                                             f"recursive grant `{perm}` on {sp}: {c}")

    def test_no_command_grants_on_sibling_secrets(self):
        self.reconfigure(f'[isolation]\nagent_user = "{USER}"\n'
                         f'reads = ["{self.store / "loo.env"}"]\n')
        plan = self.plan()
        cmds = plan["acl"] + plan.get("agent_repairs", [])
        secrets = [self.store / "chair.key", self.store / "notion.token",
                   self.store / "telegram.json", self.store / "model.key",
                   self.store / ".web-bootstrap-pw", self.store / "keys" / "x.chair"]
        for s in secrets:
            for spec in _specs_on(cmds, s):
                for perm in _agent_perms(spec):
                    self.assertEqual(set(perm), {"-"},
                                     f"{s} may only ever be denied to the agent, got `{perm}`")
            self.assertFalse(_recursive_touching(cmds, s),
                             f"nothing recursive may name {s}")


class DirectoryRootIsRefused(SecretStore):
    def test_store_as_write_root_is_refused(self):
        """The live defect: a scope `roots` entry naming `~/.config/holon` as a
        write root. The plan must refuse it, not emit `rwX -R`."""
        self.reconfigure(f'[isolation]\nagent_user = "{USER}"\n'
                         f'grants = ["{self.store}"]\n')
        plan = self.plan()
        refused = [r for r in plan["refusals"]
                   if r["code"] == "ISOLATION_REFUSED_SECRET_ROOT" and r["path"] == str(self.store)]
        self.assertTrue(refused, f"the store itself is named: {plan['refusals']}")
        # and the refusal is backed by a scrub, never a grant
        for j in self.acl_text(plan):
            if "-R" in j and str(self.store) in j:
                self.assertIn("---", j, f"recursive command on the store must deny: {j}")

    def test_store_as_read_root_is_refused(self):
        self.reconfigure(f'[isolation]\nagent_user = "{USER}"\n'
                         f'reads = ["{self.store}"]\n')
        plan = self.plan()
        self.assertTrue(any(r["code"] == "ISOLATION_REFUSED_SECRET_ROOT"
                            and r["path"] == str(self.store) for r in plan["refusals"]),
                        f"a declared read of the store dir is refused: {plan['refusals']}")

    def test_parent_of_the_store_is_refused(self):
        """`<tmp>/cfg` contains the credential store beneath it — a recursive
        grant there descends into `holon/` just the same."""
        self.reconfigure(f'[isolation]\nagent_user = "{USER}"\n'
                         f'grants = ["{self.tmp / "cfg"}"]\n')
        plan = self.plan()
        self.assertTrue(any(r["code"] == "ISOLATION_REFUSED_SECRET_ROOT"
                            for r in plan["refusals"]),
                        "an ancestor of the store cannot be granted recursively")


class RefusedRootKeepsItsParentTraversable(SecretStore):
    """Measured live 2026-12-22: `var/harnesses/hermes/home` — a declared
    write root (a driver home) holding credential-shaped files — was refused
    by `_screen_secret_targets`, and because refused targets never joined the
    chain walk, the deny sweep fenced its PARENT `var/harnesses/hermes` with
    `---`. The agent could not traverse to its own harness home and every
    hermes run died on EACCES. A refused root is still a declared target:
    traversal is not access (the refused tree itself stays `---`), so its
    ancestors keep the same `x` grant a symlink hop gets."""

    def _access_perms(self, cmds, path: Path) -> list[str]:
        """The agent's permission fields in non-default (`-d`-less) `-m` specs
        naming `path` — default-ACL denies are expected on chain dirs."""
        out = []
        for cmd in cmds:
            if not cmd or cmd[0] != "setfacl" or "-m" not in cmd or "-d" in cmd:
                continue
            i = list(cmd).index("-m")
            for p in cmd[i + 2:]:
                if str(p) == str(path):
                    out += _agent_perms(str(cmd[i + 1]))
        return out

    def test_parent_of_a_refused_root_is_traverse_only(self):
        home_dir = self.tmp / "var" / "harnesses" / "hermes" / "home"
        (home_dir / "keys").mkdir(parents=True)
        (home_dir / "keys" / "session.chair").write_text("fixture\n")
        parent = home_dir.parent
        self.reconfigure(f'[isolation]\nagent_user = "{USER}"\n'
                         f'grants = ["{home_dir}"]\n')
        plan = self.plan()
        refused = [r for r in plan["refusals"]
                   if r["code"] == "ISOLATION_REFUSED_SECRET_ROOT"
                   and r["path"] == str(home_dir)]
        self.assertTrue(refused, f"the credential-shaped home is refused: {plan['refusals']}")
        perms = self._access_perms(plan["acl"], parent)
        self.assertTrue(perms, f"the parent must appear in the plan: {self.acl_text(plan)}")
        for p in perms:
            self.assertEqual(set(p) - {"X"}, {"x"},
                             f"parent grant `{p}` must be traverse-only")

    def test_the_refused_tree_itself_stays_denied(self):
        home_dir = self.tmp / "var" / "harnesses" / "hermes" / "home"
        (home_dir / "keys").mkdir(parents=True)
        (home_dir / "keys" / "session.chair").write_text("fixture\n")
        self.reconfigure(f'[isolation]\nagent_user = "{USER}"\n'
                         f'grants = ["{home_dir}"]\n')
        plan = self.plan()
        # the only specs naming the refused dir are denies — never a grant
        for p in self._access_perms(plan["acl"], home_dir):
            self.assertEqual(set(p), {"-"},
                             f"the refused tree must only ever be denied, got `{p}`")


class AssertPlanSafe(SecretStore):
    def _plan(self, acl):
        return {"acl": acl, "agent_repairs": [], "root_grants": [], "root_script": "",
                "secret_paths": {"files": [str(self.store / "chair.key")],
                                 "dirs": [str(self.store), str(self.store / "keys")]}}

    def test_tampered_grant_on_chair_key_aborts(self):
        plan = self._plan([["setfacl", "-m", f"u:{USER}:r",
                            str(self.store / "chair.key")]])
        with self.assertRaises(isolation.IsolationError) as caught:
            isolation.assert_plan_safe(plan)
        self.assertIn("ISOLATION_REFUSED_SECRET_ROOT", str(caught.exception))

    def test_tampered_recursive_grant_on_store_aborts(self):
        plan = self._plan([["setfacl", "-R", "-m", f"u:{USER}:rwX",
                            str(self.store)]])
        with self.assertRaises(isolation.IsolationError):
            isolation.assert_plan_safe(plan)

    def test_mask_widening_aborts(self):
        plan = self._plan([["setfacl", "-m", "m::rwx", str(self.store)]])
        with self.assertRaises(isolation.IsolationError):
            isolation.assert_plan_safe(plan)

    def test_denies_and_traverse_still_pass(self):
        plan = self._plan([
            ["setfacl", "-R", "-m", f"u:{USER}:---", str(self.store)],
            ["setfacl", "-m", f"u:{USER}:x", str(self.store)],
            ["setfacl", "-m", f"u:{USER}:-", str(self.store / "chair.key")],
            ["chmod", "0600", str(self.store / "chair.key")],
        ])
        isolation.assert_plan_safe(plan)   # must not raise

    def test_setup_plan_output_passes_its_own_guard(self):
        self.reconfigure(f'[isolation]\nagent_user = "{USER}"\n'
                         f'reads = ["{self.store / "loo.env"}"]\n')
        plan = self.plan()   # setup_plan calls assert_plan_safe before returning
        isolation.assert_plan_safe(plan)


class UnitScope(unittest.TestCase):
    """`unit.holon-runner.service` was a FALSE POSITIVE: the probe asked only
    `systemctl --user`, where the runner (a SYSTEM unit) does not exist, and
    `is-active` answered `inactive` for a unit that was in fact `active`.
    `_unit_states` now asks BOTH scopes, settling existence with `cat` first."""

    def _run_patch(self, table):
        import subprocess
        from unittest import mock

        def fake_run(cmd, **kw):
            key = " ".join(str(c) for c in cmd[:3])
            for prefix, res in table.items():
                if key.startswith(prefix):
                    return subprocess.CompletedProcess(cmd, *res)
            return subprocess.CompletedProcess(cmd, 1, "", "not found")
        return mock.patch("holon.planes.platform.watch_probe.subprocess.run",
                          side_effect=fake_run)

    def test_system_unit_active_is_not_a_finding(self):
        from holon.planes.platform import watch_probe
        table = {
            "systemctl --user cat": (1, "", "no such unit"),
            "systemctl cat": (0, "", ""),
            "systemctl is-active": (0, "active\n", ""),
        }
        with self._run_patch(table):
            states = watch_probe._unit_states("holon-runner.service")
            findings = []
            watch_probe._check_unit("holon-runner.service", findings)
        self.assertEqual(states, [("system", "active", 0)])
        self.assertEqual(findings, [])

    def test_failed_system_unit_is_a_finding_naming_the_scope(self):
        from holon.planes.platform import watch_probe
        table = {
            "systemctl --user cat": (1, "", ""),
            "systemctl cat": (0, "", ""),
            "systemctl is-active": (3, "failed\n", ""),
        }
        with self._run_patch(table):
            findings = []
            watch_probe._check_unit("holon-runner.service", findings)
        self.assertTrue(any("system" in f["detail"] for f in findings), findings)

    def test_unit_absent_everywhere_is_a_finding(self):
        from holon.planes.platform import watch_probe
        with self._run_patch({}):
            findings = []
            watch_probe._check_unit("ghost.service", findings)
        self.assertTrue(any("not loaded" in f["detail"] for f in findings), findings)


if __name__ == "__main__":
    unittest.main()
