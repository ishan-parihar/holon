# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

Audit Scope & Observation Basis
Every figure, line reference, and live measurement below is observed only through the tables and verbatim snippets reported in this context pack (no repository files or live commands were run directly). Under the reading contract, pack prose assertions without quoted code or live tool output are audited as claims rather than ground truth.
Executive Verdicts (Summary)
Q1 — Verdict: (a) (Surface B is a different bot for Stack B, one identity per system).
Reason: A Chair-keyed governance adapter running outside every sandbox (# SECTION B-STATE [CODE]) requires deterministic two-tap execution (R4) and strict stack separation (# SECTION D-LAW Law 10), whereas (b) ("a generated-reply loop") invents an unbuilt LLM capability (0 model calls in holon_telegram.py, # SECTION E-EVIDENCE §3 [CODE]) inside a privileged control plane.
Smallest build: Complete D-T1 (demote TELEGRAM_BOT_TOKEN below $HOLON_HOME/telegram.json and stop branding Stack A's dashboard bot as "Holon Conversational") and replace poll_once's static "Send /help to see what I can do." fallback (# SECTION F-ANALYSIS F-2 [CODE]) with deterministic keyword/ID routing for the two kernel-backed intents (# SECTION C-ASK ASK-2): read-only holon query lookup (admitting non-matches) and phone-originated holon msg send behind D-T2 two-tap preview-and-confirm ([✅ Confirm] [✖ Cancel]).
Q2 — Number & Rule: Whether any fixed cap survives live ~/holon subjects is not in evidence (zero [LIVE] subject/body lengths appear in the pack). Derive display limits from Telegram's 4096-character message cap (# SECTION B-STATE / # SECTION F-ANALYSIS F-3 [CODE]) rather than 96/280/2600: remove all three arbitrary caps from _screen_item and paginate post-escape output against 4096; on list screens, allocate per-row characters dynamically as floor((MAX_MESSAGE_CHARS - chrome_chars) / max(1, visible_rows)) (MAX_MESSAGE_CHARS = 3500, MAX_ROWS = 12). Keep the act:show button slot, delete the bare 👁 glyph label (replace all 4 inconsistent call sites with Open or Details), and fix _screen_item so it actually shows full text.
Q3 — Verdict: No, the shipped keys=None -> nav_rows fix (# SECTION F-ANALYSIS F-9) is not right; make keys required (and fix the still-contradictory docstring). Whether a residual caller still ships an empty keyboard (keys=[]) or keys=None in _send (notably /msg in F-8) is not in evidence because holon_telegram.py's 5 _edit call sites, _edit's post-fix body, and _send are not quoted in the pack.
Q4 — Deletion List (11 candidates across 22 verbs):
Unconditional (7): /approvals, /digest, /msg, /board, /status, /help (merged into /start), open:incidents.
Conditional / unquoted-handler check required (4): nav:details, /cancel (once act:answer adds an inline [✖ Cancel] button), nav:refresh (if screen nav buttons re-query on tap), nav:home (if redundant with nav:inbox).
Detailed Audit of Q1–Q4
Q1 — The Second Surface
Why (a) holds and (b) fails (# SECTION D-LAW Law 10, # SECTION B-STATE, # SECTION E-EVIDENCE §1, §3):
Population & basis: Two tokens exist on the host (# SECTION E-EVIDENCE §1 [LIVE], 2026-11-23 07:54 IST): Bot A (@ip_holonc_bot, "Holon Conversational", id 8171621231, in ~/.config/holon/telegram.json) and Bot B (@ip_holon_bot, "Holon AgenticOS", id 8332461139, in ~/.operant/operant.toml, Stack B gateway). Neither bot had a live consumer (getUpdates returned ok, not 409; webhook none; pending 0 [LIVE]).
Stack A (holon_telegram.py, 1,291 lines [CODE]): Contains 0 model calls (grep over holon_telegram.py returns 1 docstring hit, 0 calls, # SECTION E-EVIDENCE §3 [CODE]) and executes holon subprocesses holding the Chair key outside every sandbox (# SECTION B-STATE [CODE]).
(b) is incoherent on a control surface: Adding a free-form generated-reply loop over the same privileged adapter risks violating deterministic state transitions (# SECTION D-LAW Law 4), R4 two-tap confirmation (# SECTION B-STATE), and D-T2 preview+confirm (# SECTION C-ASK), while pretending Stack A contains Stack B (Law 10: "Two stacks, never one system").
Audit gap (not in evidence): What @ip_holon_bot (Stack B) actually executes when running is not in evidence (outside this repo per Law 10, and down at 07:54 IST per §1).
Smallest build to make the phone feel like one product (within Stack A, without a persona or un-gated LLM):
Decide & wire D-T1 (# SECTION A-DELTA, # SECTION C-ASK): Demote TELEGRAM_BOT_TOKEN below $HOLON_HOME/telegram.json and align bot name/bio so Stack A is clearly the deterministic Holon control surface rather than masquerading as "Holon Conversational".
Deterministic free-text router in poll_once (# SECTION F-ANALYSIS F-2, # SECTION C-ASK ASK-2 rows 1–2): Replace the single-sentence fallback ("Send /help to see what I can do.") with a small non-LLM intent router over the two capabilities the kernel already backs: (i) read-only search/lookup across holon lists/items (returning matching rows or admitting "No matching command or item"), and (ii) once D-T2 is approved, draft holon msg send/request targets into the existing [✅ Confirm] [✖ Cancel] two-tap preview (R4). Batch approvals and chat personas (ASK-2 rows 3–4) should not be built on this control surface.
Q2 — The Three Crops (96, 280, 2600) and the 👁 Button
Audit of live instance lengths: Actual character-length distributions (subjects, body lines, intent fields) for tasks/incidents/approvals in ~/holon are not in evidence in the pack. All constants below are [CODE] figures from # SECTION B-STATE, # SECTION E-EVIDENCE §6, and # SECTION F-ANALYSIS F-3/F-6.
What each constant mechanically destroys ([CODE]):
SUBJECT_CHARS = 96 (render.py:193, :727 [CODE]): Word-boundary clips (render.py:333–347) every digest row's subject and re-clips _screen_item's title to the exact same 96 chars. Trailing qualifiers, target systems, error reasons, and entity names past char 96 are destroyed on both the list and item screens — so tapping an item never recovers a truncated title. (Worse, # SECTION E-EVIDENCE §7 [CODE] shows render.py:699 clips small-group incident button labels to 40 chars.)
_LINE_CHARS = 280 (render.py:595, :741, :781, :823 [CODE]): Clips every list row and every single line/paragraph of _screen_item's body ("\n".join(_redact_and_clip(bit, _LINE_CHARS) ...) in F-6). Any single-paragraph intent, stack trace, or field longer than 280 chars loses its tail even when the rest of ITEM_CHARS (2,600) is unused. Moreover, _screen_item defaults body_bits to F_TEXT / F_SUBJECT ("No detail yet." if empty) rather than kernel intent/acceptance (F-6).
ITEM_CHARS = 2600 (render.py:746 [CODE]): Hard-caps head + body + foot at 2,600 pre-escape characters with hardcoded pagination (page=0, pages=1) (F-6), throwing away any multi-line detail beyond ~2,600 chars despite MAX_MESSAGE_CHARS = 3500 (render.py:36) and Telegram's 4096-char cap (F-3) — discarding 4096 - 2600 = 1,496 chars (36.5% of Telegram's cap) and 3500 - 2600 = 900 chars of the adapter's own pre-escape headroom.
Would a person guess 👁, does it open the whole text, and is it worth keeping?
Pack arithmetic error caught (F-5 / ASK-3 / F-10 #3 vs E-EVIDENCE §7): ASK-3 and F-10 #3 claim 👁 is unlabelled in "2 of 3 places", and F-5's heading says "the three buttons" above a 4-row table. # SECTION E-EVIDENCE §7 [CODE] counts the full population of _button(..., "act:show:…") sites in render.py as 4: bare 👁 at :637 and :640 (2 sites), _clip(_row_subject(r), 40) with no 👁 at :699 (1 site), and 👁 Read at :713 (1 site).
Guessable? No. A bare 👁 beside [✅ Approve] [✖ Reject] or [💬 Answer] conveys "seen/watched" or "preview", not "open full item"; :699 just repeats the row title above it; only :713 includes a verb (Read).
Opens the whole text? No (# SECTION F-ANALYSIS F-6, F-7 [CODE]). It re-clips titles to 96, lines to 280, total message to 2600, and omits intent/acceptance, falsifying /help's claim ("that one row in full", # SECTION B-STATE).
Worth keeping? Keep the act:show action slot, discard the bare 👁 label — standardize all 4 call sites on an explicit verb such as Open or Details, and remove the re-crops in _screen_item.
The number & rule it should be derived from:
Anchor number: Telegram's 4096-character wire cap (# SECTION F-ANALYSIS F-3 [CODE]) — or MAX_MESSAGE_CHARS = 3500 only as a temporary pre-escape proxy until render.fit (# SECTION A-DELTA K-3) measures post-MarkdownV2-escape length directly against 4096.
Rule (Item screen): Delete SUBJECT_CHARS (96), _LINE_CHARS (280), and ITEM_CHARS (2600) inside _screen_item. Render full title + full body/intent and split/paginate across item pages only when post-escape output exceeds 4096 (assuming ~150 chars chrome for header/footer/ID, a single page carries up to ~3,946 escaped chars — or ~3,350 pre-escape chars under the 3500 proxy — with multi-page continuation if longer).
Rule (Digest / list screen): Replace fixed 96/280 row caps with a dynamic budget per visible row:
row_cap = floor((MAX_MESSAGE_CHARS - header_footer_chars) / max(1, len(visible_rows))).
Arithmetic check from [CODE] constants (MAX_MESSAGE_CHARS = 3500, MAX_ROWS = 12, assuming ~200 chars chrome): a full 12-row page yields floor(3300 / 12) = 275 chars/row (~2.9× 96), while a 4-row page yields 825 chars/row without losing a single full-width line to an arbitrary 96-char ceiling.
Q3 — _edit's Destructive Default (# SECTION F-ANALYSIS F-9)
Is the shipped fix right? No.
Silently converting keys=None to _nav_rows() still destroys context-specific keyboards (e.g., turning a [✅ Confirm] [✖ Cancel] or [✅ Approve] [✖ Reject] prompt into generic nav buttons if a caller omits keys), masking bugs instead of preventing them. The right fix is to make keys a required parameter (no default) and use an explicit named constant (e.g., CLEAR_KEYBOARD = []) when clearing is intended.
Even in the post-fix snippet quoted in # SECTION F-ANALYSIS F-9 ([CODE]), line 1 of _edit's docstring still says `keys=None` leaves its keyboard alone. right above a paragraph contradicting it.
Is there a residual caller that ships an empty keyboard by accident?
Not in evidence for _edit / _send generally: F-9 asserts "All five call sites pass a keyboard explicitly", and # SECTION E-EVIDENCE §5 [REPRO] verifies 7 tap flows keep their keyboards (👁, Incidents, People, Answer, Approve 1st, Approve 2nd, Cancel). However, the pack does not quote the 5 _edit call sites, _edit's post-fix body, _send's handling of keys=None, or [REPRO] wire results for act:reject, open:incidents, nav:back, nav:refresh, nav:details, nav:home, nav:inbox, nav:approvals, nav:health, refused writes (# SECTION A-DELTA Defect #2), or _KernelDown (T-7).
Notable unverified suspect in the pack (F-8): In # SECTION F-ANALYSIS F-8 ("Before"), /msg set body, keys = ..., None. F-8's "After" says both /msg and typed answers go through _render.human(), without quoting whether /msg was changed from keys=None or how _send handles keys=None.
Q4 — What to Delete (22 Distinct Verbs Audited)
Population: 22 verbs (8 slash + 9 nav + 4 row actions + 1 group action) enumerated in # SECTION B-STATE and # SECTION E-EVIDENCE §3 [CODE].
Delete — zero lost working capability (7):
/approvals — exact duplicate of nav:approvals (B-STATE, E-EVIDENCE §5).
/digest — exact duplicate of nav:inbox (B-STATE, E-EVIDENCE §5).
/msg — runs holon msg reply <id> <text> (B-STATE, F-8), forcing raw ID entry on a phone when act:answer already replies in two taps without typing an ID. (Does not originate new messages; that is unbuilt msg send / T-9.)
/board — advertises T-11's stage-grouped board (B-STATE), which # SECTION A-DELTA confirms is unbuilt (exact fallback output is not in evidence).
/status — overlaps nav:home / nav:health (B-STATE vs E-EVIDENCE §3; exact diff between home, health, and /status outputs is not in evidence).
/help — merge into /start (Telegram requires /start; maintaining two static intro commands is redundant once poll_once's fallback points to /start or shows the menu directly).
open:incidents — introduces a 4th verb prefix (open:) for the single incidents screen already served by nav:incidents (E-EVIDENCE §3 lists 1 incidents screen; whether open:incidents carries a filter not handled by nav:incidents is not in evidence).
Delete conditionally pending unquoted-handler inspection (not in evidence) (4):
8. nav:details — no details screen exists among the 7 screens (home, inbox, incidents, approvals, item, people, health in B-STATE/E-EVIDENCE §3); handler not in evidence.
9. /cancel — redundant once act:answer's input prompt includes an inline [✖ Cancel] button matching the confirm prompt (A-DELTA T-1, E-EVIDENCE §5; whether act:answer currently renders one is not in evidence).
10. nav:refresh — redundant if tapping the active screen button (nav:inbox, etc.) re-fetches from holon (handler not in evidence).
11. nav:home — if home merely duplicates inbox (screen body of home is not in evidence; E-EVIDENCE §5 shows inbox is *Notes digest*).
Keep (11): /start, nav:inbox, nav:approvals, nav:incidents, nav:people, nav:health, nav:back, act:approve, act:reject, act:show (fixed + relabelled), act:answer.
Audit of Pack Claims (# SECTION F-ANALYSIS F-10 & Cross-Section Discrepancies)
# / Source	Pack claim	Audit verdict	Notes
F-10 #1 (E-EVIDENCE §3)	0 model calls	Verified for holon_telegram.py [CODE]	grep ran on holon_telegram.py (1,291 lines); render.py reported pure (F-1), full source not quoted.
F-10 #2 (F-2)	Free text gets 1 sentence	Verified [CODE]	Holds for unmatched free text (poll_once else branch); pending answers go to _second_tap.
F-10 #3, ASK-3, F-5 heading	👁 unlabelled in 2 of 3 places	Contradicted by pack [CODE]	E-EVIDENCE §7 and F-5's own table prove 4 act:show: sites (2 bare 👁, 1 clipped subject 40, 1 👁 Read).
F-10 #4 (F-6)	Item screen re-crops to 96	Verified [CODE]	_screen_item clips title at 96, lines at 280, body at 2600; falsifies B-STATE's "in full".
F-10 #5 (F-9)	_edit default fixed; 5 callers explicit	Unverified / fix flawed	5 call sites, _edit post-fix body, and _send are unquoted (not in evidence); quoted docstring still contradicts the body.
F-10 #6 (F-8, E-EVIDENCE §4)	JSON paths closed	Verified for 3 paths [REPRO]	act:show, /msg, typed answer verified; exhaustiveness over unquoted commands (/board, /status, error paths) not in evidence.
F-10 #7 (E-EVIDENCE §1)	Both bots have no consumer now	Verified at 07:54 IST [LIVE]	Bounded to 2026-11-23 07:54 IST; why service stopped is explicitly not in evidence (§9).
B-STATE vs F-5	Button named Reply in /help	Stale doc [CODE]	F-5 (render.py:639–640) renders 💬 Answer, not Reply.
Six Lenses (# SECTION G-LENSES)
Lens 1 — the vocabulary census
Finding: A complete string count across render.py (800+ lines) and holon_telegram.py (1,291 lines) is not in evidence, and within the pack's quoted subset the surface breaks comprehension for non-kernel readers on bare 👁 (render.py:637, 640), raw IDs (Confirm: approve tsk\_01M5…, Sent (msg_2).), and governance jargon ("a body that asked").
Evidence: Partial quoted vocabulary in # SECTION B-STATE (/help table), # SECTION E-EVIDENCE §4, §5, §7 [CODE]/[REPRO], # SECTION F-ANALYSIS F-2, F-5, F-6 (render.py:637, 640, 699, 713): observed button labels (✅ Confirm, ✖ Cancel, ✅ Approve, ✖ Reject, 👁 [×2], <subject:40>, 👁 Read, 💬 Answer / mismatched doc Reply, Incidents, People, _back_row), observed headings/messages (*Notes digest*, Incidents · 1 incident, This organisation is brand new, Confirm: approve tsk\_01M5…, Cancelled., No detail yet., 🆔 <short_id>, Sent (msg_1)., Sent (msg_2)., "Nothing needs you.", "3 days ago", "Send /help to see what I can do."). A non-kernel reader interprets bare 👁 next to Approve/Reject as "mark read / watch" rather than "open details", tsk_01M5…/msg_2 as internal debug error strings, and "a body" (D-LAW Law 7) as a person or message text rather than an organizational committee/unit.
What would change your mind: Full extraction of all string literals in render.py and holon_telegram.py showing explicit verb labels on all act:show buttons and human titles/target names replacing raw tsk_/msg_ IDs and "body".
Lens 2 — the missing-verb test
Finding: Six of the seven tasks fail on the phone today — only kernel-down differentiation has landed in working-tree code (and remains silent while the live consumer is stopped).
Ask a question about the org in own words: No — free text hits "Send /help to see what I can do." (F-2 [CODE], 0 model calls E-EVIDENCE §3); smallest addition is deterministic keyword routing to read-only holon queries (admitting non-matches).
Find one specific thing by name: No — none of the 22 verbs searches (E-EVIDENCE §3 [CODE]); smallest addition is substring filtering over holon task list / incidents via /find <term> or free-text fallback.
See the whole text of a cropped item: No — _screen_item re-clips titles to 96, lines to 280, body to 2600, and omits intent (F-6 [CODE]); smallest addition is removing those three caps in _screen_item and paginating at 4096.
Act on more than one item at once: No — all 4 act:* verbs take one <rid> (E-EVIDENCE §3, C-ASK ASK-2); smallest addition (if ever desired) is a multi-item filter preview + two-tap confirm, though batch approvals lack a rule for "top".
Undo something just done: No — E-EVIDENCE §3 ([CODE]) has no undo/reopen verb, Work._set forbids leaving terminal states (D-LAW Law 4), and whether any Telegram verb exposes Work.replan (failed -> open) is not in evidence; smallest addition is a Reopen action calling holon replan behind two-tap confirmation where Law 4 permits.
Distinguish "nothing needs you" from "kernel is unreachable": Yes in working-tree code (A-DELTA T-7), No when stale/stopped — _KernelDown + Bot._k renders absence("kernel_down"), though its exact prose is not quoted in the pack and the live daemon was stopped at 07:54 IST (E-EVIDENCE §1, §8 [LIVE]).
Know which bot they are talking to and why another exists: No — /start and /help never explain Stack A vs Stack B (D-T1 pending in A-DELTA/C-ASK), while probe --json (T-4) reports getMe only to doctor; smallest addition is finishing D-T1 plus a one-line scope banner in /start (and renaming @ip_holonc_bot).
Evidence: # SECTION A-DELTA (T-4, T-7, C2), # SECTION D-LAW (Law 4), # SECTION E-EVIDENCE (§1, §3, §8), # SECTION F-ANALYSIS (F-2, F-6).
What would change your mind: Working-tree tests showing a search/batch/undo handler inside holon_telegram.py or live consumer logs showing absence("kernel_down") delivered on the wire.
Lens 3 — the crop audit
Finding: Which specific live ~/holon records are damaged by 96, 280, and 2600 is not in evidence, while in [CODE] all three caps permanently destroy content with no recovery path because _screen_item re-applies 96 and 280, truncates at 2600, and hides behind an unlabelled 👁 on half its call sites.
Evidence: # SECTION E-EVIDENCE §6, §7, §9 ([CODE]) and # SECTION F-ANALYSIS F-3 through F-7 ([CODE]): 96 (render.py:193, :727) and 40 (render.py:699) destroy subject suffixes identically on list and item screens; 280 (render.py:595, :741, :781, :823) destroys single-line detail paragraphs even below ITEM_CHARS; 2600 (render.py:746) truncates multi-line bodies at (0, 1) pagination. act:show is bare 👁 at 2 of 4 sites (:637, :640), a repeated 40-char subject at 1 (:699), and 👁 Read at 1 (:713) — failing to tell a reader it restores hidden text (which it does not).
What would change your mind: A [LIVE] distribution of subject/body lengths from ~/holon showing max length
≤
96
≤96
and _screen_item code bypassing SUBJECT_CHARS/_LINE_CHARS to paginate full intent at 4096.
Lens 4 — the two-surface test
Finding: Surface A can be documented directly from the code as a deterministic holon governance dashboard, whereas Surface B cannot be written for this repository without inventing an unbuilt feature (0 model calls), and what Stack B's separate bot (@ip_holon_bot) runs is not in evidence.
README sentence — Surface A: Surface A (adapters/telegram/holon_telegram.py) is a deterministic Chair-keyed control dashboard for the holon kernel that renders digests, queues, incidents, and item views and runs two-tap approvals, rejections, and question replies.
README sentence — Surface B: Not writeable without inventing a feature: this adapter has zero model calls (unmatched text replies "Send /help to see what I can do."), while the second token on the host (@ip_holon_bot, "Holon AgenticOS") belongs to separate Stack B (~/.operant/operant.toml), has no live consumer, and has no behaviour in evidence here.
Evidence: # SECTION B-STATE, # SECTION D-LAW (Law 10), # SECTION E-EVIDENCE (§1 [LIVE], §3 [CODE]), # SECTION F-ANALYSIS (F-2 [CODE]).
What would change your mind: Code in adapters/telegram/ invoking a model or intent-parser endpoint, or an explicit cross-stack specification bringing Stack B's bot behaviour into evidence.
Lens 5 — the stale-code test
Finding: Because Python caches imported modules in the long-poll serve while Holon.run and the heartbeat timer read disk on every tick, resident in-memory code skew under a live heartbeat, resident-vs-subprocess skew, external token hijack, and stale Telegram button payloads are uncatchable by doctor.
Evidence: # SECTION A-DELTA (T-0, T-4, K-1, Defect #1, Owners), # SECTION D-LAW (Verification law), # SECTION E-EVIDENCE (§1, §2, §8 [LIVE]+[CODE]), # SECTION F-ANALYSIS (F-8):
Edits saved after serve startup (as at 07:24 vs 07:29/07:34, E-EVIDENCE §2): doctor (T-4) checks heartbeat age and 409/poller liveness (§8), which caught the pre-_beat serve via missing telegram-heartbeat — uncatchable once a post-07:29 serve is running and updating _beat every 25 s after newer edits hit disk.
Resident adapter vs freshly spawned holon subprocess (F-8, D-LAW): Every Holon.run spawns sys.executable -m holon, so an older in-memory holon_telegram.py/render.py can run against uncommitted holon/ edits (and vice versa across concurrent sessions, A-DELTA Owners) — uncatchable by doctor.
Wrong token / external consumer (B-STATE, E-EVIDENCE §1, A-DELTA Defect #1, D-T1): doctor catches missing tokens, unauthorized fallback leaks (Defect #1 fix), and ok-vs-409 status (T-0, T-4, K-1); whether an external checkout/process holding TELEGRAM_BOT_TOKEN creates 409 while matching token identity is partially visible (409 without PID/checkout check is not in evidence as checked by doctor).
Legacy inline buttons in Telegram chat history (pre-T-8 callback_data payloads): Old messages on Telegram servers invoke new disk handlers — uncatchable by doctor.
What would change your mind: Adding a loaded-module hash / git-tree mtime check to probe --json (and restarting the serve unit on mismatch or via file watcher) plus verifying running PID/checkout ownership on 409.
Lens 6 — the subtraction test
Finding: Removing 7 clearly redundant or unbuilt verbs (/approvals, /digest, /msg, /board, /status, /help merged into /start, open:incidents) costs zero working phone capability, with 4 more (nav:details, /cancel, nav:refresh, nav:home) removable once their unquoted handlers are checked.
Evidence (all 22 verbs from # SECTION B-STATE and # SECTION E-EVIDENCE §3 [CODE]):
Slash (8): /approvals -> 0 loss (exact dup of nav:approvals); /digest -> 0 loss (exact dup of nav:inbox); /msg -> 0 loss (ID-based reply dup of act:answer, F-8); /board -> 0 loss (T-11 screen unbuilt, A-DELTA; exact fallback output not in evidence); /status -> 0 loss (overlaps nav:home/nav:health, exact diff not in evidence); /help -> 0 loss if merged into /start; /start -> keep (Telegram entry point); /cancel -> 0 loss once act:answer adds an inline [✖ Cancel] button (otherwise keep for pending text input).
Nav (9): nav:inbox, nav:approvals, nav:incidents, nav:back -> keep (core queues + item back button F-6); nav:people -> keep if dept drilldown (T-5) is used (currently shows "This organisation is brand new" in §5); nav:health -> keep unless merged with nav:home (handler not in evidence); nav:home -> candidate cut if identical to nav:inbox (screen content not in evidence); nav:details -> candidate cut (no details screen in the 7 screens; handler not in evidence); nav:refresh -> candidate cut if active tab buttons re-query (handler not in evidence).
Row actions (4): act:approve, act:reject, act:show (fixed/relabelled), act:answer -> keep all 4 (each is the sole UI path for its action).
Group action (1): open:incidents -> 0 loss (duplicates nav:incidents for the single incidents screen; group-filter behaviour not in evidence).
What would change your mind: Quoted handlers from holon_telegram.py demonstrating a distinct screen for nav:details or nav:home, a working T-11 stage-grouped /board renderer, or a distinct group-scoped view behind open:incidents.

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Auditing Telegram Bot Surface Design

58,072  tokens

 User 8:40 AM

# Prompt for the reviewer

A Telegram surface that carries an organization's work to its operator's phone. It renders one
digest and answers taps. The operator, who built it, says it is not working as a conversation.

Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth. Where the pack does not carry the
evidence for a conclusion, say **not in evidence**.

## What you are auditing

One repository, one adapter, one bot. It has eight slash commands, nine navigation destinations,
four row actions and seven screens. **It calls no model anywhere.** Free text that is not an answer
to a pending question gets exactly one sentence back.

The operator's three complaints, verbatim:

1. "There are supposed to be two surface areas, but I can only see the dashboard one within the
conversational bot token, and no conversational agent capabilities."
1. "Clicking any button, removes the entire dialogue, and throws a log like: {"work": {"id": "tsk_01M82XY…", …}}."
1. "The items on the list are not understandable… the lines are cropped at a hard-cap, why?"

The second is already diagnosed in E-EVIDENCE §2 and closed by a fix in F-ANALYSIS F-8. The third
has a proposed answer in C-ASK ASK-3. The first is the open question, and it is the one this round
is for.

## The four questions

**Q1 — the second surface.** Two readings are possible and they are not the same design:

- (a) surface B is a different bot, belonging to a different system, and the operator is
entitled to one identity per system — a boundary and a decision, not a build;
- (b) surface B is a mode of this bot: a generated-reply loop over the same screens.

Decide which is coherent for a phone that is a control surface, and say why the other is not.
Then give the smallest thing that makes the phone feel like one product rather than two.

Note what "conversational" could mean here, because the pack does not settle it: answering a
question about the organisation, originating work, batching a decision, or simply being a
persona. The code supports the first two and not the last two, and C-ASK Q2 lists what each
would need.

**Q2 — what "conversational" would mean, and what "not understandable" means mechanically.** Take the three crops (96, 280, 2600) and
name the content they destroy on this instance. Then say whether the escape hatch — a button
labelled with an eye — is one a person would guess, and whether what it opens is actually the
whole text. If the design is wrong, name the number it should be derived from and the rule.

**Q3 — the destructive default.** _edit is the one function every tap goes through. It takes
keys=None as a default and its docstring says that "leaves its keyboard alone". Telegram has no
such state: a payload without reply_markup removes the buttons. The pack (F-ANALYSIS F-9)
explains it and gives the fix that shipped. Say whether the fix is right, and whether there is a
caller left that ships an empty keyboard by accident.

**Q4 — what to delete.** The surface has 22 distinct verbs — 8 slash, 9 nav, 4 row actions, 1 group action. Name the ones whose removal costs nothing.

## What a good answer looks like

- **A verdict on Q1's (a) vs (b)**, with the reason in one sentence and the smallest build named
in the next.
- **A number for Q2** — either the cap that would survive a real subject on this instance, or a
rule that derives it — plus whether the eye button is worth keeping.
- **A yes/no on Q3** plus any residual caller.
- **A deletion list for Q4.**

Rules for every figure: name its population, its basis and its evidence class. If you are reasoning
about a table you only see in this pack, say so. A finding that rests on a claim you could not
check is not a finding.

--- PACK (inline) ---

# CONTEXT PACK — context-pack-2026-11-23-telegram-conversational-delta

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: # SECTION <NAME> or # FILE: <path> (lines a,b). A finding that rests on a figure
must name its anchor and keep the figure's evidence class ([LIVE], [CERT], [IN-SAMPLE],
[PRIOR], [UNCONFIRMED]). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.

# SECTION A-DELTA

# FILE: research/audits/context-pack-2026-11-23-telegram-conversational-delta/A-DELTA.md (lines 1,61)

# A-DELTA — what changed since the 2026-11-23 telegram-surface round

Th

**NOTE: the markdown read above is TRUNCATED** (it returned 4965 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.