# Integration audit and repair: the job-outreach pipeline

**2026-11-18.** Three parallel audits were commissioned (redundancy, seams, AOS conformance).
One returned nothing usable, so the redundancy and seam work below was traced by hand against
live code and live data. Every number here was measured, not read from a document.

## The headline: the queue was lying about its own size

`mass_apply.py` ranked and gated on `visa_eligible`, and that field is **born true** in
`kb/kb.py:121`. Nothing computed it. Measured on the live queue before repair:

| | stored field | real assessment |
|---|---|---|
| true | **563** | 72 |
| false | 2 | 1 |
| unknown / unset | 6 | **498** |

So 563 items claimed to be addressable when only 72 were. `mass_apply` reported **157 of 174
rows READY**. After repair it reports **25 of 174 READY**, with 143 flagged
`addressability_unverified`.

The 157 was not a small error. It was the difference between a 25-item actionable pool and a
157-item pool that would have been worked and bounced.

## What was repaired

### 1. Ranking treated unverified as verified

`mass_apply.py` had `visa_rank = 0 if row.get("visa_eligible") is not False else 1`, a
two-level test where only an explicit `False` lost priority. Since the field is born `True`,
that put every unassessed item in the top tier.

Replaced with a three-level `visa_rank()`: verified true = 0, never assessed = 1, verified
false = 2. Four guard tests added in `test_mass_apply.py::VisaRankTest`.

### 2. Unverified rows were invisible

A row resting on the birth default looked identical to a checked one. `mass_apply` now appends
`addressability_unverified` to the blocker list, so a human sees which rows are unproven.
It is a flag rather than a hard block: refusing 498 items would empty the pipeline, and the
point is to rank honestly, not to stop.

### 3. The field itself was never assessed

Ran `addressability.py write --domain job`. **499 changes**: 491 `true -> unknown`, 4
unset -> unknown, 2 `false -> unknown`, 1 `true -> false`, 1 `unknown -> true`.

Stored distribution is now 498 unknown / 72 true / 1 false, which matches the assessment.

Backup of the pre-change items: `/tmp/kb-items-backup-20261118` (572 files).

## The structural finding no repair touches: two populations

| store | rows |
|---|---|
| `opportunity-recon/data/opportunities.db` | **977** |
| career-pipeline KB (`kb/items/*.md`) | **571** |
| URL overlap | **44** |
| recon only | 933 |
| KB only | 509 |

The two stores are nearly disjoint. 933 opportunities recon found have never become KB items,
so no downstream stage ever sees them; 509 KB items are not in recon. There is no sync in either
direction. This is the largest single fragmentation in the pipeline and it is **not fixed
here**, because choosing which store is authoritative is a design decision, not a repair.

## The "one writer" claim, checked

`ops_common.py` says `kb/kb.py` is the one writer of the item store and that it keeps it that
way. I expected this to be false and it is **true**: every writer, including `ops_common`
itself, shells out to `kb.py update --field k=v`. `addressability.py:192`, `liveness.py`,
`enrich_drafts.py`, `engine_loop.py`, `adaptive_recover.py` and the rest all go through the one
CLI. Law 3 holds. My earlier suspicion of six competing writers was wrong.

## Not yet audited

The AOS-conformance and seam audits were still running when this was written. Their reports
will land as `AUDIT-AOS-CONFORMANCE.md` and `AUDIT-SEAMS.md` if they complete.

## What this changes for outreach

The actionable pool is **25 rows**, not 157. That is the honest number. The other 143 need a
research agent to assess addressability from the posting text before they can be worked, which
is exactly what the research-gated-outreach protocol requires anyway.

---

## Seam audit findings repaired (2026-11-18, same session)

`AUDIT-SEAMS.md` (11 ranked, every one traced to a command) identified the critical breaks.
The two one-constant defects are repaired:

1. **`enrich_drafts.py` could find no CLI.** `_organism_root()` required a directory holding
   BOTH `ventures/` and `foundations/`, which nothing on this host has, so it always fell back
   to a hardcoded default and looked for `foundations/opportunity-recon/bin/opprecon`, which
   does not exist. Every brief fetch failed; through `engine_loop` it surfaced as
   `enrich_drafts failed (rc=1)` with exit 0, so a monitor was green over a dead phase.
   **Fixed:** walks for the instance root holding `departments/opportunity-recon/bin/opprecon`
   (which `engine_apply.py:76` already used by absolute path). Dry-run is now clean: 53
   recon-sourced items, all already carrying drafts, 0 to write, 0 failures.

2. **`feed_bridge.py` targeted a nonexistent consumer tree.** Both consumers pointed at
   `$ORGANISM/ventures/{career-pipeline,freelance-agency}/kb`, which does not exist. `kb_index()`
   globbed a missing dir and returned an empty dict, so dedup was vacuous, and `--commit` would
   have written to a nonexistent `kb.py`. The only invocation anywhere was a retired Paperclip
   cron brief marked dormant. **Fixed:** both now point at `departments/<repo>/kb` (both verified
   present with `kb.py`). `--dry-run` now resolves 53 recon rows as already present instead of
   42 phantom "new" rows, which independently agrees with `enrich_drafts`' count of 53.

3. **Two vocabularies for one fact: `status: stale` vs `liveness: dead`.** `liveness.py:190`
   writes `status: stale` when it proves a posting dead. `OPEN_STATUSES` listed `stale`, so
   `mass_apply` offered 329 parked items as READY-class and `--open-only` could not exclude
   them. **Fixed:** `stale` moved to `TERMINAL_STATUSES` in `ops_common.py` and `DEAD` in
   `mass_apply.py` now derives from it. Measured effect on the ATS queue: candidates 174 -> 55,
   READY 25 -> 10, with 45 explicitly flagged `addressability_unverified`.

   The remaining 329 rows carry `liveness` unset. They predate the liveness scan and are not
   evidence either way. They should be liveness-scanned before reuse; a run at min-score 40
   earlier returned all `unknown` because the proxy was dead (liveness fails closed, which is
   correct).

### Still open, and why

- **The FSM has decorative phases.** `discover` returns a constant, `score` looks for
  `score_lead.py` in `scripts/` where it does not exist, `track` and `outcome` return count
  strings without calling `engine_track.py` / `engine_outcome.py`. Four of six phases have no
  writer. Deleting or implementing them is a design decision, not a repair.
- **`connect_note.py` has no liveness gate** (it only excludes TERMINAL_STATUSES) and would
  queue LinkedIn notes against proven-dead postings. Same `stale` fix applies and needs its own
  guard test; not done here.
- **The offer store is a dead end.** Offers land in `offers/*.json` and no KB field is written,
  so the `outcome` phase can never fire on an offer; it runs on rejection alone.
- **Recon and the KB remain two disjoint populations** (44 URLs in both of 977 / 571). Choosing
  which is authoritative is the decision that must be made before any sync is built.

---

## AOS conformance repairs (2026-11-18, same session)

`AUDIT-AOS-CONFORMANCE.md` (749 lines, BLIND > LIAR > COSMETIC) was the third audit. What I
repaired, and what is left:

### Fixed

1. **The four new manifests were born unreadable to the agent user** (mode 600 or 644 with an
   explicit `---` ACL). `cap graph` showed 28 units and none of the four. Fixed: mode 644 plus
   `u:<agent>:r-x` on all four, and verified `units.py:load()` now parses **32 manifests with 0
   problems** — offer-desk (3 services), outreach-ops (6), addressability (1), posting-liveness (1).
