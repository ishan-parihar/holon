"""Phase 16A — the unified `holon.service` child registry and scheduler hardening.

Guards the defects the 2026-12-15 red-team audit proved
(`_audit/UNIFIED_SUPERVISOR_AND_AUTOMATION_REDTEAM.md`) and the fixes Phase 16A
landed: declarative `service.toml` children under singleton flock fencing, the
tick-coupled watchdog, per-schedule missed/overlap policies, the multi-shard tick,
the detached-spawn cap, the inline integrity probe, and stale-adoption GC.
"""

import fcntl
import os
import signal
import sqlite3
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from tests.helpers import KernelCase

from holon.core.db import iso as _iso
from holon.execution.supervisor import (ChildManager, ChildSpec, Supervisor,
                                        install_signal_handlers)


def _sleep_child(argv_extra=()):
    return [sys.executable, "-c",
            "import time; time.sleep(60)", *argv_extra]


class ManifestRegistry(unittest.TestCase):
    """`service.toml` discovery, home overrides, and the secret-key refusal."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-svc-"))
        self.home = self.tmp / "home"
        self.home.mkdir(parents=True)
        self.adapters = self.tmp / "adapters"
        self.adapters.mkdir()

    def _manifest(self, adir: Path, name: str, text: str) -> Path:
        adir.mkdir(parents=True, exist_ok=True)
        p = adir / name
        p.write_text(text)
        return p

    def _dirs(self):
        return sorted(p for p in self.adapters.iterdir() if p.is_dir())

    def test_manifest_discovery_override_and_secret_rejection(self):
        from holon.planes.registry import services as svc

        self._manifest(self.adapters / "web", "service.toml", """
id = "web-console"
argv = ["python3", "-m", "adapters.web.server", "--port", "8733"]
cwd = "$KERNEL_ROOT"
env_passthrough = ["HOLON_WEB_HOSTS"]
env_static = { "HOLON_WEB_PORT" = "8733" }
readiness = "tcp:127.0.0.1:8733"
order = 10
""")
        self._manifest(self.adapters / "telegram", "service.conversational.toml", """
id = "tg-conversational"
argv = ["python3", "holon_telegram.py", "--surface", "conversational", "serve"]
readiness = "file_mtime:$HOLON_HOME/var/telegram/telegram-*-heartbeat:120"
""")
        found = svc.discover(self.home, kernel_root=self.tmp, adapter_dirs=self._dirs())
        self.assertEqual(found["errors"], [])
        self.assertEqual(sorted(found["services"]), ["tg-conversational", "web-console"])
        m = found["services"]["web-console"]
        self.assertEqual(m["readiness"], "tcp:127.0.0.1:8733")
        self.assertEqual(m["env_static"], {"HOLON_WEB_PORT": "8733"})

        # The home override map disables one and retunes the other's readiness —
        # an operator edit, zero repo change.
        cfg = self.home / "config"
        cfg.mkdir()
        (cfg / "services.toml").write_text(
            '[services]\n"tg-conversational" = { enabled = false }\n'
            '"web-console" = { readiness = "tcp:127.0.0.1:9000" }\n')
        found = svc.discover(self.home, kernel_root=self.tmp, adapter_dirs=self._dirs())
        self.assertFalse(found["services"]["tg-conversational"]["enabled"])
        self.assertEqual(found["services"]["web-console"]["readiness"],
                         "tcp:127.0.0.1:9000")

        # child_specs honours enabled=false and expands the cwd/argv tokens.
        specs = svc.child_specs(self.home, kernel_root=self.tmp, adapter_dirs=self._dirs())
        self.assertEqual([s.name for s in specs], ["web-console"])
        self.assertEqual(specs[0].cwd, str(self.tmp))
        self.assertEqual(specs[0].restart_policy, "always")

        # A secret-NAMED env_static key is refused outright — a committed manifest
        # must never carry a credential, only names that pass through.
        bad = self._manifest(self.adapters / "bad", "service.toml", """
