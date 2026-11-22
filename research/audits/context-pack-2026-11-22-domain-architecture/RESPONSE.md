# RESPONSE — Hydrogen (gemini-4-hydrogen, high), 2026-11-22

Round: context-pack-2026-11-22-domain-architecture
Pack: 49,859 B = ~16.6k tokens, 6 sections, PII 0
Thread: https://aistudio.google.com/prompts/1YW0KuQ199DLfq5fwSy130KOI3w9RkPKE
Recovered by hand after the send poller died; nothing was re-sent.

---

**Audit scope note (reviewer's own preamble):** This session has only the inline context pack
(`A-RULINGS` through `F-ARCH`) and no repository filesystem tools. No external `.py`, `.yaml` or
`.toml` file was opened directly. Claims about unquoted source lines are marked `NOT IN EVIDENCE`
rather than `VERIFIED`; internal contradictions, refutations against pack-quoted code, and new
structural defects inside the six included documents are classified `REFUTED` or `MY OWN`.

That constraint is why the round produced so many `NOT IN EVIDENCE` verdicts — and why my own
verification pass (VERIFICATION.md) opened every cited line before adopting anything.

---

**F1. The pack's "constants-only scorer" claim is partially false, and the true bottleneck is the
coupled chain: lane-less fit.py (country == "IN" + $-only parser) + post-floor rank.py + stale
judgement.py.**

- class    : BOTTLENECK
- verdict  : **REFUTED** (the claim that "all geography and comp policy is module constants rather
  than spec reads" is contradicted by the pack's own quotes of fit.py:1354 and 1412-1418)
- where    : fit.py:1229-1232, 1244-1245, 1354, 1412-1418; rank.py:113-168; judgement.py:80-89
- evidence : the scorer **does** read spec fields `pkg.get("hard_filter")` and
  `pkg.get("first_offer_floor_usd")` (60000 is only an `or` fallback), and 1412-1418 reads
  `positive_signals` from the spec. What actually blocks multi-lane operation is the *combination*:
  (1) 1244-1245 hard-returning 0 on `country == "IN"`, (2) $-only money parsing so `smin` skips
  1354, (3) 2-of-5 token overlap passing score-68 junk and score-100 onsite SF roles, (4) rank.py
  dropping < QUEUE_FLOOR before judgement.py runs — while judgement.py scores against a hardcoded,
  stale, US-visa / anti-IN CANDIDATE_FACTS.
- cost     : Noida postings are hard-zeroed, or skip the floor as `minimum=None`, or hit the
  >= $130K tier at 960000 if INR is parsed without currency normalisation.
- fix      : require `lane: str` (no default) in score_offer/score_row; currency-typed MoneyAmount
  parser with lakh/monthly normalisation; lane-scoped market config; relevance gating before the
  floor.

**F2. Form-submission stalls (CLICKED_NO_XHR / AX_CLICK_FAILED) with label-less fills throttle
downstream conversion even when recon succeeds.**

- class: BOTTLENECK | verdict: **MY OWN**
- evidence: 20 of 36 needs-human rows (55.6%) are CLICKED_NO_XHR (15) or AX_CLICK_FAILED (5) from
  post-upload DOM re-renders invalidating refs — against only **2 captchas**. 254 of 256 fills
  entries record only bare refs with no field label.
- fix: re-snapshot AX refs after résumé/file upload before clicking submit; persist the accessible
  field label alongside ref at fill time.

## REDUNDANCY

**F3. Replacing decide.py shell-outs with holon/capabilities/decisions.py violates Law L6 (Stack A
vs Stack B) and inherits a no-fallback Ollama SPOF; ASK.md also miscounts the shell-outs.**

- verdict: **MY OWN** — `judgement.py:47`, `holon.toml:32,168`
- evidence: ASK.md says "three decide.py shell-outs"; the pack itself says "adding another would
  make three" (implying two exist). And `holon.toml:168` warns `[classifier]` is "a single local
  model with no fallback by design: if Ollama is down every decision the kernel asks for stops
  rather than degrading". Law L6 prohibits merging Stack A and Stack B.
- cost: importing Stack A's client couples Stack B recon to Stack A and breaks the cloud-lane +
  explicit-degradation architecture.
- fix: **consolidate the venture-side decide.py shell-outs into one Stack B decision-client module
  inside `departments/`**, leaving `holon/capabilities/decisions.py` strictly inside Stack A.

**F4. OUTLINE-PLAN-13 keeps dead `target_markets:` beside `markets:` AND adds a conflated
`FIT_SPECS["noida"]` spec.**

- verdict: **MY OWN**
- evidence: the pack reports `target_markets` has zero code readers, yet §1 proposes keeping it
  unchanged alongside a new `markets:` list, while §2 adds `"noida"` to `FIT_SPECS` alongside
  offer-kind keys `"job"` and `"freelance"` — conflating lane with offer kind.
- cost: preserves a dead config block operators will edit, duplicates lane rules across two files,
  and prevents orthogonal (lane, offer_kind) selection — e.g. a Noida *contract*.
- fix: **replace `target_markets:` directly with `markets:`**; key `FIT_SPECS` strictly by
  `offer_kind` and source geography/comp/work-mode solely from `markets[lane]`.

**F5. Duplicate density reporters, duplicate venv re-exec, duplicate gate callers, and named decoys
cannot be audited from the pack.**

- verdict: **NOT IN EVIDENCE** — no function bodies, schemas, or decoy file contents were quoted.
- fix: open `lint_resumes.py:1161-1210` and `page_density.py:441-492`; retain only the reporter
  wired to `[smoke.dept.career-pipeline]` and delete the duplicate.

## FRAGMENTATION

**F6. Salary floors and comp tiers are split across LAW.md L2, fit.py fallback/ladder literals, and
external spec/scan files with conflicting values.**

- verdict: **REFUTED in part** (1354 reads `pkg.get("first_offer_floor_usd")` before falling back
  to 60000, not pure literal); **NOT IN EVIDENCE** for fit-spec.yaml and reddit_lead_scan.py:129
- evidence: L2 fixes floor $100,000 / anchor $140,000. But fit.py:1354 falls back to **60000**
  ($40k below L2) and the ladder tops out at **130000** ($10k below L2's anchor).
- cost: missing spec keys silently drop the hard floor to $60,000 in violation of L2.
- fix: remove the 60000/100000/130000 literals; derive cutoffs from the lane's `markets:` config,
  **failing closed if absent**; import the same config in lead-scan.

**F7. OUTLINE-PLAN-13 omits the Chair-ruled Noida anchor (₹1.5 LPM / ₹18.0 LPA) and retains
already-closed questions.**

- verdict: **MY OWN** — the plan specifies only `monthly_floor: 80000` / `annual_floor: 960000`
  with **no anchor field**, and still asks the Chair for the anchor and page limit at lines 264-267.
- cost: executing it as written omits the ₹18.0 LPA anchor from scoring tiers and negotiation
  prompts, anchoring Noida at the ₹9.6 LPA floor.
- fix: add `monthly_anchor: 150000` / `annual_anchor: 1800000` (5d/wk) to `noida.comp` and drop
  the two closed questions.

**F8. Application ledger ground truth is split by a Law L7 writer bypass and conflicting
false-positive counts across the pack's own audits.**

- verdict: **MY OWN** — internal arithmetic conflict inside the pack
- evidence: one section reports 141 submitted (130 real, 7 Datadog), another classifies 124 Ashby
  rows as 87 real + 21 autosave + 7 Datadog + 3 empty + 6 other (= **37** non-receipts), yet
  states **54 rows** (141 − 87). Both cannot be right.
- cost: one code path bypasses `application_log.append` validation, and the conversion denominator
  is inconsistent (130 vs 87 real; 37 vs 54 false positives).
- fix: replace `open(APPS_LOG, "a")` at 1319-1321 with `application_log.append`, include `lane` in
  the row schema, and **recompute from the single ledger**.

**F9. "Two résumé ledgers" cannot be verified from the pack.**

- verdict: **NOT IN EVIDENCE** — mentioned once in ASK.md with no path or line.

## INTEGRATION GAP

**F10. Noida lane has no consumer in cover-letter synthesis, bos_apply, or the manual-fallback
field sheet.**

- verdict: **MY OWN**
- evidence: under Ruling 3 / L4 the CV is shared unchanged, so Noida relies on "one thing only: a
  lane-appropriate cover letter / note" — yet the 9-step build order stops at recon/scoring, and
  the field-sheet mockup **hardcodes anchor 140000 USD, floor 100000 USD**.
- cost: Noida applications will inherit international USD salary expectations and remote-only US/EU
  overlap framing, misrepresenting the candidate to NCR employers.
- fix: propagate `lane` into cover-letter synthesis (preserving L5 per-target research) and the
  field-sheet builder so Noida rows emit ₹1.5 LPM / ₹80k/mo and NCR work-mode text.

**F11. fit.py:1244-1245 cites an unread target_markets, while judgement.py consumes dead lanes and
stale CANDIDATE_FACTS disconnected from candidate-profile.yaml.**

- verdict: **MY OWN / documented in pack quotes**
- evidence: `relocation_ok: false`, `years_total: 7`, and `markets:` have **zero effect** on
  scoring or classification; Noida roles would be judged against a US-visa-seeking remote-only bio.
- fix: `candidate_facts(lane)` reading the profile; drop `clef-flash`/`span-01-lite` from
  `DEFAULT_LANES` with a liveness guard test; enforce `relocation_ok`/`work_modes` from
  `markets[lane]`. **Invalidate the 47 cached `clef-flash` rows.**

**F12. probe_confirmation (bos_apply.py:417-430) and application_log.append accept non-receipt
telemetry as submitted confirmation.**

- verdict: **MY OWN / documented** — `probe_confirmation` accepts any 2xx URL, so the non-empty
  confirmation guard accepted autosaves, Datadog RUM beacons, empties and others as submitted.
- cost: ~30% of Ashby "submitted" rows are not employer submissions, silently losing viable leads.
- fix: restrict to an **explicit allowlist of ATS submission-mutation endpoints/DOM states**,
  rejecting analytics/autosave URLs (`ApiSetFormValue`, `datadoghq.com`), routing the rest to
  `needs-human`.

**F13. remote_ok, exemption_for (outbound gate), and I-TRACTION.md have no supporting evidence in
the pack.**

- verdict: **NOT IN EVIDENCE** — inspect `outbound_gate.py` around 443 and the allowlist before
  adding the fallback-mail exemption.

## RANKING

1. **F1** — lane-blind scoring, $-only money parsing, post-floor stale classification. The
   top-of-funnel gate for both lanes.
2. **F2 + F12** — form execution stalls, label-less fills, false-positive receipts. Fixing recon
   only pushes more roles into an apply layer that loses them.
3. **F10 + F7** — missing lane consumer in cover letters / field sheets, and the missing ₹1.5 LPM
   anchor. Under one shared 1-page CV, the *note* carries the entire Noida differentiation.
