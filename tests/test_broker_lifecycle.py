"""The broker's process lifecycle at the socket boundary (W1 C-01).

Measured live 2026-12-20/21: `holon.service` was SIGKILLed repeatedly; the broker
child survived as an ORPHAN reparented to `systemd --user`, still holding the
abstract socket `@holon-broker-…`. Every respawn of `holon broker` exited 1 on
`EADDRINUSE` — a crash-loop that left the organization with no door for agents,
while `var/sockets/` stayed empty and the supervisor's flock looked free. An
abstract socket has no filesystem trace, so the only fixes are: find the holder
through `/proc`, reap it when it is an orphan, and yield when a live parent owns
it.

These tests run the REAL `python3 -m holon broker` subprocess against a real
abstract socket — the same boundary `tests/test_broker_process.py` established —
plus `claim_broker_socket` directly for the squatter cases a second broker
cannot produce (an orphan cannot be fabricated deterministically, so the parent
check is patched there and everything else — /proc scan, SIGTERM, re-bind, serve
— is real).
"""

import contextlib
import io
import os
import secrets
import signal
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

from tests.helpers import KernelCase

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SQUATTER = (
    "import socket, sys, time\n"
    "s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)\n"
    "s.bind('\\0' + sys.argv[1])\n"
    "s.listen(1)\n"
    "time.sleep(120)\n"
)


class BrokerLifecycle(KernelCase):
    def setUp(self):
        super().setUp()
        import getpass

        self.addr = f"@holon-bl-{secrets.token_hex(4)}"
        cfg = self.home.config_file
        cfg.write_text(cfg.read_text() + f'\n[isolation]\nagent_user = "{getpass.getuser()}"\n'
                                          f'broker = "{self.addr}"\n')
        from holon.execution.service import Kernel

        self.k.close()
        self.k = Kernel(self.home)

    def _broker_argv(self):
        return [sys.executable, "-m", "holon", "--home", str(self.home.root), "broker"]

    def _broker_env(self):
        return {**os.environ, "PYTHONPATH": REPO, "HOLON_HOME": str(self.home.root)}

    def _start(self) -> subprocess.Popen:
        from holon.execution import isolation

        proc = subprocess.Popen(self._broker_argv(), cwd=REPO, env=self._broker_env(),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self._kill, proc)
        deadline = time.time() + 20
        while time.time() < deadline:
            if proc.poll() is not None:
                out, err = proc.communicate()
                self.fail(f"the broker exited at once: {out} {err}")
            try:
                s = isolation.connect(self.addr, timeout=0.2)
                s.close()
                return proc
            except (OSError, isolation.IsolationError):
                time.sleep(0.1)
        self.fail("the broker never bound its socket")

    @staticmethod
    def _kill(proc):
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)

    def _squatter(self) -> subprocess.Popen:
        """A process that binds the address and serves NOTHING — the ghost shape."""
        proc = subprocess.Popen([sys.executable, "-c", SQUATTER, self.addr[1:]],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(self._kill, proc)
        deadline = time.time() + 10
        while time.time() < deadline:
            from holon.execution import isolation
            try:
                isolation.connect(self.addr, timeout=0.2).close()
                return proc
            except (OSError, isolation.IsolationError):
                time.sleep(0.05)
        self.fail("the squatter never bound")

    # ── the lifecycle itself ────────────────────────────────────────────
    def test_clean_start_handshake_and_shutdown(self):
        """Start -> version handshake -> SIGTERM -> socket actually released."""
        from holon.execution import isolation

        proc = self._start()
        info = isolation.broker_code_version(self.addr, timeout=5)
        self.assertEqual(info.get("pid"), proc.pid, "the handshake must name the serving pid")
        self.assertEqual((info.get("code") or {}).get("digest"),
                         isolation.code_fingerprint().get("digest"),
                         "the running broker must answer with THIS tree's fingerprint — "
                         "the value doctor's broker_stale compares against")
        proc.send_signal(signal.SIGTERM)
        self.assertEqual(proc.wait(timeout=5), 0, "SIGTERM is a clean stop")
        deadline = time.time() + 5
        while time.time() < deadline:
            try:
                isolation.connect(self.addr, timeout=0.2).close()
            except (OSError, isolation.IsolationError):
                return
            time.sleep(0.1)
        self.fail("the socket was still bound after a clean shutdown")

    def test_a_second_broker_yields_to_a_live_parents_broker(self):
        """A holder with a LIVE parent is somebody's supervised child: the second
        broker must refuse, not fight — two supervisors never share one socket."""
        self._start()
        second = subprocess.run(self._broker_argv(), cwd=REPO, env=self._broker_env(),
                                capture_output=True, text=True, timeout=30)
        self.assertNotEqual(second.returncode, 0)
        self.assertIn("already served", second.stdout + second.stderr,
                      "the refusal must say WHY, not die on a bare EADDRINUSE")

    # ── the squatter cases ──────────────────────────────────────────────
    def test_socket_owner_pid_finds_the_squatter(self):
        """The /proc/net/unix -> /proc/*/fd crossing names the holder's pid."""
        from holon.execution import isolation

        squatter = self._squatter()
        self.assertEqual(isolation._socket_owner_pid(self.addr), squatter.pid)

    def test_orphaned_squatter_is_reaped_and_the_socket_claimed(self):
        """The 2026-12-20 shape: a holder nobody supervises. `claim_broker_socket`
        must SIGTERM it, bind, and serve — with only the /proc parent check
        patched (a real orphan cannot be fabricated deterministically)."""
        from holon.execution import isolation

        squatter = self._squatter()
        self.assertIsNotNone(isolation._socket_owner_pid(self.addr))
        stop = threading.Event()
        with mock.patch.object(isolation, "_holder_is_orphaned", return_value=True):
            srv = isolation.claim_broker_socket(self.addr, probe_timeout=1, reap_timeout=5)
        self.addCleanup(srv.close)
        squatter.wait(timeout=10)
        self.assertIsNotNone(squatter.poll(), "the squatter survived the reap")
        threading.Thread(target=isolation.serve_broker,
                         args=(str(self.home.root), self.addr, {os.getuid()}, stop, srv),
                         daemon=True).start()
        self.addCleanup(stop.set)
        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                info = isolation.broker_code_version(self.addr, timeout=2)
                break
            except isolation.IsolationError:
                time.sleep(0.1)
        else:
            self.fail("the claimed socket never served a version handshake")
        self.assertTrue(info.get("stages"), "the reclaimed broker must answer fully")

    def test_live_parented_squatter_is_not_killed(self):
        """The yield rule's other half: a squatter with a live parent is left
        alone and the claim refuses — reaping it would start a socket fight."""
        from holon.execution import isolation

        self._squatter()
        with self.assertRaises(isolation.IsolationError) as ctx:
            isolation.claim_broker_socket(self.addr, probe_timeout=1, reap_timeout=1)
        self.assertIn("live parent", str(ctx.exception))
        # and the squatter is still there, still holding the socket
        self.assertIsNotNone(isolation._socket_owner_pid(self.addr))


if __name__ == "__main__":
    unittest.main()
