---
status: executed
date: 2026-11-06
---

# 2026-11-06: the cause of a failure, and what the failures actually are

**Status:** the classification is measured; one gap is closed (the cause of a failure now exists
where the failures are read); four gaps are named and left open (§6).

## 1. What was measured

The live instance, read read-only (`--mode ro`, `holon doctor`), plus every failed run's own log:

- **363 failed or timed out runs** with a log, classified by the rule in `holon/execution/failure.py`.
- **4 doctor errors, 11 warnings.**
- **9 open incidents**, most of them opened for a cause that has since been fixed.
- **22 stages ready** (18 research, 2 plan, 1 retro, 1 verify) on a fleet whose last four bodies
  produced no output at all.

The classification of the corpus, by the kernel's own rule:

| class | runs | what it means |
|---|---|---|
| `permission` | 266 | the process was refused a path it needed — the trust boundary's grants, not the harness |
| `route_timeout` | 40 | the model route did not answer in time — the gateway's deadline, not this program |
| `missing_dependency` | 23 | a library the harness needs is not installed — the harness's packaging |
| `unknown` | 13 | the log is not there (collected) — the evidence is gone |
| `tools_refused` | 11 | the seat refused the harness's calls — the policy and the harness's tool names disagree |
| `deadline` | 4 | it spoke, and was stopped at its deadline anyway |
| `no_output` | 4 | the harness wrote nothing before it was stopped |
| `invalid_configuration` | 2 | the harness's own configuration did not parse |

## 2. The classification the question asks for

Three questions were asked: are the failures agentic-OS infrastructure gaps, bugs, or something
else? Measured, the answer is **mostly one gap, one bug, and a lot of "not ours"**.

### 2.1 Agentic-OS infrastructure gaps (ours, structural)

1. **The trust boundary did not cover the harness's own world.** The 266 permission failures are
   one gap wearing three costumes: the harness could not open its own state (230), the harness
   binary was not executable for the agent (30), and the harness's bundle was fenced by the
   isolation plan's own deny sweep (3). The grant and the deny sweep read two different lists, so
   the order decided the outcome. The driver's `reads = [...]` closed the bundle case; the state
   case is the default-ACL fix in the working tree.
2. **The incident loop has no backoff and no harness-fitness gate.** A cause that persists opens
   an incident on every pass, each incident's research stage is dispatched, the body fails the
   same way, and the failure opens incidents of its own. Measured on the live instance: 28
   incidents on 2026-10-20, 26 on 2026-10-30, 14 on 2026-11-05 alone. The churn is the reason 341
   bodies were spent on four causes. **This is the next thing worth closing**, and it is a policy
   decision (how long a cause waits before it buys another body), so it waits on the Chair.
3. **The plan's universe is the kernel user's home, and it says nothing outside it.** `setup_plan`
   grants symlink-chain traversal only for paths inside that home; a harness installed outside it
   is neither granted nor *reported*. Two guards are red at HEAD for this reason
   (`test_a_symlinked_harness_target_is_traversable`,
   `test_a_write_target_sharing_a_units_binary_directory_does_not_deny_it`), and the live
   instance already paid for it in the 30 runs that died "Permission denied" on the harness
   binary. The kernel's own user cannot set an ACL on a path it does not own, so the fix is a
   decision about who grants what outside the home — not a line.
4. **A long-running service started before a code change runs the old code.** The Notion mirror
   and the broker both died on it on 2026-11-06. The deploy rule says to re-run the installer;
   it does not say to restart the services, and nothing enforces either.

### 2.2 Bugs (ours, specific and fixable)

5. **A failed run said only "failed".** The cause of every failure was in a log file under the
   instance and nowhere else. This is the gap closed by this record (§3).
6. **The browser artifact could be older than its source.** `client.js` is what the Harness
   loader reads and `src/` is what an author edits; nothing checked that the artifact was
   rebuilt, so an edit could sit in the tree while the browser served the old page — the
   integration silently not done, with no symptom except a surface that did not do what the
   source said. Closed by §3's guard.
7. **The command the doctor names as the fix is sometimes refused** (`holon gc --apply` without a
   recent backup) — carried in the ledger from 2026-10-23, still open on the live instance.
