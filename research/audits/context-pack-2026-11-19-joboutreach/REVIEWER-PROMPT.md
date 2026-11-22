# REVIEWER PROMPT — the job-outreach pipeline

You are auditing a system you have never seen. The pack is all you have.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** Where the pack says
a control is enforced, ask what would happen if it were not. Where it gives a number,
ask what population and basis it rests on. If the pack does not contain the evidence for
something, say "not in evidence" — do not fill the gap from plausibility.

**The subject is one department of the Holon agentic-organisation runtime, called
`career-pipeline`.** Its components are named `kb.py`, `mass_apply.py`, `bos_apply.py`,
`application_log.py`, `daily_apply_digest.py`. Its store is `kb/items/*.md`. Its ledger is
`applications.jsonl`. If your reply is about a kernel, an arbiter, two drives, or any
component not named in this paragraph, you are auditing a different system — say so
plainly and stop.

## What I want

**1. The load-bearing question.** The pack lists seven open defects in E-ANALYSIS. Which
one, if true, does the most damage? Rank them. If a defect is missing from that list and
larger than all seven, name it.

**2. Audit the enforcement claims.** The pack says the outbound gate is real and was
"probed with a real refusal". Is that sufficient to believe it? What control does the
pack *claim* works without evidencing it?

**3. The one-writer table.** `kb.py` is the nominal writer of `kb/items/*.md`, but five
other scripts write the same files. Round 7 moved the lock into the write primitive.
Name a failure mode that survives that fix: which two writers, which interleaving, what
is lost.

**4. The queue's shape.** 97 matched rows, 13 ready, 83 blocked by one cause. The pack
says the queue is "short of verified contact paths, not opportunities". Is that supported,
or is it the pack's interpretation? What would you measure to decide?

**5. Is it implemented, or only architected?** Six components exist and the suites pass.
Name what the pack shows is *built and running* versus what is *described and correct*.

**6. What is structurally invisible to this approach?** A batch pipeline with a daily
human digest. What class of problem does that shape not see at all?

## Rules for your reply

- Every finding names the pack section it rests on.
- Every figure you use carries its population and basis, or you say it is missing.
- Separate three verdicts and never merge the first two: **your finding, verified against
  the pack**; **my finding, prompted by yours**; **unknown / not in evidence**.
- You may use web search. If you do, every web-sourced finding arrives with its URL and
  the date you read it. Questions 1, 3, 5 and 6 are **pack-only**. Questions 2 and 4 may
  draw on outside sources about agent runtime design — say which findings came from a
  search rather than from the pack.

Do not rewrite the pack. Do not propose a new architecture. Find what is wrong, weak or
unproven in this one.

Begin with the single most important thing you found, in two sentences.
