# Task Ledger — Life-OS Logbook → Streams migration

Format: `N. [ ] <unit> — done when: <observable check> — depends on: <#s> — premises: <C#s>`

## Constraints (from the live Logbook contract, read 2026-11-08)

| ID | Constraint | Source |
|---|---|---|
| C1 | Never lose a value. Count before every move; additive before removal. | workspace law |
| C2 | Never rename a select/status option in place; never drop a relation before its values move. | api-traps record |
| C3 | Preserve page ids; never delete a row or a database. | workspace law |
| C4 | Sealed rows are never read for content and never written. | Logbook contract rule 1 |
| C5 | Key is unique among rows whose Status is not Void; a correct Key is written once and never changed. | Logbook contract rule 2 |
| C6 | `Type` always equals `Stream.Type`. | Logbook contract, TYPE LADDER |
| C7 | Access is never made less restrictive; it is only filled when empty. | Logbook contract rule 1 |
| C8 | Where the body is empty, leave Summary empty; Name is the summary. | Logbook contract rule 3 |

## Ledger

| # | Unit | Done when | Dep | Premises |
|---|---|---|---|---|
| 0 | [x] | Measure the live state: schema, row counts, Key collisions, marker count | – | C1 |
| 1 | [x] | Prove the runbook works: selftest green, all 33 classifier stream Keys exist live, both dry runs complete | 0 | C1 |
| 2 | [x] | Audit the plan against the contract; find the void rule destroys real events | 1 | C1, C5 |
| 3 | [x] | Prove the fix: patched dry run voids 41, not 380 | 2 | C1, C5 |
| 4 | [ ] | **Owner decides** the void rule and the Key repair | 3 | C5, C8 |
| 5 | [ ] | Patch `backfill_logbook.py`: content-aware void (body compared on ties), marker strip before the void decision, per-event Key repair with its own checkpoint namespace | 4 | C1, C2, C5, C8 |
| 6 | [ ] | Re-run the dry run; the plan voids only body-identical rows and the Key-repair set is exactly the rows that still collide | 5 | C5 |
| 7 | [ ] | `--apply --retype --limit 20`; inspect 20 pages in the Notion UI | 6 | C3 |
| 8 | [ ] | Full `--apply --retype`; checkpoint resumes if interrupted | 7 | C3 |
| 9 | [ ] | `verify_logbook.py` → 0 failed, 0 warnings on the retired-property set | 8 | C1 |
| 10 | [ ] | Phase D (still unscripted): retire `Logbook.Subtype`, `Week/Month/Quarter Label`, `Amount`, `Trajectory.Metric` — after step 9 | 9 | C2 |
| 11 | [ ] | Re-run the workspace-wide `verify_lifeos.py`; the Nov-7 Trajectory re-architecture is still green | 10 | C1 |

## Deliberately not done

| Unit | Why not | Evidence |
|---|---|---|
| Apply anything to the live workspace | Two irreversible data decisions are unresolved (B1, B2). The user asked for context first. | `_kernel/streams/CONTEXT.md` §5 |
| Move the scripts out of `/home/ishanp/Downloads/notion-work/` | That directory is read-only under the session sandbox; the patched copy lives in `_kernel/streams/run/` | write test failed |
| Script the Phase D removals | Phase D is explicitly gated on the verifier passing, and the drops need the count-then-move discipline the api-traps record demands | README §"Phase D" |
| Widen the classifier to the 1,225 unclassified rows | A typing decision, not a classification. The README already names the 399 Interaction rows as the user's call. | dry run, narrative candidates |
| Give `stream-interaction-connection` a classifier path | 0 rows match it. Whether the classifier or the stream is wrong is a design call. | streams dump |
| Repair the 452 Keys without an owner decision | The contract protects a correct Key from being edited; these are wrong, but the replacement format is the owner's. | CONTEXT §6 |
