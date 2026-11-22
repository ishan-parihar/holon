# CONTEXT PACK — context-pack-2026-11-19-joboutreach

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: `# SECTION <NAME>` or `# FILE: <path> (lines a,b)`. A finding that rests on a figure
  must name its anchor and keep the figure's evidence class (`[LIVE]`, `[CERT]`, `[IN-SAMPLE]`,
  `[PRIOR]`, `[UNCONFIRMED]`). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
  nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
  judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.


# SECTION A-STATE

# FILE: research/audits/context-pack-2026-11-19-joboutreach/A-STATE.md (lines 1,28)

# A-STATE — the job-outreach pipeline of the Holon runtime

One department, `career-pipeline`. Its objective is to land its operator a job above
$100k. Six components joined by files, each with one writer.

1. **Collection/scoring** — `departments/career-pipeline/kb/kb.py` writes
   `kb/items/*.md`, one markdown file per posting. 574 items.
   `save_item` is a read-modify-write of a whole file.
2. **Queue** — `capabilities/outreach-ops/mass_apply.py::build_queue(items=…)`, a pure
   function of the items it is given.
3. **Decide** — `outreach_gate.py --assert-closed`, `grounding.py check`,
   `lint_proposal.py`.
4. **Execute** — `scripts/bos_apply.py` → `~/.local/bin/bos` (a 7-subcommand shim) →
   `bos-remote.py` → BrowserOS neo MCP → a real browser. A sticky page pin at
   `~/.local/share/bos/page.pin` keeps one application on one tab.
5. **Record** — `capabilities/outreach-ops/application_log.py`, the single writer of
   `departments/career-pipeline/data/applications.jsonl` (schema 1, append-only).
6. **Notify** — `scripts/daily_apply_digest.py`, 11:00 daily, at-most-once.

Timers: `holon-liveness` 06:32, `resume-variant` Mon 06:20, `resume-figures` Mon 06:40,
`holon-feed-bridge` 06:45, `inbox-scanner` 09:00/18:00 (failing), `daily-apply-digest`
11:00, `holon-tick` every 2 min.

**Round-7 changes, just landed:** `write_item` is now atomic (temp + `os.replace`);
`kb_base.file_lock()` serialises KB read-modify-writes on its own lock file; all seven
mutating `kb.py` commands carry a `@transactional` decorator; `application_log report`
prints a status tally that reconciles; the digest refuses to present reply counts when
the inbox scanner has not succeeded within 36h.

# SECTION B-ASK

# FILE: research/audits/context-pack-2026-11-19-joboutreach/B-ASK.md (lines 1,17)

# B-ASK — what is open, and who owns it