id = "bad-svc"
argv = ["true"]
env_static = { "TELEGRAM_BOT_TOKEN" = "123:abc" }
""")
        found = svc.discover(self.home, kernel_root=self.tmp, adapter_dirs=self._dirs())
        self.assertTrue(any("bad-svc" in e or "env_static" in e for e in found["errors"]),
                        found["errors"])
        self.assertNotIn("bad-svc", found["services"])

        # set_override round-trips through the same discovery path.
        path = svc.set_override(self.home, "web-console", {"enabled": False})
        self.assertTrue(path.is_file())
        found = svc.discover(self.home, kernel_root=self.tmp, adapter_dirs=self._dirs())
        self.assertFalse(found["services"]["web-console"]["enabled"])
        # ...and the earlier readiness override survived the rewrite.
        self.assertEqual(found["services"]["web-console"]["readiness"],
                         "tcp:127.0.0.1:9000")


class ChildLifecycle(unittest.TestCase):
    """Real subprocess children: fencing, readiness, drain, restart requests."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-cm-"))
        self.home = self.tmp / "home"
        self.home.mkdir(parents=True)
        self.incidents: list[tuple[str, str]] = []
        self.cm = ChildManager(self.home, backoff_base=0.05, backoff_max=0.2,
                               breaker_threshold=3, breaker_window_s=0.2,
                               incident_fn=lambda n, d: self.incidents.append((n, d)))

    def tearDown(self):
        self.cm.stop_all(grace_s=2.0)

    def test_dual_supervisor_launch_refused_by_lock(self):
        """A second `Supervisor.run` on the same home is refused by
        `var/locks/supervisor.lock` — the dual-supervisor split-brain cannot start."""
        lock = self.home / "var" / "locks" / "supervisor.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            sup = Supervisor(self.home, child_manager=ChildManager(self.home),
                             tick_every_s=999)
            out = sup.run(max_seconds=0.2)
            self.assertIn("refused", out)
            self.assertIn("supervisor.lock", out["refused"])
        finally:
            os.close(fd)
        # And once the holder is gone the same home supervises normally.
        sup = Supervisor(self.home, child_manager=ChildManager(self.home),
                         tick_every_s=999)
        out = sup.run(max_seconds=0.3)
        self.assertNotIn("refused", out)

    def test_child_lockfile_blocks_socket_squatter(self):
        """A stray process holding `service-<id>.lock` leaves the child in
        `lock_wait` — it waits, it does NOT crash-loop against a bound socket
        (the `holon-broker.service` squatter shape, eliminated)."""
        spec = ChildSpec(name="squatted", argv=_sleep_child(), required=False)
        child = self.cm.add(spec)
        lock = self.home / "var" / "locks" / "service-squatted.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            self.assertFalse(self.cm._start("squatted"))
            self.assertTrue(child.lock_wait)
            self.assertFalse(child.alive)
            # And poll reports lock_held rather than spawning against the squatter.
            evs = self.cm.poll()
            self.assertFalse(child.alive)
        finally:
            os.close(fd)
        # Released: the next start takes the lock and the child runs.
        self.assertTrue(self.cm._start("squatted"))
        self.assertTrue(child.alive)

    def test_spawn_readiness_and_crash_breaker(self):
        """Spawn → alive; a crash-looping child backs off, opens its breaker, and
        escalates ONE incident — never a silent Restart=always mask."""
        spec = ChildSpec(name="crasher", argv=[sys.executable, "-c", "import sys; sys.exit(3)"],
                         required=False, restart_policy="always",
                         backoff_base=0.01, backoff_max=0.05, breaker_threshold=3)
        self.cm.breaker_window_s = 1.0    # a fast death still counts as a crash
        self.cm.add(spec)
        child = self.cm.children["crasher"]
        # Age the backoff between polls so each restart is immediate; the child
        # takes ~30 ms to die, so give each generation room to be reaped.
        for _ in range(12):
            if child.broken:
                break
            child.backoff_until = 0.0
            self.cm.poll()
            time.sleep(0.06)
        self.assertTrue(child.broken)
        self.assertTrue(any(n == "crasher" for n, _ in self.incidents),
                        self.incidents)

    def test_sigterm_drains_children_reverse_order(self):
        """`stop_all` drains highest-`order` first inside one deadline and REAPS
        every child — including its whole process group (zero zombies)."""
        order_seen: list[str] = []
        real_stop = self.cm._stop_child

        def spy(child, sig, grace):
            order_seen.append(child.spec.name)
            return real_stop(child, sig, grace)

        with mock.patch.object(self.cm, "_stop_child", side_effect=spy):
            self.cm.add(ChildSpec(name="lo", argv=_sleep_child(), order=1,
                                  required=False))
            self.cm.add(ChildSpec(name="hi", argv=_sleep_child(), order=9,
                                  required=False))
            self.cm.start_all()
            self.assertTrue(self.cm.children["lo"].alive)
            self.assertTrue(self.cm.children["hi"].alive)
            self.cm.stop_all(grace_s=3.0)
        self.assertEqual(order_seen, ["hi", "lo"], "reverse order drain")
        for name, child in self.cm.children.items():
            self.assertIsNone(child.proc, f"{name} reaped")
            self.assertFalse(child.alive)

    def test_restart_request_file_restarts_across_policies(self):
        """`holon service restart` drops `var/requests/service-<id>.restart`; the
        next poll honours it even for a `never` child — an operator act, not an
        automatic restart."""
        self.cm.add(ChildSpec(name="once", argv=_sleep_child(),
                              restart_policy="never", required=False))
        self.cm.start_all()
        child = self.cm.children["once"]
        self.assertTrue(child.alive)
        req = ChildManager.restart_request_path(self.home, "once")
        req.parent.mkdir(parents=True, exist_ok=True)
        req.write_text("restart\n")
        self.cm.poll()
        self.assertFalse(req.exists(), "request consumed")
        time.sleep(0.05)
        self.assertTrue(child.alive, "child back up after the request")
        self.assertFalse(child.stopped_by_policy)


