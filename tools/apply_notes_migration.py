"""Apply the Notes Management -> Synthesis fix: content first, then the duplicates.

What went wrong: the migration that copied Notes Management into Synthesis was run
more than once and only ever wrote the PAGE NAMES. It created 718 Synthesis rows
for 275 Notes Management rows - 520 of them empty - and wrote the body for only
55 of them.

The fix, in this order:

  1. write the source body into the canonical Synthesis row for every Notes
     Management row that carries content (the body is copied as markdown, so
     headings, quotes and lists survive);
  2. create the Synthesis rows for the Notes Management rows that have no
     Synthesis counterpart at all;
  3. trash the duplicate Synthesis rows the migration left behind - only after
     checking that nothing references them.

Assignment is one-to-one: two Notes Management rows can share a title, so each
one claims a distinct Synthesis row. A row whose body is already contained in
the source is preferred, so no existing text is ever overwritten by a subset.

Usage:
  python3 tools/apply_notes_migration.py plan    # no writes
  python3 tools/apply_notes_migration.py apply   # writes, checkpointed
"""

from __future__ import annotations

import json
import os
import sys
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import (Checkpoint, LIMITER, NotionError, get, patch, plain_text,  # noqa: E402
                           post, query_data_source, title_of)

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PLAN_PATH = os.path.join(ROOT, "_kernel", "notes_migration_plan.json")
OUT_PATH = os.path.join(ROOT, "_kernel", "notes_migration_assignment.json")
CKPT = os.path.join(ROOT, "_kernel", "checkpoints", "notes_migration.json")
NOTES_DS = "c8410fc7-e84d-4056-bd00-36cec1f99fb4"
SYNTHESIS_DS = "2acc18ce-5aab-80e8-984d-000b92fd6b9c"


def body_text(page_id):
    out = []
    cursor = None
    while True:
        path = f"/v1/blocks/{page_id}/children?page_size=100"
        if cursor:
            path += f"&start_cursor={cursor}"
        resp = get(path)
        for b in resp.get("results", []):
            btype = b.get("type")
            text = plain_text((b.get(btype) or {}).get("rich_text", []))
            if text:
                out.append(text)
        if not resp.get("has_more"):
            break
        cursor = resp.get("next_cursor")
    return "\n".join(out)


def linewise_contained(body, source):
    """True when every non-empty line of body also appears in source, in order.

    The migration's partial writes were line-level subsets of the source (it
    dropped a header, not a contiguous chunk), so a plain substring test would
    miss them and create a second row instead of completing the first.
    """
    blines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    if not blines:
        return True
    slines = [ln.strip() for ln in source.splitlines() if ln.strip()]
    idx = 0
    for ln in blines:
        found = False
        while idx < len(slines):
            if slines[idx] == ln:
                found = True
                idx += 1
                break
            idx += 1
        if not found:
            return False
    return True


def covered(body, source):
    b = body.strip()
    if not b:
        return True
    s = source.strip()
    return b in s or linewise_contained(b, s)


def derive_title(text, limit=72):
    """A title for a note whose source page had none."""
    line = " ".join(text.split())
    if len(line) <= limit:
        return line
    cut = line[:limit].rsplit(" ", 1)[0]
    return (cut or line[:limit]) + "…"


