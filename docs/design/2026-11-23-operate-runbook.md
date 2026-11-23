---
status: proposed
date: 2026-11-23
description: "The OPERATE runbook for the 2026-11-23 plan: the live-instance rows (keys gc + wiring, launcher pin, backup/config prune, token rotation) that the audit's workspace-write sandbox cannot execute, each with its read-only evidence, exact command, and done-when."
tags: [plan, runbook, operate, operational-readiness, instance]
---

# OPERATE runbook — the live-instance rows from the 2026-11-23 plan

**Status:** prepared, NOT executed. Every row below mutates the live instance at
`$HOLON_HOME` (`~/holon`) or the operator's `~/.config/holon/`, which the audit's
workspace-write sandbox mounts read-only. They are the operator's to run, in order, from a
normal shell. Each names its **evidence** (measured this session, read-only), its **command**,
and its **done-when**.

These are the Gate D (`OPERATE`) and Gate A-1 (`DECIDE`→`O-4`) rows of
[`2026-11-23-remaining-gaps-redundancy-consolidation-and-operational-upgr.md`](2026-11-23-remaining-gaps-redundancy-consolidation-and-operational-upgr.md).
The kernel `WORK` rows (W-3, W-5/M3) are done in code and recorded separately.

---

## O-1 · Collect the 127 orphan Chair keys, then wire the sweep

**Evidence (read-only, 2026-11-23):** `ls ~/.config/holon/keys/*.chair | wc -l` → **127**.
A prior sweep collected 78 into `keys.quarantine/` (STATUS.md, 2026-10-24); 127 have
re-accumulated because every scratch-home `holon init` / test run mints a key and nothing
collects them on a cadence. Each file is a 48-byte valid Chair credential; perms are correct
(0600, dir 0700) but the count is an unmanaged credential surface.

**Command (dry-run first — it only reads):**
```sh
# 1. see what would move (read-only; names each orphan and the live key it keeps)
holon --home ~/holon keys gc            # --mode ro is the default

# 2. apply: orphans move to keys.quarantine/ (a recovery is a `mv` back)
holon --home ~/holon keys gc --apply
```

**Done when:** `holon --home ~/holon keys gc` reports **0 orphans** (only the live instance's
key remains), and `~/.config/holon/keys/*.chair` is back to a small single-digit count.

**Then wire it so it does not re-accumulate** (the half that makes O-1 permanent). Add a
`ExecStartPost` to the tick path, or a daily timer:
```sh
# option A — a line in the heartbeat unit (systemctl --user edit holon-tick.service):
#   ExecStartPost=/usr/bin/env holon --home %h/holon keys gc --apply
# option B — a dedicated timer (mirrors holon-instance-autocommit.timer):
#   a holon-keys-gc.service running `holon --home ~/holon keys gc --apply`,
#   on a OnCalendar=daily timer.
systemctl --user daemon-reload && systemctl --user restart holon-tick.service
```
> Note: a Chair-gated alternative is to make `holon init` reuse a per-instance key rather than
> minting a fresh one each call; that is a kernel change (W-class), not an OPERATE row. Wiring
> the sweep is the cheap closure.

---

## O-2 · Point the launcher at a committed tree, not the working tree

**Evidence (read-only):** `readlink -f "$(command -v holon)"` resolves to
`…/my-projects/holon/bin/holon`, and `bin/holon` sets
`PYTHONPATH="$ROOT"` where `$ROOT` is the **working tree** of the actively-developed checkout.
So `holon tick` imports whatever is on disk — HEAD moved 3× during the audit, and
`doctor code.dirty` is structurally guaranteed to fire. This is the highest-leverage row for
"production-grade always-on."

**Options (operator picks one):**

- **(a) Pin to a release tag.** Tag a known-good commit and point the launcher there:
  ```sh
  cd ~/Documents/github/my-projects/holon
  git tag -a holon-2026.11.23 -m "always-on baseline" <known-good-sha>
  # make a clean, detached checkout of the tag and point the launcher at it:
  git worktree add ~/holon-release holon-2026.11.23
  ln -sfn ~/holon-release/bin/holon ~/.local/bin/holon
  ```
  The release tree does not move under the heartbeat; upgrades are a deliberate `git checkout`.

- **(b) Keep the dev launcher but refuse to tick a dirty tree.** A kernel change (W-class): the
  tick path checks `git status --porcelain` in `distribution_root()` and aborts with an incident
  when it is non-empty. (Not done here — it edits `service.py`, which a concurrent session holds.)

**Done when:** `readlink -f ~/.local/bin/holon` resolves into a tree whose `git status` is clean
and does not change between ticks; `doctor code.dirty` reads 0 on the next heartbeat.

