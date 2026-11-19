---
status: proposed
date: 2026-11-20
description: "Merged findings from two independent audits of the Telegram two-surface integration (red-team of the execution plan + ponytail-audit of the surface architecture), deduplicated and ranked, with the smallest fix per finding. Feeds the plan stage of tsk_01M7TYR."
tags: [telegram, audit, two-surface, red-team, ponytail]
---

# The Telegram two-surface audits, merged (2026-11-20)

Two read-only audits ran in parallel: a **red-team of the execution plan** (try to break the
design before it ships) and a **ponytail-audit of the surface architecture** (bugs, safety,
load, lean). Both verified against the live tree and live read-only probes. This record merges
them: overlaps collapsed, contradictions noted, one smallest fix per finding. Chat ids, tokens
and host paths are excluded (AGENTS.md).

**Assumed load:** one operator (the Chair) on both bots, one long-running `serve`, one
short-lived `deliver` per notify event, heartbeat every 2 minutes, ~10 departments.

**Verdict of both audits:** the transport, the auth and the tap paths are sound and well
tested. What is broken is the **rendering seam** — half the Chair's actions answer in raw
kernel JSON, a kernel outage says "Nothing needs you.", and two clocks drive one heartbeat.

## Must fix (before the two-surface work ships)

| # | finding | trigger (concrete) | smallest fix |
|---|---|---|---|
| A1 | **A dead kernel renders as "Nothing needs you." on every screen** — `Holon.json` swallows failures and returns `{}`, `{} or []` is `[]`; `render.py`'s `absence("kernel_down")` exists and nothing calls it | kernel down / work.db locked → health, inbox, incidents, home all read as a quiet day | distinguish failure before the `or []` in `_screen`; return `absence("kernel_down")`. Three lines, `absence()` has the words |
| A2 | **Four send paths ship raw kernel JSON** — `Holon.run` forces `--json` (holon_telegram.py:188); `_command`/`_act` send stdout unmangled. Live measured: /status 5875 B → cut 3900 mid-JSON; /board 22782 B; /approvals `[]`; stale approve = raw `{"error":…}` | Chair types /status, /board, /approvals, 👁 on a row, or taps approve on a stale id | route `_command`/`_act` through the renderer the tap paths use; one `_send(chat, text, keys)` helper replaces six hand-rolled payloads |
| A3 | **`_nav_row()` builds a flat keyboard Telegram must reject** (`inline_keyboard` must be array-of-arrays); reachable from /board and the unknown-screen refusal; `_fit` would crash on it (`'str' has no 'get'`) | /board's keyboard, any unknown screen → 400, message dropped, tap does nothing | delete `_nav_row`, use `_render._nav_rows()`. Four lines gone |
| A4 | **`parse_mode` set on exactly one send** — `_escape_markdown` output ships as plain text, so the Chair reads `Nothing needs you\.` and /help arrives as raw pipes | every slash-command reply | the same `_send` helper: escape + `parse_mode="Markdown"` + `_fit`, as deliver already does |
| A5 | **Partial delivery re-sends the whole digest forever** — deliver counts failed sends; one dead channel → exit 1 → cursor holds → the digest repeats to every healthy chat every 2 minutes. 1,480 `notify: failed` rows all-time | any stale/blocked channel; a 221-row digest is ~13 messages, one blip duplicates 1-6 | per-chat sent-marker + report "partial" distinctly so the kernel advances the cursor for successes; cheap half: treat permanent 4xx (chat not found, blocked) as non-retryable |
| A6 | **The heartbeat flock holds through Telegram** — `notify()` runs inside `.tick.lock` with a 60 s timeout; the adapter allows 120 s (inverted) and 30 s per send × N channels | a slow Telegram delays dispatch/retros/backup; next tick skipped as `busy` | move `notify()` outside the flock (needs no tick state); per-send ~10 s; fix the 120 > 60 inversion |
| A7 | **Two processes both fire `holon tick`** — the gateway's clock organ (`clock = true`) and the kernel's own timer; measured 64 s apart, timer 9× in 20 min. Schedules/notify cursors are safe (write_txn), but every notify attempt doubles | always, today | one line of instance config: `[holon] clock = false`; keep the packaged timer. No code |
| A8 | **The Chair intercept removal takes the trigger fan-out with it** — the `if holon.enabled` block contains triggers AND the Chair path returns before `match_and_fire`, so Chair messages already fire zero triggers; a careless delete kills non-Chair triggers too. Removal is invisible to CI (one non-test caller each; chair.rs tests stay green) | the B-side work itself | delete exactly the `is_chair` match arms, keep the fan-out, dedent; add a gateway test that a non-Chair message still fires triggers + an acceptance test at the seam |
| A9 | **Approvals routed to employees never reach A** — `plan queue` defaults to `--approver chair`; live: 0 there, 2 under `--approver all`. A's approvals screen reads Chair-routed digest rows, so it shows "Nothing needs you" while approvals are owed | any grade routed to a department head (org.py routes to the first employee with authority ≥ grade) | A's screen asks `--approver all` and labels the owner; do NOT change the kernel default |
| A10 | **The Notion mirror has crash-looped 7,000+ times for eight days and never opened an incident** — `_notion_mirror`'s "failing on every pass" is a `warning`; the heal loop opens incidents only on `error` | always, today; the only trace is item #41 of 93 on the health screen | one word: make "failing on every pass" `add("error", …)`; keep "has not run since" a warning |

