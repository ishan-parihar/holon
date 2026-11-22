# Plan — remaining gaps after the architecture round (2026-11-19)

Scope: everything still open after rounds 1–6, the Hydrogen context-pack round, and
the red-team of my own execution. Ordered by what loses data.

Assumed load: one operator, systemd timers, one browser, one shared KB. One process
at a time per timer; KB writers concurrent across timers and ad-hoc agent calls.

---

## P0 — the item store can silently lose a write (verified)

**What:** three timers take `flock ~/.local/state/holon-kb.lock` around their KB
work (`holon-feed-bridge`, `holon-liveness`, `resume-variant`). `kb.py` — the
nominal *single writer* of `kb/items/*.md` — does not take it anywhere.

**Why it matters:** `save_item` is a read-modify-write of a whole markdown file
(`parse_frontmatter` → merge → `write_item`). A timer and an ad-hoc `kb.py update`
racing can each read the other's pre-write state and the last writer drops the
other's edit. No error, no log. The lock protects three callers, not the store.

| step | action | done when |
|---|---|---|
| 1.1 | `grep -n 'def save_item' kb/kb.py`; confirm no `flock`/`fcntl` anywhere in the file | evidence recorded |
| 1.2 | Add `fcntl.flock` around the read-modify-write in `save_item` and `write_item`, on `~/.local/state/holon-kb.lock`, `LOCK_EX`, 60s wait | a concurrent writer test passes interleaved writes without loss |
| 1.3 | Keep the timer-level `flock` (belt and braces; it is free) | units unchanged |
| 1.4 | Test: two writers interleaved against a temp KB, both writes survive | new test in the career-pipeline suite |
| 1.5 | `holon smoke --dept career-pipeline` stays 82/0/0 | recorded |

**Not** "require every caller to take the lock": the store must protect itself, or
every future writer is a bug.

---

## P0 — make the ledger self-auditing (S)

**What:** `application_log.py report` prints four statuses (1,090 of 1,103 rows).
13 rows vanish from the arithmetic: `submitted-unverified` 1, `submitted-unconfirmed`
2, `posting-closed` 1, `partial-fill` 1, `sent` 3, `followup_email_sent` 1,
`failed-autoapply-cdp-timeout` 1, and `None` 3.

| step | action | done when |
|---|---|---|
| 2.1 | Add an `other` bucket listing any status not in the named set | buckets sum to `wc -l` |
| 2.2 | Print `reconciled: <n> / <total>` | visible in every report |
| 2.3 | Test the `None` case (a row missing `status`) | covered |

---

## P1 — stop the digest broadcasting a dead number (S)

**What:** the digest renders reply counts from `kb/items/*.md`, whose outcome was
classified by the inbox scanner. That scanner last failed with
`Token file not found: …tokens/…json`. Nothing in the digest checks that, so the
number it emails has never been a measurement of replies on this host.

| step | action | done when |
|---|---|---|
| 3.1 | `inbox-scanner.py` writes `~/.local/state/inbox-scan.ok` with an ISO timestamp on success, removes it on failure | file present/absent tracks the last run |
| 3.2 | The digest reads that marker; if absent or older than 36h, prints `replies: unavailable (last inbox scan failed)` instead of a count | digest text proves it in both states |
| 3.3 | Test: marker missing → the unavailable line appears; fresh marker → the count appears | both branches tested |
| 3.4 | Then either fix the OAuth client (see Chair-gated) or delete the reply section and say why | no stale number is emailed |

---

## P1 — the red suite in a pool member (M)

**What:** 12 of 29 tests fail in `departments/opportunity-recon/tests/test_apply_stage.py`.
11 are pre-existing decision-boundary assertions (`'fallback' != 'refused'`); 1 was
mine, fixed this round. The failing ones all live in `TestDecisionBoundary`.

| step | action | done when |
|---|---|---|
| 4.1 | Read `apply_strategy` and the failing assertions; decide whether the tests encode an old contract or the code is wrong | each failing test gets a verdict |
| 4.2 | Fix whichever is wrong — the code or the test — but never to make the suite green | failures map to a stated reason |
| 4.3 | If the tests encode a superseded contract, update them with the reason in the test docstring | docstring names why |
| 4.4 | The four departments' own suites still pass | recorded |

---

## P1 — make a stale `bylaws` edit fail loudly (S)

**What:** unit services are read from the `unit_services` table; `holon bylaws sync`
is its only writer. Three probes warned for two rounds because a TOML edit did
nothing. The kernel smoke passed standalone commands and still failed.

