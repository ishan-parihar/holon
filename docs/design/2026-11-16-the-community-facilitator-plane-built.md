---
status: built
date: 2026-11-16
---

# The community facilitator plane — the built implementation, and the CRM as its interaction surface

**Status:** built and verified in the live instance (`$HOLON_HOME`). The operation is declared and
**waiting on the Chair's approval** (G3) — the schedule has not started.

**What this answers.** The three lanes (pulse, curiosity, notifier, quotes) are replaced by one
steps-operation. This record is the architecture of what was built, where the CRM plugs in, and how
the agent runs a cycle.

## 1. The shape

One operation, three steps, declared in the kernel's own vocabulary:

```
operation "The community facilitator cycle"   (dept community-loo, cron 0 */6 * * *, lane full)
  │
  ├─ 1. script      community_check.py --for-dag      free: no body, no tokens
  │        loads state → joins the CRM → ONE decision → writes the mandate to state
  │        exit 0 = nothing to do     exit 1 = there is a mandate
  │
  ├─ 2. branch_one  depends_on [0]  on: failure
  │        no mandate → the branch is not taken, the body is cancelled, the cycle costs nothing
  │
  └─ 3. agent       depends_on [1]
           reads the mandate (which already carries the relationship), grounds it through
           loo-search, drafts ONE message, sends it through cli/loo, files the outcome.
```

`branch_one` is not a node — it is a conditional edge. The kernel takes it when its trigger ended
in the branch's outcome (`on`), and the step behind it is cancelled otherwise. That is the whole
cost model: **the agent runs only on the cycles where a human would actually be served.**

The exit-code inversion is deliberate and load-bearing: the body wakes on *failure*, so "there is
work" must be the failing exit. `--for-dag` is the seam that expresses it; without the flag the
step always exits 0, which is what a hand run wants. Verified live both ways:

| Cycle | Verdict | Exit | Effect |
|---|---|---|---|
| quiet | `NONE nothing eligible` | 0 | branch not taken, body cancelled |
| mandate | `MANDATE reply {…}` | 1 | branch taken, body wakes |

## 2. Where the CRM plugs in

The CRM (`capabilities/crm`, the `rel-intel` brick) is the **relationship store**; the department is
the **interaction surface**. They answer different questions, and a reply needs both:

| Question | Owner | Read as |
|---|---|---|
| *who is this person to me?* | CRM | `rel-intel contacts context --json <slug>` |
| *what was said, in the community's voice?* | department | the Telegram surface, `cli/loo`, the LoO skill |

The join is one module, `community_crm.py`, and it is deliberately a **narrow adapter over the CLI**
(argv in, JSON out) rather than an import of the brick: the brick is relocatable, the department is
not, and an import would turn the brick's module layout into the department's dependency.

**The read.** `contacts context --json` returns the CRM's own computed brief, and the bridge passes
it through as the CRM shaped it, lifting only the two fields the decision needs:

```
contact:   name, slug, tier, communities
temporal_context.cadence:  {days_since, cadence, status, overdue_by_days}
engagement_guidance:       their_role_to_me, my_role_to_them, developmental_stage, …
recent_journal_signal:     date + excerpt
depth_grade:               hollow | thin | …
```

**The rule that makes it a precondition, not enrichment.** `reply` in the taxonomy declares
`requires=("candidate", "crm_member")`. A candidate is only "crm_member" when the store vouches for
the person **and** their tier cadence allows a touch. A relationship reply written without knowing
the relationship is not a cautious version of the action; it is a different and worse action. So the
plane refuses to offer `reply` until the CRM answers — and an unknown member is never a free pass.

**Cadence is the CRM's, never ours.** `OVERDUE` from the CRM is read as *permission* (the
relationship is behind, which is exactly when a thoughtful reply matters); a cadence that has not
elapsed is a refusal. The plane keeps no second copy of the arithmetic.

**The gate is read, never opened.** `outbound_state()` reports whether the CRM's master outbound
switch (`allow_outbound`) is open. This module never writes that file: it governs every department
at once, and a lane that could open it would defeat it. Today it reads `closed`, and the mandate
still carries that state so the operator sees why a send would be refused before a body is woken to
be refused.

**The write.** `record_interaction()` journals the interaction after the door has confirmed a send —
`--reason` is mandatory (AD-032), and recording a send that did not happen would corrupt the very
cadence the read depends on.

## 3. The state object

