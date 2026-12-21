#!/usr/bin/env python3
"""Holon ⇄ Telegram: the Chair's phone as a control surface (docs/design/2026-10-23).

Two directions, one process, and it holds the Chair's key seat:

  **out.** the kernel's heartbeat shells `[notify] command` with `{message}` and
  `{digest_json}` substituted. This is that command: it renders the digest as a Telegram
  message with one inline button per row, so a Chair reads "what needs me" and presses it
  instead of answering a wall of hashes.

  **in.** a `getUpdates` long-poll loop answers slash commands and `callback_query`
  button presses. There is **no new auth in here**: an inbound update is offered to the
  kernel's own `holon chair-check <telegram:id>`, and the actor gate is enforced where the
  command RUNS (`security.principal()` on the process, which is this process — outside
  every sandbox, holding the Chair key).

Law 2 is why none of this lives under `holon/`: Telegram is a harness, and the kernel
names no harness. This adapter is to the kernel what `adapters/notion/` is — a sibling
that speaks a platform and knows nothing about Holon's internals beyond its CLI.

## Why a placeholder bot, and the one thing only you can do

A Telegram bot **cannot start a conversation** with a human: `getUpdates` returns nothing
until you send it `/start` once. The token below is a placeholder (`<bot-token>` from
`telegram.json`), so this file is complete and tested against a FAKE api (see
`adapters/telegram/README.md`) long before any token exists. When you create a bot with
@BotFather and put its token in `telegram.json`, send `/start` to it once and the surface
is live — with no code change.

## What you can do with it

| You press | The kernel runs | What you get |
|---|---|---|
| `/status` | `holon status` | how the organisation is: work, stages, what awaits you |
| `/board` | `holon task list --stages --status ready` | the ready stages, grouped, with a button each |
| `/approvals` | `holon plan queue` | every plan awaiting your yes/no, with **Approve** and **Reject** buttons |
| `/authority` | `holon plan queue` + `dept roles` + `charter authority` | **why the queue does not move**: how many only you can sign, the grade ceiling that causes it, and the departments whose slots nobody fills |
| `/window` | `holon window --hours N` | what happened in the last N hours: runs, refusals and why |
| `/agents` | `holon emp list` | who can hold a conversation; each opens its own thread |
| **in a thread**, `/as <employee>` | `holon topic bind` / `unbind` | point THIS thread at another agent; both sides of the mapping move |
| **in a thread**, any sentence | the agent's ACP session | that agent answers, in the thread, with the tools its roles allow |
| **in a thread**, `/stop` | the thread's sessions are dropped | the next sentence starts a new session; a turn already running is not interrupted |
| `/digest` | `holon --json notify`-shaped rows | what needs you now, with a button per row |
| `/msg <id> <text>` | `holon msg reply <id> <text>` | an answer to a body that asked |
| `/board`, then a row's **Show** | `holon task show <id>` | that one row in full |
| an **Approve** button | `holon plan approve <id>` | the plan is approved; the message edits to say so |
| a **Reply** button on a question | a two-step prompt, then `holon msg reply` | your answer reaches the body that asked |

### Modals: there is no such thing in Telegram, and here is the honest equivalent

There are no modal dialogs in the Bot API. There is `answerCallbackQuery` with
`text` (a 200-character toast), and there is `editMessageText` (the message rewrites
itself in place). Those two are equivalent to a modal for everything this surface does:
a press toasts "approve this? tap again to confirm" and the second press does it, which
is the second gate a destructive action needs (finding R4 in the
2026-10-24 red-team audit) and it is the reason EVERY mutating action takes two taps.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import threading
import time
import tomllib
from pathlib import Path

# ── make this runnable from ANY working directory ────────────────────────────
# This file is a script inside the checkout, not an installed module: when it runs as
# `python3 <path>/holon_telegram.py`, sys.path[0] is the adapter's own directory, so
# `import holon` fails unless the caller happens to set PYTHONPATH. It runs from two places
# that do not -- a systemd unit and the kernel's own `[notify]` subprocess -- and both
# failed with ModuleNotFoundError until this bootstrap existed. The checkout root is two
# levels up (adapters/telegram/ -> adapters/ -> root); it is added only if import fails, so
# an installed package and a test that already has the path are unaffected.
try:
    from holon.core import vocab
except ModuleNotFoundError:                                   # pragma: no cover
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from holon.core import vocab

# The renderer is a sibling module, and it is imported by PATH rather than by name. A plain
# `import render` works only when this file is run as a script (sys.path[0] is then the
# adapter directory); it fails the moment anything imports this file as a module -- which is
# exactly what the tests do, and what a future `holon adapter` entry point would. Loading the
# file next to this one needs no path at all.
def _load_renderer():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "holon_telegram_render", Path(__file__).resolve().parent / "render.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_gov():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "holon_telegram_gov", Path(__file__).resolve().parent / "governance_alerts.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_render = _load_renderer()
_gov = _load_gov()

# The conversation primitives are a sibling module, loaded by PATH for the same reason the
# renderer is: this file is imported as a module by the tests, and `import threads` would only
# work in the script case. T-3's three mechanisms live there -- the key, the AD-007 binding book,
# the per-conversation turn lease.
def _load_threads():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "holon_telegram_threads", Path(__file__).resolve().parent / "threads.py")
    module = importlib.util.module_from_spec(spec)
    # `sys.modules` must hold it BEFORE exec: a `@dataclass` resolves its annotations through
    # `cls.__module__`, and an unregistered module reads back as None. The renderer needs no
    # registration because it declares no dataclass; `threads.py` declares two.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_threads = _load_threads()


def _load_answers():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "holon_telegram_answers", Path(__file__).resolve().parent / "answers.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_answers = _load_answers()


def _load_acp():
    """The ACP client module, by path like its three siblings.

    A relative import needs a package context and this file has two others: run directly as the
    unit's ExecStart, and imported top-level by the tests. The path form works in all three.
    """
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "holon_telegram_acp", Path(__file__).resolve().parent / "acp_client.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

# Telegram's API is IPv4-only FROM HOSTS LIKE THIS ONE. The Wi-Fi router advertises an
# IPv6 default route (RA) the ISP does not carry: getaddrinfo returns the AAAA record
# first, the SYN leaves and never comes back, and urlopen's connect sits in SYN-SENT until
# its timeout. Measured 2026-11-20: the serve spent every poll cycle waiting out a 30 s
# IPv6 connect, so its sends (including the two-tap confirmations) failed or arrived
# minutes late while the process read "active" and the offset never moved -- taps went
# unanswered with no trace anywhere. Filter to IPv4 here: this adapter's whole job is
# speaking to one API, and the holon CLI subprocess it spawns makes no network calls of
# its own.
import socket as _socket
_orig_getaddrinfo = _socket.getaddrinfo


def _ipv4_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    return _orig_getaddrinfo(host, port, _socket.AF_INET, type, proto, flags)


_socket.getaddrinfo = _ipv4_getaddrinfo

# The distribution the adapter serves, resolved from where it was installed rather than
# pinned: an adapter that named a checkout would die when the checkout moved, which is
# the 2026-10-21 rule applied to a second place. `PYTHONPATH=<dist>` is how the kernel's
# own launcher is meant to be imported from anywhere.
HERE = Path(__file__).resolve().parent
# Runtime state (the poll offset) lives in the INSTANCE, never in this tracked checkout.
#
# THE NAME CARRIES THE BOT, BECAUSE TWO SURFACES SHARE ONE INSTANCE. `OFFSET` and `HEARTBEAT`
# were `$HOLON_HOME/<name>` with no per-surface component, so the dashboard and the
# conversational bot would advance ONE cursor between them -- each skipping the other's updates --
# and `probe` would report one pulse for two processes. The stem is the bot's own id, read from
# the token (`<bot_id>:<secret>`), so telling two surfaces apart needs no network call and a
# rotated token moves the state with it. `state_paths` is the only place that builds a name.
# A pulse written every poll, so "is anything consuming this inbox?" is answerable without
# asking systemd. Measured 2026-11-23: both pollers had been dead 43 hours with the unit's last
# journal line reading like a clean stop, and `systemctl is-active` could not tell a running
# loop from a wedged one. The probe reads this file; its AGE is the finding. The path itself is
# built per surface by `state_paths`, because a constant would name one surface for both.
# The two surfaces. A surface is STATED on the command line, never inferred from the token: the
# dashboard must not answer sentences (the operator's ruling), and that is only true if the
# process knows which one it is. A default is a claim nobody made.
SURFACES = ("dashboard", "conversational")


def check_surface(value: str) -> str:
    """The surface name, or a refusal. Pure, so a typo is testable without a poll loop."""
    v = (value or "").strip().lower()
    if v not in SURFACES:
        raise ValueError(f"surface must be one of {', '.join(SURFACES)}; got {value!r}")
    return v


def bot_id_of(token: str) -> str:
    """The bot's own user id, from the token's `<bot_id>:<secret>` prefix.

    No `getMe` call: the id is already in the credential, and a state path that needs the
    network to be computed is a state path that fails when the network does.
    """
    return (token or "").split(":", 1)[0].strip() if ":" in (token or "") else ""


# Phase 16A: the six per-surface state files (offset, heartbeat, pending cursor) moved out of
# `$HOLON_HOME` root into `var/telegram/` so the instance root stops accumulating clutter. The
# resolution order is: an explicit `--state-dir` (the service.toml manifests pass
# `$HOLON_HOME/var/telegram`), then `var/telegram/` when it exists and NO state files remain at
# the root — the root stays authoritative while old files exist, so a live cursor is never
# stranded — and `$HOLON_HOME` itself otherwise, the pre-16A layout unchanged.
_STATE_DIR: str | None = None


def _is_state_file(name: str) -> bool:
    return (name == "telegram-offset"
            or name.endswith(("-offset", "-heartbeat", "-offset-pending")))


def state_root(home: str, state_dir: str | None = None) -> Path:
    """The directory a surface's offset/heartbeat/pending files live in."""
    h = Path(home).expanduser()
    explicit = state_dir or _STATE_DIR
    if explicit:
        return Path(explicit).expanduser()
    var = h / "var" / "telegram"
    if var.is_dir() and not any(p.name.startswith("telegram-") and _is_state_file(p.name)
                                for p in h.iterdir() if p.is_file()):
        return var
    return h


def _migrate_state_files(home: Path, root: Path) -> None:
    """One-time tidy: move `telegram-*` state files from the home root into `root`
    (var/telegram or an explicit --state-dir), never overwriting a file already there.
    Config (`telegram.json`) is NOT a state file and never moves."""
    if root == home:
        return
    try:
        root.mkdir(parents=True, exist_ok=True)
        for p in home.iterdir():
            if p.is_file() and _is_state_file(p.name):
                dest = root / p.name
                if not dest.exists():
                    os.replace(p, dest)
    except OSError:
        pass


def state_paths(home: str, bot_id: str, state_dir: str | None = None) -> tuple:
    """The offset and heartbeat for ONE surface on ONE instance.

    Empty `bot_id` falls back to the legacy names, so a tokenless placeholder still runs and
    fails loudly rather than writing state under an empty stem.
    """
    root = state_root(home, state_dir)
    stem = f"telegram-{bot_id}" if bot_id else "telegram"
    return root / f"{stem}-offset", root / f"{stem}-heartbeat"


def _seed_legacy_offset(offset_file: Path) -> int:
    """Carry the pre-rename cursor forward, once.

    Renaming the state file must not replay history: a fresh offset of 0 would re-deliver every
    pending update, and on a token with a live backlog that is a burst of messages the operator
    already read. So the first run under the new name inherits the old cursor -- and only when
    there is no new one, because a stale legacy cursor must never clobber a live one.

    The legacy path is derived FROM THE NEW ONE rather than read from an import-time constant:
    a constant binds `$HOLON_HOME` at import, so a test (or a second instance) would seed from
    the live host's cursor instead of the one beside the file. Measured: the first draft returned
    286936126 -- the live instance's offset -- from a temporary directory.
    """
    legacy = offset_file.with_name("telegram-offset")
    if legacy == offset_file or offset_file.exists() or not legacy.exists():
        return 0
    try:
        value = int(legacy.read_text().strip() or 0)
    except (OSError, ValueError):
        return 0
    try:
        offset_file.write_text(str(value))
    except OSError:
        return 0
    return value
DIST_ROOT = HERE.parent.parent            # <dist>/adapters/telegram → <dist>
if str(DIST_ROOT) not in sys.path:
    sys.path.insert(0, str(DIST_ROOT))

CFG = HERE / "telegram.json.example"       # {"bot_token": "...", "timeout_s": 25}

# The two-tap rule. EVERY mutating action — an approve, a reject, a reply — asks for a
# second tap, because a single mis-tap on a phone destroys work and there is no undo.
# Measured: this is the whole of finding R4, and the second tap is the cheapest fix for it.


# ── the transport, injectable for tests ────────────────────────────────────────