| step | action | done when |
|---|---|---|
| 5.1 | Add a `holon.toml` check that runs `bylaws sync --check` (or `bylaws sync` in dry mode) and fails if the DB is behind the TOMLs | a stale TOML fails the smoke |
| 5.2 | Keep `bylaws sync` as the only writer | unchanged |

If `--check` does not exist, the check computes the row diff itself and compares.

---

## P2 — the résumé figure chain is not actually finished

**Honest status:** round 6 implemented F1, F8, F3, F5, F4, F6 and wrote the F2 guard.
**F7 ("staleness by measured commit, not age") was marked done in my task list and was
never implemented.** `lint_resumes.py` still gates on a 7-day age constant.

| step | action | done when |
|---|---|---|
| 6.1 | `federation/scripts/measure.py` records each repo's `head` (it already does: `repos[name].head`) | confirmed in the JSON |
| 6.2 | `sync_engine_figures.py --write` records the engine's head in the register/log | a run's provenance is named |
| 6.3 | `lint_resumes.py` prefers a commit check over the age constant; age remains as a fallback | a 2-day-old engine can pass |
| 6.4 | The guard test still passes | recorded |

---

## P2 — the résumé density gate (Chair decision, then execution)

**What:** 9 of 11 PDFs fill 97.5–99.5% against a 97% ceiling. Sources differ from
pre-sync only in same-length digit strings; in a proportional face the new digits shift
line breaks, and the corpus was already at ~96–97%.

| step | action | done when |
|---|---|---|
| 7.1 | **Chair decides:** trim the bullets, or raise the ceiling | decision recorded as a genome_q |
| 7.2a | If trim: shorten the nine over-dense bullets by ≤ ~25 characters each — usually a word — preserving every fact | gate green at 97 |
| 7.2b | If raise: change the ceiling and document why | gate green at the new ceiling |
| 7.3 | Re-render; `lint_resumes.py` reports 11/11 | recorded |
| 7.4 | `resume-variant.timer` and `resume-figures.timer` stay green | Monday 06:20/06:40 both pass |

---

## P3 — the architecture round, re-opened correctly

**What:** the round directory carries another session's pack sections and prompt. The
Hydrogen reply that came back answers *that* prompt, not mine. It was recorded as
such and not adopted.

| step | action | done when |
|---|---|---|
| 8.1 | Decide whether the other session's `B-DELTA/C-ASK/E-EVIDENCE/G-LENSES/measure.py` belong there; if not, move them out with provenance | one pack, one author |
| 8.2 | One session re-runs the round with one prompt; the other does not run a parallel send | one send in SEND.log |
| 8.3 | Findings adopted only after §5 verification, as three separate verdicts | VERIFICATION.md committed beside the round |
| 8.4 | Add the verified findings to `docs/REGRESSION.md` with guards | ledger rows exist |

---

## Chair-gated — I cannot do these

| # | action | unblocks |
|---|---|---|
| C1 | Create a Gmail OAuth client (Gmail API on, redirect `http://localhost`) and run one `gmail_auth.py` | the inbox scanner; real reply counts |
| C2 | Authorise one supervised live submit on a low-stakes posting, or say "this host prepares, it does not file" | the last mile; or the executor becomes dry-run-only by default |
| C3 | The two ASK decisions: trim vs raise the density ceiling; file vs prepare | P2 execution; executor default |
| C4 | Approve the $100k floor / $140k+ anchor wording if it is to change at all | it is currently a stated position, not an error |

---

## Order

```
P0-1 (lock) ──┐
P0-2 (report) ─┼─► P1-3 (digest) ──► verify ──► genome log
P1-4 (tests) ──┘
P1-5 (bylaws) ────────────────────────► verify
P2-6 (F7) ──► P2-7 (density, Chair) ──► verify
P3-8 (round) ── independent
C1..C4 ──── independent, Chair
```

P0 first: it is the only item that can lose data. P0–P1 together are ~1 day of work.

## Verification, after the agent-executable phases

- `python -m pytest tests/ -q` — all suites
- `holon smoke --dept career-pipeline` — 82 ok / 0 warn / 0 fail
- 30 `holon.toml` smokes as the agent user
- `lint_resumes.py` — figure truth active; density per the Chair's decision
- `holon bylaws sync` if any unit TOML changed
- `genome log` the round; append the design record

## What "done" means

- `kb.py` protects itself; a writer that forgets the timer's flock cannot corrupt the store.
- `application_log.py report` reconciles to `wc -l`.
- The digest never emails a number it cannot substantiate.
- The résumé gate is green for a reason someone chose.
- The round is either re-run once, cleanly, or closed with what was verified.
