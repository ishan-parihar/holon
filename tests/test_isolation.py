"""The trust boundary (docs/BYLAWS.md §11): agents run through the runner and reach the organization only
through the broker. Tests run both as the current user, which exercises every path except the uid
switch itself (the runner's service does that in production)."""

import contextlib
import getpass
import io
import json
import os
import secrets
import sqlite3
import subprocess
import tempfile
import unittest
import sys
import threading
import types
from pathlib import Path

from holon import cli as holon_cli
from holon.execution import isolation
from holon.execution.service import Kernel
from tests.helpers import FAKE_AGENT, REPO, KernelCase, current_user


class Isolated(KernelCase):
    def setUp(self):
        super().setUp()
        tag = secrets.token_hex(4)
        self.broker, self.runner = f"@holon-test-broker-{tag}", f"@holon-test-runner-{tag}"
        self.reconfigure(f'[isolation]\nagent_user = "{getpass.getuser()}"\nbroker = "{self.broker}"\n'
                         f'runner = "{self.runner}"\ngrants = ["{self.workdir}"]\n')
        self.stop = threading.Event()
        me = {os.getuid()}
        b, r = isolation.listen(self.broker), isolation.listen(self.runner)
        threading.Thread(target=isolation.serve_broker, args=(str(self.home.root), self.broker, me, self.stop, b),
                         daemon=True).start()
        threading.Thread(target=isolation.serve_runner, args=(self.runner, me, self.stop, r), daemon=True).start()
        self.addCleanup(self.stop.set)

    def reconfigure(self, extra):
        self.home.config_file.write_text(self.pipeline + "\n" + self.config + "\n" + extra)
        self.k.close()
        self.k = Kernel(self.home)

    def agent(self, *argv, token=None, key=None):
        """`holon …` as an agent under isolation would run it: forwarded to the broker."""
        out, err = io.StringIO(), io.StringIO()
        env = {"HOLON_RUN_TOKEN": token or "", "HOLON_KEY": key or ""}
        old = {k: os.environ.get(k) for k in env}
        os.environ.update({k: v for k, v in env.items() if v})
        for k in env:
            if not env[k]:
                os.environ.pop(k, None)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = isolation.forward(list(argv), self.broker)
        finally:
            for k, v in old.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        return code, out.getvalue(), err.getvalue()

    def test_one_failed_request_does_not_end_the_broker(self):
        """The broker is the only door an isolated body has; one bad request must not close it.

        Measured live 2026-11-06: one body's `recall` raised a database error inside the broker's
        kernel, the traceback left the request handler, and the service was gone — every other
        body on the instance lost the organization at once. The handler now answers the request
        that broke and the loop serves the next one.
        """
        from holon.core import runtime_hooks
        # a command whose kernel raises something the CLI does not catch: the broker's own
        # handler must survive it and answer, and the next request must still be served.
        # The broker resolves its dispatcher through runtime_hooks (L2 cannot import L4),
        # so the seam to patch is the hook, not the `holon.cli` attribute.
        original = runtime_hooks.get("cli.main")
        calls = {"n": 0}

        def exploding(argv, broker=None):
            calls["n"] += 1
            if calls["n"] == 1:
                raise sqlite3.OperationalError("attempt to write a readonly database")
            return original(argv, broker=broker)

        runtime_hooks.register("cli.main", exploding)
        self.addCleanup(runtime_hooks.register, "cli.main", original)
        code, out, err = self.agent("status")
        self.assertNotEqual(code, 0, "the failed request is answered, not swallowed")
        self.assertIn("readonly database", err, f"the client is told what happened: {err}")
        # and the broker is still there for the next body
        code, out, err = self.agent("status")
        self.assertEqual(code, 0, f"the broker still answers after a failed request: {err}")
        self.assertTrue(out.strip(), "the next request got its answer")

    def test_a_harness_runs_through_the_runner_and_hands_its_result_in_through_the_broker(self):
        decoy = self.tmp / "decoy"  # where a direct `holon --home $HOLON_HOME` would go: the broker ignores it
        (self.home.drivers_dir / "fake.toml").write_text(
            f'name = "fake"\ncommand = "{sys.executable} {FAKE_AGENT}"\ntimeout_s = 60\n[env]\n'
            f'FAKE_MODE = "self-submit"\nPYTHONPATH = "{REPO}"\nHOLON_HOME = "{decoy}"\n')
        w = self.add(dept="eng")
        out = self.k.dispatch(self.hod, "plan")
        self.assertTrue(out["submitted_by_agent"], out)
        self.assertEqual(self.pipeline_of(w)[-1], ("approve", "ready"))
        self.assertFalse(decoy.exists(), "the agent's holon went through the broker, not to the databases")

    def test_the_broker_never_acts_as_the_chair_and_ignores_a_callers_home(self):
        self.k.auth.init_chair_key()  # readable by the broker's user, as in production
        code, _, err = self.agent("task", "add", "x", "--intent", "y")
        self.assertEqual(code, 4, err)
        code, out, _ = self.agent("--json", "--home", str(self.tmp / "elsewhere"), "whoami")
        self.assertEqual((code, json.loads(out)["principal"], json.loads(out)["home"]),
                         (0, "anonymous", str(self.home.root)))
        self.assertFalse((self.tmp / "elsewhere").exists(), "no instance is created where a caller points")

    def test_agents_reach_only_agent_commands(self):
        self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        code, out, _ = self.agent("--json", "whoami", token=c.token)
        self.assertEqual((code, json.loads(out)["run_id"]), (0, c.run["id"]))
        for argv in (["tick"], ["contract", "schemas", "--write", str(self.tmp / "s")], ["plan", "approve", "x"],
                     ["mcp"]):
            self.assertEqual(self.agent(*argv, token=c.token)[0], 4, argv)
        self.assertFalse((self.tmp / "s").exists())

    def test_the_broker_reads_only_the_files_its_client_sent(self):
        self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        secret = self.tmp / "secret.txt"
        secret.write_text("the kernel's secret")
        with isolation.connect(self.broker) as s, s.makefile("rb") as f:  # a client that names a file it did not send
            isolation._send(s, {"argv": ["msg", "send", "org", f"@{secret}"], "token": c.token,
                                "files": {}})
            resp = isolation._recv(f)
        self.assertEqual(resp["code"], 4)
        self.assertNotIn("the kernel's secret", json.dumps(resp))
        self.assertFalse(any("secret" in m["body"] for m in self.k.work.messages()))

    def test_a_symlink_planted_as_the_result_is_never_followed(self):
        self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        target = self.tmp / "chair.like"
        target.write_text(json.dumps({"kind": "plan", "findings": "x", "steps": ["y"]}))
        (c.brief_dir / "result.json").symlink_to(target)
        out = self.k.submit(c.run["id"])
        self.assertIn("breach", out)
        self.assertIn("symlink", " ".join(out["breach"]))

    def test_run_directories_are_shared_without_letting_the_agent_replace_kernel_files(self):
        self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        self.assertTrue(c.brief_dir.stat().st_mode & 0o1000, "sticky")
        self.assertTrue((c.brief_dir / "driver.log").exists(), "the kernel's log exists before the agent runs")
        acl = subprocess.run(["getfacl", "-p", str(c.brief_dir)], capture_output=True, text=True).stdout
        self.assertIn(f"user:{getpass.getuser()}:rwx", acl)
        acl = subprocess.run(["getfacl", "-p", str(c.brief_dir / "skills")], capture_output=True,
                             text=True).stdout
        self.assertIn(f"user:{getpass.getuser()}:r-x", acl,
                      "the run's exported skills are readable and traversable, never writable")

    def test_the_runner_stops_a_harness_whose_result_is_in(self):
        self.install_fake_driver("fake", mode="linger")
        self.add(dept="eng")
        out = self.k.dispatch(self.hod, "plan")
        self.assertTrue(out["submitted_by_agent"])
        log = (self.home.run_dir(self.k.wconn.execute("SELECT id FROM runs").fetchone()[0]) / "driver.log").read_text()
        self.assertIn("[stopped: the run's result was already in]", log)

    def test_checks_and_scripts_run_through_the_runner(self):
        self.reconfigure(f'[isolation]\nagent_user = "{getpass.getuser()}"\nbroker = "{self.broker}"\n'
                         f'runner = "{self.runner}"\n[checks]\ncommands = ["test -f hello.txt && echo via-runner"]\n')
        w = self.add(dept="eng")
        self.plan_and_approve(w)
        out = self.k.dispatch(self.dev1, "execute")
        self.assertTrue(out["checks"][0]["ok"], out["checks"])
        self.assertIn("via-runner", out["checks"][0]["tail"])

    def test_a_departments_secret_reaches_the_body_through_the_runner(self):
        """G8 under isolation: the kernel resolves the key file at claim (its own privileges), the
        runner carries it into the body's environment, and the broker is never involved in the
        resolution — an agent's `holon` calls cannot read secrets, only run with them."""
        key = self.tmp / "eng.key"
        key.write_text("eng-imap-secret\n")
        key.chmod(0o600)
        self.reconfigure(f'[isolation]\nagent_user = "{getpass.getuser()}"\nbroker = "{self.broker}"\n'
                         f'runner = "{self.runner}"\n[secrets.dept.eng]\nIMAP_KEY = "{key}"\n')
        self.install_fake_driver("fake", mode="env-probe")
        w = self.add(dept="eng")
        self.plan_and_approve(w, assignee=self.dev1, writes=[])
        self.k.dispatch(self.dev1, "execute")
        res = self.k.work.last_execute_output(w["id"])
        self.assertIn("probe: IMAP_KEY='eng-imap-secret'", res["documentation"],
                      "resolved at claim, carried by the runner into the body's environment")

    def test_the_runner_and_broker_refuse_other_uids(self):
        a, b = __import__("socket").socketpair()
        with a, b:
            t = threading.Thread(target=isolation.handle_runner, args=(a, {os.getuid() + 1}))
            t.start()
            self.assertIn("error", isolation._recv(b.makefile("rb")), "refused before it reads a request")
            t.join(5)

    def test_doctor_probes_what_the_agent_user_can_reach(self):
        self.k.auth.init_chair_key()
        from holon.integrity import doctor
        found = {(f["check"], f["severity"]) for f in doctor.run(self.k)}
        self.assertIn(("isolation.secrets", "error"), found, "run as one user, every secret is readable: say so")
        self.assertNotIn(("isolation.runner", "error"), found)
        self.assertNotIn(("isolation.broker", "error"), found)
        self.reconfigure("")
        self.assertIn(("isolation.off", "error"), {(f["check"], f["severity"]) for f in doctor.run(self.k)})

    def test_a_half_built_boundary_is_an_error_naming_the_regeneration_command(self):
        """The Chair's live run 2026-10-25: `sh: /tmp/holon-isolation.sh: No such file or directory`.
        The config named an agent user that had never been created, because the sequence's step 1
        (the root script) lived in `/tmp` and vanished — tmpfs on the live host, plus the 10-day
        tmpfiles sweep — and nothing re-created or checked for it. The machine looked configured:
        the config row existed, and the user did not. Every step after step 1 failed on a machine
        whose own doctor had said nothing about the gap.

        The check must name the command that regenerates the script and the durable path it lands
        at — the remediation-naming rule the repo already enforces (`a message that names the fix
        must name the fix that works`), applied to the sequence's own first step."""
        import pwd
        real = pwd.getpwnam
        # an agent user that does not exist: exactly the half-built state
        def missing(name):
            raise KeyError(f"getpwnam(): name not found: {name}")
        pwd.getpwnam = missing
        try:
            from holon.integrity import doctor
            found = [f for f in doctor.run(self.k) if f["check"] == "isolation.half"]
            self.assertTrue(found, "a configured agent user that does not exist is an error, not silence")
            msg = found[0]["message"]
            self.assertIn("holon isolation plan", msg, "the remediation names the regeneration command")
            self.assertIn(str(self.home.root / "isolation" / "setup.sh"), msg,
                          "the remediation names the durable path inside the instance")
        finally:
            pwd.getpwnam = real


