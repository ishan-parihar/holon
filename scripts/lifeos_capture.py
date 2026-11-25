#!/usr/bin/env python3
"""lifeos_capture — put a row in a queue, with the two fields the protocol allows and no more.

    lifeos_capture.py --init-config --lifeos-client <path>   # write the config from the client
    lifeos_capture.py intention "Build the thing" [--due 2026-12-01] [--body "…"] [--commit]
    lifeos_capture.py event     "Slept eight hours"   [--body "…"] [--commit]

WHY THIS EXISTS. The capture protocol in the Skills database is explicit and short — *capture must
be cheap; anything that costs a third field gets skipped, and a skipped capture is a lost
intention* — and it was only ever prose. This is the invocation.

WHAT IT REFUSES, because the protocol does:
  * `--type`, `--area`, `--parent`, `--priority` at capture time. Picking the type before the
    intention is shaped is what files rows under the wrong kind; a captured row has no Type, no
    Area, no Parent and no Anchor, and that is what the queue means.
  * writing without `--commit`. The default is a dry run that prints the exact request, so a typo
    costs nothing. A capture tool that writes on a typo is a tool that loses intentions.
  * deleting anything, ever. A duplicate is `Void`, keeping the earliest (the enrichment step's
    rule, not this one's).

WHY `Status` IS ALWAYS EXPLICIT. The workspace's default option is still `Active`, and an agent
that leaves `Status` alone creates a row that skips the queue every other step reads from. So the
status is a required argument to the payload, never an omission.
"""

from __future__ import annotations

import re

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path
import urllib.error
import urllib.request

API_BASE = "https://api.notion.com"
API_VERSION = "2025-09-03"

# The protocol's own words, kept beside the code that enforces them.
CAPTURE_FORBIDDEN = ("type", "area", "parent", "priority", "anchor")


class CaptureError(RuntimeError):
    pass


class Notion:
    """A minimal write client. Only `create` is implemented — this tool has no other use."""

    def __init__(self, token: str, timeout: int = 30):
        self._token = token
        self._timeout = timeout

    def create(self, payload: dict) -> dict:
        req = urllib.request.Request(API_BASE + "/v1/pages", data=json.dumps(payload).encode(),
                                     method="POST")
        req.add_header("Authorization", f"Bearer {self._token}")
        req.add_header("Notion-Version", API_VERSION)
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            raise CaptureError(f"{e.code} {e.read().decode('utf-8', 'replace')[:300]}") from None
        except urllib.error.URLError as e:
            raise CaptureError(str(e.reason)) from None


def build(kind: str, name: str, body: str, due: str | None, data_source: str) -> dict:
    """The exact request. A pure function, so a test can assert on it without a network."""
    if kind not in ("intention", "event"):
        raise CaptureError(f"unknown kind {kind!r}")
    if not name.strip():
        raise CaptureError("a capture needs a name — an empty row is a lost intention with extra steps")
    if kind == "event" and due:
        raise CaptureError("an event has no Due date; it happened at a time, which `Date` owns")

    props: dict = {"Name": {"title": [{"text": {"content": name}}]}}
    if kind == "intention":
        # Step 2 of the protocol: explicit, because the default option is Active.
        props["Status"] = {"status": {"name": "Inbox"}}
        if due:
            props["Due"] = {"date": {"start": due}}
    else:
        props["Status"] = {"status": {"name": "Captured"}}
        props["Date"] = {"date": {"start": dt.date.today().isoformat()}}

    children = [{"object": "block", "type": "paragraph",
                 "paragraph": {"rich_text": [{"text": {"content": body}}]}}] if body else []
    payload: dict = {"parent": {"data_source_id": data_source}, "properties": props}
    if children:
        payload["children"] = children
    return payload


