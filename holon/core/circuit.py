"""Credential-scoped provider circuit breaker and passive rate-limit tracker.

Complements Holon's subject-keyed automation breaker (`holon.execution.breaker`)
by tracking upstream model/endpoint health per `(url, model, sha256(api_key))`.
Stdlib-only (Law 1), rank-0 (`core`) so both `capabilities` and `execution`
can use it without reverse imports.

PERSISTENCE. The state used to live only in this process, and every `holon tick` /
`claim` / `run-script` invocation is a new process: under a provider outage each
spawned agent started from `closed` and hammered the failing endpoint again. A
`path` makes the buckets durable; the clock then becomes wall time, because a
monotonic reading from another process names nothing this one can compare.
"""

from __future__ import annotations

import contextlib
import hashlib
import re
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

_CLOSED = "closed"
_OPEN = "open"
_HALF_OPEN = "half_open"
_DURATION_RE = re.compile(r"(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m)?(?:(\d+(?:\.\d+)?)s)?$")
_BUSY_TIMEOUT_MS = 15000


def _credential_fingerprint(api_key: str | None) -> str:
    normalized = (api_key or "").strip()
    if not normalized:
        return "keyless"
    return "sha256:" + hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:24]


def circuit_key(url: str, model: str = "", *, api_key: str | None = None) -> str:
    return f"{(url or '').strip().rstrip('/')}\x1f{(model or '').strip()}\x1f{_credential_fingerprint(api_key)}"


def is_retryable_http_status(code: int | None) -> bool:
    """Only throttles (429), 408 timeouts, and 5xx faults trip the circuit; auth/4xx do not."""
    if code is None:
        return True  # network/timeout failure
    return code == 408 or code == 429 or 500 <= code < 600


@dataclass
class _Bucket:
    state: str = _CLOSED
    failures: int = 0
    opened_at: float = 0.0
    last_seen: float = 0.0
    probe_in_flight: bool = False


