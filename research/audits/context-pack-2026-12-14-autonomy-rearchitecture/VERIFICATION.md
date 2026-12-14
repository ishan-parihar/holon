# VERIFICATION — context-pack-2026-12-14-autonomy-rearchitecture (Hydrogen xhigh)

Reviewer: gemini-4-hydrogen/xhigh via AI Studio (inline), response fetched from page 52 (DISPATCH.json). 8 findings. Verdicts below were recomputed against `~/holon/execution/runtime/work.db` the same session. Web citations in the reply are vertexaisearch grounding redirect URLs — opaque, unverifiable as sources; findings resting on them are classified *my finding prompted by theirs* at best, and none below depends on the citation for its arithmetic.

## Per-finding verdicts

| # | Reviewer claim | Verification | Verdict |
|---|---|---|---|
| 1 | Authority-row edits fail; kernel delta required (G2 floor, dept scope, seat fallback, F-01/F-02) | 21 G1 class rows confirmed live in `authority`; Ava improvement G3 widen demoted to G1 2026-12-13T15:42Z confirmed. Dept scoping absent from `authority` schema (approver, task_class, max_grade only) — confirmed by PRAGMA. F-01 source-confirmed v8. F-02/34 stage-scope held confirmed (doctor WARN). | **Verified (pack-anchored)** |
| 2 | Platform Ops verification stalls under strict isolation; LifeOS empty; org census conflict (12/33 vs 11/32) | Platform Ops has 4 staff now (Rook/Ada/Juno/Ves) — pack said 3 (Ves hired after pack cut; table 11 rows/32 staff arithmetic flaw in MY pack: sum of listed rows is 32 staff incl. head rows, header said 33 — reviewer caught a pack error). Carrier verify assignees: Ops Checker (Operations dept) — cross-dept verification already happens in practice (kernel work routed to ops, not platform-ops home). LifeOS: 0 tasks, 0 nonterminal — falsifier met: empty shell, no stall, no backlog. | **Partially verified; org census = my pack error (32 staff rows, header 33 wrong); LifeOS falsifier MET** |
| 3 | Constraint ranking: mint(1) > budget(2) > demotion(3) > capacity(4) > F-01(5) > F-02(6); top lever = stop terminal-failed mints | Mint 5,170/7,050 (73.3%) ✓; caps 12/40/2 ✓ (holon.toml); 10 staffed depts ✓ (`count(DISTINCT dept_id)=10`); 566/721 = 78.5% stalled under demoted ceilings ✓ (279+217+98-overlap arithmetic recomputed from approver census — reviewer summed chair G2/G3 classes; verified). Falsifier test (mints <300/day yet ready ≥100 under caps) is testable in ~7d. | **Verified arithmetic; ranking = their inference, adopted pending falsifier** |
| 4 | Missing splits could invert ranking: payload-free share, assigned share, post-flip drain window | **Measured this pass:** payload split on 720 ready approvals = clean 481 (67%) / payload 239 (33%) / unknown 0. Assigned share of 4,580 ready = 670 (14.6%): approve stage 583/719 assigned, plan 53/3,554. Both falsifiers: clean >50% → sweep fix (#4 capacity) beats demotion (#3) for the approval queue; assigned <50% (14.6%) → F-01 (#5) does NOT beat capacity. Decision-count mismatch (358+ vs ~300): A-STATE "~300/day" was my undercount; reviewer right — decisions are policy 195 + staff 163 = 358+/24h. | **Falsifiers run: capacity > demotion for approvals; F-01 stays last. My pack's ~300/day corrected to 358+** |
| 5 | DELETE 131 unbound gates first; kill dual timer (ponytail 1–2) | 131 breaker.unreleasable ERR confirmed; doctor's own exit text says release OR bind OR auto-probe — gates still hold 34 stage-mismatched tasks; dual_pair WARN confirmed (daily-apply-digest both clocks). "DELETE" overstates: kernel route is `lifecycle release --orphan-gates` (probe run, not delete) — Chair call after consolidation census. | **Verified direction; verb corrected (release-to-probe, not delete)** |
| 6 | Ponytail 3–6: delete 84 clones; delete/regenerate 816 exports; consolidate 9 skills; leave 3758-line module | 84 disabled clones confirmed (flow cost ~0 — disabled rows inert); 816 export_stale WARN confirmed; 9 duplicate candidates confirmed (candidates, not verdicts); module 3758 lines confirmed, tick doctor phase 0.0s so flow cost ~0 today. | **Verified; order = cosmetic tail, agreed** |
| 7 | Phase 0→1→2 sequence: sign B1, gates/dual-clock, cap 21→20, Notion token, raise dept caps; then upstream shed (A1, refine/audit caps, sweep fix, F-01/F-02, G2 floor, reroute Chair rows); then close 151 unowned + 818 starved to ready<100 | Phases consistent with evidence; "raise 12/40 caps" qualified by finding #3's own budget math (caps bite: ops 309/12, career 160/12). Notion token = owner act. Phase ordering (config → kernel → drain) matches v6/v7/v8 order independently derived. | **Verified as sequence; cap-raise needs sizing (see note)** |
| 8 | What NOT to build: LifeOS staffing, strict isolation, module refactor, AI approvers, gate-probe retries, Hermes crons, blind unlimited | LifeOS empty (0 tasks) — staffing it builds nothing. Strict isolation contradicts observed cross-dept verification (finding 2). Hermes-cron ban is owner law (Q-2026-12-02). Blind unlimited = pre-v8 state (ops 309/385 overload measured). | **Verified** |

## Corrections to my own pack (reviewer caught)

- A-STATE header "33 employees" → 31 active + 1 unstaffed dept rows sum to 32 listed; live active = 31, departments = 12. Header fixed here in the verdict record; pack stays as-sent (record integrity).
- A-STATE "~300/day decisions" → 358+/24h (policy 195 + staff 163).

## Adopted (into outline v9)

1. Hierarchy is NOT config-only: minimum kernel delta = G2 HOD floor enforcement + restore-on-success, dept-scoped sign-off with empty-seat CEO fallback, F-01/F-02 fixes. (Finding 1)
2. Constraint order: mint > budget > demotion/capacity (capacity measured ahead of demotion by the payload split: 67% clean approvals are sweep-reachable once ordering lands) > F-01 > F-02. Top lever: stop terminal-failed incident/refine mints at the source (A1 guard already landed but mint lines unchanged — verify the guard actually binds; if it doesn't, the carrier needs a rider).
3. Ponytail tail order: gates release-to-probe + dual-clock retirement (flow) → clones/exports/skills (cosmetic) → module split LAST (after SLO held).
4. Phase sequence adopted with one correction: raise dept caps is *sizing*, not a Phase-0 blanket raise — caps must exceed realized drain per dept (career 160 results/day vs cap 12) or the flip trades flood for refusal-storm.
5. NOT-build list adopted verbatim.

## Rejected / qualified

- "DELETE 131 gates" → release-to-probe via kernel route after consolidation census (doctor's own exit). Deleting gate rows blind would re-arm nothing and lose the probe evidence.
- Web-citation claims (findings 5–7 [1.1.6]/[1.3.2]/[1.2.1]/[1.2.4]) treated as assumption-grade; no adopted item depends on them.

## Open falsifiers carried forward

- Mint <300/day with ready still ≥100 → budget (#2) was the true constraint all along.
- Post-sweep-fix policy decisions still zero in a class → window starvation persists (scan fix wrong).
- Ready <100 with tick ≥240s → spawn overhead is fixed-cost; worker pooling becomes the kernel ask.
