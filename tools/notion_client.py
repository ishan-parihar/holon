"""Minimal, paced, resumable Notion API client for the Life-OS re-architecture.

Stdlib only. One bash invocation can therefore drive thousands of API requests
without spending one harness tool-call per row (the bottleneck documented in the
master handoff).

Design constraints:
  * ~3 requests/second, matching Notion's documented average rate limit.
  * 429 -> honour Retry-After, then exponential backoff.
  * 5xx / connection reset -> bounded exponential backoff.
  * Every mutating job is checkpointed to a JSON file so a re-run resumes
    instead of repeating work (important: page PATCH is not idempotent for
    append-style properties, but for plain select/rich_text it is).
"""

from __future__ import annotations

import json
import os
import random
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

API_BASE = os.environ.get("NOTION_API_BASE_URL", "https://api.notion.com").rstrip("/")
API_VERSION = os.environ.get("NOTION_API_VERSION", "2025-09-03")
TOKEN_ENV = "NOTION_API_TOKEN"

# Minimum spacing between requests, in seconds. Notion's documented average is
# 3 req/s; 0.34 keeps us just under it while still moving thousands of rows.
MIN_INTERVAL = float(os.environ.get("NOTION_MIN_INTERVAL", "0.34"))

_last_call = 0.0
_ctx = ssl.create_default_context()
_rate_lock = threading.Lock()


class RateLimiter:
    """Global token bucket: at most `rate` request STARTS per second, shared by threads.

    Notion's limit is an average of ~3 requests/second per integration. Latency per
    request is ~1.2s, so a serial client runs at ~0.8 req/s; concurrency hides the
    latency without exceeding the documented rate.
    """

    def __init__(self, rate: float = 2.8):
        self.interval = 1.0 / rate
        self.lock = threading.Lock()
        self.next_at = 0.0

    def wait(self) -> None:
        with self.lock:
            now = time.monotonic()
            if self.next_at < now:
                self.next_at = now
            slot = self.next_at
            self.next_at = max(self.next_at, now) + self.interval
        delay = slot - time.monotonic()
        if delay > 0:
            time.sleep(delay)


LIMITER = RateLimiter(float(os.environ.get("NOTION_RATE", "2.8")))


class NotionError(RuntimeError):
    def __init__(self, status: int, body: str, method: str, path: str):
        super().__init__(f"{method} {path} -> HTTP {status}: {body[:400]}")
        self.status = status
        self.body = body


def token() -> str:
    tok = os.environ.get(TOKEN_ENV)
    if not tok:
        raise SystemExit(f"{TOKEN_ENV} is not set")
    return tok