## Should fix (same change or named as accepted debt)

| # | finding | smallest fix |
|---|---|---|
| B1 | **callback_data > 64 B on real paths** — long unbroken `failure_class` → 105 B; 74-char dept slug → 81 B; Telegram silently drops the button | clip `failure_class` to ~32 chars, hash/clip the slug; renderer test asserting every callback ≤ 64 B |
| B2 | **Every interactive screen truncates at 3900 instead of paginating** — `_fit` is wired only into deliver; /board's 22 KB becomes mid-JSON with no "next" | route `_command`/`_callback` through `_fit` (lands with A2) |
| B3 | **Stale tap confirms on callback_data alone** — no nonce, no age; pending persists across restarts. Kernel-bounded (fails closed with a raw error) but the user sees a kernel error | nonce + timestamp + max age (~10 min) in the pending record |
| B4 | **Session identity ≠ kernel identity on B** — group session keys carry no user_id; Chair authority is per-user. Latent (one admin = one Chair today), armed by a second identity | re-assert `is_chair` at the model turn, or B's Chair mode DM-only |
| B5 | **`is_chair` shells the kernel per message with no timeout** — a slow kernel stalls every inbound message; fails closed for authority, open for delivery | 2-3 s timeout + ~30 s cache (org config is stable) |
| B6 | **Two chunkers; the live one (`_fit`) is the weaker copy** — dead `render.chunk` has the two guards `_fit` lacks (over-long line split, nav counted in budget); `_fit` delivers 12/12 buttons where chunk delivers 6/12 | delete `render.chunk` + its tests (-62 lines), port its two guards into `_fit`; do NOT switch deliver to render.chunk |
| B7 | **The slash-command path has no test** — every test stubs the kernel, so the `--json` shape is never seen; that is why A1-A4 are invisible to the suite | one test: every command renders, under MAX_MESSAGE_CHARS, not starting with `{`/`[`, parse_mode when Markdown |
| B8 | **Doctor checks the surface is alive, never that a reply is readable** — live doctor: 22 errors, 71 warnings, zero telegram findings, while /status ships JSON | extend `_telegram_surface` to run `tests.test_telegram_surface` where it runs `test_tg_render` |
| B9 | **Nobody can prove from the audit trail WHO approved** — `decided_by='chair'`, `decision_note=NULL`; the chat id is verified then discarded | one line in `_act`: `--note f"telegram:{chat_id}"` |
| B10 | **On B, one message approves — no second tap** (`chair.rs` matches a leading verb and dispatches). A's whole mutating design is two-tap; the same authority on B is one-tap | B's to fix: echo the ref + subject, dispatch only on an exact-ref follow-up |
| B11 | **On B, every other Chair message is a classifier JSON blob** — `classify` stdout returned verbatim; no session | route through `human_row()` or one sentence naming the classification |
| B12 | **`telegram_dm_topics_enabled` is declared, threaded through three layers, discarded** (`_dm_topics_enabled` unused) — the flag lies | delete the field + threadings + parameter (YAGNI); wiring is much larger |
| B13 | **`operant org holon notify` is a live second sender with no Chair gate** — any process that can run operant can post into the Chair's trusted DM; the `chair-notify` bylaws unit still points at it with a `command -v operant` probe that tests a binary exists | delete the `chair-notify` service block (the live seam is `[notify].command`), or restate it pointing at the dashboard adapter with a real probe; add the one-line `is_chair` gate if the code path stays |
| B14 | **`[notify].dropped_marker` can no longer match anything** — the marker is the old operant string; the live adapter prints a different one and exits 1 anyway | delete the key from instance config; keep the kernel's generic support |

## Nice to have

| # | finding | smallest fix |
|---|---|---|
| C1 | Armed tap never expires; a day-old 💬 Answer eats the next unrelated message. The file-mode comment is wrong (0644, not 0600 — the content is a chat id, not a secret) | store `ts`, ignore entries older than ~10 min, fix the comment |
| C2 | `/msg <id>` with no text answers "I don't know that one" and /help doesn't list the arity | one `elif` arm: "usage: /msg <id> <text>" |
| C3 | Six ad-hoc `[:3900]` cuts bypass the renderer's budget (3500) — the number is written six times | the same `_send` helper (lands with A2); zero literals |

## Lean

**-76 lines, -0 dependencies:** 62 in `render.py`'s dead `chunk` (+ ~58 test lines), 4 in
`_nav_row`, 10 in the six truncations, plus the `dropped_marker` line and ~8 lines of operant
config plumbing if the peer takes B12.

## Verified clean (do not re-audit)

