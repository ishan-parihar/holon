# The community plane — rehearsal (phase 1)

**This directory is a rehearsal, not a deployment.** The live instance (`$HOLON_HOME`) is
mounted read-only from this session, so the plane's code is built and verified here and
handed over as a patch. Nothing in `~/holon/departments/community-loo/` has been changed.

## Why a rehearsal at all

The change this replaces touches a live community: a facilitator bot that posts into a
128-member Law of One group. A patch first executed on the live system is unverified by
construction, so the work happens here against copies of the real files, and the live apply
step is a single, stated command.

## What is here

| File | Role |
|---|---|
| `community_taxonomy.py` | the closed action set — where the scale lives |
| `community_state.py` | one writer, one sent-marker (replaces four) |
| `community_check.py` | the free step: one decision, or none, and a mandate |
| `test_community_plane.py` | 23 tests, the gates run in place of the live tree |

## Run it

```sh
python3 rehearsal/community-plane/test_community_plane.py     # 23 tests
python3 rehearsal/community-plane/community_check.py --state /tmp/s.json --ledger /tmp/l.jsonl
```

## What was verified here

- **23/23 tests pass**, covering: the closed taxonomy and its fail-closed label
  resolution; per-kind cooldowns; eligibility requiring real state; the single
  sent-marker; served-id history derived from the record rather than a chat scan; the
  UTC/local staleness trap; a corrupt state refusing to reset; the confidence floor; an
  ineligible model answer refused; a mandate recorded *before* the body runs; a crashing
  decider costing a cycle rather than raising; and a ledger row on every cycle.
- **The stdout contract, end to end**, against the kernel's real `[classifier]`:
  `NONE <reason>` on every quiet path, exit 0, ledger row written. Five defects the
  tests caught in my own first draft: a truthiness bug that turned a configured `0`
  window into 30 minutes, `mktime` reading UTC stamps as local (+05:30 made fresh stamps
  look hours old), `Decider.on` read as a method rather than a property, a needless
  import of the kernel's service module, and an unhandled path that could raise.

## What this rehearsal does NOT reproduce

- The Telegram read/send path (`cli/loo`, telethon, the session).
- The kernel's step-DAG execution and the `branch_one` edge.
- The live classifier's **label calibration**: against the real instance the classifier
  answered, but its label did not map to the taxonomy, so the step correctly fell back to
  `stay_silent`. Wiring the taxonomy to the live model's vocabulary is a phase-1 task,
  not something this rehearsal can settle.

## The apply step (once the instance is writable)

```sh
cp rehearsal/community-plane/community_{taxonomy,state,check}.py \
   ~/holon/departments/community-loo/scripts/
# then declare the operation so the kernel runs script → branch_one → agent, and retire:
#   qou_pulse_gate.py  qou_curiosity_gate.py
#   qou-pulse-gated.sh qou-curiosity-gated.sh qou-pulse.sh
#   quote_sent.json  (folded into community_state.json)
```

## Phase 0 — the precondition, and why it blocks this

The plane's agent body cannot file an outcome while the isolated agent user cannot exec the
kernel CLI. Measured from this session:

```
touch /home/ishanp/holon/...           → Read-only file system
/proc/mounts:  /home  btrfs ro         ← the mount, not a policy
/home/ishanp      drwx--x---+  other::---   ACL: only uid 4294967295
~/.local/bin/holon → /home/ishanp/Documents/.../holon/bin/holon
```

The launcher is a symlink into a tree the agent user cannot walk to, so the agent never
reaches the broker code that is supposed to relay its `holon` calls. That is the `EACCES`
behind 114 of 114 failed community runs. The kernel-side fix belongs in
`holon/execution/isolation.py` (`reach()` grants read trees but not the launcher's own
path chain) and must be tested there — it is a trust-boundary change, so it is not bundled
into this rehearsal.