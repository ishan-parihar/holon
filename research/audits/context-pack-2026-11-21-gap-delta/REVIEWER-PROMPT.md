# Review task: are the open rulings still the right ones, given what has landed?

You are auditing a project's *decisions*, not its code. The pack holds four sections: the current gap
register (A-STATE), the rulings a previous round left open (B-ASK), the one law record that changed
(C-LAW), and the two artefacts that changed (D-EVIDENCE).

Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth. Where a claim is unsupported by the
artefacts beside it, say so and name what you would need instead.

## What has changed since the prior round

Three things, all measured at `main` ec847ad:

1. Both gates are clean for the first time: `holon lint --strict` 0 errors (was 5) and `genome lint`
   0 errors (was 4).
2. The AD corpus is **fully bound** — all six ADs carry a `binding:` or `meta-invariant:` marker,
   and the last unbound one (AD-006) is now bound to `tools/invariants/four-axes-current.py`. The
   lint used to refuse it; it does not any more.
3. A memory migration now carries a **lease**: `0011_dream_lease.sql` plus `reclaim_stale`, because a
   pass that died left a `running` row and the watermark read past it, skipping every run after.

## The questions, in order

1. **Which of the open rulings in B-ASK does the new evidence change?** The prior round put R7
   (explicit migrations) first and R3 (mint AD-007 superseding AD-006) third, conditionally. AD-006 is
   now bound to a falsifier that runs. Does that satisfy R3's condition, make it moot, or neither?
   Answer per ruling: **changed / unchanged / now moot**, with the reason.

2. **Is "fully bound" the same as "enforced"?** Every AD names an invariant, and each invariant is a
   script. But a script nobody runs is prose with a shebang. Look at C-LAW and D-EVIDENCE: is there
   anything in the pack that proves these invariants are *invoked*, as opposed to *existing*? If the
   pack does not prove it, say **not in evidence** — that is a real finding about the pack.

3. **The register is stale.** Four rows (M1–M4) are marked open and are fully built; A-STATE §4 says
   so. What is the smallest mechanism that stops a register drifting like this again, given that
   `genome lint` already has a `register` pack and did not catch it?

4. **The two-tier gate.** `holon lint` reports 0 errors and 215 warnings. The prior round's R4
   recommended a *scoped* zero-tolerance. Is 215 warnings on 0 errors a healthy steady state, or a
   gate that has been satisfied by reclassification? Answer from the pack; if the pack cannot settle
   it, say what measurement would.

5. **What is mis-ranked in A-STATE?** The register lists K1–K5 as kernel bugs and §6 as an incident.
   If you disagree with the ordering, name the row that should move and why. If the ordering is
   right, say so plainly.

## Output contract

For each of the five questions, give:
- **Verdict**: one of *changed / unchanged / now moot / not in evidence / no opinion*
- **Reason**: two sentences at most, naming the section you relied on
- **What would change it**: the specific artefact or measurement, if anything

Then close with **the one thing the pack does not know that it should** — a question nobody asked
whose answer would reorder the list.

Do not summarise the pack back to me. I wrote it.

Every claim must be answerable from this pack alone. Do not search the web: the subject is this
project's own state, and an outside source cannot settle a question about it.