class FakeApi:
    """What the tests use: records the calls instead of sending them."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, dict]] = []
        self.updates: list[dict] = []

    def call(self, method: str, payload: dict) -> dict:
        self.sent.append((method, payload))
        if method == "getUpdates":
            return {"ok": True, "result": self.updates}
        return {"ok": True, "result": {"message_id": len(self.sent)}}

    def send(self, method: str, payload: dict) -> dict:
        return self.call(method, payload)


# THE LONG-POLL'S OWN WAIT, AND WHY IT IS NOT THE SOCKET'S. Telegram holds a `getUpdates` open
# for as long as the payload's `timeout` says, and the socket has to outlive that wait or every
# quiet cycle ends in a read timeout. Measured on the live unit 2026-11-21: the payload asked for
# 25 s, `call` overwrote it with the socket's 30 s, and `urlopen` used that same 30 -- so fifteen
# consecutive cycles died with `getUpdates failed: The read operation timed out`, 31 seconds
# apart, and a real network fault was indistinguishable from an idle poll.
LONGPOLL_TIMEOUT_S = 25
SOCKET_MARGIN_S = 10

# Telegram's edit cap is 4,096 characters; 3,900 leaves room for the escaping a body gains on
# its way to the wire. The number was previously written six times as a bare `[:3900]`.
MAX_EDIT_CHARS = 3900

# The probe's socket. Short on purpose: see `probe`.
PROBE_SOCKET_S = 8


class _KernelDown(Exception):
    """The kernel did not answer. One absence renders it; a screen never guesses.

    `Holon.json` returns `{}` for both "nothing owed" and "no answer", so every screen's
    `{} or []` turned an unreachable organisation into a quiet day. `_screen` catches this and
    renders `absence("kernel_down")`, which says the connection failed and nothing was changed.
    """


class Telegram:
    """The real Bot API, and the only place this file speaks HTTP."""

    def __init__(self, token: str, timeout_s: int = 30, socket_timeout_s: int | None = None) -> None:
        self.token = token
        # the socket always outlives the longest wait any call can be asked to make
        self.timeout = int(socket_timeout_s) if socket_timeout_s else \
            max(int(timeout_s), LONGPOLL_TIMEOUT_S + SOCKET_MARGIN_S)

    def _post(self, method: str, payload: dict) -> dict:
        body = json.dumps(payload).encode()
        req = Request(f"https://api.telegram.org/bot{self.token}/{method}", data=body,
                      headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read().decode())
        except (URLError, OSError, ValueError) as e:
            # A network failure is not a reason to take the AOS down with it, and it is
            # not a reason to lie either: the caller sees `ok: False` and the digest stays
            # owed. Measured live 2026-11-12: four sends failed in a row with "Network
            # error" and the kernel's own retry (OS-5) held the cursor — the adapter does
            # not have to.
            #
            # But a silent failure is its own defect: measured 2026-11-20, the serve could
            # not reach the API (an IPv6 black hole) and every send returned ok:False with
            # no trace, so the Chair's taps went unanswered and nothing anywhere said why.
            # One stderr line -- the journal carries it, and `journalctl -u
            # holon-telegram-dashboard` is where the next reader looks.
            sys.stderr.write(f"holon-telegram: {method} failed: {e}\n")
            return {"ok": False, "description": str(e)}

    def get(self, method: str, params: dict | None = None) -> dict:
        """A read-only GET, for the probes.

        Telegram answers its most important poller signal with HTTP 409, which urlopen raises
        rather than returns -- so this reads the body of an HTTPError and hands the API's own
        answer back, exactly as `_post` does for a network failure. A probe that turned 409
        into "could not probe" would report an error on a working surface.
        """
        url = f"https://api.telegram.org/bot{self.token}/{method}"
        if params:
            url += "?" + urlencode(params)
        try:
            with urlopen(Request(url), timeout=self.timeout) as r:
                return json.loads(r.read().decode())
        except HTTPError as e:
            try:
                return json.loads(e.read().decode())
            except Exception:
                return {"ok": False, "error_code": int(e.code or 0)}
        except (URLError, OSError, ValueError) as e:
            sys.stderr.write(f"holon-telegram: {method} failed: {e}\n")
            return {"ok": False, "description": str(e)}

    def call(self, method: str, payload: dict) -> dict:
        if method == "getUpdates":
            # the long-poll's wait is its own constant, never the socket's timeout: a socket that
            # outlives the wait is what keeps an idle cycle from looking like a failure.
            payload = {**payload,
                       "timeout": min(int(payload.get("timeout") or LONGPOLL_TIMEOUT_S),
                                      LONGPOLL_TIMEOUT_S)}
        return self._post(method, payload)

    def send(self, method: str, payload: dict) -> dict:
        """The transport, addressed the way the caller compares it.

        `deliver` reads `.get("ok")` off the result, so this returns the answer rather than
        None. It used to return None because the class only defined `call`: every outbound
        send from `deliver` raised AttributeError before it could report anything, which is
        the same "the digest is owed and nobody is told" defect in a different coat.
        """
        return self.call(method, payload)


# ── the kernel seam ───────────────────────────────────────────────────────────

class Holon:
    """Every Holon call is a CLI subprocess, run as this process's kernel user.

    That is deliberate and it is the whole trust story: `security.principal()` resolves
    the process holding the Chair key, so an adapter that runs as the kernel's user
    outside every sandbox speaks AS the Chair, and a body (which runs as the sandboxed
    agent user, holding a run token) never can. No auth code here means no auth to get
    wrong here.
    """

    def __init__(self, home: str | None = None, api=None) -> None:
        self.home = home or os.environ.get("HOLON_HOME") or str(Path.home() / "holon")
        self.api = api      # injected by tests; the real path uses subprocess
        # THE LAST CALL'S VERDICT. `json()` returned `{}` both for "the kernel answered with
        # nothing" and for "the kernel did not answer", and every screen's `{} or []` rendered
        # the second as the first -- a calm, empty organisation while the database was locked.
        # `run()` records which happened, and a screen renders `absence("kernel_down")` instead
        # of a quiet day.
        self.ok = True

    def run(self, *argv: str) -> str:
        cmd = [sys.executable, "-m", "holon", "--home", self.home, "--json", *map(str, argv)]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=str(DIST_ROOT),
                           env={**os.environ, "PYTHONPATH": str(DIST_ROOT)})
        # A NON-ZERO EXIT IS NOT ALWAYS A FAILURE. `holon doctor` exits 1 when it has findings --
        # that is its whole job -- so treating returncode as "no answer" threw away the report
        # exactly when there was the most to report. Measured live 2026-11-18: `doctor` exited 1
        # with 23 errors and 1288 guard warnings, `run()` returned "holon doctor failed:", and the
        # [Health] screen read "Nothing needs you. No findings right now." -- a surface that says
        # healthy BECAUSE the system is sick, which is the worst inversion available.
        #
        # The rule: a command that produced parseable JSON on stdout answered, whatever it exited
        # with. Only a stdout that is not JSON is a failure, and then the stderr is the report.
        if p.stdout.strip().startswith(("{", "[")):
            self.ok = True
            return p.stdout
        self.ok = False
        return f"holon {argv[0] if argv else '?'} failed (exit {p.returncode}): {(p.stderr or p.stdout or '')[:800]}"

    def json(self, *argv: str):
        try:
            return json.loads(self.run(*argv))
        except (ValueError, Exception):
            self.ok = False
            return {}

    @property
    def config(self) -> dict:
        """The instance's configuration as a plain nested dict, from the kernel's own reader.

        WHY THIS HAD TO EXIST. `conversational_agents` and `_acps` both read `self.k.config`,
        and this class had no such attribute -- so each read raised `AttributeError`, each
        `except Exception` swallowed it, and the live surface ran with an EMPTY allowlist and an
        EMPTY runtime socket. MEASURED 2026-11-25: `[conversational] agents` named 10 people,
        `enabled = true`, and the picker said "Nobody is reachable from the phone yet";
        `AcpClient.command()` was `()`. A-1 was "a config block with no reader"; this is the
        same defect one layer in -- a reader with no source.

        `holon config show` nests each value as `{"value": ..., "type": ..., "source": ...}`;
        this flattens it, and caches, because a poll must not spawn a subprocess per message.
        """
        got = getattr(self, "_config_cache", None)
        if got is not None:
            return got
        raw = self.json("config", "show")
        sections = raw.get("sections") if isinstance(raw, dict) else None
        # A FAILED READ IS NOT AN EMPTY CONFIG. `json` swallows every exception and returns {},
        # and caching that emptied the allowlist for the process lifetime -- one slow
        # `config show` and the surface answered "unavailable with an empty picker" (row 291's
        # root cause, one layer down). Only a read that actually produced sections is cached.
        if not sections:
            return {}
        out: dict = {}
        for name, keys in sections.items():
            if not isinstance(keys, dict):
                continue
            out[str(name)] = {str(k): (v.get("value") if isinstance(v, dict) else v)
                              for k, v in keys.items()}
        self._config_cache = out
        return out

    @config.setter
    def config(self, value) -> None:
        # The seam the tests use, the same shape as `conversational_agents`: a caller states the
        # configuration it wants without inventing a config file per test.
        self._config_cache = dict(value or {})

    def actor(self, identity: str) -> str | None:
        """Who this channel identity is, per the kernel's ONE rule (R5).

        None means THE KERNEL DID NOT ANSWER -- a different fact from "you are not the
        Chair", and the two must not render the same. The old code returned "anonymous" for
        both, so an outage told the operator their channel was not the Chair's: a failure
        that accuses the reader instead of reporting itself. `chair-check` also publishes a
        `chair` boolean (cli.py:526); it is not used here because the actor string is what
        every caller compares, and the boolean is the kernel's answer to the same question.
        """
        try:
            raw = self.run("chair-check", identity)
        except Exception:
            return None
        try:
            return json.loads(raw).get("actor") or None
        except ValueError:
            return None


# ── rendering: a row becomes a button ─────────────────────────────────────────

def render_digest(rows: list[dict]) -> tuple[str, list[list[dict]]]:
    """`digest_rows()` -> Telegram text + inline keyboard.

    THE RENDERER LIVES IN `render.py` AND THIS IS ITS ONLY CALLER. Two renderers for one
    surface is how a fix lands on the path nobody uses: this function used to build the
    whole digest itself, and it was the copy the live unit ran while the better one sat in a
    design document. It now delegates, so there is one place where a row becomes a line.

    What it keeps, because only the adapter knows it: the kernel's grouping order and the
    callback namespace the rest of this file routes on. Everything about *shape* -- budgets,
    pagination, the array-of-rows keyboard, plain language, the absence states -- belongs to
    the renderer and is tested there (`tests/test_tg_render.py`).
    """
    return _render.screen("inbox", rows)




def _escape_markdown(text: str) -> str:
    """Make kernel text safe to send with `parse_mode=MarkdownV2`.

    The escape set below IS MarkdownV2's special-character set, and `deliver` sends with that
    parse mode. The two have to agree: this escaped for V2 while the send said `Markdown`
    (legacy, which consumes only the five characters `* _ ` [`), so every backslash this
    escaped in front of a dash, a bracket or a full stop reached the operator as itself, and
    the digest showed a stray backslash in every other line. The mode is what makes an escape
    an escape.

    The renderer's own headings use `*emphasis*, and those must stay live. Everything else
    arrives from the kernel -- a title, an intent, a failure reason -- and can contain any of
    Telegram's Markdown characters. One unbalanced backtick is enough: the live digest carried
    `` `holon doctor` `` and the API refused the whole message with
    "can't parse entities: Can't find end of the entity starting at byte offset 609", which is
    a silent loss from the reader's side and a failed send from ours.

    Rather than escape the content and then un-escape the renderer's markup, this escapes
    everything and then restores the renderer's own heading markers, which are the only
    intentional markup in a digest: a line that begins and ends with `*`. V2 reads such a pair
    as bold, so the heading survives the mode it is sent under.
    """
    escaped = re.sub(r"([_*`\[\]()~>#+\-=|{}.!])", r"\\\1", str(text or ""))
    # the renderer's section headings: a whole line wrapped in single asterisks. The escape
    # pass above turned those markers into `\*`, so restore the PAIR on any line that is
    # nothing but an emphasised phrase -- the only intentional markup in a digest.
    return re.sub(r"(?m)^\\?\*(.+?)\\?\*$", r"*\1*", escaped)


# ── the session: what a press does ────────────────────────────────────────────

# A FLOOD WAIT IS A NUMBER. Telegram answers 429 with `parameters.retry_after` in seconds; the
# adapter used to read none of it, so a burst lost every piece after the first (G-6).
#
# THE SLEEP IS SHORT ON PURPOSE (red team R-3). `_send` runs on the poll loop, so a 30-second wait
# for one rate-limited chat stops every other chat's updates for 30 seconds. Five seconds is long
# enough for Telegram's own per-chat window to roll over and short enough that the other threads
# keep moving; the wait is counted so a rate-limited surface is visible to the operator.
MAX_RETRY_SLEEP_S = 5

# THE ALLOWLIST'S NAME, WRITTEN ONCE (F-8). The `/as` refusal, the empty picker and the tap
# refusal each spelled `[conversational] agents` out; three copies of a config key's name drift
# the moment the section is renamed, and two of the three then send the operator to a section
# that does not exist. The reader below uses the same two words.
ALLOWLIST = "[conversational] agents"


def _retry_after(res: dict) -> float | None:
    """The seconds a 429 asks us to wait, or None when it did not say."""
    if not isinstance(res, dict):
        return None
    params = res.get("parameters")
    if not isinstance(params, dict):
        return None
    try:
        return max(0.0, float(params.get("retry_after")))
    except (TypeError, ValueError):
        return None


class _ChatActionBudget:
    """Telegram's per-peer allowance for `sendChatAction` (and drafts): 20 calls in 5 s, 40 in 30.

    Telegram answers 429 with a `retry_after` when a bot exceeds it, and a keep-alive that ignores
    the limit turns a silent surface into a rate-limited one (G-3). The claim is made BEFORE the
    request and is never given back: a skipped typing tick is superseded by the next one, so a
    dropped tick costs nothing.
    """

    WINDOWS = ((5.0, 20), (30.0, 40))
    _LONGEST = max(seconds for seconds, _ in WINDOWS)

    def __init__(self) -> None:
        self._calls: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def claim(self, chat) -> bool:
        key = str(chat)
        now = time.monotonic()
        with self._lock:
            calls = [t for t in self._calls.get(key, []) if now - t < self._LONGEST]
            for seconds, limit in self.WINDOWS:
                if len([t for t in calls if now - t < seconds]) >= limit:
                    self._calls[key] = calls
                    return False
            calls.append(now)
            self._calls[key] = calls
            for stale in [k for k, v in self._calls.items() if not v or now - v[-1] >= self._LONGEST]:
                del self._calls[stale]          # bounded: one entry per chat that spoke recently
            return True


class _TypingKeepAlive:
    """`sendChatAction` every INTERVAL while a turn runs, budgeted per chat, never awaited.

    Telegram shows the typing indicator for about five seconds, so two seconds is the smallest
    interval that does not flicker. The call is fire-and-forget on its own daemon thread: a
    typing request that blocks, fails or is refused must not delay the turn it describes, and the
    turn must not wait for it (G-2).
    """

    INTERVAL = 2.0

    def __init__(self, bot, chat: int, topic: int | None = None) -> None:
        self._bot, self._chat, self._topic = bot, chat, topic
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def __enter__(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def _run(self) -> None:
        while not self._stop.is_set():
            if self._bot._action_budget.claim(self._chat):
                payload = {"chat_id": self._chat, "action": "typing"}
                if self._topic:
                    payload["message_thread_id"] = self._topic
                try:
                    self._bot.api.send("sendChatAction", payload)
                except Exception:
                    pass            # a hint that cannot be sent is not a failed turn
            self._stop.wait(self.INTERVAL)

    def __exit__(self, *exc) -> bool:
        self._stop.set()
        return False


class Bot:
    """Long-poll, route, render. No state beyond the poll offset and the two-tap gate."""

    # THE WINDOW IS A CLASS ATTRIBUTE BECAUSE THE READER ASKS FOR `self._BINDING_TTL`. It was a
    # local of `__init__` while `_load_bindings` read the attribute, so the default refresh --
    # the one the docstring describes, the one a read path uses -- raised `AttributeError` the
    # first time anything called it. Nothing did: all three call sites and every test pass
    # `force=True`, and `not force` short-circuits before the attribute is touched, so the suite
    # was green over a refresh that could not run (D-1, measured 2026-11-25).
    _BINDING_TTL = 60.0

    def __init__(self, api, holon: Holon, offset_file: Path, surface: str = "dashboard") -> None:
        self.api, self.k, self.offset_file = api, holon, offset_file
        # WHICH SURFACE THIS IS, STATED RATHER THAN INFERRED. The dashboard must not answer
        # sentences (the operator's ruling) and the conversational bot must, so the process has
        # to know which one it is; a default is a claim nobody made, which is why `main` refuses
        # an unknown value instead of falling back to one.
        self.surface = check_surface(surface)
        # A press is either CONFIRM (tap the same button again) or INPUT (type the answer).
        # They are different modes because they ask different things of the same person, and
        # a telegram message carries either a button press or typed text, never both.
        self.pending: dict[tuple, dict] = self._load_pending()
        # A nav stack per chat: every screen you visit is remembered, so `back` means the
        # screen you came from rather than a second Home button. One list of names, one entry
        # per visit, no persistence across restart -- a chat that loses its stack re-enters at
        # home, which is where a first message goes anyway.
        self._nav_stack: dict = {}
        # T-3. The topic -> employee mapping the kernel minted, and the per-conversation turn
        # lease. Two different things that share one idea: state is per CONVERSATION, not per
        # chat, so N topics of one supergroup do not write over one another's.
        self.book = _threads.BindingBook()
        # Loaded ON FIRST USE, not at construction. The kernel call would otherwise be the first
        # thing every test's call recorder saw, so a screen test asserting "the window screen
        # asked for a window" read `('topic',)` instead -- the load drowning the call it was
        # measuring. A boolean is enough: the book is read-only after load, so one attempt per
        # process is the whole requirement.
        # THE BOOK IS REFRESHED, NOT FROZEN. It used to load once per process, so `holon topic
        # bind` from a terminal -- the way a Chair binds an agent while looking at the phone --
        # wrote the kernel and never reached the running serve. The operator would tap the topic and
        # get "nobody" until they restarted the service they were told not to restart.
        #
        # A staleness window rather than a re-read per lookup: the book is consulted on every
        # inbound message, and one indexed query per poll is cheap, but one per message in a busy
        # group is not. The window is the trade: a binding minted at a terminal is visible within a
        # minute, and a lookup inside the window is free.
        self._bindings_at = 0.0
        self.lease = _threads.TurnLease()
        # Set per inbound message by `_handle_text`: the employee the kernel bound to this topic,
        # or None. A write path reads it and refuses when it is None rather than deciding for
        # itself who is speaking (AD-007 consequence 1).
        self.topic_employee: str | None = None
        # One budget per process, shared by every chat: Telegram meters per PEER, so two threads
        # in one chat draw on the same allowance (G-3).
        self._action_budget = _ChatActionBudget()
        # Turns that never reached the reader, since the process started (F-6): a dead agent is
        # otherwise visible only in the journal, so `holon doctor` could not see one.
        self._agent_failures = 0
        # Turns that produced an EMPTY answer, counted apart from a dead runtime (B-3).
        self._agent_empty = 0
        # 429s seen since the process started, shown by the doctor's heartbeat.
        self._flood_waits = 0

    # ── the pending state, across a restart ─────────────────────────────────
    #
    # An armed confirmation used to live only in memory, so a unit restart between the
    # first and second tap silently discarded it: the Chair pressed [Approve], the service
    # restarted, they pressed it again and got "Press again to confirm" instead of an
    # approval -- with no explanation and no way to tell a lost tap from a slow one.
    #
    # It rides beside the offset (one small JSON file in $HOLON_HOME, mode 0600 by
    # construction because the offset's own directory is private) and is written on every
    # change to `pending`. A corrupt or unreadable file means "nothing is armed", which is
    # the same state as a fresh start and therefore safe to fall back to.
    @staticmethod
    def _key(chat: int, topic: int | None) -> tuple[int, int | None]:
        """The pending/nav key: a CONVERSATION, not a chat.

        AD-007 consequence 3. In a supergroup with one topic per agent every topic shares one chat
        id, so a chat-keyed confirmation is a Chair-privileged write that a message in a DIFFERENT
        topic can trigger. A private chat has no topic, so its key is `(chat, None)` -- the same
        shape, no special case, and `message_thread_id` is never sent for it.
        """
        return (chat, topic)

    def _load_bindings(self, force: bool = False) -> None:
        """Refresh this process's copy of the kernel's bindings. The kernel is the source of truth.

        Once per process unless `force`, because a bind must re-read immediately while a read path
        need not pay a kernel call at all.

        Read through `holon topic list`, so a binding minted by another process -- or by the
        Chair at a terminal -- reaches this poller on its next refresh instead of being invisible
        until a restart. A kernel that cannot answer leaves the book empty, which is AD-007's safe
        direction: an unbound topic refuses rather than answering as somebody.

        **THE BOOK IS REPLACED, NOT MERGED.** This used to `bind()` every row and never drop one,
        so the kernel's answer could only ADD to the local copy: an unbind at a terminal, a
        release tap, or a failed `/as` that unbinds-then-fails left the old employee in this
        process's book, and `topic_employee` kept naming an agent the kernel had already removed.
        That is a conversation answering as somebody the kernel says nobody is -- the exact
        falsifier AD-007 exists to prevent, arriving through the refresh that was supposed to
        close it. Found 2026-11-24 by `test_as_names_the_thread_it_could_not_bind`, whose stub
        kernel really unbinds.
        """
        import time as _time
        now = _time.time()
        if not force and (now - self._bindings_at) < self._BINDING_TTL:
            return
        try:
            rows = self.k.json("topic", "list")
        except Exception:
            # No kernel, no instance, or a pre-0041 database: nothing is bound. Refusing is the
            # correct behaviour, so this is a state rather than a failure. The clock is NOT
            # advanced, so the next lookup retries instead of trusting a failed read for a minute.
            return
        self._bindings_at = now
        if not isinstance(rows, list):
            return
        wanted = {}
        for r in rows:
            if not isinstance(r, dict):
                continue
            # A RETIRED EMPLOYEE'S BINDING IS NOT LOADED. `Org.topic_bindings` computes
            # `retired` on every row (`employee_status` not active/probation) and the kernel ships
            # it, so the adapter does NOT have to decide: the person was fired, and their topic
            # stops answering as them. Loading it anyway is a conversation naming somebody the
            # kernel says is gone -- the falsifier AD-007 exists to prevent, arriving through the
            # refresh that was supposed to close it. The topic then refuses, which is the safe
            # direction, rather than answering as somebody.
            if r.get(vocab.EMPLOYEE_RETIRED):
                continue
            try:
                wanted[(int(r["chat_id"]), int(r["topic_id"]))] = r
            except (KeyError, ValueError, TypeError):
                # One bad row must not lose the rest of the book.
                continue
        for b in self.book.all():
            if b.key not in wanted:
                self.book.unbind(*b.key)
        for key, r in wanted.items():
            try:
                self.book.bind(key[0], key[1], r["employee_id"],
                               title=str(r.get("title") or ""),
                               minted_by=str(r.get("minted_by") or "kernel"))
            except (KeyError, ValueError, TypeError):
                continue

    def _bind_topic(self, chat_id: int, topic_id: int, employee: str, title: str = "") -> tuple[bool, str]:
        """Mint a binding THROUGH THE KERNEL, then refresh the local copy.

        The kernel call is the whole operation: it resolves the employee, refuses a re-bind, and
        records `minted_by='kernel'`. This method exists so the adapter never authors an identity
        -- it asks, then re-reads. A refusal comes back as text for the reader, not as an
        exception that would take the poll loop down.
        """
        try:
            self.k.run("topic", "bind", str(chat_id), str(topic_id), employee, "--title", title)
        except Exception as exc:
            return False, str(exc)[:200]
        self._load_bindings(force=True)
        return True, f"{employee} holds topic {topic_id}"

    def _unbind_topic(self, chat_id: int, topic_id: int) -> tuple[bool, str]:
        try:
            self.k.run("topic", "unbind", str(chat_id), str(topic_id))
        except Exception as exc:
            return False, str(exc)[:200]
        self._load_bindings(force=True)
        return True, f"topic {topic_id} is unbound"

    def _repoint_thread(self, chat_id: int, topic_id: int, employee: str) -> tuple[str, list]:
        """C-6. `/as <employee>`: move this thread to another agent, kernel and runtime both.

        Three steps, and the order of the first two is the kernel's own rule rather than a
        preference: `bind_topic` refuses a re-bind at all, so the only way to move a thread is
        unbind-then-bind. A thread briefly bound to nobody between the two is the safe direction --
        it answers for that instant by refusing, which is what AD-007 asks for -- whereas a
        double-bind would silently hand one agent's conversation to another.

        The third step is the one a reviewer would miss. `AcpClient.session` keys a conversation
        on `(thread, employee)`, so re-pointing the thread leaves the OLD session cached under a
        key that still resolves. It is not a leak: it is the previous agent's context held open
        under the thread, and the next sentence would resume it. `drop()` exists for exactly this
        and its own docstring says so; this is its first caller.

        Every failure returns text for the reader rather than raising, because a poll loop that
        dies on a bad `/as` stops answering every other topic too.
        """
        emp = (employee or "").strip()
        if not emp:
            return ("`/as` needs an employee: `/as nobody` switches to nobody.", None)
        if emp not in self.conversational_agents:
            # SAME ALLOWLIST AS THE TAP. A command that binds someone the tap would refuse is a
            # second door into the same room, and A-1's whole point was that one closed door.
            return (f"{emp} is not reachable from the phone. "
                    f"The allowlist is in {ALLOWLIST}.", None)
        # THROUGH THE READ PATH, NOT THE BOOK DIRECTLY. This read the raw book, so a /as aimed
        # at a thread a terminal bound had no binding to unbind: the kernel then refused the
        # re-bind ("unbind it first") and the command reported a thread it could not move --
        # while the very next `_who_is_speaking` in the message loop would have seen it.
        current = self._who_is_speaking(chat_id, topic_id)
        if current == emp:
            return (f"This thread is already talking to {emp}.", _render._nav_rows())
        if current:
            ok, why = self._unbind_topic(chat_id, topic_id)
            if not ok:
                return (f"Could not move this thread off {current}: {why}", None)
        ok, why = self._bind_topic(chat_id, topic_id, emp, title=self._agent_name(emp) or "")
        if not ok:
            # The binding may already have moved: re-read rather than trust the local copy, and
            # say which agent the thread is actually with now.
            self._load_bindings(force=True)
            now = self.book.employee_of(chat_id, topic_id) or "nobody"
            return (f"Could not bind {emp} to this thread: {why}\nIt is talking to {now}.", None)
        self._forget_session(topic_id)
        # `topic_employee` is what `_answer_locked` reads on the NEXT sentence, so it has to move
        # with the binding rather than waiting for the next `_handle_text` to recompute it.
        self.topic_employee = emp
        return (f"This thread now talks to {self._agent_name(emp) or emp}.\n"
                f"Speak here and it reaches them.", _render._nav_rows())

    def _forget_session(self, topic_id: int) -> int:
        """Drop the runtime's cached sessions for this thread, if the runtime ever started.

        Called on release and on `/as`: both leave sessions cached under a thread that no longer
        belongs to the agent who held them. The client owns the key scheme, so this asks it rather
        than reaching into its dictionary -- a caller that knows another object's private
        structure is a caller that breaks the day the key changes.

        Returns the count the client reports, and 0 when no client exists. Never raises: a session
        that will not close is a session the runtime will reap, and it must not take the re-point
        down with it, because the binding has already moved.
        """
        client = getattr(self, "_acp_client", None)
        if client is None:
            # Building one here would spawn a runtime in order to throw it away.
            return 0
        try:
            return int(client.forget_thread(topic_id))
        except Exception:
            return 0

    def _who_is_speaking(self, chat: int, topic: int | None) -> str | None:
        """AD-007's lookup, and the only answer to "who is this conversation with".

        Returns the employee the KERNEL bound, or None. **None means the caller must refuse** --
        never default to the Chair, never fall back to a name from the topic title. A topic that
        answered as the Chair because nobody bound it would put the Chair's authority behind an
        unbound conversation, which is the exact falsifier AD-007 names.

        A private chat has no topic and therefore no binding: it is the Chair's own conversation,
        and `chair-check` already answered that.

        THE REFRESH IS HERE, ON THE READ PATH, AND THAT IS THE ROW. A-2 was closed with a TTL
        window, but the only caller was `force=True` at the three write sites, so a binding
        minted anywhere else -- a terminal, a previous process, a release tap on another
        surface -- stayed invisible until a restart. This is the call that makes the window mean
        what its docstring says; it is one attribute compare inside the window and one indexed
        kernel read a minute outside it.
        """
        if not topic:
            return None
        self._load_bindings()
        return self.book.employee_of(chat, topic)

    @property
    def conversational_agents(self) -> set[str]:
        """The `[conversational] agents` allowlist, or an empty set when it is unset.

        THE PLAN'S LOAD-BEARING KEY, AND IT HAD NO READER. The record said *"an employee added
        tomorrow is unreachable until someone adds them here"* while `/agents` listed every active
        employee -- the claim was false in the shipped code, which is worse than the key being
        absent, because the next reader would trust it.

        An EMPTY SET MEANS NOBODY, the same shape as `[chair] channels`: a surface that offers the
        whole roster when the operator configured none is a surface that ignores its own
        configuration.
        """
        raw = getattr(self, "_conversational_agents", None)
        if raw is None:
            try:
                cfg = self.k.config.get("conversational") or {}
            except Exception:
                # A FAILED READ IS NOT AN EMPTY ALLOWLIST. This cached the empty set, so one
                # slow config subprocess made the surface answer "X is unavailable right now"
                # and offer an empty picker for the life of the process, while a second process
                # read ten agents. AD-007's "refuse, never default" is about identity, not about
                # a timeout: retry on the next read, and only a read that SUCCEEDS with no
                # agents is the governed empty.
                return set()
            raw = {str(a) for a in (cfg.get("agents") or []) if a}
            self._conversational_agents = raw
        return raw

    @conversational_agents.setter
    def conversational_agents(self, value) -> None:
        # The seam the tests use, the same as `_answerer(worker=)`: a caller states the allowlist
        # it wants without inventing a config file per test.
        self._conversational_agents = {str(a) for a in (value or [])}

    @property
    def conversational_bot(self) -> str:
        """The other surface's bot, as the dashboard names it. Empty means "the other bot".

        A config value, not a guess: the adapter cannot know another token's username without a
        network call, and the instance is where a host-specific name belongs (AGENTS.md).
        """
        try:
            cfg = self.k.config.get("conversational") or {}
        except Exception:
            cfg = {}
        return str(cfg.get("bot") or "").strip()

    def _agents_door(self) -> tuple:
        """Where the dashboard sends a reader who wants an agent, instead of a dead end.

        D-7. `/agents` and the `Agents` nav button rendered `agent:<emp>` buttons on BOTH
        surfaces. A tap created and bound a topic, and the next sentence in it was answered
        "This is the control surface" -- the dashboard offering what it cannot serve. The
        kernel keys a binding on `(chat, topic)`, not on a surface, so with both bots in one
        group a bound thread could also be answered twice.
        """
        who = self.conversational_bot
        target = f" ({who})" if who else ""
        return (f"Agents are on the conversational bot{target}: open its chat and use /agents "
                f"there. This is the control surface -- screens and buttons.", _render._nav_rows())

    def _agent_label(self, employee: str) -> str:
        """`Rook · Operations` -- the person, and the department that answers for them.

        The operator's choice: flat, one row each, department in the label. A flat list of bare
        names makes the reader remember which head belongs to which department; the label carries
        it so no extra tap is needed.
        """
        name = self._agent_name(employee) or employee
        try:
            depts = self.k.json("dept", "list")
        except Exception:
            depts = []
        for d in (depts if isinstance(depts, list) else []):
            if isinstance(d, dict) and d.get("head_id") == employee:
                return f"{name} · {d.get('name') or d.get('slug') or ''}".strip(" ·")
        return name

    def _agent_rows(self) -> tuple[str, list[list[dict]]]:
        """ONE BUILD OF THE PICKER'S ROWS, read by both `_picker` and `_switch_rows`.

        R-1. The `bind:<employee>` rows were composed twice -- once for the unbound dialog and
        once behind the bound thread's header -- so a change to the label, the namespace or the
        empty case landed in one and not the other. Two sites that must change together are one
        site.
        """
        rows = [[_render._button(self._agent_label(emp), f"bind:{emp}")]
                for emp in sorted(self.conversational_agents)]
        if not rows:
            return ("Nobody is reachable from the phone yet. The allowlist is "
                    f"{ALLOWLIST}.", _render._nav_rows())
        return ("Who do you want to talk to? Pick one and this thread is theirs.",
                rows + _render._nav_rows())

    def _picker(self) -> tuple:
        """The unbound-thread dialog: who do you want to talk to?

        THE OPERATOR'S RULING, VERBATIM: *"Any unbounded topic must first give a dialog box
        regarding which agent-role user want to interact to. Everything must be inline button
        based ui, with /slash-commands as secondary command execution surface."*

        `bind:<employee>`, not `agent:<employee>`: the picker binds the thread you are ALREADY in,
        while `agent:` opens a new one. One namespace per meaning, so a tap cannot do both -- the
        same reasoning as the three-part callback split above.
        """
        return self._agent_rows()

    def _switch_rows(self, topic: int) -> tuple:
        """The bound thread's way back to the picker. `/as` is the typed equivalent."""
        body, keys = self._agent_rows()
        return (f"This thread talks to {self._agent_name(self.topic_employee) or 'an agent'}.",
                [[_render._button("Switch agent", f"pick:{topic}")]] + list(keys))

    def _agent_name(self, employee: str) -> str:
        """An employee's name for a topic title. Empty when unknown, never a guess."""
        try:
            rows = self.k.json("emp", "list")
        except Exception:
            return ""
        for r in (rows if isinstance(rows, list) else []):
            if isinstance(r, dict) and r.get("id") == employee:
                return str(r.get("name") or "")
        return ""

    def _turn(self, chat: int, topic: int | None, wait: float | None = None):
        """A turn lease for one conversation. Two turns in one topic serialise; two topics do not.

        The caller census found `lease.acquire` with **zero** callers: the lease existed, was
        tested, and nothing took it. This is the caller. `with bot._turn(...)` around a turn's
        work is the whole usage, and a timeout fails CLOSED -- the turn is dropped rather than
        barging into one already running.
        """
        return self.lease.acquire(self._key(chat, topic), wait=wait)

    def _new_topic(self, chat: int, name: str) -> tuple[int | None, str]:
        """Create a forum topic and return its id.

        `createForumTopic` had **zero** occurrences before this row, so no topic could ever exist
        to bind, address or lease. A supergroup must already exist (its `is_forum` flag is the
        operator's to set); this adds one topic to it.
        """
        name = (name or "").strip()[:128]
        if not name:
            return None, "a topic needs a name"
        try:
            res = self.api.send("createForumTopic", {"chat_id": int(chat), "name": name})
        except Exception as exc:
            return None, str(exc)[:200]
        if not isinstance(res, dict) or not res.get("ok"):
            why = (res or {}).get("description") or "Telegram refused the topic"
            return None, str(why)[:200]
        thread = ((res.get("result") or {}).get("message_thread_id"))
        return (int(thread) if thread else None), ""

    def _answerer(self, worker=None):
        """The read-only answer worker (T-4), or the one a caller injected.

        Built fresh per call rather than held, because it carries `asked` state for one question
        and the adapter's own `Holon` is per-process: a worker held on the Bot would accumulate
        every question the channel ever asked. `worker` is the seam the tests use -- a worker that
        answers from a fixture instead of a live kernel, which is the only way to assert what the
        channel does with an answer rather than what a kernel happens to hold.

        The gates are in `answers.AnswerWorker`: the schema's `mutates: false` and the CLI's own
        `--mode ro` behind `mcp.call`.
        """
        return worker if worker is not None else _answers.AnswerWorker()

    def _pending_file(self) -> Path:
        return self.offset_file.with_name(self.offset_file.name + "-pending")

    def _load_pending(self) -> dict:
        """Load the armings. A legacy file keyed by bare chat id loads as `(chat, None)`."""
        try:
            raw = json.loads(self._pending_file().read_text())
            if isinstance(raw, dict):
                out = {}
                for k, v in raw.items():
                    key = self._key_from_str(k)
                    if key is not None and isinstance(v, dict):
                        out[key] = v
                return out
        except (OSError, ValueError, TypeError):
            pass
        return {}

    def _save_pending(self) -> None:
        try:
            self._pending_file().write_text(json.dumps(
                {self._key_str(k): v for k, v in self.pending.items()}))
        except OSError:
            # Losing the arming is recoverable (the Chair taps again); raising here would
            # take the whole poll loop down for a cache write.
            pass

    @staticmethod
    def _key_str(key) -> str:
        """A conversation key as a JSON object key: `4242` or `4242:11`.

        JSON has no tuple keys, so the pair is joined -- and a bare int still round-trips as
        itself, so a file written before the topic model loads unchanged instead of silently
        disarming every confirmation the Chair had pending across a restart.
        """
        if isinstance(key, tuple):
            chat, topic = (key + (None, None))[:2]
            return f"{chat}:{topic}" if topic else str(chat)
        return str(key)

    @staticmethod
    def _key_from_str(raw: str):
        """The inverse of `_key_str`. A legacy bare-chat file loads as `(chat, None)`."""
        s = str(raw)
        if ":" in s:
            chat, _, topic = s.partition(":")
            try:
                return (int(chat), int(topic) if topic else None)
            except ValueError:
                return None
        try:
            return (int(s), None)
        except ValueError:
            return None

    # ── the kernel seam, with an answer or a stated failure ──
    def _k(self, *argv):
        """One kernel call that REFUSES to pass a failure off as an empty answer.

        `Holon.json` returns `{}` both when the kernel answered "nothing" and when it did not
        answer at all, so every screen's `{} or []` rendered an unreachable organisation as a
        calm, empty one. `_screen` catches what this raises and renders the one absence that
        says so.
        """
        out = self.k.json(*argv)
        # `getattr`: a test double need not carry a verdict, and an absent verdict reads as
        # "the call answered", which is what the double means.
        if not getattr(self.k, "ok", True):
            raise _KernelDown()
        return out

    # ── outbound ──
    #
    # ONE SEND PATH, ONE DIALECT. There were six: `deliver` escaped and set a mode, `_command`
    # escaped and set a mode, and `_act`/`_second_tap`/`_callback` sent `Holon.run` stdout raw
    # with no mode and a hand-rolled `[:3900]` cut. The escaped paths read correctly and the raw
    # ones put `{"work": {"cancelled": 138...` on the phone (measured live 2026-11-20: /status was
    # 5,875 bytes of JSON cut mid-object). Every send and every edit now goes through these two.
    def _confirm_rows(self, data: str) -> list[list[dict]]:
        """The keyboard a first tap leaves behind: Confirm, Cancel, then the nav.

        Confirm carries the ORIGINAL callback data, because the second-tap check compares it:
        a fresh `confirm:<n>` token would make the second press look like a first one.
        """
        return [[_render._button("✅ Confirm", data),
                 _render._button("✖ Cancel", "act:cancel")],
                *_render._nav_rows()]

    # THE VERDICT OF THE LAST SEND, IN TELEGRAM'S TERMS. `_send` returns a bool, which says a
    # send failed and not why -- and "why" is the whole question for a digest: 403 is permanent
    # (blocked / not found), 5xx and a timeout are not. Set by `_call_or_send`.
    _last_send_permanent = False
    _last_send_code = 0

    def _send(self, chat: int, text: str, keys: list[list[dict]] | None = None,
              escape: bool = True, topic: int | None = None,
              mode: str | None = "MarkdownV2", markdown: bool = False) -> bool:
        """One message, escaped for the mode it is sent under, budgeted by the renderer.

        `escape=False` is for text the RENDERER composed: its screens are already MarkdownV2
        (headings, severity glyphs, `backticked` check names), and escaping them turns every
        screen into visible backslashes. Raw kernel text -- a digest body, `task show` stdout,
        a typed answer -- is escaped, because that is the text that once shipped a JSON blob
        and a 400 to the phone.

        `mode=None` SENDS PLAIN TEXT, AND IT EXISTS FOR PROSE. A model's reply is not a renderer
        screen: it is arbitrary text, and MarkdownV2 rejects any unescaped `.` `_` `*` `[` or
        backtick -- which is nearly every sentence. Escaping it instead would put a backslash
        before every full stop on the phone. So the agent's voice goes as it wrote it, and the
        renderer's screens keep the mode they were composed in (D-2).

        Returns False if any piece failed, so a caller that must report the failure can.
        """
        # G-7: `markdown=True` CONVERTS the model's markdown instead of sending it raw. The
        # formatted send is tried first and a 400 falls back to plain, so a reply Telegram will
        # not parse is still delivered rather than lost.
        original = text
        if markdown:
            body, mode = _render.to_markdown_v2(text), "MarkdownV2"
        else:
            body = _escape_markdown(text) if (escape and mode) else text
        ok = True
        # The same text cut the same way WITHOUT the mode, so a long reply's fallback pieces
        # line up with the pieces that were refused (red team R-1). Cut LAZILY: the fallback is
        # rare, and an eager second cut doubled the fitter's work on every reply that never
        # needed it.
        plain_pieces: list = []
        for index, (chunk, chunk_keys) in enumerate(
                _render.fit(body, keys or [], markdown=bool(mode))):
            # A topic is addressed with `message_thread_id`; a private chat must NOT carry one
            # (Telegram answers 400), so the key is added rather than set to None.
            res = self.api.send("sendMessage", {
                "chat_id": chat, "text": chunk,
                **({"parse_mode": mode} if mode else {}),
                **({"message_thread_id": topic} if topic else {}),
                **({"reply_markup": {"inline_keyboard": chunk_keys}} if chunk_keys else {})})
            self._last_send_permanent = bool((res or {}).get("ok") is False
                                             and int((res or {}).get("error_code") or 0) in (400, 403))
            self._last_send_code = int((res or {}).get("error_code") or 0)
            if (res or {}).get("ok") is False and self._last_send_code == 429:
                # A FLOOD WAIT IS A NUMBER, NOT A REFUSAL. Telegram answers 429 with
                # `parameters.retry_after` -- the seconds to wait -- and the old code read none of
                # it (G-6): a burst lost every piece after the first. Sleep once, bounded, and
                # send the SAME piece again; a second 429 is reported, not retried forever.
                wait = _retry_after(res)
                if wait is not None:
                    self._flood_waits += 1
                    time.sleep(min(wait, MAX_RETRY_SLEEP_S))
                    res = self.api.send("sendMessage", {
                        "chat_id": chat, "text": chunk,
                        **({"parse_mode": mode} if mode else {}),
                        **({"message_thread_id": topic} if topic else {}),
                        **({"reply_markup": {"inline_keyboard": chunk_keys}} if chunk_keys else {})})
                    self._last_send_code = int((res or {}).get("error_code") or 0)
                    self._last_send_permanent = bool((res or {}).get("ok") is False
                                                     and self._last_send_code in (400, 403))
            if (markdown and (res or {}).get("ok") is False
                    and int((res or {}).get("error_code") or 0) == 400):
                # THE FORMATTED SEND WAS REFUSED: deliver the same text as plain rather than
                # losing the answer to a mode it could not parse.
                # THE ORIGINAL, NOT THE CONVERTED TEXT. `chunk` carries the MarkdownV2
                # escapes, so resending it as plain delivered `1\. a\.b` -- the D-2 symptom
                # the conversion existed to end (red team R-1, measured).
                if not plain_pieces:
                    plain_pieces = _render.fit(original, [], markdown=False)
                plain = plain_pieces[index][0] if index < len(plain_pieces) else chunk
                res = self.api.send("sendMessage", {
                    "chat_id": chat, "text": plain,
                    **({"message_thread_id": topic} if topic else {}),
                    **({"reply_markup": {"inline_keyboard": chunk_keys}} if chunk_keys else {})})
                self._last_send_code = int((res or {}).get("error_code") or 0)
            ok = bool((res or {}).get("ok", True)) and ok
        return ok

    def _edit(self, chat: int, message_id, text: str,
              keys: list[list[dict]], escape: bool = True) -> bool:
        """Rewrite a message in place, and SAY what happens to its keyboard.

        TELEGRAM HAS NO "LEAVE IT ALONE". `editMessageText` without `reply_markup` REMOVES the
        inline keyboard, so a defaulted keyboard argument would be a destructive one -- and the
        default this used to carry was the opposite of what its docstring claimed. That is the
        kind of sentence a caller trusts right before it empties the screen, and it survived 50
        passing tests because all five callers passed a keyboard and the default was never
        exercised.

        So there is no default. A caller must state the keyboard it wants: the one the screen
        already had, a new one, or `[]` to clear it deliberately. A required argument is the
        only form in which "which keyboard" cannot be an opinion nobody expressed.

        Why the parameter exists at all: the first tap of a confirmation used to edit the tapped
        message with `text=` only, so the button it told the reader to press again was gone.
        """
        body = _escape_markdown(text) if escape else text
        if len(body.encode()) > MAX_EDIT_CHARS:
            # AN EDIT CANNOT BECOME TWO MESSAGES, SO A LONG BODY IS SENT INSTEAD OF CUT.
            # This used to truncate at 3,900 characters, which is the same hard crop the
            # operator reported on the list rows -- in its last hiding place, and on the one
            # screen a reader opens deliberately to read something in full. `_send` runs the
            # body through `fit()`, which cuts on a line boundary and repeats the nav on every
            # piece, so nothing is lost and the reader can still move.
            return self._send(chat, text, keys, escape=escape)
        payload = {"chat_id": chat, "message_id": message_id, "text": body,
                   "parse_mode": "MarkdownV2",
                   # an explicit [] clears: an empty inline_keyboard is how Telegram is told to
                   # drop the buttons. Every caller states which it means.
                   "reply_markup": {"inline_keyboard": keys}}
        res = self.api.send("editMessageText", payload)
        if not (res or {}).get("ok", True):
            # a message too old to edit, or already edited: say it as a new message rather than
            # leaving the tap looking dead
            return self._send(chat, text, keys, escape=escape)
        return True

    def deliver(self, message: str, digest_json: str) -> int:
        """The `[notify] command`: one message to every Chair channel, with its buttons.

        Returns the number of sends that FAILED, and `main` turns that into the exit code.

        WHY THE COUNT AND NOT A BARE RETURN. The kernel runs this as `[notify] command` and
        reads `returncode == 0` as "the digest was delivered", then advances its cursor so the
        rows are never offered again (service.notify). This function used to swallow every
        failure -- an empty channel list, an unreachable API, a 4096-character overflow -- and
        return None, so the Chair silently stopped receiving the digest while the audit trail
        said it was sent. Measured 2026-11-17: the live 191-row digest renders 43,152 characters
        and 194 buttons against Telegram's caps of 4,096 and 100, so this is not hypothetical.
        A send that did not happen must not be recorded as one that did.
        """
        try:
            rows = json.loads(digest_json) if digest_json else []
        except ValueError:
            rows = []
        text, keys = render_digest(rows)
        channels = (self.k.json("chair-channels").get("channels") or [])
        if not channels:
            print("telegram: no Chair channel is configured ([chair] channels); nothing was "
                  "delivered", file=sys.stderr)
            return 1
        failed = 0
        # THE SYNTHESIZED BRIEFING IS THE MESSAGE. `message` is `briefing.synthesize()` —
        # the Tier-1/Tier-2 executive text the kernel composed — and this used to throw it
        # away whenever `rows` was non-empty, sending the renderer's raw row list instead:
        # the operator got the item dump the synthesis exists to replace, and the briefing
        # the kernel worked to write reached nobody. Now the prose goes out with a compact
        # nav keyboard into the interactive views (Inbox / Approvals / Status); the
        # paginated per-item lists stay pull-only, one tap away. The renderer's text and
        # per-row buttons remain the fallback for a caller that sends rows without prose.
        nav_keys = _render._nav_rows()[:1]
        for chat in channels:
            chat_id = chat.rsplit(":", 1)[-1]
            if (message or "").strip():
                body, send_keys = message, nav_keys
            else:
                body, send_keys = (text if rows else message), keys
            # The body is KERNEL text, and the renderer's own headings use Markdown for
            # emphasis. Telegram parses the whole message as MarkdownV2 -- the parse mode
            # `_escape_markdown` escapes for -- so a single backtick in an incident subject
            # (`holon doctor`, which the kernel emits) opens a code span that never closes and
            # the API rejects the ENTIRE message: 400 "can't parse entities". Measured on the
            # live digest, 202 rows, byte offset 609. `_send` owns the escaping, the mode and
            # the budget, so the digest and every typed reply share one dialect.
            if not self._send(chat_id, body, send_keys):
                # A REFUSAL THE API CALLS PERMANENT IS NOT A RETRY. 403 is "bot was blocked by
                # the user" or "chat not found": it will fail identically on every future tick, so
                # counting it as a failure holds the notify cursor forever and re-sends the whole
                # digest to every HEALTHY chat every two minutes. 5xx and timeouts are retryable
                # and still count. `_send` returns a bool, so the verdict is captured per piece.
                if getattr(self, "_last_send_permanent", False):
                    print(f"telegram: {chat_id} refused permanently "
                          f"({getattr(self, '_last_send_code', '?')}); not retrying it",
                          file=sys.stderr)
                    continue
                failed += 1
                print(f"telegram: send to {chat_id} failed", file=sys.stderr)
        return failed

    # ── inbound ──
    @property
    def heartbeat_file(self) -> Path:
        """The pulse lives beside the poll offset, because they are the same instance state.

        A module constant would be read from `$HOLON_HOME` even in a test run, and a test that
        polled once would make the live poller look freshly alive -- the exact false green this
        check exists to end.
        """
        # Derived from the OFFSET'S NAME, not a constant: the heartbeat must move with the
        # surface, or two pollers write one pulse and `probe` reports one for two.
        return self.offset_file.with_name(
            self.offset_file.name.replace("-offset", "-heartbeat"))

    def _beat(self, error: str = "") -> None:
        """One line of proof that this process is alive and polling.

        Written on every poll, including a failed one: a pulse that stops when the network does
        would look identical to a process that died, and those are different repairs. `errors`
        counts consecutive failures so a poller that is running but cannot reach Telegram is
        distinguishable from one that is not running at all.
        """
        try:
            self._errors = 0 if not error else int(getattr(self, "_errors", 0)) + 1
            self.heartbeat_file.write_text(json.dumps({
                "pid": os.getpid(), "at": time.time(), "errors": self._errors,
                "last_error": error[:200],
                "started": getattr(self, "_started", 0),
                # A rate-limited surface is a working surface, but the operator should see it.
                "flood_waits": int(getattr(self, "_flood_waits", 0)),
                "agent_failures": int(getattr(self, "_agent_failures", 0)),
                "agent_empty": int(getattr(self, "_agent_empty", 0)),
            }))
        except OSError:
            pass            # a read-only instance must not take the poller down with it

    def poll_once(self) -> None:
        try:
            res = self.api.call("getUpdates", {"offset": self._offset(), "timeout": 25})
        except Exception as e:
            self._beat(f"{type(e).__name__}: {e}")
            raise
        if not res.get("ok"):
            self._beat(str(res.get("description") or "getUpdates failed"))
            return
        self._beat()
        # A clean poll resets the outage signature: the NEXT identical failure is a new
        # incident and must log again, not stay silenced by the dedup in `serve`.
        self._poll_err_last, self._poll_err_n = None, 0
        failed = False
        for u in res.get("result", []):
            # THE OFFSET ADVANCES AFTER THE UPDATE IS HANDLED, not before. It used to be the
            # first statement in the loop, which is at-most-once delivery: a crash anywhere below
            # -- a raise in `_callback`, the unit restarting mid-batch -- lost that update
            # permanently, because Telegram will not resend it and the offset on disk already
            # says it was consumed. The Chair's tap then vanished with no trace on any surface.
            # Advancing last means a crash REPLAYS the update instead, which for this surface is
            # safe: every handler is idempotent (a confirm that was already confirmed reports
            # done; an answer already sent is re-asked).
            msg = u.get("message") or {}
            cb = u.get("callback_query") or {}
            chat = (msg.get("chat") or cb.get("from", {}).get("chat") or {}).get("id") \
                or cb.get("message", {}).get("chat", {}).get("id")
            if not chat:
                self._offset(u["update_id"] + 1)
                continue
            identity = f"telegram:{msg.get('from', {}).get('id') or cb.get('from', {}).get('id')}"
            who = self.k.actor(identity)
            if who is None:
                # The kernel did not answer. Say THAT, and do not touch pending state --
                # an outage must not silently cancel a confirmation the Chair armed.
                self._send(chat, "I can't reach the organization right now.\n"
                                 "This is about the connection, not about you.\n"
                                 "Try again in a moment.")
                # CONSUMED, LIKE ANY OTHER HANDLED UPDATE. Telegram re-delivers everything at or
                # above the offset, so a `continue` here answered the same message every cycle
                # forever -- a 25-second loop for as long as the kernel stayed down (D-3).
                self._offset(u["update_id"] + 1)
                continue
            if who != vocab.CHAIR:
                self._send(chat, "This channel is not the Chair's.")
                # A refusal is a handled update (D-3). Without this a stranger's message was
                # answered on every poll, forever, and nothing in the loop could stop it.
                self._offset(u["update_id"] + 1)
                continue
            text = (msg.get("text") or "").strip()
            # WHICH TOPIC SPOKE. A callback carries it on the message it was pressed on; a
            # message carries it directly. Absent in a private chat, which is the common case.
            topic = msg.get("message_thread_id") or (cb.get("message") or {}).get("message_thread_id")
            topic = int(topic) if topic else None
            try:
                self._handle_text(chat, topic, text, cb=cb)
            except Exception as e:
                # A MESSAGE THAT CRASHES ITS HANDLER MUST NOT WEDGE THE POLLER, AND MUST NOT
                # BE CONSUMED EITHER. `serve` caught this a level up, which kept the unit alive
                # and told nobody: the pulse had already been written at the top of the poll
                # with `errors: 0`, so a bot that failed on every message looked perfectly
                # healthy (D-5). Beat the cause, then STOP THE BATCH: the offset is a
                # high-water mark, so handling a LATER update would consume this one, and the
                # contract `test_the_offset_does_not_advance_past_an_update_that_was_not_handled`
                # is that a crash replays rather than loses. `serve` sleeps and retries, and the
                # pulse now says why every time it does.
                failed = True
                self._beat(f"{type(e).__name__}: {e}")
                raise
            # handled: only now is the update consumed
            self._offset(u["update_id"] + 1)
        if not failed:
            # A CLEAN POLL CLEARS THE COUNT. `errors` means consecutive failing polls, so a
            # single bad message must not leave the surface looking broken for ever.
            self._beat()

    def _handle_text(self, chat: int, topic: int | None, text: str, cb: dict | None = None) -> None:
        """One inbound message, routed against the CONVERSATION it arrived in.

        Extracted from `poll_once` so the routing can be tested without a wire, and so the
        `(chat, topic)` key has exactly one place that computes it. The order matters and is
        unchanged: /cancel first, then callbacks, then commands, then a pending prompt, then the
        routing card.
        """
        key = self._key(chat, topic)
        text = (text or "").strip()
        # WHO IS THIS CONVERSATION WITH, AND MAY IT ACT? AD-007's lookup, consulted here because
        # this is the one place every inbound message passes through. A topic with no kernel-made
        # binding is not refused outright -- reading is safe, and the Chair's own private chat has
        # no topic at all -- but `self.topic_employee` records the answer so a write path can see
        # that nobody is bound and refuse rather than default. The census found this lookup with
        # zero callers; this is the caller.
        self.topic_employee = self._who_is_speaking(chat, topic)
        # /cancel is the ONE slash command that must reach the pending handler first.
        # Routing it through _command made it answer "I don't know that one" AND leave
        # the confirmation armed, so the next unrelated message was eaten as a cancel.
        if text.lower() == "/cancel" and key in self.pending:
            self._second_tap(chat, text, topic=topic)
        elif cb:
            self._callback(chat, cb, topic=topic)
        elif text.startswith("/"):
            self._command(chat, text, topic=topic)
        elif key in self.pending:
            self._second_tap(chat, text, topic=topic)
        else:
            # T-4. A sentence first gets an ANSWER -- the kernel's own, from a read. The operator
            # rejected the menu: "I want direct responses if I want to know about something."
            # The worker cannot write, so this needs no confirm; and when it cannot answer, it
            # says so and the card still offers a way forward.
            self._answer_sentence(chat, text, topic=topic)

    def _answer_sentence(self, chat: int, text: str, topic: int | None = None) -> None:
        """Answer a sentence from kernel reads, or fall back to the routing card.

        A worker failure is caught here rather than at the call site: the answer is a CONVENIENCE,
        and a kernel that is down must still leave the reader a way forward -- silence would be
        the old dead end wearing a new name.
        """
        # A topic bound to an employee is a TURN in that agent's conversation, so it takes the
        # lease: two sentences arriving together in one topic must not both be answered at once.
        # A private chat is the Chair's own and is not leased -- there is no agent turn to
        # serialise. A timeout fails CLOSED, so a busy agent says so rather than interleaving.
        if topic and getattr(self, "topic_employee", None):
            try:
                with self._turn(chat, topic):
                    self._answer_locked(chat, text, topic)
            except _threads.TurnLeaseTimeout:
                self._send(chat, "That agent is still answering the last message. "
                                  "Send it again in a moment.",
                           _render._nav_rows(), topic=topic)
            return
        # AN UNBOUND THREAD ASKS WHO YOU MEAN -- ONCE. The operator's ruling: a dialog box, not a
        # dead end and not a silent answer from the read-only worker (which would make the
        # conversational surface behave like the dashboard). Once per thread, because a reader
        # mid-thought must not be taxed for every sentence; after a release the thread asks again.
        # THE DASHBOARD DOES NOT ANSWER SENTENCES. The operator's ruling: two surfaces, two jobs.
        # Without this the read-only worker answered here, and the dashboard became a second
        # conversational surface the moment the split landed -- the same capability in two places,
        # with two allowlists to keep in step.
        if self.surface == "dashboard":
            self._send(chat, "This is the control surface: screens and buttons. To talk to an "
                             "agent, use the conversational bot.",
                       _render._nav_rows(), topic=topic)
            return
        if topic and self.surface == "conversational" and not getattr(self, "topic_employee", None):
            if not self._asked_who(topic):
                body, keys = self._picker()
                self._send(chat, body, keys, topic=topic)
                self._mark_asked_who(topic)
            return
        self._answer_locked(chat, text, topic)

    def _asked_who(self, topic: int) -> bool:
        """Has this thread already been asked? A set, not a flag: one thread asking must not
        silence another, and a restart legitimately asks again."""
        asked = getattr(self, "_asked_who_set", None)
        if asked is None:
            asked = self._asked_who_set = set()
        return int(topic) in asked

    def _mark_asked_who(self, topic: int) -> None:
        self._asked_who(topic)
        self._asked_who_set.add(int(topic))

    def _acps(self):
        """The ACP client, built lazily.

        LAZY BECAUSE A PRIVATE CHAT HAS NO AGENT. Building it in the constructor would spawn a
        model for every reader of the dashboard surface, and the client is a subprocess with a
        credential behind it. Built on the first turn that needs one -- the same shape as
        `_answerer`, and the same reason.
        """
        c = getattr(self, "_acp_client", None)
        if c is None:
            # THE COMMAND COMES FROM CONFIG, AND WITHOUT IT THE CLIENT IS A SHELL. `AcpClient()`
            # with no argument leaves `_raw_runtime` empty, so `start()` refuses with "no runtime
            # is configured" -- the `[conversational] socket` key had a reader in the client and
            # none in the adapter, which is A-1 reappearing inside the row built to fix it.
            #
            # Loaded by PATH, like the three sibling modules: a relative import needs a package
            # context, and this file is also run directly as a script (the unit's ExecStart) and
            # imported top-level by the tests. One loader, both contexts.
            cfg = self.k.config.get("conversational") or {}
            c = _load_acp().AcpClient(
                command=str(cfg.get("socket") or ""),
                max_sessions=int(cfg.get("max_sessions") or 8),
                mediator=self._acp_mediator, home=self.k.home)
            self._acp_client = c
        return c

    def _acp_mediator(self, employee: str, roles, key: str):
        """Wave-3 B.2: compile the `holon enter` governance surface for one `/as` session.

        Returns an `acp_client.SessionContext` — brief v2 markdown+payload, `policy.json`
        (denied write globs + HOLON_* identity), the scope repo as workdir/guard root —
        or None when the kernel cannot answer, in which case the session runs exactly as
        it did before mediation existed (the `_auto_option` gate still applies).

        Altitude is derived, never configured: the executive department's head is `ceo`,
        any other department head is `hod`, everyone else `employee` — the same seats
        `actor_altitude_for` names, read through `emp show`'s own `is_head`/`dept`.
        """
        try:
            from holon.capabilities import brief as brief_mod
            from holon.core import ids
            from holon.execution import policy as pol
            from holon.execution import session as sessions_mod
            from holon.core.topology import TopologyPaths
        except Exception:
            return None
        home = Path(self.k.home)
        try:
            emp = self.k.json("emp", "show", employee) or {}
        except Exception:
            return None
        # `json()` answers {} for "no such employee" AND for "the kernel did not
        # answer" — `ok` is the only thing that tells them apart, and a session
        # mediated for an employee we could not identify is worse than none.
        if not getattr(self.k, "ok", True):
            return None
        dept = str(emp.get("dept") or "")
        is_head = bool(emp.get("is_head"))
        altitude = ("ceo" if dept == vocab.EXECUTIVE and is_head
                    else "hod" if is_head else "employee")
        sid = f"ses_{ids.ulid()}"
        sdir = home / "var" / "sessions" / sid
        scope_label = ""
        guard_root = None
        workdir = ""
        try:
            brief = brief_mod.compile_brief_v2(
                home, altitude=altitude, dept=dept or None,
                task_hint=f"Telegram /as conversation (thread {key})")
            scope_label = str(brief.get("scope") or "holding")
            tp = TopologyPaths(home)
            cand = sessions_mod._repo_root_for_scope(tp, scope_label)
            guard_root = cand if (cand is not None and cand.is_dir()) else None
            workdir = str(guard_root or home)
        except Exception as e:
            print(f"holon-telegram: brief compile for {employee} failed: {e}",
                  file=sys.stderr)
            brief = {"markdown": "", "altitude": altitude, "scope": scope_label}
        policy_doc = {
            "session_id": sid, "driver": "telegram_acp", "surface": "telegram_acp",
            "employee": employee, "altitude": altitude, "scope": scope_label,
            "dept": dept or None, "workdir": workdir,
            "guard_root": str(guard_root) if guard_root else None,
            "denied_write_globs": pol.denied_write_globs(altitude),
            "enforce_guardrail": guard_root is not None and altitude != vocab.CHAIR,
            "note": ("ACP transport carries no per-session env: HOLON_SESSION_ID, "
                     "HOLON_ACTOR_ALTITUDE, HOLON_DEPT, HOLON_PROCESS travel in the "
                     "injected context block and this file, not the process environment."),
        }
        policy_doc["policy_path"] = str(sdir / "policy.json")
        try:
            mod = _load_acp()
            return mod.SessionContext(
                session_id=sid, employee=employee, altitude=altitude,
                scope=scope_label, dept=dept, driver="telegram_acp",
                surface="telegram_acp",
                brief_markdown=str(brief.get("markdown") or ""),
                brief_payload=brief if isinstance(brief, dict) else {},
                policy=policy_doc, session_dir=str(sdir), workdir=workdir,
                guard_roots=[str(guard_root)] if guard_root else [],
                home=str(home),
                started_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        except Exception as e:
            print(f"holon-telegram: session context for {employee} failed: {e}",
                  file=sys.stderr)
            return None

    def _agent_turn(self, text: str, topic: int, employee: str):
        """One turn in a bound agent's conversation, or None to fall through to kernel reads.

        THE CALLER THE CLIENT WAS BUILT FOR. `topic_bindings` maps a topic to an employee; this
        turns the pair into a session and the sentence into a reply. It returns None -- never
        raises -- when there is no runtime, because a broken runtime must leave the reader the
        routing card rather than a dead thread.
        """
        try:
            sess = self._acps().session(str(topic), employee, self._agent_roles(employee))
            reply = sess.turn(text)
            # G-4: one line naming what the agent did, cleared per turn so a stale tool cannot
            # describe a turn that did not run it.
            self._last_tool = str(getattr(sess, "last_tool", "") or "")
            return reply
        except Exception as e:
            # THE REASON IS THE OPERATOR'S NEXT ACTION, SO IT IS KEPT (D-11). This swallowed
            # every failure, and the reader was told only "Rook is unavailable right now" while
            # the cause -- today, a model the plan does not carry -- existed in the error string
            # and was discarded. The full text goes to the journal; a clipped form goes to the
            # phone, because a refusal that cannot say why is the shape this ledger keeps closing.
            self._agent_error = f"{type(e).__name__}: {e}"
            self._last_tool = ""
            print(f"holon-telegram: agent turn failed: {self._agent_error}", file=sys.stderr)
            return None

    def _agent_roles(self, employee: str):
        """The employee's roles, read from the kernel. The scope is derived from these."""
        try:
            emp = self.k.json("emp", "show", employee)
        except Exception:
            return ()
        return (emp or {}).get("roles") or ()

    def _answer_locked(self, chat: int, text: str, topic: int | None = None) -> None:
        """One answer: the agent in a bound topic, or kernel reads otherwise."""
        # A TOPIC BOUND TO AN EMPLOYEE IS THAT AGENT'S CONVERSATION. Tried first, so a bound
        # topic never answers as the read-only worker -- which is the whole difference between a
        # dashboard and a conversation.
        if topic and getattr(self, "topic_employee", None):
            # THE READER KNOWS THE AGENT IS WORKING. A turn can take 120 s; without this the chat
            # is silent for all of it, which is the complaint that started this work (G-2). The
            # keep-alive is a daemon thread and is never awaited.
            self._last_tool = ""
            with _TypingKeepAlive(self, chat, topic):
                reply = self._agent_turn(text, topic, self.topic_employee)
            if reply is not None and not str(reply).strip():
                # AN EMPTY ANSWER IS NOT A DEAD RUNTIME (B-3). `if reply:` sent a model that
                # returned nothing down the unavailable branch, so the reader was told the agent
                # was down and `agent_failures` counted it -- with no journal line, because
                # nothing raised. Three outcomes: answered, empty, unavailable.
                self._agent_empty = int(getattr(self, "_agent_empty", 0)) + 1
                who = self._agent_name(self.topic_employee) or self.topic_employee
                self._send(chat, f"{who} answered nothing.\n\nSay it again, or tap a name to "
                                 f"talk to someone else.",
                           self._picker()[1], topic=topic, mode=None)
                return
            if reply:
                tool = str(getattr(self, "_last_tool", "") or "")
                body = f"🔧 {tool}\n\n{reply}" if tool else reply
                delivered = self._send(chat, body, _render._nav_rows(), escape=False,
                                       topic=topic, markdown=True)
                if not delivered:
                    # A TURN THE KERNEL FILES MUST HAVE REACHED THE READER. The send's verdict was
                    # ignored, so a 403 or a 5xx lost the answer while `_record_turn` wrote it
                    # down as delivered (G-5). Say it in the journal.
                    #
                    # NO RETRY HERE, AND THAT IS THE FIX FOR A DOUBLE-POST. `_send` already
                    # retries the ONE piece that was refused; retrying the whole body from here
                    # re-sent every piece that had arrived, so a 429 on the last piece of a
                    # three-piece reply delivered pieces 1 and 2 twice (measured). A 5xx or a
                    # timeout is not retryable at all -- the request may have been accepted and
                    # the answer lost on the way back (hermes keeps MAY_HAVE_DELIVERED for the
                    # same reason).
                    who = self._agent_name(self.topic_employee) or self.topic_employee
                    print(f"holon-telegram: the answer for {who} did not reach Telegram "
                          f"(code {self._last_send_code})", file=sys.stderr)
                # C-7. The record is written AFTER the reader has the answer, and its failure is
                # swallowed: a turn the kernel could not file is still a turn the operator saw,
                # and the reverse order would lose the answer to a locked database.
                self._record_turn(text, reply, self.topic_employee)
                return
            # THE AGENT IS DOWN, AND THE READER IS TOLD. This used to fall through to the
            # read-only worker, so the dashboard answered inside a topic bound to an agent -- in a
            # voice the reader did not choose, exactly when something was already wrong. The
            # picker is offered because a thread that cannot reach its agent is a thread that
            # needs a different one.
            who = self._agent_name(self.topic_employee) or self.topic_employee
            # A DEAD SESSION IS DROPPED, NOT CACHED (F-5). The client keeps one session per
            # thread, so a runtime that failed once was retried forever with the same cached
            # object; dropping it means the next sentence re-creates it, which is the only way a
            # runtime that comes back is ever picked up. Hermes resets session state on a failed
            # turn for the same reason.
            self._agent_failures = int(getattr(self, "_agent_failures", 0)) + 1
            try:
                self._acps().forget_thread(topic)
            except Exception:
                pass            # the drop is best-effort; the report below is the point
            body, keys = self._picker()
            # PLAIN PROSE: this path sends `mode=None`, so MarkdownV2 markers -- the backticks the
            # picker used and the `_..._` around the reason -- arrived as characters, and the
            # operator's screenshot read `right now\.` and `\`\[conversational\] agents\`\``.
            # F-2/F-3. The reason is the runtime's own sentence; the class name belongs to the
            # journal, which `_agent_error` still carries.
            why = (str(getattr(self, "_agent_error", "") or "")
                   .split(":", 1)[-1].strip())[:200]
            self._send(chat, f"{who} is unavailable right now."
                             + (f"\n\n{why}" if why else "")
                             + f"\n\n{body}", keys, topic=topic, mode=None)
            return
        try:
            answer = self._answerer().ask(text)
        except Exception:
            body, keys = _render.screen("route")
            self._send(chat, body, keys, escape=False, topic=topic)
            return
        body = f"{answer}\n\n_{answer.basis}_" if answer.basis else str(answer)
        self._send(chat, body, _render._nav_rows(), escape=False, topic=topic, mode=None)

    def _record_turn(self, sentence: str, reply: str, employee: str) -> str | None:
        """C-7. File one agent turn in the kernel's message log, both directions.

        THE RULING (Q10): *"both directions, kernel-recorded."* A turn that writes nothing leaves
        the organisation unable to audit its own conversations -- the phone held the only copy, and
        a phone is not a record.

        The shape is the kernel's existing thread rule rather than a new one: the sentence is a
        `dm` from the Chair to `emp:<id>`, and the answer is an `answer` to THAT message, which
        `Work.reply` files in the same thread and acks. `holon msg thread <id>` then shows both
        sides, and either party's inbox reaches it.

        **The kinds are the safety property, not a style choice.** `_pending_messages` re-offers
        every unacked `question`, `request`, `dm` or `proposal` addressed TO the Chair on EVERY
        heartbeat until something advances the cursor (`service.py:5882`) — UX Wave 1 widened
        the set so the organization's mail to its owner is never hidden. A turn filed as a
        `question`/`request` TO the Chair would put the whole conversation back into the digest
        forever -- the surface chasing its own history. This record's `dm` is addressed to
        `emp:<id>`, not to the Chair, so the selector never sees it; `answer` is the reply kind
        and is not in the chased set either.

        Returns the sentence's message id, or None. Never raises: the record is a consequence of
        the turn, and a kernel that refuses the write must not cost the reader their answer.
        """
        try:
            raw = self.k.run("msg", "send", f"emp:{employee}", sentence,
                             "--kind", "dm", "--literal")
            mid = (json.loads(raw) or {}).get("id") if raw.strip().startswith("{") else None
            if not mid:
                return None
            # NO `--kind` HERE, AND THAT IS THE MEASURED PART. `msg reply` takes only the id, the
            # body and `--literal` (`cli.py:2854`); `Work.reply` hardcodes `kind="answer"` as the
            # default, so the flag does not exist and argparse refuses the whole call. The first
            # draft passed it, the `except` below swallowed the usage error, and the sentence was
            # filed with no answer beside it -- a record that looks written and is half empty.
            # Found by driving the real method against a real kernel, which no stub could show.
            #
            # `--as emp:<id>` IS WHAT MAKES THE RECORD TRUE. This process holds the Chair key, so
            # without it the answer is filed `chair -> chair`: the record says the Chair answered
            # the Chair, and the agent who actually answered is absent from the only durable copy
            # of the conversation. With it the thread reads `emp:<id> -> chair`, which is what
            # happened. `_me` permits the Chair to name an employee; an employee key may not name
            # another, so this cannot be used to forge a body's voice from inside the sandbox.
            self.k.run("msg", "reply", mid, reply, "--as", employee, "--literal")
            return str(mid)
        except Exception:
            # The turn already reached the reader. A record that cannot be written is reported by
            # the kernel's own doctor, not by breaking the conversation it was meant to record.
            return None

    def _command(self, chat: int, text: str, topic: int | None = None) -> None:
        parts = text.split()
        cmd, args = parts[0].lower(), parts[1:]
        if cmd in ("/start", "/help"):
            # One nav vocabulary for every message: the renderer's two rows (nine buttons),
            # the same the screens carry. /help had its own [Status][Approvals] pair.
            body, keys = (
                __doc__.split("## What you can do with it")[-1] + _gov.help_addendum(),
                _render._nav_rows(),
            )
        elif cmd == "/status":
            # These three used to answer with `k.run` stdout -- raw kernel JSON on the
            # phone (measured: /status 5,875 B cut mid-JSON, /board 22,782 B). They take
            # the same screens the nav buttons serve: one renderer, one vocabulary.
            body, keys = self._screen("status")
        elif cmd == "/as" and topic and args:
            # C-6. THE OPERATOR'S OWN REQUIREMENT: *"Support multiple threads rather than one
            # session per agent, including a slash command to switch the active agent role within
            # an existing thread."* `bind_topic` refuses a re-bind ("unbind it first, explicitly"),
            # so this is the two verbs in the one order that cannot leave a topic bound to two
            # people -- and it drops the runtime's cached session for the thread, because a
            # session keyed `(thread, agent)` that is not dropped answers as the agent who left.
            body, keys = self._repoint_thread(chat, topic, args[0])
        elif cmd == "/as":
            # A private chat is the Chair's own and binds to nobody; there is no thread to switch.
            body = ("`/as` switches which agent a thread talks to -- use it inside a thread. "
                    "In here you are already talking to the Chair.")
            keys = _render._nav_rows()
        elif cmd == "/board":
            home_dir = getattr(self.k, "home", None) or os.environ.get("HOLON_HOME") or str(Path.home() / "holon")
            from holon.core.topology import layout_mode as _layout_mode
            if _layout_mode(home_dir) == "multi_repo":
                gov_map = self.__dict__.setdefault("_gov_hashes", {})
                body, keys = _gov.render_board_screen(home_dir, hash_map=gov_map)
                self._send(chat, body, keys or _render._nav_rows(), escape=False, topic=topic)
                return
            body, keys = self._screen("board")
        elif cmd == "/leverage":
            home_dir = getattr(self.k, "home", None) or os.environ.get("HOLON_HOME") or str(Path.home() / "holon")
            body, keys = _gov.render_leverage_screen(home_dir)
            self._send(chat, body, keys or _render._nav_rows(), escape=False, topic=topic)
            return
        elif cmd == "/permits":
            home_dir = getattr(self.k, "home", None) or os.environ.get("HOLON_HOME") or str(Path.home() / "holon")
            gov_map = self.__dict__.setdefault("_gov_hashes", {})
            body, keys = _gov.render_permits_screen(home_dir, hash_map=gov_map)
            self._send(chat, body, keys or _render._nav_rows(), escape=False, topic=topic)
            return
        elif cmd == "/approvals":
            body, keys = self._screen("approvals")
        elif cmd == "/window":
            # R5. The screen existed, was registered, and was reachable from nowhere -- no slash
            # command, no nav button. `holon window --hours N` already computes it, and "what
            # happened while I was away" is the closest thing on the surface to the trajectory the
            # operator asked for, so it gets a caller rather than a deletion.
            arg = args[0] if args else ""
            body, keys = self._screen("window", chat_key=self._key(chat, topic),
                                      **({"hours": arg} if arg else {}))
        elif cmd == "/stop":
            # G-8. A true mid-turn interrupt needs the poll loop to read updates while a turn
            # blocks, which it does not; this is the honest reset -- drop the thread's sessions
            # so the next sentence starts clean, and say which of the two happened.
            if not topic:
                body, keys = ("/stop works inside a thread: it ends the session that thread is "
                              "talking to.", _render._nav_rows())
                self._send(chat, body, keys, topic=topic)
                return
            try:
                dropped = int(self._acps().forget_thread(topic) or 0)
            except Exception as e:
                body, keys = (f"The runtime would not let go: {type(e).__name__}.",
                              _render._nav_rows())
                self._send(chat, body, keys, topic=topic)
                return
            body = ("Nothing to stop." if not dropped
                    else "Stopped. The next sentence starts a new session.")
            self._send(chat, body, _render._nav_rows(), topic=topic)
            return
        elif cmd == "/agents":
            # R4. The conversational half's front door: who can be talked to. Retired employees
            # are filtered by the adapter rather than offered and then refused -- a button that
            # leads to a refusal is worse than an absent button.
            if self.surface != "conversational":
                # D-7: the dashboard must not offer a thread it will refuse to talk in.
                body, keys = self._agents_door()
                self._send(chat, body, keys, topic=topic)
                return
            rows = self.k.json("emp", "list")
            allowed = self.conversational_agents
            people = [r for r in (rows if isinstance(rows, list) else [])
                      if isinstance(r, dict) and r.get("status") in ("active", "probation")
                      and r.get("id") in allowed]
            body, keys = _render.screen("agents", rows=people)
        elif cmd == "/authority":
            # T-1. The screen that says why the queue does not move. It is its own command
            # because it answers a different question from `/approvals`: that one says WHAT is
            # waiting, this one says why it can only ever be you.
            body, keys = self._screen("authority")
        elif cmd == "/digest":
            # `--all`, because the notify cursor moves when a digest is SENT -- and a Chair
            # who asks "what needs me" wants what is still unanswered, not what has not been
            # announced. The two are different facts and the cursor tracks the second one.
            rows = self.k.json("digest", "--all")
            body, keys = render_digest(rows) if isinstance(rows, list) else ("Nothing needs you.", None)
        elif cmd == "/msg" and len(args) >= 2:
            # `Holon.run` always passes --json, so the reply is an OBJECT. Handed to the wire
            # as-is the reader got `{"sent": true, "id": ...}` where a sentence belongs.
            body = _render.human(self.k.run("msg", "reply", args[0], " ".join(args[1:])))
            keys = _render._nav_rows()
        else:
            body, keys = "I don't know that one. /help lists what I can do.", None
        # One send path, one dialect: `_send` escapes for MarkdownV2, budgets the text and keeps
        # the buttons. The old tail hand-rolled the escape and a `[:3900]` cut, which is how a
        # long /status could split a `\X` pair into a 400.
        self._send(chat, body, keys, escape=False, topic=topic)

    def _callback(self, chat: int, cb: dict, topic: int | None = None) -> None:
        data, msg_id = cb.get("data", ""), (cb.get("message") or {}).get("message_id")
        # callback data is `namespace:action:id` -- THREE parts, and splitting it into two
        # silently turns "act:reply:msg_01M…" into the action "reply" with the id "msg_01M…"
        # glued to it, which is how a reply button ends up answering the wrong message.
        parts = data.split(":", 2)
        ns = parts[0]
        action = parts[1] if len(parts) > 1 else ""
        rid = parts[2] if len(parts) > 2 else ""
        if ns == "bind":
            # THE PICKER'S TAP. `bind:<employee>` binds the thread you are ALREADY in; `agent:`
            # opens a new one. Two namespaces, two meanings -- a tap cannot do both.
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"]})
            emp = (rid or action or "").strip()
            if not emp or emp not in self.conversational_agents:
                self._send(chat, "That agent is not reachable from the phone.",
                           _render._nav_rows(), topic=topic)
                return
            ok, msg = self._bind_topic(chat, int(topic or 0), emp,
                                       title=self._agent_name(emp) or "")
            if not ok:
                self._send(chat, f"Could not bind this thread: {msg}",
                           _render._nav_rows(), topic=topic)
                return
            self.topic_employee = emp
            body, keys = self._switch_rows(int(topic or 0))
            self._send(chat, f"{msg}.\n{body}", keys, topic=topic)
            return
        if ns == "pick":
            # the Switch agent button: back to the picker, in the same thread.
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"]})
            body, keys = self._picker()
            self._send(chat, body, keys, topic=int(rid or topic or 0))
            return
        if ns == "agent" and action == "release":
            # The close button. `_unbind_topic` existed with no caller: a topic that is bound and
            # then abandoned would hold its agent forever, and the only exit was a terminal.
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"]})
            released = int(rid) if rid.isdigit() else 0
            ok, msg = self._unbind_topic(chat, released)
            # A RELEASED THREAD DROPS ITS RUNTIME SESSIONS TOO. Unbinding moves the binding;
            # without this the agent's session stays cached under the thread, and a later `/as`
            # or a stale session could resume a conversation the Chair closed. Same drop, same
            # reason as `/as`: the binding moved, so the session must follow it.
            self._forget_session(released)
            self._send(chat, msg, _render._nav_rows(), topic=topic)
            return
        if ns == "agent":
            # R4. THE CALLER THE CENSUS WAS MISSING. `_new_topic` and `_bind_topic` existed and
            # nothing called them -- the same defect this row exists to fix, one row later. A tap
            # on an agent opens a topic and binds it, in that order: a topic that failed to be
            # created is never bound to anyone.
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"]})
            if self.surface != "conversational":
                # D-7: no topic is created on a surface that cannot hold the conversation.
                body, keys = self._agents_door()
                self._send(chat, body, keys, topic=topic)
                return
            # `agent:<employee>` splits into two parts, so the id is `action`, not `rid` -- and
            # `agent:release:<topic>` splits into three, where the topic is. Reading `rid` for
            # both is how the first draft answered "that button carried no agent" to a correct tap.
            emp = (action if action != "release" else "").strip() or (rid or "").strip()
            # THE ALLOWLIST IS CHECKED BEFORE THE TOPIC IS CREATED. A tap on an id that is not in
            # `[conversational] agents` must not produce a topic at all -- an unbound topic is
            # AD-007's "refuse, never default", and a topic that exists with no employee in it is
            # a conversation that answers as nobody.
            if emp and emp not in self.conversational_agents:
                self._send(chat, f"{emp} is not reachable from the phone. "
                                  f"The allowlist is in {ALLOWLIST}.",
                           _render._nav_rows(), topic=topic)
                return
            if not emp:
                self._send(chat, "That button carried no agent.", _render._nav_rows(), topic=topic)
                return
            thread, why = self._new_topic(chat, self._agent_name(emp) or emp)
            if thread is None:
                self._send(chat, f"I could not open a thread with {emp}: {why}",
                           _render._nav_rows(), topic=topic)
                return
            ok, msg = self._bind_topic(chat, thread, emp, title=self._agent_name(emp) or "")
            if not ok:
                # The topic exists but is unbound: say so, and do not leave a topic that answers
                # as nobody. AD-007's refuse-don't-default applies to the adapter's own mistakes.
                self._send(chat, f"Opened the thread but could not bind it: {msg}",
                           _render._nav_rows(), topic=thread)
                return
            self._send(chat, f"{msg}.\nSpeak here and it reaches them.",
                       _render._nav_rows(), topic=thread)
            return
        if ns == "gov":
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"]})
            home_dir = getattr(self.k, "home", None) or os.environ.get("HOLON_HOME") or str(Path.home() / "holon")
            gov_map = self.__dict__.setdefault("_gov_hashes", {})
            is_confirm = action == "revoke_confirm"
            body, keys, _ok = _gov.handle_governance_callback(
                home_dir, data, actor_is_chair=True, confirmed=is_confirm, hash_map=gov_map
            )
            self._edit(chat, msg_id, body, keys or _render._nav_rows(), escape=False)
            return
        if ns == "nav":
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"]})
            # THE TAP'S OWN ARGUMENT HAS TO REACH THE SCREEN. The renderer emits
            # `nav:<screen>:page:<n>` and `nav:people:dept:<slug>`, and this called
            # `self._screen(action, chat_key=chat)` -- dropping `rid`, so every paging arrow
            # re-rendered page 1 and every department button was a no-op. Measured 2026-11-22:
            # a screen past 12 rows was unreachable.
            page, kw = 0, {}
            if rid.startswith("page:"):
                try:
                    page = max(0, int(rid.split(":", 1)[1]))
                except ValueError:
                    page = 0
            elif rid.startswith("dept:"):
                kw["dept"] = rid.split(":", 1)[1]
            elif rid == "all":
                # The approvals toggle: whose queue you are reading is the first fact about it.
                kw["mine"] = "all"
            body, keys = self._screen(action, page=page, chat_key=self._key(chat, topic), **kw)
            self._edit(chat, msg_id, body, keys, escape=False)
            return
        # EVERY mutating action takes two taps. The first one asks; the second one does.
        # (finding R4: a single mis-tap on a phone destroys work and there is no undo)
        wait = self.pending.get(self._key(chat, topic))
        if wait and wait.get("mode") == "confirm" and wait.get("data") == data:
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"], "text": "done"})
            self.pending.pop(self._key(chat, topic), None)
            self._save_pending()
            body, keys = self._act(data)
            self._edit(chat, msg_id, body, keys or _render._nav_rows(), escape=False)
            return
        if ns == "open":
            # A GROUP button: "Open · 85" opens the incidents in one failure class. It has to be
            # routed BEFORE the confirm gate -- a read is not a change, and the old fall-through
            # turned it into `holon task show "doctor reports"`, which is not a task id and
            # shows nothing. That was the only way into the 216 incidents in the digest.
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"]})
            kind, key = action, rid
            if kind == "incidents":
                rows = self.k.json("digest", "--all", "--json") or []
                # the class arrived clipped to Telegram's callback cap; match it back
                key = self._unclip(key, {_render.failure_class(r) for r in rows} |
                                   {_render.failure_class(r) for r in rows if r})
                rows = [r for r in rows if _render.failure_class(r) == key]
                body, keys = _render.screen("incidents", rows, page=0)
                self._send(chat, body, keys, escape=False, topic=topic)
                return
            if kind == "thread":
                # T-15. A thread is reachable only by typing its id, which the phone never shows.
                body, keys = self._screen("thread", chat_key=self._key(chat, topic), id=key)
                self._edit(chat, msg_id, body, keys, escape=False)
                return
            if kind == "board":
                # T-12. One door per stage on the board.
                body, keys = self._screen("board", chat_key=self._key(chat, topic), stage=key)
                self._edit(chat, msg_id, body, keys, escape=False)
                return
            self._send(chat, f"I don't know how to open {kind}.")
            return
        # /cancel and the ✖ button land here: drop the arming and say so.
        if ns == "act" and action == "cancel":
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"]})
            had = self.pending.pop(self._key(chat, topic), None)
            self._save_pending()
            body, keys = "Cancelled." , _render._nav_rows()
            if had and had.get("mode") == "confirm":
                body = f"Cancelled: {had.get('verb')} {had.get('id')}. Nothing was changed."
            self._edit(chat, msg_id, body, keys)
            return
        # A READ is not a change: `act:show` opens one item and must never arm the two-tap gate.
        # The old code sent it through the confirm branch, so "Read" asked
        # "Press again to confirm -- this changes work" about opening a document.
        if ns == "act" and action == "ack":
            # An acknowledgement IS a write: it records that a human saw a message. Two taps,
            # like every other mutation.
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"],
                                                  "text": "Press Confirm to acknowledge."})
            self.pending[self._key(chat, topic)] = {"mode": "confirm", "data": data, "verb": "acknowledge",
                                  "id": rid, "message_id": msg_id}
            self._save_pending()
            self._edit(chat, msg_id,
                       "Acknowledge this message?\n\nPress Confirm, or type /cancel.",
                       self._confirm_rows(data))
            return
        if ns == "act" and action == "show":
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"]})
            body, keys = self._act(data)
            self._edit(chat, msg_id, body, keys or _render._nav_rows(), escape=False)
            return
        # A question wants an ANSWER, not a confirmation: the second step is typing it.
        # The renderer emits `act:answer`; this checked `action == "reply"`, a name render.py
        # stopped emitting. So every Answer button fell through to the confirm gate and then
        # to `task show` -- tapping Answer asked "Press again to confirm" and then showed the
        # item instead of asking the question. tests/test_telegram_surface.py documents the
        # rename while the handler still read the old name; that is exactly the kind of
        # cross-seam drift the button contract test now catches.
        if ns == "act" and action in ("answer", "reply"):
            self.pending[self._key(chat, topic)] = {"mode": "input", "verb": action, "id": rid}
            self._save_pending()
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"],
                                                  "text": "Send your answer."})
            # T-18. A pending prompt with no inline cancel is one you escape by typing -- the
            # phone's only way out is a command the reader has to remember.
            self._send(chat, "What is your answer? Type it here, or press Cancel.",
                       [[_render._button("✖ Cancel", "act:cancel")]] + _render._nav_rows(),
                       topic=topic)
            return
        self.pending[self._key(chat, topic)] = {"mode": "confirm", "data": data, "verb": action, "id": rid,
                              "message_id": msg_id}
        self._save_pending()
        self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"],
                                              "text": "Press Confirm to do it — this changes work."})
        # THE FIRST TAP MUST CHANGE THE MESSAGE YOU TAPPED, AND KEEP ITS BUTTONS. This only sent a
        # NEW text, so on a phone the tap looked dead: the screen scrolled on by one line and the
        # button you pressed still read "Approve", inviting a third tap that did nothing (measured
        # 2026-11-20: the Chair pressed Approve and reported "nothing changed or worked").
        # Editing the tapped message in place is the one signal that cannot be scrolled past --
        # but `editMessageText` without `reply_markup` REMOVES the inline keyboard, so the first
        # version of this fix told the reader to "press the same button again" about a button it
        # had just deleted. The confirm row is rebuilt here, and its Confirm button carries the
        # original `data`, which is what the second-tap check compares.
        confirm_text = f"Confirm: {action} {rid}. Press Confirm, or type /cancel."
        self._edit(chat, msg_id, confirm_text, self._confirm_rows(data))

    def _second_tap(self, chat: int, text: str, topic: int | None = None) -> None:
        """A typed message either ANSWERS a pending question or CANCELS a pending tap.

        It never guesses: an answer is sent only where an answer was asked for, and
        anything else typed while a confirmation is pending cancels it.
        """
        wait = self.pending.pop(self._key(chat, topic), None)
        self._save_pending()
        if not wait:
            self._send(chat, "Nothing is waiting for an answer.", topic=topic)
            return
        if text.strip().lower() == "/cancel":
            self._send(chat, "Cancelled.", topic=topic)
            return
        if wait.get("mode") == "input":
            # THE ID DECIDES THE VERB, NOT THE BUTTON. `act:answer` arms one prompt for every
            # owed row, and the row's id says what it is: `msg_*` is a message (answer in its
            # thread with `msg reply`), everything else is work (answer the planner's question
            # with `task answer`). This used to run `msg reply` unconditionally, so the Answer
            # button on a `tsk_*` question failed with "no message tsk_…" — the defect the UX
            # recon measured on the live surface.
            rid = str(wait.get("id") or "")
            if rid.startswith("msg_"):
                out = self.k.run("msg", "reply", rid, text.strip())
                fallback = "Sent."
            else:
                out = self.k.run("task", "answer", rid, text.strip())
                fallback = "Answered."
            body = _render.human(out, fallback=fallback)
            self._send(chat, body, _render._nav_rows(), topic=topic)
            return
        self.api.send("sendMessage", {"chat_id": chat,
                                      **({"message_thread_id": topic} if topic else {}),
                                      "text": f"Cancelled: {wait.get('verb')} {wait.get('id')}"})

    def _act(self, data: str) -> tuple[str, list[list[dict]]]:
        """What a tapped action DOES and what it then SHOWS: a rendered screen, both times.

        The old tail returned `Holon.run` stdout, so a confirmation answered with
        `{"work": {"cancelled": 13...` cut mid-object -- and `act:show` answered with a raw
        JSON dump that was the only way to reach an item's real content. Reads and writes now
        both land in the renderer's item screen, with the body from `task show --json`'s
        fields rather than a `[:3900]` slice of a JSON blob.
        """
        parts = data.split(":")
        action = parts[1] if len(parts) > 1 else ""
        # `act:hr:<verb>:<target>:<arg>` is a FOUR-segment callback, so `parts[1]` is the GROUP
        # ("hr") and the verb is one level deeper. Reading `action == "hire"` here would never
        # match, which is exactly what the first draft did: every hr button fell through to
        # "I don't know how to hr that".
        group = parts[2] if (action == "hr" and len(parts) > 2) else ""
        if group:
            action = group
            rest = parts[3:]
        else:
            rest = parts[2:]
        rid = rest[0] if rest else ""
        slot = rest[1] if len(rest) > 1 else ""
        if action == "ack":
            out = self.k.run("msg", "ack", rid)
            if not getattr(self.k, "ok", True):
                return _render.absence("error", reason=out[:200])
            return _render.human(out, fallback="Acknowledged.")
        if action == "hire":
            # T-1. `hr hire` takes a department and a slot; the phone passes them through the
            # callback's third field, because a button that opens a form it cannot fill is a dead
            # end. The default slot is the one the screen reported as vacant.
            out = self.k.run("hr", "hire", rid, slot or "charter")
            if not getattr(self.k, "ok", True):
                return _render.absence("error", reason=out[:200])
            return _render.human(out, fallback="Hired.")
        if action == "authority":
            # T-1. Widening is a WRITE with a blast radius -- it changes who may sign what -- so
            # it takes the two-tap gate like every other mutation, and it refuses without a target
            # and a grade rather than guessing either.
            if not rid or not slot:
                # The renderer appends its own full stop, so the reason must not end with one.
                return _render.absence(
                    "error",
                    reason="a widen needs a person and a grade. Nothing was changed. "
                           "Use `holon hr authority <emp> <class> <grade> <reason>`")
            out = self.k.run("hr", "authority", rid, "*", slot,
                             "widened from the phone after the authority screen")
            if not getattr(self.k, "ok", True):
                return _render.absence("error", reason=out[:200])
            return _render.human(out, fallback="Authority widened.")
        if action == "approve":
            out = self.k.run("plan", "approve", rid)
            # `getattr` for the same reason `_k` uses it: a test double need not carry a
            # verdict, and an absent verdict reads as "the call answered" -- which is what a
            # double means. See `Bot._k`.
            refused = not getattr(self.k, "ok", True)
            # A WRITE THAT FAILED MUST SAY SO. The approval used to answer with the command's
            # stdout, so a refusal was visible -- ugly, but visible. Re-rendering the item on
            # every path would have replaced a refusal with the unchanged item, which is the
            # surface saying "done" about work it did not do. `Holon.run` marks a non-JSON
            # answer as a failure; that is the one case that must not fall through to the item.
            if refused:
                return _render.absence("error", reason=out[:200])
            return self._item_screen(rid, kind=_render.DECISION)
        if action == "retry":
            # `task retry` gives failed work another execution attempt — the item screen's
            # Retry button lands here after the two-tap gate like every mutation.
            out = self.k.run("task", "retry", rid)
            if not getattr(self.k, "ok", True):
                return _render.absence("error", reason=out[:200])
            return self._item_screen(rid)
        if action == "cancelwork":
            # `act:cancel` is already the prompt-cancel verb, so work cancellation rides its
            # own action name — a button that shares a verb with "never mind" cancels the
            # wrong thing.
            out = self.k.run("task", "cancel", rid)
            if not getattr(self.k, "ok", True):
                return _render.absence("error", reason=out[:200])
            return self._item_screen(rid)
        if action == "triage":
            # Batch-triage one incident cause: `ux act triage` dry-runs unless --apply, and
            # the two-tap gate this handler sits behind IS the confirm, so the call carries
            # it explicitly. A cause with nothing older than a day cancels nothing.
            out = self.k.run("ux", "act", "triage", rid, "--older-than-hours", "24",
                             "--apply", "--confirm")
            if not getattr(self.k, "ok", True):
                return _render.absence("error", reason=out[:200])
            return _render.human(out, fallback="Triaged.")
        if action in ("reject", "show", ""):
            return self._item_screen(rid)
        return (f"I don't know how to {action} that. It is not one of approve, reject or show.",
                _render._nav_rows())

    @staticmethod
    def _unclip(short: str, candidates) -> str:
        """A clipped callback resolved back to the value it stands for.

        The renderer clips a long failure class or department slug to Telegram's 64-byte cap and
        appends a hash. This recomputes that hash over the values the kernel just gave and
        returns the one it matches -- so it survives a restart, unlike an in-memory map, and two
        classes sharing a prefix stay distinct instead of both opening the first.
        """
        text = str(short or "")
        # The clipped form is `<value-truncated>~<8 hex>`. Recognise it by SHAPE rather than by
        # splitting on a colon: a failure class is ordinary prose and may hold no colon at all,
        # and requiring one made every one of them unresolvable.
        _head, sep, tail = text.rpartition("~")
        if not sep or not re.fullmatch(r"[0-9a-f]{8}", tail):
            return text
        tail_hash = tail
        for value in candidates:
            if _render.callback_hash(value) == tail_hash:
                return str(value)
        return text            # nothing matched: leave it, and the caller says it cannot

    def _row_kind(self, rid: str) -> str:
        """The kind the DIGEST gave this row: the reader's own word for it, from the kernel.

        One kernel call per item opened. It is the honest source: the digest already classified
        the row, and re-deriving the kind from the work's stage statuses would restate the
        kernel's vocabulary in the adapter -- the duplication `lint surface.vocab` refuses, and
        one that goes silently stale the day the kernel renames a status.
        """
        try:
            rows = self._k("digest", "--all", "--json")
        except _KernelDown:
            return ""
        for row in (rows if isinstance(rows, list) else []):
            if isinstance(row, dict) and _render._id(row) == rid:
                return _render._kind(row)
        return ""

    def _item_screen(self, rid: str, kind: str | None = None) -> tuple[str, list[list[dict]]]:
        """One item, rendered: its title, the facts a reader acts on, and its id at the end.

        A read (`act:show`) and a write's confirmation use the SAME renderer, so the item a
        reader opens and the item they just approved look like one surface. A work row the
        kernel no longer has renders the `gone` absence, which says what happened; a kernel
        that did not answer renders `kernel_down`, which says nothing was changed.
        """
        try:
            raw = self._k("task", "show", rid, "--json")
        except _KernelDown:
            return _render.absence("kernel_down")
        data = raw if isinstance(raw, dict) else {}
        if kind is None:
            # The kind is the one the DIGEST gave this row, not one re-derived from the work's
            # stage statuses: the reader tapped a row that said Decision or Incident, and the
            # buttons on the item they land on must be that row's buttons. Restating the kernel's
            # status vocabulary here to work it out is what `lint surface.vocab` refuses, and a
            # rename would leave this reading a word the kernel no longer emits.
            kind = self._row_kind(rid) or "work"
        work = (data.get("work") or {})
        if not work.get("id"):
            return _render.absence("gone", detail=f"{rid} is no longer in the work graph.")
        # The buttons a reader gets depend on the KIND, and the kind is the open stage: an
        # approve stage waiting is a decision, everything else is work. The renderer decides
        # which buttons a kind carries (render.py `_SCREENS`), so this only names the kind.
        rows = [{"id": work.get("id"), "kind": kind,
                 "text": work.get("title") or work.get("intent") or rid,
                 "action": None}]
        fields = [("status", work.get("status")), ("assignee", work.get("assignee")),
                  ("dept", work.get("dept_id")), ("risk", work.get("risk")),
                  ("due", work.get("due")), ("source", work.get("source"))]
        fields = [(k, v) for k, v in fields if v]
        body = [l for l in [
            f"intent: {work.get('intent')}" if work.get("intent") else "",
            f"acceptance: {work.get('acceptance')}" if work.get("acceptance") else "",
        ] if l]
        # WHICH CONTROLS THE ITEM OFFERS is the adapter's call — it holds the work row —
        # and the renderer only draws them. A needs_input work gets Answer, a failed one
        # Retry, a live one Cancel; a DECISION keeps its Approve/Reject pair. The flags
        # travel as data so the renderer never restates a status word (surface.vocab).
        status = str(work.get("status") or "")
        can = {
            "answer": status == "needs_input" or kind == _render.QUESTION,
            "retry": status == "failed",
            "cancel": status in ("open", "waiting", "blocked", "needs_input"),
        }
        return _render.screen("item", rows, id=rid, fields=fields, body=body,
                              subject=work.get("title") or "", can=can)

    def _screen(self, name: str, page: int = 0, chat_key=None,
                **kw) -> tuple[str, list[list[dict]]]:
        """`chat_key` is a CONVERSATION -- `(chat, topic)` -- or a bare chat id from a caller that
        has no topic. Both are accepted so the thirty-odd call sites that pass a chat id keep
        working while the ones that know the topic pass the pair. The nav stack is keyed by it, so
        two topics of one group keep two histories instead of overwriting each other's Back."""
        """One screen, or the one absence that says the kernel did not answer."""
        try:
            return self._screen_inner(name, page=page, chat_key=chat_key, **kw)
        except _KernelDown:
            self._last_failure = "the kernel did not answer"
            return _render.absence("kernel_down")
        except Exception as e:                  # a screen that raises must not kill the poller
            self._last_failure = f"{type(e).__name__}: {e}"[:300]
            return _render.absence("error", reason=self._last_failure)

    def _screen_inner(self, name: str, page: int = 0,
                chat_key: int | None = None, **kw) -> tuple[str, list[list[dict]]]:
        """Every screen the renderer's nav row can ask for, served by the renderer.

        THE DEFECT THIS REPLACES. `_screen` handled four names -- board, approvals, digest,
        status -- and fell through to `holon status` for everything else. The renderer emits
        nine: home, inbox, incidents, approvals, people, health, back, details, refresh. So
        eight of nine buttons the reader actually taps showed a status screen, including
        [Incidents] -- the only way into the 216 incidents that make up most of the digest.
        A nav row is a promise, and eight of the nine promises were lies.

        It now asks the renderer, which owns every screen, and the kernel's rows are the only
        input: `tests/test_tg_render.py` guards what each screen renders, so this function has
        one job per screen -- fetch the rows -- and no rendering left of its own.
        """
        # remember where we are, so `back` has somewhere to go
        if chat_key is not None and name not in ("back", "refresh", "details"):
            hist = self._nav_stack.setdefault(chat_key, [])
            if not hist or hist[-1] != name:
                hist.append(name)
        if name == "digest" or name == "inbox":
            return render_digest(self._k("digest", "--all", "--json") or [])
        if name == "incidents":
            return _render.screen("incidents", self._k("digest", "--all", "--json") or [],
                                  page=int(page or 0))
        if name == "approvals" or (name == "open" and kw.get("approver")):
            # The plan queue, ALL approvers -- not only the Chair-routed digest rows. The
            # screen used to read `digest --all` rows filtered to DECISION, so an approval
            # routed to a department head (the first employee with authority >= grade) was
            # invisible here while `plan queue` showed it: measured 2026-11-20, the screen
            # said "Nothing needs you" with two emp-routed approvals owed. The renderer's
            # rows are digest-shaped, so the queue rows are mapped: id/grade/title/approver.
            # The kind is the renderer's own constant, never a restated literal (surface.vocab).
            # THE VIEW IS A CHOICE AND THE DEFAULT IS YOURS. The queue asked `--approver all`
            # and labelled nothing, so 218 Chair-routed rows and 2 emp-routed ones were one
            # undifferentiated list of 220 (measured read-only, 2026-11-23). "all" is one tap away.
            # `vocab.CHAIR`, not the literal: this adapter may not restate a kernel enumeration
            # (lint `surface.vocab`), and a rename in the kernel must fail here rather than render
            # a queue of nobody's.
            want = "all" if str(kw.get("mine") or "").strip().lower() == "all" else "yours"
            q = self._k("plan", "queue", "--approver",
                        "all" if want == "all" else vocab.CHAIR)
            rows = []
            for a in (q if isinstance(q, list) else []):
                if not isinstance(a, dict):
                    continue
                # WHOSE ROW IT IS, AS A FACT RATHER THAN A WORD. The renderer must not restate
                # the kernel's actor name to decide whether a row is the reader's (lint
                # `surface.vocab`), and it should not have to: the adapter is the side that knows
                # who the reader is. Same rule as `_row_kind` -- the kernel classifies, the
                # surface renders.
                # `mine` goes on the RENDERED row, not on the kernel's: the row below is a new
                # dict, and marking the source marked nothing. The arrow is the renderer's to
                # draw -- it labels the owner once, and doing it here labelled every row twice.
                # THE ROUTER'S WHY, NOT ONLY THE ROUTER'S WHO. `submit_plan` records the
                # 4-tier decision on the approve row's `decision_note` while it waits
                # (`chair.objective_path: plan writes into objectives/: …`), and it is
                # overwritten when the decision lands — so a pending row always says
                # which rule parked it. Absent on pre-Wave-3 rows and unrouted plans.
                route_reason = str(a.get("decision_note") or "").strip()
                rows.append({
                    "text": (f"G{a.get('grade')} · {a.get('work_title') or a.get('id')}"
                             + (f" — {route_reason}" if route_reason else "")),
                    "id": a.get("id"), "kind": _render.DECISION, "action": None,
                    "approver": a.get("approver"),
                    "mine": str(a.get("approver") or "") in (vocab.CHAIR, "")})
            return _render.screen("approvals", rows, page=int(page or 0), view=want)
        if name == "people":
            # `holon --json org` returns departments with their employees nested. The renderer
            # reads a FLAT list of people rows, so this is the one place the nesting is undone
            # -- the renderer must not know the kernel's shape and the kernel must not know the
            # renderer's.
            rows = []
            org = self._k("org")
            for dept in (org if isinstance(org, list) else []):
                for emp in ((dept or {}).get("employees") or []):
                    # The renderer reads `department` and `name` (render.py's _ROW_FIELDS).
                    # Writing `dept` here grouped every person under "Other" -- a field-name
                    # drift between two modules, which is the class of bug the button
                    # contract test exists to catch.
                    rows.append({"name": emp.get("name"), "title": emp.get("title"),
                                 "role": emp.get("title"),
                                 "department": dept.get("name") or dept.get("slug"),
                                 "status": emp.get("status")})
            # A department tap carries its slug (`nav:people:dept:<slug>`). Honour it: the
            # renderer emits that button for every department, so dropping the argument made
            # eleven of them no-ops that re-rendered all 29 people.
            want = (kw or {}).get("dept")
            if want and "~" in str(want):
                # a long department slug arrived clipped to Telegram's callback cap
                names = {str((d or {}).get("slug") or "") for d in (org if isinstance(org, list) else [])}
                names |= {str((d or {}).get("name") or "") for d in (org if isinstance(org, list) else [])}
                names.discard("")
                want = self._unclip(want, names)
            if want:
                rows = [r for r in rows
                        if (r.get("department") or "").lower() == str(want).lower()]
                if not rows:
                    return _render.absence("gone", detail=f"no one is in {want}")
            return _render.screen("people", rows, page=int(page or 0))
        if name == "agents":
            # The conversational half's front door. The adapter filters the roster (a retired
            # employee is not offered a conversation), so the renderer never re-checks status --
            # one place that knows the rule, not two that can drift.
            rows = self._k("emp", "list")
            # THE ALLOWLIST, applied here as well as in `/agents`: a screen reached by a nav tap
            # never passes through the command, so a filter only there is a filter a button skips.
            allowed = self.conversational_agents
            people = [r for r in (rows if isinstance(rows, list) else [])
                      if isinstance(r, dict) and r.get("status") in ("active", "probation")
                      and r.get("id") in allowed]
            return _render.screen("agents", rows=people, page=int(page or 0))
        if name == "authority":
            # T-1, the first row of the 2026-11-24 plan. THREE kernel reads, all `ro`-safe, all
            # already computed: the queue with its grades, every department's slot coverage, and
            # the highest authority an active employee actually holds.
            #
            # The ceiling is MEASURED, not assumed. `doctor` reports it in prose
            # (`approvals.unreachable`), and a renderer that hardcoded "G1" would go on printing
            # the old ceiling after the Chair widens someone -- which is the one change this screen
            # exists to enable, so it is the one change that must not stale it.
            q = self._k("plan", "queue", "--approver", "all")
            queue = []
            for a in (q if isinstance(q, list) else []):
                if isinstance(a, dict):
                    queue.append({"id": a.get("id"), "grade": a.get("grade"),
                                  "work_title": a.get("work_title") or a.get("title"),
                                  "approver": a.get("approver")})
            depts = self._k("dept", "list")
            staffing = []
            for d in (depts if isinstance(depts, list) else []):
                if not isinstance(d, dict) or not d.get("slug"):
                    continue
                st = self._k("dept", "roles", str(d["slug"]))
                if not isinstance(st, dict):
                    continue
                staffing.append({"dept": st.get("dept"), "name": d.get("name"),
                                 "complete": not any(not s.get("ok") for s in (st.get("slots") or [])),
                                 "slots": st.get("slots") or []})
            # `charter authority` is the read-only table: one row per approver with a
            # `max_grade`. The ceiling the queue is stuck under is the highest grade any NON-Chair
            # approver may sign -- derived, never typed, so widening someone moves this screen on
            # the next render instead of leaving a stale "G1" on the one screen whose whole purpose
            # is to make that widening visible.
            auth = self._k("charter", "authority")
            best = 0
            for r in (auth if isinstance(auth, list) else []):
                if not isinstance(r, dict) or str(r.get("approver") or "").startswith(vocab.CHAIR):
                    continue
                try:
                    best = max(best, int(r.get("max_grade") or 0))
                except (TypeError, ValueError):
                    continue
            ceiling = f"G{best}" if best else ""
            return _render.screen("authority", rows=queue,
                                  payload={"staffing": staffing}, ceiling=ceiling)
        if name == "window":
            # T-14. The kernel already answers this: `holon window --hours N` computes the run
            # census and the refusals that explain themselves. The phone could not ask.
            hours = kw.get("hours")
            argv = ["window"] + (["--hours", str(hours)] if hours else [])
            payload = self._k(*argv)
            return _render.screen("window", payload=payload if isinstance(payload, dict) else {})
        if name == "messages":
            # T-15. Five `msg` verbs exist; the phone used one, by id.
            rows = self._k("msg", "inbox")
            return _render.screen("messages", rows if isinstance(rows, list) else [])
        if name == "thread":
            tid = str(kw.get("id") or "").strip()
            if not tid:
                return _render.absence("empty", hint="No thread was named.")
            payload = self._k("msg", "thread", tid)
            return _render.screen("thread",
                                  payload=payload if isinstance(payload, dict) else {})
        if name == "health":
            # `holon --json doctor` returns {"errors": n, "findings": [...]}. The real seam
            # returns `{}` on any failure, so this is normally a dict -- but a caller may hand
            # a bare list, and a screen that raises takes the whole poll loop's exception
            # handler with it. Read whichever shape arrived.
            raw = self._k("doctor")
            findings = raw.get("findings") if isinstance(raw, dict) else raw
            # The renderer reads `severity`/`text`; `holon --json doctor` emits
            # `severity`/`check`/`message`, and its severities are `error`/`warning` where the
            # renderer knows `critical`/`high`/`medium`/`low`/`info`. Unmapped, every finding
            # rendered as "an unnamed finding" under a grey glyph -- a health screen that says
            # nothing while 22 errors sit behind it. The adapter is the only side that knows both
            # vocabularies, so the translation belongs here rather than in the renderer.
            sev_map = {"error": "high", "warning": "medium"}
            rows = []
            for f in (findings or []):
                if not isinstance(f, dict):
                    continue
                sev = str(f.get("severity") or "").strip().lower()
                rows.append({
                    "severity": sev_map.get(sev, sev or "info"),
                    "text": f"{f.get('check') or 'finding'}: {f.get('message') or ''}".strip(),
                })
            return _render.screen("health", rows, page=int(page or 0))
        if name == "back":
            # `back` means the screen you came from. A nav row with no stack makes it a second
            # Home button, which is decoration -- two names for one screen. The stack is one
            # list per chat, pushed on every nav that is not `back`, and the stub that folded
            # `back` into `home` is what made the two identical.
            history = self._nav_stack.setdefault(chat_key, [])
            if history:
                history.pop()
                return self._screen(history[-1] if history else "home", page=page)
            return self._screen("home", page=page)
        if name == "home":
            # The home screen's "Teams · n" is derived from the digest rows' department field,
            # and digest rows carry none -- so it read "Teams · 0" for an organisation of ten
            # departments. The renderer takes the count as a kwarg for exactly this reason; the
            # adapter is the only side that can ask the kernel.
            org = self._k("org")
            teams = len(org) if isinstance(org, list) else 0
            return _render.screen("home", self._k("digest", "--all", "--json") or [],
                                  page=int(page or 0), teams=teams)
        if name == "board" or (name == "open" and kw.get("stage")):
            # THE BOARD IS A MAP, NOT A WALL. It rendered as `• [plan] title` -- the stage as a
            # prefix on every line, 15 lines, no group and no count -- so a reader asked "what is
            # waiting in each lane" and got "here are fifteen things". `--stages` is a BOOLEAN
            # flag; the old code passed "ready" as its value, so the query was a usage error
            # whose error-dict rendered as an empty board. The renderer groups and counts.
            want = str(kw.get("stage") or "").strip()
            # 300 ROWS, NOT "ALL": the screen is a map of the lanes, and its buttons are the
            # rows of the small groups. A board of 548 renders every stage with its count and the
            # rows of the groups a reader can act on directly.
            raw = self._k("task", "list", "--stages", "--status", vocab.STAGE_READY,
                          "--limit", "300")
            rows = [r for r in (raw if isinstance(raw, list) else []) if isinstance(r, dict)]
            if want:
                rows = [r for r in rows if str(r.get("stage") or "") == want]
                if not rows:
                    return _render.absence("empty", hint=f"Nothing is ready in {want}."),
                return _render.screen("board", rows, page=int(page or 0),
                                      stage=want, only=True)
            return _render.screen("board", rows, page=int(page or 0))
        if name == "status":
            # The status screen is a SUMMARY the reader can read, not the kernel's --json
            # stdout. Same defect as board: /status shipped 5,875 bytes of JSON cut at 3900.
            s = self._k("status")
            if not isinstance(s, dict):
                return ("I can't reach the organization right now.\n"
                        "This is about the connection, not about you.", _render._nav_rows())
            w = s.get("work") or {}
            rs = s.get("ready_stages") or {}
            lines = [f"Holon · {w.get('open', 0)} open · {w.get('waiting', 0)} waiting · "
                      f"{w.get('failed', 0)} failed"]
            if rs:
                ready = " · ".join(f"{v} {k}" for k, v in sorted(rs.items(),
                                  key=lambda kv: -kv[1]) if v)
                lines.append(f"Ready: {ready}")
            if s.get("awaiting_chair"):
                lines.append(f"{s['awaiting_chair']} item(s) need you")
            if s.get("awaiting_delegated"):
                lines.append(f"{s['awaiting_delegated']} awaiting a delegate")
            lines.append(f"{s.get('employees', 0)} employees · {s.get('departments', 0)} departments")
            return "\n".join(lines), _render._nav_rows()
        if name == "refresh":
            # A tap on Refresh means "ask again", so it re-enters the screen we were on -- not
            # Home. This branch and a second one for the same name used to coexist, and the
            # earlier one won, so [Refresh] silently re-rendered Home on every screen. One name,
            # one handler.
            back = (self._nav_stack.get(chat_key) or ["home"])[-1] if chat_key is not None \
                else "home"
            return self._screen(back, page=int(page or 0), chat_key=chat_key)
        if name == "details":
            # What went wrong, in the words of the failure rather than a stack trace.
            why = getattr(self, "_last_failure", None)
            if not why:
                return ("Nothing has failed on this channel yet.\n\n"
                        "If something did and you are reading this, the failure was not "
                        "recorded -- that is a bug worth reporting.", _render._nav_rows())
            return (f"Last failure on this channel:\n\n{why}\n\n"
                    "Nothing was changed by it.", _render._nav_rows())
        if name == "route":
            # T-16. A typed sentence gets a way forward. None of these verbs writes: a write
            # needs a target and a confirm (R4), so the card is safe to offer before D-T2.
            return _render.screen("route")
        # An UNKNOWN screen name is reported, not silently served as status. A screen that does
        # not exist is a bug in the renderer or a typo in a callback, and both are real
        # findings -- rendering status here is how eight of nine buttons went unnoticed.
        return (f"I don't know a screen called {name}. This is a bug -- send /help to see what "
                f"I do know.", _render._nav_rows())

    # ── the offset, so a restart does not replay the whole history ──
    def _offset(self, next_: int | None = None) -> int:
        if next_ is not None:
            self._n = next_
            try:
                self.offset_file.write_text(str(next_))
            except OSError:
                pass
            return next_
        if getattr(self, "_n", None) is not None:
            return self._n
        try:
            self._n = int(self.offset_file.read_text().strip() or 0)
        except (OSError, ValueError):
            self._n = 0
        return self._n

    def serve(self) -> None:
        self._started = time.time()
        self._beat()
        while True:
            try:
                self.poll_once()
            except KeyboardInterrupt:
                return
            except Exception as e:              # a poll that dies must not kill the unit
                # A network blip used to write one stderr line per cycle — a connection
                # reset every ~30 s meant ~2,800 identical journal lines a day, which is
                # how a real fault gets lost in the noise. The pulse file already records
                # `errors`/`last_error` every beat, so stderr now speaks only when the
                # signature CHANGES, and once every 20 repeats as an outage heartbeat.
                sig = f"{type(e).__name__}: {e}"
                n = int(getattr(self, "_poll_err_n", 0)) + 1
                self._poll_err_n = n
                if sig != getattr(self, "_poll_err_last", None) or n % 20 == 1:
                    sys.stderr.write(f"holon-telegram: poll failing ({n}x): {sig}\n")
                self._poll_err_last = sig
                time.sleep(5)


