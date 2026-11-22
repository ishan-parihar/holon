# STATE — the job-outreach pipeline as built (2026-11-19)

Holon is an agentic-organisation runtime. This pack covers one department:
`career-pipeline`, whose objective is to land its operator a job above $100k.

The pipeline is six components joined by files. Each has exactly one writer.

## 1. Collection and scoring — `kb/`

`departments/career-pipeline/kb/kb.py` is the single writer of the item store
(`kb/items/*.md`, one markdown file per posting with a YAML header).

- 574 items on disk.
- `status` spread: stale 367, new 67, closed-lost 51, skipped 27, applied 15,
  email-fallback 13, and single digits for the rest.
  Owner: `grep -h '^status:' kb/items/*.md | sort | uniq -c`.

`resume_variant.py`, `classify_outcomes.py`, `liveness.py` and `adaptive_recover.py`
are readers/writers of the same store, serialised by a shared `flock` on
`~/.local/state/holon-kb.lock` because `kb.py` rewrites whole files with no lock of
its own.

## 2. Queue — `capabilities/outreach-ops/mass_apply.py`

`build_queue()` is a pure function of the items it is given. It takes `items=`
(added 2026-11-19; before that the digest monkeypatched the loader).

Current output over the open statuses:
- 97 rows matched, **13 ready**, blockers `addressability_unverified` 83,
  `manual_linkedin_session` 13, `liveness_blocked` 2.
- Default `limit=20` shows 2 ready, because the highest-scoring rows are the
  blocked ones. This is why `--limit 0` is required to see the true count.
  Owner: `mass_apply.build_queue(statuses=ops_common.OPEN_STATUSES, limit=0)`.

## 3. Executor — `scripts/bos_apply.py`

Drives a real browser through an application form.

`bos_apply.py` → `~/.local/bin/bos` (a 7-subcommand shim added 2026-11-18) →
`~/.local/bin/bos-remote.py` → BrowserOS neo MCP on `127.0.0.1:9010`.

- The shim keeps a **sticky page pin** at `~/.local/share/bos/page.pin`, so one
  application stays on one browser tab across processes.
- The pin is cleared on any error response, because the neo helper's stale-page
  recovery covers `navigate/snapshot/read/grep/wait/evaluate` but **not** `act` or
  `upload`.
- Egress is checked locally first (residential IP), falling back to the VPS probe.
- Every attempt writes one row to the ledger (below) in both the new schema and the
  legacy field names, because `reconcile.py` reads `url` and
  `repair_state_invariants.py` reads `timestamp`.

## 4. Ledger — `capabilities/outreach-ops/application_log.py`

The single writer of `departments/career-pipeline/data/applications.jsonl`
(schema 1, append-only). One row per attempt.

- 1,103 rows: failed 704, dry-run 211, submitted 141, needs-human 34.
- 137 of 141 `submitted` rows carry a confirmation string.
  Owner: `application_log.py report`.
- `report --unreviewed` lists what needs a human; `verify` lists evidence paths that
  no longer exist.

Five older copies of this log (1,839 rows) were archived to
`backups/pre-canonical-log-20261119/` on 2026-11-19; the canonical file is the only
one any live path reads.

## 5. Digest — `scripts/daily_apply_digest.py`

Emails the operator a 20-minute apply window at 11:00 daily via `gog`.

- **At-most-once**: the sent-marker is written *before* the send and removed if the
  send fails. A crash mid-send leaves `sending …` in the marker and the next run
  says "was in flight (may not have sent)".
- The apply section is sourced from `build_queue(items=…)`, so the digest and
  `mass_apply queue` cannot disagree.
- The KB view is written only after a successful send.

## 6. Résumé corpus and its figures

Three components, one path (all fixed 2026-11-19):

- `federation/scripts/measure.py` — the figure engine. Writes
  `federation/docs/audit/portfolio-measurements.json` (schema 1, 76 repos).
- `sync_engine_figures.py` — rewrites every attributed figure in the corpus to the
  engine's current row. Maintains **LOC and test counts**. Skips lines that name
  their own scope (`at the kernel`, `at HEAD`).
- `lint_resumes.py` — the gate. Twelve checks, including `check_figure_truth`
  (per-repo figures vs the engine) and `check_freshness` (PDF newer than source).

`resume-figures.timer` runs all three weekly, Mondays 06:40.

## 7. Timers

| unit | when | what |
|---|---|---|
| `holon-liveness` | 06:32 | tag dead postings |
| `resume-variant` | Mon 06:20 | per-posting résumé variant |
| `resume-figures` | Mon 06:40 | measure → sync → render → gate |
| `holon-feed-bridge` | 06:45 | KB writes (shares the flock) |
| `inbox-scanner` | 09:00, 18:00 | classify replies — **failing, no token** |
| `daily-apply-digest` | 11:00 | the digest |
| `holon-tick` | every 2 min | heartbeat |

## 8. Two smoke paths, and a trap

There are two independent smoke definitions:
`holon.toml [smoke.dept.career-pipeline].checks` (30 checks, run as `ishanp`) and
`bylaws/units/*.toml [[services]].health` (run by the kernel as the **agent user**).

**The trap, measured 2026-11-19:** unit services are read from the
`unit_services` table in `execution/runtime/work.db`, and `holon bylaws sync` is its
**only** writer. Editing `bylaws/units/*.toml` changes nothing in the running kernel
until that command runs. Three probes warned for two rounds because of this.
