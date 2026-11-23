# VERIFICATION — the reply's findings, checked against the current bytes

The reviewer's reply (`RESPONSE.md`, 24,987 B, received 09:0x IST from AI Studio page 96,
`gemini-4-hydrogen/xhigh`) audited the pack against the pack. This sheet records what the
**current tree** says about each claim. Every row keeps its own verdict: *their finding,
verified*, *my finding, prompted by theirs*, and *unknown / not in evidence* are never merged.

## Subject check (that the reply is about this system)

Peer-term hits in the reply: `holon_telegram.py` (a stack-A file), `ip_holonc_bot`,
`ip_holon_bot`, `SUBJECT_CHARS`, `_LINE_CHARS`, `act:show`, `nav:people`, `open:incidents`,
`MAX_MESSAGE_CHARS`, `Holon Conversational`, `Holon AgenticOS`. **Subject confirmed on both the
pack and the reply.**

## Q1 — the second surface

| claim | verdict | what the tree says |
|---|---|---|
| (a) is coherent, (b) is not | **their finding, verified — but the reasoning needs one correction** | The count is right: `grep -niE 'classifier\|llm\|complete(\|anthropic\|openai\|gemini'` over `holon_telegram.py` returns one prose hit and **zero calls**. But the reviewer read that as "adding a generated-reply loop risks violating deterministic state" — the stronger and more honest reason is **law 2**: `holon/` names no harness, so this adapter cannot import the kernel, and a model surface in it would be a second, unbound vocabulary. Adopt (a) on law grounds, not on the reviewer's. |
| smallest build: "deterministic keyword/ID routing" | **my finding, prompted by theirs — and it is already the direction** | `poll_once`'s fallback (`Send /help to see what I can do.`) is one sentence. Routing a finite, hand-written set of phrasings to the screens is honest — it is what T-11's backlog screens are. A free-text parser that quietly guesses would be the defect this repo already names elsewhere: "a silent substitution is exactly how a wrong default survives this long". |
| "stop branding Stack A's dashboard bot as 'Holon Conversational'" | **their finding, verified** | `getMe` reports `first_name: "Holon Conversational"` for `@ip_holonc_bot`, and that is a **BotFather** string on the account, not a value in this repo. It cannot be fixed in code; it is one BotFather rename, which is why it was never in D-T1's build. |

## Q2 — the crop

| claim | verdict | what the tree says |
|---|---|---|
| no `[LIVE]` subject/body lengths in the pack — "not in evidence" | **their finding, verified, and a real pack defect** | The pack measured the *caps* (96/280/2600, `[CODE]`) and never the *content* they bite. Corrected below with the operator's own item. |
| derive the limits from Telegram's 4096 cap, not 96/280/2600 | **their finding, verified** | Now done: the item screen no longer crops its title to `SUBJECT_CHARS`, no longer clips its body to `_LINE_CHARS`, and `_edit` **sends** an over-long item (which runs it through `fit()`, cutting on a line boundary and repeating the nav) rather than truncating it. The last truncation hiding place is closed. |
| per-row dynamic allocation on list screens | **my finding, prompted by theirs — NOT done** | The list-row clip is still `SUBJECT_CHARS`/`_LINE_CHARS`. The reviewer's formula needs a `chrome_chars` term this renderer does not measure, and a screen that grows its rows changes the budget per row every time it pages. Open row. |
| replace the four `👁` labels with one word | **their finding, verified** | Done: all four `_button(..., "act:show:…")` sites now read `👁 Open`. |
| "keep the `act:show` button slot" | **their finding, verified** | Kept. |

## Q3 — the destructive default

| claim | verdict | what the tree says |
|---|---|---|
| the shipped `keys=None → nav_rows` fix "is not right"; make `keys` **required** | **their finding, verified** | Done. `_edit` now requires the keyboard, and `tests/test_telegram_surface.py::TheDialogueSurvivesEveryTap.test_the_keyboard_argument_cannot_be_forgotten` fails with `TypeError` on a caller that omits it. Redirecting a default was a workaround for a default that should not exist — the reviewer named the actual defect. |
| "and fix the still-contradictory docstring" | **their finding, verified** | The docstring now says the parameter is required and why; `measure_delta.py` asserts it no longer contains the words "leaves its keyboard alone". |
| residual empty keyboard in `_send` / `keys=[]` | **their finding — and in their own words, not in evidence; now measured** | All 5 `_edit` call sites pass a keyboard. Every `_send` call passes either explicit keys, `_render._nav_rows()`, or `None` — and `_send` with `keys=None` is a **new message**, which Telegram does *not* strip a keyboard from (it creates its own). So no residual path. See the round's §E row. |

## Q4 — the deletion list

Settled **mechanically**, not by reading: every screen name was run through `_screen_inner` with
the same fixture rows and the outputs compared byte for byte. Two rows below were first written
from a read of the source and were **wrong**; they are corrected here with the measurement that
refuted them.