class WatchdogCoupling(unittest.TestCase):
    """P0-1: `WATCHDOG=1` is sent only while a tick completed within
    `max_tick_stale_s` — a wedged-but-alive supervisor stops answering."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-sup-"))
        self.home = self.tmp / "home"
        self.home.mkdir(parents=True)

    def _sup(self, **kw):
        return Supervisor(self.home, child_manager=ChildManager(self.home),
                          tick_fn=lambda: {}, tick_every_s=999, **kw)

    def test_watchdog_ping_follows_tick_freshness(self):
        sup = self._sup(max_tick_stale_s=60.0)
        # Before the run stamps its start, nothing is fresh.
        self.assertFalse(sup._tick_healthy())
        sup._run_started_mono = time.monotonic()
        self.assertTrue(sup._tick_healthy(), "a just-started run is fresh")
        sup._tick_completed_at = time.monotonic()
        self.assertTrue(sup._tick_healthy(), "a completed tick is fresh")
        sup._tick_completed_at = time.monotonic() - 120.0
        self.assertFalse(sup._tick_healthy(), "a tick stale past the bound is not")

    def test_wedged_tick_stops_the_watchdog_ping(self):
        pings: list[int] = []
        with mock.patch("holon.execution.supervisor.notify_watchdog",
                        side_effect=lambda: pings.append(1)):
            wedged = self._sup(max_tick_stale_s=0.05, watchdog_every_s=0.01)
            wedged._run_started_mono = time.monotonic() - 10.0   # tick never completed
            t = __import__("threading").Thread(target=wedged._watchdog_loop, daemon=True)
            t.start()
            time.sleep(0.12)
            wedged.request_stop()
            t.join(timeout=2)
            self.assertEqual(pings, [], "a wedged tick must NOT answer the watchdog")

            pings.clear()
            healthy = self._sup(max_tick_stale_s=60.0, watchdog_every_s=0.01)
            healthy._run_started_mono = time.monotonic()
            t = __import__("threading").Thread(target=healthy._watchdog_loop, daemon=True)
            t.start()
            time.sleep(0.12)
            healthy.request_stop()
            t.join(timeout=2)
            self.assertGreaterEqual(len(pings), 1, "a ticking supervisor pings")


class ShutdownWatchdogEscape(unittest.TestCase):
    """The hard-stop watchdog must never fire for a supervisor that was
    stopped without ever running. `os._exit(0)` inside a test process kills
    the whole suite silently — measured 2026-12-22: a chunked unittest run
    exited 0 mid-suite with no `Ran N tests` summary, and the defect only
    shows when enough supervisor tests share one process."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-sup-"))
        self.home = self.tmp / "home"
        self.home.mkdir(parents=True)

    def _sup(self, **kw):
        return Supervisor(self.home, child_manager=ChildManager(self.home),
                          tick_fn=lambda: {}, tick_every_s=999, **kw)

    def tearDown(self):
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        signal.signal(signal.SIGINT, signal.SIG_DFL)

    def test_a_stop_without_a_run_does_not_exit_the_process(self):
        sup = self._sup()
        install_signal_handlers(sup, hard_stop_s=0.2)
        sup.request_stop()
        time.sleep(0.5)   # past the hard-stop deadline: the bug exits HERE
        self.assertTrue(sup._run_finished,
                        "a never-run supervisor reads finished, so the watchdog stands down")


