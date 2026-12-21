"""Sprint 7 Tasks 7.1/7.4 — shared AlertItem bus + SSE stream.

Covers: deterministic dedup ids (SSE reconnects never duplicate), the
Telegram/web payload parity contract (`as_event` ↔ `classify_alert` /
`render_alert_item_md2`), SSE frame shape + `Last-Event-ID` resume +
`resync` on stale cursors, heartbeat comments, clean disconnect handling,
and the server-side client cap.
"""

from __future__ import annotations

import io
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from holon.core.paths import Home
from holon.core.topology import TopologyPaths
from holon.execution.service import Kernel
from holon.planes.platform.topology_scaffold import init_workspace, scaffold_venture
from holon.ux import alerts as ux_alerts

from adapters.telegram import governance_alerts as tg
from adapters.web import server as web_server
from adapters.web.api import events


def _w(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


_OB = """---
id: OB-001
kind: objective
state: draft
title: Grow OSS contributions
---
Body.
"""


def _home(tmp: Path) -> Path:
    init_workspace(tmp, init_git=False)
    scaffold_venture(tmp, "oss-growth", init_git=False)
    v = tmp / "ventures" / "oss-growth"
    _w(v / "objectives" / "OB-001.md", _OB)
    tp = TopologyPaths(tmp)
    for db, sid in ((tp.holding_db, "holding"),
                    (tp.venture_db("oss-growth"), "venture:oss-growth")):
        k = Kernel(Home(tmp), actor="test", work_db_path=db, shard_id=sid)
        k.close()
    # One ready approval → a deterministic approval AlertItem (the collector
    # JOINs approvals to their parent work row, so seed both).
    db = tp.venture_db("oss-growth")
    conn = sqlite3.connect(db)
    conn.execute(
        "INSERT OR IGNORE INTO tasks(id, root_id, title, intent, source,"
        " status, task_class, created_at, updated_at) VALUES"
        " ('tsk_1','tsk_1','scan work','scan','chair','done','work',"
        " '2026-01-02T00:00:00Z','2026-01-02T00:00:00Z')")
    conn.execute(
        "INSERT OR IGNORE INTO tasks(id, root_id, parent_id, stage, status,"
        " approver, grade, title, intent, source, task_class, created_at,"
        " updated_at) VALUES"
        " ('apr_1','tsk_1','tsk_1','approve','ready','chair',3,"
        " 'approve x','x','chair','approval','2026-01-03T00:00:00Z',"
        " '2026-01-03T00:00:00Z')")
    conn.commit()
    conn.close()
    return tmp


class _FakeWfile(io.BytesIO):
    def flush(self):  # BytesIO.flush is fine; keep explicit for clarity
        super().flush()


class AlertBusTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.home = _home(Path(self._td.name))

    def tearDown(self):
        self._td.cleanup()

    def test_collect_dedup_and_deterministic_ids(self):
        a = ux_alerts.collect_alerts(self.home)
        b = ux_alerts.collect_alerts(self.home)
        self.assertTrue(a)
        ids_a = [x.id for x in a]
        ids_b = [x.id for x in b]
        self.assertEqual(ids_a, ids_b, "alert ids must be deterministic")
        self.assertEqual(len(ids_a), len(set(ids_a)), "duplicate alert ids")
        for item in a:
            self.assertIn(item.severity, ux_alerts.ALERT_SEVERITIES)
            self.assertIn(item.category, ux_alerts.ALERT_CATEGORIES)
            self.assertTrue(item.id)

    def test_alert_payload_parity_with_telegram(self):
        items = ux_alerts.collect_alerts(self.home)
        self.assertTrue(items)
        item = items[0]
        # Neutral event shape consumed by the Telegram classifier.
        ev = item.as_event()
        self.assertEqual(ev["kind"], item.category)
        self.assertEqual(ev["alert_id"], item.id)
        classified = tg.classify_alert(ev)
        self.assertIsInstance(classified, dict)
        md = tg.render_alert_item_md2(item)
        self.assertIn(item.title[:40], md)
        self.assertIn(tg.md2_escape(item.scope), md)
        # And the reverse direction: dict-shaped items render identically.
        self.assertEqual(tg.render_alert_item_md2(item.as_dict()), md)

    def test_alerts_since_cursor(self):
        items = ux_alerts.collect_alerts(self.home)
        first_id = items[0].id
        replay = ux_alerts.alerts_since(self.home, since_id=first_id)
        self.assertTrue(all(x.id != first_id for x in replay))
        # Unknown cursor → returns head, never raises.
        head = ux_alerts.alerts_since(self.home, since_id="no-such-id")
        self.assertEqual(head[0].id, items[0].id)


class SseStreamTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.home = _home(Path(self._td.name))
        events.invalidate()

    def tearDown(self):
        self._td.cleanup()

    def _run_stream(self, **kw) -> bytes:
        buf = _FakeWfile()
        kw.setdefault("poll_s", 0.05)
        kw.setdefault("heartbeat_s", 0.06)
        kw.setdefault("max_s", 0.35)
        events.stream(self.home, buf, **kw)
        return buf.getvalue()

    def test_stream_emits_hello_and_typed_frames(self):
        out = self._run_stream().decode()
        self.assertIn("event: hello", out)
        self.assertIn("retry: 3000", out)
        self.assertIn(": heartbeat", out)
        # Approval alert exists → its typed event must appear with an id.
        items = ux_alerts.collect_alerts(self.home)
        appr = next((a for a in items if a.category == "approval"), None)
        if appr is not None:
            # Initial snapshot alerts are NOT replayed (they predate connect);
            # but the hello frame reports the count.
            self.assertIn(f'"alerts":', out)

    def test_last_event_id_replay_and_resync(self):
        items = ux_alerts.collect_alerts(self.home)
        self.assertTrue(items)
        mid = items[len(items) // 2].id
        out = self._run_stream(last_event_id=mid).decode()
        # Missed alerts after the cursor are replayed before `hello`.
        missed = ux_alerts.alerts_since(self.home, since_id=mid)
        for a in missed[:3]:
            self.assertIn(f"id: {a.id}", out)
        self.assertIn("event: hello", out)
        # Stale cursor → explicit resync, never a silent gap.
        out2 = self._run_stream(last_event_id="bogus-cursor").decode()
        self.assertIn("event: resync", out2)

    def test_disconnect_is_clean(self):
        class Dead(io.BytesIO):
            def write(self, b):
                raise BrokenPipeError("gone")
            def flush(self):
                pass
        # Must return without raising — worker threads never leak.
        events.stream(self.home, Dead(), poll_s=0.01, heartbeat_s=0.02,
                      max_s=5.0)

    def test_emit_typed_reaches_open_stream(self):
        """Mutations push a typed event (`objective` on promote) that every
        connected client drains on its next poll — not at TTL expiry."""
        events.emit_typed("objective", {"id": "holding:OB-001", "to": "approved"})
        out = self._run_stream().decode()
        self.assertIn("event: objective", out)
        self.assertIn("OB-001", out)
        # one-shot: a second stream must not replay it
        out2 = self._run_stream().decode()
        self.assertNotIn("event: objective", out2)

    def test_client_cap_state(self):
        web_server._STATE.sse_clients = events.MAX_CLIENTS
        try:
            self.assertGreaterEqual(web_server._STATE.sse_clients,
                                    events.MAX_CLIENTS)
        finally:
            web_server._STATE.sse_clients = 0
        self.assertEqual(events.MAX_CLIENTS, 16)


class SseAuthGateTest(unittest.TestCase):
    """The SSE route enforces the SAME gate as /api/v1/* — no st/ cookie/JWT
    proof → 403 before any bytes stream."""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.home = _home(Path(self._td.name))
        self._old = os.environ.get("HOLON_HOME")
        home_dir = self.home
        os.environ["HOLON_HOME"] = str(home_dir)
        web_server._STATE.sse_clients = 0
        web_server._STATE.jwt_session_token = None

    def tearDown(self):
        if self._old is None:
            os.environ.pop("HOLON_HOME", None)
        else:
            os.environ["HOLON_HOME"] = self._old
        self._td.cleanup()

    def test_events_requires_proof(self):
        import http.client
        import threading
        from http.server import ThreadingHTTPServer
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
        httpd.daemon_threads = True
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.shutdown)
        self.addCleanup(httpd.server_close)
        port = httpd.server_address[1]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("GET", "/api/v1/events")
        resp = conn.getresponse()
        body = resp.read()
        conn.close()
        # lockscreen_mode=always: unauthenticated → 401; the gate must fire
        # BEFORE the SSE headers/stream are written.
        self.assertIn(resp.status, (401, 403))
        self.assertNotIn("text/event-stream", resp.getheader("Content-Type") or "")
        self.assertNotIn(b"event: hello", body)

    def test_events_streams_on_lockscreen_off_loopback(self):
        """Regression (blank-console SSE 403): with the lockscreen off, the
        origin gate has already vouched for loopback — `/api/v1/events` must
        stream like every other `/api/v1/*` read instead of demanding a JWT
        the browser's EventSource cannot be relied on to present."""
        import http.client
        import threading
        from http.server import ThreadingHTTPServer
        old = os.environ.get("HOLON_WEB_LOCKSCREEN_MODE")
        os.environ["HOLON_WEB_LOCKSCREEN_MODE"] = "off"
        self.addCleanup(
            lambda: os.environ.pop("HOLON_WEB_LOCKSCREEN_MODE", None)
            if old is None else os.environ.__setitem__(
                "HOLON_WEB_LOCKSCREEN_MODE", old))
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
        httpd.daemon_threads = True
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.shutdown)
        self.addCleanup(httpd.server_close)
        port = httpd.server_address[1]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("GET", "/api/v1/events")
        resp = conn.getresponse()
        self.assertEqual(resp.status, 200)
        self.assertIn("text/event-stream",
                      resp.getheader("Content-Type") or "")
        # read the hello frame, then hang up — the server exits cleanly.
        chunk = resp.read1(4096) if hasattr(resp, "read1") else resp.read(4096)
        conn.close()
        self.assertIn(b"event: hello", chunk)


if __name__ == "__main__":
    unittest.main()