2. **`skills/@career-pipeline` was untraversable** (the named ACL on `skills/` was `r--`, so the
   mask stripped `x`). All 17 SKILL.md files were unreadable by the agent. Fixed the ACL; 17/17
   now readable.
3. **`outreach-ops.toml` declared bare unit names** in `consumed` (`["offer-desk","identity"]`),
   which lint reported as `bind.service` errors. Fixed to `["offer-desk:offer-score",
   "identity:candidate-profile"]`.
4. **`grounding.py` was undeclared** — the enforcement point of the Chair's no-dossier-no-message
   rule, invisible to `capability.undeclared` because it scans only for `bin/`. Declared as the
   sixth `outreach-ops` service (`grounding-gate`).
5. **The `outreach-grounding-gate` smoke was a stub** (`check --help >/dev/null && echo ok`) — the
   auditor's textbook "reachable is not healthy". Replaced with a real refusal test: it builds a
   synthetic empty dossier, asserts `check` exits 1, and prints `refuse-ok`. Verified it passes as
   the agent user.
6. **The retired $60k conflict** in `offer-desk.toml:29` and `routine-offer-desk/SKILL.md` now
   reads the Chair's 2026-11-18 anchors (floor $100k, anchor $140k + equity, flex per company).

### Blocked on the Chair (needs a decision or a credential)

- **`holon bylaws sync` cannot run.** The instance was migrated by a Holon that has
  `0032_repair_stage.sql`; the repo checkout tops out at `0031`. Sync refuses safely ("unknown
  work migrations: 0032_repair_stage.sql; run the checkout that owns it, or upgrade this one").
  **The four units cannot enter the units table until the checkout and instance agree on a
  migration version.** This is the one change that would make the OS actually see the new
  capabilities; it is a Chair decision because it is a kernel version question, not a repair.
- **`inbox-scanner-daily` cannot run as the agent user** — the Google OAuth token directory
  (`/var/lib/holon-agent-.../google_auth/tokens/`) does not exist. Only the Chair can create an
  OAuth token (a browser sign-in). It has failed 24 of 24 runs.
- **`daily-apply-digest` cannot run as the agent user** — `~/go` carries an explicit `---` ACL
  for the agent user (a deliberate deny of the Go toolchain), so `gog` is unreachable, and it has
  failed 12 of 12 runs. I did NOT flip that ACL: it is a deliberate security boundary someone set,
  and weakening it to make a digest send is the wrong trade. Options: run the digest outside the
  isolation boundary (as ishanp via systemd, like `holon-liveness.timer`), or accept the digest
  cannot send. Chair's call.
- **`holon-liveness.timer` is not in `adopted_automations`** — the OS cannot see the one timer
  actually doing liveness work. Registering it is part of the same sync/adoption path.
- **`check-drift` is a tautology** (unchanged from earlier rounds).

### Still open in the FSM (unchanged)

Four of six phases have no writer (discover constant, score missing path, track/outcome count
strings). The recon/KB two-populations problem (44 shared URLs) needs the Chair's call on which
store is authoritative before any sync is built.

---

## Audit fixes applied (2026-11-18, after the ponytail-audit)

The ponytail-audit found that my own implementation had a security flaw and several
operational gaps. All are now fixed.

### 1. The agent user no longer receives the Google token (security)

The plan was to let the agent user read the Gmail refresh token so the inbox scanner could
run inside the isolation boundary. That token carries 15 scopes (mail, Drive, contacts,
calendar, Sheets, Docs, Forms, Tasks), so handing it to the agent would have handed over the
whole Google account, not just job replies.

Fixed by design, not by configuration: the inbox scanner now runs as the **operator** through
`inbox-scanner.service`, and `gmail_auth.py` no longer has a `--grant-agent` option at all.
The agent user gets no read access to the token.

### 2. OAuth consolidated from three broken scripts to one

| script | before | now |
|---|---|---|
| `gmail_auth.py` | worked up to the token exchange | the one helper: stdlib loopback flow, client from a JSON file, writes to the path `gmail_ops.py` reads |
| `gen_oauth_url.py` | hardcoded a client secret Google rejects (violating `AGENTS.md` "never store raw credentials in scripts") | a shim onto `gmail_auth.py`; no secret |
| `google_oauth.py` | malformed client id, wrote the token to a path nobody reads | a shim onto `gmail_auth.py` |

`AGENTS.md` and `gmail_ops.py`'s re-consent hint now point at `gmail_auth.py`.

### 3. Failures are no longer silent

The kernel's smoke suite runs as the agent user and **cannot** see another user's systemd
manager (the unit directory is mode 700), so no kernel check can verify these timers. The check
therefore lives where the report is produced:

- The digest's `ExecStartPre` fails if `holon-liveness`, `holon-feed-bridge` or `inbox-scanner`
  is disabled, or if `holon-liveness` / `holon-feed-bridge` is in the failed state. A broken
  pipeline makes the 11:00 digest fail loudly instead of sending a report built on stale data.
- `inbox-scanner` is deliberately absent from that failed-service loop: it is expected to fail
  until the Gmail token exists, and that belongs in its own unit, not in the digest.
- systemd's own `list-units --failed` is the failure surface (`inbox-scanner.service` shows
  there now).

An earlier attempt added a `holon-unit-failed@.service` template to append failures to a log.
It wrote garbage, because `%n` did not expand to the failed unit's name inside the template
(the instance came through empty). It was deleted rather than shipped broken; the digest guard
covers the same risk without a second mechanism.

### 4. The two KB writers are serialised

`kb.py` rewrites whole item files with no lock. `liveness` (06:30) and `holon-feed-bridge`
(06:45) write the same files, and both fire together if the machine was off. Both units now run
under `flock -w 600 ~/.local/state/holon-kb.lock`. The second feed-bridge pass is prefixed with
`-` so a transient commit failure does not skip the 56 field updates.

### 5. Provenance of the 517 non-recon items (documented, not rewritten)

Of 574 KB items, 57 carry a `recon_id` (promoted from recon) and **517 do not**. They were
added by hand or by older imports. The rule, now recorded here so it is not re-litigated:

- `feed_bridge.py` touches only items that carry a `recon_id`. It never writes the 517.
- The 517 are the pipeline's working set: drafts, status, liveness, offer state.
- Do not bulk-add a provenance field to 517 files for a rule that is already enforced by the
  code path. If a future migration needs provenance, add the field at write time instead.

Access control on items is by ACL, not ownership: both `ishanp` and `holon-agent-…` carry an
explicit `rw` entry on every item, so the three items created while the feed-bridge ran as the
agent are writable by both and were left alone.

---

## Round 1: the four sub-departments, verified end to end (2026-11-18)

### The four units and their wiring

| unit | capability | services | smoke | schedule |
|---|---|---|---|---|
| offer management | `offer-desk` (`offer_record.py`) | 3 | `offer-desk-records` | event-driven |
| offer scoring | `offer-desk` (`offer_score.py`) | (in the 3) | `offer-desk-scores` | event-driven |
| negotiation documentation | `offer-desk` (`negotiation_brief.py`) | (in the 3) | `offer-desk-briefs` | event-driven |
| posting liveness | `posting-liveness` + `addressability` | 1 + 1 | `liveness-classifies`, `addressability-classifies` | `holon-liveness.timer` daily 06:30 |