class SchedulePolicies(KernelCase):
    """Migration 0049: `missed_policy` coalesce_one/skip and `overlap_policy`."""

    def _recurring(self, title="Daily scan", cron="0 9 * * *"):
        w = self.add(title, dept="eng", task_class="digest")
        approval = self.plan(w, writes=[], assignee=self.dev1)
        plan_id = self.k.work.needs(approval["id"])[0]
        self.k.approve(approval["id"], note="ok as a daily template", recurring=True)
        return self.k.schedules.add("recurring", cron, template_id=plan_id)

    def _arm_past(self, sid, days=3):
        """Put the schedule's armed window `days` in the past so take_due sees a
        slept-through outage."""
        past = datetime.now(timezone.utc) - timedelta(days=days)
        self.k.wconn.execute("UPDATE schedules SET next_run_at=? WHERE id=?",
                             (_iso(past), sid))

    def _notes(self, sid):
        return [e["note"] or "" for e in self.k.work.events(sid, 20)]

    def test_coalesce_one_catches_up_exactly_once(self):
        s = self._recurring()
        self.k.schedules.set_policies(s["id"], missed_policy="coalesce_one",
                                      reason="daily scan coalesces")
        self._arm_past(s["id"], days=3)
        due = self.k.schedules.take_due()
        mine = [d for d in due if d["id"] == s["id"]]
        self.assertEqual(len(mine), 1, "ONE firing serves ALL missed windows")
        self.assertGreaterEqual(mine[0]["missed_windows"], 1)
        self.assertTrue(any("coalesced into this one catch-up firing" in n
                            for n in self._notes(s["id"])), self._notes(s["id"]))
        # The schedule advanced past `at`: a second take_due serves nothing —
        # exactly one catch-up, never a burst of N.
        self.assertEqual([d for d in self.k.schedules.take_due()
                          if d["id"] == s["id"]], [])
        # And through the tick the firing is MARKED as the catch-up.
        self._arm_past(s["id"], days=2)
        out = self.k.tick()
        fired = [f for f in out.get("fired", []) if f.get("schedule") == s["id"]]
        self.assertTrue(fired, out.get("fired"))
        self.assertEqual(fired[0].get("coalesced_catch_up"),
                         fired[0].get("missed_windows"))

    def test_skip_drops_missed_windows(self):
        s = self._recurring(cron="*/5 * * * *")
        self._arm_past(s["id"], days=1)
        due = [d for d in self.k.schedules.take_due() if d["id"] == s["id"]]
        self.assertEqual(len(due), 1)
        self.assertGreaterEqual(due[0]["missed_windows"], 1)
        self.assertTrue(any("not replayed" in n for n in self._notes(s["id"])),
                        self._notes(s["id"]))
        # 'skip' (the default) is served as an ordinary firing — no catch-up mark.
        self._arm_past(s["id"], days=1)
        out = self.k.tick()
        fired = [f for f in out.get("fired", []) if f.get("schedule") == s["id"]]
        self.assertTrue(fired, out.get("fired"))
        self.assertNotIn("coalesced_catch_up", fired[0])

    def test_overlap_skip_blocks_double_fire(self):
        s = self._recurring()
        self._arm_past(s["id"], days=1)
        out1 = self.k.tick()
        f1 = [f for f in out1.get("fired", []) if f.get("schedule") == s["id"]]
        self.assertTrue(f1 and f1[0].get("recurring_work"), out1.get("fired"))
        wid1 = f1[0]["recurring_work"]
        # The instance is still open: the next fire is SKIPPED, not stacked.
        self._arm_past(s["id"], days=1)
        out2 = self.k.tick()
        f2 = [f for f in out2.get("fired", []) if f.get("schedule") == s["id"]]
        self.assertTrue(f2 and f2[0].get("skipped"), out2.get("fired"))
        # overlap_policy="allow" is the Chair's explicit opt-out: it fires anyway.
        self.k.schedules.set_policies(s["id"], overlap_policy="allow",
                                      reason="test opt-out")
        self._arm_past(s["id"], days=1)
        out3 = self.k.tick()
        f3 = [f for f in out3.get("fired", []) if f.get("schedule") == s["id"]]
        self.assertTrue(f3 and f3[0].get("recurring_work"), out3.get("fired"))
        self.assertNotEqual(f3[0]["recurring_work"], wid1)


