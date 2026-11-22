# CONTEXT PACK — context-pack-2026-11-19-round1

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

# FILE: research/audits/context-pack-2026-11-19-round1/STATE.md (lines 1,113)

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

# SECTION B-ASK

# FILE: research/audits/context-pack-2026-11-19-round1/ASK.md (lines 1,43)

# ASK — two decisions open, one owner

The operator (the Chair) owns both. Neither is answerable from the artefacts alone;
each needs a judgement about risk appetite or content.

## A. The résumé corpus is at its page-density limit

Nine of eleven résumés now fill 97.5–99.5% of a page against a 97% ceiling in
`lint_resumes.py`. The gate therefore fails 9 of 11 and no PDF may ship.

- **Population:** the 11 `.md` sources in `capabilities/identity/resumes/`.
- **Basis:** `check_density` measures the rendered PDF's text extent as a fraction of
  the page box.
- **Selection constraint:** the corpus was already at ~96–97% before the 2026-11-19
  figure corrections. The corrections changed same-length digit strings
  (7,168→7,120; 203→212; 1,170→1,211). In a proportional face (Helvetica) digit
  widths differ, so line breaks move and a corpus at the margin tips over.

Two options, and the choice is a content decision, not a mechanical fix:
1. Trim the prose of the nine bullets until each is under the ceiling.
2. Raise or remove the ceiling, accepting the risk the check exists to prevent
   (a spill to a second page, or a page too dense to scan).

## B. Does this host file applications, or only prepare them?

The executor is bridged and works to the submit button. Every live submit requires
`--approval` and `--reason` through the outbound gate. **No approval has ever been
given**, so the last mile is unproven.

- If this host **prepares**, the dry-run path is the intended steady state and the
  submit code should be left explicitly unreachable by default.
- If this host **files**, one supervised live submit is needed on a low-stakes
  posting to prove the confirmation probe reads the site's real response.

## C. Smaller, and answerable by anyone reading this pack

- `inbox-scanner` has no OAuth token at all (`Token file not found`), so replies are
  never classified and the digest's reply counts are stale. Needs a human to create
  a Gmail OAuth client with a `http://localhost` redirect.
- 11 pre-existing failures in `departments/opportunity-recon/tests/test_apply_stage.py`
  (decision-boundary assertions such as `'fallback' != 'refused'`). Proven
  pre-existing by reverting a one-line change and re-running. `opportunity-recon` is a
  pool member of this department, so the red suite will keep surfacing.

# SECTION C-LAW

# FILE: research/audits/context-pack-2026-11-19-round1/LAW.md (lines 1,44)

# LAW — the rules a proposal must survive, verbatim

These are the operator's standing constraints. A proposal that breaks one is not a
proposal.

1. **Acquisition only.** The department's objective is to acquire a job. Nothing in
   it may take an outbound action on the operator's behalf without an explicit,
   per-action approval.

2. **No outbound sends.** No email, message or application is sent without
   `--approval <token> --reason "<why>"`, checked by `outbound_gate.py
   --assert-closed` before any send.

3. **No salary-floor change without the Chair.** The standing anchors are:
   `salary_min_usd: 140000`, `first_offer_acceptance_floor_usd: 100000`,
   `salary_target_usd: 180000`, `anchor_depends_on_company: true`,
   `equity_min_pct: 0.25`, `equity_target_pct: 1.0`
   (`capabilities/identity/candidate-profile.yaml`). The $100k figure is a floor, not
   a target, and the anchor depends on the company.

4. **No re-arming `talent-*` lanes.**

