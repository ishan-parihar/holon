# Claim Register — Life-OS Logbook → Streams recon

`[V]` verified against the live API this session · `[D]` derived from verified
data · `[R]` reported by the scripts' docs, not independently confirmed ·
`[G]` a judgement call, named as such.

| Claim | Tag | Source | Unit |
|---|---|---|---|
| Logbook has 7,984 rows / 23 properties; Streams 33 / 18; Trajectory 1,071 / 34; Synthesis 365 / 15; Atlas 77 / 22 | V | `GET /v1/data_sources/{id}` + full pagination | 0 |
| The Streams database was created 2026-11-07T16:10Z, last edited 21:03Z | V | `created_time` / `last_edited_time` on the data source | 0 |
| Logbook.Status = Captured on 7,984/7,984; Stream set on 0; Source empty on 7,984 | V | full Logbook query | 0 |
| Access: 116 Sealed, 7,868 empty | V | full query | 0 |
| Subtype / Value / Unit populated on 996 rows (the money spine) | V | full query | 0 |
| 34 Keys are shared by 452 rows; every one ends in a 6-hex import-batch suffix | V | full query + regex | 0 |
| All 34 duplicated Keys carry the batch suffix; 452 rows sit under them | V | `key_audit.py` | 2 |
| `backfill_logbook.py --selftest` passes 17/17 | V | run, offline | 1 |
| All 33 stream Keys named by the classifier exist live with matching Type/Shape/Unit/Access | V | classifier tables vs. live Streams dump | 1 |
| The dry run completes against the live workspace and yields a self-consistent plan | V | two dry runs (with and without `--retype`) | 1 |
| `verify_logbook.py` pre-migration: **1 FAIL, 7 warnings**. The FAIL is "Keys unique among non-Void rows (34 duplicated)" | V | run against the live workspace | 0 |
| The five retired properties still exist (Phase D pending) — WARN, as designed | V | verifier output | 0 |
| The script's void rule (Key+Name+Date) marks 380 rows; content-aware (Key+Name+Date+Summary) marks 41 | V | `content_audit.py` over the live rows | 2 |
| The largest colliding group holds 125 rows under one Key/Name/Date with 117 distinct Summaries | V | live rows | 2 |
| 326 of the 380 are not duplicates — their page bodies differ and are real events | V | 452 page bodies read live | 2 |
| Of the 41 content-identical rows, 36 have identical bodies and 5 differ (`Name on WA: Su/sa/Ra`) | V | bodies read live | 2 |
| The duplicate Key shape comes from the Nov-6 backfill, which wrote one Key per import batch (`_kernel/plan.json`, job `backfill_log`) | V | `_kernel/plan.json` | 2 |
| Patching the group key to include Summary drops the void count 380 → 41 and raises Filed 5,923 → 6,006 | V | patched dry run against live data | 3 |
| After voiding only the 41, 28 Keys remain shared by 405 rows | V | `projection.py` | 3 |
| 244 of those 405 rows have a distinct 40-char Summary slug; the other 161 need a disambiguator | V | `projection.py` | 3 |
| The `<!-- notion:… -->` body marker is **not** a per-row id: 175 of 452 carry one, only 169 distinct | V | bodies read live | 3 |
| The Key batch suffix is **not** the marker prefix (`3c5c18` vs `3c3c18`) | V | same | 3 |
| Summary blanks are safe: 29 of 30 sampled rows have an empty body; the 30th's body is `Name + marker` | V | bodies read live | 2 |
| Contract rule 3 backs the blank ("Where the body is empty, leave Summary empty; Name is the summary") | V | Logbook data-source description | 2 |
| 875 rows need an Involves the Atlas resolves only 366 of; 43 are Interval without a `Date.end` | V | `content_audit.py` + the retype dry run | 0 |
| Date shapes: 5,986 start+end, 1,934 point, 64 no date | V | full query | 0 |
| The unclassified 969 split Interaction 399 / Activity 351 / Mind 248 / Diet 221 / System 35 | V | dry run + live rows | 0 |
| The `--retype` set is 2,517: Activity→Work 1,314, →Interaction 875, →Mind 253, →Diet 75 | V | dry runs | 0 |
| 3 streams are `Status=Draft` (body-symptom, body-vitals, mind-mood), all `Access=Sealed` | V | Streams dump | 0 |
| `stream-interaction-connection` is Active and Measured By, but no classifier path reaches it — 0 rows ever match | V | classifier tables vs. live Streams | 0 |
| `NOTION_TOKEN` is not set in the shell; the `ntn` CLI is authenticated to the workspace and its token supplies it | V | `ntn whoami` + a successful full read | 0 |
| `/home/ishanp/Downloads/notion-work/` is read-only under the session sandbox; the workspace scratch is writable | V | write test | 0 |
| The Nov-7 Trajectory re-architecture (the `_kernel/` ledger) is the immediately preceding phase and is green as of 2026-11-07 17:58 | R | `_kernel/verify_trajectory.txt`, `_kernel/verify_lifeos.txt` | 0 |
| Repairing 405 wrong Keys is a repair, not a forbidden edit | G | the contract protects a *correct* Key from being edited; these were never per-event | 3 |
| The 5 body-differing rows should not be voided | G | a body difference is a content difference | 2 |
| The 969 (corrected: 1,225) unclassified rows are the owner's typing decision, not a classifier gap | G | the README names the 399 Interaction rows explicitly | 0 |