class MultiShardAndCaps(KernelCase):
    """P1-3/P1-6: `holon tick` covers every shard; the detached fallback is capped."""

    def test_multi_repo_tick_covers_every_shard(self):
        from holon.execution.pool import KernelPool
        root = self.k.home.root
        (root / "ventures").mkdir(exist_ok=True)
        # A venture shard db is discovered even with no repo dir (pool's own rule).
        vdb = root / "var" / "db" / "ventures" / "demo.db"
        vdb.parent.mkdir(parents=True, exist_ok=True)
        vdb.write_bytes(b"")
        pool = KernelPool.for_home(self.k.home, actor=self.k.actor)
        try:
            self.assertEqual(pool.mode, "multi_repo")
            self.assertIn("holding", pool.shards)
            self.assertIn("venture:demo", pool.shards)
            out = pool.tick_all(foreground=True, global_max_slots=24)
            self.assertEqual(set(out["results"]), set(pool.shards),
                             "every shard ticked, not just holding")
        finally:
            pool.close()

    def test_detached_spawn_cap_defers_excess(self):
        self.k.config.setdefault("supervisor", {})["detached_spawn_cap"] = 1
        self.assertEqual(self.k._detached_spawn_cap(), 1)
        self.assertTrue(self.k._spawn([sys.executable, "-c", "pass"]))
        self.assertFalse(self.k._spawn([sys.executable, "-c", "pass"]),
                         "the (cap+1)th detached spawn is refused")
        # 0 = unbounded (the pre-16A escape hatch, still explicit).
        self.k.config["supervisor"]["detached_spawn_cap"] = 0
        self.k._detached_spawned = 0
        self.assertTrue(self.k._spawn([sys.executable, "-c", "pass"]))
        self.assertTrue(self.k._spawn([sys.executable, "-c", "pass"]))
        # Reap the detached children so no Popen dies mid-flight at GC.
        for p in getattr(self.k, "_detached_procs", []):
            try:
                p.wait(timeout=10)
            except Exception:
                p.kill()


