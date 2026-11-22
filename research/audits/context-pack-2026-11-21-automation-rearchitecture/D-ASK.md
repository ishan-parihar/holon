# D-ASK — the open decisions, with the proponent's proposal and the falsifier for each

Five decisions are open. Each row states the proposal being put forward, why it is proposed, and what
evidence would prove it wrong. **The reviewer is asked to recommend, not merely to approve**: where the
proposal is wrong, the round should say what should replace it.

---

## Q1 — The failure taxonomy: what kinds of failure exist, and what each one *means for retrying*

**Proposal.** Five modes, derived from evidence the kernel already records, because R3 removes the
ceilings and leaves the breaker as the only thing standing between "limitless" and "unbounded waste".

| mode | triggered by | response |
|---|---|---|
| **agent** | run failed, class ∈ {`route_timeout`, `no_output`, `deadline`}; or dispatch `crashed` | retry the same stage |
| **operational** | run failed, class ∈ {`permission`, `missing_dependency`, `invalid_configuration`, `tools_refused`}; or dispatch `spawn_failed` | do **not** retry on a clock; wait for a repair signal |
| **efficacy** | the run **succeeded** but verification failed, or the grade fell below its floor | **no retry** — a rework (a new plan stage carrying the failure) |
| **rubric** | the run succeeded but the result violates the contract, or the judge rejects on rubric | retry with feedback, bounded, then reclassify as efficacy |
| **unknown** | class = `unknown` | retry once as agent, then reclassify as operational |

**Why.** `backed_off()` gates all work and reads none of the three vocabularies (B5). Three of the five
responses are *not* "wait longer" — operational waits for a repair, efficacy waits for a rework, rubric
waits for a better attempt — which is what makes R3 safe.

**Falsifier — and this is the serious one.** The mapping is written against `runs.failure_class`, but
**568 of 711 failures (80%) carry no usable class** (B2: 351 null, 217 `unknown`). A taxonomy keyed on
that column is blind on four failures in five. If the proposal cannot say what happens when the class
is absent, it is not implementable as written.

---

## Q2 — The ladder: what key, and what numbers

**Proposal.** Key the breaker on `(work, stage, mode)` rather than `(work, stage)`, because today one
counter serves every failure kind and a job that failed operationally three times shares a bucket with
one agent failure. Agent keeps the existing `10 min × 2^(n−n₀)` capped at one day; rubric retries at
most twice then becomes efficacy; operational and efficacy have **no time ladder at all**.

**Falsifier.** If a per-mode counter fragments the evidence so that no single mode ever reaches its
threshold, the incident never opens and the breaker never engages — the estate reads healthy while
nothing runs, which is the exact failure the last round found.

---

## Q3 — Escalation: which modes may ever be silent

**Proposal.** operational opens an incident at **n₀ = 1** (a permission fault is never transient enough
to wait for); agent at n₀ = 3; unknown at 2; efficacy never opens one but **is counted** and surfaced
in the dossier; rubric is silent until it reclassifies.

**Why it matters here.** `failure_streak` is zero on all 88 schedules while 22 carry `missed` (B3). The
estate's existing escalation channel is already not reporting its own condition. The operator's success
condition is *zero silent failures*, so every mode needs a declared audience.

**Falsifier.** If operational-at-1 produces incident volume that buries the Chair, the threshold is
wrong and the round should price the alternative.

---

## Q4 — Re-arm: what releases a gated failure

**Proposal.** A repair signal, not a clock. An operationally-backed-off stage resumes when the relevant
check passes again — the department's `smoke` check, or `holon doctor` clearing the matching check id.
An efficacy-backed-off stage resumes only on a human `holon task replan`, or on the next firing
producing fresh work. Every transition writes an event.

**Falsifier.** If no check id exists that corresponds to a given failure class, the gate has nothing to
wait on and the proposal silently degrades into the timer it was meant to replace.

---

## Q5 — What the reviewer should challenge in the whole shape

Beyond the four: the round is asked to say whether the five-mode split is the right *axis* at all.
`FAILURE_CLASSES` names a **mechanism** (what broke, hence who repairs it); the five modes name a
**retry disposition**. They are orthogonal. If the reviewer judges that a single axis would be simpler
and no less safe — or that a different split would catch the 80% unclassified — that is the most
valuable finding this round can return.