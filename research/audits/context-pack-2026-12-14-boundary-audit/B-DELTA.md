# What landed since round 3 (2026-12-14), and the decision that is open

## Executed after round 3 (owners: Chair-seat agent, platform-ops pipeline)

- **Logbook-sync removed entirely** (owner ruling 2026-12-14: the mechanism is deprecated; the Notion system was re-architected separately): `logbook-sync.timer`+`.service` disabled, unit files deleted, `capabilities/logbook/` tarred to `backups/archive/logbook-removed-20261214T203527/` (1.4M) and deleted; the 388M `adapters/deepseek-harness.REMOVED-20261210` tree archived the same way. Doctor briefly spiked 19→22 ERR because the kernel's smoke registry still names the deleted `logbook:logbook` route (`org: logbook:logbook failed`, `smoke.dead_subject`) — a boundary leak, not a sync problem.
- **A1 gates**: 83 dead-subject NULL gate ROWS deleted (never staged-release — round 2's adopted order, round 3's correction). Gates now gated 74 / probing 18 / retrying 15; 66 live-subject NULL rows remain (kernel bind path, doctor's own text).
- **A2 authority**: 23 kernel-demoted G1 class rows restored to G2 via `holon charter authority` (G1 now 0; decay watch = the floor's falsifier).
- **A3 roster**: 3 drift seats dossier-probed ×2 and promoted; 3 never-ran enabled seats retired. Enabled 20, production 52, violations 0.
- **B1 lane fix landed by the pipeline unaided** (execute + verify done; a second execute succeeded). F-01 shape and the Phase 1 package plan are CLAIMED and running this census. Sweep plan still refuses every planner seat (FIFO behind 3,500+ plan-ready).
- Carriers running at last census: package plan, F-01 shape, B1 execute. Throughput 1,020–1,041 runs/h. Tick noisy 136–355s (gate <240s unmet on this sample; Q37 needs 7 sustained days). Doctor 22 ERR / 115 WARN.

## The open decision (owner)

The owner now asks for a **clean boundary between the core kernel and everything else** — departments, capabilities, adapters, automations, tools, units — so the AOS can be operated by anyone, for any custom use case, without redundant friction when expanding or scaling. And the integrity mechanisms (anti-fragmentation, anti-redundancy validation) should be **baked into the kernel itself**, not performed by the Chair-seat agent each round. Round 4 must audit the full non-kernel surface and name the minimal boundary contract: what the kernel guarantees, what a department/capability/adapter must declare to plug in, and how the kernel validates the seam continuously (the logbook route is the worked example: a deleted capability left the kernel's smoke registry pointing at a ghost, and doctor paid for it until a human noticed).