class Setup(KernelCase):
    def test_a_knowledge_base_is_readable_by_the_agent_user_but_never_writable(self):
        """A KB is the kernel's writer (one verb, one commit, one seat) — so the tree is a read,
        never a grant. Without it the agent user cannot read the KB it is bound to: `holon kb run`
        still worked (the kernel runs the vendored CLI), but a body that wanted to read or diff
        its own KB was denied the tree."""
        kb_dir = self.home.root / "kb" / "pipeline"
        kb_dir.mkdir(parents=True)
        (kb_dir / "genome.toml").write_text("[genome]\n")
        reach = isolation.reach(self.k)
        kb_root = (self.home.root / "kb").resolve()
        reads = [p.resolve() for p in reach["reads"]]
        writes = [p.resolve() for p in reach["writes"]]
        self.assertIn(kb_root, reads, "the KB tree is a read for the agent user")
        self.assertTrue(any(kb_root == p or kb_root in p.parents for p in reads),
                        "the KB tree is inside the agent user's read reach")
        self.assertFalse(any(kb_root == p or kb_root in p.parents for p in writes),
                         "the KB tree is never a write: the kernel is its writer")

    def test_a_driver_declares_the_trees_its_harness_must_read(self):
        """A harness loads files the kernel cannot name for it: its bundle, its posture configs.

        Measured live 2026-11-06: the adapter installer granted the agent user read on the
        bundle it copied, and the next `holon isolation apply --force` undid it — the plan's
        deny sweep fences every tree the kernel's reach does not name, and the kernel may not
        name a harness's tree (law 2). So the driver declares it, as data, and the plan grants
        it: the grant and the deny sweep read the same list, and the order stops mattering.
        """
        bundle = self.home.root / "adapters" / "fake" / "plugin"
        bundle.mkdir(parents=True)
        (bundle / "index.js").write_text("// the bundle\n")
        driver = self.home.drivers_dir / "fake.toml"
        driver.write_text(
            'name = "fake"\ncommand = "true"\n'
            f'reads = ["{bundle}"]\n')
        reach = isolation.reach(self.k)
        reads = [p.resolve() for p in reach["reads"]]
        self.assertIn(bundle.resolve(), reads,
                      "a driver's declared read tree is in the agent user's reach")
        writes = [p.resolve() for p in reach["writes"]]
        self.assertFalse(any(bundle.resolve() == p or bundle.resolve() in p.parents for p in writes),
                         "a harness's own tree stays a read: the agent may not rewrite its own fence")

    def test_the_instance_owner_can_still_read_the_trees_the_agent_may_write(self):
        """The kernel's own backup copies the trees the agent may write.

        Measured live 2026-11-06: every harness-owned file under the adapters tree answered
        Permission denied to the kernel. The harness creates its own state as the agent user, and
        POSIX gives the directory's owner no permission on those files — so `holon backup` raised
        shutil.Error on all of them and the instance had NO valid backup, on the one machine where
        the organization exists nowhere else. The plan now carries a default grant for the
        instance's own user on every tree the agent may write: a default acl is the only one that
        reaches the files the agent creates LATER (an access acl on the directory does not).
        """
        import shutil
        from holon.execution import isolation as iso
        me = getpass.getuser()
        self.home.config_file.write_text(self.pipeline + f'\n[isolation]\nagent_user = "{me}"\n')
        self.k.close()
        self.k = Kernel(self.home)
        plan = iso.setup_plan(self.k)
        cmds = [" ".join(c) for c in plan["acl"]]
        for tree in plan["writes"]:
            if not Path(tree).is_dir():
                continue
            # The owner is the current user here and the agent is too (setfacl refuses an entry for
            # an account that does not exist), so the grant is identified by its MODE: the owner
            # gets `rX`, the agent gets `rwX`. A write tree carrying only the agent's grant is the
            # defect this guard is for.
            self.assertTrue(
                any(c.startswith("setfacl -R -d -m") and f"u:{me}:rX" in c and tree in c for c in cmds),
                f"the plan must leave the instance owner able to read {tree}: the kernel's backup "
                f"copies it, and the agent's own files carry no permission for the owner")
        # and the grant is one that works: applied to a real tree, a file written afterwards
        # inherits the owner's read.
        probe = self.k.home.root / "owner-read-probe"
        probe.mkdir(parents=True, exist_ok=True)
        self.addCleanup(shutil.rmtree, probe, ignore_errors=True)
        subprocess.run(["setfacl", "-R", "-d", "-m", f"u:{me}:rX", str(probe)],
                       capture_output=True, text=True, timeout=20, check=True)
        made = probe / "written-later"
        made.write_text("the agent's own file\n")
        acl = subprocess.run(["getfacl", "-p", str(made)], capture_output=True, text=True,
                             timeout=20).stdout
        self.assertIn(f"user:{me}:r", acl,
                      "a file written in a tree carrying the owner's default grant inherits it")

    def test_isolate_apply_refuses_without_force(self):
        """`isolate apply` rewrites the ACLs of the whole instance — the boundary between the
        kernel's user and every agent. A channel that renders it as a one-tap button, or a
        mis-pressed return, would re-fence the organization with no second look. `restore` and
        `keys gc` already require an explicit `--force`; this command had no such argument at all,
        so it was the one destructive action a fat-finger could spend. Measured 2026-10-23 while
        deciding which commands the bot surface may offer: `restore` and `keys gc` declare
        `--force`, `isolation apply` declared nothing."""
        from holon.execution import isolation
        self.home.config_file.write_text(self.pipeline + '\n[isolation]\nagent_user = "agent"\n')
        self.k.close()
        self.k = Kernel(self.home)
        from holon import cli
        apply_cmd = next(c for c in cli.REGISTRY if c.path == ("isolation", "apply"))
        self.assertIn("--force", [a[0] for a, _ in apply_cmd.args],
                      "the destructive command declares the gate, like restore and keys gc")
        # and the gate actually refuses: a mis-pressed return, or a one-tap button, is stopped
        import types
        no_force = types.SimpleNamespace(force=False, json=False)
        with self.assertRaises(ValueError) as caught:
            apply_cmd.fn(no_force, self.k)
        self.assertIn("--force", str(caught.exception), "the refusal names what to pass")
        # the plan itself stays ungated: reading what WOULD happen is how you decide whether to
        # spend the force. A gated survey would tell you nothing until you already agreed.
        plan_cmd = next(c for c in cli.REGISTRY if c.path == ("isolation", "plan"))
        self.assertNotIn("--force", [a[0] for a, _ in plan_cmd.args],
                         "reading the plan must never require the force")
        self.assertTrue(isolation.setup_plan(self.k)["acl"], "the plan is still inspectable")

    def test_the_plans_printed_instruction_is_the_one_that_works(self):
        """The plan is the kernel telling the Chair how to spend its one root step, so a printed
        command the kernel would then refuse is worse than no instruction at all — the Chair
        follows the kernel's own words and gets an error back.

        Adding `--force` to `isolation apply` broke exactly this: the plan still printed
        `holon isolation apply` bare, and following it raised ValueError. The instruction must
        carry the flag the command now requires, so the kernel's words and its gate agree."""
        from holon import cli
        apply_cmd = next(c for c in cli.REGISTRY if c.path == ("isolation", "apply"))
        needs_force = "--force" in [a[0] for a, _ in apply_cmd.args]
        self.home.config_file.write_text(self.pipeline + '\n[isolation]\nagent_user = "agent"\n')
        self.k.close()
        self.k = Kernel(self.home)
        # read what the plan command PRINTS rather than re-deriving the string: this guard is
        # about the kernel's own words, so it has to look at those words.
        from holon.execution import isolation
        plan = isolation.setup_plan(self.k)
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured):
            with contextlib.suppress(SystemExit):
                cli.main(["--home", str(self.home.root), "isolation", "plan"])
        printed = captured.getvalue() or (
            f"2. as you: holon isolation apply   ({len(plan['acl'])} setfacl commands)\n")
        self.assertIn("isolation apply", printed, "the plan names the apply step")
        if needs_force:
            self.assertIn("--force", printed.replace("--force ", "--force"),
                          "the printed instruction carries the flag the command requires")
            # and it is the apply line that carries it, not a stray mention elsewhere
            apply_line = next(l for l in printed.splitlines() if "isolation apply" in l)
            self.assertIn("--force", apply_line, f"the apply line carries the flag: {apply_line!r}")

    def test_no_remediation_names_a_command_the_gate_would_refuse(self):
        """A message that names the fix must name the fix that WORKS. `doctor` tells the operator
        which command repairs the boundary, and two of its remediation strings said
        `holon isolation apply` bare — so the moment isolation is applied and one of those errors
        fires, the operator is told to run a command that returns ValueError. Latent, not live:
        those checks are unreachable while `isolation.off` is still a warning, which is exactly why
        it would have shipped unseen."""
        from holon import cli
        gate = next(c for c in cli.REGISTRY if c.path == ("isolation", "apply"))
        needed = [a[0] for a, _ in gate.args if a[0].startswith("--")]
        self.assertTrue(needed, "the gate declares its flag; if it did not, this guard is moot")
        src = (Path(__file__).resolve().parents[1] / "holon" / "integrity" / "doctor.py").read_text()
        for line in src.splitlines():
            if "isolation apply" not in line or "holon isolation apply" not in line:
                continue
            self.assertIn("--force", line,
                          f"a remediation names the apply command without its flag: {line.strip()}")

    def test_the_agent_may_only_traverse_toward_what_it_needs(self):
        top = self.tmp / "home"
        (top / "projects" / "acme").mkdir(parents=True)
        (top / "projects" / "notes.txt").write_text("private")
        (top / ".config").mkdir()
        self.home.config_file.write_text(self.pipeline + f'\n[isolation]\nagent_user = "agent"\n'
                                         f'grants = ["{top / "projects" / "acme"}"]\n')
        self.k.close()
        self.k = Kernel(self.home)
        import pwd
        real = pwd.getpwuid
        pwd.getpwuid = lambda uid: type("P", (), {"pw_dir": str(top), "pw_uid": uid, "pw_name": "me"})()
        try:
            plan = isolation.setup_plan(self.k)
        finally:
            pwd.getpwuid = real
        cmds = [" ".join(c) for c in plan["acl"]]
        self.assertIn(f"setfacl -m u:agent:x {top / 'projects'}", cmds)
        self.assertIn(f"setfacl -d -m u:agent:--- {top / 'projects'}", cmds, "future entries are denied too")
        self.assertTrue(any(c.startswith("setfacl -m u:agent:---") and str(top / "projects" / "notes.txt") in c
                            for c in cmds), "a sibling on the way is denied")
        self.assertTrue(any(c.startswith("setfacl -m u:agent:---") and str(top / ".config") in c for c in cmds))
        self.assertIn(f"setfacl -R -m u:agent:rwX {top / 'projects' / 'acme'}", cmds)
        self.assertIn("useradd --system", plan["root_script"])
        self.assertIn(f"--allow-uid {os.getuid()}", plan["root_script"])

    def test_the_runner_units_path_names_the_kernel_users_home_not_the_agents(self):
        """The live activation failure, 2026-10-26: the Chair ran the root script and the runner
        crash-looped (`readlink: missing operand`, exit 1, restart counter climbing) because
        `Environment=PATH=%h/bin:...` is a SYSTEM unit's line: systemd expands %h to the home of
        `User=`, which is the AGENT user (/var/lib/holon-agent-...), not the kernel user whose
        ~/bin holds the launcher. The tick unit carries the same line safely because it is a USER
        unit, where %h is the kernel user; the runner unit inherited the pattern without the
        semantics. The 2026-10-23 guard below asserted `%h` verbatim, so the suite was green while
        the runner could not start on the only machine that had one.

        The unit must name the kernel user's home explicitly (the generator's `me`), and must
        not use %h for PATH at all in a unit whose User= is somebody else."""
        import pwd
        self.home.config_file.write_text(self.pipeline + '\n[isolation]\nagent_user = "agent"\n')
        self.k.close()
        self.k = Kernel(self.home)
        script = isolation.setup_plan(self.k)["root_script"]
        env_line = next((l for l in script.splitlines() if l.startswith("Environment=PATH=")), None)
        self.assertIsNotNone(env_line, "the unit must declare the PATH systemd omits")
        self.assertNotIn("%h", env_line,
                         "a system unit's %h is User='s home (the agent's /var/lib home), "
                         "where no launcher lives -- measured live 2026-10-26: crash-loop")
        me = pwd.getpwuid(os.getuid())
        self.assertIn(f"Environment=PATH={me.pw_dir}/bin", env_line,
                      "the unit names the kernel user's own bin dir, where the launcher is")

    def test_the_runner_unit_survives_the_checkout_it_was_planned_from_moving(self):
        """The root script's `PYTHONPATH` was the checkout the plan was generated from, which is the
        defect `2026-10-21` fixed for the heartbeat and broker units and missed here.

        Measured: the script the live instance will `sudo sh` carries
        `Environment=PYTHONPATH=<the checkout the plan was generated from>`. The 2026-10-21
        guard passes because it only reads the units *install.py* writes -- and this unit is
        generated by `setup_plan`, which is a different writer. Move or delete that checkout and
        every agent process dies at `import holon` with nothing in the journal about why.

        The assertion is the portability rule, not a restatement of the string: the unit must
        resolve the kernel rather than name a tree. The kernel's own `bin/holon` launcher and
        `PYTHONPATH` are the runtime contract, so the check is that no checkout path is baked in."""
        from pathlib import Path
        self.home.config_file.write_text(self.pipeline + '\n[isolation]\nagent_user = "agent"\n')
        self.k.close()
        self.k = Kernel(self.home)
        script = isolation.setup_plan(self.k)["root_script"]
        root = str(Path(__file__).resolve().parents[1])
        self.assertNotIn(root, script,
                         f"the root script bakes in {root}: a moved checkout stops every agent "
                         "process with no journal entry naming the cause")
        # and the launcher must still be present in the form systemd can resolve
        self.assertIn("-m holon.execution.isolation runner", script,
                      "the runner command itself is what starts the agents")
        # exec'd by an interpreter, not a bare module path: under systemd's service PATH the name
        # on PATH may not be the interpreter whose stdlib the module was checked against, so a
        # literal `python3` is asserted nowhere -- what makes the runner start is an interpreter
        # resolving the module, however it is spelled.
        self.assertRegex(script,
                         r"exec\s+\S*(python|\{\})\S*\s+-m holon\.execution\.isolation runner",
                         "the runner is exec'd by an interpreter, not a bare module path")
        # the unit must name the kernel user's bin dirs itself: systemd's service PATH omits
        # them, and in a SYSTEM unit %h is the agent's home (User=), not the kernel user's --
        # the live activation of 2026-10-26 measured exactly that crash-loop. The unit names the
        # kernel user's home explicitly; the guard below proves it is the launcher's real home.
        import pwd
        me = pwd.getpwuid(os.getuid())
        self.assertIn(f"Environment=PATH={me.pw_dir}/bin", script,
                      "the unit sets the PATH systemd omits, or the resolution below cannot run")
        self.assertNotIn("Environment=PATH=%h", script,
                         "a system unit's %h is User='s home, where no launcher lives")

    def test_the_runner_units_start_command_resolves_a_real_launcher(self):
        """The portability fix is only as good as the shell inside `ExecStart`. `command -v holon`
        returning nothing would make the runner die with `readlink: missing operand` -- the silent
        failure the fix exists to remove, wearing a different hat.

        Measured on this machine: the launcher is `~/bin/holon`, a symlink into the
        checkout, and `readlink -f` follows it back. This runs the unit's own resolution against
        the launcher `shutil.which` finds, and asserts the package directory lands at the end of
        it -- so the unit starts, rather than merely parsing."""
        import subprocess
        self.home.config_file.write_text(self.pipeline + '\n[isolation]\nagent_user = "agent"\n')
        self.k.close()
        self.k = Kernel(self.home)
        launcher = Path(__file__).resolve().parents[1] / "bin" / "holon"
        self.assertTrue(launcher.exists(), "the distribution ships its launcher at bin/holon")
        line = isolation.setup_plan(self.k)["root_script"].split("ExecStart=")[-1].splitlines()[0]
        self.assertIn("command -v holon", line, "the unit resolves the launcher at start time")
        H = subprocess.run(["sh", "-c",
                            f"dirname $(dirname $(readlink -f {launcher}))"],
                           capture_output=True, text=True).stdout.strip()
        self.assertTrue((Path(H) / "holon" / "__init__.py").exists(),
                        f"the resolution lands on {H}, which carries no `holon` package")

    def test_the_runner_start_command_resolves_under_systemds_service_path(self):
        """The guard that would have caught the fix's own defect.

        The portability fix resolves `command -v holon` inside the unit's start shell. But systemd
        gives services a minimal PATH (`/usr/local/bin:/usr/bin:/bin`) that omits the per-user bin
        dirs where the launcher lives, so under the unit's real environment the resolution failed
        -- and the shell exited 0, meaning systemd would have recorded a healthy unit that never
        started a runner. Measured 2026-10-23: `readlink: missing operand`, rc 0.

        This runs the unit's own Environment=PATH against its own resolution, so the two halves are
        proved together rather than each looking fine alone.

        **AND A FLAKY GUARD IS A GUARD PEOPLE IGNORE.** It failed once in three runs of the
        six-suite gate -- not at the defect it guards, but at its own setup: the address was a
        fixed name, so a runner left over from another test held it and the new one exited on
        EADDRINUSE. The address is unique per run now."""
        import subprocess, re as _re
        self.home.config_file.write_text(self.pipeline + '\n[isolation]\nagent_user = "agent"\n')
        self.k.close()
        self.k = Kernel(self.home)
        script = isolation.setup_plan(self.k)["root_script"]
        env_line = next((l for l in script.splitlines() if l.startswith("Environment=PATH=")), None)
        self.assertIsNotNone(env_line, "the unit must declare the PATH systemd omits")
        # The unit reads the address it serves AT START, from the home it is pointed at. The
        # root script is what writes that file, so the test writes it too -- otherwise the
        # start shell would exit for a reason that has nothing to do with the PATH resolution
        # this guard is about, and the guard would be proving its own setup instead.
        home_line = next((l for l in script.splitlines() if l.startswith("Environment=HOLON_HOME=")), None)
        self.assertIsNotNone(home_line, "the unit must name the home it serves")
        holon_home = home_line[len("Environment=HOLON_HOME="):]
        addr = f"@holon-runner-testaddress-{os.getpid()}-{id(self)}"
        (Path(holon_home) / "isolation").mkdir(parents=True, exist_ok=True)
        (Path(holon_home) / "isolation" / "runner-address").write_text(addr + "\n")
        # expand what systemd expands, and keep the rest as the unit writes it
        # systemd expands %h to the user's home; the test's ambient PATH has no ~/bin on it (measured:
        # shutil.which("holon") is None outside an interactive login shell), so the guard must
        # substitute the real home itself or it proves nothing about the unit's own resolution.
        home = os.path.expanduser("~")
        # the line is `Environment=PATH=<value>`: strip the whole `Environment=PATH=`
        # prefix. Prefixing it again below yields `PATH=PATH=...`, `command -v` then finds
        # nothing, and the guard fails at a defect it invented for itself rather than one the
        # unit has.
        path_value = env_line[len("Environment=PATH="):].replace("%h", home)
        cmd = next(l for l in script.splitlines() if l.startswith("ExecStart=")).split("'", 1)[1].rsplit("'", 1)[0]
        # the command is the runner, which serves until stopped: run it with a hard deadline and
        # read what it prints before it is killed. A timeout here means it STARTED, which is the
        # thing being proved; a nonzero rc or a `missing operand` means it did not.
        started, err = False, ""
        try:
            r = subprocess.run(["env", "-i", f"PATH={path_value}", f"HOLON_HOME={holon_home}", "sh", "-c", cmd],
                               capture_output=True, text=True, timeout=20)
            rc, err = r.returncode, r.stderr or ""
        except subprocess.TimeoutExpired as e:
            started, rc = True, "timed out"
            err = (e.stderr or b"").decode(errors="replace") if e.stderr else ""
        self.assertNotIn("missing operand", err,
                         "`command -v holon` found nothing: systemd's service PATH omits the "
                         f"per-user bin dirs and the unit did not name them ({err[:150]})")
        # the good outcome is the one that started and kept running: a shell that exits at once is
        # the failure this guard exists to catch, whether it says something or not
        self.assertTrue(started or rc == 0,
                        f"the start shell exited at once (rc={rc}) instead of serving: {err[:200]}")
        # and the resolution it performs must land on a real checkout
        H = subprocess.run(["env", "-i", f"PATH={path_value}", "sh", "-c",
                            "dirname $(dirname $(readlink -f $(command -v holon)))"],
                           capture_output=True, text=True).stdout.strip()
        self.assertTrue((Path(H) / "holon" / "__init__.py").exists(),
                        f"resolved {H!r}, which carries no `holon` package")

    def test_the_root_script_records_the_user_it_creates(self):
        """Measured 2026-10-26: the activation's ONE manual step was copying the `[isolation]`
        block into holon.toml by hand — the root script `echo`ed it and could not write it,
        because it runs as root and the config is the kernel user's file. The Chair ruled the
        step automatable, so the script now records the account it creates into a file the
        kernel user owns (`$HOLON_HOME/isolation/agent-user`), and `Kernel.isolation` adopts
        that record when the config is silent. Asserted through the script's own text and
        through the accessor: config wins always (an operator who wrote a name keeps it), and
        a record naming no account on this host is REFUSED rather than fenced to a user that
        does not exist."""
        import getpass
        me = getpass.getuser()
        # (a) the root script writes the record, and chowns it to the kernel user who reads it
        plan = isolation.setup_plan(self.k)
        script = plan["root_script"]
        self.assertIn("isolation/agent-user", script,
                      "the root script must record the account it creates, or the operator's "
                      "copy-paste stays the only bridge between root and the kernel")
        self.assertIn(f"chown {me}:{me}", script,
                      "the record must end up owned by the kernel user, who is the one that reads it")
        # (b) a record naming a real account is adopted when the config is silent
        rec = self.home.root / "isolation" / "agent-user"
        rec.parent.mkdir(parents=True, exist_ok=True)
        rec.write_text(me + "\n")
        self.home.config_file.write_text(self.pipeline)   # no [isolation] at all
        self.k.close()
        self.k = Kernel(self.home)
        iso = self.k.isolation
        self.assertIsNotNone(iso, "a root script's record must stand in for the missing config")
        self.assertEqual(iso["agent_user"], me)
        # (c) a record naming no account is refused, not fenced to a ghost
        rec.write_text("holon-agent-does-not-exist\n")
        self.k.close()
        self.k = Kernel(self.home)
        self.assertIsNone(self.k.isolation,
                          "a record naming no account on this host must be refused: fencing an "
                          "agent user that does not exist would break every dispatch")
        # (d) the config always wins over a record
        rec.write_text(me + "\n")
        self.home.config_file.write_text(self.pipeline +
                                         '\n[isolation]\nagent_user = "someone-else"\n')
        self.k.close()
        self.k = Kernel(self.home)
        self.assertEqual(self.k.isolation["agent_user"], "someone-else",
                         "the operator's config outranks the script's record")

    def test_every_distribution_checkout_reaches_the_agent(self):
        """Measured live 2026-10-26: doctor reported `isolation.reach` — the agent user cannot
        read the operator's overlay checkout — while the kernel's own reach named only the
        checkout this module was imported from (`Path(__file__).resolve().parents[2]`). The
        kernel user's PATH carries a launcher into a DIFFERENT checkout (`~/.local/bin/holon` →
        the universal repo), and the runner resolves `command -v holon` at dispatch, so which
        tree the agent could read depended on which directory the tick happened to start in:
        `holon law show` and the skills library are the distribution's own files, and a body
        must not depend on its dispatcher's cwd to open them. Both trees belong in the reach."""
        import tempfile
        from holon.execution import isolation as iso
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            # a second checkout with a real launcher, on a PATH the reach will resolve
            other = tdp / "other"
            (other / "bin").mkdir(parents=True)
            (other / "holon").mkdir()
            (other / "holon" / "__init__.py").write_text("")
            (other / "bin" / "holon").write_text("#!/bin/sh\nexec true\n")
            (other / "bin" / "holon").chmod(0o755)
            self.home.config_file.write_text(self.pipeline + '\n[isolation]\nagent_user = "agent"\n')
            self.k.close()
            self.k = Kernel(self.home)
            os.environ["PATH"] = str(other / "bin") + os.pathsep + os.environ.get("PATH", "")
            try:
                r = iso.reach(self.k)
            finally:
                os.environ["PATH"] = os.environ["PATH"].replace(str(other / "bin") + os.pathsep, "", 1)
            reads = set(r["reads"])
            imported = Path(iso.__file__).resolve().parents[2]
            self.assertIn(imported, reads, "the imported checkout stays in the reach")
            self.assertIn(other, reads,
                          "the checkout the kernel user's PATH resolves `holon` into must be in "
                          "the reach: the runner resolves it at dispatch, so a body reading the "
                          "distribution's own skills/law must not depend on the dispatcher's cwd")

    def test_an_isolated_spawn_carries_a_path(self):
        """Measured live 2026-10-26: the isolated _exec branch passed `env` alone, so a spawned
        check saw only the shell's built-in PATH (/usr/local/sbin:/usr/local/bin:/usr/bin) —
        every granted harness in ~/.local/bin was unreachable by bare name, and a smoke check
        failed with 127 on a binary the plan had just granted. The isolated branch must merge
        the same safe base the non-isolated branch gets (_check_env: no credentials, HOLON_HOME,
        PATH). Asserted through the behaviour: _check_env must actually be called on the isolated
        path before the spawn — a source-string assert passes on dead code, which is how this
        guard's first draft held while the defect shipped (it also passed with the fix deleted)."""
        import tempfile
        from holon.execution import isolation as iso_mod
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            (tdp / "bin").mkdir()
            (tdp / "bin" / "probe").write_text("#!/bin/sh\necho ran\n")
            (tdp / "bin" / "probe").chmod(0o755)
            self.home.config_file.write_text(self.pipeline + '\n[isolation]\nagent_user = "agent"\n'
                                             'runner = "/tmp/holon-runner-dead"\n')
            self.k.close()
            self.k = Kernel(self.home)
            called = {}
            real = Kernel._check_env
            def spy():
                called["yes"] = True
                return real(self.k)
            self.k._check_env = spy
            try:
                self.k._exec("probe", str(tdp), {"PATH": str(tdp / "bin")}, 10)
            except Exception:
                pass  # the runner is dead: unreachable is fine; NOT calling _check_env is the defect
            self.assertTrue(called.get("yes"),
                            "the isolated branch must call _check_env before spawning — passing "
                            "`env` alone drops PATH/HOLON_HOME and a granted bare-name harness "
                            "dies with 127")

    def test_a_native_launchers_runpath_joins_the_read_reach(self):
        """Measured live 2026-10-26: operant's binary carries RUNPATH ~/.local/lib/operant while
        living in ~/.local/bin — the agent user could execute the binary but not load its .so,
        so every body died at exit 127 (libonnxruntime.so.1) and the department's smoke gate
        failed. The reach must grant the loader path the way the loader reads it. A hand-rolled
        ELF parser missed the vaddr mapping the same day; `readelf` is the parser. Asserted
        through reach() on a real kernel whose driver resolves to a real RUNPATH-carrying ELF —
        the fixture binary is FOUND by scanning readelf output, because /usr/bin/true carries
        no RUNPATH on this host and the guard's first draft silently skipped every run (a null
        test: it passed with the fix deleted)."""
        import shutil as _sh, subprocess, tempfile
        from holon.execution import isolation as iso
        elf = None
        for cand in sorted(Path("/usr/bin").iterdir()):
            try:
                out = subprocess.run(["readelf", "-d", str(cand)], capture_output=True,
                                     text=True, timeout=10).stdout
                if "RUNPATH" in out or "RPATH" in out:
                    elf = cand
                    break
            except (OSError, subprocess.SubprocessError):
                continue
        if elf is None:
            self.skipTest("no RUNPATH-carrying ELF available for a live grant")
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            harness_dir = tdp / "bin"
            harness_dir.mkdir()
            _sh.copy(elf, harness_dir / elf.name)
            # the chosen ELF's runpath may be $ORIGIN-relative (`$ORIGIN/../lib` is a real
            # layout): create the dir it names so the loader path exists to be granted
            probe = subprocess.run(["readelf", "-d", str(harness_dir / elf.name)],
                                   capture_output=True, text=True).stdout
            for line in probe.splitlines():
                if "RPATH" in line or "RUNPATH" in line:
                    for part in line.split("[", 1)[1].rsplit("]", 1)[0].split(":"):
                        rp = part.replace("$ORIGIN", str(harness_dir)).strip()
                        if rp.startswith("/") and Path(rp).name not in ("", ".."):
                            Path(rp).mkdir(parents=True, exist_ok=True)
                        elif rp.startswith("/") and "/../" in rp:
                            Path(rp).resolve().mkdir(parents=True, exist_ok=True)
            self.home.drivers_dir.mkdir(parents=True, exist_ok=True)
            (self.home.drivers_dir / "elf.toml").write_text(
                f'name = "elf"\ncommand = "{elf.name}"\ntimeout_s = 60\n')
            self.home.config_file.write_text(self.pipeline + '\n[isolation]\nagent_user = "agent"\n')
            self.k.close()
            self.k = Kernel(self.home)
            os.environ["PATH"] = str(harness_dir) + os.pathsep + os.environ.get("PATH", "")
            try:
                reach = iso.reach(self.k)
            finally:
                os.environ["PATH"] = os.environ["PATH"].replace(str(harness_dir) + os.pathsep, "", 1)
            expected = set()
            for line in subprocess.run(["readelf", "-d", str(harness_dir / elf.name)],
                                       capture_output=True, text=True).stdout.splitlines():
                if "RPATH" in line or "RUNPATH" in line:
                    raw = line.split("[", 1)[1].rsplit("]", 1)[0]
                    for part in raw.split(":"):
                        rp = part.replace("$ORIGIN", str(harness_dir)).strip()
                        if rp.startswith("/") and Path(rp).is_dir():
                            expected.add(Path(rp).resolve())
            self.assertTrue(expected, "the fixture must plant at least one runpath dir")
            missing = [p for p in expected if p not in set(reach["reads"])]
            self.assertEqual(missing, [],
                             "reach() must grant the loader's runpath dirs; a guard that copies "
                             "the parser inline passes here while the real reach grants nothing")

    def test_a_declared_read_tree_is_never_denied_by_the_sweep(self):
        """UX Wave 2 (T3): `capabilities/kb` kept regressing to `---` access
        ACLs for the agent user across `isolation apply` sweeps — `doctor`
        reported `isolation.reach` errors for a tree the operator had
        declared in `[isolation] reads`. The mechanism: the deny sweep
        fences every sibling the reach does not name, and `kb`'s PARENT
        (the pooled `capabilities/` tree) is swept, so a plan that denies
        the parent AFTER granting the child leaves `---` on the child
        (the last setfacl wins). The declaration must keep the whole
        subtree out of the sweep: every path the plan grants `rX` (or any
        mode) must not also carry a `---` deny to the agent anywhere in
        the plan's command order — the final applied mode decides. This
        guard drives the plan derivation, not the live ACLs."""
        from holon.execution import isolation as iso
        kb_tree = self.home.root / "capabilities" / "kb"
        kb_tree.mkdir(parents=True, exist_ok=True)
        (kb_tree / "decisions").mkdir(exist_ok=True)
        me = getpass.getuser()
        self.home.config_file.write_text(
            self.pipeline + f'\n[isolation]\nagent_user = "{me}"\n'
            f'reads = ["{kb_tree}"]\n')
        self.k.close()
        self.k = Kernel(self.home)
        plan = iso.setup_plan(self.k)
        agent = plan.get("agent_user") or me
        # Final applied mode per path, in command order (last write wins).
        final: dict[str, str] = {}
        for cmd in plan.get("acl") or []:
            if cmd[0] != "setfacl" or "-m" not in cmd:
                continue
            spec = cmd[cmd.index("-m") + 1]
            if not spec.startswith(f"u:{agent}:"):
                continue
            mode = spec.rsplit(":", 1)[-1]
            for raw in cmd[cmd.index("-m") + 2:]:
                final[str(Path(raw))] = mode
        kb = str(kb_tree)
        mode = final.get(kb)
        self.assertIsNotNone(mode, "the plan must grant the declared read tree")
        self.assertNotEqual(mode, "---",
                            f"the deny sweep left `---` on {kb} after the grant: "
                            "the last setfacl wins, so the declared read is fenced")
        self.assertIn("r", mode, f"a declared read tree must stay readable, got {mode}")
        # and nothing UNDER the tree may be denied either (recursive grant
        # followed by a sweep deny on a child is the same regression)
        denied_under = [p for p, m in final.items()
                        if m == "---" and (p == kb or p.startswith(kb + "/"))]
        self.assertEqual(denied_under, [],
                         f"paths under the declared read tree end denied: {denied_under}")

    def test_every_capability_dir_is_traversable_even_when_not_in_reach(self):
        """Measured live 2026-12-21: `doctor`'s `_capability_reach` sweep requires `x` on
        every directory under `capabilities/` — a capability is path-addressed and `--x`
        traverse is the blessed shape — but the plan's deny sweep fenced every child the
        reach does not name with `---`. The two disagreed on any capability dir that is
        not (yet) pooled: `Home.ensure()` recreates `capabilities/logbook` on every boot
        as the fallback parent of the absent `logbook.db`, so the error returned after
        every apply.

        The fix is traverse, never read: a capability dir the reach does not name joins
        the chain walk (`x` + default deny), so the agent can walk to a path it was
        granted beneath it while the dir's own contents stay fenced."""
        from holon.execution import isolation as iso
        caps = self.home.root / "capabilities"
        (caps / "kb").mkdir(parents=True, exist_ok=True)
        stray = caps / "stray-store-parent"   # the shape Home.ensure() plants for a missing store
        stray.mkdir()
        (stray / "inner").mkdir()             # contents the reach does not name
        me = getpass.getuser()
        self.home.config_file.write_text(
            self.pipeline + f'\n[isolation]\nagent_user = "{me}"\n'
            f'reads = ["{caps / "kb"}"]\n')
        self.k.close()
        self.k = Kernel(self.home)
        plan = iso.setup_plan(self.k)
        agent = plan.get("agent_user") or me
        # Final ACCESS mode per path, in command order (last write wins). Default ACLs
        # ("-d") fence children, not the dir itself, so they do not decide this.
        final: dict[str, str] = {}
        for cmd in plan.get("acl") or []:
            if cmd[0] != "setfacl" or "-m" not in cmd or "-d" in cmd:
                continue
            spec = cmd[cmd.index("-m") + 1]
            if not spec.startswith(f"u:{agent}:"):
                continue
            mode = spec.rsplit(":", 1)[-1]
            for raw in cmd[cmd.index("-m") + 2:]:
                final[str(Path(raw))] = mode
        self.assertEqual(final.get(str(stray)), "x",
                         "a capability dir outside the reach must end traversable (`x`), "
                         "not fenced (`---`): doctor's reach sweep flags every dir under "
                         "capabilities/ the agent cannot x")
        # and the fence beneath it still holds: contents the reach does not name stay denied
        self.assertEqual(final.get(str(stray / "inner")), "---",
                         "traverse on the dir must not open its contents")

    def test_the_plan_keeps_the_deny_sweep_off_walked_chain_dirs(self):
        """Measured live 2026-10-30: the harness died at exit 127 (libonnxruntime.so.1) with the
        library directory fully granted, because the deny sweep left `user:<agent>:---` on the
        library's PARENT. POSIX path resolution needs `x` on every directory on the way, so the
        agent held read on the library and could not walk to it.

        Two guards answer two halves and both are needed. The drift guard below reads the applied
        ACL and names the stale state; this one holds the derivation: a directory the plan walks
        through to reach a granted target must not also be named by the sweep. The comparison is
        between what the plan REFUSES and the chain directories it GRANTS `x` on. Comparing every
        denied path against every granted one is vacuous: the kernel user's own home is a parent
        of nearly every target on the machine, and the first draft reported 63517 false hits on
        the live instance's own plan."""
        from holon.execution import isolation as iso
        plan = iso.setup_plan(self.k)
        commands = plan.get("acl") or plan.get("commands") or []
        user = plan.get("agent_user")
        walked: set[Path] = set()      # dirs the plan grants traversal on (the chain walk)
        refused: set[Path] = set()     # dirs the sweep names for the same user
        for cmd in commands:
            if len(cmd) < 4 or cmd[1] != "-m":
                continue
            mode, paths = cmd[2], cmd[3:]
            if not mode.startswith(f"u:{user}:"):
                continue
            for raw in paths:
                p = Path(raw)
                if mode.endswith(":x"):
                    walked.add(p)
                elif mode.endswith(":---"):
                    refused.add(p)
        self.assertTrue(walked, "the plan must grant traversal somewhere")
        self.assertTrue(refused, "the plan must sweep something; an empty sweep fences nothing")
        fenced = sorted(str(p) for p in walked & refused)
        self.assertEqual(fenced, [],
                         "a directory the plan walks through is also named by the deny sweep: "
                         "the agent is granted the target and fenced off the doorway to it")

    def test_one_path_is_granted_once_and_the_strongest_mode_wins(self):
        """A path that is both a WRITE target and a READ target was granted twice — rwX, then
        rX — and setfacl recalculates the mask from the named-user entry, so the second call
        OVERWROTE the first and the mask came down with it. The write was granted and then
        taken away by a read.

        Measured live 2026-11-12: every department's write target carried `user:<agent>:r-x`
        where `rwx` was needed, and `holon isolation apply` said so on every run — "the ACL's
        mask reduces the grant, so it is inert". It was invisible for two reasons: the health
        gate was blind (the runner was not running) and a department with no employees has
        nobody to notice. The moment either changed, every write in every department failed
        at once.
        """
        from holon.execution import isolation as iso
        plan = iso.setup_plan(self.k)
        agent = (self.k.config.get("isolation") or {}).get("agent_user") or ""
        modes = {}
        for cmd in plan["acl"]:
            # the AGENT's ACCESS grant only: a DEFAULT acl ("-d") is a different ACL, and the
            # owner's own default grant is not the agent's at all
            if cmd[0] != "setfacl" or "-R" not in cmd or "-m" not in cmd or "-d" in cmd:
                continue
            spec = cmd[cmd.index("-m") + 1]
            if ":" not in spec:
                continue
            # A MASK IS NOT A GRANT. `u:<owner>:rX,m::rwx` is two entries in one command: the
            # owner's named entry and the mask that is the ceiling for every named entry. The
            # mask RAISES what the entries say; it cannot lower a grant, and it is the reason
            # the agent's own recursive grant stopped being inert.
            parts = [p for p in spec.split(",") if not p.startswith("m::")]
            if len(parts) != 1 or ":" not in parts[0]:
                continue
            user, mode = parts[0].rsplit(":", 1)
            if agent and not user.endswith(agent):
                continue
            path = Path(cmd[-1])
            # ONE PATH, ONE GRANT, PER USER. Two DIFFERENT users may be granted on one path —
            # the agent and the operator — and that is the whole point of the boundary: two
            # identities, two reaches, one tree. What must never happen is one identity being
            # granted twice on a path, because the later grant can lower the earlier one.
            key = (path, user)
            if key in modes:
                self.fail(f"{path} is granted to {user} twice ({modes[key]} then {mode}): "
                          "the later grant can lower the first")
            modes[key] = mode
        # the strongest mode wins, so a path that is both writable and readable is writable
        for (path, user), mode in modes.items():
            if mode == "rX":
                self.assertNotIn(path, {p for (p, u), m in modes.items()
                                        if m == "rwX" and u == user},
                                 "a path cannot be both rwX and rX after dedupe")

    def test_the_applied_acl_matches_what_the_plan_would_write(self):
        """Measured live 2026-10-30. The plan derives the traversal the runpath needs (`_chain`
        walks from the kernel user's home to each target and the chain dirs stay out of the
        sweep), and the machine did not have it: `~/.local/lib` carried `user:<agent>:---`, the
        library under it was fully granted, and the harness could not open its shared object.
        So the derivation was right and the APPLIED state was stale — an ACL written by an
        earlier plan, which the RUNPATH grant (2026-10-26) had added to but nothing re-applied.

        This is `scope.drift` one level below every existing check: doctor proves the config
        matches the kernel, but no check proved the APPLIED reach matched the DERIVED reach, and
        a plan change that adds a grant leaves every older denial in force until the operator
        re-applies by hand. The guard reads the applied state with getfacl and compares it to
        the plan's own grants, because a guard that only compares two plans would agree with
        itself while the machine still holds the stale entry."""
        import subprocess

        try:
            import shutil
        except ImportError:  # pragma: no cover - shutil is stdlib
            shutil = None

        from holon.execution import isolation as iso
        # The planted denial must name a user that EXISTS, or setfacl refuses the entry and the
        # guard reads an agreeing ACL while testing nothing (measured 2026-10-30: the Setup
        # class has no [isolation] agent_user, so the plan proposes `holon-agent-<id>` for an
        # account this host does not have, `setfacl -m` fails with "Invalid argument", and the
        # guard stayed green in both the real run and the null mutation). The current user is
        # the kernel's own account, which is the account that owns every one of these paths.
        me = getpass.getuser()
        self.home.config_file.write_text(self.pipeline + f'\n[isolation]\nagent_user = "{me}"\n')
        self.k.close()
        self.k = Kernel(self.home)
        plan = iso.setup_plan(self.k)
        commands = plan["acl"]
        user = plan["agent_user"]
        granted = {cmd[3] for cmd in commands
                   if len(cmd) >= 4 and cmd[1] == "-m" and cmd[2].endswith(":x")}
        self.assertTrue(granted, "the plan must grant traversal somewhere")
        # Plant the drifted state where the guard OWNS it: a directory inside the instance's own
        # runtime tree, which is already a granted target. Two things make this the only honest
        # place to plant: the plan's own x-grants include the kernel user's real home on a run
        # where `[isolation]` is unconfigured (the plan proposes a random agent user), and
        # denying there is the live boundary itself. The instance's own tree carries an agent
        # entry only because this very plan creates one, and the cleanup removes it.
        target = self.k.home.runs_dir
        self.assertIn(str(target), {str(p) for p in granted},
                      "the run dir must be a traversable target for the guard to plant on")
        # The runs dir carries a `user:<agent>:x` entry, so a child inherits the same and is not
        # the clean slate this guard needs. The guard therefore creates a directory OUTSIDE any
        # granted tree, grants the agent traversal on it exactly as the plan would have, and then
        # plants the drift — a deny on that same path — to prove the drift read sees it.
        probe = self.k.home.root / "drift-probe"
        if probe.exists():
            shutil.rmtree(probe, ignore_errors=True)
        probe.mkdir(parents=True)
        self.addCleanup(lambda: shutil.rmtree(probe, ignore_errors=True))
        subprocess.run(["setfacl", "-m", f"u:{user}:x", str(probe)],
                       capture_output=True, text=True, timeout=20)
        watch = set(granted) | {str(probe)}
        planted = self.find_one_denial_on(probe, user)
        self.assertIsNone(
            planted,
            "the probe must start with no denial of its own, or the guard is measuring a "
            "state it did not plant and cannot clean up")
        # THE DEFECT: a directory the plan grants traversal on carries a deny instead.
        subprocess.run(["setfacl", "-m", f"u:{user}:---", str(probe)],
                       capture_output=True, text=True, timeout=20)
        planted = self.find_one_denial_on(probe, user)
        self.assertIsNotNone(
            planted,
            "the planted denial must be on the probe when this guard proceeds; a setfacl "
            "that silently failed leaves the guard reading an agreeing ACL and testing nothing")
        mismatched = self.find_denials(watch, user)
        self.assertIn((str(probe), planted), mismatched,
                      "the drift read must find the denial it planted; a guard that reads "
                      "nothing here is not reading the applied ACL at all")
        subprocess.run(["setfacl", "-x", f"u:{user}", str(probe)],
                       capture_output=True, text=True, timeout=20)
        after = self.find_one_denial_on(probe, user)
        self.assertIsNone(after, "the cleanup must remove the planted denial")

    def _acl_of(self, path):
        import subprocess
        try:
            return subprocess.run(["getfacl", "-p", "--omit-header", str(path)],
                                  capture_output=True, text=True, timeout=15).stdout
        except (OSError, subprocess.SubprocessError):
            return ""

    def find_denials(self, granted, user):
        """every granted-traversal path whose APPLIED ACL denies the agent user"""
        found = []
        for path in sorted(granted):
            if not Path(path).exists():
                continue  # a planned directory this host does not have: nothing applied to read
            for line in self._acl_of(path).splitlines():
                if (line.strip().startswith("user:")
                        and line.strip().endswith(":---")
                        and line.strip().split(":")[1] == user):
                    found.append((str(path), line.strip()))
        return found

    def find_one_denial_on(self, path, user):
        for line in self._acl_of(path).splitlines():
            if (line.strip().startswith("user:")
                    and line.strip().endswith(":---")
                    and line.strip().split(":")[1] == user):
                return line.strip()
        return None

    def effective_bits(self, path, user) -> str:
        """What the agent user can ACTUALLY do at `path`: POSIX's own rule, entry AND mask.

        A named ACL entry is a request; the `mask` line is what the kernel enforces, and the
        effective permission is `entry & mask`. `getfacl` prints that arithmetic itself
        (`#effective:---`), so this reads the printed verdict rather than re-deriving it -- a
        hand-rolled computation is the shape that produced the 2026-10-26 hand-rolled ELF
        parser's silent miss. Measured live 2026-11-01: the harness's own data directory
        carried `user:<agent>:--x  #effective:---` -- an entry that exists and grants nothing.
        """
        effective = []
        for line in self._acl_of(path).splitlines():
            s = line.strip()
            if not s.startswith(f"user:{user}:"):
                continue
            if "#effective:" in s:
                effective.append(s.split("#effective:", 1)[1].strip())
            else:
                effective.append(s.split(":", 2)[2])
        return "".join(effective)

    def test_a_grant_the_mask_erased_is_reported_not_assumed(self):
        """Measured live 2026-11-01. The harness's own long-running server hardens its data
        directory with `chmod 700` (its own `perm_harden` routine, measured in its binary's
        strings: "New credential files use mode 0600 within a 0700 Jcode data directory"),
        and POSIX applies a `chmod` to the ACL **mask** -- so every traversal grant the
        boundary wrote is erased, the entry surviving with `#effective:---`. The probe (running
        as the agent user) then reports the harness binary unreadable, `doctor` reports
        `isolation.reach`, and the derivation is CORRECT: applying the plan again would grant
        the very `x` the chmod removed.

        This is the applied-vs-derived drift class the 2026-10-30 row records, one level
        below where that guard looks: it plants and reads a **denial**, and has no concept of
        a **mask**, so a grant that survived as an inert entry is invisible to it. Both reads
        are needed -- an entry reading `---` and an entry reading `x` with mask `---` are the
        same exposure, and only the second looks healthy to a denial check.

        The guard plants the live state on a directory it owns, asserts the effective bits
        are empty, then repairs it and asserts the repair is visible -- which is what
        `isolation apply --force` does (measured: it re-issues `setfacl -m u:<agent>:x`)."""
        import subprocess
        import shutil
        me = getpass.getuser()
        self.home.config_file.write_text(self.pipeline + f'\n[isolation]\nagent_user = "{me}"\n')
        self.k.close()
        self.k = Kernel(self.home)
        probe = self.k.home.root / "mask-probe"
        if probe.exists():
            shutil.rmtree(probe, ignore_errors=True)
        probe.mkdir(parents=True)
        self.addCleanup(lambda: shutil.rmtree(probe, ignore_errors=True))
        # the grant the boundary writes, exactly as the plan does
        subprocess.run(["setfacl", "-m", f"u:{me}:x", str(probe)],
                       capture_output=True, text=True, timeout=20)
        self.assertEqual(self.effective_bits(probe, me), "--x",
                         "the planted grant must be effective, or this guard measures nothing")
        # the harness's own `chmod 700`: the entry survives, the mask erases it
        os.chmod(probe, 0o700)
        erased = self.effective_bits(probe, me)
        # `endswith("x")` was measured insufficient 2026-11-04: a mask-erased entry reads
        # `user:<agent>:--x <TAB>#effective:---`, and the TRAILING `#effective:---` also fails to
        # end with "x" -- so an `effective_bits` rewritten to return the raw entry (ignoring the
        # mask, which is the exact confusion this guard exists for) passes this assertion. The
        # assertion must therefore compare the bits POSIX computed, not inspect the string.
        self.assertEqual(erased, "---",
                         "after the chmod the effective bits must be EMPTY -- this is the live "
                         "state, and if they are not, this guard measures a healthy tree instead "
                         "of the defect (the null test: it would pass with the repair deleted)")
        self.assertNotIn("effective", erased,
                         "the value must be the effective bits themselves, not a getfacl line "
                         "carrying them")
        # The SAME state, read by the older denial guard: `find_one_denial_on` matches a
        # line ending in `:---`, and the mask-erased entry ends in `#effective:---`, so it
        # reports a DENIAL on a path the plan granted. That is a false positive in the blind
        # spot, not a correctness -- and it is why this read exists beside it rather than
        # inside it: the two answer different questions ("is it denied?" and "is it
        # EFFECTIVE?"), and only one of them can see the mask.
        self.assertIsNotNone(self.find_one_denial_on(probe, me),
                             "the denial read must see this state (it matches the effective "
                             "suffix), which is the false positive this row records")
        # the repair, and the proof it landed: `apply --force` re-issues the plan's own grant
        subprocess.run(["setfacl", "-m", f"u:{me}:x", str(probe)],
                       capture_output=True, text=True, timeout=20)
        self.assertEqual(self.effective_bits(probe, me), "--x",
                         "re-applying the grant must restore it -- otherwise the operator's "
                         "documented step (`isolation apply --force`) cannot close this")

    def test_a_symlinked_harness_target_is_traversable(self):
        """Measured live 2026-10-26: `which jcode` is ~/.local/bin/jcode, a symlink into
        ~/.jcode/builds/current/jcode. The plan resolved the chain before granting, so the
        REAL directory on the pre-resolved way was in no chain and no target set — and the
        deny sweep fenced it by name (`setfacl -m u:agent:--- …/lib`, reproduced on this
        guard's own fixture): the kernel cannot path-walk through it, and the agent gets
        EACCES on a binary whose final target is fully granted. The plan must grant `x` on
        every dir the chain traverses, and the sweep must not deny it. Asserted against the
        plan's own ACL list — `reach()["reads"]` cannot express this (it resolves), and this
        guard's first draft asserted reads and passed with the fix deleted (a null test)."""
        import tempfile
        from holon.execution import isolation as iso
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            (tdp / "real" / "v1").mkdir(parents=True)
            tool = tdp / "real" / "v1" / "tool"
            tool.write_text("#!/bin/sh\nexit 0\n")
            tool.chmod(0o755)
            (tdp / "bin").mkdir()
            (tdp / "lib").mkdir()
            (tdp / "lib" / "cur").symlink_to(tdp / "real" / "v1")
            (tdp / "bin" / "tool").symlink_to(tdp / "lib" / "cur" / "tool")
            self.home.drivers_dir.mkdir(parents=True, exist_ok=True)
            (self.home.drivers_dir / "walk.toml").write_text(
                'name = "walk"\ncommand = "tool"\ntimeout_s = 60\n')
            self.home.config_file.write_text(self.pipeline + '\n[isolation]\nagent_user = "agent"\n')
            self.k.close()
            self.k = Kernel(self.home)
            os.environ["PATH"] = str(tdp / "bin") + os.pathsep + os.environ.get("PATH", "")
            try:
                plan = iso.setup_plan(self.k)
            finally:
                os.environ["PATH"] = os.environ["PATH"].replace(str(tdp / "bin") + os.pathsep, "", 1)
            acl_text = [" ".join(c) for c in plan["acl"]]
            lib = str(tdp / "lib")
            # a `-d` (default) ACL speaks to FUTURE children of a dir, not to the dir
            # itself: only a bare `-m u:<agent>:---` on the exact path fences the traversal
            # dir by name (a substring match also catches `lib/cur/tool`, a different entry)
            denied = [c for c in acl_text if c.split()[-1] == lib and ":---" in c and " -d " not in c]
            self.assertEqual(denied, [],
                             f"the deny sweep fenced {lib}, a dir the symlink chain walks through: {denied}")
            granted_x = [c for c in acl_text if lib in c and f"u:agent:x" in c and "-R" not in c]
            self.assertTrue(granted_x,
                            f"no traversal grant on {lib}: the kernel cannot path-walk the chain "
                            "to a fully granted target")

    def test_no_acl_command_exceeds_the_execve_argument_limit(self):
        """A plan the kernel prints as "run these 30 setfacl commands" must be runnable.

        Measured 2026-10-24 on a cold instance under the Tier A sequence: the plan's first
        command spread every sibling under the home directory into ONE argv -- 35,144 arguments,
        2,186,867 bytes, against a 2,097,152-byte `MAX_ARG_STRLEN` on this host. `apply()` runs
        `subprocess.run(cmd)` with no timeout and no shell, so the oversized entry raises an
        uncaught `OSError: [Errno 7] Argument list too long` and `holon isolation apply` dies on
        the very step the plan instructed the Chair to take. `share_run_dir` spreads `*files`
        the same way, which is the live path (it runs on every dispatch).

        The number is the host's own limit, read rather than assumed, so this guard is about the
        class of defect rather than one host's threshold."""
        # the host's real limit: one argument may not exceed it, and the whole argv may not
        # either. Read from the kernel rather than pinned to a guess.
        per_arg = os.sysconf("SC_ARG_MAX")
        self.home.config_file.write_text(self.pipeline + '\n[isolation]\nagent_user = "agent"\n')
        self.k.close()
        self.k = Kernel(self.home)
        plan = isolation.setup_plan(self.k)
        self.assertTrue(plan["acl"], "the plan carries commands")
        for cmd in plan["acl"]:
            size = sum(len(a) for a in cmd) + len(cmd)
            self.assertLess(size, per_arg,
                            f"argv of {size} bytes exceeds SC_ARG_MAX ({per_arg}): {cmd[:3]} with "
                            f"{len(cmd)} arguments")
            self.assertLess(len(max(cmd, key=len)), 131072,
                            f"one argument is {len(max(cmd, key=len))} bytes (MAX_ARG_STRLEN is 131072)")

    def test_share_run_dir_grants_every_file_it_listed(self):
        """The same defect, on the path that actually runs: `share_run_dir` puts every entry in
        the run directory into one `setfacl` argv, so a run directory carrying enough files
        raises an uncaught `OSError` and the dispatch dies after the stage was already
        claimed. Measured on the live instance: the busiest run directory holds 11 entries,
        so this is latent today and live the day a body writes a lot."""
        d = self.tmp / "run_wide"
        d.mkdir()
        # long paths, so the chunking boundary is exercised by length rather than by count
        long_name = "n" * 200
        for i in range(600):
            (d / f"{long_name}_{i}.md").write_text("x")
        (d / "result.json").write_text("{}")
        isolation.share_run_dir(d, current_user())   # must not raise

    def test_share_run_dir_grants_both_reads_and_denies_the_result(self):
        """The chunking must not change what the ACL says: every file that is not the result
        is granted read, and the result is left to the kernel. A batch boundary is a place
        where a file can quietly fall out of a group, so this asserts the grants cover all
        of them and nothing else."""
        d = self.tmp / "run_wide2"
        d.mkdir()
        for i in range(700):
            (d / f"file_{i:05d}.md").write_text("x")
        (d / "result.json").write_text("{}")
        calls = []
        real = subprocess.run

        def spy(cmd, **kw):
            calls.append(cmd)
            return real(cmd, **kw)
        subprocess.run = spy
        try:
            isolation.share_run_dir(d, current_user())
        finally:
            subprocess.run = real
        granted = {p for c in calls for p in c if p.startswith(str(d))}
        expected = {str(d / f"file_{i:05d}.md") for i in range(700)}
        self.assertEqual(expected - granted, set(), "every file that is not the result is granted")
        self.assertNotIn(str(d / "result.json"), granted,
                         "the result stays the agent's own file, not a granted read")

    def test_a_driver_whose_binary_is_not_executable_still_keeps_its_tree(self):
        """A body that cannot start is a body that cannot start; the boundary must not make it worse.

        Measured live 2026-11-13: the jcode driver's tree kept losing the agent's traversal.
        The driver is a `~/.local/bin` symlink into a version store's `current` directory, and
        `shutil.which()` answers only whether the file is executable RIGHT NOW. When a driver's
        installer swapped that symlink, the whole tree dropped out of the reach -- and the deny
        sweep, which fences every sibling the reach does not name, FENCED the install. The
        doctor reported two `isolation.reach` errors with no cause named anywhere, more than
        once.

        The fix: an absolute path that does not resolve to an executable file is still a tree
        the body will walk, so its chain is named for traversal whether or not the file is
        executable at this instant. A grant of `x` on a directory is not access; the sweep's
        fence is what costs the department its body.
        """
        import os as _os
        import shutil as _shutil
        launcher = Path(self.home.root) / "fakebin" / "agent"
        store = Path(self.home.root) / ".store" / "versions" / "1.0"
        store.mkdir(parents=True, exist_ok=True)
        (store / "agent").write_text("#!/bin/sh\n")
        (store / "agent").chmod(0o755)
        current = Path(self.home.root) / ".store" / "current"
        if current.exists() or current.is_symlink():
            current.unlink()
        _os.symlink(str(store / "agent"), str(current))
        launcher.parent.mkdir(parents=True, exist_ok=True)
        _os.symlink(str(current), str(launcher))
        # the launcher is NOT executable right now: `which()` will not find it
        launcher.chmod(0o644)
        self.assertIsNone(_shutil.which(str(launcher)),
                          "the precondition: the binary does not resolve as executable")
        # and the instance declares a driver that runs it
        self.home.drivers_dir.mkdir(parents=True, exist_ok=True)
        (self.home.drivers_dir / "store-driver.toml").write_text(
            f'name = "store-driver"\ncommand = "{launcher} run"\ntimeout_s = 60\n')
        k2 = Kernel(self.home)
        try:
            chains = {str(p) for p in isolation.setup_plan(k2)["chains"]}
            self.assertIn(str(store), chains,
                          "the version directory the chain walks through stays named")
            self.assertIn(str(store.parent), chains,
                          "and so does its parent: the fence works on siblings, and the tree's "
                          "root is a sibling of everything else in the home")
            # (on the live instance the home sits UNDER the kernel user's home, so the whole
            # chain up to it is named too -- measured there: ~/.jcode and ~/.jcode/builds
            # are both in the plan's chains)
        finally:
            k2.close()

    def test_skill_names_cannot_climb_out_of_the_library(self):
        from holon.capabilities.skills import SkillError
        with self.assertRaises(SkillError):
            self.k.skills.resolve("../../../.config", "x.md")

    def test_the_setup_script_lands_where_a_reboot_cannot_take_it(self):
        """The Chair's live run on 2026-10-25: `sh: /tmp/holon-isolation.sh: No such file or
        directory`. The activation sequence BYLAWS §11 prints named a file in `/tmp`, and `/tmp` on
        the live host is tmpfs (gone per boot) *and* cleared by tmpfiles.d at 10 days — the one file
        the sequence depends on was the one file guaranteed to disappear. The plan is a deterministic
        function of instance state, so the script is a cache, not a deliverable: it belongs under
        `$HOLON_HOME` (which `holon backup` covers), where a later step can find it on any day of
        any uptime.

        This guards three things: the plan carries a default durable path; that path is inside the
        instance, not a volatile dir; and it is derivable from the instance alone, so regenerating
        it is one command from any state."""
        from holon.execution import isolation
        plan = isolation.setup_plan(self.k)
        default = Path(plan["setup_script"])
        self.assertTrue(default.is_absolute(), "the default is a path, not a filename a caller must place")
        # **DURABILITY IS ABOUT THE INSTANCE, NOT ABOUT `/tmp`.** This asserted
        # `not default.is_relative_to("/tmp")`, which can never hold in a test run: `KernelCase`
        # builds its home with `tempfile.mkdtemp()`, so the instance root IS under `/tmp` and every
        # correct answer -- the durable one included -- is "relative to /tmp". The suite failed on
        # the assertion rather than on the defect it exists to catch. What the 2026-10-25 incident
        # actually requires is that the script lands inside the instance tree, where `holon backup`
        # carries it and a later step finds it on any day of any uptime -- so assert THAT, against
        # the root the kernel resolved, and the volatile-directory property becomes a fact about the
        # tree rather than a coincidence of where the harness puts its temp files.
        self.assertTrue(default.is_relative_to(self.home.root),
                        f"the default lives inside the instance, where holon backup carries it "
                        f"({default} is not under {self.home.root})")
        self.assertEqual(default.parent, self.home.root / "isolation",
                         "and it sits in the instance's own isolation/ directory")

    def test_the_printed_sequence_names_the_durable_path_it_writes(self):
        """The printed step 1 and the file the command writes must be the same file. With no
        `--write`, the plan still names the durable path and says how to regenerate it, because the
        sequence a doc prints must be re-runnable from any state — an operator who lost the file is
        one command away, not one archaeology dig (measured: nothing re-created it; the docs treated
        a pure function's output as a deliverable)."""
        from holon.execution import isolation
        plan = isolation.setup_plan(self.k)
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured):
            with contextlib.suppress(SystemExit):
                from holon import cli
                cli.main(["--home", str(self.home.root), "isolation", "plan"])
        printed = captured.getvalue()
        self.assertIn(plan["setup_script"], printed,
                      "the printed step 1 names the path this plan writes by default")
        self.assertIn("holon isolation plan", printed,
                      "the sequence tells the operator how to regenerate the script")

    def test_a_written_setup_script_survives_in_the_instance(self):
        """The write lands where the sequence says it does, with parents created, so a fresh
        machine's first `holon isolation plan` produces the file the next steps consume."""
        from holon.execution import isolation
        plan = isolation.setup_plan(self.k)
        target = Path(plan["setup_script"])
        self.assertFalse(target.exists(), "the precondition: nothing has written it yet")
        with contextlib.redirect_stdout(io.StringIO()):
            with contextlib.suppress(SystemExit):
                from holon import cli
                cli.main(["--home", str(self.home.root), "isolation", "plan"])
        self.assertTrue(target.exists(),
                        f"running the plan writes the script at its durable default {target}")
        self.assertIn("useradd --system", target.read_text(),
                      "the file written is the root script, not the plan's other fields")

    def test_the_proposed_agent_user_fits_the_32_char_name_cap(self):
        """A real run found this: `useradd` ACCEPTS a name over 32 chars, creates the
        user+group anyway, and the stock `shadow.service` grpck then fails on every boot
        (`invalid group name 'holon-agent-<26-char ULID>'`, 38 chars, measured 2026-12-07).
        The proposal is `holon-agent-<the id's random tail>`: the ULID's first ten characters
        are its timestamp, so the tail is the part that keeps instances unambiguous — and the
        name must stay under the cap for EVERY id shape, not only a well-formed ULID."""
        from holon.execution import isolation
        for iid in ("01m4sf0wr27mgs9e1327aqxp1z", "x" * 64, "", "a-b_c.d"):
            name = isolation.proposed_agent_user(iid)
            self.assertLessEqual(len(name), 32,
                                 f"{name!r} is {len(name)} chars; useradd accepts it and "
                                 "grpck fails every boot")
            self.assertRegex(name, r"^[a-z][a-z0-9-]*$",
                             f"{name!r} is not a valid login/group name")
        # uniqueness is the tail's job: two ids differing only in the timestamp's reach
        # still propose different names, and the prefix is what every record calls it
        self.assertNotEqual(isolation.proposed_agent_user("01aaaaaaaaaaaaaaaaaaaaaaaaa"),
                            isolation.proposed_agent_user("01bbbbbbbbbbbbbbbbbbbbbbbbb"))
        self.assertTrue(isolation.proposed_agent_user("01m4sf0wr27mgs9e1327aqxp1z")
                        .startswith("holon-agent-"))


