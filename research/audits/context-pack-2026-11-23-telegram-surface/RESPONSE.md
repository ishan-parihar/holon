# Telegram Interaction Layer Audit & Rebuild Design (`holon-aos`)

---

## VERDICT

Today's Telegram layer is an outbound-only alert pipe leaking onto the wrong stack's bot (`@ip_holon_bot`), paired with a dead inbound adapter (`@ip_holonc_bot`) whose code still ships broken two-tap confirmations, dead pagination, raw kernel JSON on action paths, and zero staff-addressing verbs. Because Telegram permits only one `getUpdates` consumer per token and Law 10 forbids coupling Stack A (`holon-aos`) to Stack B (`operant`), the surface structurally cannot run one shared bot across both stacks, cannot verify phone receipt beyond HTTP 200, and cannot safely substitute for CLI batch-draining of 1,367 proposals `[LIVE]`. The first build step must be **locking token identity to Stack A's config file (ignoring inherited `TELEGRAM_BOT_TOKEN`) and decoupling Stack A's clock from Stack B**, before touching any screen or adding any interactive feature.

---

## FINDINGS

1. **[L1 — confirmed] Gateway environment hijacks outbound `deliver` onto Stack B's bot, delivering structurally dead buttons.**
   - **Anchor:** `# SECTION E-EVIDENCE` (E3 `[LIVE]`/`[CODE]`); `# FILE: adapters/telegram/holon_telegram.py (lines 904,954)`; `# SECTION A-DELTA` (D2, D5).
   - **Artefact:** `holon_telegram.py::_config` gives `os.environ["TELEGRAM_BOT_TOKEN"]` highest precedence (`:949-951`). Because `operant-gateway` runs the only live clock organ (`E3`) and holds `@ip_holon_bot`'s token in `~/.operant/.env`, `deliver` POSTs Stack A's `nav:`/`act:`/`open:` buttons to `@ip_holon_bot` — whose Stack B router only handles `approval:`/`choice:`/`skill:` (`A-DELTA` D5) — instead of `@ip_holonc_bot` (`~/.config/holon/telegram.json`).
   - **Consequence:** Every digest lands in the wrong chat with buttons that can never work even when both pollers are running.

2. **[L1, L2 — confirmed] `doctor.py::_telegram_surface` diverges from `holon_telegram.py::_config` and short-circuits every surface health check on the live instance.**
   - **Anchor:** `# FILE: holon/integrity/doctor.py (lines 487,528)`; `# FILE: research/audits/context-pack-2026-11-23-telegram-surface/E-MEASURED.txt (lines 2,8)`; `# FILE: adapters/telegram/holon_telegram.py (lines 932,947)`.
   - **Artefact:** `doctor.py:511-513` appends `Path.home() / ".config" / "holon"` only when `extra.resolve() == here.resolve()`, which is always `False` when `here` is `~/holon`. Because `$HOLON_HOME/telegram.json` is absent (`E-MEASURED.txt:8`, `[LIVE]`) and the live token sits in `~/.config/holon/telegram.json`, `doctor.py` finds `token == ""`, logs `telegram.token`, and executes `return` at line 527 — skipping `getMe`, `telegram.buttons`, `telegram.serve`, and `telegram.contract` entirely.
   - **Consequence:** Every heartbeat doctor pass reports a false missing-token error and stays completely blind to dead buttons, stale code, and broken renderer contracts.

3. **[L2 — confirmed] `Telegram.call` sets the long-poll server timeout equal to the HTTP socket timeout, causing a timeout error on every quiet poll cycle.**
   - **Anchor:** `# FILE: adapters/telegram/holon_telegram.py (lines 140,168,490)`; `# SECTION E-EVIDENCE` (E2 `[LOG]`).
   - **Artefact:** `Bot.poll_once` (`:490`) asks for `"timeout": 25`, but `Telegram.call` (`:166`) overwrites it with `self.timeout` (`30`), while `Telegram._post` (`:145`) passes the exact same `timeout=self.timeout` (`30`) to `urlopen`. This reproduces the 15 consecutive `holon-telegram: getUpdates failed: The read operation timed out` lines recorded in the dashboard unit's journal (`E2`).
   - **Consequence:** Every quiet 30-second interval throws a socket timeout, flooding logs and making real network failures indistinguishable from idle polls.

4. **[L2 — confirmed] Liveness monitoring is presence-only and misses both dead pollers (~43 h) and stale `render.py` code, while `telegram.serve` incidents are waived.**
   - **Anchor:** `# SECTION E-EVIDENCE` (E1 `[LIVE]`, E2 `[LOG]`, E5 `[CODE]`/`[LIVE]`); `# FILE: holon/integrity/doctor.py (lines 541,588)`.
   - **Artefact:** Both bots had no `getUpdates` consumer and `$HOLON_HOME/telegram-offset` was 43.0 h old (`E-MEASURED.txt:1-14`, `[LIVE]`) while 2,116 `notify:chair` events kept recording `sent` (newest `2026-11-22T22:21:42Z`, `E3`). Meanwhile `telegram.buttons` checks only `systemctl --user is-active`, `telegram.serve` checks only `holon_telegram.py` mtime (ignoring `render.py` loaded at import on `:94`), and two `telegram.serve` incidents were waived because no `[checks.class]` entry exists (`E5`).
   - **Consequence:** The Chair continues receiving digests with dead buttons indefinitely while the self-healing loop waives its own alerts.

5. **[L2 — confirmed] `Home` always renders `Last heartbeat · never`, and `render.py::_iso_or_text` always computes `"just now"` for any valid timestamp.**
   - **Anchor:** `# FILE: adapters/telegram/render.py (lines 182,198,465)`; `# FILE: adapters/telegram/holon_telegram.py (lines 773,781)`.
   - **Artefact:** `_screen("home")` never passes `heartbeat=...` to `_render.screen("home", ...)`, so `Last heartbeat` renders `"never"`. Even if passed, `_iso_or_text` (`render.py:198`) calls `relative_time(stamp.isoformat(), now=epoch)` where `epoch` is the timestamp's *own* epoch, forcing `delta = 0.0` → `"just now"` for every timestamp regardless of age.
   - **Consequence:** The Home screen either hides heartbeat health (`never`) or falsely reports a dead heartbeat as `"just now"`.

6. **[L2 — confirmed] A dead kernel still renders as `"Nothing needs you."` or `0 open` across every screen (2026-11-20 A1 remains open).**
   - **Anchor:** `# FILE: adapters/telegram/holon_telegram.py (lines 199,203,710,795)`; `# FILE: adapters/telegram/render.py (lines 424,429)`; `# FILE: docs/design/2026-11-20-telegram-two-surface-audits.md (lines 24,25)`.
   - **Artefact:** `Holon.json` catches all errors and returns `{}`; `_screen` maps `{} or []` to empty rows for `inbox`, `incidents`, `approvals`, `people`, `health`, `home`, and `board`, and renders `"0 open"` for `status` (`{}` is a `dict`). `_render.absence("kernel_down")` has zero callers in `holon_telegram.py`.
   - **Consequence:** A kernel or SQLite lock outage disguises itself on the Chair's phone as a calm, empty organisation.