5. **Outreach protocol (the operator's own words):** "Each outreach requires a
   separate research agent deployment and the outreach message synthesis only happens
   after ensuring that the outreach messages are grounded in that context."
   Enforced by `grounding.py check` → `lint_proposal.py`.

6. **One writer per database** (kernel law L3). Other capabilities open another's
   database read-only.

7. **Enumerations come from `vocab.py`** (L5). **Migrations are new files** (L6).

8. **A defect found by a real run gets a guard test and a ledger row in the same
   commit** (AGENTS.md). The ledger is `docs/REGRESSION.md`, checked by `holon lint`.

9. **Tests first** for any change to the graph, the contract, security or drivers
   (L9).

10. **Instance specifics stay out of the universal repo.** Hosts, paths, chat ids and
    keys live in `$HOLON_HOME`.

11. **Two stacks, never one.** Stack A is this kernel and overlay. Stack B is the
    operator's production venture runtime. A finding about one is never evidence
    about the other.

# SECTION D-EVIDENCE

# FILE: research/audits/context-pack-2026-11-19-round1/EVIDENCE.md (lines 1,33)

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

# SECTION E-ANALYSIS

# FILE: research/audits/context-pack-2026-11-19-round1/ANALYSIS.md (lines 1,92)

# ANALYSIS — the architecture under review

Six components, joined by files, each with one writer. The question this round asks
is whether that is *architected* or merely *accumulated*.

## A. The dependency chain, end to end

```
collect (kb.py)
   → score (kb.py / resume_variant.py)
      → queue (mass_apply.build_queue)
         → decide (apply_guards, outbound_gate, grounding, lint_proposal)
            → execute (bos_apply.py → bos shim → neo MCP → browser)
               → record (application_log.append)
                  → notify (daily_apply_digest)
```

Every arrow is a **file**, not a call: `kb/items/*.md`, a JSON array in memory,
`applications.jsonl`, an email. There is no shared process and no shared database
between the six. The only cross-process lock is
`~/.local/state/holon-kb.lock`, taken by the writers of the item store.

## B. The one-writer property, and where it is only nominal

| store | writer | readers |
|---|---|---|
| `kb/items/*.md` | `kb.py` + 4 guarded writers, serialised by flock | everything |
| `applications.jsonl` | `application_log.py` | `reconcile.py`, `repair_state_invariants.py`, `opportunity-recon/core/apply.py` |
| `unit_services` (DB) | `holon bylaws sync` | the kernel's smoke runner |
| `portfolio-measurements.json` | `federation/scripts/measure.py` | `lint_resumes.py`, `sync_engine_figures.py`, `ishan-parihar/scripts/gen_*.py` |
| résumé corpus | `sync_engine_figures.py` (+ hand edits) | `lint_resumes.py`, `render_resume.py` |

`kb.py` is the nominal writer of the item store, but five other scripts write the
same files. They are safe only because they all take the same `flock`. That is a
convention, not a mechanism: nothing prevents a sixth writer from forgetting it.

## C. Four mechanisms that were "enforced" and were not

Each of these looked like a control and was not one. They are the reason this round
exists.

1. **The résumé LOC rule** had three readers on three different paths; one of them
   (`~/Documents/github/my-projects/docs/audit/`) did not exist, so the tool whose
   whole job was to maintain the rule exited 0 doing nothing for months.
2. **The provenance gate** carried a hardcoded six-name alias table while the corpus
   cites seventeen projects. Eleven were never checked. Widening it found five
   drifting test counts that had survived every green gate.
3. **The unit health probes** are read from a database table whose only writer is
   `holon bylaws sync`. Editing the TOML that appears to define them changes nothing.
4. **The sent-marker** on the digest was written after the send, making the digest
   at-least-once. It is now at-most-once.

The common shape: **a control whose enforcement path was never traced end to end.**
In each case the artefact existed, read plausibly, and was not connected to the thing
it claimed to govern.

## D. Where the architecture is genuinely load-bearing

- **The outbound gate is real.** `outbound_gate.py --assert-closed` is checked before
  any send, and `bos_apply.py` routes a blocked apply to `needs-human` rather than
  sending. This is the one control that has been probed with a real refusal.
- **The ledger's superset row** (new schema + legacy aliases) means the three readers
  that predate schema 1 still work, without a second write. Verified: one attempt
  produces exactly one row.
- **The page pin** is the only state shared between apply processes, and it is the
  only thing that makes a multi-process apply a single-session apply.

## E. Structural observations the operator should weigh

1. **The résumé figure chain is a three-stage pipeline with a weekly timer, and its
   third stage currently fails.** Measure → sync → gate. The gate fails on density,
   which neither of the first two stages can fix. A pipeline whose last stage can be
   red for a reason no earlier stage owns is a pipeline with an unassigned
   responsibility.

2. **The item store's 14 statuses encode two different things.** `status` (lifecycle:
   new, applied, closed-lost) and `rejection_reason` (our gate vs their decision) are
   separate fields, but `application_status` mixes them, and `classify_outcomes.py`
   exists only to unpick one field after the fact. 367 of 574 items are `stale`, which
   is a statement about verification age, not about the job.

3. **Blockers are concentrated, not distributed.** 83 of 97 matched rows are blocked by
   one thing: `addressability_unverified`. The queue is not short of opportunities; it
   is short of verified contact paths. No amount of executor work changes that.

4. **Two smoke paths with different users.** `holon.toml` checks run as `ishanp`;
   `[[services]].health` runs as the agent user, who cannot read `/home/ishanp` at all.
   A probe that passes by hand as `ishanp` can fail in the kernel, and did.

5. **The digest is the only human-facing surface, and it carries the least reliable
   number.** Its reply counts come from an inbox scanner that has never succeeded on
   this host.
