# B — the ask

**Q1 — Ownership.** `E-OWNERSHIP` measures 229 findings of which **zero errors are a kernel defect**. Is
that a *defect in the lint* (it does not know or record its subjects' owners), a *defect in the tree*
(the content should never have reached this repo), or simply *correct* (a gate that reports what the
tree contains)? If it is the lint, name the smallest change that would make `--strict` usable locally —
and say whether it belongs in the rubric or in the operator's workflow.

**Q2 — The three plans.** `genome.W006` flags **three** records answering the same question
(`2026-11-08-executing-the-remaining-gaps.md`, `2026-11-19-outline-plan-remaining-gaps.md`,
`2026-11-20-outline-plan.md`) plus four more near-duplicate pairs from 2026-11-14/15. What is the
mechanical rule that decides which one a reader should open, and where should it live so a future agent
does not write a fourth?

**Q3 — The bottleneck.** `D-EVIDENCE` measures the heartbeat at 2.9 s + 7.4 s on a fresh instance and
20.9 s + 14.0 s live, and isolates the live cost to **one 20.6 s HTTPS call** to
`api.telegram.org/bot…/getMe`. Is the bottleneck the loop, the call, or the fact that a *credential
check* runs on the same cadence as a *state check*? Name the smallest change that lowers detection
latency without lowering what is detected.

**Q4 — Fragmentation.** `E-OWNERSHIP` says the operator's records carry **no status line** (105 of 138),
name `/home/ishanp/` (21 files), and duplicate each other (27 pairs). Are these three the *same* defect
— no authority recorded per record — or three different ones? If the same, what one mechanism prevents
all three from recurring rather than patching them?

**Q5 — The integration gap that matters most.** Every join this session closed (J1, J4, G3, X1–X3) was
**capability with no caller**. What join is left has that shape? Name it, and say which side writes and
which side would read.

**Not in evidence — say so rather than guessing:** which of the 229 findings the operator would ratify;
whether the 5 open asks should be withdrawn; the arbiter's denominator (queue depth at the chokepoints).