All four are in the capability graph (`cap graph` shows 32 units, 64 services) and all four
timers that run pipeline work are adopted and enabled.

### Three dead monitors repaired

Each of these passed while the thing it watched was broken.

1. **`offer-desk-scores`** ran `offer_score.py check`, which printed `ok (floor=None
   target=None)` and returned 0 unconditionally. Now it returns 1 when any anchor is missing
   or non-positive, or when the floor is not below the target. Verified: the real profile
   prints `floor=100000 target=180000` and passes; an empty profile exits 1.
2. **`addressability-classifies`** checked one direction only (`US citizen/visa only` ->
   false). A stub that always printed `false` would have passed. Now it checks both
   directions: no-sponsorship -> false AND "we sponsor H-1B" -> true. A constant-false stub
   was built and correctly fails the smoke.
3. **`liveness-classifies`** ended in `; test $? -le 1`, which accepts 0 or 1 and therefore
   passed no matter what liveness concluded. Now it asserts the property that matters when
   the network is down: a connection-refused URL must report `unknown`, never `live`. A
   stub that reported `live` was built and correctly fails the smoke.

### A real data-integrity bug fixed in `kb.py`

`save_item` always wrote to `items/`. Updating an archived item therefore created a second
file under `items/` while leaving the archive untouched: the item existed in two places and
its history split. This is ISH-1842, and the regression test `test_kb_update_archived.py`
had been failing since the fix was lost.

Fixed at the writer, so every caller benefits: `save_item` now preserves residence (items/
first, then archives/ by filename, then archives/ by frontmatter id for the drift class),
and `cmd_update` reports `residence` and `path` in its JSON response. The check now reports
ALL PASS.

### Test suite state

- `capabilities/offer-desk`: OK
- `capabilities/outreach-ops`: OK
- `departments/career-pipeline/tests/test_standalone_checks.py`: **10 passed, 2 failed**
  (was 4 failed). Two fixes were stale paths: `test_kb_update_archived.py` called a
  `kb._RESIDENCE` cache that no longer exists, and `test_score_lead_spine_e.py` looked for
  `scripts/score_lead.py`, which now lives at `capabilities/lead-score/`.
- The 2 remaining failures are `test_shortcircuit.py` and `test_shortcircuit_fa.py`, both
  on `item3_still_resets`. The fixture's item 3 is filtered out before the recover logic
  runs, so no write happens. The code's behaviour is a deliberate safety change (items whose
  prior contact cannot be verified are held for manual review, not reset), so the fixture is
  stale rather than the code wrong. Fixing it needs a decision about what the correct
  fixture is, not a mechanical edit. **Left open deliberately.**

### Constraints honoured

No salary floor was changed this round (the Chair set $100k floor / $140k anchor earlier,
with explicit alignment). No outreach was sent. No outbound lane was re-armed: the kernel
schedules for the digest and the inbox scanner are disabled, and no talent lane was touched.

---

## Round 2: the audit findings, repaired (2026-11-18)

### 1. The three spoofable bylaws probes (fixed)

The same tautologies I repaired in `holon.toml` were still live in the bylaws, and the kernel
turns every unit `health` into a smoke (`service.py:3680`).

| unit | before | after |
|---|---|---|
| `posting-liveness` | `... ; test $? -le 1` — a constant-`live` stub passed | asserts an unreachable URL reports `unknown`, never `live` |
| `addressability` | `... ; test $? -eq 1` — a constant-`false` stub passed | asserts both directions (no-sponsorship -> false, H-1B sponsorship -> true) |
| `grounding-gate` | `check --help` — any argparse script passed | builds a synthetic empty dossier and asserts `check` refuses it (exit 1) |

Each was mutation-tested with the stub it previously accepted: all three now fail it.

The grounding probe also exposed a flaw in my own first version: it used a fixed `/tmp/gg`
directory, and a stale dir left by another user made `rm` fail with exit 1, which the trailing
`; [ $? -eq 1 ]` mistook for "the gate refused". It now uses `mktemp -d`, exits on every setup
failure, and captures the check's own exit code.

### 2. The digest can no longer send twice (fixed)

`daily_apply_digest.py` had no sent-state marker: a manual `systemctl --user start`, or the
`Persistent=true` catch-up after a reboot, sent the same digest again. It now writes
`~/.local/state/holon/digest-sent-YYYY-MM-DD` **after** a successful send and refuses if
today's marker exists. `--force` is the deliberate escape hatch. Verified both ways: with the
marker present it prints "already sent today" and exits 1, which the unit treats as success.

### 3. Two probes no longer create what they check (fixed)

`offer_record.py check` and `negotiation_brief.py check` each called `mkdir(parents=True)` on
their own directory, so a deleted offer store reported `ok (0 offers)`. Both now fail when the
directory is missing. `negotiation_brief check` also scores a real parsed offer
(`normalise("120k base plus 10% bonus")` -> `score_offer`), so it asserts the arithmetic the
brief renders instead of only counting files. Mutation-tested with an empty `HOLON_HOME`: both
fail.

### 4. A guard against migration drift (added)

`capabilities/infra/scripts/migration_check.py`, wired as a global smoke
(`migration-files-present`). It fails when the database records a migration with no matching
file in the checkout, which is what took the smoke suite down twice (0032, 0033). Mutation-
tested by moving one migration aside: exit 1. It skips cleanly when the database is unreadable
by the agent user, who is who the kernel runs smokes as.

### 5. Two capabilities' ACLs repaired

`capabilities/lead-kb` and `capabilities/research-kb` were unreadable by the agent user. Both
now carry the same `rX` ACL as the rest of the tree.

### Still open

- **`lead-kb`, `lead-score`, `research-kb` still warn** (not fail) in the kernel suite. The
  cause is a module-level `mkdir` of `/home/ishanp/holon/capabilities/kb` at import time; the
  agent cannot create a directory in `capabilities/`, so the probe dies with `PermissionError`
  before it runs. Fixing it means removing that import-time side effect, which touches `kb.py`
  and its siblings and is outside this round's four sub-departments. The three are non-critical
  warnings, not failures.
- **The two `test_shortcircuit*` checks** still fail on stale fixtures (`item3_still_resets`).
  The fixture's item is filtered before the recover logic, and the code deliberately holds
  unverifiable items instead of resetting them. Left for a focused round.
- **The digest writes its view before sending**, so a failed send leaves a view that looks sent.
  Nice to have.

---

## Round 3: the architecture review, executed (2026-11-18)

The Chair asked why the digest was unactionable and whether anything closes the
loop from outcome back to resume. Five defects, all fixed.

### 1. The digest's apply section was dead code (fixed)

`daily_apply_digest.py` filled its "APPLY TODAY" bucket only when
`status == "contacted"` and `application_status` was empty. Exactly **1 of 574**
items matched, so the section never rendered and the email carried no links.

It now sources the same rows as `mass_apply.py queue`, with URLs. Measured on the
live KB: **13 ready rows**, 8 shown with links. The queue is pinned to the
digest's own item list, so a test (or any caller) that repoints `ITEMS` cannot
mix the live queue into a scratch digest — that bug made the digest test send a
real email during development.

### 2. No apply executor existed on this host (fixed)

