You are a principal engineer auditing a live system you did not build.

Project: Holon — an agentic operating system. One Kernel (SQLite truth, a supervisor on a tick, a transit tree) launches agentic executives and area-secretary agents, one isolated uid per agent, enforcing graph, authority and approvals on every edge. It is operated by one human owner. You have been given no write access.

Files attached, in order — read them in the order attached:

1. C-LAW.md — the owner's standing rulings, closed questions, red lines. It binds. Where it decides a question, apply the decision and do not reopen it.
2. B-DELTA.md — what changed in the last 16 hours, measured. Read the measured section cold: it is what the Telegram briefings claim and what is actually in the DB.
3. F-LENSES.md — the lenses. Every finding must survive one.
4. Evidence files (F*): exact code slices, roster and authority census (F5-ROSTER.txt), and slices from the kernel. Cite by filename:line.

THE ASK
The owner wants the remaining architecture that would make the whole AOS genuinely self-evolving and self-healing, not merely failing quietly — with a department- and seat-level operational architecture underneath it. The system already HAS: a route ledger, a heal verdict classifier (report/agent/chair), 9 stage roles (head/planner/researcher/executor/verifier/steward plus chair), an executor/steward lane split, approval-grade authority, and an estate-integrity verifier. What it does NOT have, measured, is: per-seat operational roles; any outcome-linked (not act-linked) success semantics; a control plane that distinguishes "nothing is on fire" from "nothing is working"; and a mechanism by which departments learn from their own failures.

Answer these questions:

Q1. WHAT EXISTS that self-evolves anything, as opposed to failing safe? Rank the existing mechanisms (playbook learning, skill refinement, executor triage, Approvals curation, executor/steward seats) by actual closed-loop efficacy, citing the delta's numbers.

Q2. WHAT IS THE MISSING LAYER between "an automation produced a defect" and "the org learns from it" — given C-LAW's rulings (a) no body bypasses the owning department, (b) an export channel does not amend, (c) an evaluation without an owner is decoration? Sketch the minimum object set (kinds, writers, readers, verdict/action bindings).

Q3. WHAT DOES THE TELEGRAM SNAPSHOT PROVE? The owner sees CRITICAL lines about OSS Growth and Career Pipeline (recurring work, zero artifact-verified results / 72% failure). Given F5-ROSTER and the codebase, say which part of that is (a) a signal the kernel already knows and ignores, (b) a signal that exists nowhere, (c) an approval-authority bottleneck. Be specific about which.

Q4. THE HIERARCHY QUESTION, answered with teeth: what minimal seat-set, control-plane, or mechanism lets a CEO-level claim ("this fleet is healthy and evolving") be verified against the DB rather than asserted from a green doctor? Name the tables/edges/CLI paths you would add or change, and what must NOT change (C-LAW #7 and #10).

Q5. Is any part of this redundant with something already built and unwired, or already usable but unwired? We prefer wiring over new machinery. Say which.

ANSWER CONDITIONS
- Each numbered answer <= 300 words. No preamble, no closing pleasantries.
- Cite concrete file:line or DB column. If you cannot find it, say "not in evidence" rather than guess.
- Where you would exceed 300 words, prune to the claim, the evidence, the move.
- Do not propose rewrites of the tick. Propose product definitions.