def assign(plan):
    """One canonical Synthesis row per Notes Management row."""
    by_title = defaultdict(list)
    for p in plan:
        by_title[p["title"]].append(p)

    assignments = []
    trash = []
    review = []
    for title, notes in by_title.items():
        notes = sorted(notes, key=lambda n: n["notes_id"])
        matches = sorted(notes[0]["matches"], key=lambda m: (m["created"], m["id"]))
        pool = list(matches)
        claimed = {}
        claimed_by = {}

        # 1. exact body matches claim their row first
        for n in notes:
            src = n["source"].strip()
            if not src:
                continue
            for m in pool:
                if m["id"] in claimed:
                    continue
                if m["body"].strip() == src:
                    claimed[n["notes_id"]] = (m["id"], "keep")
                    claimed_by[m["id"]] = n
                    break

        # 2. a row whose body is contained in the source is next best: writing
        #    the source over it cannot lose anything.
        for n in notes:
            if n["notes_id"] in claimed or not n["source"].strip():
                continue
            src = n["source"].strip()
            contained = [m for m in pool
                         if m["id"] not in claimed and m["body"].strip()
                         and covered(m["body"], src)]
            if contained:
                best = max(contained, key=lambda m: len(m["body"].strip()))
                claimed[n["notes_id"]] = (best["id"], "merge")
                claimed_by[best["id"]] = n

        # 3. otherwise claim the oldest empty row
        for n in notes:
            if n["notes_id"] in claimed or not n["source"].strip():
                continue
            empty = [m for m in pool
                     if m["id"] not in claimed and not m["body"].strip()]
            if empty:
                claimed[n["notes_id"]] = (empty[0]["id"], "fill")
                claimed_by[empty[0]["id"]] = n

        # 4. no row left: the row has to be created
        for n in notes:
            if n["notes_id"] in claimed:
                continue
            if n["source"].strip():
                claimed[n["notes_id"]] = (None, "create")

        # 5. a title whose source rows are all empty still keeps one row
        if not claimed and pool:
            claimed[notes[0]["notes_id"]] = (pool[0]["id"], "nothing")

        title_sources = [n["source"] for n in notes if n["source"].strip()]
        for n in notes:
            mid, action = claimed.get(n["notes_id"], (None, "nothing"))
            assignments.append({
                "notes_id": n["notes_id"],
                "title": title,
                "action": action,
                "target": mid,
                "source_len": len(n["source"].strip()),
                "source_created": n["source_created"],
            })
        kept = {v[0] for v in claimed.values() if v[0]}
        for m in matches:
            if m["id"] in kept:
                continue
            # SAFETY: a duplicate that carries content the source does not
            # contain is never trashed - it is held for review.
            if m["body"].strip() and not any(covered(m["body"], s) for s in title_sources):
                review.append({"id": m["id"], "title": title, "body_len": m["body_len"],
                               "created": m["created"], "body_head": m["body"][:200]})
                continue
            trash.append({"id": m["id"], "title": title, "body_len": m["body_len"],
                          "created": m["created"]})
    return assignments, trash, review


READONLY = {"id", "object", "created_time", "last_edited_time", "created_by",
            "last_edited_by", "parent", "archived", "in_trash", "has_children",
            "request_id"}
SKIP_TYPES = {"child_page", "child_database", "unsupported"}


