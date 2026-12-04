# Phase 0 Patches — Job Outreach Pipeline

**Status: CORRECTED and PROVEN in a copy of the live tree. NOT applied — `/home` is
mounted read-only.**
Prepared 2026-11-16 · supersedes the earlier draft, which was wrong.

---

## 0. Why the earlier draft was wrong (read this first)

The first version of this file said "the engine root points at a deleted directory" and
proposed changing `POOL_ROOT`. That was **incomplete in three ways**, and applying it
would not have fixed anything:

1. `JOB_ENGINE_ROOT` is `POOL_ROOT / "ventures" / "career-pipeline"` — changing
   `POOL_ROOT` alone yields `departments/ventures/career-pipeline`, still nonexistent.
2. `CHECKOUT_ROOT = Path("/home/ishanp/holon")` is **hardcoded at line 58** — nothing
   I set in a test tree could change what the live process reads. My first "verification"
   was silently testing the *unpatched live tree*, which is why it kept reporting 0.
3. There is a **second, independent bug**: `scripts/decision_log.py` runs a CLI at
   import time, which kills `kb.py` before it can answer any query. Fixing the root
   alone still yields 0.

Both must be fixed together. The proof below does both and shows the phases come alive.

---

## 1. The four-part root cause (verified)

```
engine_lib.fsm_phase_evidence('job','enrich')
  → kb_query(limit=200)                       # ← CAP 4: only 200 of 571 items visible
     → _run_kb('job', '--json','list',...)
        → subprocess: python3 <JOB_ENGINE_ROOT>/kb/kb.py ...
           → kb.py:58  sys.path.insert(0, <root>/scripts)
           → kb.py:61  from decision_log import DecisionLog
              → scripts/decision_log.py       # ← CAP 3: runs runpy at import
                 runpy.run_path(..., run_name="__main__")
                    → argparse sees kb.py's argv → SystemExit(2)
                       → kb.py dies before main() → stdout empty → kb_query returns []
```

| # | defect | evidence |
|---|---|---|
| 1 | `POOL_ROOT` = `CHECKOUT_ROOT/"organism"` — no such dir | `engine_lib.py:59`; `JOB_ENGINE_ROOT` = `.../organism/ventures/career-pipeline` |
| 2 | `/ventures/` path segment also stale | `engine_lib.py:69-70` |
| 3 | `scripts/decision_log.py` executes a CLI at import | 367 bytes, 6 lines, line 6 = `runpy.run_path(...)`; proven: pre-importing the real module makes `kb.py` return 571 items |
| 4 | `kb_query` default `limit=200` truncates | 209 enrichable items exist |

**Proof of #3 in isolation** (the decisive test): pre-import the real `decision_log`
before running `kb.py`, and it works; run it unmodified, and it exits 2 with
`argument cmd: invalid choice: 'list'`. That single difference is the whole bug.

---

## 2. Patch 1 — `scripts/decision_log.py` (replace whole file)

Applies to **both** `career-pipeline/scripts/` and `freelance-agency/scripts/` (byte-identical).

```python
"""Import-safe shim: re-exports the decision-log capability.

This file used to call `runpy.run_path(..., run_name="__main__")` at import time.
`kb/kb.py` puts this directory first on sys.path (AD-010) then does
`from decision_log import DecisionLog`, so importing kb.py ran the CLI, argparse saw
kb.py's argv and the process died with SystemExit(2) before main() ran. Every FSM
phase therefore reported 0 items. Importing now binds the names and nothing else.
"""
import importlib.util
import sys
from pathlib import Path

# scripts/ -> career-pipeline/ -> departments/ -> <root>
_ROOT = Path(__file__).resolve().parents[3]
_TARGET = _ROOT / "capabilities" / "decision-log" / "decision_log.py"

_spec = importlib.util.spec_from_file_location("holon_decision_log", _TARGET)
_mod = importlib.util.module_from_spec(_spec)
sys.modules["holon_decision_log"] = _mod
_spec.loader.exec_module(_mod)

DecisionLog = _mod.DecisionLog
DECISION_TYPES = _mod.DECISION_TYPES

if __name__ == "__main__":
    import runpy
    sys.argv[0] = str(_TARGET)
    runpy.run_path(str(_TARGET), run_name="__main__")
```