# ── the two entry points ─────────────────────────────────────────────────────

def _deliver_payload(argv: list[str]) -> tuple[str, str]:
    """Resolve the `deliver` subcommand's arguments to ``(message, digest_json)``.

    The kernel's `[notify] command` substitutes `{message}`/`{digest_json}` inline when
    they fit the exec argument budget — and, past ~128 KiB, writes the payload to a temp
    file and hands this process an `@/path` argument instead (or a `{stdin}` JSON
    envelope). Every transport lands here: inline values, `@path` references,
    `--message-file`/`--digest-file`, and `--stdin`. A payload that cannot be read is an
    OSError, which `main` turns into a non-zero exit — the kernel reads that as "not
    delivered" and keeps the items owed, which is the honest outcome.
    """
    def _value(raw: str) -> str:
        if raw.startswith("@"):
            return Path(raw[1:]).read_text(encoding="utf-8")
        return raw

    def _file(raw: str) -> str:
        return Path(raw[1:] if raw.startswith("@") else raw).read_text(encoding="utf-8")

    text, digest = "", ""
    stdin = False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--stdin":
            stdin = True
        elif a == "--message" and i + 1 < len(argv):
            text = _value(argv[i + 1])
            i += 1
        elif a == "--message-file" and i + 1 < len(argv):
            text = _file(argv[i + 1])
            i += 1
        elif a == "--digest-json" and i + 1 < len(argv):
            digest = _value(argv[i + 1])
            i += 1
        elif a == "--digest-file" and i + 1 < len(argv):
            digest = _file(argv[i + 1])
            i += 1
        i += 1
    if stdin:
        env = json.load(sys.stdin)
        if not text:
            text = env.get("message") or ""
        if not digest:
            d = env.get("digest")
            digest = json.dumps(d) if not isinstance(d, str) else d
    return text, digest


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    home = os.environ.get("HOLON_HOME") or str(Path.home() / "holon")
    # THE SURFACE IS PARSED FIRST AND REFUSED LOUDLY. An unrecognised value used to fall through
    # every branch below to `.serve()`, so `--surface nonsens` would have started a SECOND
    # getUpdates loop on a live token -- the 409 hazard arriving through a misspelling, which is
    # the worst possible way to learn about it. A refusal here costs one line and no restart.
    surface = "dashboard"
    state_dir: str | None = None
    rest: list[str] = []
    i = 0
    while i < len(argv):
        if argv[i] == "--surface":
            if i + 1 >= len(argv):
                print("holon-telegram: --surface needs a value", file=sys.stderr)
                return 2
            try:
                surface = check_surface(argv[i + 1])
            except ValueError as exc:
                print(f"holon-telegram: {exc}", file=sys.stderr)
                return 2
            i += 2
            continue
        if argv[i] == "--state-dir":
            if i + 1 >= len(argv):
                print("holon-telegram: --state-dir needs a value", file=sys.stderr)
                return 2
            state_dir = argv[i + 1]
            i += 2
            continue
        rest.append(argv[i])
        i += 1
    argv = rest
    global _STATE_DIR
    _STATE_DIR = state_dir
    home_path = Path(home).expanduser()
    _migrate_state_files(home_path, state_root(home, state_dir))
    cfg = _config(home, surface=surface)
    # ONE CURSOR PER SURFACE. The stem is the bot's own id, so two units on one instance cannot
    # advance each other's offset -- and the legacy cursor is carried forward once, because a
    # rename must not replay history the operator already read.
    offset_file, _beat = state_paths(home, bot_id_of(str(cfg.get("bot_token") or "")))
    _seed_legacy_offset(offset_file)
    if argv and argv[0] == "deliver":
        # the kernel's [notify] command: {message} and {digest_json} arrive inline, as
        # `@file` references, as --*-file paths, or as a {stdin} JSON envelope
        try:
            text, digest = _deliver_payload(argv[1:])
        except (OSError, ValueError) as exc:
            print(f"holon-telegram: deliver: {exc}", file=sys.stderr)
            return 1
        bot = Bot(Telegram(cfg["bot_token"]), Holon(home), offset_file, surface=surface)
        # A non-zero exit is the only signal the kernel has that the digest did NOT land: it
        # reads `returncode == 0` as delivered and advances its cursor, so returning 0 here
        # loses those rows permanently and records the loss as a success.
        return 1 if bot.deliver(text, digest) else 0
    if argv and argv[0] == "probe":
        # The adapter owns its own truth: which bot this token answers as, whether anything is
        # consuming its inbox, and who the Chair chats with. Doctor used to re-derive all of it
        # from raw HTTP against a token it read on its own, which is exactly how it ended up
        # declaring a poller alive on a machine where both had been dead for 43 hours.
        only_json = "--json" in argv
        return probe(cfg, only_json=only_json)
    Bot(Telegram(cfg["bot_token"]), Holon(home), offset_file, surface=surface).serve()
    return 0