**A. Is the architecture right, or only complete?** (the operator's question)
Six correct components are not the same as a system whose mechanisms compose. The
pipeline has one human-facing surface (the digest) and one irreversible action (a
live application submit) that has never been taken.

**B. The résumé corpus is at its page-density limit.** (operator's decision)
9 of 11 PDFs fill 97.5–99.5% of a page against a 97% ceiling. Trim the bullets, or
raise the ceiling.

**C. Does this host file applications, or only prepare them?** (operator's decision)
The executor reaches the submit button. Every live submit needs `--approval` through
the outbound gate. No approval has ever been given.

**D. Blocked, needs a human:** the `inbox-scanner` has no OAuth token
(`Token file not found`), so replies are never classified.

# SECTION C-LAW

# FILE: research/audits/context-pack-2026-11-19-joboutreach/C-LAW.md (lines 1,21)

# C-LAW — the rules a proposal must survive, verbatim

1. **Acquisition only.** Nothing takes an outbound action without an explicit,
   per-action approval.
2. **No outbound sends** without `--approval <token> --reason "<why>"`, checked by
   `outreach_gate.py --assert-closed` before any send.
3. **No salary-floor change without the Chair.** `salary_min_usd: 140000`,
   `first_offer_acceptance_floor_usd: 100000`, `salary_target_usd: 180000`,
   `equity_min_pct: 0.25`, `equity_target_pct: 1.0`
   (`capabilities/identity/candidate-profile.yaml`). The $100k figure is a floor, not a
   target.
4. **No re-arming `talent-*` lanes.**
5. **Outreach protocol (the operator's own words):** "Each outreach requires a separate
   research agent deployment and the outreach message synthesis only happens after
   ensuring that the outreach messages are grounded in that context."
6. **One writer per database** (kernel law L3).
7. **Enumerations come from `vocab.py`** (L5). **Migrations are new files** (L6).
8. **A defect found by a real run gets a guard test and a ledger row in the same
   commit.**
9. **Instance specifics stay out of the universal repo.**
10. **Two stacks, never one.** A finding about one is never evidence about the other.

# SECTION D-EVIDENCE

# FILE: research/audits/context-pack-2026-11-19-joboutreach/D-EVIDENCE.md (lines 1,27)

# D-EVIDENCE — measured figures, with population, basis and owner

All measured 2026-11-19. `measure.sh` in this directory re-derives E1, E2, E3, E5.

| # | figure | population | basis | class | owner |
|---|---|---|---|---|---|
| E1 | 1,103 rows; reconciled 1103/1103 | rows in `applications.jsonl` | line count vs the status tally | [LIVE] | `application_log.py report --limit 0` |
| E2 | 704 failed / 211 dry-run / 141 submitted / 34 needs-human / 3 (none) / 3 sent / 2 submitted-unconfirmed / 1 each of 3 others | the 1,103 rows | `status` field | [LIVE] | same |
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

# SECTION E-ANALYSIS

# FILE: research/audits/context-pack-2026-11-19-joboutreach/E-ANALYSIS.md (lines 1,54)

# E-ANALYSIS — the architecture, and what is wrong with it

## The shape

```
collect (kb.py) → score → queue (mass_apply) → decide (gate/grounding)
   → execute (bos_apply → shim → neo → browser) → record (application_log)
      → notify (daily_apply_digest)
```

Every arrow is a **file**, not a call. No shared process, no shared database. The only
cross-process lock was a `flock` in three systemd units — until this round, when the
write primitive took its own.

## What is load-bearing and real

- **The outbound gate.** `outreach_gate.py --assert-closed` is checked before any send,
  and a blocked apply routes to `needs-human` rather than sending. Probed with a real
  refusal.
- **The superset ledger row.** One row per attempt carries new schema plus legacy
  `url`/`timestamp`, so three older readers still work with no second write. Verified:
  one attempt produces exactly one row.
- **The page pin.** The only state shared between apply processes; the only thing that
  makes a multi-process apply a single-session apply.

## Defects found and fixed, in order

1. The résumé LOC rule had three readers on three paths; one path did not exist, so the
   tool whose job was to maintain the rule exited 0 doing nothing.
2. The provenance gate carried a 6-name alias table while the corpus cites 17 projects;
   11 were never checked, and widening it found 5 drifting test counts.
3. Unit health probes are read from a DB table whose only writer is
   `holon bylaws sync`; TOML edits did nothing.
4. The digest's sent-marker was written after the send (at-least-once).
5. `write_item` was a bare `write_text` (torn writes) and `kb.py` took no lock (lost
   updates).
6. `report` had no tally, and `f"{status:<21}"` crashed on a row with no status.
7. The digest presented reply counts from a scanner that has never run.

## Defects still open

- **`build_queue(limit=20)` hides 11 of 13 ready rows** behind blocked higher-scoring
  ones. The CLI default misleads; `limit=0` is required to see the truth.
- **83 of 97 matched rows are blocked by one cause**, `addressability_unverified`. The
  queue is not short of opportunities; it is short of verified contact paths.
- **Two smoke paths with different users.** `holon.toml` checks run as `ishanp`;
  `[[services]].health` runs as the agent user, who cannot read `/home/ishanp` at all.
- **The digest is the only human-facing surface and carries the least reliable number.**
- **Status mixes two things.** `status` (lifecycle) and `rejection_reason` (our gate vs
  their decision) are separate, but 367 of 574 items are `stale`, a statement about
  verification age, not about the job.
- **A pipeline whose last stage can be red for a reason no earlier stage owns.** The
  résumé chain is measure → sync → gate; the gate fails on density, which neither
  earlier stage can fix.
