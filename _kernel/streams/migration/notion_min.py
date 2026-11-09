"""Minimal paced Notion client for the Life-OS Logbook migration.

Stdlib only. Reads the token from NOTION_TOKEN (the LifeOS integration token).
Paced to ~3 requests a second; backs off on 429 and honours Retry-After.
Data-source queries always send page_size (an empty body is rejected).
"""
import json
import os
import time
import urllib.error
import urllib.request

API = "https://api.notion.com/v1"
VERSION = "2025-09-03"
MIN_INTERVAL = 0.34

LOGBOOK = "a1769af1-3ab6-4f77-bbd0-57f920c62311"
STREAMS = "cdda13f1-515e-447d-8877-3b2d68dc07a4"
ATLAS = "581a7a3f-9068-4c8d-bd80-fce24ca83e21"
TRAJECTORY = "38dc18ce-5aab-80a9-8913-000b1ef8286a"
SYNTHESIS = "2acc18ce-5aab-80e8-984d-000b92fd6b9c"

_last = 0.0


def _call(method, path, body=None, retries=6):
    global _last
    token = os.environ.get("NOTION_TOKEN")
    if not token:
        raise SystemExit("Set NOTION_TOKEN to the LifeOS integration token.")
    data = json.dumps(body).encode() if body is not None else None
    for attempt in range(retries):
        wait = MIN_INTERVAL - (time.time() - _last)
        if wait > 0:
            time.sleep(wait)
        _last = time.time()
        req = urllib.request.Request(
            API + path, data=data, method=method,
            headers={"Authorization": f"Bearer {token}",
                     "Notion-Version": VERSION,
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(float(e.headers.get("Retry-After", "2")) + 0.5)
                continue
            if e.code >= 500 and attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            raise SystemExit(f"{method} {path} -> {e.code}: {e.read().decode()[:400]}")
    raise SystemExit(f"{method} {path}: out of retries")


def query_all(ds_id, filter_=None):
    out, cursor = [], None
    while True:
        body = {"page_size": 100}
        if filter_:
            body["filter"] = filter_
        if cursor:
            body["start_cursor"] = cursor
        res = _call("POST", f"/data_sources/{ds_id}/query", body)
        out += res["results"]
        if not res.get("has_more"):
            return out
        cursor = res["next_cursor"]


def get_schema(ds_id):
    return _call("GET", f"/data_sources/{ds_id}")["properties"]


def patch_page(page_id, properties):
    return _call("PATCH", f"/pages/{page_id}", {"properties": properties})


def blocks_text(page_id):
    """The page body as one plain-text string.

    Two rows are the same event only if their bodies match, so this is how a
    duplicate is told apart from a sibling that merely shares a title. Read
    only for rows that are already duplicate candidates.
    """
    out, cursor = [], None
    while True:
        path = f"/blocks/{page_id}/children?page_size=100"
        if cursor:
            path += f"&start_cursor={cursor}"
        res = _call("GET", path)
        out += res.get("results", [])
        if not res.get("has_more"):
            break
        cursor = res["next_cursor"]
    text = []
    for b in out:
        t = b.get(b.get("type", ""), {}) or {}
        for rt in t.get("rich_text", []) or []:
            text.append(rt.get("plain_text", ""))
        if b.get("type") == "child_page":
            text.append((b.get("child_page") or {}).get("title", ""))
    return " ".join(text).strip()


# ---- property readers -------------------------------------------------------
def title(p):
    return "".join(t["plain_text"] for t in p.get("title", []))


def rich(p):
    return "".join(t["plain_text"] for t in p.get("rich_text", []))


def select(p):
    s = p.get("select") or p.get("status")
    return s["name"] if s else None


def rel(p):
    return [r["id"] for r in p.get("relation", [])]


def date(p):
    return p.get("date")


def number(p):
    return p.get("number")


def rel_payload(ids):
    return {"relation": [{"id": i} for i in ids]}