Four sent-markers became one document, `data/community_state.json`, with one writer
(`community_state.py`):

| Field | Answers |
|---|---|
| `last_action` | the newest firing per kind — the cooldown record |
| `served_ids` | everything the community has seen (bounded) |
| `candidates` | who is waiting, each carrying its CRM brief |
| `themes_opened` | what proactive already said, so it cannot repeat |
| `calendar_seen`, `flagged`, `new_members`, `needs_human` | the other eligible actions' inputs |
| `missed_cycles` | the honesty counter: quiet cycles are recorded, not invisible |
| `last_read_at`, `stale_after_min` | the cost guard on re-fetching the group |

Two files, two jobs: the outcomes ledger is append-only and says what happened; the state is
mutable and says what is true now. Written atomically (temp sibling + rename), and a corrupt file
raises rather than silently resetting — starting over would forget what the community already saw.

## 4. The closed action set — where the scale lives

Pulse and curiosity were two lanes because every cadence carried its own schedule, gate and marker.
Under this plane a kind of interaction is **one row**:

| Action | Body | Min gap | Requires | Risk |
|---|---|---|---|---|
| `reply` | yes | 30 min | a candidate **and** a CRM vouch | normal |
| `open_theme` | yes | 24 h | member conversation | elevated |
| `post_quote` | no | 12 h | a quote available | normal |
| `notify_calendar` | no | 10 min | pending events | normal |
| `moderate` | no | 60 min | a flagged message | elevated |
| `welcome` | yes | 24 h | a new member | normal |
| `escalate` | no | — | a human is needed | elevated |
| `stay_silent` | no | — | (the safe default) | normal |

Adding a kind of interaction is a row, not a lane. `escalate` is the human-judgement boundary;
elevated rows route to approval before sending; and the whole set is priced against
`[lanes] max_body_firings_per_day`.

## 5. Failure posture — one rule instead of two

| Concern | Before (per lane) | Now |
|---|---|---|
| Decision error | pulse fail-open, curiosity fail-closed | **fail-closed + ledger row**, always |
| Agent failure | run failed, task stuck | stage fails, task returns to the pool; next cycle re-decides |
| Duplicate | four markers, three wrong | one `last_action`, checked inside the door |
| Missed cycle | invisible, heartbeat green | `missed_cycles` + a decision row every cycle |
| Cost | an agent run per cadence | no agent run unless the free step found something |

The retired posture (reactive fail-open) existed because a gate that crashed *inside* an agent run
could silently kill the bot. With the gate outside the run, a crash costs one cycle — so the
universal rule is fail-closed with an audit row.

## 6. What is verified, and what is not

**Verified live, in the instance:**
- the checker runs in place, exits 0 on a quiet cycle and 1 on a mandate, and writes a ledger row on
  every cycle;
- the real classifier (`clef`, via `[classifier]`) answers and is read correctly — `reply` at 0.945
  confidence on a real member's real question;
- the real CRM resolves a real member (tier, communities, cadence, guidance, journal signal) and the
  brief is persisted into the state the body will read;
- the cooldown suppresses a second `reply` for 30 minutes, so a repeated cycle cannot double-send;
- the steps DAG validates against `contract.step_problems` with **zero** problems.

**Not verified — and these are the live risks:**
- **No message has been sent.** The CRM outbound gate is closed and `cli/loo`'s own guard applies;
  the send path end-to-end is untested.
- **The body step has never run.** Its command is prose describing the job; a real deployment needs a
  concrete brief template and a tested send, which is the next phase.
- **The operation is unapproved**, so nothing is scheduled yet.
- The Telegram read path (`cli/loo recon`) was not exercised by this work.

## 7. Defects the tests caught (and why they are listed)

- `float(x or 30)` turned a configured `0` freshness window into 30 minutes — a truthiness bug that
  would have silently defeated the cost guard.
- `mktime` read UTC stamps as local, so on a +05:30 host every fresh read looked 5.5 hours old and
  the group would be re-fetched every cycle.
- `decisions.picked` was handed the keyed envelope instead of one answer object, so a **working**
  classifier read as `model declined` on every cycle.
- `enrich_with_crm` built the brief on a copy and discarded it, so the state never carried the
  relationship and every cycle re-asked the CRM.
- The kernel package was assumed importable from the instance root, which is a *runtime* home and
  holds no `holon/` package at all.

Each is now covered by a test in `rehearsal/community-plane/`.