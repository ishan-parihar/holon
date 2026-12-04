# The time-taking queue after the 2026-12-02 gap execution

Rows here are **not blocked on thought** — they are blocked on wall-clock work or on a decision this
session could not invent. Everything cheap and decided is done: A1 (the command-id door), A3 (the four
helpers privatised), A2 (`integrity/shadow.py`), A4 (evidence on submit) and C3 (health → remedy in the
web console, guarded by `tests/test_web_console_health_remedy.py`).

Measured at `30393c6` + this session's uncommitted work.

## 1. C2 — the full suite as a gate (needs an uninterrupted run)

**What is left:** the suite has never been run to completion in this session. The first attempt
(`python3 -m unittest discover -s tests -t .`, ~3,361 tests) was killed by tool cleanup before it wrote
its summary: `/tmp/holon-full-suite.txt` ends mid-dots, has **0** `FAIL:`/`ERROR:` lines and **no**
`SUITE_EXIT`, which proves only that nothing had failed at the point it stopped. Do not read it as green.

**Run it detached, then triage:**

```
cd holon
setsid nohup python3 -m unittest discover -s tests -t . >/tmp/holon-suite-2.txt 2>&1 &
echo $! > /tmp/holon-suite-2.pid
```

Then, when it finishes:

```
grep -E "^(FAIL|ERROR): " /tmp/holon-suite-2.txt | sed 's/ (.*//' | sort | uniq -c | sort -rn
tail -3 /tmp/holon-suite-2.txt        # "Ran N tests" + the verdict
```

**The expected shape**, from H16's pristine export (26 failures, 35 errors, 56 names failing in both):
almost all are environmental on this host — read-only `/var/tmp`, no PyYAML, a read-only real key dir,
and one `lifecycle.declare` fixture defect. Triage is: classify each name as *environment* (record it in
the report as a host limitation), *real defect* (a row of its own), or *already-fixed-in-this-session*
(A1/A2/A3/A4/C3 touched no test that was already red).

**Gate once triaged:** `python3 -m unittest <the modules this session touched>` stays green
(44 tests + 1 for A1 + 3 for C3, all verified), and the strict-lint **delta** against this checkout stays
`1 error / 240 warnings`. Never quote the full suite as a pass until it has a `Ran N tests` line and a
verdict you read.

## 2. C1 — `holon onboard` (H27): blocked on the Chair, not on code

The row cannot be implemented without three rulings it does not have, and inventing them would be a
policy change dressed as a feature:

- **D1** — is onboarding a kernel command (`holon onboard`) or the adapter's installer?
- **D2** — which home does a blueprint render into (the new instance's, or the operator's)?
- **D3** — does onboarding honour `[schedule] quiet_hours`, or is the first hire exempt?

Each answer is a one-line ruling; the implementation is one command plus a fixture once they exist.

## 3. C4 — the driver turn cap: `jcode` has no such flag (needs a decision)

Verified against the installed binary, `jcode v1.1.7 (f04e8d7f4)`: `jcode run --help` exposes no
`--max-turns`, `--max-steps` or equivalent. So a "driver turn cap" cannot be a flag in
`adapters/jcode/driver.toml` without inventing an option the CLI would reject — which would break a seam
that is proven 5/5.

**The other half of H11 is already implemented**, contrary to the note: every stage brief already ends
with a named exploration budget — `holon/execution/briefs.py::BUDGET` ("consult **at most three more
sources** …"), rendered for every stage at `briefs.py` ~line 157.

**What is left, in preference order:**

1. **Kernel-side wall-clock cap** — `driver.toml` already has `timeout_s = 3600`; the measured run spent
   19 turns and was cut by exactly that. A cap below 3600 s (say 1200) is a one-line change but is a
   policy change: H11 measured one run, and a shorter cap may cut a working body. Needs the Chair.
2. **Ask upstream for a turn-limit flag**, then set it in `driver.toml` and re-measure the seam.

## 4. The one red strict-lint row

`holon lint --strict` is `1 error / 240 warnings`, and the error is not a code defect:
`ref.guard docs/REGRESSION.md: ledger entry row has no guard test: | AOS architecture upgrades
2026-12-02 …`. Fix is either a guard test for that ledger row or a corrected row. Cheap, but it is a
documentation decision about a row this session did not write, so it is left named rather than guessed.

## 4. Round-2 audit execution: what is left (second pass, same day)

**Done and verified this pass:** Wave A in full (`workspace.py` per-repo merge mutex, promote =
commit → rebase → checks → critical-diff gate → ff/merge, merge-audit queue; `service.py`
promotion-before-submit, deferred admission, claim release on `run_terminated`); `merge-audit` and
`cap graduate --scan` commands; `Home._store()` dynamic discovery plus `ensure()` creating only the
kernel's own store parents; `metrics` secret-pattern dedupe; `gc`/`backup` through `db.connect`; the
raw `DELETE FROM automation_lifecycle` fallback removed; `lint.py` `E` NameError fixed.
Tests: `tests.test_aos_workspace` 12 OK, AOS evidence/durability/budget 22 OK, census 10 OK,
lifecycle/no-dead-private/manifest/balance 142 OK, lifeos 99 OK.

**Reverted on purpose:** the 29 script/tool deletions, `docs/design`, `research`, `PERSONAL.md`,
`genome.toml`, `scripts/sync-public.sh` and `tools/invariants/` are all restored. Each was referenced
by the repo's own gates or tests (lifeos tests import the scripts; `genome.E001` reads
`AGENTS.md`; invariant tests bind `tools/invariants/`). Deleting them needs its own change that
updates the referrers first.