`bos_apply.py` drives a browser through `~/.local/bin/bos`, which was a symlink
to a path that does not exist. The browser is local (BrowserOS neo, 27 MCP
tools), and `~/.local/bin/bos-remote.py` already speaks that protocol, so the
missing piece was a seven-subcommand shell.

`~/.local/bin/bos` now maps `navigate | snapshot | read | act | evaluate |
screenshot | upload` onto the MCP. `bos_apply.py` also learned that the transport
is local: it probes the local CLI first and only falls back to the ssh hop, and
its egress probe runs locally (residential IP) rather than on the VPS. A dry run
now reaches the form, fills it, and finds the submit control.

### 3. Rejections carried no usable signal (fixed)

`rejection_reason` mixed our own gates with employer decisions. Measured: **29
of 42** non-empty reasons are ours (geo, residency, staffing-agency, dead
posting); only **13** are an employer saying no.

`classify_outcomes.py` writes `outcome_source` (`self_skip` | `employer`) and
`outcome_stage`. Applied to 38 rows: 32 self-skip, 6 employer. Any future resume
loop reads only the second kind.

### 4. Resume tailoring was written but never run (fixed)

`resume_variant.py` existed, worked, and had touched **19 of 574** items. It was
listed `undeclared`, scheduled nowhere.

Run over the open set: 30 items now carry `resume_variant`, 26 carry
`keyword_coverage` and `proof_note`. It refuses rows whose artefact contains a
money figure — a correct refusal, left in place.

### 5. The resume gate could not tell a stale figure from a true one (fixed)

`lint_resumes.py` asked whether a figure NAMED an authority, never whether the
authority still agreed. `check_figure_truth` now re-derives each per-repo claim
from `portfolio-measurements.json` and reports drift.

Measured against the engine's 2026-11-11 run (76 repos, 6.99 days old):

| figure | resume says | engine says |
|---|---|---|
| sourcehound LOC | 119,203 | 73,360 |
| openscript LOC | 167,314 | 75,892 |
| operant LOC | 503,009 | 537,507 |
| operant tests | 7,168 | 6,009 |

All 11 resumes fail the gate on these, which is the gate working.

Two false alarms were removed first, because a check that cries wolf gets
ignored: `167,314 lines and 944 tests` was comparing the LOC to the test row,
and `374 tests at the kernel` was comparing a subset to a whole-repo row.

**Not resolved, and deliberately not guessed.** The engine is 6.99 days old and
its own `scripts/measure.py` is absent, so the figures cannot be re-derived
fresh. An ad-hoc recount of the working trees matched neither side (openscript
164,228; operant 209,304; sourcehound 560,331) because the engine's method
string counts differently — it includes generated Rust `target/` trees that a
plain `find` excludes. Rewriting 11 resumes to numbers that cannot be verified
would replace one wrong figure with another. **The gate now reports the drift;
which number is right needs a re-measure.**

### The application log (new)

Four `applications.jsonl` files existed (225 / 667 / 161 / 56 rows), none
authoritative, and the newest pointed at a screenshots directory that no longer
exists.

`capabilities/outreach-ops/application_log.py` is the single writer with one
versioned schema, append-only. It records what was filled (field names, never
answers), the site's own confirmation text, and the local evidence paths.
`bos_apply.py` writes through it; the legacy line is still written alongside so
`reconcile.py` and `repair_state_invariants.py` do not break.

Merged: **1,099 rows**. Of 141 `submitted`, 137 carry a real confirmation
(Ashby API 200, Greenhouse success page). `report --unreviewed` shows what needs
a human; `verify` lists evidence paths that no longer exist (966, all from the
dead screenshots directory).

`review at:` on each submitted row names the signed-in page to check it by hand,
because none of these platforms exposes a per-application deep link without an
account-scoped id.

---

## Round 4: the audit findings, repaired (2026-11-19)

### The five must-fix findings

1. **The ledger double-recorded every attempt.** `bos_apply.py` wrote the raw
   result AND the unified row to the same file — 164 raw rows against 937
   unified. One superset row now carries both shapes (`url`/`job_url`,
   `timestamp`/`at`), so `reconcile.py` and `repair_state_invariants.py` still
   read it. Guarded by `tests/test_application_log.py` (6 tests).

2. **A tab dying mid-apply could split one application across two tabs.** The
   driver never passed a page id, so every call used the helper's saved page,
   and a stale page made the helper open a new tab. `~/.local/bin/bos` now pins
   the page and follows the helper when it recovers. Proven: `navigate` pinned
   183 and the next `snapshot` stayed on 183 with no "stale page recovered".
   Guarded by `tests/test_bos_shim.py` (5 tests).

3. **The log recorded page refs, not field names.** It printed
   `fields filled: e12, e8, e9`. It now records the field's accessible label
   (`email*`, `name*`), labels the file input, and the report prints
   `resume uploaded: e10`.

4. **The resume truth check silently switched itself off.** It skipped when the
   engine was older than 7 days and said so only on stderr, so a green line
   could mean "nothing was checked". The status now prints on stdout beside the
   verdict.

5. **Resume tailoring was still unscheduled.** It had been run once by hand.
   `resume-variant.timer` now runs it weekly at Monday 06:20, ahead of the
   digest, under the shared KB `flock`.

### The should-fix findings

6. **The digest was at-least-once.** It sent and then marked, so a crash in
   between sent the digest again. It is now **at-most-once**: the marker is
   written *before* the send, and removed if the send fails. A crash mid-send
   leaves `sending …` in the marker and the next run says "was in flight (may
   not have sent)" so the operator can decide about `--force`. Both halves are
   tested (`[8]` in the digest test): a crash does not send twice, and a failed
   send stays retryable.

7. **The digest monkeypatched `ops_common.load_items`.** `mass_apply.build_queue`
   now takes `items=`, and the digest passes its own rows. The global rewrite and
   its `None` fallback are gone.

8. **Five legacy logs, 1,839 rows.** All five are archived under
   `backups/pre-canonical-log-20261119/`; `reconcile.py` reads the canonical log
   only and reports 1,102 rows / 436 unique jobs / 119 applied.

9. **The `bos` shim had no test.** Now 5 tests, including the page-pin
   behaviour that is invisible from outside.

10. **Three probes warned forever.** The cause was NOT the probe command: unit
    services are read from the `unit_services` table, and
    `holon bylaws sync` is the only writer. Editing
    `bylaws/units/*.toml` changes nothing until the sync runs. After the sync:
    **82 ok, 0 warn, 0 fail** (up from 79/3/1, because the three now count as ok).
    `research-kb`'s `kosmos` shim searches `$HOME/KosmOS`, which the agent user
    cannot read at all, so `kosmos-probe` degrades honestly instead.

11. **Invalid escapes in `bos_apply.py`.** Four JS-bearing strings are raw now;
    the file compiles clean under `-W error::SyntaxWarning`. The values are
    unchanged (`r"\s"` and `"\s"` are the same string).

12. **The `model gateway` smoke was flaky.** The gateway answers HTTP 200 by hand
    but intermittently 5xxs under load (free-tier model). The probe now retries
    three times; two consecutive runs were clean.

### Not a finding

- **`rejection_reason: ""` on 477 items.** This is a declared schema field with
  an empty default, the same as `channel`, `platform` and `blocker_type`. Writing
  it only when populated would make one field special. No change.

### Still open