8. **Five incidents were closed without a guard or a waiver**, so nothing re-checks them. Doctor
   reports this today, on the live instance, for `isolation.off`, `isolation.runner`,
   `isolation.reach`, `isolation.broker` and `schedule.nowake`.

### 2.4 The one happening right now: the route's latency

Measured on the live instance at 10:56 on 2026-11-06, with the route the bodies use — a local
OpenAI-compatible gateway, `127.0.0.1:20128`:

| probe | result |
|---|---|
| `POST /v1/chat/completions`, `"ping"`, `max_tokens: 4` | HTTP 200 in **37.7 s, 49.8 s, 52.1 s, 63.7 s** |

**A four-token ping takes about fifty seconds.** That single number explains the live corpus's
tail and the doctor's flapping:

- The gateway's own ceiling is 120 s ("produced no response within 120s"), so a turn that needs
  two such calls can exceed it: the **40 `route_timeout` runs**.
- A body that is working but slow writes nothing until it has something to say, and a research
  stage's lease is 1800 s: the **4 `no_output` runs** — the Harness fleet's last four failures,
  each started, silent, and killed at the lease.
- The `model gateway` smoke check budgets the probe at **60 s**, below the route's median, so the
  organization flips between "a route that cannot serve must block the organization" and passing
  on the route's mood alone. Doctor reported that error at 10:47 and passed it at 10:56.

This is **other** — the route's latency, not this program — with one agentic-OS consequence that
is ours to decide: a stage's lease is calibrated for a route that answers in seconds, and at
fifty seconds a call a research stage cannot finish inside 1800 s. Either the route gets faster
or the lease for a slow route has to be a policy the Chair owns. Raising the smoke check's 60 s
budget would only hide the measurement.

### 2.5 Something else (not this program, and not ours)

- **The model route's own deadline** (40 runs): the gateway's, not the kernel's. The kernel can
  report it — and now does — but it cannot fix it.
- **The harness's own packaging and configuration** (25 runs): a missing shared library, an
  unparseable TOML file.
- **Three of the four doctor errors are stack B.** The `career-pipeline` smoke checks fail on
  scripts in the venture runtime, a separate program (law 10). They are reported, not fixed, and
  the organization does not wait on them.
- **The fourth doctor error is ours**: `audit.chain` — event 1815 breaks the hash chain, attested
  by the Chair on event 3584. Open, with an incident.

## 3. What was closed

**The cause of a failure now exists where the failures are read.** The kernel reads the run's own
log once, when the run ends, and writes what it says on the run row
(`holon/execution/failure.py`, `holon.core.vocab.FAILURE_CLASSES`, migration `0020`):

- the **Command Center's run ledger** carries a **Cause** column, read by the dashboard's own
  query against the kernel's row — the 363-run corpus becomes 266 + 40 + 23 + … at a glance
  instead of 363 logs to read;
- the **native `holon_run` tool** returns the class with the run (`holon run show` is what it
  calls), so an agent says "the last four runs produced no output" without reading a log;
- the **incident** the kernel opens for a stage that keeps failing names the **measured** cause
  instead of a decision model's guess ("Likely cause (decision model, 89%)"). The decision model
  is still asked when the log says nothing a rule can classify — a guess labelled as a guess beats
  silence.

The rule is deterministic, local, and named after the mechanism, never the product (law 2). The
classifier's classes are the vocabulary's; the kernel refuses to write a class outside it.

## 4. The guards

`test_a_failed_run_carries_the_cause_read_from_its_own_log`,
`test_the_incident_names_the_measured_cause_and_not_a_models_guess`,
`test_the_runs_page_reads_the_cause_from_the_kernel`,
`test_the_native_tool_shows_a_run_and_the_tail_of_its_log`,
`test_every_class_it_can_return_is_one_the_vocabulary_carries`,
`test_a_permission_fault_and_a_refused_tool_call_are_different_causes`,
`test_a_harness_that_never_spoke_is_not_one_that_spoke_and_ran_out_of_time`,
`test_a_log_longer_than_the_window_still_counts_as_spoke`,
`test_a_log_that_is_not_there_is_not_a_log_that_says_nothing`,
`test_the_browser_artifact_is_the_build_of_its_sources`,
`test_the_runs_page_shows_the_cause_of_a_failure`.

Two of them are the corpus teaching the code, not the code teaching itself: a log can carry a
permission fault *and* a refused tool call (the evidence must quote the line that decided the
class), and a stdout section can start before the window the reader covers (a harness that spoke
must not be counted as one that never did).