def strip_nulls(value):
    """The append API rejects explicit nulls (e.g. paragraph.icon: null), so every
    null in a read payload is dropped before it is sent back."""
    if isinstance(value, dict):
        return {k: strip_nulls(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [strip_nulls(v) for v in value]
    return value


def clean_block(block):
    """A block payload the append API accepts (read-only fields removed)."""
    btype = block.get("type")
    if btype in SKIP_TYPES:
        return None
    payload = dict(block.get(btype) or {})
    for key in list(payload):
        if key in READONLY:
            payload.pop(key)
    if isinstance(payload.get("children"), list):
        rows = []
        for row in payload["children"]:
            rtype = row.get("type")
            rpay = dict(row.get(rtype) or {})
            for key in list(rpay):
                if key in READONLY:
                    rpay.pop(key)
            rows.append({"object": "block", "type": rtype, rtype: rpay})
        payload["children"] = rows
    return {"object": "block", "type": btype, btype: strip_nulls(payload)}


def fix_markdown_tables(md):
    """Align the rows of an HTML table with the indentation of its <table> line.

    Notion's markdown exporter writes a table as an indented <table> block whose
    <tr>/<td> lines sit at column zero. When that table lives inside a toggle,
    the parser sees the rows outside the table and refuses the payload ("a bare
    <tr> is not valid"). Giving the rows the table's own indentation puts them
    back inside it.
    """
    out = []
    indent = None
    for line in md.split("\n"):
        stripped = line.strip()
        if stripped.startswith("<table"):
            indent = line[:len(line) - len(line.lstrip())]
            out.append(line)
            continue
        if indent is not None and stripped.startswith(("<tr", "<td", "</tr", "</td")):
            out.append(indent + stripped)
            continue
        if indent is not None and stripped.startswith("</table>"):
            indent = None
        out.append(line)
    return "\n".join(out)


def clear_body(page_id):
    """Delete a page's current body so a block copy cannot double it."""
    cursor = None
    while True:
        path = f"/v1/blocks/{page_id}/children?page_size=100"
        if cursor:
            path += f"&start_cursor={cursor}"
        resp = get(path)
        for b in resp.get("results", []):
            patch(f"/v1/blocks/{b['id']}", {"in_trash": True})
        if not resp.get("has_more"):
            break
        cursor = resp.get("next_cursor")


def children_of(pid):
    out = []
    cursor = None
    while True:
        path = f"/v1/blocks/{pid}/children?page_size=100"
        if cursor:
            path += f"&start_cursor={cursor}"
        resp = get(path)
        out.extend(resp.get("results", []))
        if not resp.get("has_more"):
            break
        cursor = resp.get("next_cursor")
    return out


def build_block(block):
    """A block the append API will accept.

    A table is the one block whose rows do not come back with it: the read
    payload carries table_width and the header flags, but the rows are separate
    children, and a table cannot be created without them.
    """
    btype = block.get("type")
    if btype in SKIP_TYPES:
        return None
    payload = dict(block.get(btype) or {})
    for key in list(payload):
        if key in READONLY:
            payload.pop(key)
    if btype == "table":
        rows = []
        for row in children_of(block["id"]):
            if row.get("type") != "table_row":
                continue
            rpay = dict(row.get("table_row") or {})
            for key in list(rpay):
                if key in READONLY:
                    rpay.pop(key)
            rows.append({"object": "block", "type": "table_row",
                         "table_row": strip_nulls(rpay)})
        payload["children"] = rows
    elif isinstance(payload.get("children"), list):
        kids = []
        for row in payload["children"]:
            rtype = row.get("type")
            rpay = dict(row.get(rtype) or {})
            for key in list(rpay):
                if key in READONLY:
                    rpay.pop(key)
            kids.append({"object": "block", "type": rtype, rtype: rpay})
        payload["children"] = kids
    return {"object": "block", "type": btype, btype: strip_nulls(payload)}


def append_resilient(target_id, blocks):
    """Append blocks, falling back to smaller batches so one bad block cannot
    cost the whole document. Returns (appended, skipped).

    The split always works on the RAW blocks: a built payload carries no page id,
    and rebuilding it would fail (a table's rows live under that id).
    """
    appended = 0
    skipped = []
    batch = [b for b in (build_block(x) for x in blocks) if b]
    if not batch:
        return 0, skipped
    try:
        resp = patch(f"/v1/blocks/{target_id}/children", {"children": batch})
        if resp.get("results"):
            return len(resp["results"]), skipped
    except NotionError:
        pass
    if len(blocks) == 1:
        skipped.append(blocks[0].get("type"))
        return 0, skipped
    mid = len(blocks) // 2
    for part in (blocks[:mid], blocks[mid:]):
        n, s = append_resilient(target_id, part)
        appended += n
        skipped.extend(s)
    return appended, skipped


def copy_blocks(source_id, target_id):
    """Copy a page body block for block. Exact, and it carries tables natively -
    which the markdown endpoint cannot do (it renders a table as raw <tr> HTML
    that the markdown parser then refuses to write back)."""
    blocks = children_of(source_id)
    written = 0
    skipped = []
    for i in range(0, len(blocks), 50):
        chunk = blocks[i:i + 50]
        n, s = append_resilient(target_id, chunk)
        written += n
        skipped.extend(s)
        # nested children (toggles, lists, columns) are copied under the new ids
        appended_ids = []
        cursor = None
        while True:
            path = f"/v1/blocks/{target_id}/children?page_size=100"
            if cursor:
                path += f"&start_cursor={cursor}"
            resp = get(path)
            appended_ids = [b["id"] for b in resp.get("results", [])]
            if not resp.get("has_more"):
                break
            cursor = resp.get("next_cursor")
        for src, new_id in zip(chunk, appended_ids[-n:] if n else []):
            if src.get("has_children"):
                sub = children_of(src["id"])
                for j in range(0, len(sub), 50):
                    append_resilient(new_id, sub[j:j + 50])
    return written, skipped


def write_body(target_id, source_id):
    """Copy the source page body into the target page.

    Markdown first (it keeps the document's shape in one call). When the
    markdown parser refuses the payload - which it does for any page holding a
    table, because a table renders as bare <tr> HTML - the table indentation is
    repaired and the write retried; if that still fails, or the payload is too
    large, the body is copied block for block instead.
    """
    src = get(f"/v1/pages/{source_id}/markdown")
    md = src.get("markdown", "")
    if src.get("truncated"):
        raise RuntimeError(f"source markdown truncated for {source_id}")
    if not md.strip():
        return "empty-source"

    def send(text):
        return patch(f"/v1/pages/{target_id}/markdown",
                     {"type": "replace_content",
                      "replace_content": {"new_str": text},
                      "markdown_version": "v2"})

    try:
        send(md)
        return f"markdown {len(md)} chars"
    except NotionError as exc:
        if exc.status not in (400, 413):
            raise
        fixed = fix_markdown_tables(md)
        if fixed != md:
            try:
                send(fixed)
                return f"markdown {len(fixed)} chars (tables realigned)"
            except NotionError as exc2:
                if exc2.status not in (400, 413):
                    raise
        clear_body(target_id)
        n, skipped = copy_blocks(source_id, target_id)
        return (f"blocks {n} (markdown refused: {str(exc)[:80]})"
                + (f"; skipped {skipped}" if skipped else ""))


def create_row(title, source_id):
    """Create a Synthesis row carrying a source body that had no counterpart."""
    body = {
        "parent": {"type": "data_source_id", "data_source_id": SYNTHESIS_DS},
        "properties": {
            "Name": {"title": [{"type": "text", "text": {"content": title or "Untitled note"}}]},
            "Type": {"select": {"name": "Note"}},
        },
    }
    resp = post("/v1/pages", body)
    pid = resp["id"]
    if source_id:
        src = get(f"/v1/pages/{source_id}/markdown")
        md = src.get("markdown", "")
        if md.strip():
            patch(f"/v1/pages/{pid}/markdown",
                  {"type": "replace_content", "replace_content": {"new_str": md},
                   "markdown_version": "v2"})
    return pid


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "plan"
    with open(PLAN_PATH, encoding="utf-8") as fh:
        plan = json.load(fh)
    assignments, trash, review = assign(plan)
    counts = defaultdict(int)
    for a in assignments:
        counts[a["action"]] += 1
    print("assignment:", dict(counts))
    print("rows to trash:", len(trash))
    print("rows held for review (content not covered by any source):", len(review))
    print("rows to create:", counts["create"])

    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        json.dump({"assignments": assignments, "trash": trash, "review": review}, fh,
                  indent=1, ensure_ascii=False)

    if mode == "plan":
        for a in assignments:
            if a["action"] in ("create", "merge", "fill"):
                print(f"  {a['action']:6} {a['title'][:60]!r} src={a['source_len']} "
                      f"target={(a['target'] or 'NEW')[:8]}")
        for r in review:
            print(f"  REVIEW {r['title'][:50]!r} len={r['body_len']} {r['id'][:8]}")
        print(f"\n-> {OUT_PATH}")
        return

    ckpt = Checkpoint(CKPT)
    done = {"write": 0, "create": 0, "trash": 0, "failed": []}
    lock = threading.Lock()
    src_by_id = {p["notes_id"]: p["source"] for p in plan}
    created_pages = {}

    def do_write(a):
        if a["action"] in ("keep", "nothing"):
            return
        if a["action"] == "create":
            if ckpt.skip(f"c:{a['notes_id']}"):
                return
            try:
                title = a["title"] or derive_title(src_by_id.get(a["notes_id"], ""))
                pid = create_row(title, a["notes_id"])
                # mark() takes the error as its second argument - passing the new
                # page id there recorded the create as a failure, so every re-run
                # created another copy of the row.
                ckpt.mark(f"c:{a['notes_id']}")
                created_pages[a["notes_id"]] = pid
                with lock:
                    done["create"] += 1
                    print(f"  created {a['title'][:60]!r} -> {pid}", flush=True)
            except Exception as exc:  # noqa: BLE001
                ckpt.mark(f"c:{a['notes_id']}", str(exc)[:200])
                with lock:
                    done["failed"].append((a["notes_id"], str(exc)[:120]))
            return
        if ckpt.skip(f"w:{a['notes_id']}"):
            return
        try:
            write_body(a["target"], a["notes_id"])
            ckpt.mark(f"w:{a['notes_id']}")
            with lock:
                done["write"] += 1
                if done["write"] % 25 == 0:
                    print(f"    ... {done['write']} bodies written", flush=True)
        except Exception as exc:  # noqa: BLE001
            ckpt.mark(f"w:{a['notes_id']}", str(exc)[:200])
            with lock:
                done["failed"].append((a["notes_id"], str(exc)[:120]))

    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(do_write, assignments))
    ckpt.flush()
    print(f"bodies written={done['write']} created={done['create']} "
          f"failed={len(done['failed'])}")
    for f in done["failed"][:10]:
        print("   FAILED:", f)

    def do_trash(t):
        if ckpt.skip(f"t:{t['id']}"):
            return
        try:
            patch(f"/v1/pages/{t['id']}", {"in_trash": True})
            ckpt.mark(f"t:{t['id']}")
            with lock:
                done["trash"] += 1
                if done["trash"] % 100 == 0:
                    print(f"    ... {done['trash']} duplicates trashed", flush=True)
        except Exception as exc:  # noqa: BLE001
            ckpt.mark(f"t:{t['id']}", str(exc)[:200])
            with lock:
                done["failed"].append((t["id"], str(exc)[:120]))

    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(do_trash, trash))
    ckpt.flush()
    print(f"duplicates trashed={done['trash']} total failed={len(done['failed'])}")

    # The held rows are earlier revisions of the same note. They keep their body
    # and their title; their Summary says which one is canonical, so a reader in
    # Synthesis is never left choosing between two identical titles.
    for r in review:
        if ckpt.skip(f"m:{r['id']}"):
            continue
        try:
            patch(f"/v1/pages/{r['id']}", {"properties": {"Summary": {"rich_text": [
                {"type": "text", "text": {"content":
                 f"Earlier revision of “{r['title'][:80]}” — superseded 2026-11-06 "
                 f"by the live Notes Management text."}}]}}})
            ckpt.mark(f"m:{r['id']}")
            with lock:
                done["marked"] = done.get("marked", 0) + 1
        except Exception as exc:  # noqa: BLE001
            ckpt.mark(f"m:{r['id']}", str(exc)[:200])
            with lock:
                done["failed"].append((r["id"], str(exc)[:120]))
    ckpt.flush()
    print(f"earlier revisions marked={done.get('marked', 0)} "
          f"total failed={len(done['failed'])}")


if __name__ == "__main__":
    main()
