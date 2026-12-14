# F — Lenses for the re-architecture review

Each lens must name ONE finding the system's own words cannot express.

**Lens 1 — Span of control.** CEO holds 279 ready skill-refinement approvals at class-row G1 (demoted below her G3 wildcard). HODs hold conc 1. Policy decides ~195/day. Model the approval graph as a queueing network: what is the steady-state depth at each tier, and which tier saturates first under mint 3,169 incidents + 1,691 refines/day?

**Lens 2 — Delegation integrity.** The design says HOD signs own-dept G2; the kernel demotes HOD class rows to G1 after 2 failed verifications, and demotion wins over wildcard. Is a delegation ladder that the kernel re-narrows weekly a ladder at all? What demotion policy (floor, TTL, restore-on-success) would make delegation stable without making it permanent?

**Lens 3 — Minting as policy.** 5,170 kernel-minted roots/day. Every mint spawns approval demand downstream. The budget flip moved the throttle from global (unlimited) to departmental (12 results/day) — and departments now refuse with hundreds ready waiting. Where should admission control live: per-mint budget, per-department ceiling, or per-subject cooldown? What does each do to the other queues?

**Lens 4 — Hierarchy vs flat policy.** The owner wants CEO→HOD→staff. The kernel today is flat: policy sweep (no person), wildcard authority, department routing by mint defaults. Is hierarchy a staffing rule, an authority rule, or a kernel rule? What is the minimum per tier, and what breaks if Platform Ops (no researcher/verifier seat) and LifeOS (no staff at all) stay as they are?

**Lens 5 — Redundancy debt.** 84 disabled wake clones, dual-clock daily-apply-digest, 9 adopted-inactive units, 816 stale skill exports, 9 duplicate-skill candidates, one 3758-line module. Ponytail-audit order: delete first, consolidate second, leave third. Which of these actually cost flow today vs which are cosmetic?
