# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

R5 VERDICT: SOUND AS STATED
R5 RANK: 1
R5 REASON: # SECTION E-EVIDENCE (§E-11) measures 384 Chair-only approvals (of 386 total, because G1 Tess is the highest active employee authority) plus 3 vacant departments (executive, pioneer, ops), while # SECTION C-ASK (ASK-5) reports 241 of 249 dispatches refused in the last hour (768 ready stages, oldest 567.8 h). The operational bottleneck is therefore authority limits, empty roster slots, and circuit breakers rather than chat UX, so ASK-5 is sound and ranks #1 ahead of all four surface builds. Before scaling conversation or trajectory UI, the surface must expose approvals.unreachable, slots.vacant, and the hr authority / hr hire intervention verbs (§E-8, §E-11) so the Chair can drain the queue.
R5 IF WRONG: Not wrong — ASK-5 stands as stated; the follow-on question is which approvals.unreachable, slots.vacant, and hr controls the first screen must expose to unblock the 384-item queue.
R1 VERDICT: NOT IN EVIDENCE
R1 RANK: 2
R1 REASON: Porting hermes-agent (91,674 LOC, 1.5 GB, # SECTION E-EVIDENCE §E-1) wholesale into Stack A is unachievable under # SECTION D-LAW (Laws 1, 2, and 10), and §E-1 already locates its concurrency primitives in the platform layer (webhook_coalesce.py, api_server.py, active_lease_io.py) rather than a thread model. Whether its 505-line gateway/channel_directory.py and three sibling gateway/ files can port into adapters/ or require mechanism translation is not in evidence, because §E-1 and # SECTION F-ANALYSIS (§F-8) mark the per-file dependency audit PENDING and explicitly instruct treating it as undecidable. To avoid repeating the twice-named "deviation" (# SECTION A-DELTA §1), the honest substitute is completing that four-file dependency audit first and then either importing zero-B-coupling modules into adapters/ or mapping each named capability 1-to-1 onto Stack A's emp and msg commands (# SECTION C-ASK ASK-1).
R1 IF WRONG: Which of the four named hermes-agent/gateway/ files carry zero Stack-B runtime coupling and can live in adapters/, versus which invariants must map 1-to-1 onto Stack A's emp and msg verbs?
R2 VERDICT: WRONG QUESTION
R2 RANK: 3
R2 REASON: Changing self.pending and _nav_stack from chat: int to tuple[int, int] across six signatures (# SECTION F-ANALYSIS §F-2, §F-4; 0 topic primitives in §E-6) is small plumbing, so the refactor cost is not the blocker — the shared-supergroup one-topic-per-agent shape is wrong. Putting a bot running with the Chair's un-sandboxed key (§E-14) and 85 Chair-mutating verbs (§E-2) into a Telegram supergroup shifts membership, invites, topic permissions, and shared-chat broadcasts (self._send(chat, ...), §F-1) outside kernel enforcement (# SECTION C-ASK ASK-2), while chat-keyed self.pending lets an armed confirm in one topic execute from another (§F-2). One topic per employee (29 employees / 9 HODs, §E-3) also leaves org-wide digests (deliver, §F-4) and Chair-queue ops (§E-11) without a clean home and collapses multiple task/message threads per agent.
R2 IF WRONG: How should the surface isolate multi-agent targeting and parallel threads from org-wide dashboard/ops screens without placing a Chair-privileged bot inside a shared Telegram supergroup?
R3 VERDICT: WRONG QUESTION
R3 RANK: 5
R3 REASON: The kernel exposes 93 MCP tools at ee68821 (92 at 5a16d10, out of 198 commands in # SECTION E-EVIDENCE §E-2), which cannot answer arbitrary "why"/"compare" questions without a model (# SECTION C-ASK ASK-3), and even with tools §E-4a lacks time series, §E-12 returns None (n=0) on cost/rubric (26,210,659 unpriced tokens), and §E-13 rejects 6 read-in-substance commands (rc=4) under --mode ro. The smallest thing that can answer arbitrary questions is a read-only (--mode ro) LLM tool-calling responder over the non-mutating subset of mcp.tools() (after fixing §E-13's mutates=True flags). Because # SECTION D-LAW (Law 2) plus the Chair-key rule (# SECTION C-ASK ASK-3, # SECTION G-LENSES) forbid placing a model inside holon/ or inside the Chair-keyed holon_telegram.py adapter, it must live in a separate, non-Chair-keyed --mode ro adapters/ worker process (obeying Law 10 without waiting on Stack B).
R3 IF WRONG: Where does an isolated, non-Chair-keyed --mode ro LLM worker under adapters/ live to query mcp.tools(), and which kernel read/history gaps (§E-4a, §E-13) must close beneath it?
R4 VERDICT: WRONG QUESTION
R4 RANK: 4
R4 REASON: A windowed snapshot is not a trajectory, and # SECTION E-EVIDENCE (§E-4a) proves a kernel change is required before any dashboard can show a trend because holon/ has 0 time buckets, cycle_time_h_by_stage is one AVG(), and holon metrics has 0 --since/--until flags (while Law 3 in # SECTION D-LAW forbids adapters from reading work.db). Although Kernel.metrics() accepts since/until internally over runs timestamps (§E-4a), the pack never audits the other 15 metric groups (§E-4) or schema to establish whether point-in-time state metrics like backlog (757 ready, §E-4) keep historical snapshots at all, and phone reading UX remains untested on a device (§E-10). That makes scoping kernel history retention and --since/time-bucket queries the real first decision before picking dashboard screens (# SECTION C-ASK ASK-4).
R4 IF WRONG: Which of the 16 metric groups actually retain historical timestamps rather than current-state snapshots like backlog, and what kernel time-bucket or CLI windowing change must land before any dashboard can render a trajectory?
Lenses (# SECTION G-LENSES)
L1 coverage — Finding: Intervene is the #1 blocked capability class, and the phone (not the kernel) lacks it (# SECTION E-EVIDENCE §E-2, §E-4, §E-5, §E-8, §E-11, §E-13; # SECTION F-ANALYSIS §F-7).
Read: On the phone, crippled (13 screens, /status, /board, /approvals, /digest, window, msg inbox/thread); /board caps at 300 rows (status at 400) vs 757–768 ready stages (§E-4, §C-ASK ASK-5), 0 of 16 metric groups render (§E-4), kernel lacks time buckets (§E-4a) and cost/rubric data (n=0, §E-12), 6 reads fail rc=4 under --mode ro (§E-13), and free-text falls into the rejected route menu (§F-3).
Write: On the phone, crippled (only plan approve/reject, msg reply, msg ack out of 85 Chair-mutating and 12 employee-mutating verbs, §E-2, §B-STATE §6).
Intervene: Absent on the phone (0 of 31 Chair-class intervention verbs across hr 8, task 5, lifecycle 5, schedule 5, automation 4, plan 3 [missing grade], incident 1 [waive], §E-8); fully present in the kernel (§F-7).
Configure: Absent on the phone (0 verbs — hr authority, hr set-driver, hr key, schedule, automation, §E-8, §E-14); present in the kernel.
Direct: Crippled/absent on the phone (/msg <id> replies only; 0 --as, 0 employee/HOD picker across 29 employees / 9 HODs, 0 message_thread_id, §E-3, §E-6, §E-7); kernel has emp list/show and msg send/reply/inbox/thread (§C-ASK ASK-1).
Introduce: Absent on the phone (hr hire, hr activate, lifecycle adopt, createForumTopic = 0, §E-6, §E-8); present in the kernel.
Blocking verdict: Missing Intervene (paired with Configure via hr authority / hr hire) most blocks running the org from the phone because 384 Chair-only approvals, 3 vacant departments, and 241/249 refused dispatches (§E-11, §C-ASK ASK-5) cannot be fixed by reading or approving one row at a time — and it is the phone that lacks all of it (§F-7), while Read (trajectory) is additionally blocked by the kernel (§E-4a).
L2 seam — Finding: holon_telegram.py's poll_once / chat: int transport-and-privilege coupling is the wrong seam that adding features will not fix (# SECTION F-ANALYSIS §F-1, §F-2, §F-3, §F-4, §F-6; # SECTION D-LAW Law 2).
Functions touched:
poll_once (§F-1–§F-4, §F-6): does 4 jobs — Chair auth check, chat/update parsing, self.pending + / + callback + _second_tap routing, and free-text route fallback (§F-3).
_send (§F-4 L464, 4 params -> 5th param with thread_id): mixes transport addressing (chat, thread_id) with markdown escaping and keyboard serialization.
_edit (§F-4 L488, 5 params -> 6th param with thread_id): same multi-job bloat.
deliver (§F-4 L527): mixes global digest delivery with per-agent/per-thread routing ("one thread, or a copy per agent?").
_callback (§F-4 L705) & _second_tap (§F-4 L837): couple callback/confirm state directly to raw chat (self.pending[chat], _nav_stack[chat_key], §F-2).
Also render.py's fit() (# SECTION A-DELTA §3 #1): couples keyboard layout to bullet lines, dropping non-nav buttons on prose screens.
The seam that must move first: Separate (chat_id, thread_id, surface_role, target_agent) session/addressing state out of raw chat: int signatures (_send, _edit, deliver, self.pending) AND decouple the Chair-keyed mutation executor (poll_once / _second_tap, §F-1, §E-14) from unprivileged read-only free-text Q&A (§F-3, §C-ASK ASK-3), before threading ASK-2, ASK-3, or ASK-4 through poll_once.
L3 contradiction — Finding: The truncated backlog and unmeasured-metric illusion (# SECTION E-EVIDENCE §E-4, §E-11, §E-12) would cost the operator most to discover from a phone; honest rendering requires explicit denominators, caps, and authority blocks.
Contradictions audited in the pack:
holon doctor (telegram.buttons = error "not running") vs adapter heartbeat 15 s old, 0 errors, live pid, plus systemctl reading "active" over stale Nov-19 code (# SECTION D-LAW, §E-9, §F-5).
§E-4 / §F-ANALYSIS synthesis ("computes trajectory" / "blocked by zero lines") vs §E-4a (0 time buckets, single AVG(), 0 --since/--until flags).
§C-ASK ASK-3 ("named list of what [92 tools] cannot answer") vs §E-2 (counts only: 93 of 198).
§C-ASK ASK-1 ("§E-1 dependency table" and "§F-6 three call sites") vs §E-1/§F-8 (PENDING) and §F-4 (six signatures).
/board (300 cap) / status (400 cap) / first_pass_rate = 1.0 (n=3) / cost_per_verified_result = None (n=0) / rubric_agreement = None (n=0) vs 757–768 ready stages (566.9–567.8 h old), 384 Chair-locked approvals (§E-11), rework_rate = 0.964 (n=112), verify_pass_rate = 0.188 (n=16), and 26,210,659 unpriced tokens (metrics.unpriced ×9) (§E-4, §E-12).
/help promises vs poll_once sending the route menu on plain text (# SECTION B-STATE §2, §F-3), and 5% (§A-DELTA §4) vs 4.0% (8/198, §E-2).
Costliest from a phone & honest rendering: Believing the org is healthy/cheap/manageable from cost_per_verified_result = None, first_pass_rate = 1.0, and a 300-row /board while burning 26.2M unpriced tokens at 96.4% rework behind 384 unapprovable tasks (§E-4, §E-11, §E-12). Honest rendering: display cost_per_verified_result: unmeasured (n=0; 26.2M tokens, 9 unpriced groups), attach (n=...) to every rate (first_pass_rate 1.0 (n=3) beside rework_rate 0.964 (n=112)), banner showing 300 of 757 ready (oldest 566.9 h) and 384 approvals Chair-only (G1 ceiling; 3 depts vacant).
L4 dependency — Finding (# SECTION C-ASK, # SECTION E-EVIDENCE §E-1, §E-4a, §E-11, # SECTION F-ANALYSIS §F-2, §F-4, §F-8, # SECTION G-LENSES):
Dependency graph (with R5 upstream of both branches):
code
Code
download
content_copy
expand_less
[R5: §E-11 Authority/Vacancy Gap] ──┬──> [R1: Hermès audit] ──> [R2: State/Thread/Security shape] ──> [R3: --mode ro Q&A]
│                                                                       ▲
└──> [Kernel §E-4a History/Time-buckets + §E-13 ro reads] ──> [R4] ─────┘
Bottleneck & ranking among R1–R4: Within the four surface asks, R1 (ASK-1) is the bottleneck (Rank 1 of 4; Rank 2 overall behind R5) because it is the cheap, uncompleted audit (§E-1, §F-8) that determines the conversational transport/session architecture; R2 (Rank 2 of 4) consumes R1 and gates every interactive screen/confirm; R4 (Rank 3 of 4) is kernel-gated (§E-4a) for trajectory and metric completeness; R3 (Rank 4 of 4) is the leaf responder consuming R2's thread context and R4/§E-13's read surface.
The R1 answer that makes the cheapest build wrong: If the pending §E-1 dependency audit shows hermes-agent's gateway/channel_directory.py (505 lines) + authz_mixin.py / approval_actor.py / active_lease_io.py form a clean, zero-Stack-B-coupled core (or require B-side session semantics to satisfy the operator's direct-port mandate), then shipping the cheapest build — a quick native Stack-A rewrite inside holon_telegram.py — produces the exact third "deviated" redesign that must be discarded (# SECTION A-DELTA §1, # SECTION C-ASK ASK-1).
Mandatory Refusal
Beside §E-4 vs §E-4a, I refuse and stop relying on four additional pack claims contradicted by the pack's own evidence:
# SECTION F-ANALYSIS synthesis vs §E-4a: The synthesis still asserts "Three of the four asks are not blocked by the kernel" and "ASK-4's trajectory is blocked by zero lines — the 16 metric groups exist and 0 screens read them (E-4)". §E-4a directly refutes this (0 time buckets, single AVG(), 0 --since/--until flags); I reject the synthesis and treat ASK-4 as kernel-blocked.
# SECTION C-ASK ASK-3 vs §E-2: ASK-3 claims §E-2 provides "92 tools, and a named list of what they cannot answer". §E-2 contains counts only (93 MCP tools at ee68821, 92 at 5a16d10), with no named gap list; I stop relying on that premise.
# SECTION C-ASK ASK-1 vs §E-1 / §F-8 / §F-4: ASK-1 claims the pack carries "§E-1 (the hermes audit's dependency table) and §F-6 (the three call sites...)". §E-1 and §F-8 explicitly declare that table PENDING, and §F-4 lists six signatures; I refuse to treat ASK-1 as decidable from this pack.
# SECTION E-EVIDENCE §E-9 / §F-5 (holon doctor telegram.buttons) vs heartbeat: telegram.buttons reports "not running" from systemctl --user is-active alone while the adapter heartbeat is 15 s old with 0 errors and a live pid; I refuse to rely on telegram.buttons as evidence of poller liveness or deployed-code freshness (# SECTION D-LAW).
BOTTLENECK: R5
CHEAPEST WRONG BUILD: Shipping a native Stack-A single-chat switch and a 16-metric single-window snapshot screen on the current kernel — repeating a third "deviation" before §E-1's audit, faking trajectory without §E-4a time buckets, and letting the Chair tap faster over 384 Chair-locked approvals (§E-11).
WHAT I WOULD BUILD FIRST: Fix the holon doctor / running-commit visibility check (§E-9, §D-LAW) and ship an authority-and-vacancy screen exposing the 384 Chair-only approvals, 3 vacant departments, and hr authority/hr hire intervention verbs (§E-8, §E-11) behind two-tap confirm, while executing the pending 4-file hermes-agent/gateway/ dependency audit (§E-1, §F-8).

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Audit Of Holon Planning Pack

75,361  tokens

 User 9:01 PM

# REVIEWER PROMPT — rank the work, name the bottleneck

You are auditing a **planning pack**, not continuing anyone's work. You have no session history.
Everything you need is in the pack; everything in the pack is a **CLAIM TO AUDIT, not ground
truth**. Where the pack asserts something its own tables do not support, say so. Where the pack
asks a question its evidence cannot answer, answer: **not in evidence.**

This pack must be answered **from the pack alone**. Do not search the web, do not assume a
technology that is not named here. If a question needs something outside these sections, that is
the finding.

## The system, in one paragraph

Holon is a two-stack agent operating system. **Stack A** is this repository: a stdlib-only Python
kernel (197 registered commands, 35 groups) with a long-running **Telegram adapter** that puts the
Chair's organisation on a phone. **Stack B** is the operator's separate production runtime;
hermes-agent — the operator's named source for the port they want — lives under Stack B's tree.
Law 10 of the pack's §D-LAW says the two stacks share vocabulary and nothing else, and a finding
about one is never evidence about the other.

The phone currently exposes **8 slash commands out of 198 (4.0%)** and **13 screens**. The
operator's complaint that opened this round: "there is no interactivity, and I have never felt
whole and complete in using this surface area to understand and navigate our aos."

## The five rulings I need

These are not evenly weighted. Answer them in this order and **rank them** — I need to know which
one is the bottleneck, because building the wrong one first is the expensive mistake here.

**R5 — ASK-5: is the bottleneck on this page at all?** §E-11 measures **384 approvals only the Chair
can sign**, a **G1** ceiling on every active employee, **3 departments with unfilled role slots**,
and **241 of 249 dispatches refused in the last hour**. The pack takes no position on whether that
belongs beside the four surface asks. Rule on it, and if it is the bottleneck, say what the surface
should do about it — because a conversational surface over a queue that cannot drain is a faster way
to watch the same blockage.

**R1 — ASK-1: port the code, or port the mechanism?** The operator asked twice for the hermes
multi-agent chat feature to be "ported the code directly" and twice got a redesign, which they
call "deviated". §E-1 measures the source at **91,674 LOC** with a **505-line** channel layer.
Is "port the code" achievable at all, or is the operator asking for something that cannot be done
as stated? If it cannot, **say so plainly and say what the honest substitute is** — and address
the history, because a third redesign is the failure they already named.

**R2 — ASK-2: is one-topic-per-agent the right shape?** The operator chose a supergroup with one
forum topic per agent. §F-2 shows the concrete cost: self.pending is keyed by chat id alone, so
all topics would share one confirmation slot. Is that a day's refactor, or is the shape wrong?
Name the security consequence of a shared group, if there is one.

**R3 — ASK-3: what can "direct answers" physically be?** The operator rejected a menu with
"I want direct responses if I want to know about something." §E-2 says the kernel exposes **92
MCP tools**. Is 92 tools enough to answer arbitrary questions **without a model**? If not, name
the smallest thing that is. Law 2 forbids a model inside holon/ or this adapter — say whether
that law permits the alternative you propose, and where the alternative would have to live.

**R4 — ASK-4: is a windowed snapshot a "trajectory"?** This ask was **corrected before sending**
and the correction is the point. The pack's first draft said the kernel computes trajectory; §E-4a
now shows there are **zero time buckets in the kernel**, cycle_time_h_by_stage is one AVG(), and
holon metrics has no --since/--until. So: is a kernel change required before any dashboard
can show a trend, and if so is that the real first decision? Do not answer the version of this
question the first draft asked.

## The lenses (§G-LENSES) are mandatory, not decorative

Apply all four and report each by name:

- **L1 coverage** — name the capability class whose absence most blocks "run the organisation
from the phone", and whether the kernel or the phone is missing it.
- **L2 seam** — §F-ANALYSIS names six signatures a thread model must enter. Name the one place
this design is wrong in a way that adding the feature will not fix.
- **L3 contradiction** — the pack contains at least four places where a claim and a measurement
disagree. Name the one that would cost the operator most to discover from a phone, and give the
honest rendering.
- **L4 dependency** — draw the dependency graph among R1–R4, name the bottleneck, and state the

**NOTE: the markdown read above is TRUNCATED** (it returned 4955 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.