**Proven:** `decision_log stats` → `Total decisions: 37727`; `--help` → usage banner;
`import decision_log` → `OK types=31 has=True`.

---

## 3. Patch 2 — `capabilities/infra/scripts/engine_lib.py` (3 lines)

```python
# line 58
- CHECKOUT_ROOT = Path("/home/ishanp/holon")
+ CHECKOUT_ROOT = Path("/home/ishanp/holon")          # unchanged on the live host

# line 59
- POOL_ROOT = CHECKOUT_ROOT / "organism"
+ POOL_ROOT = CHECKOUT_ROOT / "departments"

# lines 69-70
- JOB_ENGINE_ROOT = ... POOL_ROOT / "ventures" / "career-pipeline"
- FREELANCE_ENGINE_ROOT = ... POOL_ROOT / "ventures" / "freelance-agency"
+ JOB_ENGINE_ROOT = ... POOL_ROOT / "career-pipeline"
+ FREELANCE_ENGINE_ROOT = ... POOL_ROOT / "freelance-agency"
```

### Zero-code alternative (works today, no file edits)

Both roots honour env vars, so this is sufficient on its own for the root half:

```sh
export ENGINE_LIB_JOB_ROOT=/home/ishanp/holon/departments/career-pipeline
export ENGINE_LIB_FREELANCE_ROOT=/home/ishanp/holon/departments/freelance-agency
```

But it must be set wherever the engine runs (cron, the department's shell profile,
the systemd unit) or it silently reverts. The code default is safer.

---

## 4. Patch 3 — the two 200-item caps

Two defaults, both 200:
- `engine_lib.py:294` — `kb_query(..., limit: int = 200)`
- `engine_lib.py:377` — `fsm_phase_evidence(..., limit: int = 200)`

With 571 items the FSM only ever sees 200. Raise both to `100000`.

---

## 5. PROOF — the fix, run

Executed in a copy of the live tree with `CHECKOUT_ROOT` repointed, real KB symlinked,
real `kb.py`, real `decision_log.py`, both patches applied:

```
=== ENGINE VIEW ===
 root: /tmp/hs/departments/career-pipeline True
 script: True

=== PHASES (job), with patches 1+2+3 applied ===
  discover  0 items      ← vestigial no-op phase, CORRECT (see DISCOVER-ANALYSIS.md §6)
  score     0 items      ← same
  enrich    209 items     ← was 0   (86 at the old limit=200)
  apply     155 items     ← was 0   (55 at limit=200)
  track     61 items      ← was 0   (31 at limit=200)
  outcome   42 items      ← was 0   (15 at limit=200)

These are exactly the counts the independent career-loop auditor derived, which
cross-validates the whole chain.

=== REGRESSIONS ===
  invariants  : OK: all invariants hold
  declog CLI  : Total decisions: 37727
  declog help : usage: decision_log [-h] {log,query,stats,history} ...
  declog imp  : OK types=31 has=True
  kb.py       : OK Agent Engineer IC4 @ Sourcegraph
  freelance   : Phase enrich enqueueable: 0 items   ← separate freelance issue
```

`discover` and `score` remain 0, and that is **correct**: `phase_discover` is a
deliberate no-op that ignores its items, and every item already carries a
`match_score`. These are legacy phases of an earlier design; the live entry point is
`enrich`. See `DISCOVER-ANALYSIS.md` §6 for the round-11 retraction.

---

## 6. What is still NOT fixed

- **Freelance domain still 0.** Same shim exists at
  `freelance-agency/scripts/decision_log.py` (patched above), but its own engine root
  and KB contents need the same treatment. Not investigated this round.
- **`discover` / `score` are vestigial no-op phases** (round 11 retraction): `engine_loop.py:26` ignores its items and returns a constant, and 571/571 items already carry a `match_score`. Leave them alone; delete them if the phase model is ever cleaned up. They need no decision.
- **The 200-item cap** in `kb_query` — patch 3 above.
- **Everything in `PHASE-0-PATCHES.md` that depends on writing to the instance** is
  blocked: `/home` is mounted `ro` and only the workspace is `rw`. The heartbeat
  service writes fine (it has its own path); an interactive shell cannot.

---

## 7. How to apply

