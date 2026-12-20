# Holon ⇄ the Chair's console

A loopback web console, and the thinnest renderer the kernel allows.

**What it is not:** a framework, a build step, a Node runtime, or an npm dependency. Four candidates
were measured on 2026-11-26 and all four lost: **openUI** requires an LLM in the loop (its whole
contract is "a model emits this DSL", so with no model you hand-author a second DSL), **A2UI** needs
Node + Yarn 4 to build and ships three protocol versions side by side at 0.x, **CopilotKit** needs a
Node runtime at runtime, and **openmotion** is an agentic video studio. The one thing worth stealing
from any of them is AG-UI's event envelope — a flat typed `{type, timestamp, metadata, raw_event}`
with a `STATE_SNAPSHOT` on connect and `STATE_DELTA` RFC-6902 patches after — which is ~40 lines of
stdlib, not a dependency.

| Direction | How | What runs it |
|---|---|---|
| **read** | `GET /api/<pane>` shells `holon … --mode ro --json` | a stdlib `ThreadingHTTPServer` on `127.0.0.1` |
| **write** | `POST /api/act {argv}` shells the kernel's own command | the same server, with a per-session Chair proof |

The HTTP shape is copied from `adapters/notion/holon_notion.py:904`, which has run one in production.

## The panes, and why they are commands and not code

Every pane is a command that already exists. Approvals = `plan queue`. Needs you = `digest`. Health =
`doctor` + `queues` + `metrics`. So the console holds no organisational logic at all — which is the
only version of a dashboard that cannot disagree with the kernel.

**Measured, so the design is not a guess.** Pane reads are 0.183–0.350s, so per-keystroke CLI calls
are affordable; `doctor` is 4.515s and is polled on a timer. `plan queue` carries no `age` field, so
a row's age is derived from `created_at`. Reads pass `--mode ro`, always: a read without it opens the
write door and takes the migration path.

## The one thing that had to be built, and why it is not in the kernel

Chair authentication in Holon is a **process** boundary, not a session one. MEASURED with
`HOLON_CHAIR_KEY`, `HOLON_KEY` and `HOLON_RUN_TOKEN` all unset: `holon whoami` answers
`{"principal":"chair"}` and `plan approve <bogus ref>` *clears the actor gate*, dying on ref lookup
rather than auth. The key is a 0600 file the running user can read, and the CLI takes no
`--chair-key` flag. A process holding it is the Chair with nothing to prove per request.

That is fine for a CLI. It is not fine for a page, because a page is the first surface where a remote
input reaches that process — and a LAN binding would hand every host `plan approve`, `hr fire`,
`config set` and `restore` from any unauthenticated POST.

So the console carries its own per-request proof (`tools/web_console.py`, three guards), and stays
**loopback-bound**. Law 2 puts it here rather than in the kernel: the kernel decides *who may act*,
a surface decides whether the person *meant* it.

## Run it

```sh
HOLON_HOME=~/holon python3 -m adapters.web.holon_web --port 8731
```

Then open `http://127.0.0.1:8731`. The page fetches a session token from `/api/session`, which
answers **only** for the loopback — so a DNS-rebinding attack that makes the browser send a foreign
`Host` gets a refusal rather than a credential. Every destructive verb needs a confirm, which is the
same two-tap division the Telegram surface draws.

## The claims

| claim | probe | false? |
|---|---|---|
| `session` | the endpoint answers for the loopback and refuses a foreign Host | no |
| `panes` | every pane returns rows and every row carries the actions its buttons press | no |
| `write` | a POST without the token is refused; a destructive one needs the confirm | no |

The surface is proved by driving the real `BaseHTTPRequestHandler` over a real socket with
`http.client` — plus one real-browser smoke (`ShellRendersInBrowser`, playwright + headless
Chromium, skipped where absent) that would have caught the 2026-12-14 CSP regression on day one.
The method is the `verify-surface` skill.

## Operations runbook

**Topology.** `holon-web-console.service` (user systemd) runs
`python3 -m adapters.web.holon_web --port 8733` with `HOLON_HOME=~/holon`,
loopback-only. Public access goes through `dashboard-gate`
(`holon-gate.service`, `127.0.0.1:8734`) behind `cloudflared-edge`
(`holon.ishanparihar.com` → `:8734` in `~/.cloudflared/edge.yml`).

**Auth layers, outside-in:** gate JWT (dashboard-gate password) → optional
Cloudflare Access JWT → Holon lockscreen JWT (`[web] lockscreen_mode` in
`holon.toml`: `always` / `tunnel` / `off`; `tunnel` locks only non-loopback
Hosts, which is what makes the gate path single-login — the gate strips
`Host`, so the origin sees loopback).

**Rotations.**
- Gate password: `dashboard-gate passwd holon` — live, no restart.
- Holon password: `holon web set-password` — **live without restart** since
  2026-12-20 (`WebAuth` mtime-reloads `web_auth.json`); it also rotates the
  JWT secret, signing out every session.
- Unit restart order if ever needed: `holon-gate.service` then
  `holon-web-console.service` (gate first so the origin is never exposed
  bare on the tunnel hostname).

**Live updates.** `GET /api/events` is an SSE tail of `work.db`'s `events`
table (`?st=<session token>` — EventSource cannot send the header). The shell
auto-refreshes inbox/overview/approvals on `change`; other pages toast.

**Observability.** One `web-access METHOD PATH STATUS MS IP` line per
response on stderr → journald (`journalctl --user -u holon-web-console`).
`/healthz` is answered by `cloudflared-edge` itself (`edge.yml` ingress),
not by this server.

**Config.** `[web]` keys in `$HOLON_HOME/holon.toml` (`lockscreen_mode`,
`jwt_ttl_s`, `login_rate_limit`, `api_rate_limit_per_min`); env overrides
`HOLON_WEB_*`. New keys must be documented in `docs/BYLAWS.md` §6 (lint).