def _config(home: str, surface: str = "dashboard") -> dict:
    """The bot token, resolved from the INSTANCE outward -- never from this checkout.

    WHY THE ORDER MATTERS. `adapters/telegram/telegram.json.example` is a TRACKED file in a public
    repository. A token written there is one `git add -A` away from being published, and the
    file's own comment says "0600" while git records 0644 for everyone who clones. Law: keys
    live in the instance, not in the code. So the real token is read from the instance's own
    config, and the checkout's file stays a tokenless placeholder.

      1. `TELEGRAM_BOT_TOKEN` in the environment -- for a one-off run and for the unit
      2. `$HOLON_HOME/telegram.json` (the instance) -- the deployment's real home
      3. this adapter's `telegram.json.example` (the checkout) -- a placeholder, so a dev checkout
         still runs and fails loudly rather than silently sending nowhere

    The Chair's CHAT ids are not here — they live in the kernel's `[chair] channels`, and
    the adapter asks the kernel whether an inbound sender is the Chair (`holon
    chair-check`). Two stores of "who is the Chair" is the defect the 2026-10-24 audit
    called R5; this adapter does not add a third.
    """
    cfg: dict = {}
    # 3. the checkout's placeholder, lowest precedence, so 1 and 2 override it
    if CFG.exists():
        try:
            cfg = json.loads(CFG.read_text() or "{}")
        except ValueError:
            cfg = {}
    # 2b. the operator's instance config dir, where every other credential lives
    # (`~/.config/holon/loo.env`, `keys/`, `notion.token`). The token was moved OUT of the
    # instance tree on 2026-11-22 because that tree is a git repository and the file was
    # tracked: mode 0600 in the working copy is not 0600 in history. This is a FALLBACK, not an
    # override -- it is read BEFORE the instance so an instance that keeps its own telegram.json
    # keeps its own token, and only an instance with none reads the shared one.
    # SCOPED TO THE OPERATOR'S OWN INSTANCE. The shared config dir holds the credential for
    # `~/holon` and for no other home. Reading it for ANY home made every foreign instance --
    # every test, every second deployment -- borrow the operator's live bot token and make a
    # real `api.telegram.org` call with it. That exact defect was found and fixed in doctor on
    # 2026-11-22; delegating the resolution here re-introduced it, and the doctor test that
    # pins a bare instance caught it the same day.
    #
    # SEAMED ON $HOLON_HOME (W1-2): the shared file resolves against the INSTANCE root when the
    # instance does not sit under the invoking user's home, and against the operator's config dir
    # only when it does. `Path.home()` is the process's user, not the instance, so without the
    # seam a deployment rooted elsewhere read (or wrote) a credential by host-user coincidence.
    # The token still lives OUTSIDE the instance's git tree in both directions: 2026-11-22's
    # tracked-token defect is a git-repo property, not a home-directory one, and moving an
    # instance to a second host is exactly the case the shared root serves.
    try:
        instance_root = Path(home).expanduser().resolve()
        this_is_the_operator_instance = instance_root.is_relative_to(Path.home().resolve())
    except OSError:
        instance_root, this_is_the_operator_instance = None, False
    if not this_is_the_operator_instance and instance_root is not None:
        shared_root = instance_root / ".config" / "holon"
    else:
        shared_root = Path.home() / ".config" / "holon"
    instance_cfg = shared_root / "telegram.json"
    if this_is_the_operator_instance and instance_cfg.exists():
        try:
            cfg.update(json.loads(instance_cfg.read_text() or "{}"))
        except ValueError:
            pass
    # 2. the instance's own config
    instance_cfg = Path(home).expanduser() / "telegram.json"
    if instance_cfg.exists():
        try:
            cfg.update(json.loads(instance_cfg.read_text() or "{}"))
        except ValueError:
            pass
    # 1. the environment wins
    # SET AFTER THE PLACEHOLDER READ, WHICH REPLACES THE DICT. Assigning `_surface` before it
    # was wiped by `cfg = json.loads(...)` and the per-surface lookup then raised KeyError.
    cfg["_surface"] = check_surface(surface)
    # A PER-SURFACE FILE, READ BEFORE THE SHARED ONE. The dashboard moves to its own bot, so it
    # needs its own credential; the operator's ruling was a separate 0600 file rather than Stack A
    # reading Stack B's config. Without this the two units would resolve the SAME token and the
    # second poller would 409 the first -- the split would be two names for one surface.
    #
    # It sits BELOW the environment on purpose: `TELEGRAM_BOT_TOKEN` is the documented override
    # for a one-off run, and a file must not beat it.
    surface_cfg = Path.home() / ".config" / "holon" / f"telegram-{cfg['_surface']}.json"
    if surface_cfg.exists():
        try:
            cfg.update(json.loads(surface_cfg.read_text() or "{}"))
        except ValueError:
            pass
    env_token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if env_token:
        cfg["bot_token"] = env_token
    cfg.setdefault("bot_token", os.environ.get("TELEGRAM_BOT_TOKEN", ""))
    # WHERE the token came from is part of the answer, not a detail: the live incident was two
    # surfaces resolving two different bots, with every check green on both. `probe` reports the
    # source so a reader can see which bot a process is about to talk to without the token.
    cfg["_sources"] = [str(surface_cfg), str(CFG),
                       str(Path.home() / ".config" / "holon" / "telegram.json"),
                       str(Path(home).expanduser() / "telegram.json")]
    # the source is where a token was actually FOUND, not merely a file that exists: an instance
    # may keep a tokenless placeholder, and reporting that as the source would send the next
    # reader to the wrong file.
    cfg["_token_from"] = ("environment" if os.environ.get("TELEGRAM_BOT_TOKEN") else "")
    if not cfg["_token_from"]:
        # HIGHEST PRECEDENCE FIRST, which is the order `_sources` is built in. This loop ran
        # `reversed` while the list was lowest-first; prepending the per-surface file inverted it,
        # so `probe` named the SHARED file as the source of a token that came from the surface
        # one -- a report that sends the next reader to the wrong file.
        for path in cfg["_sources"]:
            try:
                if json.loads(Path(path).read_text() or "{}").get("bot_token"):
                    cfg["_token_from"] = path
                    break
            except (OSError, ValueError):
                continue
    return cfg