7. **[L2, L5 — plausible] Four screen fetches pass a duplicate trailing `--json` flag to `holon digest`.**
   - **Anchor:** `# FILE: adapters/telegram/holon_telegram.py (lines 188,561,614,710,712,780)`; `# FILE: docs/COMMANDS.md (lines 252,252)`.
   - **Artefact:** `Holon.run` (`:188`) already injects top-level `--json`, and `/digest` calls `self.k.json("digest", "--all")` (`:561`). Yet `home`, `inbox`, `incidents`, and `open:incidents` call `self.k.json("digest", "--all", "--json")`. *What would settle it:* inspecting `holon/cli.py`'s argparse definition for `digest` or running `holon --json digest --all --json`.
   - **Consequence:** If `argparse` rejects the trailing `--json`, `Home`, `Inbox`, and `Incidents` silently swallow the error into `{}` and render empty.

8. **[L3 — confirmed] First-tap confirmation on Approve/Reject deletes the inline keyboard, making the second tap impossible on live Telegram.**
   - **Anchor:** `# FILE: adapters/telegram/holon_telegram.py (lines 652,659)`.
   - **Artefact:** On the first press of a mutating button, `_callback` calls `editMessageText` (`:654`) with `"Confirm: approve <id>. Press the same button again, or type /cancel."` and **omits `reply_markup`**. In Telegram's Bot API, `editMessageText` without `reply_markup` removes the message's inline keyboard.
   - **Consequence:** The Chair is instructed to press a button that the adapter just erased, locking out every button-driven approval and rejection.

9. **[L3 — confirmed] Armed `pending` state never expires, carries no nonce, and discards Chair channel provenance on mutations (B3, B9, C1 still open).**
   - **Anchor:** `# FILE: adapters/telegram/holon_telegram.py (lines 390,417,636,650,683,690)`; `# FILE: docs/design/2026-11-20-telegram-two-surface-audits.md (lines 41,47,54)`.
   - **Artefact:** `self.pending[chat]` stores neither a timestamp nor a nonce, and persists across restarts (`-pending` file). `_act` (`:683-690`) calls `plan approve`/`reject` without passing `telegram:<user_id>` as a note or provenance.
   - **Consequence:** An abandoned `💬 Answer` silently hijacks the Chair's next unrelated message hours later, and the audit log cannot prove which channel identity approved a plan.

10. **[L4, L7 — confirmed] Pagination and department buttons are silently ignored, People strips all IDs, and four of five `holon msg` verbs plus `holon window` have no phone path.**
    - **Anchor:** `# FILE: adapters/telegram/render.py (lines 163,168,668,670)`; `# FILE: adapters/telegram/holon_telegram.py (lines 581,595,739,756)`; `# FILE: docs/COMMANDS.md (lines 248,267)`.
    - **Artefact:** `render.py` emits `nav:<screen>:page:<n>` and `nav:people:dept:<slug>`, but `_callback` splits `data.split(":", 2)` and drops `rid`, calling `self._screen(action, chat_key=chat)` with `page=0` always. `_screen("people")` drops `emp["id"]` and `dept["slug"]`. `holon msg send`, `msg request`, `msg inbox`, `msg thread`, and `holon window` are unreachable from `_command` or `_callback`.
    - **Consequence:** Every screen past 12 rows is unreachable beyond page 1, department buttons are no-ops, and the Chair cannot inspect or message any of the 29 staff (`E4`, `[LIVE]`).

11. **[L5 — confirmed] The pack's `A-DELTA` D5 table falsely marks A2 (raw JSON) and A4 (`parse_mode`) as "fixed".**
    - **Anchor:** `# SECTION A-DELTA` (D5); `# FILE: adapters/telegram/holon_telegram.py (lines 565,593,603,631,677,683,690)`; `# FILE: adapters/telegram/render.py (lines 586,629)`.
    - **Artefact:** `/msg` (`:565`), `_second_tap` (`:677`), and `_act` (`approve`, `reject`, `show`, `:683-690`) all pass `Holon.run(...)` (`--json` stdout) directly to Telegram; `_render._screen_item` has zero callers. Only 2 of 17 `api.send` sites (`:480`, `:578`) set `parse_mode: "MarkdownV2"` — `_callback` edits (`:593`, `:603`, `:631`) send unescaped plain text cut at `[:3900]`.
    - **Consequence:** Tapping `👁 Show`, confirming Approve/Reject, or answering a question dumps raw truncated JSON onto the phone.

12. **[L5 — confirmed] `_fit` miscounts buttons as rows, excludes nav buttons from `MAX_BUTTONS`, cannot split over-long lines, and `render.py` can emit `callback_data` > 64 bytes.**
    - **Anchor:** `# FILE: adapters/telegram/holon_telegram.py (lines 305,365)`; `# FILE: adapters/telegram/render.py (lines 346,409,553,669)`; `# FILE: docs/design/2026-11-20-telegram-two-surface-audits.md (lines 39,44)`.
    - **Artefact:** `holon_telegram.py:350` sets `row_buttons = len(row_keys)` (counting button *rows* instead of individual buttons — off by 3× on 3-button approval rows) and checks `sum(len(r) for r in cur_keys) + row_buttons > _render.MAX_BUTTONS` without reserving space for `nav` (6 buttons). `render.chunk` (`render.py:346`) remains dead code. `open:incidents:{class}` and `nav:people:dept:{dept}` are unbounded in length against Telegram's 64-byte `callback_data` limit.
    - **Consequence:** A dense digest or long department/failure name can trigger a Telegram `400 Bad Request` (`BUTTON_DATA_INVALID` or >100 buttons), stalling the notify cursor indefinitely.

13. **[L6 — confirmed] `holon/integrity/doctor.py::_telegram_surface` violates Law 2 ("No harness named under `holon/`").**
    - **Anchor:** `# SECTION D-LAW` (`AGENTS.md:62`); `# FILE: holon/integrity/doctor.py (lines 445,615)`.
    - **Artefact:** `doctor.py` (inside `holon/`) hardcodes `https://api.telegram.org/bot{token}/getMe`, `holon-telegram-dashboard.service`, `adapters/telegram/holon_telegram.py`, and `tests.test_tg_render`.
    - **Consequence:** Expanding Telegram liveness inside `doctor.py` deepens a Law 2 breach and perpetuates duplicate token-resolution logic (Finding 2); liveness probes must live in `adapters/telegram/` and be invoked via a generic kernel check/smoke contract.