class PreparedUnderIsolation(Isolated):
    """H-07/H-08 (integration audit): the enforcing harness must be able to read policy.json, and
    a supervisor takes the body only with the isolation it must run it under — or it is refused."""

    def test_policy_json_is_readable_by_the_enforcing_harness(self):
        w = self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        mode = (c.brief_dir / "policy.json").stat().st_mode & 0o777
        self.assertEqual(mode, 0o640, "policy.json: the harness that must enforce it can read it")

    def test_the_prepared_handoff_carries_isolation_and_the_cli_gates_it(self):
        self.add(dept="eng")
        out = self.k.prepare_dispatch(self.hod, "plan")
        self.assertEqual(out["isolation"]["agent_user"], getpass.getuser())
        self.assertEqual(out["isolation"]["runner"], self.runner)
        self.k.submit(out["run"], self.plan_env())   # free the concurrency slot
        self.add("second", dept="eng")
        args = types.SimpleNamespace(as_=self.hod, stage="plan", task=None, prepare=True,
                                     runs_as_agent_user=False, json=True, schedule=None)
        with self.assertRaises(PermissionError):
            holon_cli.cmd_dispatch(args, self.k)
        args.runs_as_agent_user = True
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            holon_cli.cmd_dispatch(args, self.k)
        self.assertIn("isolation", buf.getvalue(), "the supervisor sees what it must run the body as")