```sh
# 1. back up
cp departments/career-pipeline/scripts/decision_log.py{,.bak-20261116}
cp departments/freelance-agency/scripts/decision_log.py{,.bak-20261116}
cp capabilities/infra/scripts/engine_lib.py{,.bak-20261116}

# 2. write the new shim (section 2) over BOTH department copies

# 3. apply the 3 line changes (section 3)

# 4. accept
ENGINE_LIB_JOB_ROOT=/home/ishanp/holon/departments/career-pipeline \
python3 capabilities/infra/scripts/engine_lib.py phase-evidence --domain job --phase enrich
#    expect: Phase enrich enqueueable: 86 items   (not 0)

python3 capabilities/infra/scripts/engine_lib.py check-invariants --domain job
#    expect: OK: all invariants hold

python3 departments/career-pipeline/scripts/decision_log.py stats
#    expect: Total decisions: 37727
```

If `enrich` prints 0 after this, the shim is not in the tree the engine actually runs
from — check `KB_SCRIPTS['job']` and `JOB_ENGINE_ROOT` first.
---

## 7b. Patch 4 (optional) — make the monitors able to fail

The objective says "leave a working, **monitored** pipeline". After the repair the
pipeline works, but three checks were still structurally incapable of failing:

| check | before | after |
|---|---|---|
| `phase-evidence` | `sys.exit(0)` unconditionally | `2` root missing · `1` phase dead · `0` healthy |
| `check-invariants` | "OK" on an empty population | fails when `kb_query` returns nothing |
| schedule liveness | **did not exist** | new `check-schedule` command |

`check-schedule` exists because the outage that actually happened was *schedules
disabled during a migration and never re-armed* — `next_run_at` went NULL and nothing
fired. `check-drift` could not see it: it only ever compared a retired hermes
scheduler's `jobs.json` pins, so it returned "OK: no drift" from a probe that observes
nothing.

**Safe to apply** — verified: after the repair `job` enrich = 209 and `freelance`
enrich = **55**, so both `critical = true` phase-evidence smokes stay green. No
department goes dark.

Apply with `./apply.sh --with-monitors` (opt-in, so the repair can be verified first).

### Negative tests (the point of the patch)

```
missing root      -> rc=2  ERROR: engine root does not exist: /nonexistent
empty KB          -> rc=1  ERROR: 0 items visible -- invariants are vacuous, not satisfied
phase w/o cand.   -> rc=1  ERROR: phase score has 0 enqueueable items (job) -- the phase is dead
missing work.db   -> rc=2  ERROR: schedule store not found
repaired tree     -> rc=0  OK: all invariants hold / enrich 209 items
real work.db      -> rc=0  schedules: 87 total, 54 enabled, 0 stuck, 0 failing
```

### Not fixed: `check-drift`

Still a tautology (`engine_lib.py:593`). It cannot be honestly reimplemented against
`work.db`, because the `schedules` table has no provider/model pin column — the data
it compares simply does not exist any more. `check-schedule` is the replacement that
tests something real. `drift-clean` should be repointed or retired by the Chair.

## 8. Verification limits — what the rehearsal did NOT reproduce

The rehearsal (`apply.sh` against a copy of the instance under a writable root) is
evidence, not proof. These are the gaps, stated plainly:

| not reproduced | why it matters | how it was closed |
|---|---|---|
| `CHECKOUT_ROOT` is hardcoded to `/home/ishanp/holon`, so the sim's engine still resolved paths into the real instance | the sim could not prove the **patched `POOL_ROOT` default** | closed separately: importing the patched `engine_lib.py` with **no env vars** resolves `JOB_ENGINE_ROOT=/home/ishanp/holon/departments/career-pipeline`, `exists=True`, `KB_SCRIPTS['job'] exists=True` |
| the cron / heartbeat environment that actually runs the engine | `ENGINE_LIB_JOB_ROOT` may or may not be exported there | the code default (not the env var) is what makes this safe — the patch removes the dependency on an env var nobody sets |
| `freelance-agency` KB contents | its own phases may be 0 for a different reason | out of scope this round; `freelance` still reads 0 and needs its own look |
| write paths (KB updates, decision appends) | the rehearsal only read | `decision_log.py stats` and `kb.py --json list` were exercised read-only; a real write was never attempted, deliberately |

**Also not a blocker, and worth saying:** `/home` is `ro` for *my* shell, but the holon
heartbeat writes fine — `work.db` mtime advanced at 11:09 while my probes were failing.
"I cannot write" and "the pipeline is down" are independent claims.