def init_config(lifeos_client: str | None) -> tuple[bool, str]:
    """Write a config from the operator's own Life-OS client, so capture needs no hand-copied ids.

    The eight data-source ids are INSTANCE state and the repo law forbids them. The operator already
    has them, in the Life-OS skill's `lifeos_client.py`; `--init-config` reads that file and writes a
    config, so the number of things to remember is one command rather than eight uuids.

    Returns (wrote, path-or-reason). It never invents an id: a store the client does not name is left
    out of the config, and the capture tool then refuses that kind by name rather than guessing.
    """
    import ast
    import json

    src = Path(lifeos_client) if lifeos_client else None
    if src is None or not src.is_file():
        return False, f"no lifeos_client.py at {src!r} — pass --lifeos-client <path>"
    try:
        tree = ast.parse(src.read_text(encoding="utf-8"))
    except SyntaxError as e:
        return False, f"that file does not parse: {e}"

    names: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values):
                if isinstance(k, ast.Constant) and isinstance(v, ast.Constant) and isinstance(v.value, str):
                    if re.fullmatch(r"[0-9a-f-]{36}", v.value.strip()):
                        names.setdefault(str(k.value), v.value.strip())
    if not names:
        return False, "no data-source ids found in that file"

    # The capture tool's own key names, matched from the client's. Anything it cannot match is
    # omitted rather than guessed — the tool then refuses that kind by name.
    # The client names stores in Title case ("Trajectory", "Logbook"); the tool reads lower case.
    # The first draft wrote the client's spelling verbatim, so a generated config matched nothing --
    # a bootstrap that produces a config the tool cannot read is worse than no bootstrap.
    names = {k.lower(): v for k, v in names.items()}
    dest = Path(".lifeos-config.json")
    dest.write_text(json.dumps({"data_sources": names}, indent=2), encoding="utf-8")
    return True, str(dest)


def load_config(path: str | None) -> dict:
    if not path:
        raise CaptureError("--config is required (the data-source ids are instance state, not a default)")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def token_from(path: str | None) -> str:
    if path:
        with open(path, encoding="utf-8") as fh:
            return fh.read().strip()
    tok = os.environ.get("NOTION_API_TOKEN", "").strip()
    if not tok:
        raise CaptureError("no token — pass --token-file or set NOTION_API_TOKEN")
    return tok


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lifeos_capture", description=__doc__.splitlines()[0])
    p.add_argument("--init-config", action="store_true",
                   help="write .lifeos-config.json from the operator's Life-OS client (instance "
                        "state is never hand-copied into this repo)")
    p.add_argument("--lifeos-client", help="path to the Life-OS skill's lifeos_client.py")
    # Not required: `--init-config` is a top-level action with no subcommand. The first draft left
    # it required, so the one command that bootstraps the config could not run without a config.
    sub = p.add_subparsers(dest="cmd")
    for kind, help_text in (("intention", "a Trajectory row in Inbox (Name, optional Due)"),
                            ("event", "a Logbook row Captured (Name, optional body)")):
        s = sub.add_parser(kind, help=help_text)
        s.add_argument("name")
        s.add_argument("--body", default="")
        s.add_argument("--due", help="intention only: an existing date, never a guess")
        s.add_argument("--config", help="JSON with the data-source ids")
        s.add_argument("--token-file", help="file holding the Notion token (never inline)")
        s.add_argument("--commit", action="store_true", help="actually write (default: dry run)")
        # The protocol forbids these at capture. They are declared so the refusal is explicit
        # rather than an argparse error about an unknown flag.
        for f in CAPTURE_FORBIDDEN:
            s.add_argument(f"--{f}", default=None, help=argparse.SUPPRESS)
    a = p.parse_args(argv)

    if a.init_config:
        wrote, where = init_config(a.lifeos_client)
        print(f"wrote {where}" if wrote else f"lifeos_capture: {where}")
        return 0 if wrote else 2
    if not a.cmd:
        p.error("a subcommand is required (intention | event), or --init-config")

    try:
        for f in CAPTURE_FORBIDDEN:
            if getattr(a, f, None):
                raise CaptureError(
                    f"--{f} is not settable at capture: a captured row has no {f} until it is "
                    "shaped, and picking it now is what files rows under the wrong kind")
        cfg = load_config(a.config)
        # An intention is a Trajectory row; an event is a Logbook row. The config keys are the
        # store names, not the command names — the first draft looked up "event" and found nothing.
        key = {"intention": "trajectory", "event": "logbook"}[a.cmd]
        store = {k.lower(): v for k, v in (cfg.get("data_sources") or {}).items()}
        ds = store.get(key)
        if not ds:
            raise CaptureError(f"the config names no data source for {a.cmd}")
        payload = build(a.cmd, a.name, a.body, a.due, ds)
    except CaptureError as e:
        print(f"lifeos_capture: {e}", file=sys.stderr)
        return 2

    if not a.commit:
        print("DRY RUN — nothing written. Pass --commit to write.")
        print(json.dumps(payload, indent=2))
        return 0

    try:
        page = Notion(token_from(a.token_file)).create(payload)
    except CaptureError as e:
        print(f"lifeos_capture: write failed: {e}", file=sys.stderr)
        return 1
    print(f"captured {page.get('id')} · {a.name!r} → "
          f"{'Inbox' if a.cmd == 'intention' else 'Captured'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())