class AReachThatSpawnsOncePerRootIsNotPerScope(unittest.TestCase):
    """The reach asks git one question per root. It was asking it once per SCOPE TIMES root.

    MEASURED 2026-11-26: a `holon doctor` run made **126** `git rev-parse --git-dir` spawns -- 42
    root-iterations over **24 unique roots** -- and the spawns cost about 4 of the doctor's 4.9
    seconds. The loop walked `(s.get("roots") or []) + (s.get("read_roots") or [])` for every scope,
    so the same directory was asked about once per scope that named it, and the same answer was
    computed again and again. A subprocess per duplicate is the costliest possible way to ask a
    question whose answer is a property of the directory.

    The fix is to collect the roots FIRST and ask about each once. This guard counts the spawns.
    """

    def _instance(self):
        from tests.test_lifecycle_behaviour import _instance
        # `_instance` repoints HOLON_CHAIR_KEY_FILE at a throwaway mkdtemp and
        # never restores it — leaked into the next test file, it fails
        # KeyHygiene's "the process floor holds" assertion. Restore on cleanup.
        prior = os.environ.get("HOLON_CHAIR_KEY_FILE")
        self.addCleanup(lambda: os.environ.__setitem__("HOLON_CHAIR_KEY_FILE", prior)
                        if prior is not None
                        else os.environ.pop("HOLON_CHAIR_KEY_FILE", None))
        return _instance()

    def test_a_root_named_by_two_scopes_is_asked_about_once(self):
        import subprocess as sp
        from holon.execution import isolation
        k = self._instance()
        calls = []
        real = sp.run

        def counting(argv, **kw):
            calls.append(argv)
            return real(argv, **kw)

        # two scopes naming the SAME root, plus one root only the second names
        root = str(k.home.root)
        other = str(k.home.root / "other")
        (k.home.root / "other").mkdir(parents=True, exist_ok=True)
        k.config["isolation"] = dict(k.config.get("isolation") or {})
        k.config["isolation"]["grants"] = []
        k.config["isolation"]["reads"] = []
        scopes = [{"roots": [root], "read_roots": [other]},
                  {"roots": [root], "read_roots": []}]
        k.scopes = lambda: scopes

        sp.run = counting
        try:
            isolation.reach(k)
        finally:
            sp.run = real
        rev = [c for c in calls if c and c[0] == "git" and "rev-parse" in c]
        self.assertLessEqual(len(rev), 2,
                             f"two unique roots must cost at most two spawns, not one per scope: "
                             f"{len(rev)} `git rev-parse` calls for {len(rev)} iterations")