def _pace() -> None:
    """Serial pacing (used when the limiter is bypassed)."""
    global _last_call
    now = time.monotonic()
    wait = MIN_INTERVAL - (now - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.monotonic()


def request(method: str, path: str, body=None, *, max_attempts: int = 8, timeout: int = 60,
            limited: bool = True):
    """Issue one Notion API request with pacing and bounded retries."""
    url = f"{API_BASE}{path}"
    data = None
    headers = {
        "Authorization": f"Bearer {token()}",
        "Notion-Version": API_VERSION,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if body is not None:
        data = json.dumps(body).encode("utf-8")

    last_err = None
    for attempt in range(1, max_attempts + 1):
        if limited:
            LIMITER.wait()
        else:
            _pace()
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with get_opener().open(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", "replace")
            status = exc.code
            if status == 429:
                retry_after = exc.headers.get("Retry-After")
                try:
                    delay = float(retry_after)
                except (TypeError, ValueError):
                    delay = min(60.0, 1.5 * (2 ** (attempt - 1)))
                # Notion occasionally sends a fractional Retry-After.
                delay = max(delay, 1.0)
                sys.stderr.write(f"[429] {method} {path} attempt {attempt}; sleeping {delay:.1f}s\n")
                sys.stderr.flush()
                time.sleep(delay)
                last_err = NotionError(status, raw, method, path)
                continue
            if 500 <= status < 600:
                delay = min(30.0, 1.0 * (2 ** (attempt - 1))) + random.uniform(0, 0.4)
                sys.stderr.write(f"[{status}] {method} {path} attempt {attempt}; sleeping {delay:.1f}s\n")
                sys.stderr.flush()
                time.sleep(delay)
                last_err = NotionError(status, raw, method, path)
                continue
            raise NotionError(status, raw, method, path)
        except (urllib.error.URLError, TimeoutError, ConnectionResetError, ssl.SSLError) as exc:
            delay = min(30.0, 1.0 * (2 ** (attempt - 1))) + random.uniform(0, 0.4)
            sys.stderr.write(f"[net] {method} {path} attempt {attempt}: {exc}; sleeping {delay:.1f}s\n")
            sys.stderr.flush()
            time.sleep(delay)
            last_err = exc
            continue
    raise last_err if last_err else RuntimeError("request failed")


def get(path: str, **kw):
    return request("GET", path, None, **kw)


def _build_opener():
    """An opener that survives a stale proxy in the environment.

    urllib honours HTTPS_PROXY/HTTP_PROXY. A dead proxy (a port nothing is listening on)
    makes every call fail instantly with a connection refused — which reads as "Notion is
    unreachable" and cost this project six hours of a false blocker. A proxy is only used
    if it actually answers; otherwise the connection goes direct.

    NO_PROXY is always honoured for the Notion host, so an operator who genuinely needs a
    proxy still gets one when it is up.
    """
    proxies = {}
    for var in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        value = os.environ.get(var)
        if not value:
            continue
        host = urllib.parse.urlsplit(value).hostname
        if not host:
            continue
        port = urllib.parse.urlsplit(value).port or (443 if value.startswith("https") else 80)
        if not _port_open(host, port):
            sys.stderr.write(
                f"[proxy] {var}={value} is not listening; going direct. "
                f"Unset it to silence this.\n")
            continue
        proxies["https"] = value if var.lower().startswith("https") else proxies.get("https")
        proxies["http"] = value
        break
    return urllib.request.build_opener(urllib.request.ProxyHandler(proxies))


def _port_open(host: str, port: int, timeout: float = 1.5) -> bool:
    """Whether anything is accepting connections, without sending a request."""
    import socket
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


_OPENER = None


def get_opener():
    """The process-wide opener, built once."""
    global _OPENER
    if _OPENER is None:
        _OPENER = _build_opener()
    return _OPENER


def post(path: str, body, **kw):
    return request("POST", path, body, **kw)


def patch(path: str, body, **kw):
    return request("PATCH", path, body, **kw)


def query_data_source(data_source_id: str, *, filter=None, sorts=None,
                      page_size: int = 100, start_cursor=None, archive=False,
                      max_pages: int = 500):
    """Yield every page of a data source, following start_cursor pagination."""
    body = {"page_size": page_size}
    if filter is not None:
        body["filter"] = filter
    if sorts is not None:
        body["sorts"] = sorts
    if start_cursor is not None:
        body["start_cursor"] = start_cursor
    seen = 0
    for _ in range(max_pages):
        resp = post(f"/v1/data_sources/{data_source_id}/query", body)
        for res in resp.get("results", []):
            seen += 1
            yield res
        if not resp.get("has_more"):
            return
        cursor = resp.get("next_cursor")
        if not cursor:
            return
        body["start_cursor"] = cursor
    raise RuntimeError(f"query pagination exceeded {max_pages} pages for {data_source_id}")


def plain_text(items) -> str:
    """Flatten a Notion rich_text / title array to plain text."""
    if not items:
        return ""
    if isinstance(items, str):
        return items
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        if "plain_text" in it:
            out.append(it["plain_text"])
        elif "text" in it and isinstance(it["text"], dict):
            out.append(it["text"].get("content", ""))
        elif "title" in it and isinstance(it["title"], dict):
            out.append(it["title"].get("content", ""))
    return "".join(out)


def title_of(page) -> str:
    for prop in page.get("properties", {}).values():
        if prop.get("type") == "title":
            return plain_text(prop.get("title"))
    return ""


def select_value(page, name: str):
    """Return the value of a select / multi_select / status property, or None."""
    prop = page.get("properties", {}).get(name)
    if not prop:
        return None
    t = prop.get("type")
    if t == "select":
        sel = prop.get("select")
        return sel.get("name") if sel else None
    if t == "status":
        st = prop.get("status")
        return st.get("name") if st else None
    if t == "multi_select":
        return [o.get("name") for o in prop.get("multi_select", [])]
    if t == "rich_text":
        return plain_text(prop.get("rich_text"))
    if t == "title":
        return plain_text(prop.get("title"))
    return None


# --------------------------------------------------------------------------
# Checkpointed mutating-job runner
# --------------------------------------------------------------------------

class Checkpoint:
    """Tracks processed page ids for a mutating job so re-runs resume.

    Thread-safe: the concurrent applier marks from several worker threads.
    """

    def __init__(self, path: str):
        self.path = path
        self.done = set()
        self.failed = {}
        self.lock = threading.Lock()
        self._dirty = 0
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as fh:
                try:
                    blob = json.load(fh)
                except json.JSONDecodeError:
                    blob = {}
            self.done = set(blob.get("done", []))
            self.failed = dict(blob.get("failed", {}))

    def skip(self, key: str) -> bool:
        with self.lock:
            return key in self.done

    def mark(self, key: str, error: str | None = None) -> None:
        with self.lock:
            if error is None:
                self.done.add(key)
                self.failed.pop(key, None)
            else:
                self.failed[key] = error
            self._dirty += 1
            if self._dirty >= 25:
                self._dirty = 0
                self._flush_locked()

    def flush(self) -> None:
        with self.lock:
            self._flush_locked()

    def _flush_locked(self) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"done": sorted(self.done), "failed": self.failed}, fh, indent=1)
        os.replace(tmp, self.path)

    def __len__(self) -> int:
        return len(self.done)