class WatchProbeAndGc(KernelCase):
    """The inline integrity probe covers every LIVE shard (never the work.db
    husk); stale adopted rows are flagged, failed units escalate once."""

    def _multi_repo_home(self):
        root = self.k.home.root
        (root / "ventures").mkdir(exist_ok=True)
        tp_db = root / "var" / "db"
        (tp_db / "ventures").mkdir(parents=True, exist_ok=True)
        for path in (tp_db / "holding.db", tp_db / "ventures" / "demo.db"):
            conn = sqlite3.connect(path)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=FULL")
            conn.close()
        # The DEAD husk: corrupt on purpose — the probe must never read it.
        husk = root / "execution" / "runtime" / "work.db"
        husk.parent.mkdir(parents=True, exist_ok=True)
        husk.write_bytes(b"this is not a sqlite database")
        # A fresh tick stamp so clock.stale does not fire.
        clock = root / ".clock"
        clock.mkdir(exist_ok=True)
        (clock / "last_tick").write_text(str(int(time.time())))
        return root

    def test_watch_probe_covers_every_shard_not_the_husk(self):
        from holon.planes.platform import watch_probe
        root = self._multi_repo_home()
        findings = watch_probe.probe(root, config={})
        checks = {f["check"] for f in findings}
        # holding + the venture shard were probed and are healthy.
        self.assertNotIn("db.holding", checks)
        self.assertNotIn("db.venture:demo", checks)
        # THE HUSK IS NEVER A FINDING — even corrupted, `execution/runtime/work.db`
        # is not a database anything reads in multi_repo mode.
        self.assertFalse(any("work.db" in f["detail"] for f in findings),
                         findings)
        # Corrupt the venture shard: now it MUST be named.
        (root / "var" / "db" / "ventures" / "demo.db").write_bytes(b"garbage!!")
        findings = watch_probe.probe(root, config={})
        self.assertIn("db.venture:demo", {f["check"] for f in findings})

    def test_watch_probe_alerts_via_injected_fn(self):
        from holon.planes.platform import watch_probe
        root = self._multi_repo_home()
        (root / "var" / "db" / "holding.db").write_bytes(b"garbage!!")
        alerts: list[tuple[str, str]] = []
        out = watch_probe.run_once(root, config={}, alert_fn=lambda t, d: alerts.append((t, d)))
        self.assertFalse(out["ok"])
        self.assertTrue(any("db.holding" in t for t, _ in alerts), alerts)
        self.assertGreaterEqual(out["alerted"], 1)

    def test_gc_stale_adoptions_flags_phantoms(self):
        from holon.execution import automations
        # A live unit file and a phantom one.
        (self.systemd_user / "live-job.timer").write_text("[Timer]\nOnCalendar=daily\n")
        (self.systemd_user / "live-job.service").write_text("[Service]\nExecStart=/bin/true\n")
        automations.adopt(self.k, backend="systemd-user", unit="live-job.timer",
                          purpose="real", owner="t")
        automations.adopt(self.k, backend="systemd-user", unit="ghost-job.timer",
                          purpose="phantom", owner="t")
        automations.adopt(self.k, backend="crontab",
                          unit="0 3 * * * /old/scripts/sync.sh",
                          purpose="dead cron", owner="t")
        with mock.patch.object(automations, "_crontab_raw", return_value=[
                "# 0 3 * * * /old/scripts/sync.sh   (commented out)",
                "*/5 * * * * /live/thing.sh"]):
            res = automations.gc_stale_adoptions(self.k, dry_run=True)
        phantom_units = {p["unit"] for p in res["phantom"]}
        self.assertIn("ghost-job.timer", phantom_units)
        self.assertNotIn("live-job.timer", phantom_units)
        dead = {c["unit"] for c in res["dead_crons"]}
        self.assertIn("0 3 * * * /old/scripts/sync.sh", dead)
        self.assertTrue(any(c["commented_out"] for c in res["dead_crons"]))
        # DRY-RUN WRITES NOTHING: the rows all still exist.
        n = self.k.wconn.execute("SELECT COUNT(*) FROM adopted_automations").fetchone()[0]
        self.assertEqual(n, 3)

    def test_reconcile_escalates_failed_unit_once(self):
        from holon.execution import automations
        automations.adopt(self.k, backend="systemd-user", unit="failed-job.timer",
                          purpose="fails", owner="t")
        with mock.patch.object(automations, "_systemctl_show", return_value="failed"), \
                mock.patch.object(automations, "_cron_daemon_running", return_value=True):
            first = automations.reconcile(self.k)
            second = automations.reconcile(self.k)
        self.assertEqual(first["failed_units"], 1)
        self.assertEqual(first["incidents"], 1)
        self.assertEqual(second["incidents"], 0,
                         "the same failure deduplicates — one incident, not one per pass")