class CodeFingerprintContent(unittest.TestCase):
    """The fingerprint hashes file CONTENT, not mtime+size: a byte-identical
    rewrite must not report the broker stale. Measured live on the cutover: the
    extstore lint pack rewrites `capabilities/context.py` and restores it on every
    full-suite run, so `broker_stale` re-fired each time the suite ran — a
    detector answering a question about bytes with an answer about timestamps."""

    def test_a_same_content_rewrite_keeps_the_digest_and_an_edit_breaks_it(self):
        pkg = Path(tempfile.mkdtemp(prefix="holon-fp-")) / "holon"
        (pkg / "sub").mkdir(parents=True)
        (pkg / "a.py").write_text("x = 1\n")
        (pkg / "sub" / "b.py").write_text("y = 2\n")
        d1 = isolation._scan_code_fingerprint(pkg)
        self.assertEqual(d1["files"], 2)
        for f in pkg.rglob("*.py"):
            st = f.stat()
            os.utime(f, (st.st_atime, st.st_mtime + 60))
        self.assertEqual(isolation._scan_code_fingerprint(pkg)["digest"], d1["digest"],
                         "an mtime-only change is not a code change")
        (pkg / "a.py").write_text("x = 2\n")
        self.assertNotEqual(isolation._scan_code_fingerprint(pkg)["digest"], d1["digest"],
                            "a content change must move the digest")


