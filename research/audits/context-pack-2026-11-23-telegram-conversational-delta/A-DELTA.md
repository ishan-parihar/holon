# A-DELTA — what changed since the 2026-11-23 telegram-surface round

The prior round (`research/audits/context-pack-2026-11-23-telegram-surface/`) was **sent and
answered**, and its findings were verified into `VERIFICATION.md` + `CORRECTION.md`. This section
is what landed *after* it, so the reviewer audits new code rather than re-litigating settled
rulings.

Three of the prior round's rulings were **retracted by the operator's agent** in that round's
`CORRECTION.md`. They are the reason this delta exists in the shape it does:

- **C1** — "A2 four send paths ship raw kernel JSON → fixed" was wrong. A2 named **five** paths;
  the reviewer's claim was right and the pack's fix-claim was over-generalised from three.
- **C2** — A1 ("a dead kernel renders as 'Nothing needs you.'") was **omitted** from the D5
  table, which read as a clean bill. It was still open.
- **C3** — B-STATE's intent-vs-wire wording was corrected.

## What landed (all uncommitted in the working tree at the time of packing)

| row | change | file | guard |
|---|---|---|---|
| **T-0** | `doctor` no longer returns early on a bad token. Every token branch used to `return`, so a missing/rejected token skipped the unit, poller and renderer checks entirely | `holon/integrity/doctor.py` | `Doctor.test_a_rejected_token_does_not_silence_the_button_checks`, `test_a_missing_token_is_an_error_and_says_where_it_looked` |
| **T-1** | The confirm prompt keeps its `[✅ Confirm] [✖ Cancel]` buttons | `holon_telegram.py` | `TheTelegramSurface.test_the_confirm_prompt_keeps_the_button_the_reader_must_press` |
| **T-3** | `LONGPOLL_TIMEOUT_S = 25`, `SOCKET_MARGIN_S = 10`; the socket is 35 s and a payload asking more is clamped | `holon_telegram.py` | `TestWhatTheWireActuallyCarries` |
| **T-4** | The adapter owns `probe --json`: token + source file, `getMe` identity, poller state, heartbeat age. `doctor` **delegates** to it | `holon_telegram.py`, `doctor.py` | `TheAdapterAnswersForItself` (6) |
| **T-5** | `nav:<screen>:page:<n>` and `nav:people:dept:<slug>` reach the screen they name | `holon_telegram.py` | `TestEveryButtonReachesItsHandler` (paging, department) |
| **T-6** | `_iso_or_text` no longer passes the stamp's own epoch as `now`; a three-day-old heartbeat renders "3 days ago" | `render.py` | `tests/test_tg_render.py` |
| **T-7** | `_KernelDown` + `Bot._k`: a kernel that did not answer renders `absence("kernel_down")` | `holon_telegram.py` | `TestEveryButtonReachesItsHandler` |
| **T-8** | The nav is counted against the button budget **before** the split; `callback_data` bounded to 64 **bytes** and hashed | `render.py`, `holon_telegram.py` | `ChunkBudgetsAreHeld.test_the_nav_rows_are_counted_against_the_button_bill`, `CallbackDataFitsWhatTelegramAccepts` (4) |
| **T-11 (partial)** | `act:show` renders the renderer's item screen instead of a `[:3900]` JSON slice | `holon_telegram.py` | `test_opening_an_item_shows_the_item_and_not_the_kernels_json` |
| **K-1** | One token resolver; `doctor` asks the adapter | `doctor.py` | `Doctor.test_the_dashboard_surface_is_checked_as_a_hard_blocker` |
| **K-2** | One send path (`_send`/`_edit`) owning escape, `parse_mode`, budget, buttons | `holon_telegram.py` | `TheDialogueSurvivesEveryTap` (6) |
| **K-3** | `render.chunk` (64 lines, no caller) deleted; its fitter moved into `render.fit` | `render.py` | `tests/test_tg_render.py::ChunkBudgetsAreHeld` |
| **NEW-1** | `render.human()`: a kernel reply becomes a sentence. `/msg` and a typed answer both shipped `{"ok": true, ...}` | `render.py`, `holon_telegram.py` | `TheDialogueSurvivesEveryTap.test_a_reply_command_is_not_the_kernels_json_either`, `test_an_answer_to_a_question_is_not_the_kernels_json_either` |

## Three defects the execution itself introduced (recorded, each guarded)

1. **Delegating the token re-introduced a fixed defect.** `doctor` had scoped the shared
   `~/.config/holon/telegram.json` fallback to the instance under check; K-1 moved resolution into
   the adapter, which read it unconditionally — so every test instance borrowed the operator's live
   bot token. Caught by `Doctor.test_a_healthy_instance_is_clean_once_the_chair_key_exists`; fixed
   by scoping the fallback to instances **under the operator's home**.
2. **A refused write rendered as the unchanged item**, which reads as "done".
   `TestEveryButtonReachesItsHandler.test_a_write_the_kernel_refused_says_it_was_refused`.
3. **The probe inherited the serve's 35 s socket** — 70 s inside the heartbeat's doctor budget.
   It now builds its own client at `PROBE_SOCKET_S = 8`.

## What did **not** land, and is the reason this round is open

- **The bot split (prior D-T1)** is undecided. The code shape landed (`_token_from`, `probe`) but
  the precedence did not change: demoting `TELEGRAM_BOT_TOKEN` would change which bot delivers.
- **There is still no conversational agent.** No model call exists in the adapter
  (`grep -niE 'classifier|llm|complete\(|anthropic|openai|gemini'` returns one prose hit, zero
  calls). Free text that is not an answer to a pending question gets one sentence:
  `"Send /help to see what I can do."`
- **T-11's backlog screens** (stage-grouped board, approvals toggle, `window`, `thread`) are unbuilt.

## Owners

Adapter and renderer: the operator's agent, this session. `doctor.py`: same. Nothing here is
committed; a concurrent session owns commits in this tree (the O-2 hazard), and the working tree
is what the next tick imports.