> **This row is why the audit found HEAD red mid-session:** a concurrent session committed the
> M3 `test_dream.py` additions (HEAD `5b8ee28`) **without** the `dream.py` evidence-scrub that
> makes them pass. Until that fix lands (it is staged in the working tree now), `holon tick` on a
> clean checkout of HEAD fails `test_an_injection_in_a_research_brief_is_scrubbed`. Pinning to a
> tag that includes both halves is the fix; see the closing note.

---

## O-3 · Prune the operator backup artifacts

**Evidence (read-only):** `du -sh ~/holon/backups` → **8.4 GB** across 80 entries. Kernel
retention already works (keep=3; exactly 3 `holon-backup-*` dirs, newest 3 days). The bulk is
**operator artifacts the kernel `prune` deliberately ignores**: one `manual-2026-11-21T2100-execution`
at **4.5 GB**, plus ~76 `.bak` / `manual-*` / restore-point entries. Disk: 144 GB free of 910 GB
(85% used) — not urgent, but unbounded.

**Command (archive, do not delete — law 3):**
```sh
cd ~/holon/backups
mkdir -p archive
# move the big manual snapshots and restore-points into archive/ (reversible)
mv manual-2026-11-21T2100-execution manual-2026-11-16T1120 manual-2026-11-16T1102 \
   manual-2026-11-16T1040 post-tombstone-2026-11-14 archive/ 2>/dev/null
# the loose *.bak-* beside the files they back up
mkdir -p archive/bak && mv *.bak-* archive/bak/ 2>/dev/null
du -sh ~/holon/backups ~/holon/backups/archive
```
To actually reclaim the 4.5 GB once you have confirmed you do not need that snapshot:
`rm -rf ~/holon/backups/archive/manual-2026-11-21T2100-execution` (operator's call — it is a
pre-migration execution snapshot).

**Done when:** `du -sh ~/holon/backups` is back to the kernel-managed `holon-backup-*` set
(~2.2 GB, 3 copies) plus `archive/`, and `df -h ~` shows the reclaimed space.

---

## C-3 · Archive the `holon.toml.bak-*` copies

**Evidence (read-only):** **6** `holon.toml.bak-*` snapshots sit at the instance root
(a migration-era copy per config change). Same disposition as O-3.

```sh
cd ~/holon && mkdir -p backups/config-archive && mv holon.toml.bak-* holon.toml.pre-*.bak backups/config-archive/ 2>/dev/null
```

---

## O-4 / A-1 · Rotate the Telegram bot token (the one confirmed secret exposure)

**Evidence (read-only, confirmed):** the instance repo's `.gitignore` documents the token was
committed in `57c6fa3`; `git show 57c6fa3:telegram.json` returns a 67-byte token-bearing file,
and `git log -S token` confirms it is in history. The file was moved to
`~/.config/holon/telegram.json` (0600) and `git rm --cached`, but **history retains it**. The
instance repo is local-only (no remote), so the blast radius is this disk — but a live credential
in 234 MB of git history is a rotate-it decision.