14. **[L6 — plausible] Tracked systemd unit leaks operator home path outside `lint.py`'s `SCRUB_PATHS`.**
    - **Anchor:** `# SECTION A-DELTA` (D7).
    - **Artefact:** `A-DELTA` D7 reports `adapters/telegram/holon-telegram.service:16` contains `Environment=HOME=/home/<operator>` while `holon/integrity/lint.py:2251` omits `adapters/` from `SCRUB_PATHS`. *What would settle it:* reading `adapters/telegram/holon-telegram.service` and `holon/integrity/lint.py:2251` (not packed).
    - **Consequence:** Instance specifics stay published in a public repo with no lint gate to stop future leaks under `adapters/`.

15. **[L7 — confirmed] The current surface fulfills 0 of the operator's four verbs live, and would still fail *delegate* and *decide* after a service restart.**
    - **Anchor:** `# SECTION E-EVIDENCE` (E1 `[LIVE]`); `# FILE: adapters/telegram/holon_telegram.py (lines 581,756)`.
    - **Artefact:** Live: both pollers dead (`E1`). Even if restarted: *understand* is impaired (no `holon window`, broken `Last heartbeat`, raw JSON on `show`, truncated 15-item `/board`); *navigate* is broken (pagination & dept taps ignored); *decide* is broken (Finding 8 strips confirm buttons); *delegate* is absent (`msg send`/`request` and staff IDs unexposed).
    - **Consequence:** Restarting `holon-telegram-dashboard.service` alone will not satisfy the operator's complaint.

16. **[L8 — confirmed] Outbound `deliver` is the sole path measured alive, creating an asymmetric build constraint.**
    - **Anchor:** `# SECTION E-EVIDENCE` (E3 `[LIVE]`); `# FILE: research/audits/context-pack-2026-11-23-telegram-surface/E-MEASURED.txt (lines 27,32)`.
    - **Artefact:** `work.db` records 2,116 `notify:chair` events with `settings.notify_ts = 2026-11-22T22:27:43Z` (`[LIVE]`).
    - **Consequence:** Any build step that refactors `deliver` or `render.py` without preserving backward compatibility and running `test_telegram_surface.py`, `test_tg_render.py`, and `test_digest_readability.py` first risks killing the only live channel to the Chair.

---

## RULINGS R1–R7

### R1 — One bot or two, permanently?
- **Recommendation:** **Two bots, strict stack-owned split, permanently.** `@ip_holonc_bot` (renamed in BotFather to e.g. `Holon AOS`) owns **100% of Stack A** (outbound digests + inbound dashboard/decisions/staff messaging). `@ip_holon_bot` belongs exclusively to **Stack B** (Operant gateway). Zero Stack A messages ever leave on `@ip_holon_bot`.
- **Reason:** Telegram allows only one `getUpdates` consumer per token (`C-ASK` R1), and Stack A and Stack B have disjoint button vocabularies (`nav:`/`act:`/`open:` vs `approval:`/`choice:`/`skill:`, `A-DELTA` D5). Merging them requires a cross-stack proxy, coupling A's uptime to B.
- **Alternative rejected:** Merging onto one bot (breaks Law 10; forces cross-repo routing) or keeping outbound on B and inbound on A (structurally broken: inline buttons in chat B can never be handled by poller A).
- **Condition that would change this answer:** Stack B permanently retires its Telegram adapter (freeing `@ip_holon_bot` for Stack A alone with no competing poller).
- **Laws:** Survives **Law 10** (strict stack isolation). Requires a clean **boundary contract** with Stack B: B stops running Stack A's clock (`[holon] clock = false` in `~/.operant/operant.toml`, re-enabling `holon-tick.timer`), OR B scrubs `TELEGRAM_BOT_TOKEN` before spawning `holon tick`. Stack A enforces R2 independently so it never waits on B.

### R2 — Which token is authoritative, and how does the wire token become provable?
- **Recommendation:** **Config file is authoritative; never read generic `TELEGRAM_BOT_TOKEN` from the process environment.**
  - Resolution order in one shared function (`holon_telegram.resolve_config(home, token_file=None)`):
    1. Explicit `--token-file <path>` or namespaced `HOLON_TELEGRAM_TOKEN_FILE` (for tests / explicit unit binding).
    2. `$HOLON_HOME/telegram.json`.
    3. `~/.config/holon/telegram.json`.
    4. Fail closed (exit 1; reject missing/placeholder `<bot-token>`).
  - **Provability on the wire:** Add `"expected_username": "ip_holonc_bot"` (public handle, not a secret) to `telegram.json`.
    - `holon_telegram.py probe` and `serve` startup call `getMe`, assert `username == expected_username` (fail closed on mismatch), and atomically write `$HOLON_HOME/telegram-identity.json` (`{"token_sha256_8": ..., "username": ..., "source": ..., "verified_at": ...}`).
    - `deliver` computes its resolved token's `sha256[:8]`, verifies it matches `telegram-identity.json` (or calls `getMe` once if cache absent/mismatched), refuses to send on mismatch, and logs `bot=@ip_holonc_bot source=<path>` on error/verbose.
