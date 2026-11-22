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