| claim | verdict | what the tree says |
|---|---|---|
| `/digest` == `nav:inbox` | **their finding, verified** | `_screen_inner("digest")` and `("inbox")` are one branch, `return render_digest(...)`. Byte-identical in the run. |
| `/approvals` == `nav:approvals` | **their finding, verified** | Both reach the `name == "approvals"` branch. Byte-identical in the run. |
| `/status` is a fourth route to `nav:home` | **REFUTED — by me, against my own first draft of this sheet** | `_screen("status")` has its own branch producing `Holon · 3 open · 1 waiting · 0 failed` / `Ready: 2 plan`; `nav:home` produces `Teams · 0` / `Needs you · 1` / `Last heartbeat`. Different content. They are not duplicates. |
| `nav:details` and `nav:refresh` duplicate Home | **their finding, and the real defect underneath it — FIXED** | Measured first: both returned the Home screen. Cause: **two handlers for one name** — an early `if name in ("refresh", "details")` that re-rendered Home, and a later pair that did the real work and was unreachable. Fixed by deleting the shadow. `[Refresh]` now re-renders the screen you are on; `[Details]` prints the recorded failure. Guard: `test_refresh_re_renders_where_you_are_and_details_says_what_failed`. |
| `/help` merged into `/start` | **their finding, verified — already done** | `if cmd in ("/start", "/help")` is one branch. The deletion they asked for exists. |
| `/msg` unconditional deletion | **REJECTED** | `/msg <id> <text>` is the only verb that answers a body's question without first opening the body and pressing [💬 Answer]. It is the surface's one existing write path. Deleting it removes the only thing on the phone that talks back. |
| `/board` unconditional deletion | **REJECTED** | `/board` reaches `task list --stages --status ready` and renders `Ready now` / `• [plan] Ready work (emp:1)` — a **stage-labelled flat list**, not the stage-grouped board I first called it. It is still distinct from `nav:home` (counts) and `nav:incidents` (groups). |
| `open:incidents` duplicates `nav:incidents` | **REJECTED** | `nav:incidents` renders the **grouped** screen; `open:incidents:<class>` renders one **failure class**, a filtered subset. Different populations (`render.py:680-699`). |
| `nav:people`, `nav:health` keep | **their finding, verified** | `people` renders departments; `health` runs `doctor` and renders findings. Both distinct in the run. |
| `/cancel` redundant once `act:answer` carries an inline `[✖ Cancel]` | **my finding, prompted by theirs — NOT done** | Open row, and a good one: an inline cancel beside a pending prompt beats a typed one. |

### The corrected count

| | count |
|---|---|
| distinct screens after the fix | 7 + `status` + `board` = 9 renderable names, plus `back`/`refresh`/`details` as navigation |
| byte-identical pairs remaining | **0** (was 2: `inbox`/`digest`, and `details`/`refresh`/`home` before the shadow fix) |
| verbs whose removal costs nothing | `/digest` and `/approvals` as *slash* aliases only — the **screens** stay, reachable from the nav |

That last row is the honest version of the reviewer's list: the redundancy is in the **slash
aliases**, not in the destinations. A reader with the nav row never types a command.

## What the reviewer's pack exposed about the pack

Two, both real:

1. **"zero `[LIVE]` subject/body lengths appear in the pack"** — E-EVIDENCE measured caps, not
   content. The reviewer said "not in evidence" and refused to name a number. That was correct.
   Fixed after the round by rendering the operator's actual item (485 characters, one message).
2. **The four-vs-three button count** — caught by cross-checking A-DELTA's "one row per call site"
   against C-ASK's "two of three". The reviewer did not find this; the rounding check did.

## Net adopted

- **`_edit`'s keyboard parameter is required** (Q3). A defaulted destructive argument is gone.
- **The item screen no longer crops.** Its title is not clipped to 96, its body is not clipped to
  280, and an item too long to edit is **sent** through `fit()` instead of truncated (Q2).
- **All four Open buttons read `👁 Open`** (Q2).
- **Two handlers for `refresh` and `details` collapsed to one each** (Q4, prompted by their
  "handler not in evidence" hedge). `[Refresh]` re-renders the screen you are on; `[Details]`
  prints the recorded failure. This was the reviewer's sharpest catch and their own hedge hid it.
- The byte-identical slash aliases are recorded as the redundancy class, with the reason `/msg`,
  `/board` and `open:incidents` survive it.

## Net rejected, with reasons

- `/msg`, `/board`, `open:incidents` — deletion (Q4).
- Per-row dynamic allocation — cannot derive `chrome_chars` without a measurement this renderer
  does not have (Q2).
- Any generated-reply loop — law 2, and the reviewer's own reason is weaker than the law's.

## Net not in evidence, and what would close it

- Whether a 96-character **list** subject is defensible on the operator's actual device. That is a
  phone reading, not a code reading. The item screen no longer crops; the list still does.