- **Reason:** Stops any parent process (`operant-gateway`, user shell) from silently redirecting Stack A onto Stack B's bot, and makes the bot on the wire cryptographically tied to `getMe`.
- **Alternative rejected:** Relying solely on Stack B not exporting `TELEGRAM_BOT_TOKEN` (violates Law 10; fails silently on any future env leak).
- **Condition that would change this answer:** Deploying Stack A in a stateless container without secret files; even then, use a namespaced `HOLON_TELEGRAM_BOT_TOKEN` rather than generic `TELEGRAM_BOT_TOKEN`.
- **Laws:** Survives **Law 2** (lives in `adapters/telegram/`), **Law 9** (guarded by unit test injecting bogus `TELEGRAM_BOT_TOKEN`), **Law 10** (A enforces its own identity regardless of B's env).

### R3 — What must "the surface is up" mean, and what does the system do when it is not?
- **Recommendation:** "The surface is up" means **four checks pass** inside an adapter-owned `holon_telegram.py probe --json` command (registered in `[checks.class]` / `[[smoke.checks]]`, replacing Telegram-specific code inside `doctor.py`):
  1. `telegram.identity`: resolved token passes `getMe`, `username == expected_username`, and `getWebhookInfo.url == ""`.
  2. `telegram.poller`: `$HOLON_HOME/telegram-heartbeat.json` (written by `serve` after every `getUpdates` loop) is ≤ 120 s old, its PID is alive, `consecutive_errors < 5`, and `conflict == false` (HTTP 409 explicitly caught and recorded).
  3. `telegram.code_fresh`: `serve`'s recorded start time ≥ `max(mtime(holon_telegram.py), mtime(render.py))`.
  4. `telegram.contract`: `tests.test_tg_render` and `tests.test_telegram_surface` pass.
  - **What each failure opens & who is told:**
    - `telegram.identity` (error) → opens incident (verifiable via `[checks.class]`); visible in `holon doctor`/`status`/`window` (cannot trust Telegram when token is bad).
    - `telegram.poller` (error) → opens incident **AND** `deliver` prepends a one-line warning banner (`⚠️ Buttons offline — poller stopped; run systemctl --user restart holon-telegram-dashboard`) to outbound digests so the Chair is told directly on the phone.
    - `telegram.code_fresh` (error) → opens incident, command-decidable via `[checks.class]` (ends the two waived `telegram.serve` rows in `E5`).
    - `telegram.unreachable` (warning on transient timeout; escalates to `telegram.poller` error after 5 consecutive failures or > 120 s stale heartbeat).
  - **Silences closed:** dead/hung/timing-out poller while digests still arrive; stale `render.py`; waived `telegram.serve` incidents; `doctor.py` `~/.config/holon` short-circuit; wrong-bot delivery.
  - **Silences explicitly accepted:** (a) phone-side read/receipt confirmation (Telegram Bot API has none, `E6`); (b) total host/clock stop (in-host doctor cannot run if host/timer is dead — requires external dead-man's switch, omitted); (c) Stack B (`@ip_holon_bot`) liveness (Law 10).
- **Alternative rejected:** Having `doctor` issue live `getUpdates` probes to test for `409 Conflict` (races with and can disrupt the healthy poller).
- **Condition that would change this answer:** Switching from `getUpdates` long-polling to webhooks, or adding an external dead-man's-switch URL for host-level clock death.
- **Laws:** **Fixes a Law 2 strain** by moving Telegram-specific probing out of `holon/integrity/doctor.py` into `adapters/telegram/holon_telegram.py probe` wired through `[checks.class]`/`[[smoke.checks]]`. Survives **Law 1** (stdlib only) and **Law 9**.

### R4 — May the phone originate work, or only decide it?
- **Recommendation:** **Yes — the phone may originate staff messages (`holon msg send`) and department work requests (`holon msg request`), strictly gated by `chair-check` + preview-and-confirm two-tap.**
- **Reason:** The Chair explicitly asked to *"operationalize the agent-level interaction with the staff"* (`C-ASK`), and the kernel already provides `holon msg send` and `holon msg request` under the `employee` actor class (including Chair, `B-STATE` B4). A preview + `[✅ Send]` / `[✖ Cancel]` tap prevents phone typos from writing into the work graph or staff inboxes.
- **Alternative rejected:** Read/decide-only phone (fails *delegate*, L7) OR one-step typing straight into `msg send`/`request` (violates the two-tap safety rule on writes, L3).
- **Condition that would change this answer:** If the Chair decides `msg send` (DM) should fire immediately on Enter without a preview tap while keeping two-tap confirmation only for `msg request` (which creates work graph rows).
- **Laws:** Survives **Law 3** (writes via `holon` CLI only), **Law 4** (work graph mutations go through kernel CLI), **Law 8** (uses declared `employee`/`chair` commands; zero new unguarded actor paths), **Law 9**.

### R5 — What is the interaction model for text that is not a command?
- **Recommendation:** **Strict verb surface + stateful compose/reply mode + zero-mutation draft routing card for unarmed plain text.**
  - Armed `input` (from `💬 Answer`) → runs `holon msg reply <id> <text>` (preserves existing 2-step contract).
  - Armed `compose` (from `💬 Message` / `📋 Request work`) → renders a **Preview & Confirm** card (`[✅ Send]` / `[✖ Cancel]`).
  - Unarmed plain text → stores a 10-min draft with a nonce (zero kernel writes!) and replies with a compact card: `What should I do with that?` + buttons `[💬 Message someone]`, `[📋 Request work]`, `[🔍 Search]`, `[✖ Discard]`.
- **Reason:** Eliminates the dead-end `"Send /help to see what I can do."`, requires zero LLM/NLP dependencies, never guesses an intent, never dumps stray text into `dept:executive`'s 489-message backlog (`E4`), and preserves the two-tap rule for every write.
- **Alternative rejected:** (a) Dead-end `/help` refusal (operator hates it); (b) LLM natural-language front end (non-deterministic, new model/key surface in adapter, duplicates Stack B's role under Law 10); (c) Blind routed inbox to Executive (violates two-tap rule and worsens backlog).
- **Condition that would change this answer:** If the kernel ships a deterministic, read-only intent-suggestion command whose output still lands on the same two-tap Confirm card.
- **Laws:** Survives **Law 1**, **Law 2**, **Law 8**, **Law 10**.

### R6 — How do staff become addressable?
- **Recommendation:** **Tap-first hierarchy (`People → Department → Person → Message`) with canonical kernel IDs (`emp:<id>`, `dept:<slug>`) hidden in `callback_data`, plus `/to <name|slug> <text>` shorthand with inline disambiguation.**
  - Button labels show human names/titles only (never 27-char ULIDs — preserves `render.py:29` and existing guard).
  - Long slugs (> 40 B) use a deterministic 8-char SHA-256 tag in `callback_data` resolved against `holon --json org` at click time so `callback_data` never exceeds Telegram's 64-byte cap (B1).
  - Person detail screen displays short ID (`🆔 emp_...`) in the footer, matching `_screen_item`.
- **Reason:** Zero ID memorisation on a phone keyboard, 100% deterministic resolution to kernel IDs, and fast power-user typing via `/to` without guessing on ambiguous names.
- **Alternative rejected:** Exposing raw IDs for manual `/msg emp_01...` typing (unusable on mobile; breaks button-label guard) OR pure name-matching without a browsable directory.
- **Condition that would change this answer:** Organisation scaling past ~100 employees, where a `/find <query>` search screen should precede the department list.
- **Laws:** Survives **Law 5** (uses kernel `org` data; no invented identity store) and **Law 9**.

### R7 — What is in scope for this rebuild, given the backlog?
- **Recommendation:** **Honest tiered presentation (truthful counts + Chair-priority inbox + stage/department drill-down), with zero bulk-draining logic in the Telegram adapter.**
  - Show the live backlog honestly on Home/Board/Messages (`339 ready`, `279 failed`, `1,367 proposals`, `dept:executive 489`, `[LIVE]` `E4`), grouped by stage or department so every screen fits in ≤ 12 rows/page with working pagination.
  - Keep **Inbox** focused on Chair-owed decisions & questions; default **Approvals** to Chair-owed with an `[All (31)]` toggle.
  - **Day-one operator workflow:** Open `@ip_holonc_bot` → inspect truthful counts on Home → clear Chair-owed approvals/questions in Inbox → review top failure classes in Incidents/Health → tap `People → Executive` and message the Executive head to drain/triage the 489 unacked proposals and 279 failed tasks via department retros / CLI.
- **Reason:** Flat-listing 339 tasks or 1,367 proposals is unusable; hiding them is a lie; adding bulk-delete/bulk-ack buttons to a phone adapter puts mass mutation in the wrong layer.
- **Alternative rejected:** Building a Telegram bulk-triage/drain tool (wrong layer, high blast radius on a phone) OR hiding backlog numbers (dishonest).
- **Condition that would change this answer:** If the kernel adds an audited, bounded `holon backlog summary` / batch-triage CLI command that can be safely surfaced behind two-tap confirmation.
- **Laws:** Survives **Law 3**, **Law 4** (all work transitions remain in kernel CLI/retros).

---

## TARGET SURFACE

### 1. Bot Split
- **`@ip_holonc_bot` (Stack A — Holon AOS):** Sole operator surface for Holon AOS. Carries outbound digests (`deliver`), inbound navigation, decisions, incidents, health, org browsing, and staff messaging (`serve`). Rename display title in BotFather from `Holon Conversational` to `Holon AOS`.
- **`@ip_holon_bot` (Stack B — Operant):** Strictly Stack B gateway runtime. Zero Holon AOS digests or callbacks.

### 2. Identity Model
- **Chair identity:** Unchanged — `holon chair-check telegram:<user_id>` (single store, R5 preserved). Verified `telegram:<user_id>` is passed as audit provenance where CLI accepts `--note`.
- **Target identity:** `emp:<id>` (from `holon --json org` `employee.id`) and `dept:<slug>` (from `dept.slug`). Canonical IDs travel in `callback_data` (hashed to 8-char key if > 40 B so every `callback_data` ≤ 64 B); never printed on button labels.
- **Draft / Confirm identity:** Every armed write carries `{nonce, mode, target, text, ts}` in `$HOLON_HOME/telegram-offset-pending`, expiring after **600 s (10 min)**.

### 3. Screens (Nav rows: `[Status] [Inbox] [Approvals]` / `[Board] [People] [Health]` + contextual `[Incidents]` / `[Messages]` / `[Window]`)

| Screen | Callback | Data source | What it shows (≤ 12 rows/page, working `◀`/`▶`) |
|---|---|---|---|
| **Home / Status** | `nav:home` / `/status` | `status`, `digest --all`, `org`, `plan queue --approver all`, `.clock/last_tick` | Teams count; Needs you (Chair); Approvals (Chair / delegated); Backlog (`ready`, `failed`, `proposals`); Attention (incidents); **real** `Last heartbeat` relative age; `[Incidents]`, `[Messages]`, `[Window 24h]` buttons. |
| **Inbox** | `nav:inbox` / `/digest` | `digest --all` filtered to `decision`/`question` | Chair-owed decisions (`[✅ Approve] [✖ Reject] [👁]`) and questions (`[💬 Answer] [👁]`). |
| **Approvals** | `nav:approvals` / `/approvals` | `plan queue --approver all` | Defaults to Chair-owed first + toggle `[Show all (n)]` / `[Mine only]`; shows grade, title, approver. |
| **Board** | `nav:board` / `/board` | `task list --stages --status ready` | Grouped by stage (`plan · 133`, `retro · 88`, …) with `[Open <stage>]` → paginated stage items with `[👁]` (`act:show:<id>`). |
| **Incidents** | `nav:incidents` | `digest --all` (incidents) | Grouped by `failure_class` with count + 1 example (`[Open · n]`); small groups (≤ 3) offer direct `[👁]` buttons. |
| **People (Depts)** | `nav:people` / `/people` | `holon --json org` | Active departments with member count (10 rows — fits on 1 page); button `[👥 <Dept> (<n>)]` (`nav:dept:<slug>`). |
| **Department** | `nav:dept:<slug>` | `holon --json org` | Dept name, member list (`name — role · status`), `[💬 Message dept]`, `[📋 Request work]`, plus `[👤 <Name>]` per member (`nav:emp:<id>`). |
| **Person** | `nav:emp:<id>` | `holon --json org` | Name, title/roles, dept, status, task classes, footer `🆔 emp_…`; `[💬 Message <Name>]`, `[⬅ Back]`. |
| **Messages** | `nav:messages` / `/inbox` | `holon msg inbox` | Unacknowledged counts grouped by target (`dept:executive · 489`, …) + recent Chair threads with `[👁 Thread]` (`nav:thread:<msg_id>`). |
| **Thread** | `nav:thread:<id>` | `holon msg thread <id>` | Formatted conversation (sender, relative time, redacted text) + `[💬 Reply]` (`act:answer:<id>`). |
| **Item** | `act:show:<id>` | `holon task show <id>` | Rendered via `_render.screen("item", ...)` (title, stage, status, assignee, redacted body, `🆔` footer; Approve/Reject if pending decision; `[⬅ Back]`). |
| **Health** | `nav:health` / `/health` | `holon doctor` | Findings grouped by severity (`🔴 high`, `🟠 medium`, `🟢 info`), paginated with working `◀`/`▶`. |
| **Window** | `nav:window` / `/window` | `holon window --hours 24` | Summary of silent failures & interventions in last 24 h (read-only). |
| **Compose Confirm** | `act:confirm:<nonce>` | `pending[chat]` | Echoes target + drafted text; `[✅ Send]` / `[✖ Cancel]`. |
| **Draft Route** | *(unarmed plain text)* | `pending[chat]` | Clipped text preview; `[💬 Message someone]`, `[📋 Request work]`, `[🔍 Search]`, `[✖ Discard]`. |

### 4. Verbs, Authority, and Two-Tap Matrix (L3)

| Verb / Trigger | Kernel CLI invoked | Actor check | Writes work graph / DB? | Two-tap gate |
|---|---|---|---|---|
| `/start`, `/help`, `/status`, `/board`, `/approvals`, `/digest`, `/people`, `/inbox`, `/health`, `/window`, `nav:*`, `open:*`, `act:show:*`, `[🔍 Search]` | Read-only CLI (`status`, `digest`, `org`, `task list/show`, `plan queue`, `msg inbox/thread`, `doctor`, `window`) | `chair-check == chair` | **No** | Single tap (reads never arm confirm) |
| `[✅ Approve]` / `[✖ Reject]` | `plan approve/reject <id>` (+ `--note telegram:<uid>` if supported) | `chair-check == chair` | **Yes** (work graph) | **Two taps** (1st edits in place *keeping* `[✅ Confirm]` + `[✖ Cancel]` with nonce; 2nd executes) |
| `[💬 Answer]` / `/msg <id> <text>` | `msg reply <id> <text>` | `chair-check == chair` (`employee` class) | **Yes** (messages DB) | **Two steps** for button (tap → type, preserves existing test); **Two taps** for `/msg` or keep existing CLI-style `/msg` (see Regressions) |
| `[💬 Message <Name/Dept>]` / `/to <target> <text>` | `msg send <emp:id\|dept:slug> <text>` | `chair-check == chair` (`employee` class) | **Yes** (messages DB) | **Compose → Confirm tap** (`[✅ Send]` with nonce, 10-min TTL) |
| `[📋 Request work]` / `/ask <dept> <title> \| <intent>` | `msg request <dept_slug> <title> --intent <text>` | `chair-check == chair` (`employee` class) | **Yes** (work graph + messages) | **Compose → Confirm tap** (`[✅ Send]` with nonce, 10-min TTL) |
| Unarmed plain text | None until user routes + confirms | `chair-check == chair` | **No** (stores 10-min local draft only) | **3 steps** (type → pick target → Confirm tap) |

### 5. Operator's Four Verbs Check (L7)
- **Understand:** `Home` (honest counts + real heartbeat), `Window 24h`, `Health`, `Incidents`, `Item`, `Thread`.
- **Navigate:** Working pagination (`◀`/`▶`), `Board` by stage, `People → Dept → Person`, `Messages` by target, working `⬅ Back` stack.
- **Decide:** Fixed two-tap `Approve`/`Reject` (keyboard preserved on confirm), `Inbox` (Chair-owed), `Approvals` (Chair / All toggle), `Answer`.
- **Delegate:** `People → Dept → Person → Message`, `Dept → Request work`, `/to`, `/ask`, and Draft Routing Card for plain text.

---

## BUILD ORDER

Each step is independently shippable, follows **Law 9 (tests first)**, and protects `deliver` (`E3` `[LIVE]`).

### Step 1 — Lock Token Identity & Isolate Stacks (Day 1)
- **What ships:**
  - Refactor `_config` into `resolve_config(home, token_file=None)`: ignore generic `TELEGRAM_BOT_TOKEN`; resolve `--token-file` / `HOLON_TELEGRAM_TOKEN_FILE` → `$HOLON_HOME/telegram.json` → `~/.config/holon/telegram.json`; fail closed if missing/placeholder.
  - Add `"expected_username": "ip_holonc_bot"` to `~/.config/holon/telegram.json`.
  - Add `holon_telegram.py probe --json`: verifies `getMe.username == expected_username` and `getWebhookInfo.url == ""`, caches verified token hash in `$HOLON_HOME/telegram-identity.json`.
  - Update `deliver` to verify resolved token hash against identity cache (or `getMe` once) before sending.
  - Fix `doctor.py::_telegram_surface` to delegate token/identity check to `holon_telegram.py probe` (closing Finding 2 and shrinking the Law 2 breach).
  - **Operational boundary step:** Set `[holon] clock = false` in `~/.operant/operant.toml`, re-enable `holon-tick.timer` (Stack A owns its clock), rename `@ip_holonc_bot` to `Holon AOS` in BotFather.
- **Changes to `deliver` / `render.py`:** `deliver` changes token resolution + identity check only; message body/buttons and `render.py` **untouched**.
- **Guards:** Existing `tests/test_telegram_surface.py`, `tests/test_digest_readability.py`. New tests: `TELEGRAM_BOT_TOKEN` in env is ignored when config file exists; `probe` fails closed on wrong `username`; `deliver` refuses mismatched token; isolated test home never touches `~/.config/holon/telegram.json`.
- **Non-goal:** No `serve` restart yet, no UI or renderer changes.
- **Operator unlock:** Digests arrive deterministically on `@ip_holonc_bot` and can never leak onto `@ip_holon_bot`.

### Step 2 — Resurrect Inbound `serve` & Enforce Liveness Contract
- **What ships:**
  - Fix `Telegram.call`: keep `getUpdates` payload `timeout=25` while `urlopen` uses `timeout=35` (closes Finding 3).
  - Write `$HOLON_HOME/telegram-heartbeat.json` on every poll cycle (`ts`, `pid`, `username`, `code_mtime = max(holon_telegram.py, render.py)`, `consecutive_errors`, `conflict`).
  - Extend `holon_telegram.py probe --json` to assert heartbeat freshness (≤ 120 s), `conflict == false`, `consecutive_errors < 5`, and code freshness across *both* `holon_telegram.py` and `render.py`.
  - Register `telegram_surface` in `[checks.class]` (ending `telegram.serve` waivers, `E5`).
  - Add stale-heartbeat warning banner in `deliver` (1 plain line when heartbeat > 120 s stale).
  - Scrub literal home path from `adapters/telegram/holon-telegram.service:16` and add `adapters/` to `SCRUB_PATHS` in `holon/integrity/lint.py` (after verifying Finding 14).
  - Start `holon-telegram-dashboard.service` (verify journal clean of read timeouts).
- **Changes to `deliver` / `render.py`:** `deliver` conditionally prepends 1 warning line if heartbeat is stale; `render.py` **untouched**.
- **Guards:** Existing `tests/test_telegram_surface.py`, `tests/test_digest_readability.py`. New tests: socket timeout > poll timeout; heartbeat file updated on `poll_once`; stale heartbeat prepends banner without breaking MarkdownV2/`_fit`; `probe` fails when `render.py` mtime > start time or heartbeat > 120 s old.
- **Non-goal:** No screen changes or new commands.
- **Operator unlock:** `@ip_holonc_bot` answers commands/taps again; any future poller outage announces itself on the phone and opens a non-waivable incident.

### Step 3 — Fix Broken Interactive Core (Two-Tap, Pagination, Raw JSON, `kernel_down`, `_fit`, 64 B Cap)
- **What ships:**
  - Fix first-tap `editMessageText` to preserve/render `[✅ Confirm <action>] [✖ Cancel]` keyboard carrying a nonce (closes Finding 8); enforce 10-min TTL on `pending` (Finding 9); pass `--note telegram:<uid>` if CLI supports.
  - Route `nav:<screen>:page:<n>` through `_callback` → `_screen(action, page=n)` (closes Finding 10 pagination bug).
  - Unify all outgoing replies/edits through one `_send()` / `_edit()` helper using `_escape_markdown`, `parse_mode="MarkdownV2"`, and `_fit`; wire `_act` (`show`, `approve`, `reject`), `/msg`, and `_second_tap` through `_render.screen("item", ...)` / formatted confirmation prose (closes Finding 11; removes all `[:3900]` cuts).
  - Make `Holon.json` distinguish kernel error (`None` / sentinel) from empty list, and render `_render.absence("kernel_down")` (closes Finding 6).
  - Fix duplicate `--json` in `self.k.json("digest", "--all")` (Finding 7).
  - Fix `render.py::_iso_or_text` (`now=None`) and pass `.clock/last_tick` to `Home` (Finding 5).
  - Fix `_fit` button counting (`sum(len(r) for r in row_keys)` + nav budget + over-long line split), delete dead `render.chunk` (B6), and enforce `len(callback_data.encode()) <= 64` across `render.py` (Finding 12).
- **Changes to `deliver` / `render.py`:** `deliver` uses the fixed `_fit` (safer button budgeting); `render.py` fixes `_iso_or_text`, removes dead `chunk`, adds 64-byte `callback_data` clipping/hashing.
- **Guards:** Existing `tests/test_telegram_surface.py`, `tests/test_tg_render.py`, `tests/test_digest_readability.py`. New tests: first-tap confirm payload includes `reply_markup`; second tap executes and formats non-JSON result; expired pending (> 600 s) rejected; `nav:approvals:page:1` renders page 1; every `_command`/`_callback` response is non-JSON and under `MAX_MESSAGE_CHARS`; dead kernel renders `kernel_down`; `_iso_or_text` renders `"2 hours ago"` for a 2-hour-old stamp; every rendered `callback_data` ≤ 64 B; `_fit` never exceeds `MAX_BUTTONS` including nav.
- **Non-goal:** No new originating write verbs.
- **Operator unlock:** Every existing screen, page button, Approve/Reject button, and `👁 Show` works reliably with zero raw JSON.

### Step 4 — Honest Backlog & Org Visibility (`Home`, `Board` by Stage, `Approvals` Toggle, `Window`, `Messages`/`Threads`)
- **What ships:**
  - `Home` shows truthful counts (Needs you, Approvals Chair vs delegated, Backlog ready/failed/proposals, Attention, real Last heartbeat).
  - `Board` groups ready tasks by stage (`nav:board:stage:<stage>`) with paginated drill-down.
  - `Approvals` shows Chair-owed first + `[Show all (n)]` toggle (`nav:approvals:all`).
  - Add `/window` (`nav:window` → `holon window --hours 24`) and `/inbox` (`nav:messages` → `holon msg inbox` grouped by target + `nav:thread:<id>` → `holon msg thread`).
- **Changes to `deliver` / `render.py`:** `deliver` **untouched**; additive screens in `render.py` (`board`, `window`, `messages`, `thread`).
- **Guards:** `tests/test_tg_render.py`, `tests/test_telegram_surface.py`, `tests/test_digest_readability.py` + new tests for 339-row stage grouping, 489-row target grouping, `window`, and `thread` rendering.
- **Non-goal:** No write verbs to staff; no bulk draining.
- **Operator unlock:** Complete, honest *understand* and *navigate* across all 11 departments and the full backlog from a phone.

### Step 5 — Staff Addressability & Phone Delegation (`People → Dept → Person`, `msg send`, `msg request`, `/to`, `/ask`)
- **What ships:**
  - Preserve `emp.id` and `dept.slug` in `_screen("people")`.
  - Upgrade `People` to Dept list (`nav:dept:<slug>`) → Dept view (`[💬 Message dept]`, `[📋 Request work]`, member buttons `nav:emp:<id>`) → Person view (`[💬 Message <Name>]`, `🆔` footer).
  - Add compose → preview → Confirm tap (`act:confirm:<nonce>` / `act:cancel:<nonce>`) executing `holon msg send emp:<id> ...`, `holon msg send dept:<slug> ...`, and `holon msg request <dept_slug> <title> --intent ...`.
  - Add `/to <name|slug> <text>` and `/ask <dept> <title> | <intent>` with inline disambiguation buttons on multiple matches and the same Confirm card.
- **Changes to `deliver` / `render.py`:** `deliver` **untouched**; `render.py` changes `_screen_people` to dept-first and adds `dept`, `person`, `compose_confirm` screens.
- **Guards:** `tests/test_tg_render.py` (update People contract test; verify button labels still carry zero ULIDs), `tests/test_telegram_surface.py` + new tests: non-Chair refused on `/to` and `/ask`; zero CLI write before `[✅ Send]` tap; ambiguous `/to` renders disambiguation buttons without writing; expired confirm nonce fails closed; all `callback_data` ≤ 64 B.
- **Non-goal:** No `org`-wide broadcast button; no free-text auto-routing.
- **Operator unlock:** Operator can **delegate** work and message any of the 29 staff or 10 active departments from the phone.

### Step 6 — Zero-Mutation Draft Routing Card for Plain Text
- **What ships:**
  - Replace `"Send /help to see what I can do."` on unarmed plain text with a 10-min draft slot + routing card (`[💬 Message someone]`, `[📋 Request work]`, `[🔍 Search]`, `[✖ Discard]`), feeding directly into Step 5's pickers and Confirm card (or read-only search over `org` + ready tasks).
- **Changes to `deliver` / `render.py`:** `deliver` **untouched**; one additive `draft_route` screen in `render.py`.
- **Guards:** `tests/test_telegram_surface.py` (update unarmed-text assertion) + new tests asserting plain text triggers zero kernel writes until target + Confirm tap, and `[🔍 Search]` is strictly read-only.
- **Non-goal:** No LLM or NLP intent classifier.
- **Operator unlock:** Typing any sentence on the phone feels responsive and immediately actionable without risking an unconfirmed write.

---

## REGRESSIONS

Every current behaviour intentionally changed by this proposal and how tests guard the transition:

1. **Ignoring `TELEGRAM_BOT_TOKEN` env var (Step 1):** Any existing test or script passing a token via `TELEGRAM_BOT_TOKEN` in `os.environ` will fail to resolve it. **Guard:** Switch explicit overrides to `HOLON_TELEGRAM_TOKEN_FILE` / `--token-file`; add explicit test in `tests/test_telegram_surface.py` asserting `TELEGRAM_BOT_TOKEN` is ignored when a config file is present.
2. **Deleting `render.chunk` (Step 3):** Any test in `tests/test_tg_render.py` importing `render.chunk` will fail. **Guard:** Port `chunk`'s two invariants (over-long line split, nav counted in `MAX_BUTTONS`) into `_fit` first, migrate those unit tests onto `_fit`, then remove `render.chunk`.
3. **First-tap confirmation markup & `pending` expiry (Step 3):** Any test in `tests/test_telegram_surface.py` asserting exact text or absent `reply_markup` on the first Approve/Reject tap, or replaying a confirm without timestamp/nonce, will need updating. **Guard:** Assert `reply_markup` is *present* on the confirm edit and contains a valid confirm callback; assert tapping it executes `plan approve/reject`.
4. **Callback/command replies formatted via MarkdownV2 & `_screen_item` instead of raw JSON (Step 3):** Any test checking raw JSON substrings on `act:show`, `act:approve`, `/msg`, or `_second_tap` will break. **Guard:** Replace with positive assertions that replies are human-readable, carry `parse_mode: "MarkdownV2"`, contain no unescaped MarkdownV2 characters, and never start with `{` or `[`.
5. **People screen changes from flat paginated list to Department-first hierarchy (Step 5):** Existing `tests/test_tg_render.py` assertions on `_screen_people` line layout (`👥 Dept (n)` + indented bullets on page 0) will change. **Guard:** Update People contract tests in `tests/test_tg_render.py` and keep the existing invariant *"button labels carry no ULID"*.
6. **Unarmed plain text changes from `"Send /help to see what I can do."` to Draft Routing Card (Step 6):** Any test in `tests/test_telegram_surface.py` matching the literal `/help` fallback string will fail. **Guard:** Replace with assertion that unarmed text returns the routing card with zero kernel mutating calls.
7. **Doctor check refactor (Step 1–2):** Tests exercising `holon/integrity/doctor.py::_telegram_surface` directly will see delegation to `holon_telegram.py probe`. **Guard:** Keep the existing check names (`telegram.token`/`telegram.identity`, `telegram.buttons`/`telegram.poller`, `telegram.serve`/`telegram.code_fresh`, `telegram.contract`) mapped cleanly or aliased so existing doctor tests pass.

---

## DELIBERATE OMISSIONS (Including L4 Capability Parity Accounting)

Every kernel capability from `# FILE: docs/COMMANDS.md (lines 248,267)` and `# SECTION D-LAW` (`docs/BYLAWS.md`) not added to the phone is accounted for below:

| Capability | Status | Why deliberately omitted from Telegram |
|---|---|---|
| `holon msg send org ...` (org-wide broadcast) | **Omitted (v1)** | High blast radius from a phone screen; 29 employees don't need thumb-triggered org broadcasts. Use CLI if ever needed. |
| Bulk backlog draining (bulk-ack 1,367 proposals / bulk-cancel 279 failed tasks) | **Omitted** | Mass work-graph/message mutation belongs in CLI / department retros (`holon gc`, retros), not a phone button. |
| Free-text LLM / NLP command router | **Omitted** | Violates determinism, adds model/key surface to adapter, risks unguarded writes, and duplicates Stack B's role (Law 10). |
| `holon config set`, `holon gc`, `holon backup`, `holon lifecycle release/dossier`, `holon hr hire`, `holon dept run/export/import`, `Work.replan`, `holon intake key`, `holon bylaws draft` | **Omitted** | Administrative, structural, or destructive kernel operations belong on the Chair's terminal with full diff/audit visibility — never on a 5-inch touch screen. |
| Gateway (`operant-core/src/gateway/telegram.rs`) changes, `telegram_dm_topics_enabled` (B12), `operant org holon notify` (B13) | **Omitted (Stack B)** | Law 10: Stack B is a separate codebase not packed here. Framed strictly as a boundary contract (B stops ticking A or scrubs `TELEGRAM_BOT_TOKEN`). |
| Heartbeat flock refactor (A6: `notify()` inside `.tick.lock`) & partial-delivery per-chat marker (A5) | **Deferred past Step 6** | Kernel-side (`service.notify`, not packed) and unexercised today (1 configured Chair channel, 2-item live digests, `E3`, `E6`). Address separately in kernel work. |
| External dead-man's-switch for total host/clock death | **Omitted** | Requires third-party SaaS/external host outside `holon-aos`; accepted silence in R3. |
| Multi-Chair / group-chat Telegram support | **Omitted** | Single Chair DM (`E1` `[LIVE]`, `E3` `[LIVE]`); adding group chats reintroduces session-vs-user identity hazards (B4). |

---

## NOT IN EVIDENCE

Claims in the pack that could **not** be confirmed from the packed artefacts, and the exact artefact needed to settle each:

1. **Test suite contents (`tests/test_telegram_surface.py`, `tests/test_tg_render.py`, `tests/test_digest_readability.py`):** Pack lists six guards in `adapters/telegram/README.md:57-63` and references these files in `C-ASK` / `B-STATE` B6, but none of the test files are packed. *Settled by:* reading those three test files before writing Step 1 tests.
2. **Kernel CLI flags & actor behaviour (`holon/cli.py:2608-2670`, `digest`, `plan`, `chair-check`):** Pack claims `_sender()` defaults to `chair` under `employee` actor class (`B-STATE` B4), `holon plan queue --approver all` works (`B-STATE` B3), and `2026-11-20` B9 proposes `--note` on `plan approve/reject`, while `holon_telegram.py` passes trailing `--json` to `digest --all`. None of `holon/cli.py` is packed. *Settled by:* reading `holon/cli.py` for `digest`, `plan approve/reject`, and `msg send/request/inbox/thread`.
3. **Why `holon-telegram-dashboard.service` stopped and stayed dead despite `Restart=always`:** `B-STATE` B6 claims the live unit has `Restart=always`, explicit `HOLON_HOME`, and no `TELEGRAM` env vars, while `E-EVIDENCE` E2 shows the journal ending at `Nov 21 09:43:47`. Neither `~/.config/systemd/user/holon-telegram-dashboard.service` nor full `systemctl --user status` / `journalctl` shutdown lines are packed. *Settled by:* inspecting that live unit file and `journalctl --user -u holon-telegram-dashboard.service -n 50`.
4. **Exact live `holon.toml` settings (`[healing]`, `[checks.class]`, `[notify] dropped_marker`, `[chair] channels`):** Only `[notify] command` and the existence of one `[chair] channels` entry are quoted (`E-EVIDENCE` E3). *Settled by:* reading non-secret sections of `$HOLON_HOME/holon.toml`.
5. **Fresh `holon doctor` output on the live instance:** Could not run in the read-only sandbox (`E-EVIDENCE` E5); specifically needed to verify Finding 2 (`telegram.token` early return on live `~/holon`). *Settled by:* running `holon --json doctor` on the live host.
6. **D7 home-path leak and `lint.py` scrub exclusion:** `A-DELTA` D7 cites `adapters/telegram/holon-telegram.service:16` and `holon/integrity/lint.py:2251`; neither file is packed. *Settled by:* reading both files locally.
7. **Exact WAL-replayed counts, waived `telegram.serve` rows, and the four in-flight Telegram tasks (`A-DELTA` D4, `E-EVIDENCE` E4–E5):** `work.db` was queried `mode=ro&immutable=1` (counts are lower bounds) and raw task/incident rows are not packed. *Settled by:* querying `work.db` normally (`holon task show` on the four `A-DELTA` D4 tasks) before starting Step 1 so work doesn't collide with `tsk_01M82MFC5DE9B8AJPQ`.
8. **Phone receipt of the latest digests, A5 partial-delivery behaviour, and A6 heartbeat flock contention (`E-EVIDENCE` E6):** Explicitly unmeasured in the pack; `holon` kernel `service.py` is not packed. *Settled by:* operator checking `@ip_holon_bot` on their phone for the `2026-11-22T22:21:42Z` digest, and inspecting `holon`'s `service.notify` implementation.
9. **`docs/REGRESSION.md` and `docs/INTENT.md`:** Referenced in `C-ASK` and `D-LAW` Law 7, not packed. *Settled by:* reading both files when adding Step 1–6 regression ledger rows.