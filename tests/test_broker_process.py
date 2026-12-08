"""The broker as its own process, not a thread (R1; plan §14).

THE GAP. `tests/test_isolation.py` starts a real broker with `serve_broker` in a **thread** and drives
it through `isolation.forward` for 56 tests. That proves the broker's logic. It does not prove the
thing an agent actually meets: `holon broker` is a **process** (`adapters/systemd/holon-broker.service`,
`Restart=always`), started by `cmd_broker`, and the properties that matter at a process boundary are
the ones a thread cannot show:

  * `cmd_broker` closes the kernel's connections before it serves. A thread never had any to close,
    so a regression that leaves a write connection open in the broker would be invisible.
  * the process serves until it is killed, and `Restart=always` means a crash is a *restart*, not an
    outage -- so the unit's own liveness is part of the contract.
  * a second broker on the same address must fail rather than silently serve two.

WHAT THIS FILE DOES. It starts `python3 -m holon --home <home> broker` as a real subprocess against a
real socket, drives a real agent call through it, and then kills it. The far side is the OS's process
table, not a thread.

WHAT IT DOES NOT DO. It does not run as a second UID -- that needs root and the one-time isolation
setup (`holon isolation plan`). The allowed-uid check is therefore exercised with the caller's own
uid, which is the same code path with a different set.

Run: python3 -m unittest tests.test_broker_process
"""

import os
import subprocess
import sys
import time
import unittest

from tests.helpers import KernelCase

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TheBrokerRunsAsAProcess(KernelCase):
    def setUp(self):
        super().setUp()
        import secrets

        self.addr = f"@holon-bp-{secrets.token_hex(4)}"
        # `[isolation] agent_user` must name a real account: cmd_broker resolves it with pwd.
        import getpass

        cfg = self.home.config_file
        cfg.write_text(cfg.read_text() + f'\n[isolation]\nagent_user = "{getpass.getuser()}"\n'
                                          f'broker = "{self.addr}"\n')
        from holon.execution.service import Kernel

        self.k.close()
        self.k = Kernel(self.home)

    def _start(self) -> subprocess.Popen:
        from holon.execution import isolation

        env = {**os.environ, "PYTHONPATH": REPO, "HOLON_HOME": str(self.home.root)}
        proc = subprocess.Popen([sys.executable, "-m", "holon", "--home", str(self.home.root), "broker"],
                                cwd=REPO, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self._kill, proc)
        deadline = time.time() + 20
        while time.time() < deadline:
            if proc.poll() is not None:
                out, err = proc.communicate()
                self.fail(f"the broker exited at once: {out} {err}")
            try:
                # `isolation.connect`, not a raw socket: an abstract-namespace address is `@name`
                # to a human and `\0name` to the kernel, and Python's string form is not portable
                # across versions. Using the kernel's own connector also means the probe travels
                # the same path a real agent call does.
                s = isolation.connect(self.addr, timeout=0.2)
                s.close()
                return proc
            except (OSError, isolation.IsolationError):
                # `connect` wraps the bind-time refusal in IsolationError, which is NOT an OSError
                # subclass -- catching only OSError made the readiness probe abort on the first
                # refusal instead of retrying, which read as "the broker never bound".
                time.sleep(0.1)
        self.fail("the broker never bound its socket")

    @staticmethod
    def _kill(proc):
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)

    def test_the_broker_serves_a_real_call_from_another_process(self):
        from holon.execution import isolation

        proc = self._start()
        self.assertIsNone(proc.poll(), "the broker died while serving")

        # `forward` returns an exit code and writes the answer to stdout, the same as the CLI does.
        # The first version unpacked three values from it and failed with a TypeError -- the
        # signature is `forward(argv, address) -> int`, and a test that guesses a contract is the
        # defect the contract exists to prevent.
        import contextlib
        import io

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = isolation.forward(["status"], self.addr)
        self.assertEqual(code, 0, "the broker refused a real call")
        self.assertTrue(buf.getvalue().strip(), "the call came back empty")

    def test_a_second_broker_on_the_same_address_cannot_serve(self):
        """Two brokers on one address is two answers to one question. The second must fail to bind
        rather than serve alongside the first -- which is what makes `Restart=always` safe."""
        self._start()
        env = {**os.environ, "PYTHONPATH": REPO, "HOLON_HOME": str(self.home.root)}
        second = subprocess.run([sys.executable, "-m", "holon", "--home", str(self.home.root), "broker"],
                                cwd=REPO, env=env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(second.returncode, 0,
                            "a second broker bound the same address instead of failing")

    def test_sigterm_stops_the_broker_cleanly_and_promptly(self):
        """`holon.service` stops the broker child inside the daemon's drain budget.

        Before the handler, SIGTERM took the default disposition: the process died
        mid-`accept()` with rc=-15 and no chance to close the listening socket. The
        handler sets a stop event, the accept loop (0.5 s poll) returns, and the
        process exits 0 -- well inside the <5 s a clean child stop must take.
        """
        import signal
        proc = self._start()
        t0 = time.time()
        proc.send_signal(signal.SIGTERM)
        try:
            rc = proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            self.fail("the broker did not stop within 5s of SIGTERM")
        self.assertLess(time.time() - t0, 5.0)
        self.assertEqual(rc, 0, "a handled SIGTERM is a clean stop, not a signal death")

    def test_the_broker_closes_the_kernels_connections_before_it_serves(self):
        """The property a thread cannot show: `cmd_broker` calls `k.close()` before `serve_broker`.
        If that line goes, the broker holds a write connection for its whole life -- and law 3 says
        one writer per database, so a second writer is the defect, not a leak."""
        import inspect

        from holon import cli

        src = inspect.getsource(cli.cmd_broker)
        close_at = src.find("k.close()")
        serve_at = src.find("serve_broker")
        self.assertNotEqual(close_at, -1, "cmd_broker no longer closes the kernel")
        self.assertLess(close_at, serve_at,
                        "the kernel is closed AFTER serving starts; the broker would hold a writer")