class _Store:
    """Durable tables for both trackers.

    One connection per operation: these stores are read and written once per
    provider call, and a long-lived connection would outlive the CLI process that
    opened it anyway. WAL + a 15 s busy timeout is the same contract `core.db`
    gives every other runtime store, so a concurrent writer waits rather than
    failing with `database is locked`.
    """

    def __init__(self, path: str | Path) -> None:
        from holon.core import db as _db
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.closing(self._connect()) as conn, conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS circuit_buckets (
                       key TEXT PRIMARY KEY,
                       state TEXT NOT NULL,
                       failures INTEGER NOT NULL,
                       opened_at REAL NOT NULL,
                       last_seen REAL NOT NULL
                   )"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS rate_limits (
                       key TEXT PRIMARY KEY,
                       blocked_until REAL NOT NULL
                   )"""
            )
            _db.ensure_schema_version(conn, f"aux:{self.path.stem}", 1)

    def _connect(self) -> sqlite3.Connection:
        from holon.core import db as _db
        conn = sqlite3.connect(self.path, timeout=max(_BUSY_TIMEOUT_MS, _db.BUSY_TIMEOUT_MS) / 1000,
                               isolation_level=None)
        _db.apply_pragmas(conn, readonly=False,
                          busy_timeout_ms=max(_BUSY_TIMEOUT_MS, _db.BUSY_TIMEOUT_MS))
        return conn

    def load_all(self) -> dict[str, _Bucket]:
        out: dict[str, _Bucket] = {}
        with contextlib.closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT key, state, failures, opened_at, last_seen FROM circuit_buckets").fetchall()
        for key, state, failures, opened_at, last_seen in rows:
            out[key] = _Bucket(state=state, failures=int(failures), opened_at=float(opened_at),
                               last_seen=float(last_seen))
        return out

    def load(self, key: str) -> _Bucket | None:
        with contextlib.closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT state, failures, opened_at, last_seen FROM circuit_buckets WHERE key=?",
                (key,)).fetchone()
        if row is None:
            return None
        return _Bucket(state=row[0], failures=int(row[1]), opened_at=float(row[2]),
                       last_seen=float(row[3]))

    def save(self, key: str, bucket: _Bucket) -> None:
        with contextlib.closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT OR REPLACE INTO circuit_buckets (key, state, failures, opened_at, last_seen)"
                " VALUES (?,?,?,?,?)",
                (key, bucket.state, bucket.failures, bucket.opened_at, bucket.last_seen))

    def delete(self, key: str) -> None:
        with contextlib.closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM circuit_buckets WHERE key=?", (key,))

    def load_rate(self, key: str) -> float | None:
        with contextlib.closing(self._connect()) as conn:
            row = conn.execute("SELECT blocked_until FROM rate_limits WHERE key=?", (key,)).fetchone()
        return None if row is None else float(row[0])

    def save_rate(self, key: str, until: float) -> None:
        with contextlib.closing(self._connect()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO rate_limits (key, blocked_until) VALUES (?,?)",
                         (key, until))

    def delete_rate(self, key: str) -> None:
        with contextlib.closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM rate_limits WHERE key=?", (key,))


class ProviderCircuit:
    """Thread-safe bounded circuit breaker keyed by endpoint + model + credential."""

    def __init__(self, *, threshold: int = 3, cooldown_s: float = 30.0,
                 max_buckets: int = 256, closed_ttl_s: float = 300.0,
                 clock: Callable[[], float] | None = None,
                 path: str | Path | None = None) -> None:
        self.threshold = max(1, threshold)
        self.cooldown_s = max(1.0, cooldown_s)
        self.max_buckets = max(1, max_buckets)
        self.closed_ttl_s = max(1.0, closed_ttl_s)
        self._store = _Store(path) if path is not None else None
        # A durable bucket's timestamps came from another process, so the clock
        # must be wall time; only an in-memory breaker may read monotonic time.
        self._clock = clock or (time.time if self._store is not None else time.monotonic)
        self._lock = threading.Lock()
        self._buckets: dict[str, _Bucket] = self._store.load_all() if self._store is not None else {}

    def _save(self, key: str, bucket: _Bucket) -> None:
        if self._store is not None:
            self._store.save(key, bucket)

    def _bucket(self, key: str, now_t: float) -> _Bucket | None:
        b = self._buckets.get(key)
        if b is None and self._store is not None:
            b = self._store.load(key)
            if b is not None:
                self._buckets[key] = b
        return b

    def _evict(self, now_t: float) -> None:
        stale = [k for k, b in self._buckets.items()
                 if b.state == _CLOSED and now_t - b.last_seen > self.closed_ttl_s]
        for k in stale:
            del self._buckets[k]
            if self._store is not None:
                self._store.delete(k)
        while len(self._buckets) >= self.max_buckets:
            oldest = min(self._buckets, key=lambda k: self._buckets[k].last_seen)
            del self._buckets[oldest]
            if self._store is not None:
                self._store.delete(oldest)

    def allow(self, key: str) -> tuple[bool, str]:
        now_t = self._clock()
        with self._lock:
            b = self._bucket(key, now_t)
            if b is None:
                return True, _CLOSED
            b.last_seen = now_t
            if b.state == _CLOSED:
                self._save(key, b)
                return True, _CLOSED
            if b.state == _OPEN:
                if now_t - b.opened_at >= self.cooldown_s:
                    b.state = _HALF_OPEN
                    b.probe_in_flight = True
                    self._save(key, b)
                    return True, _HALF_OPEN
                self._save(key, b)
                return False, _OPEN
            # _HALF_OPEN: exactly one concurrent probe
            answered = not b.probe_in_flight
            if answered:
                b.probe_in_flight = True
            self._save(key, b)
            return answered, _HALF_OPEN

    def record_success(self, key: str) -> None:
        now_t = self._clock()
        with self._lock:
            b = self._bucket(key, now_t)
            if b is not None:
                b.state = _CLOSED
                b.failures = 0
                b.probe_in_flight = False
                b.last_seen = now_t
                self._save(key, b)

    def record_failure(self, key: str, *, retryable: bool) -> str:
        now_t = self._clock()
        with self._lock:
            b = self._bucket(key, now_t)
            if b is None:
                self._evict(now_t)
                b = _Bucket(last_seen=now_t)
                self._buckets[key] = b
            b.last_seen = now_t
            if not retryable:
                b.probe_in_flight = False
                self._save(key, b)
                return b.state
            if b.state == _HALF_OPEN:
                b.state = _OPEN
                b.opened_at = now_t
                b.probe_in_flight = False
                self._save(key, b)
                return b.state
            b.failures += 1
            if b.failures >= self.threshold:
                b.state = _OPEN
                b.opened_at = now_t
                b.probe_in_flight = False
            self._save(key, b)
            return b.state


def _parse_reset_seconds(raw: str | None) -> float | None:
    if not raw:
        return None
    text = raw.strip().lower()
    try:
        return max(0.0, float(text))
    except ValueError:
        pass
    m = _DURATION_RE.match(text)
    if m and any(m.groups()):
        hrs = float(m.group(1) or 0.0)
        mins = float(m.group(2) or 0.0)
        secs = float(m.group(3) or 0.0)
        return hrs * 3600.0 + mins * 60.0 + secs
    return None


class RateLimitTracker:
    """Passive rate-limit state harvested from HTTP response headers."""

    def __init__(self, *, max_buckets: int = 256,
                 clock: Callable[[], float] | None = None,
                 path: str | Path | None = None) -> None:
        self.max_buckets = max(1, max_buckets)
        self._store = _Store(path) if path is not None else None
        self._clock = clock or time.time
        self._lock = threading.Lock()
        self._blocked_until: dict[str, float] = {}

    def harvest(self, key: str, headers: Mapping[str, str] | None) -> None:
        if not headers:
            return
        lower = {str(k).lower(): str(v) for k, v in headers.items()}
        rem_req = lower.get("x-ratelimit-remaining-requests")
        rem_tok = lower.get("x-ratelimit-remaining-tokens")
        exhausted = False
        for raw in (rem_req, rem_tok):
            if raw is not None:
                try:
                    if int(raw.strip()) <= 0:
                        exhausted = True
                except ValueError:
                    pass
        wait = _parse_reset_seconds(lower.get("retry-after"))
        if wait is None and exhausted:
            wait = (_parse_reset_seconds(lower.get("x-ratelimit-reset-requests"))
                    or _parse_reset_seconds(lower.get("x-ratelimit-reset-tokens"))
                    or 5.0)
        if not exhausted and wait is None:
            return
        now_t = self._clock()
        until = now_t + max(0.0, wait or 0.0)
        with self._lock:
            if len(self._blocked_until) >= self.max_buckets and key not in self._blocked_until:
                oldest = min(self._blocked_until, key=self._blocked_until.get)
                del self._blocked_until[oldest]
                if self._store is not None:
                    self._store.delete_rate(oldest)
            self._blocked_until[key] = max(self._blocked_until.get(key, 0.0), until)
            if self._store is not None:
                self._store.save_rate(key, self._blocked_until[key])

    def retry_after(self, key: str) -> float | None:
        now_t = self._clock()
        with self._lock:
            until = self._blocked_until.get(key)
            if until is None and self._store is not None:
                until = self._store.load_rate(key)
                if until is not None:
                    self._blocked_until[key] = until
            if until is None:
                return None
            if until <= now_t:
                del self._blocked_until[key]
                if self._store is not None:
                    self._store.delete_rate(key)
                return None
            return until - now_t