### 4.1 The backup/manifest cluster (six failures) — one real regression to chase

`Operations.test_the_backup_excludes_binaries_the_installer_reproduces`,
`test_a_nested_workdir_inside_the_instance_rides_the_backup`,
`test_the_manifest_does_not_promise_a_tree_it_did_not_copy`,
`Doctor.test_doctor_is_quiet_when_every_in_home_workdir_is_covered`,
`test_doctor_reports_a_workdir_inside_the_instance_that_no_backup_covers`,
`test_a_drifted_copy_is_reported`, `test_a_healthy_instance_is_clean_once_the_chair_key_exists`.

The backup test's own message says a reproduced binary (`adapters/operant/home/aft/.../aft`) was
copied. The only change on that path is `backup.py` using `db.connect` instead of `sqlite3.connect`,
which changes WAL mode on the destination copy (creates `-wal`/`-shm`) and so changes the file set the
manifest compares. Repro:

```
python3 -m unittest tests.test_integrity.Operations tests.test_integrity.Doctor
```

Hypothesis to test first: expose the destination connection's journal mode (or copy via
`sqlite3.Connection.backup` into a `DELETE`-journal target), then compare the manifest file list with
and without the WAL files. If WAL is not the cause, `git stash` is not usable here — diff
`holon/integrity/backup.py` against the archived copy in
`~/holon/archive/repo-purge-2026-12-02/` instead.

### 4.2 Strict lint on a universal checkout — needs a Chair ruling, not code

`holon lint --strict` is `0 errors / 225 warnings`, exit 1. Four failures encode the **old** policy
(`Lint.test_strict_excludes_only_the_overlays_scrub_findings`,
`Lint.test_the_distribution_passes_its_own_rubric`,
`ApiMemoryDrift.test_the_kernels_lint_carries_the_distributions_own_genome_checks`, plus the
`genome.W006/W007/W009/W010/W014` warnings): with `PERSONAL.md` marked `status: deprecated`,
`is_overlay()` is False, so `strict_fails` no longer exempts `record.*` / `scrub.*` / `genome.W014`.
That is exactly what the audit asks for, but it turns the gate red on 200+ historical records. The two
possible ends are (a) keep the exemption and update the audit text, or (b) adopt strict-on-universal
and triage the corpus in one editorial pass. **Do not half-do it**: pick one, then either restore the
predicate or rewrite those four tests in the same change.

### 4.3 Waves C and D, not started (each is its own session)

- Unified plugin contract (`holon.plugin.toml`, hook registry shared with automations).
- `service.py` (8,369 lines) / `cli.py` (5,469 lines) split along the seams the census already names.
- Healing: `OscillationGuard`, regression-to-guard synthesiser, authority-starvation doctor check.
- MCP tool consolidation and the 2-tier context catalog, with byte measurement before/after.
- `plan.md` preflight (the audit's D-wave item).

### 4.4 Known-red, not touched

`MarkdownTables.test_no_citation_names_a_document_this_repo_does_not_carry` cites documents that were
never tracked (pre-existing, same class as H16's 56). `test_a_closed_departments_vacancy_is_not_an_error`,
`test_a_department_head_may_not_sign_her_own_plan`, `test_the_round_sequence_has_no_gaps` and
`test_the_pack_is_registered_and_the_real_corpus_has_no_pair` are in the same pre-existing set —
confirm against H16's list before treating them as new.

**Full-suite gate is still unrun to completion.** Use the detached recipe in §1; the integrity module
alone is `268 tests, 15 failures, 0 errors` after this pass (was 18/6).

### 4.5 Verification recorded at hand-off

- `python3 -m py_compile` on every changed module: OK.
- `holon --home <tmp> merge-audit list` → `no critical merges waiting`; `cap graduate --scan` →
  `0 candidate(s) of 0 scanned`. Both new commands run on a cold home.
- `git grep -i ishanp -- holon adapters README.md AGENTS.md docs/ARCHITECTURE.md` → **0 hits**.
  Residual host paths live only in the operator files restored on purpose:
  `scripts/check_genre_coverage.py`, `scripts/check_subaxis_coverage.py`, and seven
  `tools/invariants/*.sh`. Moving those to `$HOLON_HOME` is time-taking because the invariant tests
  bind `tools/invariants/`; it needs the tests pointed at a fixture copy first.
- `tests.test_integrity`: 268 ran, 15 failures, 0 errors.

**Not time-taking and still open: none.** Everything cheap that the audit names is either landed
(§4 preamble) or reverted with a reason; what remains is §4.1–4.4.
