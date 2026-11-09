# Operational context — /home/ishanp/Downloads/notion-work/

Date: 2026-11-08. Method: live read-only measurement through the Notion REST API
(the `ntn` CLI's already-authenticated token supplies `NOTION_TOKEN`; nothing was
written to the workspace by this recon — see "What this recon wrote").

## 1. What these scripts are

Four files, one job: migrate the **Logbook** database in the live **Life-OS**
Notion workspace (`Ishan Parihar's Notion`) onto the **Streams** taxonomy.

| File | Role |
|---|---|
| `notion_min.py` | paced stdlib Notion client: `/data_sources` query + patch, 3 req/s, 429 back-off, always sends `page_size`. Hard-codes the 5 data-source ids. |
| `backfill_logbook.py` | the migration. **Dry run by default.** Classifies each Logbook row's title to a stream `Key`, fills `Source=Legacy`, strips `<!-- notion:… -->` import markers out of `Summary`, blanks `Summary` when it equals `Name`, links `Involves` from the Atlas, and sets `Status=Filed` when the stream's requirements are met. |
| `verify_logbook.py` | read-only acceptance check (25 schema + 11 data + goal checks). Exit 1 on any FAIL. |
| `README.md` | the runbook: selftest → dry run → trial 20 → full → `--retype` second pass → verify → Phase D. |

The architecture they target is **already live**. The `Streams` database
(`8c87cf6a-aea6-467d-9c6d-1a7e382be21b`, data source `cdda13f1-…`) was created
2026-11-07T16:10Z (21:40 IST) and last edited 2026-11-07T21:03Z. Phases A–C of
the re-architecture (schema) shipped before these scripts were written; the
Logbook's own description now says *"Retiring (Phase D, do not write them):
Subtype … Week/Month/Quarter Label … Amount"*.

## 2. Measured live state (2026-11-08, all rows read through the API)

```
Logbook        7,984 rows · 23 properties
Streams           33 rows · 18 properties (30 Active, 3 Draft: body-symptom,
                      body-vitals, mind-mood)
Trajectory     1,071 rows · 34 properties  (Measures + Metric both exist)
Synthesis        365 rows · 15 properties  (Drawn From ↔ Logbook.Distilled Into)
Atlas             77 rows · 22 properties
```

Data state, before the backfill:

| measurement | value |
|---|---|
| `Status` | **Captured on all 7,984** |
| `Stream` relation | **set on 0 rows** |
| `Source` | **empty on all 7,984** |
| `Access` | Sealed 116 / empty 7,868 |
| `Subtype` / `Value` / `Unit` | populated on 996 rows (the money spine) |
| `Key` | 34 Keys shared by 452 rows |
| `Summary` markers | 198 rows carry `<!-- notion:… -->` |
| duplicate Keys among non-Void rows | **34** |

So: **the schema phases are done and the data phase has never run.** No
`backfill_checkpoint.json`, `plan.json` or `narrative_candidates.csv` exists in
the script directory.

## 3. The runbook is reachable and the scripts pass their own gate

- `backfill_logbook.py --selftest` → **passed** (17/17 classifier cases).
- Every one of the 33 stream Keys the classifier names **exists** in live
  Streams, with matching `Type`/`Shape`/`Unit`/`Access`/`Needs Involves`.
- Both dry runs (pass 1, and `--retype`) completed against the live workspace
  and produced coherent, self-consistent plans.

## 4. What the apply would do, as written today

Pass 1 (`--apply`): 3,992 Filed · 2,517 held for `--retype` · 6,869 Summary
blanks · 7,488 `Source=Legacy` · 28 marker strips · 48 Involves links ·
**380 rows Voided** · 7,868 pages written.

`--retype` second pass: 5,923 Filed · 2,517 retyped · 366 Involves links ·
969 left Captured · 158 narrative candidates · **still 380 Voided**.

### The fix, proved

A one-line change to the duplicate rule — add `Summary` to the group key, so a
duplicate must share Key **and** Name **and** Date **and** content — changes the
plan to:

| | as written | patched |
|---|---|---|
| rows Voided | **380** | **41** |
| Filed | 5,923 | 6,006 |
| `Source=Legacy` | 7,488 | 7,827 |
| Summary blanks | 6,869 | 6,952 |
| markers stripped from Summary | 28 | 160 |
| left Captured | 969 | 1,225 |
| narrative candidates | 158 | 187 |
| pages written | 7,868 | 7,868 |

The 339 recovered rows are real events and now flow through classification
(+83 Filed, +256 left Captured for a human). The 41 remaining Void rows are
content-identical re-imports. 36 of those 41 have byte-identical bodies; the
other **5 differ** in the body (`… Name on WA: Su…` vs `… sa…` vs `… Ra…`), so
even 41 is 5 too many — a body comparison on ties is the safe rule.


## 5. Two things block the run — both are defects, not judgement calls

### B1. The duplicate rule voids 326 real events

The void rule is *"same Key AND same Name AND same Date"*, keep the
earliest-created. Measured on live data:

| rule | rows voided |
|---|---|
| as written (Key+Name+Date) | **380** |
| content-aware (Key+Name+Date+Summary) | **41** |