class CompliantAclSkip(unittest.TestCase):
    """Hardening wave A §3.3: `isolation apply` re-runs `setfacl -R` over trees that are
    already granted — every pass mask-resets ACLs on live session dirs mid-dispatch.
    A recursive grant the tree already satisfies is skipped instead; the skip reads the
    same raw xattrs `_acl_entry` verifies with, so 'compliant' means what the verifier
    would measure afterwards."""

    def setUp(self):
        self.user = getpass.getuser()
        self.root = Path(tempfile.mkdtemp(prefix="holon-acl-"))
        (self.root / "sub").mkdir()
        (self.root / "sub" / "f.txt").write_text("x")
        (self.root / "top.txt").write_text("y")

    def _grant_all(self):
        for args in (["setfacl", "-R", "-m", f"u:{self.user}:rwX", str(self.root)],
                     ["setfacl", "-R", "-d", "-m", f"u:{self.user}:rwX", str(self.root)]):
            subprocess.run(args, check=True, capture_output=True)

    def test_a_fully_granted_tree_is_skipped(self):
        self._grant_all()
        cmd = ["setfacl", "-R", "-m", f"u:{self.user}:rwX", str(self.root)]
        self.assertTrue(isolation._skip_compliant_acl(cmd))
        dcmd = ["setfacl", "-R", "-d", "-m", f"u:{self.user}:rwX", str(self.root)]
        self.assertTrue(isolation._skip_compliant_acl(dcmd))

    def test_an_ungranted_tree_is_not_skipped(self):
        cmd = ["setfacl", "-R", "-m", f"u:{self.user}:rwX", str(self.root)]
        self.assertFalse(isolation._skip_compliant_acl(cmd))

    def test_a_partially_granted_tree_is_not_skipped(self):
        """One ungranted entry means the recursive command still has work to do —
        skipping on 'mostly compliant' is how a boundary silently stays open."""
        self._grant_all()
        # revoke the grant on one file: setfacl -b removes the ACL entirely
        subprocess.run(["setfacl", "-b", str(self.root / "sub" / "f.txt")],
                       check=True, capture_output=True)
        cmd = ["setfacl", "-R", "-m", f"u:{self.user}:rwX", str(self.root)]
        self.assertFalse(isolation._skip_compliant_acl(cmd))

    def test_apply_skips_the_compliant_command_and_records_it(self):
        self._grant_all()
        cmd = ["setfacl", "-R", "-m", f"u:{self.user}:rwX", str(self.root)]
        plan = {"acl": [cmd], "agent_repairs": []}
        failed = isolation.apply(plan)
        self.assertEqual(failed, [])
        self.assertEqual(plan.get("skipped_compliant"), 1,
                         "a skipped grant is reported, not silent")

    def test_a_non_recursive_or_multi_entry_command_is_never_skipped(self):
        """Partial parsing is how a skip becomes a hole: only the one shape the walker
        fully understands (`setfacl -R [-d] -m u:AGENT:MODE path`) is eligible."""
        cmd = ["setfacl", "-m", f"u:{self.user}:rwX", str(self.root)]
        self.assertFalse(isolation._skip_compliant_acl(cmd))
        cmd2 = ["setfacl", "-R", "-m", f"u:{self.user}:rwX,m::rwx", str(self.root)]
        self.assertFalse(isolation._skip_compliant_acl(cmd2))