Markdown escape on the one parse-mode path (deliver escapes first); A survives B being stopped;
no double-firing under the flock; token revocation covered by doctor (live: zero telegram
findings); no write conflict between the B-side edit targets and the peer's dirty operant files;
`render.py`'s budgets read by `_fit` from the renderer's own constants (no drift); schedules and
notify cursors safe under the double tick (one `write_txn`); all four tap send paths have tests;
`chair-check` live and correct; `pending` bounded by chat count.

## Open questions the audits could not close

1. Whether B's clock organ actually ticks (its log line never appears in the journal) — verify
   before relying on either answer.
2. Whether the bot titles get fixed in BotFather (Chair action, one minute, most of the "they're
   the same" perception).
3. The Notion 404's root cause (which data source is gone) — read the traceback only.
4. Operant was read-only throughout (peer's dirty WIP branch): no build, no tests, no restart.
---

## Addendum — live-architecture audits (2026-11-20, second round)

Two fresh read-only audits targeted the **live bots** (not the plan) with the operator's
actual messages as primary evidence. Both verified against the running code.

### The operator's two messages, root-caused (both audits agree)

1. **The `\-` `\(` soup (dashboard):** `deliver()` escapes the MarkdownV2 set
   (`holon_telegram.py:264`) and sends legacy `parse_mode: "Markdown"` (`:446`), which
   consumes only `` ` `` and `*` — every other backslash prints literally. Verified by both
   audits with a recording fake transport. NOT double-escaping, NOT missing parse_mode.
2. **The digest on the conversational bot:** TWO tickers race on one cursor. The gateway's
   clock organ (`clock = true`) fires `holon tick` inheriting `TELEGRAM_BOT_TOKEN` from
   `~/.operant/.env` (verified present); `deliver()` resolves env-first
   (`holon_telegram.py:796-840`), so the gateway-clock tick sends via @ip_holon_bot and
   the systemd tick (clean env) via @ip_holonc_bot. Proof: `notify_ts` exactly matches the
   gateway's `.clock/last_tick`. Nondeterministic surface. Dead buttons on B ride along
   (its router handles only `approval:`/`choice:`/`skill:`).
3. **The dispatch.crashed incident:** REAL — the ledger shows my shape dispatch to Juno
   (TransitionError: no shape role) recorded as a *crashed dispatch*; the doctor is correct
   that the schedule counter never saw it (direct claim, not schedule-fired). The kernel
   question: a role-mismatch refusal is recorded as a crash instead of a clean refusal.

### Where the audits disagree — the escaping fix

- **Red-team:** one line — `"Markdown"` → `"MarkdownV2"` (the escaper already emits the V2 set).
- **Ponytail:** delete the escaper and the parse_mode entirely (-19 lines, plain text).
  Their argument: legacy Markdown V1 has no intra-word `_` rule, the escaper and Telegram's
  parser are two implementations that must agree forever, and the file's own docstring
  records this already fired in production. A single new metacharacter or one kernel
  backslash defeats the escape and the digest retries forever.
- **Recommendation:** MarkdownV2 is the one-line fix that keeps the digest's bold headings;
  plain text is the delete-the-class fix that loses them. Either closes the operator's
  complaint. The plan stage should pick one and record why.

### New findings from the ponytail audit (not in round one)

| # | finding | fix |
|---|---|---|
| P1 | **The same item renders twice** — deliver prepends unfiltered prose to the filtered render (`body = f"{message}\n\n{text}"`, `:442`); the operator reads the item in two formats, the escaped one and the clean one | `body = text if rows else message` — one line |
| P2 | **B's `no_markdown()` is a lie on Telegram** — `telegram.rs` never reads `parse_markdown` (zero matches; every other gateway honours it); B unconditionally sends HTML, so a kernel digest with `<`/`>`/`&` arrives HTML-escaped | honour the flag in `send_telegram_inner` (~4 lines) or delete the flag |
| P3 | **Parse-rejection indistinguishable from network error** — `deliver` counts both as failed; the kernel retries a permanently-unparseable digest every 2 minutes forever | plain text (or #1) removes the 400 class; else classify on "can't parse entities" |
| P4 | **No test asserts the wire format** — the escaper tests assert the escaping HAPPENS, so they pass on the operator's bug and would fail under the fix | one fake-transport test: parse_mode absent, no `\` in text |
| P5 | **Two button builders, two vocabularies, zero shared code** (A `nav:`/`act:` vs B `approval:`/`choice:`/`skill:`) — by design across repos (law 10); the "similar infrastructure" is a coincidence of both using reply_markup | none — record it so nobody hunts for a shared module |
| P6 | **`_fit`'s row-to-bullet map is a heuristic** — one button row per item vs one per group on the incidents screen means leftover buttons attach to the last bullet; the code's own comment records 6 lines carrying 12 buttons | renderer returns `(line_no, buttons)` — real change |

### Verdict of the second round

The transport/auth/tap paths remain sound; the **rendering seam** is the defect, now with
live evidence: one parse_mode/escaper mismatch, one dual-ticker token leak, one
double-render. The two one-line fixes (MarkdownV2 or plain text; `clock = false`) plus
P1's one-liner close the operator's complaint. All of it feeds the plan stage of
`tsk_01M7TYR`; none of it was applied mid-plan (one-writer rule).
