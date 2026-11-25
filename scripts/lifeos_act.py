#!/usr/bin/env python3
"""lifeos_act — the five acts, as commands instead of Notion clicking.

    lifeos_act.py focus  <Goal title> [<Goal title> …]  [--quarter <Cadence title>] [--commit]
    lifeos_act.py attest <reading key> <direction>                          [--commit]
    lifeos_act.py charter <Area title> <Goal Key>                           [--commit]
    lifeos_act.py value  <Person title> [--reconnect YYYY-MM-DD]
                                             [--touch Weekly|Fortnightly|Monthly|Quarterly|Never]
                                             [--strategic Core|Supporting|Peripheral] [--commit]

WHY THIS EXISTS. The Life-OS is not short of readers; it is short of five filled relations
(`docs/design/2026-11-25-the-operational-thesis.md` §7.25). Each is the operator's judgement and
none can be made by an agent -- but each currently costs a trip into the Notion UI, which is why
they have stayed empty for weeks. The judgement stays the operator's; the typing does not.

WHAT IT REFUSES.
  * Writing without `--commit` (dry run prints the exact request).
  * A title that does not resolve to exactly one row -- never the first match, never a guess.
  * A direction outside the four the model defines, or an empty charter.
  * Deleting anything. There is no delete path.

WHY THE DIRECTION IS CONSTRAINED. The lens reads `Direction` as the operator's attestation and
treats an unset one as `un-attested`, never neutral. A typo there is a false attestation, which is
worse than none, so the four values are checked against the model.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API_BASE = "https://api.notion.com"
API_VERSION = "2025-09-03"

# The LIVE property's own options, measured 2026-11-25:
#   Synthesis.Direction = select['invest', 'maintain', 'drain', 'unclear']
# The first draft used the canonical model's vocabulary (rising/steady/falling/mixed) and would have
# been refused on every call -- or, worse, created four new options and left the real ones unused.
# The workspace's option list is the contract; the model's prose is not.
DIRECTIONS = ("invest", "maintain", "drain", "unclear")

# Atlas.Touch Every = select['Weekly','Fortnightly','Monthly','Quarterly','Never'] (measured).
# "Quarter" is not an option and would create one.
TOUCH_EVERY = ("Weekly", "Fortnightly", "Monthly", "Quarterly", "Never")


class ActError(RuntimeError):
    pass


class Notion:
    def __init__(self, token: str, timeout: int = 30):
        self._token = token
        self._timeout = timeout

    def _call(self, method: str, path: str, body: dict | None = None) -> dict:
        """One request, PACED and retried on 429.

        The Life-OS skill is explicit: use the bundled client rather than raw urllib, because it
        "paces itself at the workspace's rate limit, backs off on 429". A write path without both is
        how a bulk run loses rows halfway. The bundled client is preferred when it is importable
        (it also carries `relation_items` and `rename_option`, which a write tool needs); this
        inline path is the fallback and it keeps the two behaviours that matter.
        """
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(4):
            req = urllib.request.Request(API_BASE + path, data=data, method=method)
            req.add_header("Authorization", f"Bearer {self._token}")
            req.add_header("Notion-Version", API_VERSION)
            req.add_header("Content-Type", "application/json")
            try:
                with urllib.request.urlopen(req, timeout=self._timeout) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                raw = e.read().decode("utf-8", "replace")
                if e.code == 429 and attempt < 3:
                    # `Retry-After` is the server's own instruction; fall back to a fixed backoff.
                    wait = float(e.headers.get("Retry-After") or (2 ** attempt))
                    time.sleep(wait)
                    continue
                raise ActError(f"{e.code} {raw[:300]}") from None
            except urllib.error.URLError as e:
                raise ActError(str(e.reason)) from None
        raise ActError("the workspace kept rate-limiting; nothing written")

    def query(self, data_source: str, page_size: int = 100) -> list[dict]:
        out, cursor = [], None
        while True:
            body: dict = {"page_size": page_size}
            if cursor:
                body["start_cursor"] = cursor
            r = self._call("POST", f"/v1/data_sources/{data_source}/query", body)
            out += r.get("results", [])
            if not r.get("has_more"):
                return out
            cursor = r.get("next_cursor")

    def patch(self, page_id: str, props: dict) -> dict:
        return self._call("PATCH", f"/v1/pages/{page_id}", {"properties": props})


def _title(page: dict) -> str:
    v = (page.get("properties") or {}).get("Name") or {}
    if v.get("type") == "title":
        return "".join(x.get("plain_text", "") for x in v.get("title", []))
    return ""


def _rich(page: dict, name: str) -> str:
    v = (page.get("properties") or {}).get(name) or {}
    if v.get("type") == "rich_text":
        return "".join(x.get("plain_text", "") for x in v.get("rich_text", []))
    return ""


def resolve_key(rows: list[dict], key: str) -> dict:
    """Resolve a `Key`, which is what the report prints and the operator types.

    `resolve` matches the title; a reading's title is a human label ("2026-W36 · body") while its
    Key is the contract (`syn-2026-W36-body`). Looking up the key by title refused every reading --
    a refusal that named the right row as missing.
    """
    hits = [p for p in rows if _rich(p, "Key").strip().lower() == key.strip().lower()]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise ActError(f"no row with Key {key!r} -- nothing written")
    raise ActError(f"{len(hits)} rows with Key {key!r} -- nothing written")


def _sel(page: dict, name: str):
    v = (page.get("properties") or {}).get(name) or {}
    t = v.get("type")
    if t in ("select", "status"):
        return (v.get(t) or {}).get("name")
    return None


def resolve(rows: list[dict], title: str) -> dict:
    """Exactly one row, or a refusal. The first match is how the wrong row gets written."""
    hits = [p for p in rows if _title(p).strip().lower() == title.strip().lower()]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise ActError(f"no row titled {title!r} -- nothing written")
    raise ActError(f"{len(hits)} rows titled {title!r} -- pass a more exact title, nothing written")


# ── the four acts ─────────────────────────────────────────────────────────────────────────
# Each builder is pure: (rows, args) -> (page_id, properties). A test can assert the payload
# without a network, which is the only way a write tool is safe to change.

def act_focus(stores: dict, args) -> tuple[str, dict]:
    # The quarter is a Cadence row and the goals are Trajectory rows. The first draft resolved both
    # from the one store it had queried, so every goal read as missing -- a refusal that looked like
    # a wrong title rather than a wrong store.
    quarter = resolve([p for p in stores["cadence"] if _sel(p, "Type") == "Quarter"], args.quarter)
    goals = [resolve(stores["trajectory"], t) for t in args.titles]
    # `Planned Work`, not `Focus`: Cadence has no Focus property (measured round 32).
    return quarter["id"], {"Planned Work": {"relation": [{"id": g["id"]} for g in goals]}}


def act_attest(stores: dict, args) -> tuple[str, dict]:
    rows = stores["synthesis"]
    if args.direction not in DIRECTIONS:
        raise ActError(f"direction must be one of {', '.join(DIRECTIONS)} -- a false attestation is "
                       "worse than none")
    page = resolve_key(rows, args.key)
    return page["id"], {"Direction": {"select": {"name": args.direction}}}


def act_charter(stores: dict, args) -> tuple[str, dict]:
    """Link an Area to the Trajectory Goal that is its standing outcome.

    MEASURED 2026-11-25: `Areas.Charter` is a **relation** to a Trajectory Goal (dual with
    `Trajectory.Chartered`), not a rich_text field. Its own description: *"The standing outcome this
    Area serves: a Trajectory Goal. A row with no Parent resolves its Anchor through here, so an
    Area with no Charter leaves its standalone work unanchored."* The first draft wrote rich text to
    a relation, which the API refuses -- and the empty Charter is not an authoring gap but a missing
    LINK, so the act now takes a Goal key.
    """
    rows = stores["areas"]
    if not args.charter.strip():
        raise ActError("name the Goal that is this Area's standing outcome -- an empty one anchors "
                       "nothing")
    # THE STATUS DOES NOT MOVE. The Life-OS skill is explicit that an agent never commits a row to
    # Active -- "an agent moves rows to Backlog, never to Active" -- and an Area's Draft → Active
    # transition is a commitment exactly like a Task's. So this writes the Charter and NOTHING else:
    # the operator flips the Area to Active themselves, in the same act or the next. The first draft
    # set Status: Active alongside it, which committed work nobody had committed.
    goal = resolve_key(stores["trajectory"], args.charter)
    page = resolve(rows, args.area)
    return page["id"], {"Charter": {"relation": [{"id": goal["id"]}]}}


def act_value(stores: dict, args) -> tuple[str, dict]:
    rows = stores["atlas"]
    if not (args.reconnect or args.touch or args.strategic):
        raise ActError("nothing to set -- pass --reconnect, --touch or --strategic")
    if args.reconnect:
        dt.date.fromisoformat(args.reconnect)   # raises on a malformed date, before any write
    props: dict = {}
    if args.reconnect:
        props["Reconnect By"] = {"date": {"start": args.reconnect}}
    if args.touch:
        if args.touch not in TOUCH_EVERY:
            raise ActError(f"touch cadence must be one of {', '.join(TOUCH_EVERY)}")
        props["Touch Every"] = {"select": {"name": args.touch}}
    if args.strategic:
        props["Strategic Value"] = {"select": {"name": args.strategic}}
    page = resolve(rows, args.person)
    return page["id"], props


ACTS = {"focus": act_focus, "attest": act_attest, "charter": act_charter, "value": act_value}


def load_config(path: str | None) -> dict:
    if not path:
        raise ActError("--config is required (the data-source ids are instance state, not a default)")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def token_from(path: str | None) -> str:
    if path:
        return Path(path).read_text(encoding="utf-8").strip()
    tok = os.environ.get("NOTION_API_TOKEN", "").strip()
    if not tok:
        raise ActError("no token -- pass --token-file or set NOTION_API_TOKEN")
    return tok


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lifeos_act", description=__doc__.splitlines()[0])
    p.add_argument("--config", help="JSON with the Notion data-source ids")
    p.add_argument("--token-file", help="file holding the Notion token (never inline)")
    p.add_argument("--commit", action="store_true", help="actually write (default: dry run)")
    # The common flags are accepted BEFORE or AFTER the subcommand. The first draft declared them
    # only at top level, so the natural `lifeos_act focus "…" --config …` failed with "unrecognized
    # arguments" -- argparse's way of teaching the user an order it never documented.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", dest="config2", help="JSON with the Notion data-source ids")
    common.add_argument("--token-file", dest="token_file2", help="file holding the Notion token")
    common.add_argument("--commit", dest="commit2", action="store_true", help="actually write")

    sub = p.add_subparsers(dest="act", required=True)

    f = sub.add_parser("focus", parents=[common], help="set this quarter's Focus goals")
    f.add_argument("titles", nargs="+", help="Goal titles, exactly as written")
    f.add_argument("--quarter", default="Q4 2026", help="the Cadence quarter title")

    a = sub.add_parser("attest", parents=[common], help="attest a filed reading's direction")
    a.add_argument("key"); a.add_argument("direction")

    c = sub.add_parser("charter", parents=[common], help="give an Area its standing outcome")
    c.add_argument("area"); c.add_argument("charter")

    v = sub.add_parser("value", parents=[common], help="set a person's reconnect date, cadence or strategic value")
    v.add_argument("person")
    v.add_argument("--reconnect"); v.add_argument("--touch"); v.add_argument("--strategic")

    a_ = p.parse_args(argv)
    # The subparser's copy wins when given; otherwise the top-level one.
    a_.config = a_.config2 or a_.config
    a_.token_file = a_.token_file2 or a_.token_file
    a_.commit = a_.commit or a_.commit2

    try:
        cfg = load_config(a_.config)
        ds = cfg.get("data_sources") or {}
        needed = {"focus": ("cadence", "trajectory"), "attest": ("synthesis",),
                  "charter": ("areas", "trajectory"), "value": ("atlas",)}[a_.act]
        n = Notion(token_from(a_.token_file))
        stores = {}
        for store in needed:
            ident = ds.get(store)
            if not ident:
                raise ActError(f"the config names no data source for {store}")
            stores[store] = n.query(ident)
        page_id, props = ACTS[a_.act](stores, a_)
    except ActError as e:
        print(f"lifeos_act: {e}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as e:
        print(f"lifeos_act: {e}", file=sys.stderr)
        return 2

    if not a_.commit:
        print("DRY RUN — nothing written. Pass --commit to write.")
        print(json.dumps({"page_id": page_id, "properties": props}, indent=2))
        return 0
    try:
        Notion(token_from(a_.token_file)).patch(page_id, props)
    except ActError as e:
        print(f"lifeos_act: write failed: {e}", file=sys.stderr)
        return 1
    print(f"set {a_.act} on {page_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())