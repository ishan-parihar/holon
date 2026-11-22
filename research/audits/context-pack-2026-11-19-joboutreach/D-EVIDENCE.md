# D-EVIDENCE — measured figures, with population, basis and owner

All measured 2026-11-19. `measure.sh` in this directory re-derives E1, E2, E3, E5.

| # | figure | population | basis | class | owner |
|---|---|---|---|---|---|
| E1 | 1,103 rows; reconciled 1103/1103 | rows in `applications.jsonl` | line count vs the status tally | [LIVE] | `application_log.py report --limit 0` |
| E2 | failed 704, dry-run 211, submitted 141, needs-human 34, (none) 3, sent 3, submitted-unconfirmed 2, submitted-unverified 1, posting-closed 1, partial-fill 1, failed-autoapply-cdp-timeout 1, followup_email_sent 1 — **twelve buckets, sums to 1,103** | the 1,103 rows | `status` field | [LIVE] | same |
| E3 | 574 items; 367 stale, 67 new, 51 closed-lost, 27 skipped, 15 applied, 13 email-fallback | `kb/items/*.md` | `grep '^status:'` | [LIVE] | `kb.py` |
| E4 | 97 matched, 13 ready; blockers 83 addressability_unverified / 13 manual_linkedin_session / 2 liveness_blocked | items whose status is open | `OPEN_STATUSES` | [LIVE] | `mass_apply.build_queue(limit=0)` |
| E5 | 32 guard tests pass | 5 test files | `pytest tests/test_kb_write_lock.py tests/test_application_log.py tests/test_bos_shim.py tests/test_resume_figure_truth.py tests/test_shipped_loc_matches_engine.py` | [LIVE] | this round |
| E6 | kernel 82 ok / 0 warn / 0 fail | `holon smoke --dept career-pipeline` | run twice | [LIVE] | this round |
| E7 | 137 of 141 submitted rows carry a confirmation | submitted rows | non-empty `confirmation` | [LIVE] | `report` |
| E8 | 76 repos measured; 17 cited in the corpus | engine `repos` / `**name** … N lines` | parse of 11 résumés | [LIVE] | engine output, `test_shipped_loc_matches_engine.py` |
| E9 | 9 of 11 résumés fail on density (97.5–99.5% vs 97%) | 11 PDFs | page-fill fraction | [LIVE] | `lint_resumes.py` |
| E10 | 1,839 rows in 5 archived log copies vs 1 live | log files | row counts | [CERT] | `backups/pre-canonical-log-20261119/` |

## What this evidence does NOT cover

- **No live submit has ever run.** Every row above describes dry runs, failures or
  hand-entered history. The submit path is proven only to the point of finding the
  submit control.
- **The inbox scanner has never succeeded on this host.** `inbox-scan.ok` is absent, so
  reply counts are unsubstantiated and the digest now says so.
- **1,103 rows span three schemas.** 164 predate schema 1 and carry no `at`.
- **11 pre-existing failures** in `departments/opportunity-recon/tests/test_apply_stage.py`
  were not re-derived this round beyond a revert experiment (11 before, 11 after).
