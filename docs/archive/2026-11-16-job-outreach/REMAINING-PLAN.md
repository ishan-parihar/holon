# Plan — remaining job-outreach gaps (2026-11-19)

Scope: the gaps left after round 4 of the audit. Everything here is either
executable now or explicitly waiting on the Chair. Nothing re-opens a settled
decision.

Assumed load: one person, systemd timers, one shared KB, one browser. Not a
server.

---

## Phase 1 — Resume truth (executable now, no input needed)

**The unblock.** The figure engine is not missing. It moved to
`federation/scripts/measure.py` (110 KB, stdlib, emits the exact
`portfolio-measurements.json` schema). The resume gate points at a stale copy in
`ishan-parihar/portfolio-measurements.json` dated 2026-11-11, which is why it
reads "SKIPPED (engine is 7 days old)".

**Measured with the real engine today:** `sourcehound` = **79,923 LOC / 791 tests**.
The resume says 119,203. The stale JSON said 73,360. So the resume overstates by
~49%, and the engine is authoritative and re-runnable.

| step | action | done when |
|---|---|---|
| 1.1 | `measure.py --json /tmp/fresh.json` (full run) | JSON carries `measured_at` for today and 76 repo rows |
| 1.2 | Compare the four drifted figures against it | each has a fresh engine value |
| 1.3 | Point `lint_resumes.py:ENGINE_FILE` at the engine's real output | the gate stops saying SKIPPED |
| 1.4 | Correct the four figures across the 11 resume sources | `lint_resumes.py` passes with the truth check **active** |
| 1.5 | Re-render the PDFs (`render_resume.py`) | `check_freshness` passes (PDF newer than source) |

**Risk:** low. The engine's method is documented per row; the numbers are
reproducible from a pinned commit. The only judgement is which LOC rule to cite,
and the engine already names it.

**Do not** re-point `ENGINE_FILE` at `ishan-parihar` again. That copy is a
snapshot, not the engine.

---

## Phase 2 — Dead code and lean (executable now)

| step | action | done when |
|---|---|---|
| 2.1 | Delete `apply_job.py` (retired in 72ed8338f3) and the `holon.toml` smoke that imports it and asserts `_fill_ashby_questions` | no file, no smoke; `holon smoke` still green |
| 2.2 | Delete `opportunity-recon/core/apply.py` (writes to `ventures/career-pipeline/data/…`, a path that does not exist) or repoint it at the canonical log | no dead writer; if kept, its log path exists |
| 2.3 | Move the digest's `kb/views/apply-digest.md` write to **after** a successful send | a failed send leaves no view that looks sent |

**Risk:** low. 2.1 and 2.2 are deletions verified by grep first. 2.3 is one
block move; the digest test already covers the send/fail paths.

**Note on 2.1:** keep the shared selector chains if `bos_apply.py` imports them.
It currently does not (comment only) — verify before deleting.

---

## Phase 3 — Coverage (executable now)

| step | action | done when |
|---|---|---|
| 3.1 | Test `application_log.py report --unreviewed` renders a row with its review link | one test asserting `review at:` appears for a submitted row |
| 3.2 | Test `application_log.py verify` reports a dead evidence path | one test with a missing screenshot |
| 3.3 | Test the `bos` shim rejects an unknown subcommand with exit 2 | one test |
| 3.4 | Record the at-most-once digest trade-off in the unit's `Description=` | `systemd-analyze verify` clean, docs match code |

**Risk:** none. Tests only.

---

## Phase 4 — Reachability (needs the Chair)

These cannot be done by an agent. Each is blocked on a human action, not on code.

### 4.1 Inbox scanner has no token

`inbox-scanner.service` fails every run with
`Token file not found: ~/.config/google_auth/tokens/…json`. The OAuth client is
gone, so replies are never classified and the digest's reply counts are stale.

**Needs:** create an OAuth client (Gmail API on, redirect `http://localhost`),
then one `gmail_auth.py` run.
**Done when:** `systemctl --user start inbox-scanner.service` exits 0 and the KB
gains reply-classified items.

### 4.2 The submit path has never been proven live

`bos_apply.py` now drives the real browser to a filled form with the submit
control found. Every live submit still requires `--approval` + `--reason` through
the outbound gate. No approval has ever been given.

**Needs:** one supervised live submit on a low-stakes posting, with the Chair
watching, to prove the confirmation probe reads the site's real response.
**Done when:** one row with `status: submitted` and a confirmation string dated
after today, produced by `bos_apply.py` rather than by hand.

### 4.3 Decide whether this host files or prepares

Still open from round 3. If the answer is "prepares", Phase 4.2 is unnecessary
and the executor should stay dry-run-only by default.

---

## Phase 5 — Verify and record (after Phases 1-3)

| step | action |
|---|---|
| 5.1 | `python -m pytest tests/` (new guards included) |
| 5.2 | `holon --home $HOLON_HOME smoke --dept career-pipeline` → expect 82+ ok, 0 warn, 0 fail |
| 5.3 | 30 `holon.toml` smokes as the agent user |
| 5.4 | `holon bylaws sync` if any unit TOML changed |
| 5.5 | `genome log` the round; append to `AUDIT-INTEGRATION.md` |

---

## Order and dependencies

```
Phase 1 (resume truth)  ──┐
Phase 2 (dead code)     ──┼──► Phase 5 (verify + record)
Phase 3 (coverage)      ──┘

Phase 4 (human)         ──► independent; can run any time
```

Phase 1 first: it is the only phase that changes a number the Chair's job search
depends on, and it is the one currently masked by a SKIPPED gate.

Phase 2 second: deleting dead code before adding tests keeps the test surface
pointed at live paths.

Phase 3 last of the agent-executable work: it covers the code Phases 1-2 leave
standing.

---

## What "done" looks like

- `lint_resumes.py` reports `figure truth check: active` and passes 11/11 with
  figures that a clone of the repos reproduces.
- One `applications.jsonl`, one row per attempt, and a `review at:` line for every
  submission.
- `holon smoke` green with no warnings.
- No dead writers and no smoke that keeps a retired file alive.
- Phase 4 answered by the Chair, not by an agent.