def _heartbeat_file(bot_id: str = "") -> Path:
    """The pulse file for one surface, or the legacy one when no bot is named."""
    home = os.environ.get("HOLON_HOME") or str(Path.home() / "holon")
    return state_paths(home, bot_id)[1]


def heartbeat(bot_id: str = "") -> dict:
    """The age of the poller's last pulse, in seconds. `None` when it has never beaten.

    A missing file and a stale file say different things -- never started versus started and
    stopped -- and a reader needs both, so `age_s` is null only in the first case.

    `bot_id` selects the SURFACE's pulse. Without it a two-surface host would report the
    dashboard's pulse as the conversational bot's, which is the single-pulse-for-two defect the
    per-surface state exists to end.
    """
    try:
        state = json.loads(_heartbeat_file(bot_id).read_text() or "{}")
    except (OSError, ValueError):
        return {"age_s": None, "pid": None, "errors": None, "last_error": ""}
    age = None
    try:
        age = max(0.0, time.time() - float(state.get("at")))
    except (TypeError, ValueError):
        age = None
    return {"age_s": None if age is None else round(age, 1),
            "pid": state.get("pid"), "errors": state.get("errors"),
            "last_error": str(state.get("last_error") or "")}


def probe(cfg: dict, only_json: bool = False) -> int:
    """What this surface can prove about itself, on the wire: the token, the bot, the poller.

    WHY THE ADAPTER ANSWERS THIS AND NOT THE DOCTOR. Doctor used to re-derive the token from
    its own list of paths and probe `api.telegram.org` directly. Two resolutions of "the token"
    is the defect the live outage had: doctor verified one bot while the digest left on another,
    so a dead poller on the live one was invisible to the check that existed to catch it. The
    adapter is the only thing that knows which token it will actually use, so it is the only
    thing that can answer which bot that is.

    Three facts, each with the failure it exists to name:

      token        -- resolved, and FROM WHERE (a path or the environment; never the value)
      bot          -- who Telegram says this token answers as. A token that resolves to a
                      different bot than the one the Chair talks to is a split surface.
      poller       -- `held` when a fresh heartbeat proves a process holds this token's one
                      allowed long-poll, `webhook` when getWebhookInfo shows a webhook owns
                      the updates instead, `unknown` when the wire cannot answer without
                      calling getUpdates -- which it never does, because that call is what
                      409s the live poller.

    Exit is 0 whenever it produced a report: a probe that failed is a report, not a crash.
    """
    token = str(cfg.get("bot_token") or "").strip()
    out: dict = {"token": bool(token), "token_source": str(cfg.get("_token_from") or ""),
                 "bot": None, "poller": "unknown", "errors": [],
                 "heartbeat": heartbeat(bot_id_of(token))}
    if not token:
        out["errors"].append("no bot token in: " + ", ".join(cfg.get("_sources") or []))
    else:
        # A PROBE WAITS FOR NOTHING. The serve's socket is 35 s because it long-polls; a probe
        # asks two instant questions, and inheriting 35 s each would put 70 seconds inside the
        # heartbeat's doctor budget -- a health check slow enough to be skipped is not one.
        api = Telegram(token, socket_timeout_s=PROBE_SOCKET_S)
        me = api.get("getMe")
        if me.get("ok"):
            who = me.get("result") or {}
            out["bot"] = {"username": str(who.get("username") or ""),
                          "name": str(who.get("first_name") or "")}
        else:
            out["errors"].append(f"getMe: {str(me.get('description'))[:200]}")
        # A FRESH PULSE ALREADY ANSWERS THE QUESTION, AND THE WIRE CALL WOULD DISTURB IT.
        # Telegram allows ONE getUpdates consumer per token: a second call does not merely
        # fail, it TERMINATES the serve's in-flight long-poll, and the serve records that as
        # a 409 error on its own heartbeat. MEASURED 2026-11-25: the doctor's probe made the
        # dashboard poller report `errors: 1, last_error: HTTP Error 409: Conflict`, and the
        # doctor then warned "the poller is running but failing" -- a health check causing
        # the symptom it reports. So when the pulse is fresh there is a consumer by
        # definition, and the probe says `held` without touching the wire.
        #
        # WHEN THE PULSE IS STALE THE PROBE NO LONGER PEEKS AT getUpdates AT ALL. The old
        # `offset=-1` peek still collided with the live long-poll whenever the heartbeat was
        # merely behind (a slow tick, a restarted serve mid-cycle), producing self-inflicted
        # 409 bursts on a HEALTHY poller. `getWebhookInfo` is read-only metadata that cannot
        # conflict with a long-poll consumer: it answers the one question the wire can still
        # answer honestly -- whether a webhook (not a poller) owns this token's updates. With
        # no webhook and no fresh pulse, `free` vs `held` is simply not provable without
        # disturbing the poller, so the probe reports `unknown` and leaves the verdict to the
        # heartbeat checks that already own liveness.
        age = (out["heartbeat"] or {}).get("age_s")
        if age is not None and age <= 180 and not (out["heartbeat"] or {}).get("errors"):
            out["poller"] = "held"
        else:
            wh = api.get("getWebhookInfo")
            if wh.get("ok"):
                wurl = str((wh.get("result") or {}).get("url") or "")
                if wurl:
                    out["poller"] = "webhook"
                    out["errors"].append(
                        "webhook: a webhook URL is set on this token; it conflicts "
                        "with the long-poll serve")
                # else: no webhook -- but free-vs-held is unprovable without a getUpdates
                # peek, so `unknown` stands rather than risk the 409 the peek causes.
            else:
                out["errors"].append(
                    f"getWebhookInfo: {str(wh.get('description') or 'request failed')[:200]}")
    if only_json:
        print(json.dumps(out, indent=2, sort_keys=True))
    else:
        who = (out.get("bot") or {}).get("username") or "—"
        print(f"token:     {'yes' if out['token'] else 'NO'} (from {out['token_source'] or '—'})")
        print(f"bot:       {who}")
        print(f"poller:    {out['poller']}")
        beat = out.get("heartbeat") or {}
        age = beat.get("age_s")
        print(f"heartbeat: {('never' if age is None else f'{age:g}s ago')}"
              + (f" ({beat.get('errors')} consecutive errors)" if beat.get("errors") else ""))
        for line in out["errors"]:
            print(f"error:     {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())