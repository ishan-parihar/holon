# VERIFICATION — the rulings round, verified (2026-11-19)

A context-pack round on the **Hydrogen venue** (`gemini-4-hydrogen` at `xhigh`, page 249, sent
20:00:49, reply 36,789 chars archived). Subject check: the reply carries 40 `holon` hits against
the pack's 64, `bylaws` 7/8, `balance` 7/6, and **zero** wrong-subject markers (job-outreach 0,
resume 0, trading 0). It is about this system.

The reviewer audited the pack's *baseline* before advising, and found real defects — including two
in my own evidence. The verification pass below decides each.

## Bin 1 — their finding, verified against the artefact

**V1. My pack carried a law count that does not exist.** B-EVIDENCE E6 said "laws 1–7 and 11 have
packs". `AGENTS.md` declares **ten** laws; there is no law 11. My typo, shipped to the reviewer,
and they caught it in their first paragraph. Corrected in `B-EVIDENCE.md` this session.

**V2. My pack carried a stale edge count.** E3 said `pack_imports` reports "16 findings, all
warnings". Measured now: **0**. The peer's W5.3 closure landed at **15:11** (`7109123`, "close W5.3
the way the plan's falsifier says — assert the shape, not the gap"), which narrowed the pack to
acknowledged module-scope edges: 2 reverse edges exist, **both** in `DELIBERATE_UPWARD`
(`capabilities/context.py → execution.work`, `integrity/doctor.py → execution`), so `findings()`
returns empty. My E3 measured the tree *before* that commit. The reviewer's arithmetic was right
(105 warnings with no `import.*` lines) and both of their proposed explanations were wrong: the pack
**is** in `--strict` (`"imports" in PACKS` → True) and both measurements ran the same configuration
at different commits. Corrected in `B-EVIDENCE.md`.

**V3. `docs/ARCHITECTURE.md` says "twelve packs"; there are 24.** Line 107. Verified by
`len(lint.PACKS)` = 24. This is the same stale-prose class the census round found (A1) — the map
drifted while the code grew. Fixed this session.

