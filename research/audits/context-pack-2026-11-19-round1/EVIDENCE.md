# EVIDENCE — what has been measured, and what each number bounds

Every row names the command or file that produced it. All measured 2026-11-19
unless a row says otherwise.

| # | figure | population | basis | owner |
|---|---|---|---|---|
| E1 | 574 | items in `kb/items/*.md` | file count | `ls kb/items/*.md \| wc -l` |
| E2 | 97 matched, 13 ready | items whose status is open | `OPEN_STATUSES` filter | `mass_apply.build_queue(limit=0)` |
| E3 | blockers 83 / 13 / 2 | the 97 matched rows | `addressability_unverified`, `manual_linkedin_session`, `liveness_blocked` | `build_queue` `blockers_seen` |
| E4 | 1,103 | rows in `applications.jsonl` | line count | `wc -l data/applications.jsonl` |
| E5 | 704 failed / 211 dry-run / 141 submitted / 34 needs-human | the 1,103 rows | `status` field | `application_log.py report` |
| E6 | 137 of 141 | submitted rows | non-empty `confirmation` | `application_log.py report` |
| E7 | 82 ok / 0 warn / 0 fail | kernel smokes for `career-pipeline` | `holon smoke --dept career-pipeline` | 2026-11-19, twice |
| E8 | 30 / 30 | `holon.toml` dept checks | run as the agent user | 2026-11-19 |
| E9 | 25 | tests across 4 guard files | `pytest tests/test_application_log.py tests/test_bos_shim.py tests/test_resume_figure_truth.py tests/test_shipped_loc_matches_engine.py` | 2026-11-19 |
| E10 | 76 | repos the engine measures | `repos` dict in the engine output | `federation/docs/audit/portfolio-measurements.json` |
| E11 | 17 | distinct repos cited with a LOC claim in the corpus | `**name** … N lines` parse of 11 files | `tests/test_shipped_loc_matches_engine.py` |
| E12 | 11 | résumé sources; 9 fail on density | `lint_resumes.py` | 2026-11-19 |
| E13 | 97.5–99.5% | the 9 failing PDFs | page-fill fraction vs a 97% ceiling | `check_density` |
| E14 | 1,839 → 1 | application-log copies | rows in the 5 archived files vs 1 live | `backups/pre-canonical-log-20261119/` |

## What this evidence does NOT cover

- **No live submit has ever run.** Every row above E4 describes dry runs, failures or
  hand-entered history. The submit path is proven only to the point of finding the
  submit control.
- **`inbox-scanner` has never succeeded on this host.** Its two daily runs fail on a
  missing token, so reply counts in the digest are not measurements of replies.
- **The 11 `opportunity-recon` test failures** are pre-existing and were not
  re-derived this round beyond the revert experiment (11 before, 11 after).
- **The 1,103 ledger rows span three schemas.** 164 rows predate schema 1 and carry
  no `at` timestamp. Comparisons across the whole file mix shapes.