All 34 duplicated Keys end in a 6-hex **import-batch** suffix
(`-3c5c18`, `-3c4c18`, `-3c3c18`, …). The Nov-6 Key backfill wrote **one Key per
import batch** rather than per event, so a journal page imported as 125 entries
produced 125 rows sharing one Key, one generic `Name` (`Entry — 2026-08-02`)
and one Date — with **117 distinct Summaries** (every body read from that group
is distinct too). The script's rule reads that as one duplicate group and voids
124 of them.

Confirmed loss: 326 of the 380 are not duplicates (bodies read live).
Of the 41 that are content-identical, 36 have identical bodies and **5 differ**
(`… Name on WA: Su…` vs `… sa…` vs `… Ra…` — they are different source pages
that share a title).

### B2. verify_logbook.py cannot pass either way

It checks *"Keys unique among non-Void rows"*. That **fails today** (34
duplicated). Voiding all 380 makes it pass but destroys the 326 events. Voiding
only the 41 true duplicates leaves 405 rows across 28 Keys still colliding, so
the verifier still fails. There is no path through the current scripts that
both preserves the data and satisfies the verifier.

## 6. The missing step: a per-event Key repair

The Logbook's own contract says: *"Key is a stable machine key
`log-<yyyymmdd>-<slug>`, written once and never changed. It is unique among rows
whose Status is not Void."* Reality violates that promise for 452 rows, because
those Keys were never per-event.

Measured repair surface:

| | |
|---|---|
| duplicated Keys today | 34 over 452 rows |
| after voiding the 41 true duplicates | 28 Keys still shared by **405 rows** |
| of those 405, rows whose 40-char Summary slug is distinct | 244 |
| the remaining 161 | distinctness lives in the trailing `<!-- notion:… -->` marker, or the rows share Summary text and differ only in body |

Guardrails a repair must respect: a repaired Key must stay
`log-<yyyymmdd>-<slug>`, must be **deterministic and idempotent** (re-running
must produce the same Key), must collide-proof the 161 marker/identical rows
(e.g. a short content hash or the row's own page id as the disambiguator), and
must be **recorded** — the contract's "never changed" is a promise against
editing a *correct* Key; 405 Keys are wrong and repairing them is a repair, not
an edit.

## 7. Also worth deciding before the run

| item | finding |
|---|---|
| Summary blanks | **safe.** 29 of 30 sampled rows have an empty page body; the 1 exception's body is just `Name + marker`. Contract rule 3 backs blanking. Largest single write: 6,869 rows as written, 6,952 under the corrected plan. |
| Marker strip scope | the script strips markers from `Summary` only. **The bodies still carry them** (`<!-- notion:3c3c18ce-… -->`). 160 rows get a Summary strip under a corrected run. |
| The 5 "identical Summary, different body" rows | safest to *not* void — treat a body difference as a real difference. |
| 3 streams are `Status=Draft` | correctly not Filed (the script's `s["status"] != "Active"` guard). **3** are Draft: `stream-body-symptom`, `stream-body-vitals`, `stream-mind-mood` (all also `Access=Sealed`). The other 30 are Active. |
| `stream-interaction-connection` (Active, Needs Involves, Measured By) | **0 rows ever match it** — no classifier path exists. Needs a decision (activate the classifier or leave it). |
| rows left Captured | 969 as written, **1,225** under the corrected plan. Interaction 399, Activity 351, Mind 248, Diet 221, System 35. Names like `2026-08-10-meal-003 — roti, paneer, milk` are fileable by hand; the README already says the 399 Interaction rows are research notes. |
| `--retype` is not optional for 2,517 rows | Activity→Work 1,314 · Activity→Interaction 875 · Activity→Mind 253 · Activity→Diet 75. The contract says `Type` always equals `Stream.Type`, so pass 2 is required for the contract to hold. |
| 596 rows get a Stream but stay Captured (retype run) | 875 rows need an Involves and the Atlas resolves only 366 of them; 43 are Interval without a `Date.end`. That is enrichment work, not migration work. |

## 8. Remaining work, in order

1. **Decide B1 + B2 with the owner** — the void rule and the Key repair. Both
   are data decisions the scripts do not encode. Nothing should be applied
   until there is an answer.
2. Patch `backfill_logbook.py`: content-aware duplicate rule (Key+Name+Date+
   Summary, body compared on ties), strip markers **before** the void decision,
   and add the per-event Key repair with a checkpoint namespace of its own.
3. Re-run the dry run; confirm the plan's void count = 41 or less and that the
   Key-repair set is 405 rows.
4. `--apply --limit 20`, inspect in the Notion UI.
5. `--apply --retype --limit 20`, inspect.
6. Full `--apply`, then `--apply --retype`.
7. `verify_logbook.py` → must reach **0 failed**.
8. Phase D (still unscripted): remove `Logbook.Subtype`, `Week/Month/Quarter
   Label`, `Amount`, and `Trajectory.Metric` — **after** the verifier passes.
   Never drop a relation before its values move (see the Life-OS api-traps
   record).
9. Re-run `verify_lifeos.py` (the workspace-wide verifier) to confirm the
   Trajectory re-architecture from Nov 7 is still green after the Logbook moves.

## 9. What this recon wrote

Only files under the session workspace:
`_kernel/streams/{recon.py, streams_rows.json, logbook_rows.json, run/}`.
Read-only against Notion — **no page was created, patched, or trashed.**
