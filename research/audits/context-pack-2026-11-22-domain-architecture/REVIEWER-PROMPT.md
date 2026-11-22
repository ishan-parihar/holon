# Reviewer prompt

You are auditing a live job-application system's **domain architecture**. You have no session
history. The pack is everything you know.

## Your task

Find what stops this system achieving its objective at scale, across four classes:

1. **BOTTLENECK** — the one place that bounds everything above it.
2. **REDUNDANCY** — the same thing built twice where once would do.
3. **FRAGMENTATION** — one concept split across several homes, so no single edit is complete.
4. **INTEGRATION GAP** — a producer with no consumer, or a consumer reading the wrong thing.

The objective is concrete: **land a high-paying job**, via two lanes — international remote
(floor $100k, anchor $140k+equity) and Noida India (floor ₹80k/month, anchor ₹1.5 LPM) — running in
one infrastructure with a separate tag.

## Rules that bind your output

- **Treat every claim in the pack as a CLAIM TO AUDIT, not ground truth.** Open the cited file and
  line. Three claims in the previous round on this system were wrong when checked, and the operator
  adopted them before verification.
- **Every finding needs a file and a line.** A finding without one is an impression; label it as one.
- **Classify each finding**: `VERIFIED` (you opened the artefact and it says what the pack says),
  `REFUTED` (the pack is wrong — say what is actually there), `MY OWN` (a new finding prompted by
  the pack), or `NOT IN EVIDENCE` (the pack does not carry what would settle it).
- **Prefer one real finding over five plausible ones.** A clean answer where you find nothing is
  worth as much as a finding — say so plainly.
- **Do not restate the pack.** The operator wrote it. Audit it.

## What to weigh most heavily

The system has spent many rounds closing defects in its **gates** — the résumé gates are wired, the
renderer promotes on success, the measurement engine is re-runnable. Those are settled.

What is **not** settled is whether the architecture can carry a second market lane without the two
lanes corrupting each other. The pack's `MEASURED` section claims the scorer consumes exactly two
profile fields and that all geography and comp policy is module constants rather than spec reads. If
that is true, it is the bottleneck. **Verify it against the cited lines** — and if it is false, say
what the scorer actually reads.

## Output

Four sections, matching the four classes above. Under each, numbered findings. For each finding:

```
F<n>. <one-line claim>
   class    : BOTTLENECK | REDUNDANCY | FRAGMENTATION | INTEGRATION GAP
   verdict  : VERIFIED | REFUTED | MY OWN | NOT IN EVIDENCE
   where    : <file>:<line>
   evidence : what you actually read there
   cost     : what it costs the objective today
   fix      : the smallest change that closes it, and what it would break
```

End with a **RANKING**: the three findings that most limit the objective, and why those three.

Do not propose work the operator has already ruled out. The law section is binding.