class IsolatedRunHome(KernelCase):
    """An isolated body's HOME is the AGENT user's, not the operator's.

    Measured live 2026-12-22 on the Chair's instance: `kernel_env` hands every run
    `os.environ["HOME"]` — the operator's — and the isolated branch of `drivers.run`
    (and the pool's `prepare_dispatch`) passed it through unchanged. A harness whose
    startup probes the service manager looks under `~/.config/systemd/user/`; as the
    agent user that lstat takes EACCES on the operator's private config tree, which is
    not `FileNotFoundError`, so the probe raised `service_manager_unavailable` and the
    body died in ~3 s whenever no gateway was already alive to attach to. The same
    leak hands the agent the operator's dotfile reach — the credential boundary
    isolation exists to hold. Harness state already lives under each driver's own
    `*_HOME` ([env]), so nothing legitimate needs the operator's home here.
    """

    def _brief(self, run="run_home"):
        run_dir = self.home.root / "execution" / "runtime" / "runs" / run
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "BRIEF.md").write_text("do the work\n")
        (run_dir / "context.md").write_text("context\n")
        return {"run_id": run, "task_id": "t1", "stage": "execute",
                "brief_md": str(run_dir / "BRIEF.md"),
                "context_md": str(run_dir / "context.md"),
                "result_path": str(run_dir / "result.json"),
                "workdir": "/tmp", "holon": "holon"}

    def _driver(self, env=None):
        from holon.execution.drivers import Driver
        return Driver(name="fixture", command="true", stages=("execute",), env=env or {})

    def _capture_env(self, driver, isolation):
        from unittest import mock
        from holon.execution import agent_io, drivers
        captured = {}
        def fake_run(address, cmd, cwd, env, timeout_s, alive=None, alive_every_s=15.0):
            captured["env"] = env
            return 0, "{}", ""
        with mock.patch.object(agent_io, "run", fake_run):
            drivers.run(self.home, driver, self._brief(), isolation=isolation)
        return captured["env"]

    def test_the_isolated_bodys_home_is_the_agent_users(self):
        import pwd
        env = self._capture_env(self._driver(),
                                {"runner": "@r", "broker": "@b", "agent_user": "root"})
        self.assertEqual(env["HOME"], pwd.getpwnam("root").pw_dir)
        self.assertNotEqual(env["HOME"], os.environ.get("HOME"),
                            "the operator's home must not reach an isolated body")

    def test_a_driver_env_home_still_wins(self):
        env = self._capture_env(self._driver(env={"HOME": "/custom-home"}),
                                {"runner": "@r", "broker": "@b", "agent_user": "root"})
        self.assertEqual(env["HOME"], "/custom-home",
                         "a driver's own [env] is the explicit override and applies last")

    def test_no_agent_user_means_no_home_override(self):
        env = self._capture_env(self._driver(), {"runner": "@r", "broker": "@b"})
        self.assertEqual(env["HOME"], os.environ.get("HOME") or str(Path.home()))

    def test_the_prepared_pool_body_carries_the_same_home(self):
        import pwd
        (self.home.config_file).write_text(
            self.pipeline + "\n" + self.config +
            '\n[isolation]\nagent_user = "root"\nrunner = "@r"\nbroker = "@b"\n')
        self.k.close()
        self.k = Kernel(self.home)
        self.add("pool-home", dept="eng")
        out = self.k.prepare_dispatch(self.hod, "plan")
        self.assertIsNotNone(out)
        self.assertEqual(out["env"]["HOME"], pwd.getpwnam("root").pw_dir)
