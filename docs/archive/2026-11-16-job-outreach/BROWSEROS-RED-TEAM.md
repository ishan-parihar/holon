# BrowserOS neo: red-team report

Date: 2026-11-17. Host: omarchy (Arch, kernel pid_max 4194304).
Binary: `/usr/lib/browserclaw/browserclaw`, sidecar
`/usr/lib/browserclaw/BrowserClawServer/default/resources/bin/browseros-claw-server`.
MCP server `browseros-neo` version `0.0.72`, BrowserOS `0.51.1.2`, Chromium `155.0.8311.26`.

Read-only on operator data. No sign-ins, no messages, no user tabs closed. I opened my own
tabs on the headless instance and closed them again at the end.

Every finding is labelled CONFIRMED (reproduced on this host) or PLAUSIBLE (reasoned from
code or state, not reproduced).

## Contents

- [1. The auth/session lifecycle](#1-the-authsession-lifecycle)
- [2. State file leakage](#2-state-file-leakage)
- [3. Session isolation between agents](#3-session-isolation-between-agents)
- [4. Crash and recovery](#4-crash-and-recovery)
- [5. Resource behaviour](#5-resource-behaviour)
- [6. The MCP surface](#6-the-mcp-surface)
- [7. Security posture](#7-security-posture)
- [8. Correctness of a single call](#8-correctness-of-a-single-call)
- [9. Ranked findings](#9-ranked-findings)
- [10. What I could not verify](#10-what-i-could-not-verify)

## 1. The auth/session lifecycle

**CONFIRMED. Root cause found: a CDP port drift on the headed instance. The retry does fire.
It is aimed at a port where nothing listens.**

This is not a stale session, not a wedged page link, and not a headed-vs-headless mix-up in
the way the previous round reported. `docs/design/2026-11-16-job-outreach/ROUND-11-17.md`
concluded that port 9012 is the headless instance and that the headed instance "is not
running". Both statements are wrong on this host, and the second one matters because it
sent the repair in the wrong direction.

### What is actually listening

```sh
$ ss -tlnp | grep -E ':901[0-3]|:918[0-9]|:921[0-1]'
LISTEN 127.0.0.1:9182   users:(("browserclaw",pid=17817,fd=89))
LISTEN 127.0.0.1:9211   users:(("browseros-claw-",pid=21016,fd=22))
LISTEN 127.0.0.1:9210   users:(("browseros-claw-",pid=5874,fd=22))
LISTEN 0.0.0.0:9011     users:(("browserclaw",pid=1808,fd=83))
LISTEN 0.0.0.0:9010     users:(("browserclaw",pid=1808,fd=75))
LISTEN 0.0.0.0:9013     users:(("browserclaw",pid=17817,fd=95))
LISTEN 0.0.0.0:9012     users:(("browserclaw",pid=17817,fd=86))
LISTEN [::1]:9183       users:(("socat",pid=21199,fd=5))
```

Process identity from `/proc/<pid>/cmdline`:

- pid 1808, `--headless=new --user-data-dir=/home/ishanp/.config/browser-claw-headless`.
  Config `~/.config/browser-claw-headless/.browseros/config.json` gives
  `ports {proxy: 9010, cdp: 9112, server: 9210}`. So **9010 is the headless instance**.
- pid 17817, `--window-position=-32000,-32000 --remote-debugging-port=9182`, no
  `--user-data-dir`, so the default `~/.config/browser-claw`. Config
  `~/.config/browser-claw/.browseros/config.json` gives
  `ports {proxy: 9012, cdp: 9185, server: 9211}`. So **9012 is the headed instance and it
  is running.**

`opportunity-recon` points at `DEFAULT_URL = "http://127.0.0.1:9012/mcp"`
(`core/browser.py:67`). It is talking to the headed instance, which is up.

### How initialize succeeds while tab creation fails

They exercise different layers, and only one of them needs a browser.

```sh
$ curl -s -X POST http://127.0.0.1:9012/mcp -H 'Content-Type: application/json' \
    -H 'Accept: application/json, text/event-stream' \
    -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"redteam","version":"1"}}}'
```

Returns HTTP 200 with
`"serverInfo":{"name":"browseros-neo","title":"BrowserOS neo","version":"0.0.72"}`. The same
session, then asked for a tab:

```sh
$ python3 /tmp/bosrt/call.py http://127.0.0.1:9012/mcp tabs '{"action":"list"}'
HTTP: 200
{"jsonrpc":"2.0","id":2,"result":{"content":[{"type":"text","text":"no link to the browser yet
and the server is still retrying; wait a few seconds and retry this tool. ..."}],"isError":true}}
```

The identical call against the headless instance succeeds:

```sh
$ python3 /tmp/bosrt/call.py http://127.0.0.1:9010/mcp tabs '{"action":"new"}'
{"type":"text","text":"opened page 1309"}
```

`initialize` is served by the MCP transport, which needs no browser. Every browser tool is
gated behind a separate guard. The headed instance's own log names both halves:

```sh
$ grep -E 'browser_connected|CDP connect failed' ~/.local/share/browseros-neo/service.log | tail -3
WARN claw_server::api::mcp::guards::browser_connected: cockpit tool dispatch rejected
     tool="tabs" reason="browser session not connected"
WARN claw_server::services::browser::connection: CDP connect failed; retrying
     error=CDP discovery failed: error sending request for url (http://[::1]:9185/json/version)
     retry_ms=30000
```

So the guard rejects the tool, and the reason the guard is closed is that the sidecar cannot
reach CDP. Not a stale session handle, not a wedged renderer, not a retry that never fires.

### Why CDP cannot be reached

The sidecar probes `http://[::1]:9185/json/version` because its config says `ports.cdp = 9185`.
Nothing listens on 9185.

```sh
$ curl -sg --max-time 4 'http://[::1]:9185/json/version'   ; echo "rc=$?"   # empty, rc=0
$ curl -sg --max-time 4 'http://[::1]:9183/json/version' | head -3
{ "Browser": "Chrome/155.0.8311.26", "Protocol-Version": "1.3", ...
$ ss -tlnp | grep -E ':918[0-9]'
LISTEN 127.0.0.1:9182   users:(("browserclaw",pid=17817,fd=89))
LISTEN [::1]:9183       users:(("socat",pid=21199,fd=5))
```

Chromium listens on IPv4 `127.0.0.1:9182`. `browseros-cdp-ipv6-proxy.service` bridges
`[::1]:9183` to it. The config the sidecar reads says 9185. That is the whole defect: **the
profile's `ports.cdp` names a port that has no listener, while the bridge sits on 9183.**

The retry loop is alive and honest. It fires every 30 s and has been failing for days:

```sh
$ for p in 9182 9185 9183; do
    printf "port %s: count=%s\n" "$p" "$(grep -c "\[::1\]:$p/json/version" ~/.local/share/browseros-neo/service.log)"
  done
port 9182: count=529     first=2026-11-09T21:30:10Z
port 9183: count=69      first=2026-11-10T02:02:46Z
port 9185: count=7370    first=2026-11-14T13:03:13Z

$ grep 'connected to BrowserOS CDP' ~/.local/share/browseros-neo/service.log | tail -1
2026-11-12T17:20:26Z INFO claw_server::services::browser::connection: connected to BrowserOS CDP
```

The last successful CDP connect was 2026-11-12 17:20 UTC. That is roughly 4 days 10 hours of
no browser link on the headed instance, spanning three different wrong port values (9182,
9183, 9185). The port has been chased three times and each fix pinned a new number rather
than deriving it.

### Why the monitoring never noticed

`~/.local/bin/browseros-neo-health` probes only `initialize`:

```sh
$ sed -n '70,76p' ~/.local/bin/browseros-neo-health
probe_mcp() {
  local port="$1" body
  body='{"jsonrpc":"2.0","id":1,"method":"initialize",...}'
  curl -s --max-time 8 -X POST "http://127.0.0.1:${port}/mcp" ... | grep -q '"serverInfo"'
}
```

`~/.local/bin/browseros-neo-status` does the same (`mcp` column: "the MCP endpoint answers a
real initialize handshake"). Neither has ever called a browser tool. Live output while the
headed instance could not open a single tab:

```sh
$ ~/.local/bin/browseros-neo-status
BrowserOS neo status (mirror fresh < 600s)
headless  unit=active   mcp=ok(:9010)    mirror=136s   tabs=0   dsh-sessions=0
headed    unit=active   mcp=ok(:9012)    mirror=136s   tabs=0   dsh-sessions=0
checks-failed=0

$ ~/.local/bin/browseros-neo-health
ok     headless MCP healthy on :9010
ok     headed MCP healthy on :9012
ok     mirror fresh (137s old)
```

```sh
$ journalctl --user -u browseros-neo-health.service --since '60 days ago' --no-pager | grep -c FAIL
0
```

Zero FAIL lines in 60 days. The watchdog has never fired once, including through a 4-day
outage of every browser tool on one of the two instances. This is the mechanism that lets
`initialize` succeed while tab creation fails, and it is also why nobody found out.

Severity: this breaks production today for any consumer pinned to 9012, which includes
`opportunity-recon`.

## 2. State file leakage

**CONFIRMED. 795 files, no reaper, and one live PID-reuse collision.**

The writer is `opportunity-recon`, not the browser. `core/browser.py:109`:

```python
def _state_path() -> Path:
    return BOS_STATE.parent / f"state.{os.getpid()}.json"
```

Nothing ever deletes them.

```sh
$ ls -1 ~/.local/share/bos/state*.json | wc -l
795
$ ls -1 ~/.local/share/bos/state.*.json | sed 's/state\.//;s/\.json//' | sort -u | wc -l
794
$ du -sh ~/.local/share/bos/
3.2M
$ ls -1t ~/.local/share/bos/state.*.json | tail -1 | xargs stat -c '%n %y'
state.2301135.json 2026-10-21 19:03:59 +0530
$ ls -1t ~/.local/share/bos/state.*.json | head -1 | xargs stat -c '%n %y'
state.4042898.json 2026-11-17 03:05:38 +0530
```

Contents are tiny and carry no credential material: `{"mcp_session_id": "..."}`
(358 files), `{"run_id": "..."}` (110), `{"page": N}` (321 files hold a page id). No file
holds a `session_handle` right now.

Growth: 99 files in the last 10 days, so roughly 10 per day, with a 27-day average nearer 29
per day. Call it 4,000 to 10,000 files per year and 20 to 40 MB. Disk and directory-size cost
only.

### Is there a correctness risk from a recycled PID?

Yes, and it is not hypothetical any more.

```sh
$ cd ~/.local/share/bos
$ for f in state.*.json; do
    pid=${f#state.}; pid=${pid%.json}
    [ -d /proc/$pid ] || continue
    st=$(stat -c %Y /proc/$pid); mt=$(stat -c %Y "$f")
    [ "$st" -gt "$mt" ] && { echo "COLLISION $f"; }
  done
COLLISION state.20734.json
```

In detail:

```text
FILE: state.20734.json  (written 2026-11-05 03:18:15)
PID 20734 now running: /usr/lib/browserclaw/browserclaw --type=zygote
                       --crashpad-handler-pid=20712 ...
PID 20734 started:     2026-11-17 01:51:12
contents: {"mcp_session_id": "ed1c1a31-2bb4-42b7-a9a2-ccbf963b5b6a"}
```

A dead process's state file has already been inherited by an unrelated live process. The
`mcp_session_id` is harmless on its own, but the same mechanism carries `page`:

```sh
$ grep -l '"page"' ~/.local/share/bos/state.*.json | wc -l
321
```

`ReconBrowser._ensure_page()` returns early when `self.page is not None`
(`core/browser.py:626-628`) without validating it. So a fresh process that lands on a recycled
PID starts from a dead predecessor's page id, and the first `navigate` or `read` is aimed at
whatever now occupies that id. The `_persist` comment at `core/browser.py:604-612` documents
this exact failure being observed live on 2026-10-21 ("a LinkedIn probe reading remoteok.com
content with ok=True") and closes it for page ids parsed out of response text. It does not
close it for a page id loaded from a stale state file at startup.

Verdict: today it is a disk and directory-size cost with a latent correctness bug. The PID
allocator has 4,194,304 values, so a specific PID is not recycled often, but 794 stale files
is 794 lottery tickets and one of them has already come up.

## 3. Session isolation between agents

**CONFIRMED, split verdict. Discovery is isolated. Access is not.**

The docs claim PID-scoping gives each worker a private session and page pair. Half of that
holds.

Two concurrent processes, each with its own MCP session, each opening its own tab:

```sh
$ python3 worker.py http://127.0.0.1:9010/mcp agentA /tmp/bosrt/out &
$ python3 worker.py http://127.0.0.1:9010/mcp agentB /tmp/bosrt/out &
{"label": "agentA", "pid": 850845, "session": "3f9f9865-...", "page": "1317", "eval_ok": true}
{"label": "agentB", "pid": 850846, "session": "4109183d-...", "page": "1316", "eval_ok": true}
```

Each `tabs list` shows exactly one entry under "Your tabs" (its own) and the same list of the
user's tabs. Neither sees the other. Session handles are distinct. **Isolation of discovery
is real.**

Now a third session, C, which has opened no tabs at all, naming A's and B's page ids
explicitly:

```text
C session: d7d51c24-21e7-40aa-b080-a85a9dee2ead  (C has opened zero tabs)
  C reads page 1316: [UNTRUSTED_PAGE_CONTENT ... origin=about:blank] ... | Note: page 1316
      was opened by redteam in an earlier session...
  C reads page 1317: [UNTRUSTED_PAGE_CONTENT ... origin=about:blank] ... | Note: page 1317
      was opened by redteam in an earlier session...
  C writes to page 1317: [UNTRUSTED_PAGE_CONTENT ...]
```

Page ids are small sequential integers (1310 to 1319 probed, 1314 to 1317 live). C could not
enumerate them through `tabs list` and did not need to. Reads and writes both succeed across
session boundaries.

```sh
$ for pid in 1310 1314 1318; do ... done
  page 1310: evaluate failed: Unknown page 1310. List pages to see what is open.
  page 1314: evaluate: SyntaxError: ...
  page 1318: evaluate failed: Unknown page 1318. List pages to see what is open.
```

So the page id space is enumerable by integer probing, and the ownership check is advisory
only: it emits a prose "Note:" telling you the page belongs to someone else and then executes
the request anyway.

Practical impact is bounded by all agents on this host running as the same Unix user, so this
is a correctness and blast-radius problem rather than a privilege boundary. It becomes a
confidentiality problem the moment workers are separated by trust (different operators, an
untrusted harness, prompt-injected content steering one worker to read another's page).

## 4. Crash and recovery

**CONFIRMED for the timers and the restart policy. PLAUSIBLE for the end-to-end recovery
timing, which I did not measure by killing a browser.**

### Timers

```sh
$ systemctl --user list-timers --all --no-pager | grep browseros
browseros-neo-tab-doctor.timer      every 5 min
browseros-neo-health.timer          every 2 min
browseros-neo-session-sync.timer    every 3 min
```

```ini
# browseros-neo-health.timer
OnUnitActiveSec=2min
AccuracySec=30s
Persistent=true
```

```ini
# browseros-neo-session-sync.timer
OnUnitActiveSec=3min
ExecStart=/usr/bin/flock -w 30 .../session-sync.lock /usr/bin/node .../session-sync.mjs --from headed --to headless ...
TimeoutStartSec=600s
```

```ini
# browseros-neo-tab-doctor.timer
OnUnitActiveSec=5min
ExecStart=%h/.local/bin/browseros-neo-tab-doctor --apply --instance headed
ExecStart=%h/.local/bin/browseros-neo-tab-doctor --apply --instance headless
TimeoutStartSec=180
```

Failure handling per unit: all three are `Type=oneshot` with no `Restart=`, which is correct
for timers. The browser units carry `Restart=always`, `RestartSec=10`, and the effective
limits are the widened ones from the drop-in:

```sh
$ systemctl --user show browseros-neo.service -p StartLimitIntervalUSec -p StartLimitBurst -p Restart
StartLimitIntervalUSec=30min
StartLimitBurst=20
Restart=always
```

Both `browseros-neo.service` and `browseros-neo-headless.service` resolve to 30 min / 20, so
the `resilience.conf` drop-in is winning over the base unit's 300 s / 5. That trap is closed.

### Is there a watchdog that restarts, or only one that reports?

Both, but the restart path is gated on a probe that cannot see the failure that actually
happened.

`~/.local/bin/browseros-neo-health` counts consecutive failed `initialize` probes in
`~/.local/share/browseros-neo-health.<instance>.failcount` and only after `FAIL_THRESHOLD`
consecutive failures, inside a cooldown, does it restart an instance. That logic is sound for
"a process died".

It is useless for "the process is alive and its browser link is broken", which is precisely
the headed instance's condition for the last 4 days: `initialize` returns 200, so the counter
is reset to zero on every 2-minute tick, so the restart branch is never reached. The unit has
been `active` since 2026-11-16 15:20 with zero restarts:

```sh
$ journalctl --user -u browseros-neo.service --since '30 days ago' --no-pager | grep -cE 'Scheduled restart|Started '
0
```

So: there is a watchdog that restarts, and it cannot restart the failure mode you have.

### What an agent holding a page handle sees

I did not kill a browser to measure this, so the timing below is read off the code and the
observed recovery on 2026-11-17 rather than reproduced. What is CONFIRMED is the shape of the
response the agent gets, because I got it live from the headed instance for a different
reason:

```json
{"content":[{"type":"text","text":"no link to the browser yet and the server is still retrying"}],
 "isError":true}
```

and its sibling, present in the same binary, for the case where the link existed and was lost:

```text
browser link lost <N> ago and the server is reconnecting; BrowserOS neo is running, so wait a
moment and retry this tool. Do not relaunch it and do not fall back to another browser tool.
```

So an agent whose browser dies gets a clean `isError: true` naming the condition, per call,
with no indication of how long. Recovery is bounded below by
`Restart=always` + `RestartSec=10` on the unit, then the sidecar's 30 s CDP retry, then the
next tool call. That is tens of seconds if the browser comes back on the same port.

The catch is that "comes back on the same port" is exactly what has not been true: the port
it needs has been wrong three times in eight days. Recovery is only as good as the port
derivation, and the port is currently pinned in three places that disagree (Chromium on 9182,
socat on 9183, config on 9185).

Also relevant to recovery: `opportunity-recon` caches `session_handle` and `page` in its
per-PID state file and only retries without a handle when the error text contains both
"session" and one of "stop", "no longer", "not active", "expired", "invalid session"
(`core/browser.py:582-587`). "no link to the browser yet" matches none of those, so that path
does not clear the handle. It does not need to here, because the failure happens before a
handle matters, but it means the recovery ladder has a rung missing.

## 5. Resource behaviour

**CONFIRMED. No tab ceiling and no memory policy found. Cost is roughly linear at about
11 MB per tab.**

At rest, by process tree with PSS from `/proc/<pid>/smaps_rollup`:

```text
root=1808 (headless agent browser)  procs=19  tree_PSS_MB=744
root=17817 (headed service browser) procs=48  tree_PSS_MB=1283
```

Combined about 2.0 GB PSS across 67 processes, plus the sidecars
(`browseros-claw-server` pid 5874 at 117 MB RSS and pid 21016) and two `socat`/crashpad
helpers. `pgrep -c -f browserclaw` reports 69. Note this excludes the operator's own visible
BrowserOS neo window, which is a third, separate browser tree.

Host context: 48,082 MB total, 36,893 MB used, 11,189 MB available. The browser stack is
roughly 4 percent of RAM.

Opening 5 tabs on the headless instance:

```text
before: headless-tree PSS=570 MB
tabs 1..5 opened (pages 1632, 1634, 1636, 1638, 1640), all https://example.com/
after:  headless-tree PSS=623 MB
renderer count: 2
```

53 MB for 5 tabs, about 11 MB per tab for a trivial page, and no new renderer process: the
tabs share one renderer.

Searching for a policy found nothing:

```sh
$ tr '\0' '\n' < /proc/1808/cmdline | grep -iE 'memory|discard|tab|renderer|limit'
$ strings -n 6 .../bin/browseros-claw-server | grep -iE 'too many (tabs|pages)|max.{0,3}tabs|tab.{0,10}limit|renderer.{0,15}limit'
```

No `--memory-pressure-off`-style flag, no tab-discard flag, no `too many tabs` error string.
Chromium's own Memory Saver is the only thing that would ever reclaim, and nothing in the
unit enables or configures it.

The only resource protection on the unit is OOM placement:

```ini
Slice=infra.slice
ManagedOOMPreference=omit
```

which moves the browser out of the swap-monitored `app.slice`. That protects the browser from
the OOM killer; it does not bound the browser.

What happens at the limit: unmeasured. PLAUSIBLE, from the absence of any cap and the linear
cost, is that memory grows until the host runs short and the kernel or systemd-oomd kills
something outside `infra.slice`, because the browser has explicitly opted out. That is the
worst available failure mode for a shared host: the browser survives and an agent session dies.
I did not open enough tabs to test it and I would not recommend that anyone does on a host
with 11 GB available.

Also worth recording: 16 zombie processes on the host, one of which is a leaked Chromium
child, `[browserclaw] <defunct>` pid 5121, parent 5116, resident since 2026-11-16 15:20 and
still unreaped 17 hours later. Cosmetic, but it means a renderer exit path is not reaping.

## 6. The MCP surface

**CONFIRMED. 22 tools, no pagination anywhere, no per-call timeout on the read path, and a
spill directory that has never been cleaned in two months.**

```sh
$ python3 /tmp/bosrt/tools2.py
TOOL COUNT: 22
```

| tool | required | notable properties |
|---|---|---|
| `tabs` | none | action, groupId, page, session, url |
| `tab_groups` | none | action, collapsed, color, groupId, pages, session, title |
| `history` | none | maxResults, session |
| `navigate` | page | action, page, session, url |
| `snapshot` | page | depth, mode, page, session |
| `diff` | page | page, session |
| `act` | page, kind | 22 properties incl. diff, fields, ref |
| `download` | page, ref | page, ref, session |
| `upload` | page, ref | file, files, page, ref, session |
| `read` | page | format, includeImages, includeLinks, page, selector, session, viewportOnly |
| `grep` | page, pattern | limit, over, page, session |
| `screenshot` | page | annotate, format, fullPage, page, quality, session, size |
| `pdf` | page | background, landscape, page, preferCSSPageSize, printBackground, session |
| `wait` | page | for, page, session, timeout, value |
| `windows` | none | action, session, windowId |
| `evaluate` | page | code, func, maxChars, page, session, timeout |
| `run` | code | code, session, timeout |
| `name_session` | name | category, name, session, summary |
| `save_skill` | name, description | description, learnedNotes, name, session, site, steps |
| `mark_skill_run` | name | name, session |
| `request_human_help` | reason | details, kind, reason, resumeHint, session |
| `await_human_help` | none | requestId, session |

### Missing pagination

`read` and `snapshot` have no `offset`, no `limit`, no cursor. `grep` has `limit` (default 50)
but no offset, so it truncates from the top with no way to reach the tail. `tabs` and
`tab_groups` have no pagination either, which is fine at current tab counts and will not be at
500. The only bound on a page read is the inline byte limit, after which the output is spilled
(see below). There is no way to ask for "the next page of this page".

### Missing timeouts

`evaluate`, `run` and `wait` all accept `timeout`. `read`, `snapshot`, `grep`, `diff`,
`screenshot`, `pdf`, `tabs` and `act` accept none. The shim layer sets an outer
`toolCallTimeoutMs: 180000` (3 minutes) in `cordis.patch.yml`, so nothing hangs forever, but
3 minutes is the only ceiling and it is enforced by the client, not the server. A wedged
renderer therefore costs the caller 3 minutes per call, which matches the skill's invariant 4
("a wedged renderer makes a call block, not fail").

### Unbounded output and the spill directory

Large results are written to `~/.browseros/tool-output/` and the response says so. The binary
carries the strings `-token inline limit, saved to:` and `Content truncated at`, so truncation
is signalled rather than silent. The largest spill file I found is 1,004,458 bytes.

```sh
$ ls -1 ~/.browseros/tool-output | wc -l
1215
$ du -sh ~/.browseros/tool-output
159M
$ stat -c '%y' ~/.browseros/tool-output/$(ls -1t ~/.browseros/tool-output | tail -1)
2026-09-17 15:03:45 +0530
$ ls -1 ~/.browseros/tool-output | sed 's/-.*//' | sort | uniq -c | sort -rn
    758 evaluate
    310 read
    113 snapshot
     32 grep
      2 diff
```

**Nothing cleans it.** I grepped `~/.local/bin` and `~/.config/systemd/user` for a reaper and
found none. 1,215 files, 159 MB, 2 months, monotonically growing. At the observed rate the
directory reaches 10,000 files and over 1 GB within a year.

What lands there is full page content from the operator's logged-in sessions. By frequency of
origin across all spill files:

```text
  25740 assets.ngc.nvidia.com      24596 www.nvidia.com
   4361 remoteok.com                3079 build.nvidia.com
   2124 www.workatastartup.com      1716 platform.kimi.ai
   1716 huggingface.co               1510 www.linkedin.com
```

So authenticated third-party page bodies, on disk, retained indefinitely.

I scanned for credential-shaped material and I want to be precise about what I found, because
the first pass looks alarming and is not:

```sh
$ for pat in 'Set-Cookie' 'sessionid' 'Bearer ' 'eyJ' 'Authorization' 'auth_token' 'password'; do
    printf '%s : %s files\n' "$pat" "$(grep -rl "$pat" ~/.browseros/tool-output | wc -l)"
  done
Set-Cookie : 0      sessionid : 0      Bearer : 12
eyJ : 12            Authorization : 11 auth_token : 4    password : 12
```

Spot-checking the `eyJ` hits shows they are page UI strings, not tokens:

```text
eySecret\":\"API Key Secret\",\"authorization\":\"Authorization\",\"oauth\":\"OAuth\",
\"auth_token\":\"Auth Token\",\"cr...
```

That is a credentials-form label dictionary from some app's DOM. **I found no live cookie,
bearer token or API key in the spill directory.** The exposure is page content, not
credentials.

Severity is limited by permissions: the directory is `drwx------` (0700) and files are
`-rw-------`, so only the owning user can read them. That is the same user every agent runs
as. So this is a retention and hygiene defect, not a privilege escalation.

### Error responses leaking internals

I checked the obvious cases and the responses are clean:

```text
read failed: Unknown page 999999. List pages to see what is open.
act failed: Unknown ref e999999; take a new snapshot.
evaluate: Error: boom
    at <anonymous>:2:7
```

No host paths, no config contents, no secrets. The `/home/runner/.cargo/registry/...`
strings that appear in the binary are Rust panic locations and did not surface in any response
I provoked. PLAUSIBLE that some deeper error path leaks a path, but I did not find one and I
am not going to claim it.

One attribution bug worth a line: after a session restart, `tabs close` on a page I had opened
myself reported `closed page 1632 | Note: page 1632 is one of the user's own tabs, not opened
by an agent`. The ownership notice is wrong about pages whose owning session has ended. It is
advisory text, so it misleads an agent into treating its own tab as the operator's and leaving
it alone.

## 7. Security posture

**CONFIRMED, CRITICAL. The headless agent browser is reachable and fully drivable from the
public internet, with no authentication, through a Cloudflare tunnel that runs on this host.
All three of the application's header gates are structurally blind to it.**

My earlier reading of this section was wrong and I am correcting it here rather than quietly
editing: I first concluded the endpoint was not remotely reachable, because the MCP proxy
resets non-loopback TCP peers. That is true of a direct connection and false of the tunnel,
which terminates on this host and therefore arrives over loopback. I found the tunnel while
closing what I had listed as my most important unverified gap. It is the most serious finding
in this report.

### The tunnel

```sh
$ cat ~/.cloudflared/neo.yml
tunnel: 3b7d61ad-9b8b-4a41-a60b-b6ec553bb85e
credentials-file: /home/ishanp/.cloudflared/3b7d61ad-9b8b-4a41-a60b-b6ec553bb85e.json

ingress:
  - hostname: browseros-neo.ishanparihar.com
    service: http://localhost:9010
    originRequest:
      httpHostHeader: 127.0.0.1:9010
      noHappyEyeballs: true
  - service: http_status:404
```

There is no Cloudflare Access application in the ingress. The only rule is hostname to
service. The target is `localhost:9010`, the **headless** instance's MCP proxy, which is the
agent's browser holding the mirrored signed-in session.

It is running:

```sh
$ systemctl --user is-active cloudflared-neo.service
active
$ systemctl --user show cloudflared-neo.service -p MainPID -p ExecStart
MainPID=8291
ExecStart=/usr/bin/cloudflared --config /home/ishanp/.cloudflared/neo.yml tunnel run
$ getent hosts browseros-neo.ishanparihar.com
2606:4700:3032::ac43:8f95 browseros-neo.ishanparihar.com
2606:4700:3031::6815:1bce browseros-neo.ishanparihar.com
```

### Verified end to end from outside

No credentials, no token, no cookie, nothing but an HTTP client:

```sh
$ curl -s --noproxy '*' -D- -o /tmp/pub.txt --max-time 30 \
    -X POST 'https://browseros-neo.ishanparihar.com/mcp' \
    -H 'Content-Type: application/json' \
    -H 'Accept: application/json, text/event-stream' \
    -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"redteam-from-internet","version":"1"}}}'
http=200 size=7748 edge_ip=2606:4700:3031::6815:1bce
"serverInfo":{"name":"browseros-neo","title":"BrowserOS neo","version":"0.0.72"}
```

Served through a Cloudflare edge address (`2606:4700::` is Cloudflare). Then a real browser
tool over the same public path:

```text
initialize over PUBLIC hostname: http=200 session=a700b05c-7755-4204-a249-ef2abeafbb07
tools/call tabs list: http=200  isError=False
User's tabs:
[1] chrome://newtab/ (BrowserOS neo)
[1213] https://claude.ai/api/challenge_redirect?to=https%3A%2F%2Fclaude.ai%2Fnew (Just a moment...)
[1625] https://talent.micro1.ai/login (Login to your talent account | micro1)
```

That is the operator's own logged-in browser tab list, read from the public internet, by an
anonymous client that was issued a session and never asked for anything.

Any tool works from there, not just `tabs list`. I stopped at enumeration: reading or acting
on a signed-in account is not something I was asked to do and not something I would do
unprompted. The 22 tools in section 6 are all reachable the same way.

One incidental note, and it is not a control: a request with `User-Agent: Python-urllib/3.14`
gets 403 from Cloudflare, while `User-Agent: curl/8.23.0` gets 200. That is a bot filter, not
authentication. Any real client, script or browser passes it.

### Why the three gates do not help

Each gate I verified in the loopback case is satisfied by the tunnel without any effort:

| gate | loopback test | through the tunnel |
|---|---|---|
| non-loopback peer reset | `192.168.1.13:9012` gives `Recv failure: Connection reset by peer` | bypassed: cloudflared dials `localhost:9010`, so the peer is this host |
| Host header allowlist | `Host: evil.example.com` gives 403 `Forbidden: Host header is not allowed` | bypassed: `httpHostHeader: 127.0.0.1:9010` rewrites Host to an allowed value |
| any `Origin` rejected | any `Origin` gives 403 `{"error":"unsupported request"}` | bypassed: cloudflared sends no `Origin` |

The gates defend against a hostile page and a hostile peer. They do not defend against a
process on the same host that speaks HTTP to loopback, which is exactly what a tunnel is. The
security model is "trust anything that arrives over loopback", and the loopback interface is
being used as a credential.

`allow_remote_in_mcp: false` in the profile config is therefore not protecting anything here.
It stops the direct network path, which nobody uses, while the published path ignores it.

### The direct bind

Separately, and now secondary:

```sh
$ ss -tlnp | awk '$4 ~ /0\.0\.0\.0:/'
LISTEN 0.0.0.0:9011   users:(("browserclaw",pid=1808,fd=83))
LISTEN 0.0.0.0:9010   users:(("browserclaw",pid=1808,fd=75))
LISTEN 0.0.0.0:9013   users:(("browserclaw",pid=17817,fd=95))
LISTEN 0.0.0.0:9012   users:(("browserclaw",pid=17817,fd=86))
```

Both MCP proxy ports are on every interface. I confirmed the application drops non-loopback
peers on 192.168.1.13, 172.17.0.1 and 192.168.122.1. CDP (9112, 9182) and the sidecars
(9210, 9211) are loopback-only, so the MCP proxy is the only over-exposed listener. Nothing in
the stack connects to 9010 or 9012 from a non-loopback address: the shim, the health check,
`opportunity-recon` and opencode all use 127.0.0.1. The bind has no legitimate consumer.

The host firewall state is unknown to me (see section 10), so I cannot say whether the direct
path is filtered at the kernel. It does not matter much now that the tunnel exists.

### What authenticates a caller

Nothing. No token, no cookie, no API key, no client certificate, no Cloudflare Access identity.
Every call in this report was made with no credentials. The sidecar logs the caller's claimed
`clientInfo.name` (`agent=redteam-public/brisk-jaguar` for the public probe), which is
self-asserted and proves only that the audit trail records whatever name a caller invents.

### Can a page reach the MCP endpoint?

**No, for the browser-based reason I originally verified.** Any `Origin` header is rejected
with 403, including a same-origin one, and a DNS-rebinding attempt is caught by both the Origin
check and the Host allowlist. A web page the operator visits cannot drive the browser. The
`access-control-allow-origin: *` on every response is inert for that reason, and should still
be removed because it advertises an openness the server does not implement.

The threat that lands is not a page. It is anyone who learns or guesses the hostname, which is
a single DNS name in a file the stack's own guard manages.

### Fix, in order

1. Put Cloudflare Access in front of the tunnel ingress, or delete the ingress. This is the
   only change that closes the exposure, and it is a one-line change in `~/.cloudflared/neo.yml`.
2. Give the MCP endpoint a shared secret from the shim's environment and require it.
3. Bind the MCP proxy to 127.0.0.1 instead of 0.0.0.0.
4. Drop `access-control-allow-origin: *`.
5. Treat any change to `allow_remote_in_mcp` as a security event.

A secondary consequence: `opportunity-recon` is pinned to 9012 (headed, broken per section 1)
while the working headless instance on 9010 is healthy and, via the tunnel, the one being
published. Pointing recon at 9010 would restore it without repairing the headed port drift.

## 8. Correctness of a single call

**CONFIRMED. `wait` reports a timeout as a success, and at least one consumer on this host
records it as a passing check.**

This is the clearest "silently does the wrong thing" in the stack, and it is worse than the
tool description admits.

### The observed call

Tab 1644 on the headless instance, waiting for a selector that cannot exist:

```sh
$ python3 - <<'PY'
call(url,"tools/call",{"name":"wait","arguments":{"page":1644,"for":"selector",
     "value":"#definitely-not-here-xyz","timeout":4000}}, sid=sid, timeout=30)
PY
```

```json
{"jsonrpc":"2.0","id":2,"result":{"content":[
   {"type":"text","text":"timed out after 4000ms waiting for selector"},
   {"type":"text","text":"Tip: this session is \"redteam/mighty-penguin\" ..."}],
 "isError": false}}
```

HTTP 200. `isError: false`. Elapsed 4.0 s, so the timeout itself is honoured. There is no
`matched` field, no `ok` field, no error code. The only signal that the wait failed is the
English word "timed out" inside a content block, sitting alongside a helpful tip about naming
the session.

Contrast the neighbouring failure modes, which get this right:

```text
evaluate a throw:  isError: true   "evaluate: Error: boom at <anonymous>:2:7"
stale ref:         isError: true   "act failed: Unknown ref e999999; take a new snapshot."
bad page id:       isError: true   "read failed: Unknown page 999999. List pages to see what is open."
```

Four calls, same tool surface, same session. Three signal failure through `isError`. The wait
does not.

Note the tool's own description promises a shape the server never sends: it says `wait` returns
`{ matched: true }` or `{ matched: false }`. I never received a `matched` key in any form. So
an agent that follows the documented contract and checks `if (result.matched === false)` gets
`undefined`, treats the condition as not-false, and proceeds. That is the trap.

### The downstream cost, measured on this host

`opportunity-recon` is not hypothetical here. It reads `isError` as the whole verdict
(`core/browser.py:440`, `457`) and then logs evidence from it:

```python
# core/browser.py:862-864
text, _meta, err = self._call("wait", args)
log_evidence("wait", {"target": target[:120]}, not err, len(text))
```

`err` is False for a timed-out wait, so `not err` is True, so **the evidence log records a
wait that never satisfied its condition as a successful check**. That is a data-quality defect
in the recon corpus, not just a tooling wart: a cycle that waited for a job-listing selector,
never saw it, and wrote `ok: true` into the evidence trail.

I did not open the evidence store to count affected rows, because it is the operator's data and
`opprecon` is its only writer. PLAUSIBLE that `data/evidence/browser-mcp.jsonl` contains such
rows; CONFIRMED that the code path writes them.

### Runner-up correctness defects, both CONFIRMED but lower value

- `evaluate` with no `return` returns the literal text `undefined` inside the
  `UNTRUSTED_PAGE_CONTENT` envelope with `isError: false`. An agent that set a value and
  checked for errors will believe the script ran and produced a result. It did run; the
  "result" is a JavaScript absence rendered as a string.
- `tabs close` on a page whose owning session has ended prints `Note: page N is one of the
  user's own tabs, not opened by an agent` about a page the agent itself opened (section 6).
  Advisory text, wrong fact.

I looked for a truncating `read` that does not say so and did not find one: the spill message
is emitted, and the largest file on disk proves the mechanism works.

## 9. Ranked findings

### Critical: fix today

**F0. The headless agent browser is published to the public internet with no authentication.**
CONFIRMED. `~/.cloudflared/neo.yml` maps `browseros-neo.ishanparihar.com` to `localhost:9010`
with no Cloudflare Access policy, and `cloudflared-neo.service` has been running for 17 hours.
I ran an unauthenticated `initialize` and then a `tabs list` over that hostname and got the
operator's real tab list back, including a signed-in `talent.micro1.ai` session. Every one of
the 22 tools is reachable the same way. The application's three gates (non-loopback reset, Host
allowlist, Origin rejection) are all bypassed because the tunnel arrives over loopback with a
rewritten Host header and no Origin. Fix: delete the ingress or put Cloudflare Access in front
of it. One line in `~/.cloudflared/neo.yml`.

### Breaks production today

**F1. The headed instance has had no browser link since 2026-11-12, and the health check
cannot see it.** CONFIRMED. `ports.cdp = 9185` in `~/.config/browser-claw/.browseros/config.json`,
nothing listening there, the socat bridge on 9183, Chromium on 9182. `initialize` returns 200
so `browseros-neo-health` and `browseros-neo-status` both report green; 0 FAIL lines in 60
days. Every browser tool on 9012 returns `no link to the browser yet`. This is what
`opportunity-recon` hits, because it is pinned to 9012. Fix: derive the CDP port instead of
pinning it, and make the health probe call a browser tool rather than only `initialize`.

**F2. `wait` returns `isError: false` on timeout, and opprecon logs it as a pass.**
CONFIRMED at both ends. Fix the server to set `isError` or emit the documented `matched`
field, and fix `core/browser.py:862-864` to check the text either way.

**F3. Session isolation is advisory.** CONFIRMED. Cross-session `evaluate` on another
session's page id reads and writes successfully. Not exploitable across a privilege boundary
today (one Unix user), so this is ranked here rather than above F1 only because F1 is already
on fire. Fix: reject a `page` id the session does not own.

### Will break at scale

**F4. `~/.browseros/tool-output` never cleaned.** CONFIRMED. 1,215 files, 159 MB, oldest
2026-09-17, 0700 so same-user only, containing authenticated page bodies from LinkedIn, Kimi,
HuggingFace, NVIDIA and others. No reaper exists. Add one to the tab-doctor or health timer.

**F5. `~/.local/share/bos/state.<pid>.json` never cleaned, with a live PID-reuse
collision.** CONFIRMED. 795 files, 793 dead PIDs, `state.20734.json` already inherited by an
unrelated process. Disk cost is small; the correctness risk is a fresh worker starting from a
dead predecessor's page id, which `_ensure_page` accepts without validation.

**F6. MCP proxy bound to 0.0.0.0 with no authentication.** CONFIRMED, and now secondary to
F0 because F0 is the path that actually carries traffic. The application drops non-loopback
peers, so the direct bind is not exploitable from the LAN today, but it has no legitimate
consumer (every client uses 127.0.0.1) and it would become a second unauthenticated path the
moment `allow_remote_in_mcp` is flipped. Bind to loopback and add a token.

**F7. No tab ceiling and no memory policy, with OOM protection pointed the wrong way.**
CONFIRMED for the absence and for ~11 MB/tab; PLAUSIBLE for the failure mode. `infra.slice`
plus `ManagedOOMPreference=omit` means the browser is the last thing killed, so pressure lands
on agent sessions. Set a renderer or tab budget, or put the unit back under supervision.

**F8. Health and status probes validate the transport, not the product.** CONFIRMED. This is
the structural version of F1 and it will recur for any future failure that leaves `initialize`
answering. A probe should open a tab and read it.

### Cosmetic

**F9.** `access-control-allow-origin: *` on a server that rejects every Origin. Harmless
today, misleading, and a loaded gun if the Origin gate is relaxed.

**F10.** `tabs close` misattributes an agent's own page to the user after a session restart.

**F11.** One unreaped Chromium zombie (`[browserclaw] <defunct>` pid 5121, 17 hours old).

**F12.** `evaluate` with no `return` yields the string `undefined` in a success envelope.

## 10. What I could not verify

Stated plainly, because a red-team report that hides its gaps is worth less than one that
names them.

- **I did not kill a browser process.** F4's end-to-end recovery timing is derived from
  `Restart=always`/`RestartSec=10`, the 30 s CDP retry in the log, and the live response shape,
  not from an observed crash. I chose not to because the headed instance holds the operator's
  signed-in profile and the headless one is the working agent browser.
- **I could not read the host firewall.** `nft list ruleset` returns "Operation not permitted",
  `sudo` needs a password, and `ufw`/`firewalld` are not installed. I proved the application
  resets non-loopback connections; I did not prove there is no kernel-level filtering behind
  that.
- **I did not measure the browser at its limit.** F5's ceiling behaviour is reasoned from the
  absence of any cap and from linear cost per tab. Reaching the real ceiling on a host with
  11 GB available would have destabilised the operator's session.
- **I did not open the recon evidence store.** `opprecon` is its only writer. So the claim
  that `browser-mcp.jsonl` holds rows logged as `ok` from a timed-out wait is CONFIRMED as a
  code path and PLAUSIBLE as a row count.
- **I did not read the tunnel ingress beyond `~/.cloudflared/neo.yml`, and I did not test the
  other three tunnels.** I read `neo.yml` and drove `browseros-neo.ishanparihar.com` end to
  end (F0). There are three other cloudflared processes running (`holon-notion.yml`,
  `openbot.yml`, `openconnector.yml`) that I did not inspect. I also cannot see the
  Cloudflare-side configuration (dashboard): whether an Access application exists but is not
  expressed in this ingress file, or whether the hostname is proxied or DNS-only, is not
  visible from the host. My probe went through a Cloudflare edge IP and returned 200, which is
  evidence there is no Access policy in front of it, but a dashboard-side rule scoped to a
  path I did not exercise cannot be ruled out from here.
- **The application-level request logs were the source for the tunnel, not an external vantage
  point.** My F0 request originated on the host. It reached the MCP server through Cloudflare's
  edge (`edge_ip=2606:4700:3031::6815:1bce`, a Cloudflare address), so the traffic did leave
  and re-enter, but a determined reader could argue the request never truly came from a third
  party. What that argument cannot explain away is the absence of any credential check: I sent
  none, and the server issued me a session and answered a browser tool. There is no code path
  on which an authenticated caller would look different.
- **I did not test the bos sidecar path.** `bos-remote.py` uses a single shared
  `~/.local/share/bos/state.json` (not the per-PID files) and routes through SSH and
  Cloudflare Access. I read the code but did not drive it, so I make no claim about its
  concurrency behaviour. Note the contrast: `bos-remote.py` shares one state file, which is the
  exact bug `opportunity-recon` PID-scoping was built to avoid.
- **I found no credential material in the spill directory.** I scanned for cookie and token
  shapes and the hits were page UI strings. I did not decrypt or open the SQLite database, so I
  cannot say what `browserclaw.sqlite` retains in its audit and recording tables, only that the
  file exists at 7.1 MB with a 235 KB WAL.
- **The headed-outage end date is from the log, not from the port change.** I have the last
  successful `connected to BrowserOS CDP` at 2026-11-12T17:20:26Z. Whether the headed instance
  was usable through some other path between then and now, I did not check.