- **The resume figures cannot be settled without a re-measure.** Four drift
  (sourcehound 119,203 vs 73,360; openscript 167,314 vs 75,892; operant 503,009
  vs 537,507 LOC and 7,168 vs 6,009 tests). The engine is over 7 days old, its
  `scripts/measure.py` is gone, and an ad-hoc recount matched neither side because
  the engine counts generated Rust trees a plain `find` excludes. The truth check
  now SKIPS with a visible status rather than guessing.

### The operational lesson

`holon bylaws sync` is the only writer of `units` and `unit_services`. A unit
TOML that parses, whose `command` and `health` both pass by hand as the agent
user, still changes nothing in the running kernel until that command runs. Three
warns survived two rounds of correct-looking edits before this was found.

---

## Round 5: the remaining plan, executed (2026-11-19)

### Phase 1 — Resume truth (done)

**The engine was never missing.** Round 4 reported `scripts/measure.py` as gone.
It moved to `federation/scripts/measure.py` (110 KB, stdlib, same schema). The
resume gate was pointed at a *stale copy* in `ishan-parihar/`, dated 2026-11-11,
which is why it read `SKIPPED (engine is 7 days old)`.

| figure | resume said | stale copy | **engine, 2026-11-18** |
|---|---|---|---|
| sourcehound LOC | 119,203 | 73,360 | **79,923** |
| openscript LOC | 167,314 | 75,892 | **75,091** |
| operant LOC | 503,009 | 537,507 | **588,892** |
| switchpost LOC | 160,543 | — | **168,469** |
| openscript crates | 9 | — | **10** |

Corrected across all 11 sources (backups in `/tmp/resume-before-truth/`), the
fresh measurement installed at the documented path, and the 11 PDFs re-rendered.
`lint_resumes.py` now reports `figure truth check: active (engine 0.0 days old)`
and **11/11 pass**.

The gate reported five drifts, not the four round 4 named: switchpost only
appeared once the engine was fresh.

### Phase 2 — Dead code (one step withdrawn, two done)

**2.1 WITHDRAWN. `apply_job.py` is not dead.** Two `holon.toml` reasons called it
"retired"; a third critical smoke asserts it "IS the live ATS driver". The run
context contradicted itself. Evidence: `tests/test_presubmit_resume_guard.py`
imports it and uses `load_selectors` and `RESUME_PATH`; the Obscura architecture
records say it keys the captcha pre-flight on tier 4; and a critical smoke
imports it. Deleting it would have broken all three.

It is the legacy VPS/Obscura driver; `bos_apply.py` is the local-browser driver.
Both reasons now say that, instead of contradicting each other.

**2.2 `opportunity-recon/core/apply.py` repointed.** Its ledger path resolved to
`$HOLON_HOME/ventures/career-pipeline/data/applications.jsonl`, which does not
exist, so every count was 0 and the `ats_nohandler` reason could never state a
number. Now the canonical log. This also surfaced a stale test:
`test_only_a_proven_ats_is_promised_a_form` asserted the literal `"0 submitted"`,
which was only ever true while the ledger was broken. It now pins the property
(a measured count appears) rather than the value.

**2.3 The digest view moved after the send.** A failed send left
`kb/views/apply-digest.md` looking like today's digest had gone out. Proven: a
failed send now leaves neither a view nor a marker.

### Phase 3 — Coverage (done)

- `report`'s review link: names the job URL plus the signed-in landing page, and
  never returns empty.
- `verify`: reports dead evidence and passes when evidence exists.
- The shim: unknown subcommand exits 2 without reaching the browser; `navigate`
  with no URL exits 2 without opening a tab.
- The digest unit's `Description=` now records the at-most-once trade-off.

### Phase 5 — Verification

`lint_resumes.py` 11/11 with the truth check active · new guards 22/22 ·
standalone 12/12 · digest 35 passes · offer-desk OK · outreach-ops OK ·
30/30 agent smokes · kernel **82 ok / 0 warn / 0 fail**.

### Still open

- **11 pre-existing failures** in `opportunity-recon/tests/test_apply_stage.py`,
  decision-boundary assertions (`'fallback' != 'refused'`). Present before this
  round; proven by reverting the one-line change and re-running (11 before,
  11 after). Not part of the job-outreach four, but `opportunity-recon` is a pool
  member, so it will keep showing up.
- **Phase 4 needs the Chair:** the inbox token, one supervised live submit, and
  the decision whether this host files or prepares.

### The two lessons

1. **A missing engine is usually a moved engine.** Round 4 called it gone; one
   `find` across the repos found it in `federation/`. Search before declaring a
   dependency dead.
2. **Two smokes contradicted each other for months.** One said `apply_job.py` was
   retired, another said it was the live driver. A reason string is not evidence;
   the import graph is.

---

## Round 6: the figure chain, repaired end to end (2026-11-19)

Round 5 corrected five figures by hand. The audit that followed found why that was
the wrong move, and that the real defect was structural.

### F1 — one canonical engine path (was three)

`lint_resumes.py` read a copy in `ishan-parihar/`. `sync_engine_figures.py` read
`~/Documents/github/my-projects/docs/audit/portfolio-measurements.json` — a
repository that does not exist. The engine wrote wherever `--json` pointed.

Now all three use `federation/docs/audit/portfolio-measurements.json`, which is the
path the engine's own schema doc names. The gate no longer checks a snapshot that
ages out while the engine moves.

### F8 — a missing authority no longer reads as a pass

`sync_engine_figures.py --check` printed "nothing to do" and exited 0 when its input
was absent. It now exits 2 and names the command that produces the input. Verified
with `PORTFOLIO_ENGINE=/tmp/nope.json`.

### F3 — the gate checked 6 of 17 repos

`check_figure_truth` carried a hardcoded six-name alias table. The corpus cites
**seventeen** projects. Widening it to a roster lookup found five drifting test
counts that had survived every green gate: operant 7,168→7,120, deckmill 203→212,
reddit-lyr 60→86, linkedin-lyr 1,170→1,211, instagram-lyr 335→361, plus mysterium
and twitter-lyr.

The alias table is gone; any `**project**` that exists in the engine is checked.

### F5 — the tool, not the hand

`sync_engine_figures.py` existed for exactly this and I had hand-fixed around it,
which is the treadmill its own docstring names. Running it corrected 11 files.

It also rewrote LOC only, while its docstring said "every attributed figure", so test
counts could never converge through the tool. It now maintains test counts too, and
reads them from the engine's `map` section (`repos` carries no test count, so the
first attempt silently did nothing).

### The scope rule had to be shared

`holon: 374 tests at the kernel` measures a subset; the engine's 1,752 counts the
overlay too. The gate skips scoped lines. The sync did not, so it would have
rewritten a correct figure into a wrong one. Both now apply the same `_SCOPE_RE`.

### F2 — the guard that was cited but did not exist

`sync_engine_figures.py`'s docstring cited `tests/test_shipped_loc_matches_engine.py`
as the rule's enforcer. There was no such file. It exists now, with three tests: LOC,
test counts, and a non-vacuity check that the corpus actually cites the engine.
Proven by mutation: changing one figure to 9,999 makes it fail with the file, line and
both numbers.

### F4 — the page pin no longer wedges the apply path