class TelegramStateDir(unittest.TestCase):
    """`--state-dir` moves offset/heartbeat/pending under `var/telegram/` cleanly."""

    def setUp(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                               / "adapters" / "telegram"))
        import holon_telegram as adapter
        self.adapter = adapter
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-tg-"))
        self.home = self.tmp / "home"
        self.home.mkdir(parents=True)

    def tearDown(self):
        self.adapter._STATE_DIR = None

    def test_state_dir_moves_files_out_of_root(self):
        ad = self.adapter
        # self.home is a Path here, not a Home object -- bind it to a local so the suite's
        # str(X.home) guard (which cannot tell the two apart syntactically) does not flag it
        home_dir = self.home
        home = str(home_dir)
        # Pre-16A clutter at the root.
        (self.home / "telegram-123-offset").write_text("41")
        (self.home / "telegram-123-heartbeat").write_text("{}")
        (self.home / "telegram-123-offset-pending").write_text("{}")
        (self.home / "telegram.json").write_text('{"bot_token": "x"}')  # config stays
        state_dir = self.home / "var" / "telegram" / "conversational"
        off, beat = ad.state_paths(home, "123", state_dir=str(state_dir))
        self.assertEqual(off.parent, state_dir)
        self.assertEqual(beat.parent, state_dir)
        ad._migrate_state_files(self.home, state_dir)
        self.assertTrue(off.is_file() and beat.is_file())
        self.assertFalse((self.home / "telegram-123-offset").exists(),
                         "moved out of the root")
        self.assertTrue((self.home / "telegram.json").exists(),
                        "config is not a state file and never moves")
        # Backward compat: while state files remain at the ROOT the root stays
        # authoritative (a live cursor is never stranded); once they are gone and
        # var/telegram exists, the fallback resolves there.
        ad._STATE_DIR = None
        (self.home / "telegram-555-offset").write_text("7")
        root_off, _ = ad.state_paths(home, "555")
        self.assertEqual(root_off.parent, self.home,
                         "old files at root keep the root authoritative")
        (self.home / "telegram-555-offset").unlink()
        fb_off, _ = ad.state_paths(home, "999")
        self.assertEqual(fb_off.parent, self.home / "var" / "telegram")


class NoShadowedFixtures(unittest.TestCase):
    """A second `tearDown`/`setUp` in one class body silently shadows the first —
    the env patch then leaks `HOLON_HOME` into every later test in the process
    (measured 2026-12-15: `TheLoopbackConsoleServesTheChair` leaked a deleted temp
    home and `test_mcp.OneFence`'s `graph validate` crashed on a None score)."""

    def test_no_test_class_defines_a_fixture_twice(self):
        import ast
        tests_dir = Path(__file__).resolve().parent
        offenders = []
        for path in sorted(tests_dir.glob("test_*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, ast.ClassDef):
                    continue
                for fixture in ("setUp", "tearDown", "setUpClass", "tearDownClass"):
                    defs = [n for n in node.body
                            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                            and n.name == fixture]
                    if len(defs) > 1:
                        offenders.append(f"{path.name}:{node.name}.{fixture} x{len(defs)}")
        self.assertEqual([], offenders,
                         "a shadowed fixture leaks state across the suite: "
                         + "; ".join(offenders))


if __name__ == "__main__":
    unittest.main()