**This is a DECIDE row (the Chair's) before it is an OPERATE row:** rotate + accept-history
(local-only, simplest) vs rotate + purge-history. Then:

```sh
# 1. rotate at the provider (BotFather: /revoke then /token) -- operator's hands
# 2. write the NEW token to the instance path the adapter reads first (0600):
install -m 600 /dev/stdin ~/.config/holon/telegram.json <<< '{"bot_token":"<NEW>"}'
# 3. verify the kernel sees it and a send works:
holon --home ~/holon doctor 2>&1 | grep -i telegram.token     # expect: no finding
holon --home ~/holon msg send chair --kind question --text "token rotated, digest live"
```
If you choose **purge-history** (only if the instance repo will ever be pushed anywhere), the
history rewrite is a separate, destructive operation (`git filter-repo` / BFG) — out of scope for
this runbook and a deliberate Chair decision.

**Done when:** `doctor telegram.token` is silent, a live `msg send chair` records `sent`, and the
old token is rejected by the provider.

---

## What is NOT in this runbook (and why)

- **Chair DECIDE rows** (A-2 reach posture, A-3 scrub-law replacement, A-4 register decisions) —
  no code; they gate the W-rows and are recorded in the plan.
- **Destructive history rewrite** (A-1 purge option) — a separate Chair decision.
- **W-1 / W-2 / W-4** (kernel WORK rows) — W-4 = register H27 `holon onboard` (Chair-gated on
  D1–D3); W-1/W-2 depend on A-3/A-2. W-3 and W-5/M3 are done in code (see the plan's execution note).

---

## ADDENDUM — O-T1 / O-T2: the Telegram inbound surface

These two rows are the Gate D (continued) Telegram rows of the plan's addendum of this date. They
are here rather than in the plan because they are commands, not code — and because the first one
is the difference between "the phone answers" and "the phone is a speaker".

### O-T1 · Restart the inbound unit, then prove a poller exists

**Evidence (read-only, 2026-11-23 03:58 IST):** neither bot has a consumer. Telegram answers
`409 Conflict` to a second `getUpdates` while one is long-polling; a probe with an offset past
every update returns empty with **no** conflict on both `@ip_holonc_bot` and `@ip_holon_bot`
(`measure_surface.py`). The dashboard unit's journal ends `Nov 21 09:43:47` — fifteen
consecutive `getUpdates failed: The read operation timed out` — and there is no restart after it,
despite `Restart=always`. `$HOLON_HOME/telegram-offset` last moved `2026-11-21 08:56:45`.

**Commands:**
```sh
# 1. what the unit is doing now (read-only)
systemctl --user status holon-telegram-dashboard.service --no-pager
journalctl --user -u holon-telegram-dashboard.service -n 30 --no-pager

# 2. start it (this is the mutation)
systemctl --user start holon-telegram-dashboard.service

# 3. prove a consumer exists: a poller answers 409, an idle bot does not
python3 - <<'PY'
import json, os, pathlib, urllib.request, urllib.error
tok = json.loads((pathlib.Path.home()/".config/holon/telegram.json").read_text())["bot_token"]
req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/getUpdates",
        data=json.dumps({"offset": 2_000_000_000, "timeout": 0, "limit": 1}).encode(),
        headers={"Content-Type": "application/json"})
try:
    print("no poller:", urllib.request.urlopen(req, timeout=10).read()[:120])
except urllib.error.HTTPError as e:
    print("poller alive (409):", e.code, e.read()[:160])
PY
```

**Done when:** the probe prints **`poller alive (409)`**, `$HOLON_HOME/telegram-offset` advances
within a minute of a message sent to the bot, and the unit's journal shows no
`getUpdates failed` after the restart. If the journal *does* keep showing read timeouts, that is
**T-3** in the plan (the socket timeout equals the poll timeout) and not a reason to stop here.

### O-T2 · Confirm which bot receives the digest

**Evidence (read-only):** the adapter resolves `TELEGRAM_BOT_TOKEN` from the environment **first**
(`holon_telegram.py:949-953`), and the only live clock organ is the gateway's, whose environment
carries the *other* bot's token (`~/.operant/.env`). So the digest currently leaves on the
agenticos bot while `doctor`'s `telegram.token` verifies the conversational one.

**Command (read-only):**
```sh
# which bot does each location name?
python3 - <<'PY'
import json, pathlib, re, urllib.request
for label, tok in (
    ("instance config", json.loads((pathlib.Path.home()/".config/holon/telegram.json").read_text())["bot_token"]),
    ("gateway env", re.search(r"^TELEGRAM_BOT_TOKEN=(.*)$",
        (pathlib.Path.home()/".operant/.env").read_text(), re.M).group(1).strip()),
):
    d = json.loads(urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/getMe", timeout=10).read())
    print(f"{label:16} -> @{d['result']['username']} ({d['result']['first_name']})")
PY
```

**Done when:** the operator names the bot they actually see the digest in, and it matches the
`expected_username` that **T-2** writes once **D-T1** is ruled. Until then this row is a
measurement, not a fix — the fix is the ruling.

**Not in this addendum:** the bot split itself (D-T1) and phone-originated writes (D-T2) — both
are Chair decisions, recorded in the plan, and neither is a command.

## ADDENDUM 2 — 2026-11-23 (later the same day): O-T1's probe is now one command

The O-T1 addendum above tells the operator to prove a consumer exists with an inline Python
`getUpdates` snippet. That snippet was correct when it was written and is now **superseded**: the
adapter owns the probe (plan row **T-4**), so the same answer is one command and it reads the token
the adapter will actually use rather than re-deriving it from `~/.config/holon/telegram.json`.

```sh
# the whole of O-T1 step 3, and O-T2's bot question, in one call
python3 <checkout>/adapters/telegram/holon_telegram.py probe
```

It prints four lines — `token` (and the file it came from), `bot` (who Telegram says the token
answers as), `poller`, and `heartbeat` — and exits 0 whenever it produced a report, because a probe
that failed is a report and not a crash.

**Done when** it prints `poller: held`. The three states and what each means:

| `poller:` | what it means | what to do |
|---|---|---|
| `held` | a process holds this token's one allowed long-poll | O-T1 is done; send a message and watch the offset move |
| `free` | **nothing** is polling — Telegram accepts taps and nobody reads them | `systemctl --user start holon-telegram-dashboard.service`, then probe again |
| `unknown` | the wire could not answer | read the `error:` lines; this is a network or credential problem, not a poller problem |

`heartbeat:` is the age of the serve's last pulse. A `held` poller whose heartbeat is minutes old is
**wedged**, and that is the state `doctor` now reports as `telegram.poller` on an otherwise
`active` unit — the state the 43-hour outage was in, and the one `systemctl is-active` cannot see.
