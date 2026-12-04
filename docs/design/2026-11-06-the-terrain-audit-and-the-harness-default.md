---
status: executed
date: 2026-11-06
---

# 2026-11-06: the terrain audit, and the Harness as the fleet's default

**Status:** shipped (the adapter, the instance and the guards); three gaps are named and left open
(§7–§8).

## 1. What was measured

The live instance was read read-only (`--mode ro`, `holon doctor`) and every run's `driver.log` was
classified by its last error line. The corpus: **381 runs — 341 failed, 29 succeeded, 10 timed out,
1 still running.** By driver: operant 331 failed + 9 timed out + 4 succeeded; hermes 10 failed +
17 succeeded; script 8 succeeded. **The Harness driver had never run a stage on this instance.**

Every failure fell into one of seven classes, and the classes are the answer to "is this a kernel
bug, an agentic-OS gap, or something else":

| Class | Runs | Evidence | Verdict |
|---|---|---|---|
| the model route timed out upstream | 33 (all of 2026-11-05) | `Provider API error: HTTP 504 … "model \"large-stack\" produced no response within 120s"` | **other** — the model gateway's own deadline, not this program |
| the harness could not open its own state | 230 | `IO error: Operation not permitted` while initializing the harness's database under the instance's adapter home | **agentic-OS gap** — the trust boundary's grants did not cover the harness's own writable state |
| the harness binary was not executable for the agent | 30 | `/bin/sh: line 1: …/operant: Permission denied` | **agentic-OS gap** — the same family: the boundary closed over the harness |
| the harness's payload was missing | 23 | `error while loading shared libraries: libonnxruntime.so.1.24.4` | **other** — the harness's own packaging |
| the harness's own config did not parse | 2 | `Invalid TOML in …/observe.toml` | **other** — the harness's configuration |
| the harness's turn deadline expired | 6 | `Agent error: request timed out` | **other** — the harness's loop ceiling under a slow route |
| the harness's tools were all refused | (in the runs that survived) | `refusals.jsonl`: "tool … has neither an allow entry nor a standing grant and the seat is in lockdown mode" | **integration gap** — `policy.json` names a command vocabulary, not the harness's tool names, so the harness's seat refused every native call |

Two more findings sit above the runs, and they are why 341 bodies were spent on four causes:

- **The incident loop.** Four doctor findings were open (three smoke failures in a venture runtime
  that is a separate program, and one attested audit-chain break). Each heartbeat pass opened an
  incident per finding; each incident's research stage was dispatched; the harness failed; the
  failure opened "runs keep failing" incidents of its own. There is no backoff and no
  harness-fitness gate, so a known cause bought a body every fifteen minutes.
- **The health check watched the wrong harness.** The department's critical smoke check ran
  `operant --version` — which passes — while the harness the organization actually dispatched was
  the one that could not start. "A harness that cannot start must block its department" was
  therefore half-implemented: the binary was checked, not the ability to finish a stage.

## 2. Why the Harness could not have been the default

The adapter was installed on 2026-11-04 and had never dispatched. Three things stood between it
and a body:

1. **The driver pinned a file that no longer existed.** The installer pinned the launcher path it
   found; a Harness upgrade moved that path. The driver loaded (the kernel parses it), so nothing
   said otherwise — and a dead pin is invisible to every check the kernel owns, because
   `build_cmd` is used for pass-rate grouping, not for health.
2. **The profile named a route no credential could serve.** The shipped `headless` profile
   disables stored credentials, and the installer only ever wrote `DEEPSEEK_API_KEY` /
   `DEEPSEEK_BASE_URL` — the *official* route, whose endpoint speaks a different protocol from the
   OpenAI-compatible route the operator's own Harness profile uses. A body would have died at its
   first model call with `MISSING_CREDENTIAL`.
3. **The installer could not express the route at all.** `--base-url` wrote one env var for one
   route. The route an instance actually runs on was inexpressible, and "re-run the installer
   after changing the model" did not hold: the writer found an existing override and left it.

## 3. What the first real dispatch found (two more defects, both in the kernel)

Switching the fleet over and watching the first bodies run found two defects that no reading of
the tree would have:

- **The plan's deny sweep fenced the harness's own bundle.** The installer granted the agent user
  read on the bundle it copied; the next `holon isolation apply --force` replaced that grant with
  a deny, because the plan fences every tree the kernel's reach does not name — and the kernel
  may not name a harness's tree (law 2). Every dispatch died in 0.2 s with `EACCES … realpath
  …/node_modules/holon-native`: the body never started, and the failure named a path rather than
  a cause. A driver now declares the trees its harness must read (`reads = [...]`); the kernel's
  reach grants them, so the plan's grant and its deny sweep read one list and the order stops
  mattering.
- **One body's read closed the organization's door.** The broker is the only door an isolated body
  has. The CLI caught `(LookupError, ValueError, RuntimeError, OSError)` but not a database error,
  and the broker's request handler caught only `OSError` — so one body's `recall`, whose sensor
  row hit a read-only connection, raised `sqlite3.OperationalError` past both, and the broker
  was gone: every other body on the instance lost the organization at once. A database error is
  now an answer, and a request that breaks the handler is that request's failure, not the
  service's end.

## 4. What changed

**The installer** (`adapters/deepseek-harness/install.py`):

- `--provider <route> --base-url <url> --api-key-file <file> [--api-key-env <VAR>]` declares any
  OpenAI-compatible route as a `llm-pi-ai` provider profile — the shape the operator's own profile
  uses — with the key in `$DSH_HOME/.env` under the env var the profile names. A provider without
  an endpoint is refused by name.
- The installer's own patch entries are rewritten by id on every run; an entry it does not own
  survives. The composed profile is verified to carry the route **before** the driver is written.
- The driver pins `adapters/deepseek-harness/bin/dsh`, a link the installer refreshes. A Harness
  upgrade now moves the target, not the driver.
- The driver declares the bundle tree it needs to read, so the boundary's own plan grants it.

**The kernel**:

- `holon/execution/drivers.py`: a driver may declare `reads = [...]` — the trees its harness must
  read and no driver `[env]` names.
- `holon/execution/isolation.py`: `reach()` grants them, so the plan's grant and its deny sweep
  read the same list; and the broker answers a request that breaks it instead of ending the
  service.
- `holon/cli.py`: a database error is an answer, not a traceback.
- `holon/execution/schedules.py`: the staffing note named the first configured driver in name
  order — on the live instance, a harness nobody ran. It now names the driver the department
  runs, else the one the organization runs, else the old fallback. A new hire joins the fleet the
  fleet is on.

**The plugin** (`adapters/deepseek-harness/plugin`): one new native tool, `holon_run` — a run's
stage, driver, outcome, accepted result and the tail of the harness's own log. The Command
Center's run ledger shows this in the browser; the native surface showed nothing, so the audit
above read 341 logs by hand. The two bundles are unchanged in every other respect: the run profile
carries `holon-native`, the operator's profile carries `holon-native` and the Command Center, and
they share one instance and one `holon.json`.

**The instance**: every employee moved to the Harness driver; the critical health check now runs
the link the driver pins (and no longer a harness nobody dispatches); the harness's read reach was
granted to the agent user; the long-running services were restarted onto the current code.

## 5. The guards

`test_a_custom_route_is_declared_and_the_template_root_is_replaced`,
`test_a_second_run_replaces_the_route_and_keeps_a_foreign_entry`,
`test_the_key_is_written_to_the_env_the_route_names_and_nowhere_else`,
`test_a_provider_without_an_endpoint_is_refused_by_name`,
`test_the_native_tool_shows_a_run_and_the_tail_of_its_log`,
`test_the_hire_note_names_the_driver_the_organization_runs`,
`test_a_driver_declares_the_trees_its_harness_must_read`,
`test_a_database_error_is_an_answer_not_a_traceback`,
`test_one_failed_request_does_not_end_the_broker`.

## 6. How it was measured

- **Conformance:** `holon adapter test deepseek-harness` — **5/5 clauses passed**: the driver
  reaches the brief, a plan is graded G1 with the working directory untouched, the approver
  decides, the executor writes the file the plan named, and the verifier passes it. Real model
  calls, a real stage each.
- **As the agent user:** the harness starts through the isolation runner, resolves its bundle,
  reads its credential from the isolated home, and answers a model call.
- **Live:** the instance's own heartbeat dispatched research stages on the new harness, and the
  run ledger shows them on `deepseek-harness` instead of `operant`.

## 7. What this does not do

- **Operant is not production-grade here.** The driver stays installed and the binary stays on the
  machine; it is simply not what the organization dispatches. Its own failure classes (§1) are
  untouched by this record.
- **The incident loop is not fixed.** A cause that persists still opens incidents every pass; the
  churn is real and is the next thing worth closing (a backoff, and a gate that stops dispatching
  when the harness cannot finish a stage).
- **The stack-B smoke failures are not ours.** Three of the four doctor errors are defects in
  scripts that live in the venture runtime — a separate program (law 10). They are reported, not
  fixed, and the organization does not wait on them.

## 8. Open, with the measurement that says so

- **A long-running service that was started before a code change runs the old code.** Measured
  live: the Notion mirror (running since Nov 4) died on a driver file the newer installer wrote,
  and the broker (running since Nov 4) died on the `recall` above. The deploy rule in AGENTS.md
  says to re-run the installer after a change; it does not say to restart the services, and
  nothing enforces either. Both were restarted here; the rule is the open item.
- The conformance suite spends real model calls and a real stage per clause; it is the proof that
  the Harness runs a body, and it is slow enough that a reader should measure it rather than
  assume it.
- The `harness` health check watches the link, not the route: a route that stops answering shows
  up as failed bodies, not as a blocked organization. The route has its own check (the model
  gateway probe), and the two are separate seams.
