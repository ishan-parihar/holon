# VERIFICATION — the reviewer's findings, checked against the current bytes

Round: `context-pack-2026-11-23-telegram-surface`. Pack built at `849efee` (43 dirty paths);
verified at `3dac5dc` (35 dirty paths), 2026-11-23 04:45 IST. **Every finding below was
re-derived from the working tree as it is now**, not from the pack's copy — the pack is what the
reviewer saw, the tree is what we would build on.

Verdict bins (never merged): **VERIFIED** — I opened the artefact and it says what they say.
**REFUTED** — the artefact contradicts it. **LAW CITATION REFUTED** — the consequence holds, the
rule cited does not. **MY OWN, PROMPTED BY THEIRS** — a defect in my pack, not in the system.

## 0. Does the reply audit my pack, or a different system?

The check that matters: a wrong-subject verdict reads as a rejection of a sound architecture, and
every finding in it comes back "not in evidence" — indistinguishable from a real gap.

| term | pack hits | reply hits |
|---|---|---|
| `holon_telegram.py` | 28 | 28 |
| `render.py` | 24 | 33 |
| `_telegram_surface` | 12 | 16 |
| `chair-check` | 9 | 9 |
| `@ip_holonc` | 5 | 11 |
| `@ip_holon_bot` | 6 | 8 |
| `getUpdates` | 15 | 8 |
| `notify:chair` | 2 | 2 |

Peer-model terms (`openai`, `anthropic`, `claude`, `gpt`, `gemini`): **0**. The reply cites my
section names (`A-DELTA` D2/D5/D7, `B-STATE` B4/B6, `E-EVIDENCE` E1–E6) and my file paths. It is
about this system.

## 1. The findings