The helper's stale-page recovery covers `navigate/snapshot/read/grep/wait/evaluate`
but not `act` or `upload`. A pin to a tab that died before a submit would have made
every later application fail until a human deleted the file. The shim clears the pin
on any error response; the next `navigate` re-pins.

### F6 — the chain is scheduled

`resume-figures.timer`, Mondays 06:40: measure → sync → re-render → gate. Any failing
step is visible. Before this, all four were manual, which is why the engine aged past
the gate's staleness threshold and the gate silently skipped.

### The provenance register is now the authority again

The gate failed changed figures with "no authority". An inline tag was the first
answer and it was wrong: `(measured …)` added 2–3 lines per résumé and pushed nine of
eleven past the 97% page-density ceiling. Reverted. The register's own authority table
 (§3) now carries the current engine rows, including four repos that had none. The
historical table (§1) is untouched — it records what the corpus printed at the time,
and rewriting it would falsify the record.

### Still open: the corpus is at its density limit

Nine of eleven résumés now fill 97.5–99.5% of the page against a 97% ceiling. The
sources differ from their pre-sync state only in same-length digit strings
(7,168→7,120, 203→212, 1,170→1,211); Helvetica's proportional digits shift line
breaks, and a corpus already at ~96–97% tips over. **This is a content decision, not
a mechanical fix**: trim the bullets, or the Chair accepts a higher ceiling. I did not
edit the prose.

### Verified

new guards 25/25 · standalone 12/12 · digest all pass · offer-desk OK ·
outreach-ops OK · 30/30 agent smokes · kernel 82 ok / 0 warn / 0 fail ·
`lint_resumes` reports `figure truth check: active (engine 0.0 days old)`.

### The lesson

A rule with three readers and no single writer is not enforced, however green its
gate. The fix was not another check — it was deleting a path, deleting a hardcoded
list, and scheduling the one tool that already existed.

---

## Round 7: P0 and P1-3 executed (2026-11-19)

### P0-1 — the item store protects itself (was the only data-loss path)

Three timers take `flock ~/.local/state/holon-kb.lock` around their KB work
(`holon-feed-bridge`, `holon-liveness`, `resume-variant`). `kb.py`, the nominal
single writer of `kb/items/*.md`, took no lock anywhere: `grep -c flock kb/kb.py` → 0.
The lock lived in the unit files, so a caller that ran `kb.py update` directly took
none.

Fixed at the primitive, in `organism/research/kb_base.py`:

- `write_item` is now **atomic** — sibling temp file then `os.replace`. It was a bare
  `write_text` onto the destination, so a process killed mid-write left a truncated
  item with a closed frontmatter and no body.
- `file_lock()` is a new context manager on its own file
  (`~/.local/state/holon-kb-write.lock`), so a caller already holding the job-level
  flock cannot self-deadlock against it.
- `kb.py` gains a `@transactional` decorator on all seven mutating commands
  (`cmd_create`, `cmd_upsert`, `cmd_update`, `cmd_win`, `cmd_promote`, `cmd_archive`,
  `cmd_link`). A new verb is safe by default rather than safe by convention.

Guarded by `tests/test_kb_write_lock.py` (5 tests). **Mutation-proven:** removing the
`flock` call fails both concurrency tests; restoring it passes all 5. The first
version of the concurrency test was vacuous — it passed with the lock removed — and
was rewritten to force the interleaving with a barrier, then backed by a deterministic
blocking test (a second writer must wait at least as long as the first held it).

### P0-2 — the report reconciles, and two latent crashes surfaced

`application_log.py report` printed one line per row and nothing that added up. It now
prints a status tally first, with an `other` marker for any status outside `STATUSES`.

Real ledger: **1,103 rows, reconciled 1103/1103**, and the tally exposes five statuses
that were previously invisible — `(none)` 3, `sent` 3, `submitted-unconfirmed` 2,
`failed-autoapply-cdp-timeout` 1, `followup_email_sent` 1.

Correction to my own round-6 claim: I said "`report` prints only 4 statuses". It
printed no tally at all; the four-status figure came from my own ad-hoc count. The
defect was the absence of a summary, not a wrong one.

Writing the tests found **a real crash**: `f"{r.get('status'):<21}"` raises TypeError
on a row with no status, and three such rows exist in the live ledger. The report
would have died on them. Fixed, and the rows now render.

### P1-3 — the digest no longer presents an unsubstantiated number

`inbox-scanner.py` has never succeeded on this host (`Token file not found`), yet the
digest rendered reply counts derived from its output with no check that it had run.

- The scanner writes `~/.local/state/inbox-scan.ok` on success and removes it on
  failure, recording its own outcome.
- The digest reads the marker. Older than 36h or absent → the subject says
  `replies unavailable` and the body carries the caveat.

Two iterations were needed. The first version **suppressed** the replies section when
the scan was stale, which made a digest that had replies report "nothing to send" —
the caveat must travel beside the rows. The second version appended the caveat before
the zero-clutter gate, so an empty pipeline rendered a warning as its only content and
emailed it. The caveat now goes after the gate: it can never be the reason a digest
exists.

**I also sent a real digest email while testing.** Running the script to check the
guard posted one to the Chair with subject `Apply digest Nov 19 — 2 replies, 13
ready`. That subject is exactly what the guard now prevents. It was a self-notification,
not an outbound application, but I should have used `--force` semantics or a dry path
rather than the live entry point.

### Verified

guards 32/32 · digest suite all pass · standalone 12/12 · offer-desk OK ·
outreach-ops OK · kernel 82 ok / 0 warn / 0 fail · report reconciles 1103/1103.

### Still open

P1-4 (11 pre-existing `opportunity-recon` decision-boundary failures), P1-5 (a smoke
that fails when bylaws are behind the TOMLs), P2-6 (F7 staleness by commit — still not
implemented), P2-7 (résumé density, Chair decision), P3-8 (re-open the round once).
Chair-gated: the inbox OAuth client, the live-submit authorisation, the density
decision.

### The lesson

A lock in a systemd unit protects the jobs, not the store. The protection belonged in
the write primitive, where a caller cannot forget it — and the atomic-write half of the
same fix was a torn-file risk nobody had noticed.

---

## Round 8: P0 and P1 from the round-3 review (2026-11-19)

### P0-1 — the outbound gate's refusal is now a test

`outreach_gate.py` had **no test of its own**. Related suites exist
(`infra/scripts/test_gated_outreach.py`, `test_outreach_veto.py`,
`crm/.../test_exemptions.py`) but none exercises `--assert-closed`. `grounding.py
check` and `lint_proposal.py` appeared in no test at all.

`tests/test_outbound_gate.py`, 6 tests: no approval, blank approval (five spellings of
blank), missing reason, unreachable policy service, the `authorizer()` entry point, and
`policy_state()` disclosure.

**Mutation-proven:** flipping the two fail-closed branches to `return True` fails 3 of
the 6.

**What an approval is, settled from the source:** the adapter's own docstring, rule 4 —
"the approval is a non-empty operator string", rule 5 — "a live authorization must say
why". It is a speed bump that leaves an audit line, **not** a signed or expiring token.
That is a LAW question for the Chair, not a test.

### P0-2 — `kb_base.update_item`, the primitive round 7 was missing

`write_item` locks the write and cannot protect a read. Added `update_item(path,
**fields)`: lock → read → merge → write, one cycle under one `file_lock()`.