## 5. How it was measured

- The classification: every failed and timed out run's own log on the live instance, read through
  the kernel's rule (363 runs, 0.7 s).
- The seam: the kernel writes the cause on a real run row; the dashboard's **own** SQL reads it
  out of a real instance (`test_the_runs_page_reads_the_cause_from_the_kernel`), and the native
  tool returns it through the real CLI (`holon run show`).
- The suite: **1043 tests, 2 failures** — both pre-existing at HEAD and both in the trust
  boundary's chain pass (§2.1.3), neither touched by this change. Strict lint: **0 errors, 0
  warnings**.

## 6. What this does not do

- **The incident loop's recursion — closed 2026-11-07.** A cause that persists does not open an
  incident on every pass any more: a stage INSIDE an incident is that incident's research, so it
  opens no second incident. Measured live: ~70 incident research stages carried 10 or 11 failed
  runs each, and 274 bodies went to incident research in six days (2026-10-26..31) on four
  underlying causes — because the backoff is per TASK and every link in that chain was a NEW task,
  which is why the churn was structural rather than a missing threshold. The harness-fitness gate
  itself (a hard stop on a department whose route cannot finish a stage) is still §2.1.2 and is a
  policy the Chair owns.
- **The open incidents — the rule now exists; the live board still needs one tick.** A
  "runs keep failing on <task>" incident closes when the stage it names has RECOVERED (its last
  run did not fail, or the stage itself is finished), so the eight the live board carried stop
  being permanent. A doctor incident a PERSON closed leaves no guard and no waiver, and the
  kernel now records the waiver the same sweep would have left — for the incidents this mechanism
  opened, not for the Chair's own. Running the new sweeps on the live instance is the operator's
  act: the kernel cannot restart itself, and the board cannot run itself.
- **The deploy rule — half closed.** Nothing yet forces a restart of the long-running services,
  and that half is still §2.1.4: a service started before a code change still runs the old code,
  and no rule restarts it (the operator's act, and `holon doctor` cannot restart the Notion
  mirror). What IS closed: the mirror stamped its liveness the way the heartbeat stamps
  `.clock/last_tick`, `notion.mirror` now reads that stamp and the mirror's own log, and an error
  inside the mirror's loop is that pass's failure, not the service's end — so a service that dies
  stays dead less of the time, and when it does, someone hears. Measured live 2026-11-07: the
  mirror had failed on **every one of its 4,355 passes since 2026-10-13**, invisible.
- **The route check's flap — closed.** The smoke runner already measured each check's duration
  and each check declared its budget, and the doctor showed neither, so a check that flapped read
  as a check that was simply broken. The finding now carries both (`failed after 60.4s of a 120s
  budget`), which is the measurement §2.4 asked for. The remaining half of §2.1.5 — a route that
  stops answering showing up as failed bodies rather than as a blocked organization — is the
  harness-fitness gate above.
- **The runs that already failed were not re-classified — this is now closed.** The 363 classes
  above were computed from the logs; the run rows carried a class only for runs that fail from now
  on, so the Command Center's Cause column was built and empty. `holon run classify` reads those
  logs with the same rule and writes the class onto the rows that have none; it never overwrites a
  class the kernel wrote, so it is safe to re-run. Measured on the live corpus: 362 runs, 266
  permission / 40 route_timeout / 23 missing_dependency / 11 tools_refused / 4 deadline / 4
  no_output / 2 invalid_configuration / 12 unknown — the audited histogram, produced by the
  command.
- **The trust boundary's red guards — closed.** A hop is a directory the chain WALKS THROUGH, and
  a target's own parent is a chain dir too, so the `x` grant follows both wherever they live — no
  longer only inside the kernel user's home, so a harness installed anywhere else is granted
  rather than silently fenced (and the deny sweep still fences every sibling the reach does not
  name, so traversal is not access). `apply()` now also VERIFIES the grant landed: a setfacl that
  exits 0 can write an entry whose id it could not map (stored as ACL_UNDEFINED_ID, naming
  nobody), and a named entry the ACL's mask reduces to nothing is present, correct-looking and
  worth nothing — both now reported by name. Both guards pass; the live `isolation.reach` errors
  need one `holon isolation apply --force`, which is the operator's act.
