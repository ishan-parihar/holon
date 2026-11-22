# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

career-pipeline has never executed an approved live submit (# SECTION B-ASK, # SECTION D-EVIDENCE), its health checks pass (82 ok / 0 warn / 0 fail, E6 [LIVE]) as ishanp while service health runs as an agent user who cannot read /home/ishanp (# SECTION E-ANALYSIS), and its inbox-scanner has never succeeded (# SECTION B-ASK, # SECTION D-EVIDENCE). Compounding this lack of end-to-end proof, the pack's own accounting and defect inventory fail basic consistency checks: applications.jsonl status counts in E2 sum to 1,101 against E1's 1,103 total (141 marked submitted despite the claim of zero live submits), E4 lists 98 blockers on 97 matched rows, and # SECTION E-ANALYSIS lists six open defects rather than seven.
1. The load-bearing question (pack-only)
Your finding, verified against the pack
The claim that # SECTION E-ANALYSIS lists seven open defects is false against the pack: ## Defects still open contains six bullets, not seven (# SECTION E-ANALYSIS, lines 42–54); seven items appear only under ## Defects found and fixed, in order (lines 28–40).
The six listed open defects themselves exist in the pack (# SECTION E-ANALYSIS, # SECTION D-EVIDENCE):
Two smoke paths with different users (ishanp vs agent user unable to read /home/ishanp).
83 of 97 matched open rows (85.6%; E4, mass_apply.build_queue(limit=0), OPEN_STATUSES, [LIVE]) blocked by addressability_unverified.
build_queue(limit=20) hiding 11 of 13 ready rows (84.6%; E4 [LIVE], # SECTION E-ANALYSIS).
status mixing lifecycle and verification age (367 of 574 KB items in kb/items/*.md marked stale, 63.9%; E3, grep '^status:', kb.py, [LIVE]).
Résumé density failure at the final gate (9 of 11 PDFs at 97.5–99.5% vs 97% ceiling; E9, lint_resumes.py, [LIVE]).
Digest reliability: internally contradicted — # SECTION E-ANALYSIS lists "The digest is the only human-facing surface and carries the least reliable number" as open, whereas # SECTION A-STATE (Round-7 changes) and # SECTION E-ANALYSIS Fixed #7 state the digest now refuses to present reply counts when inbox-scanner has not succeeded within 36h (configuration figure; basis for 36h threshold missing).
My finding, prompted by yours
Ranking the six listed open defects (most to least damaging, if true):
Two smoke paths with different users (# SECTION E-ANALYSIS, E6): Most damaging because it invalidates the system's operational green light. holon smoke --dept career-pipeline reports 82 ok / 0 warn / 0 fail (population: kernel checks run twice as ishanp; basis: holon smoke; [LIVE], E6), while [[services]].health runs as an agent user who cannot read /home/ishanp—where ~/.local/bin/bos, ~/.local/share/bos/page.pin, and potentially OAuth tokens live (# SECTION A-STATE, # SECTION B-ASK). Every runtime assurance inferred from E6 is blind to service-user failure.
83 of 97 matched rows blocked by addressability_unverified (# SECTION E-ANALYSIS, E4): Chokes 85.6% of the open matched queue (97 matched open items, mass_apply.build_queue(limit=0), [LIVE]) down to 13 ready items—crippling pipeline throughput even if execution worked.
build_queue(limit=20) hiding 11 of 13 ready rows (# SECTION E-ANALYSIS, E4): Multiplies Rank 2's damage by starving default queue consumers to at most 2 ready rows (13 - 11) behind 18 blocked rows (basis: implied by limit=20 hiding 11/13 ready rows).
status mixing lifecycle and verification age (# SECTION E-ANALYSIS, E3): 367 of 574 KB items (63.9%, E3 [LIVE]) carry status: stale, overwriting whether those postings were new, applied, closed-lost, or skipped—creating duplicate-application risk if stale items are refreshed and destroying funnel history.
Résumé density gate failure (# SECTION E-ANALYSIS, E9, # SECTION B-ASK B): 9 of 11 PDFs (81.8%, E9 [LIVE]) exceed the 97% page-fill ceiling (97.5–99.5%), which neither earlier stage (measure, sync) can fix. Ranked below Ranks 1–4 because 2 of 11 pass and # SECTION A-STATE does not even confirm lint_resumes.py is wired into the Decide stage.
Digest carrying the least reliable number (# SECTION E-ANALYSIS, # SECTION A-STATE): Ranked lowest as phrased, because Round 7 allegedly stripped unverified reply counts after 36h (# SECTION A-STATE, # SECTION D-EVIDENCE). Its real damage is the omitted systemic failure behind it (inbox-scanner dead).
Defect missing from # SECTION E-ANALYSIS and larger than all listed defects: Zero end-to-end operational proof paired with an unreconciled, failure-dominated historical ledger (# SECTION B-ASK, # SECTION D-EVIDENCE).
No live submit has ever run (# SECTION D-EVIDENCE): "The submit path is proven only to the point of finding the submit control", and "No approval has ever been given" (# SECTION B-ASK C). The entire Execute chain (bos_apply.py → ~/.local/bin/bos → bos-remote.py → BrowserOS neo MCP → browser) plus post-submit confirmation and KB updates are untested in live operation.
High failure rate and accounting contradiction omitted from # SECTION E-ANALYSIS: Out of 1,103 rows in applications.jsonl (E1, application_log.py report --limit 0, [LIVE]), 704 (63.8%, E2 [LIVE]) are failed, 211 (19.1%) dry-run, 34 (3.1%) needs-human, and 141 (12.8%) are submitted (137 with confirmation, E7 [LIVE]) plus 3 sent and 2 submitted-unconfirmed. Those E2 counts sum to 1,101 (704 + 211 + 141 + 34 + 3 + 3 + 2 + 3), missing 2 rows despite E1 claiming "reconciled 1103/1103". Meanwhile, 11 pre-existing failures remain in departments/opportunity-recon/tests/test_apply_stage.py (# SECTION D-EVIDENCE; total test population and evidence class missing), and inbox-scanner has never succeeded (Token file not found, # SECTION B-ASK D). Even if all six listed defects vanished, the pipeline has never proven it can submit an application or read a reply.
Unknown / not in evidence
Why 2 rows are missing between E1 (1,103) and E2 (1,101).
What causes the 704 failed rows in E2 or the 11 failures in test_apply_stage.py.
Which 141 rows are submitted (E2) vs 164 pre-schema-1 rows lacking at (# SECTION D-EVIDENCE, population 1,103 rows, class missing), and whether any submitted rows entered outside manual history.
2. Audit the enforcement claims (pack + web search)
Your finding, verified against the pack
The claim that outreach_gate.py --assert-closed is enforced because it was "probed with a real refusal" (# SECTION E-ANALYSIS, lines 17–19) is NOT sufficient to establish enforcement:
# SECTION E-ANALYSIS gives no command, no test name, no date, no ledger row ID, and no test file in E5 (32 guard tests across 5 files: test_kb_write_lock.py, test_application_log.py, test_bos_shim.py, test_resume_figure_truth.py, test_shipped_loc_matches_engine.py; [LIVE], # SECTION D-EVIDENCE).
A single refusal probe in bos_apply.py (or outreach_gate.py directly) only shows one code path failed closed once; it does not test the --approval <token> --reason "<why>" validation path (never run live per # SECTION B-ASK C and # SECTION D-EVIDENCE) nor prove that downstream callers (bos, bos-remote.py, BrowserOS neo MCP, or email-fallback) cannot bypass outreach_gate.py.
My finding, prompted by yours
Why a single refusal probe fails agent-runtime security criteria (from web search):
Lack of complete mediation at the tool/executor boundary: Per OWASP LLM06:2025 Excessive Agency (URL: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGD5VIiCqubKRJnOG4xG1SGNTQglcA-wcpM8kgoZt-ojizNUu_xF4LJvPFmfucGNvOb6djLFr7XZ0wpNSXOukrFboPN7XsKzfcEybeiI4ikIUl2qzeuNxqS38xmuBJ2le7FQgf0eIiCXUnKNqbZUZSh8Q==, read 2026-11-19), authorization must be enforced in downstream systems on every call rather than upstream in the caller or prompt[1]. Likewise, the OWASP Top 10 for Agentic Applications v2.01 (ASI02 Tool Misuse and Exploitation; summary in DAXA, Aug 3, 2026, URL: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHmOjiVa6WE4Dfk2oCyGOP4fcj6nVihznZjtcMg8-KSYzB_haf68ty3XakcHQKVZZ3ah9n0XftWLUxKsISWOr19ndOYfX63OSd2oM2dI93UKc6m6Tezlm_WOpwL4WOdyYTwxswtqc_RDQ==, read 2026-11-19) requires MCP tool policies to block write/submit actions directly at the tool layer[2]. Here, # SECTION A-STATE places outreach_gate.py --assert-closed in stage 3 (Decide), upstream of stage 4 (Execute: bos_apply.py → bos → bos-remote.py → BrowserOS neo MCP), with no evidence that bos, bos-remote.py, or BrowserOS MCP independently verify --approval.
Unauthenticated approval continuity & browser prompt-injection exposure: Formal work on agent authorization continuity (Are You Still the Agent I Authorized?, arXiv, July 26, 2026, URL: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH8iX5PbwfjOdN9Lx4NIK9CMdwn6rghDZnUO-2taaFVvj8i0NdGqYN3nQnCxyfF3nbImEKFlH9W_M7ka8flV8vPOwDAc3ICagZ7DpMKAofYdpMM-fmxjz59WQ==, read 2026-11-19) highlights that grants must remain bound to exact transition envelopes and realized effects[3], and agent security testing guidance (Invadel, Nov 7, 2026, URL: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHxruVQJijQ5rPZ3HUOB4inPvf4Ci75_JpGqTm2sGJ78-pkR7fr9TZFZorbDwqXFRm0cZKj9yfXt_sm8MXO-2BcxVV3xHKTEnECY-pHhldIgpLrtgnkISTUYUN5j7VQzDRY, read 2026-11-19) tests whether approvals bind to real parameters and hold under low-privilege callers[4]. Moreover, Google Chrome's WebMCP guidance (June 9, 2026, URL: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEZPJ3jRg73bubmhi0wWHFdeTEbxhGMW1_hFO0p5LpQ5b27nmNTXrVXxkRYzuGumReLt7GjqT6DPnuP7o2B8BVE-CmUf6KZuPdboaRHsnPedRBsuEkZsnlgW9T5F42d0gzVmHdJbZrY, read 2026-11-19) and the mcp-server-browserbase advisory (GitHub #159, Mar 25, 2026, URL: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGjuX10O_hkpD-uO2qetZ-PMpSaW5VSRupeie-1UZTNe1i0oWz6aZ08NrpJewbKRFzSgKOXvu1na37g9yAUEmcIaQqRAsgf2vPuFwfg0Cu7GgzSHQknQVwxVw0CGptVY37JVIZg8VR_US4HCvYggHVnb8cUCQ-M, read 2026-11-19) establish that untrusted DOM content read inside an authenticated browser session can hijack subsequent browser MCP tool calls via indirect prompt injection unless the browser/MCP boundary enforces strict action confirmation and URL allowlisting[5][6]. Probing outreach_gate.py once before browser execution does not secure the BrowserOS MCP boundary (# SECTION A-STATE).
Controls the pack claims work without evidencing them (# SECTION A-STATE, # SECTION C-LAW, # SECTION E-ANALYSIS vs # SECTION D-EVIDENCE):
grounding.py check and lint_proposal.py (# SECTION A-STATE, # SECTION C-LAW #5): Zero test files in E5, zero run counts or pass/fail rates in # SECTION D-EVIDENCE.
Research-before-outreach protocol (# SECTION C-LAW #5): "Each outreach requires a separate research agent deployment..." — no component, timer, or metric evidences this gate exists or runs.
Salary & equity enforcement (# SECTION C-LAW #3): salary_min_usd: 140000, first_offer_acceptance_floor_usd: 100000, salary_target_usd: 180000, equity_min_pct: 0.25, equity_target_pct: 1.0 (candidate-profile.yaml; basis/enforcement missing). # SECTION A-STATE even blurs $140k min into "land its operator a job above $100k".
Sticky page pin (~/.local/share/bos/page.pin, # SECTION A-STATE, # SECTION E-ANALYSIS): Claimed to make multi-process apply a single-session apply, yet E5 tests only test_bos_shim.py—no test for page.pin or bos_apply.py or bos-remote.py appears, and zero live submits have exercised it.
daily_apply_digest.py at-most-once delivery and 36h refusal (# SECTION A-STATE, # SECTION E-ANALYSIS Fixed #4/#7): Zero tests in E5 and zero delivery logs in # SECTION D-EVIDENCE.
Single-writer ledger law (# SECTION C-LAW #6, # SECTION A-STATE): Claimed as fixed, yet E10 shows 1,839 rows across 5 archived log copies vs 1 live log archived on 2026-11-19 (backups/pre-canonical-log-20261119/, basis: row counts, [CERT]), proving multiple log copies existed until today—with no evidence of a cross-process lock inside application_log.py.
# SECTION C-LAW #4 (talent-*), #8 (guard test + ledger row in same commit), #9 (instance isolation), #10 (two stacks): Asserted as laws with zero verification in # SECTION D-EVIDENCE.
Unknown / not in evidence
What --approval <token> --reason "<why>" checks (token signature, expiry, target binding, or non-empty string check).
Whether email-fallback (13 KB items in E3, [LIVE]) passes through outreach_gate.py or uses an un-gated mail path.
Whether lint_resumes.py (E9) actually blocks bos_apply.py or outreach_gate.py.
3. The one-writer table (pack-only)
Your finding, verified against the pack
Does the pack corroborate "five other scripts write the same files"? No—that contradicts the pack's stated model, though the pack partially undercuts its own claim:
# SECTION A-STATE claims "Six components joined by files, each with one writer" and "departments/career-pipeline/kb/kb.py writes kb/items/*.md... save_item is a read-modify-write of a whole file"; # SECTION C-LAW #6 asserts "One writer per database (kernel law L3)".
Yet # SECTION E-ANALYSIS admits "The only cross-process lock was a flock in three systemd units — until this round, when the write primitive took its own" (3 units unnamed; basis missing, vs 7 timers listed in # SECTION A-STATE), and # SECTION A-STATE specifies Round 7 added atomic write_item (temp + os.replace), kb_base.file_lock() on its own lock file, and a @transactional decorator on "all seven mutating kb.py commands" (7 commands unnamed; basis missing).
My finding, prompted by yours
Failure mode that survives moving the lock into write_item (whole-file silent lost update):
Which two writers:
Writer A: A mutating kb.py command executing save_item (# SECTION A-STATE: "a read-modify-write of a whole file") under @transactional, OR one process using kb_base.file_lock().
Writer B: Any of the non-kb.py scripts writing kb/items/*.md (per your premise; in the pack, candidate timer/stage scripts include holon-liveness, holon-feed-bridge, inbox-scanner, holon-tick, bos_apply.py, or departments/opportunity-recon) that calls write_item directly without @transactional wrapping its preceding read—or still runs under one of the three systemd units' separate flock (# SECTION E-ANALYSIS) rather than kb_base.file_lock().
Which interleaving:
T1: Writer A reads kb/items/<id>.md -> snapshot S0 (e.g., status: new, score: 85).
T2: Writer B reads kb/items/<id>.md outside the write-primitive lock -> also gets snapshot S0.
T3: Writer A modifies S0 in memory (e.g., sets status: applied or rejection_reason or addressability verification) and calls write_item: acquires the write lock, writes temp file + os.replace, and releases the lock. File on disk is now S1.
T4: Writer B modifies its stale S0 in memory (e.g., updates liveness, last_checked, or score, leaving status: new from S0) and calls write_item: acquires the now-free write lock, atomically writes temp + os.replace of the entire file, and releases the lock. File on disk is now S2.
What is lost: Writer A's entire state transition (status: applied, closed-lost, skipped, or addressability update) is silently overwritten with zero error and zero file corruption (os.replace guarantees syntactic integrity, masking the lost update). Overwriting status: applied back to new risks duplicate outreach/applications. (If Writer B also bypasses write_item via raw write_text or uses a separate unit flock, it skips kb_base.file_lock() altogether and reintroduces torn writes/inode races.)
Secondary cross-store race surviving kb.py locking (# SECTION A-STATE, # SECTION E-ANALYSIS): kb.py (kb/items/*.md) and application_log.py (applications.jsonl) lock independently ("No shared process, no shared database", # SECTION E-ANALYSIS). A crash or interleaving between logging submitted in applications.jsonl and updating status: applied in kb/items/*.md leaves the two stores permanently out of sync (consistent with E2 showing 141 submitted while E3 shows only 15 applied).
Unknown / not in evidence
The names and paths of the "five other scripts" writing kb/items/*.md (and which 3 of the 7 systemd units carry flock).
Whether kb_base.file_lock() is re-entrant when @transactional wraps a kb.py command that calls write_item, and whether test_kb_write_lock.py (E5) tests multi-process read-modify-write contention or only single-write atomicity.
4. The queue's shape (pack + web search)
Your finding, verified against the pack
The figures (E4, # SECTION D-EVIDENCE): mass_apply.build_queue(limit=0) reports 97 matched, 13 ready, and blockers 83 addressability_unverified / 13 manual_linkedin_session / 2 liveness_blocked (population: items whose status is open; basis: OPEN_STATUSES; [LIVE]).
Pack arithmetic discrepancy: The three blocker counts sum to 98 (83 + 13 + 2) against 97 matched items and 13 ready items. Either multiple blockers stack on single items (meaning causes are not mutually exclusive), or 97 matched excludes 13 ready (contradicting # SECTION E-ANALYSIS: "83 of 97 matched rows are blocked" and "build_queue(limit=20) hides 11 of 13 ready rows"). The definition of OPEN_STATUSES and exact overlap rules are missing from # SECTION D-EVIDENCE.
My finding, prompted by yours
Verdict: "short of verified contact paths, not opportunities" (# SECTION E-ANALYSIS) is the pack's unverified interpretation, NOT supported by # SECTION D-EVIDENCE:
Unproven meaning of addressability_unverified: The pack never defines what verification failed on those 83 rows (85.6% of 97 matched). It could reflect missing contact extraction, an unrun/broken enrichment step, an ATS auth wall, or an uncalibrated verification heuristic—not an actual absence of reachable paths.
97 matched are unproven as real "opportunities": 367 of 574 KB items (63.9%, E3 [LIVE]) are stale; the age/open-req validity of the 97 matched items is unreported (holon-liveness only reports 2 liveness_blocked, E4). Moreover, no evidence shows the 83 items pass # SECTION C-LAW #3 (salary_min_usd: 140000, equity_min_pct: 0.25), grounding.py, or lint_proposal.py, and historical execution failed on 704 of 1,103 rows (63.8%, E2 [LIVE]) with 0 verified live submits (# SECTION D-EVIDENCE).
Outside evidence on job/outbound pipelines & queue behavior (from web search):
In automated job application workflows, ATS auth walls and custom employer portals routinely block third-party submission even when a posting is real (Automate Job Applications: The 2026 How-To Guide, Proficiently, Apr 14, 2026, URL: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH-6rFfECHAHm6EIQJt8RUshVRoZpqtAuepVv8duZqqFk9VISeUaTTrczU8mszNRaWViGywzVsAbPm3iayVFhqGhnp4hU4ximBLTrhfEjyyPqYUSggg97nICv-4VKghxj4RtKkZppYzm64ZCLwOjQ==, read 2026-11-19)[7]. Calling those 83 rows "short of verified contact paths" conflates unreachable cold-email contacts with un-automatable ATS portals (consistent with 13 manual_linkedin_session in E4 and 13 email-fallback in E3).
B2B/outreach contact-verification practice stresses that record quality depends on freshness and source provenance—not mere existence of a contact (What Is B2B Lead Generation?, Pipecorn, Oct 27, 2026, URL: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGfEXV9xa8hLoxK7BJmXeIl7loLYKu-1L4p-U4ntJU4s8t35rPyaUl66kuwVSWyq3Sxbd6tcXBorLa3iPokCAXbHkL_o2CbyyyANskZkXnDYWX2yaBDhu1427DvprJsA5zcbLd4-Cx3Y8cLBw==, read 2026-11-19)[8]—and cold job-outreach deliverability degrades sharply without domain authentication and warm-up (Cold Email Deliverability for Automated Job Outreach, DEV Community, Oct 1, 2026, URL: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEWkoO7JD6-kGWMqrH7oVVHZ_byDY7PV_kasK1JJpkxzEUy6K56QKbde7benWPh9Qp_Uv5Pjs9CRwCqfsJ6bjIrTwwm81tJ8Xgsdnhrldaoo7RyMcZJGw0JMLUaTJ7tj8POxBDumiSdP6Xm4hSWqrMCFJEiZcKlEhZ6fZssNr2dLaJRaqbA6deUbsk=, read 2026-11-19)[9].
Ranking unactionable items ahead of ready ones (build_queue(limit=20) placing 18 blocked rows before 11 of 13 ready rows) is classic priority-inversion / head-of-line blocking starvation (Benchmarking Terminology for LLM Serving, IETF draft-gaikwad-01, Aug 9, 2026, URL: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGeTkpEmdHuuz5QwGOitOKWPSzneRyCpfrWVnkajoRgsoJieTIBUNHpML0LtNRUlOQgLaVwKVc0D8GsN2ujhBHqGz7iKe4dnHFIG-7HdzeidklKZRk8tw4Bjry3jd3bQx5TQdbIiYhvVTDlBbf7Z9QDgpqbSIGkoxcQmkqAuQ5PhRUy, read 2026-11-19; Architecting for Millions, Docusign, June 23, 2026, URL: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQECsZY3Fnh9wccXcC26511PBJscopj1aT_hNBC5GO3aBDSdYj9KxVoAEGoIxt1mWS-gyaurou3rDDdckWqsDb11ICJpQr45vmXAomTfixHNlA5bZCYOisirg7NF83hw67dENFPOzvM144A7eNvD918rIPXDTYNdKJBS2RcMUgdchCKBUotT4Vx2oh6vmvLO1gUqGDsQAY-3kg==, read 2026-11-19)[10][11].
What to measure to decide:
Disaggregated blocker matrix on the 83 rows (pack gap): Exact multi-label Venn overlap among 83 addressability_unverified, 13 manual_linkedin_session, 2 liveness_blocked, and 13 ready, plus sub-codes distinguishing verifier never ran / timed out vs no contact found vs MX/bounce check failed vs ATS login/CAPTCHA wall[7].
Live requisition & compensation pass rate on the 83 vs 13 (pack gap): HTTP/ATS open-posting liveness check, posting age, # SECTION C-LAW #3 ($140k min / $100k floor / 0.25% equity) pass rate, and grounding.py / lint_proposal.py pass rate. If most of the 83 fail liveness or salary, you are short of real opportunities, not just contact paths.
Contact freshness, source provenance, and bounce/reply yield (2.2.7, 1.3.2): Measure last-verified timestamp and extraction source per contact[8], plus hard-bounce / spam-rejection rate on verified vs unverified routes[9] and stage-by-stage conversion from ready → submitted → reply (Lead Generation: The Complete Guide, Salestarget.ai, Nov 12, 2026, URL: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGtQ87jVje2SRUsIDVIM7XKg1YmAPQk2BXpLyBBfsAuyrgfdRZnKvp1OStuDX3zoCRQyKuYm62b9PAZYzrjkHiquhe_v3_GzpRLXg4xLSAdkEphTKcnWNaEpbZFHNHoSacDJtpBM_OvOcJi88ZuNeQpMlYNRg==, read 2026-11-19)[12].
Unknown / not in evidence
Definition of OPEN_STATUSES, criteria setting addressability_unverified, and how 34 unlisted items in E3 (574 - 540) map to 97 matched in E4.
5. Is it implemented, or only architected? (pack-only)
Your finding, verified against the pack
The claim "Six components exist and the suites pass" holds only narrowly and is contradicted by failing suites and gates in # SECTION D-EVIDENCE:
Only 32 guard tests in 5 files (E5, [LIVE]) and holon smoke as ishanp (82 ok / 0 warn / 0 fail, E6, [LIVE]) pass.
Meanwhile, 11 pre-existing tests fail in departments/opportunity-recon/tests/test_apply_stage.py (# SECTION D-EVIDENCE; total suite count and class missing), 9 of 11 résumés fail lint_resumes.py (E9, [LIVE]), and inbox-scanner fails with Token file not found (# SECTION B-ASK D).
My finding, prompted by yours
Built and running (with live execution outputs in # SECTION D-EVIDENCE):
kb.py + kb/items/*.md: Holds 574 items (E3 [LIVE]), and test_kb_write_lock.py passes (E5 [LIVE]).
mass_apply.py::build_queue: Produced live queue counts (E4 [LIVE]), though untested in E5 and misleading at default limit=20.
application_log.py + applications.jsonl: Holds 1,103 rows (E1 [LIVE]), report --limit 0 runs, and test_application_log.py passes (E5 [LIVE])—though E2 sums to 1,101 and 5 backup log files (1,839 rows, E10 [CERT]) were only just archived on 2026-11-19.
Partial bos shim & pre-submit browser reachability: test_bos_shim.py passes (E5 [LIVE]); 211 dry-run and 704 failed rows exist (E2 [LIVE]), proving browser control discovery up to the submit button (# SECTION D-EVIDENCE).
Résumé measurement & density linter: lint_resumes.py (E9 [LIVE]) and engine LOC parser (76 repos / 17 cited across 11 résumés, E8 [LIVE]) ran live, backed by test_resume_figure_truth.py and test_shipped_loc_matches_engine.py (E5 [LIVE]).
holon smoke --dept career-pipeline (only as ishanp): 82 ok / 0 warn / 0 fail (E6 [LIVE]).
Only described / architected (no live or verified test evidence in # SECTION D-EVIDENCE):
Live application submission (bos_apply.py → bos → bos-remote.py → BrowserOS neo MCP → submit click & confirmation): Explicitly never run live (# SECTION B-ASK A, C; # SECTION D-EVIDENCE). Sticky page.pin (# SECTION A-STATE, # SECTION E-ANALYSIS) has no test in E5 and no live verification.
Approval workflow (--approval <token> --reason "<why>"): Zero approvals ever issued (# SECTION B-ASK C).
Decide gates (outreach_gate.py, grounding.py check, lint_proposal.py) & research-agent mandate (# SECTION C-LAW #5): Only outreach_gate.py has an unverified prose mention ("probed with a real refusal", # SECTION E-ANALYSIS); grounding.py, lint_proposal.py, and research-agent deployment have zero evidence of execution or tests.
daily_apply_digest.py & at-most-once / 36h guard (# SECTION A-STATE): Zero delivery counts or tests in # SECTION D-EVIDENCE.
Agent-user runtime & systemd timers ([[services]].health, holon-liveness, resume-variant, resume-figures, holon-feed-bridge, holon-tick): Agent user cannot read /home/ishanp (# SECTION E-ANALYSIS), so non-ishanp timer/service execution is unproven (and inbox-scanner at 09:00/18:00 has never succeeded).
Unknown / not in evidence
What proportion of the 11 failures in test_apply_stage.py belong to career-pipeline vs opportunity-recon (# SECTION C-LAW #10 forbids mixing evidence across two stacks, yet # SECTION D-EVIDENCE cites opportunity-recon's test file).
Whether any of the 7 timers in # SECTION A-STATE actually succeed under their configured systemd user.
6. What is structurally invisible to this approach? (pack-only)
Your finding, verified against the pack
# SECTION B-ASK and # SECTION E-ANALYSIS identify the pipeline's physical structure: six components joined exclusively by files (kb/items/*.md, applications.jsonl), 7 asynchronous timers (holon-liveness 06:32, resume-variant Mon 06:20, resume-figures Mon 06:40, holon-feed-bridge 06:45, inbox-scanner 09:00/18:00, daily-apply-digest 11:00, holon-tick 2 min), manual per-action --approval, and a single daily digest (at-most-once).
My finding, prompted by yours
That file-coupled batch + once-daily human-digest topology is structurally blind to five classes of problem:
Intra-session & real-time interactive failures: Anything requiring human presence or state continuity within seconds/minutes—manual_linkedin_session logins (13 blockers, E4), CAPTCHAs, 2FA, session expiry, or mid-form confirmation drops (2 submitted-unconfirmed, E2; 34 needs-human, E2)—breaks before a 24h digest cycle can surface it, by which time the browser session (page.pin) has gone cold.
Short-lived opportunity decay and scrape-to-approval drift: Because discovery (06:45), liveness (06:32), digest (11:00), and manual --approval are decoupled by hours or days, fast-closing postings expire while waiting on addressability_unverified (83/97, E4) or human review, while 367/574 (63.9%, E3) collapse into stale.
Closed-loop attribution across decoupled files: With no shared database or transaction joining kb/items/*.md, applications.jsonl, résumé variants (11 PDFs), and inbound outcomes, the pipeline cannot attribute silent rejections, non-responses, or high failed counts (704/1,103 = 63.8%, E2) back to scoring weights, résumé density (9/11 failing, E9), or grounding.py output—even if inbox-scanner worked.
Partial-execution split-brain between external servers, browser state, and local files: If a form submit succeeds on an employer's ATS before application_log.py or kb.py commits (or updates collide across files), the local ledger/KB permanently disagrees with external reality (141 submitted in E2 vs 15 applied in E3), risking silent duplicate submissions or missed confirmations that a daily summary never detects.
Post-application multi-turn state and omission blindness in the digest: A once-daily 11:00 summary structurally hides what was filtered or truncated (build_queue(limit=20) hiding 11/13 ready items, E-ANALYSIS) and cannot track stateful multi-turn recruiter threads, scheduling, or compensation negotiation against # SECTION C-LAW #3 ($140k min / $100k floor).
Unknown / not in evidence
What cadence or payload daily_apply_digest.py actually emits (no sample digest or historical send log appears in # SECTION D-EVIDENCE), and therefore how much failure/queue detail is surfaced vs omitted today.
Sources
help
owasp.org
daxa.ai
arxiv.org
invadel.com
chrome.com
github.com
proficiently.com
pipecorn.com
dev.to
ietf.org
docusign.com
salestarget.ai
Google Search Suggestions
Display of Search Suggestions is required when using Grounding with Google Search. Learn more
"addressability" OR "contact verification" outbound sales recruiting pipeline conversion funnel
OWASP Top 10 for Agentic Applications 2026 tool misuse human in the loop
"complete mediation" agentic tool authorization outbound action approval gate
Browser MCP prompt injection autonomous agent approval bypass OWASP agentic
"head-of-line blocking" queue priority scoring eligibility filter pipeline
job application automation outreach pipeline contact verification bottleneck deliverability

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Audit of Career-Pipeline System

43,762  tokens

 User 6:41 AM

# REVIEWER PROMPT — the job-outreach pipeline

You are auditing a system you have never seen. The pack is all you have.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** Where the pack says
a control is enforced, ask what would happen if it were not. Where it gives a number,
ask what population and basis it rests on. If the pack does not contain the evidence for
something, say "not in evidence" — do not fill the gap from plausibility.

**The subject is one department of the Holon agentic-organisation runtime, called
career-pipeline.** Its components are named kb.py, mass_apply.py, bos_apply.py,
application_log.py, daily_apply_digest.py. Its store is kb/items/*.md. Its ledger is
applications.jsonl. If your reply is about a kernel, an arbiter, two drives, or any
component not named in this paragraph, you are auditing a different system — say so
plainly and stop.

## What I want

**1. The load-bearing question.** The pack lists seven open defects in E-ANALYSIS. Which
one, if true, does the most damage? Rank them. If a defect is missing from that list and
larger than all seven, name it.

**2. Audit the enforcement claims.** The pack says the outbound gate is real and was
"probed with a real refusal". Is that sufficient to believe it? What control does the
pack claim works without evidencing it?

**3. The one-writer table.** kb.py is the nominal writer of kb/items/*.md, but five
other scripts write the same files. Round 7 moved the lock into the write primitive.
Name a failure mode that survives that fix: which two writers, which interleaving, what
is lost.

**4. The queue's shape.** 97 matched rows, 13 ready, 83 blocked by one cause. The pack
says the queue is "short of verified contact paths, not opportunities". Is that supported,
or is it the pack's interpretation? What would you measure to decide?

**5. Is it implemented, or only architected?** Six components exist and the suites pass.
Name what the pack shows is built and running versus what is described and correct.

**6. What is structurally invisible to this approach?** A batch pipeline with a daily
human digest. What class of problem does that shape not see at all?

## Rules for your reply

- Every finding names the pack section it rests on.
- Every figure you use carries its population and basis, or you say it is missing.
- Separate three verdicts and never merge the first two: **your finding, verified against
the pack**; **my finding, prompted by yours**; **unknown / not in evidence**.
- You may use web search. If you do, every web-sourced finding arrives with its URL and
the date you read it. Questions 1, 3, 5 and 6 are **pack-only**. Questions 2 and 4 may
draw on outside sources about agent runtime design — say which findings came from a
search rather than from the pack.

Do not rewrite the pack. Do not propose a new architecture. Find what is wrong, weak or
unproven in this one.

Begin with the single most important thing you found, in two sentences.

--- PACK (inline) ---

# CONTEXT PACK — context-pack-2026-11-19-joboutreach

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

# SECTION A-STATE

# FILE: research/audits/context-pack-2026-11-19-joboutreach/A-STATE.md (lines 1,28)

# A-STATE — the job-outreach pipeline of the Holon runtime

One department, career-pipeline. Its objective is to land its operator a job above
$100k. Six components joined by files, each with one writer.

1. **Collection/scoring** — departments/career-pipeline/kb/kb.py writes
kb/items/*.md, one markdown file per posting. 574 items.
save_item is a read-modify-write of a whole file.
1. **Queue** — capabilities/outreach-ops/mass_apply.py::build_queue(items=…), a pure
function of the items it is given.
1. **Decide** — outreach_gate.py --assert-closed, grounding.py check,
lint_proposal.py.
1. **Execute** — scripts/bos_apply.py → ~/.local/bin/bos (a 7-subcommand shim) →
bos-remote.py → BrowserOS neo MCP → a real browser. A sticky page pin at
~/.local/share/bos/page.pin keeps one application on one tab.
1. **Record** — capabilities/outre

**NOTE: the markdown read above is TRUNCATED** (it returned 4964 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.