**V4. `shell=True` is real and in the kernel's remote path — but not where the ruling says.** Two
real call sites: `holon/execution/drivers.py:362` (the harness launch) and
`holon/execution/service.py:1384` (a driver's `build_cmd`). The other two hits are a comment in
`isolation.py:284` and a **docstring** at `service.py:1816` explaining why the body crosses as an
env name. The reviewer's R8 is directionally right (a shell in a kernel-side remote path) and their
location ("the supervisor conformance") is wrong: the H6 supervisor path
(`service.py:3078`–`3100`) **spawns nothing** — it hands a claim to an external supervisor. My
correction, and the finding that matters for the ruling: the launch site executes a **driver's
shell template** (`adapters/operant/driver.toml`:
`command = "{operant} run -c \"{ohome}/{posture}.toml\" --max-iterations 40 ... {briefing}"`), so
dropping `shell=True` there prices a template parser (placeholder substitution + quoting), not a
one-line change.

**V5. Their R16 evidence is real and in the pack.** The two-drives design (`D-ANALYSIS`) carries the
live-instance memory numbers at lines 139–141: **2,374 items, 1,795 (76 %) never recalled
(`uses=0`), 43 (1.8 %) retired or superseded**. A dream pass that writes more unread rows into a
store that is already 76 % unread is a defensible reason to keep the engine off. [PRIOR — the
design record's measurement; re-derivable from the live instance]

**V6. R1's adapter half is real.** Of nine adapter trees, **five have zero test references**
(`claude-code`, `hermes`, `jcode`, `systemd`, `zeroclaw`); four are exercised (`deepseek-harness`,
`notion`, `operant`, `telegram`). The conformance suite does not run for a second adapter — that
half of the plan's R1 stands.

**V7. Their R15 argument beats my framing.** I offered three options for the 93 overlay warnings,
including "amend the scrub's scope to exclude `docs/design/`". Their objection is correct and mine
was sloppy: excluding `docs/design/` from `--strict` would also blind `scrub.home` on the very
records that carry operator paths — the same class the round-2 audit found. Their Option 1 (move
the dated records to the overlay physically, as that record's row proposes) is the recommendation
that does not create a blind spot. Adopted.

## Bin 2 — their finding, contradicted by the artefact

**R1. "No test crosses the isolation seam."** False. `tests/test_isolation.py` runs the **real**
`serve_broker` and `serve_runner` in threads over **real sockets** (`isolation.listen` on both), and
its tests include `test_a_harness_runs_through_the_runner_and_hands_its_result_in_through_the_broker`
(line 91), `test_checks_and_scripts_run_through_the_runner` (164),
`test_a_departments_secret_reaches_the_body_through_the_runner` (173), and
`test_the_runner_and_broker_refuse_other_uids` (190). That is the kernel's real prepared run into
the runtime — the seam AGENTS.md's own rule asks for. **The plan's R1 premise is wrong for
isolation.py**: what remains is the adapter half (V6), not "two seams nothing exercises". The plan
should be corrected, and R1's cost estimate falls with it.

**R2. Their two explanations for the E1/E3 conflict** (pack omitted from `--strict`; different
configurations) — both wrong, per V2. The inconsistency itself was real, and catching it was the
most valuable thing in their baseline audit.

## Bin 3 — not in evidence (their call, correct)

- **R10–R12 (`holon onboard`'s genesis).** My pack named H27 but did not slice its record, so the
  three genesis decisions had no artefact behind them. "Not in evidence" is right; the fix is a
  delta round that slices `docs/design/2026-11-18-onboarding-surface-audit.md`.
- **R13 (bind an employee to jcode) and R14 (the browser charter).** Both are operator-side facts
  the pack correctly does not carry (a hire; instance law in `$HOLON_HOME/bylaws/units/browser.toml`).
  Deferring them is right.
- **Queue depth at the five chokepoints and loop redundancy** (E6) — unmeasured, as stated.

## Adopted — the verified recommendation sheet

Written to `RULINGS.md` in this round: one row per ruling, with the verified recommendation, the
reasoning that carries it, and the correction where the reviewer or my pack was wrong. The three
that matter most, per their closing section and my verification:

1. **R7 — explicit migrations, now.** Verified: any writable kernel migrates on DB open, and the
   2026-11-18 outage class (migration `0032` before its vocabulary) is live. Their additions —
   fail fast on a NEWER schema version, print a pre-migration snapshot — are correct and cheap.
   It is the only ruling that removes a one-way-door risk before R5 builds on it.
2. **R4 — scoped zero, not global zero.** Verified: 93 of 105 warnings are overlay content the repo
   is forbidden to rewrite. A global zero would require either rewriting history or permanently
   suppressing warnings — both of which break the gate. Their "redefine the contract, fix the 12,
   enforce in CI" is the only version that can actually go green and stay honest.
3. **R3 — conditional ratification of AD-007.** Verified: the gate is at one error and every repair
   path is closed; minting is the only ratification act. Their condition (text must not re-litigate
   AD-006, must carry a binding and a falsifier) is the right discipline for an immutable record —
   and they are right that manufacturing the "official text" is not something an agent may do.

## What the round actually was

A rulings round is a different instrument from an architecture round: it does not ask "is this
sound", it asks "what should the operator decide, and what would change the answer". Its highest
value was not the sixteen recommendations — it was the baseline audit that caught **two stale
numbers in my own evidence** and **one wrong premise in the plan**. Of the recommendations, five
were adopted with corrections (R4, R7, R8, R15, R16), five adopted as given (R2, R5, R6, R9, and
R1's deferral), and three were correctly unknowable (R10–R12, R13, R14). One plan premise was
refuted (the isolation seam is tested), which lowers R1's cost and re-sequences it.