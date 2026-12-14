# AOS hierarchy as designed, and as staffed (2026-12-14 04:18 IST)

## Departments (12) and their heads

| department (slug) | display | head (HOD) | employees |
|---|---|---|---|
| executive | Executive Office | Ava (emp_01M5DYT6K005920WY8YWRPCK93) | Ava, Uma, Vik |
| career-pipeline | Career Pipeline | CAR-lead | Nila, CAR-checker |
| community-loo | Community LoO | LoO Lead | LoO Maker, LoO Checker, LoO Conversational |
| design-aesthetics | Architectural Leads | ARC-lead | Sena, ARC-checker |
| freelance-agency | Freelance Agency | FRE-lead | Remy, FRE-checker |
| lifeos | LifeOS | — (no head) | — (no employees) |
| opportunity-recon | Opportunity Recon | OPP-lead | OPP-maker, OPP-checker |
| ops | Operations | Ops Lead | Ops Maker, Ops Checker |
| oss-growth | Oss Growth | Iris | Nyx, Cato |
| platform-ops | Platform Ops | Rook | Ada, Juno |
| tools | Tools | Tess | Milo, Cara, Oto |

Total: 33 employees. LifeOS is an empty department (no head, no staff).

## Who reports to whom (dept × staff, roles, concurrency)

- Executive Office (dept_01M4R96CA): Ava — head, planner, steward, executor, conc 2; Uma — researcher, conc 3; Vik — verifier, conc 3.
- Career Pipeline: CAR-lead — head, steward, conc 1; Nila — executor, planner, conc 3; CAR-checker — researcher, verifier, conc 3.
- Community LoO: LoO Lead — head, steward, conc 1; LoO Maker — executor, planner, conc 3; LoO Checker — researcher, verifier, conc 3; LoO Conversational — executor, conc 2.
- Architectural Leads: ARC-lead — head, steward, conc 1; Sena — executor, planner, conc 3; ARC-checker — researcher, verifier, conc 3.
- Freelance Agency: FRE-lead — head, steward, conc 1; Remy — executor, planner, conc 3; FRE-checker — researcher, verifier, conc 3.
- Opportunity Recon: OPP-lead — head, steward, conc 1; OPP-maker — executor, planner, conc 3; OPP-checker — researcher, verifier, conc 3.
- Operations: Ops Lead — head, steward, conc 1; Ops Maker — executor, planner, conc 3; Ops Checker — researcher, verifier, conc 3.
- Oss Growth: Iris — head, steward, conc 1; Nyx — executor, planner, conc 3; Cato — researcher, verifier, conc 3.
- Platform Ops: Rook — head, steward, conc 1; Ada — executor, planner, conc 3; Juno — executor, planner, conc 3. (Platform Ops has NO researcher/verifier seat.)
- Tools: Tess — head, steward, conc 1; Milo — executor, planner, conc 3; Cara — researcher, verifier, conc 3; Oto — executor, planner, researcher, verifier, conc 3.

Pattern: each department is head + one planner/executor + one researcher/verifier. Heads carry concurrency 1 everywhere except Ava (2).

## Authority table (the signing ladder as it stands now)

Wildcards: chair `*` G4 (2026-10-12, "the Chair holds full authority"); Ava `*` G3 (2026-11-24, "the CEO arbitrates across departments at grade 3"); every other head `*` G2 (2026-11-24, "a HOD signs its own department's grade-2 work") except Ops Lead whose wildcard row reads "the operator's ruling: incidents belong to ops; grade 3+ still escalates" (2026-11-26).

Class rows BELOW wildcard (21 rows, all kernel demotions after 2 failed verifications, most written 2026-12-12/13): Ava improvement G1, incident G1, repair G1; Tess improvement G1, skill-refinement G1; Rook improvement G1, skill-refinement G1; CAR-lead improvement G1, routine-repair G1 constellated; FRE-lead improvement G1, skill-refinement G1; ARC-lead improvement G1, skill-refinement G1; Iris improvement G1, skill-refinement G1; OPP-lead skill-refinement-class rows G1; LoO Lead improvement G1, skill-refinement G1, daily-quote-verification G1, verify-social-publish G1; Ops Lead improvement G1, incident G1, repair G1.

One surviving Chair widening: OPP-lead improvement G3 (2026-12-13, "alternate G3 signer so the Chair bucket stops being single-seat"). Ava's identical improvement G3 widening of the same day was demoted back to G1 on 2026-12-13T15:42 ("2 failed verification(s)"). Demotions carry `[governance] authority_demote_ttl_h = 168` — ceilings re-narrow within the week by construction.

## The four tiers (owner ruling, 2026-11-24)

1. Script lane (no-risk production tasks): auto-approved by operation_auto_approve.
2. Internal policy: grade ≤2 in listed classes, plan body without apply/command/cron/decompose payload, decided by `policy:internal_approve` (no employee).
3. HOD: signs own-department grade-2 work (wildcard G2, class rows permitting).
4. CEO (Ava): cross-department arbitration at G3 (wildcard G3).
5. Chair (human owner): G4 wildcard; the only signer above CEO ceilings, breaker releases, promotions.

## Approval pressure (live, 2026-12-13 ~22:40 UTC)

Ready approvals 721: chair improvement G2 217 + G3 98 (unreachable at G3 until OPP-lead widened; now OPP-signable but still minted to chair), chair incident G2 21, chair repair G3 8, chair repair G2 3, chair incident G3 3; Ava skill-refinement G2 279 (her class row is G1 — demoted), Ava skill-refinement G3 4; OPP-lead skill-refinement G2 46; others small.

Decisions in the last 24h: policy:internal_approve skill-refinement 107 + improvement 88; Ava improvement 47, repair 17, incident 13; Tess skill-refinement 32; LoO Lead skill-refinement 30; OPP-lead improvement 24; plus smaller HOD decisions. Total human+brain decisions ≈ 300/day against minting far above that.

awaiting_chair 350, awaiting_delegated 371 (holon status). `approval.starvation` ERR: 818 works in needs_input because an approval outlived its seat.