| # | their finding | verdict | what I did to check it |
|---|---|---|---|
| 1 | gateway env hijacks `deliver` onto the other bot | **VERIFIED** | `holon_telegram.py:949-953` — `TELEGRAM_BOT_TOKEN` in the environment is assigned last and wins; `_config`'s own docstring states the order. The ticking process holds the agenticos token, so that is the bot on the wire. |
| 2 | `doctor::_telegram_surface` diverges from the adapter and short-circuits | **VERIFIED — the highest-value finding of the round, and it was not in my pack** | `doctor.py:513-517` builds `homes`; `:534-537` appends `~/.config/holon` **only when `extra.resolve() == here.resolve()`**. With `$HOLON_HOME` = `~/holon` and `$HOLON_HOME/telegram.json` absent (E-MEASURED:8), `token` stays `""`, so `:547-551` raises `telegram.token` and **returns**. `getMe`, `telegram.buttons`, `telegram.serve` and `telegram.contract` never execute. |
| 3 | long-poll timeout equals the socket timeout | **VERIFIED** | `:490` asks for `"timeout": 25`; `:181-184` overwrites it with `self.timeout`; `:159-165` passes the same `self.timeout` (30) to `urlopen`. The client gives up at the moment the server would answer. It matches the journal exactly: 15 lines, 31 s apart, all `getUpdates failed: The read operation timed out`. |
| 4 | liveness is presence-only; stale `render.py` invisible | **VERIFIED** | `doctor.py:571-592` compares `/proc/<pid>/stat` against `adapter.stat().st_mtime` only; `render.py` is loaded at import (`holon_telegram.py:84-93`) and is never compared. `telegram.buttons` reads `systemctl is-active` and nothing else. |
| 5 | `Last heartbeat · never`, and `_iso_or_text` always "just now" | **VERIFIED** | `render.py:201-219`: `epoch = stamp.timestamp()` then `relative_time(stamp.isoformat(), now=epoch)` — the delta is the timestamp's own age difference from itself, so 0. And `_screen("home")` (`holon_telegram.py:803-805`) passes no `heartbeat=`, so `kw.get("heartbeat")` is `None` → `render.py:494` prints "never". |
| 6 | a dead kernel still renders "Nothing needs you." | **VERIFIED** | `absence("kernel_down")` is defined at `render.py:433` and has **zero callers** in the adapter (grep: one hit, the definition). `Holon.json` (`:230-234`) returns `{}` on any failure, and `{}` is falsy → every `{} or []` becomes "nothing owed". |
| 7 | four screen fetches pass a duplicate `--json` | **REFUTED** | `digest` declares only `--all` (`cli.py:757-761`), but `GLOBAL_ARGS` are applied to every subparser (`cli.py:4633`). Tested: `python3 -m holon --home /tmp/fakehome digest --all --json` → `[]`, exit 0. The trailing flag parses; it changes nothing. |
| 8 | the first tap deletes the keyboard it asks you to press again | **VERIFIED — and the most damaging finding in the pack** | `:659-660` calls `editMessageText` with `text=confirm_text` and **no `reply_markup`**. Telegram removes an inline keyboard when `reply_markup` is omitted on an edit. The text says "Press the same button again" about a button that no longer exists. Every mutating path (approve, reject, answer) is affected. |
| 9 | `pending` has no nonce, no expiry, no provenance | **VERIFIED** | `:649-651` writes `{"mode","data","verb","id","message_id"}` — no `ts`, no nonce; it persists across restarts via the `-pending` file (`:415-434`). `_act` calls `plan approve`/`reject` with no `--note`. |
| 10 | pagination and department taps are dropped; People strips IDs; four of five `msg` verbs unreachable | **VERIFIED** | `_paging_row` emits `nav:<screen>:page:<n>` (`render.py:181-188`) and people emits `nav:people:dept:<slug>` (`render.py:669`), but the nav branch calls `self._screen(action, chat_key=chat)` (`:590-595`) — `page` and `rid` are both discarded. `_screen("people")` (`:739-756`) builds rows from `name`/`title`/`status` only. |
| 11 | my `A-DELTA` D5 table falsely marks A2 and A4 fixed | **VERIFIED AGAINST MY OWN PACK — I was wrong** | 23 `api.send` sites; `parse_mode` appears at exactly two (`:479`, `:576`). `_act` (`:683-690`), `_second_tap` (`:677`) and `/msg` (`:565`) send `Holon.run` stdout directly. A2's own text named "👁 on a row" and "approve on a stale id" — both still broken. |
| 12 | `_fit` miscounts buttons; `render.chunk` dead; `callback_data` unbounded | **VERIFIED** | `:369` `row_buttons = len(row_keys)` counts button *rows* (a 3-button approval row counts as 1); `:374` budgets on that; `:358` appends `nav` (6 buttons) without budgeting it; `render.chunk` (`render.py:346`) has zero callers in the adapter; no `callback_data` is clipped or hashed anywhere. |
| 13 | `doctor.py::_telegram_surface` violates Law 2 | **CONSEQUENCE VERIFIED, LAW CITATION REFUTED** | Law 2 is "no *harness* named under `holon/`" — harnesses are coding agents (`claude-code`, `codex`, `jcode`), which is why they live in `adapters/<harness>/`. The same file already carries `_notion_mirror` (`doctor.py:616`), a platform check, as precedent. Telegram is a channel, not a harness. The real defect underneath is duplicated token resolution (their #2) and a Telegram-specific probe inside the kernel — a design smell with an existing remedy (`[checks.class]`, which the waivers themselves name), not a law breach. |
| 14 | tracked unit leaks the operator's home path; `SCRUB_PATHS` omits `adapters/` | **VERIFIED** | I filed this as D7 in the pack; `holon-telegram.service:16` carries `Environment=HOME=/home/<operator>` and `lint.py:2251` names archive/docs/tests/tools/_kernel only. |
| 15 | the surface fulfils 0 of the operator's four verbs live | **VERIFIED** | Both pollers dead (E-MEASURED), and the restart-only path still fails on #8, #10 and #5. |
| 16 | `deliver` is the only path measured alive | **VERIFIED** | 2,116 `notify:chair` events, newest 2026-11-22T22:21:42Z (E-EVIDENCE E3). |

**Tally: 13 verified, 1 refuted (#7), 1 law citation refuted (#13), and two defects in my own
pack (#11 and the omissions below).**

## 2. Where my pack was wrong, and what replaces it

The protocol's second bin exists because a reviewer's finding is often about the reviewer's own
artefact. These are mine.

1. **`A-DELTA` D5's A2 row is wrong.** I wrote "fixed" from `_command` alone, but A2 named five
   paths and I checked one. Replacement text: *A2 — **partially fixed**: `/status`, `/board`,
   `/approvals` route through the renderer (`:549-557`); `act:show`, `act:approve`,
   `act:reject`, `_second_tap` and `/msg` still send `Holon.run` stdout, and only 2 of the
   adapter's message-send sites set `parse_mode`.*
2. **D5 omitted A1 entirely.** A1 ("a dead kernel renders as 'Nothing needs you.'") was in the
   2026-11-20 record and is still open. My table listed only the rows I had checked, which makes
   an omission read as a clean bill. **Replacement: add an A1 row marked still open**, with
   `absence("kernel_down")` having zero callers as the evidence.
3. **`B-STATE` B3 described intent, not wire behaviour.** "An Approve button → first tap asks,
   second tap runs" is what `:649-670` *means to do*; #8 shows the first tap destroys the
   button. A state section must say what the surface does on the wire, not what the code intends.
4. **A4's row is imprecise in the same way**: `parse_mode` is set on both *send* paths in
   `deliver` and `_command`, which is what A4 complained about — but the *other* send sites
   (`_act`, `_second_tap`) have none, so "fixed" overstates it. Fold into (1).

## 3. The rulings — a Chair-facing read

The reviewer answered all seven within the pack's constraints. My assessment, with the one place
I would push back.

| ruling | their recommendation | assessment |
|---|---|---|
| **R1** two bots, strict split | `@ip_holonc_bot` owns all of Stack A; `@ip_holon_bot` stays Stack B | **Adopt.** It is forced by one-consumer-per-token plus law 10, and it matches what already exists. Renaming the display title in BotFather is the cheapest part and directly answers "two surfaces, never whole". |
| **R2** config authoritative, env ignored | resolution: `--token-file` → `$HOLON_HOME/telegram.json` → `~/.config/holon/telegram.json` → fail closed; `expected_username` verified via `getMe`; hash cached | **Adopt, with one guard.** `expected_username` is a *verification string*, not a third authority: it must never become a place someone *edits* to change the bot. Put it in the instance config beside the token, assert it in a test, and fail closed on mismatch (they say this). The hash cache is the right shape — it makes "which bot spoke" a fact on disk rather than a claim in a log. |
| **R3** four checks + a heartbeat file | `telegram.identity`, `telegram.poller` (≤120 s stale), `telegram.code_fresh` (both files' mtime), `telegram.contract`, all through `[checks.class]`; stale-poller banner on the digest | **Adopt, and it is the highest-value item after #2.** The `[checks.class]` mechanism already exists — the two waived `telegram.serve` rows exist *because* no entry did. Their "silences explicitly accepted" list is the honest part: no delivery receipt exists on either side, and a dead host cannot run its own doctor. |
| **R4** the phone may originate | `msg send` / `msg request` behind preview + confirm | **Adopt.** The kernel already allows it (actor class `employee`, Chair via `--as`), so this adds no new authority — it exposes existing authority. |
| **R5** strict verbs + draft card | armed input / armed compose / unarmed → 10-min draft + routing card | **Adopt.** It is the only option that needs no model, no key and no new failure mode, and it stops stray text from landing in a 489-deep backlog. |
| **R6** tap-first, ids in callbacks | People → Dept → Person, hashed slugs, `/to` shorthand | **Adopt.** 8 hex chars over ~30 people is not a collision risk. Keeping ULIDs off button labels preserves the existing `render.py` guard. |
| **R7** honest backlog, no bulk draining | truthful counts, Chair-first approvals, no bulk-ack on a phone | **Adopt.** The "flat-listing is unusable, hiding is a lie, bulk mutation belongs in the CLI" argument is the right one. |

No ruling needs to go back to the reviewer. Two need a Chair decision before Step 1 can land,
because they are outward-facing: **R1's bot split** (it means Stack A stops sending on
`@ip_holon_bot`, so the digest moves to the other chat — a visible change on the phone) and
**R4's originating writes** (the first time a phone tap writes into an employee's inbox).

## 4. What changes in the build order

Their Step 1 is right but starts one step too late. **#2 is a prerequisite, not a task inside
Step 1**: while `doctor.py:547` returns early, *no* Telegram check runs — so the liveness
contract they design in Step 2 could be built and still never execute on this instance. And #2 is
a three-line fix with a test, independent of the token refactor.

**Step 0 (new, before their Step 1):** make `_telegram_surface` resolve the token the way the
adapter does — or, better, call the adapter's own resolver — so the function stops returning
before it has checked anything. Guard: a test that builds a home with no `telegram.json` but a
populated `~/.config/holon/telegram.json`, and asserts the check reaches `telegram.buttons`.
This is also the cheapest possible answer to #13: one resolver, two callers, instead of two
resolvers that disagree.

Then their Steps 1–6 stand, with one amendment: their Step 3 must fix #8 **first inside the
step**, because a confirm button that deletes itself makes every other interaction fix
untestable on a real phone.

## 5. Still not in evidence

| item | why it matters | what would settle it |
|---|---|---|
| **when** each poller died | the journal has a **27-minute hole** in a 31-second stream (09:16:07 → 09:43:10, same PID), so the last logged line is not the death time | nothing on this host; the offset file's 08:56 mtime is the only hard fact |
| why they have not restarted | `Restart=always` is set, `Linger=yes`, user state `active`, and there is no restart in the journal — so this was a **stop, not a crash**; a crash would still be restarting today | `journalctl --user -u holon-telegram-dashboard -b --no-pager` from a shell on the host (this round ran in a sandbox with no user bus) |
| whether the phone received the last digest | no receipt exists on either side | the operator looking at the chat |
| the gateway's own poll loop | other stack (law 10) | out of scope for this round |
| A5 partial delivery, A6 flock | unexercised today (one Chair channel, 2-item digests) and kernel-side | a kernel-side round |

## 6. What lands from this round

1. **Correct the pack's own record** — items in §2 (D5 A2 row, A1 row, B3 wording). A pack is a
   record of what the reviewer saw, so the corrections go in a `CORRECTION.md` beside it, not into
   `PACK-AS-SENT.md`.
2. **File the verified defects as kernel work**, in the order they block each other:
   `doctor` early-return (#2) → confirm-keyboard (#8) → token precedence (#1) → poll timeout (#3)
   → liveness contract (#4) → pagination and IDs (#10) → `_iso_or_text` (#5) → `kernel_down`
   (#6) → `_fit` and the 64-byte cap (#12) → originating verbs (R4) → the D7 scrub gap (#14).
3. **Two Chair decisions** before any of it ships: the bot split (R1) and originating writes (R4).
4. **No code was changed by this verification.** Every claim above is read-only evidence against
   `3dac5dc`.