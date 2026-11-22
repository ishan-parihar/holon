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