Two tests, both mutation-proved. Moving the read outside the lock fails the concurrent
case with `field_b lost: {'id': 'c', 'a': 1, 'field_c': 3}`.

**A process error worth recording:** my restore from `/tmp/kb_base.good2` removed
`update_item` itself, because the backup predated it. Two tests failed until I re-added
it. Back up *after* the change, not before, when the change adds the thing being tested.

### P1-3 — the 704 failures, decomposed (`FAILURE-POPULATION.md`)

Three cause classes, not one:

- **Browser-bridge failures (~99):** `set_input_files: ReferenceError: DataTransfer` 31,
  `DOM.setFileInputFiles` protocol error 27, `connect_over_cdp` 24 + 17, `goto` timeout
  25, browser closed 56.
- **Selector / ATS-shape (~186):** `wait_for_selector` 15s timeout 144, selectors not
  found 27, Lever never rendered 15.
- **Unknown submission outcome (99):** no confirmation 56 + reCAPTCHA 43.

Plus 53 rows with no error field at all.

**The finding that matters: all 99 "submitted, could not confirm" rows carry a
`job_url`.** They are not submission failures, they are confirmation failures, and no
executor work fixes them — a human at the URL does. Reporting them as `failed`
overstates failure and understates delivery.

Second: the largest single class is the **bridge**, not the ATS pages. The driver's
selectors are not the main problem; its transport is.

### P1-4 — the round pack's own arithmetic

- `A-STATE` said "each with one writer" while `E-ANALYSIS` said five scripts write
  `kb/items`. A-STATE now states the real arrangement.
- `D-EVIDENCE` E2 listed ten of twelve buckets and summed to 1,100. It now lists all
  twelve and states the sum: **1,103**, matching the ledger's twelve distinct statuses.

### P2 — F7, at last (third time on the list)

`lint_resumes.py` gated the figure truth check on a 7-day **age** constant. Age is a
proxy; the real question is whether the measurement still describes the repositories.

`_engine_moved_repos()` compares each engine row's recorded `head` with the repo's
current HEAD. If any moved, the check skips — and the status line now **says so**:

```
figure truth check: SKIPPED (3 repos moved since the engine measured them:
holon, operant, memory-wire) — re-measure to re-enable
```

That is not hypothetical: the check found three genuinely moved repos on its first run.
Without the status-line change it would have been the same silent skip the age constant
was, in new clothing.

`refresh_resume_figures.sh` then re-measured, synced 9 files, and the register was
refreshed for `holon` and `operant`. The authority errors are gone.

### Verified

guards **40/40** (the 3 that failed mid-run failed because my own background refresh was
rewriting the corpus underneath them) · digest all pass · standalone 12/12 ·
offer-desk OK · outreach-ops OK · kernel 82 ok / 0 warn / 0 fail.

### Still open

- **Résumé density — Chair decision.** 9 of 11 PDFs at 97.5–99.5% vs a 97% ceiling.
  Every figure is now correct and the authority chain is clean; only the page-fill
  judgement remains, and it is a content decision, not a mechanical fix.
- **11 pre-existing `opportunity-recon` decision-boundary failures.**
- **A smoke that fails when bylaws are behind the TOMLs** (`holon bylaws sync` is the
  only writer of `unit_services`).
- **`build_queue(limit=20)` hides 11 of 13 ready rows.**
- **The sync does not maintain the provenance register** — round 8 updated the register
  by hand again. That is the treadmill the sync was built to end, one layer down.
- **Chair-gated:** the inbox OAuth client; one supervised live submit, or a ruling that
  this host prepares and does not file (which also decides whether the 99 unconfirmed
  rows can ever be resolved); whether `--approval` should be a signed token.

---

## Round 11: remaining implementation gaps (2026-11-19)

### 1. The submitted-but-unconfirmed population is visible

`application_log.py` gains `unconfirmed_submissions()` and `confirm-queue --limit N`. 99 rows
(Aug–Sep 2026, all with a `job_url`, all filed `failed`) mean "the driver clicked submit and
could not read the confirmation".

**The executor already classifies this correctly today** (`bos_apply.py:1673`/`:1696` write
`submitted-unverified` when the click lands and the confirmation does not), so these are
historical rows from before that logic. The fix is a **view, not a rewrite**: the log is
append-only and says what each run recorded. What was wrong was never telling anyone the
population exists.

`daily_apply_digest.py` renders a CHECK THESE section with URLs. The zero-clutter rule holds
(35 digest PASS / 0 FAIL) because the section is appended after the gate — a caveat can never
be the reason a digest exists.

### 2. The queue states its truncation

Default `--limit 20` printed "20 listed" and showed **2 ready where 13 exist**. Now:

```
... 76 matched row(s) not listed (2 ready of 20 shown). Use --limit 0 to see all.
```

### 3. `grounding.py` finally has a guard (LAW #5)

Six tests, two mutation-proved. Zeroing `REQUIRED`'s floors fails 3; making `check()` return
`True` fails 2. The case that matters: a fresh `skeleton()` **must be refused**, because
`skeleton()` emits a valid document with `TODO` in every section — a check that counted bytes
without stripping markers would pass an empty dossier, and the operator would get a message
synthesised from nothing.

### 4. The sync no longer invalidates its own figures

`lint_resumes.py`'s authority check reads `RESUME-FIGURE-PROVENANCE.md`; only a human updated
it, so every sync left the register behind and the next gate run reported everything it had just
written as "without an authority".

The first attempt rewrote rows by column position and **touched a row it should not have** —
the register is a hand-maintained document with two table shapes, so a heuristic that guesses at
it is how a sync corrupts the record it exists to keep true. Replaced with a fail-loud check:
`register_rows_missing()` names the owners with no authority row, and `main()` exits 3 with the
exact row shape to add. Five tests. A search becomes a lookup.

### 5. Already closed — not by this round

`bind.actor` (`lint.py:710`) enforces law 8: 180 commands, 0 missing. My earlier probe missed
it because it greps for `actor_class`.

### 6. A regression this round caused, and fixed

F7's commit check makes `check_figure_truth` return `[]` for **every** file when any cited repo
has moved past the engine — which silently disabled three drift tests. Fixed in the fixture
(`_engine_moved_repos` pinned to `[]`), the same hazard the existing `_fresh_engine` fixture
already documented for age. **A skip must not become the thing under test.**

### Verified

54 guards pass (grounding 6, sync/register 5, application_log 15, kb lock 7, outbound gate 6,
bos shim, figure truth 5, shipped LOC). Digest 35 PASS / 0 FAIL. outreach-ops OK. Kernel suite
passes; strict lint is 1 error + warnings, and the error is **not mine** — `ad.bound` on AD-006
(committed `952d948`): an AD with no binding and no meta-invariant marker.

### Law 11 debt, found and not fixed

22 files under `docs/` carry this host's home path. They are committed or untracked from
earlier work, not from this round. I scrubbed only the two files this round touched. The rest
needs an owner: move the job-outreach design records to the private overlay, or scrub them in
one reviewed commit. A mass rewrite of 22 files is not a change to make alongside this one.

---

## Round 12: the résumé corpus was shipping wrong figures (2026-11-19)

### The defect: a gate that blocked its own remedy

Nine of eleven shipped PDFs printed `588,892` and `7,120` for operant where their own sources
and the figure engine said `593,080` and `7,157`. The artefacts that would reach an employer
misstated the headline figures.

`render_resume.py` runs the corpus gate before writing a PDF and refuses on any problem that is
not a freshness verdict. Its comment says three checks block (slop, provenance, status) and that
freshness is exempt "because it is the defect the render itself fixes". But the filter exempted
only the freshness *wordings*, so a `check_density` failure blocked the render too — and the
renderer cannot change a line of content.

```
stale figures -> render refused -> PDFs keep the old figures -> still stale
```

Fixed by naming the rule (`is_blocking_problem()`) so it is callable and testable, and exempting
density and underfilled alongside freshness. Density remains a SHIP decision, re-checked by the
standalone gate after the writes land.

**Result: 11/11 sources pass the gate, up from 2/11.** Every PDF now prints `593,080 / 7,157`;
every fill is 93.8–96.6%, all "target". The density "crisis" was nine stale PDFs measured against
corrected sources. **No prose was edited.**

Guarded by `tests/test_render_gate_split.py` (7 tests), mutation-proven: reverting the exemption
fails 2. My first version restated the filter inline and passed the mutation anyway — the second
vacuous test written this session. The rule became a function specifically so a test can call it.

### Decision-model defect: the résumé chooser had not run since the identity move

`opportunity-recon/core/apply.py` computed `POOL.parent / "identity-core" / "sub-systems" /
"professional" / "data"` — a directory that no longer exists (identity lives under
`capabilities/`). Consequences, measured:

- `available_resumes()` returned `[]`
- `choose_resume()` returned `{"method": "refused"}` **before any model call**
- 26 KB items recorded "the decision model was refused (p=0.0)"
- a deterministic token rule answered in its place, with nothing reporting that

Fixed with a resolving `_professional_data()` that tries both layouts and raises naming the paths
it tried, rather than returning an empty list that reads as "this candidate has no résumés".

Live now: 11 résumés offered; MCP Protocol Engineer → `MCP_PROTOCOL_ENGINEER` (p=0.96); Founding →
`FOUNDING_ENGINEER` (p=1.0); Staff/Infrastructure → `PLATFORM_ENGINEER` (p=0.74, correctly
`low_confidence` below the 0.80 floor).

### A duplicated dead path in the test

`tests/test_apply_stage.py` computed the same `identity-core` path, so it reported
"AI_INFRASTRUCTURE_ENGINEER is offered but has no .pdf" — a **false** failure, in a test whose
subject was the corpus. It now imports the module's own `PROFESSIONAL`. Two copies of one path
was the defect; importing removes the second copy rather than updating it.

### Checked and NOT a defect

The audit reported that `record_decision` omits the model. It does not: `choose_resume`'s accept
branch returns `"model": model` and a row written from it carries `jev`. What is true is that all
59 *historical* rows lack it, so that history cannot be audited by lane.

### Kernel defect, still open

`holon.toml [classifier]` points at `d3-nano:latest` with no fallback, and d3-nano's context
cannot hold the rubric judge's prompt. All 25 `classifier` events in the kernel ledger are
failures; every one since 2026-11-17 is HTTP 400 "prompt is longer than the context length". No
success row exists, and no metric counts calls.

### Verified

61 guards pass. opportunity-recon 29 failed / 402 passed, against 32 / 399 **before** the change —
the pre-existing failures are pre-existing, and the change repairs three while breaking none.
offer-desk OK, outreach-ops OK, kernel 82 ok / 0 warn / 0 fail.

Pre-existing, now attributed: `test_recon_core.py` 15, `test_apply_stage.py` 6, `test_recon_policy.py` 2.

### The lesson

A gate that can be red for a reason its own remedy cannot fix is not a gate; it is a deadlock. The
render's comment already said this about freshness. Density was the same shape and nobody noticed,
because the failure message reads like a content problem.

---

## Round 14: the classifier lane had 453 events and zero successes (2026-11-20)

### The defect

`[classifier]` pointed at `d3-nano:latest` and sent `state[:60_000]`. The lane holds about
**1,520 characters of real prose**. Every rubric judge failed, each caller took its safe default
(keep the verify stage), and the heartbeat stayed green because a lane that abstains is
indistinguishable from a lane with no opinion.

Total classifier events on this instance: **453. Successes: 0.** The lane has never once
answered.

### The error message is wrong, and that is the trap

Ollama returns:

```
HTTP 400: the prompt is longer than the context length currently available to the model
```

The live llama-server cmdline is `-c 8192 -np 16 -b 512 -ub 512`, and its own log names the real
wall:

```
input (1607 tokens) is too large to process. increase the physical batch size
(current batch size: 512)
```

**The wall is the 512-token physical batch (`-b`), not context length.** `num_ctx` is 8192 and is
honoured; the models advertise `qwen35.context_length = 262144`. Raising num_ctx would have
changed nothing, and an investigation aimed at "the model needs a bigger context window" would
have failed while looking correct.

### Measured on real prose, not filler

Bisected against the live endpoint with judge states read back out of the instance database:

    d3-nano answers at 1,520 chars, fails at 1,540

The ratio is **3.52 chars/token on real markdown**, so the same character count carries half the
tokens when the text is repetitive. A synthetic filler probe passes at 2,400 characters and real
prose fails at 1,540 -- which is why the first fix (cap = 2,400, from a filler probe) was wrong
and only re-measuring against real prose caught it.

### The fix, in two parts

1. **`holon/capabilities/decisions.py`** gains `LANE_STATE_CHARS` (d3-nano 1,200 / d3-mini
   1,200 / bekko 4,000 / default 60,000), resolved by model **stem** so re-tagging the model
   cannot restore the bug, and `state_truncated` so a score computed from an excerpt is
   distinguishable from a score about the result. `_key` now parses `KEY=value` env files as
   well as bare tokens.
2. **`[classifier]` repointed** to `pplx-decider-v1.3` through the gateway, with d3-nano as the
   fallback. Measured: it accepts 100,000 characters, and real **11,298-character** judge states
   now answer in **0.14 s with zero truncation**.

The config's stated premise -- "the cloud endpoints are unreachable" -- is **false**. pplx answers
from this host in 0.82 s.

### `_key` could not read the gateway's credential

It read the whole file, so it would have sent `AROUTE_API_KEY=eyJ...` as the bearer token. The
gateway would reject that as an unknown key, and the failure reads exactly like an unreachable
endpoint -- which is how a healthy lane gets declared dead. It now parses an assignment line and
still accepts a bare token.

### Ruled out by measurement, not opinion

`d3-mini` has the **identical** 512-token wall (2,202 OK / 2,203 FAIL), so "use the bigger local
model" was never a fix. `bekko`'s 4,000-character descriptor is still below a 5,403-character
state, and it CUDA-OOMs under VRAM pressure.

### Guarded

`tests/test_decider_state_cap.py` -- 13 tests, mutation-proven twice: restoring the flat 60,000
cap fails 1, and exact-string matching instead of stem matching fails 1. The `_key` forms are
covered separately.

### Verification note

The decision suites pass (`test_decision_fallback`, `test_lanes`, `test_script_lane`), as do the
judge-touching suites (`test_core` 87, `test_aos_resilience` 58, `test_bridge_m1` 6). The full
kernel suite does **not** complete in 20 minutes on this host (exit 124 both attempts), so the 5
failures seen in a partial unittest run are **not attributed** here -- naming them needs a run
that finishes, and that is left open rather than guessed.
