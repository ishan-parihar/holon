# RULINGS — the verified recommendation sheet (2026-11-19)

One row per pending ruling. Each carries the **verified recommendation**, the reasoning that holds
after checking it against the artefacts, and the one thing that would change it. Everything here was
verified against the tree this session — where a recommendation rests on an unverified row, it says
so and prices the alternative.

The full review is `RESPONSE.md` (36,789 chars, Hydrogen at xhigh); the verification of every claim
is `VERIFICATION.md`.

## The order that matters

The reviewer's closing section and my verification agree on the top three — with one correction: the
plan's R1 premise is **partly false** (the isolation seam is tested), so R1's cost is lower than the
plan said and its adapter half is the real residue.

| # | ruling | verified recommendation | one-line reason |
|---|---|---|---|
| 1 | **R7** (explicit migrations) | **Yes, now** — and fail fast on a DB whose schema version is NEWER than the kernel's, plus a pre-migration snapshot | the 2026-11-18 outage class is live; any writable kernel migrates on DB open; it is the only ruling that removes a one-way-door risk before other work builds on it |
| 2 | **R4** (`--strict` meaning) | **Scoped zero-tolerance**: keep the strict gate on authored surfaces, classify the 93 overlay warnings separately (promotable to a hard failure if declared), commit the CI job that runs it | global zero needs either rewriting history (forbidden) or permanent suppression (breaks the gate); scoped zero is the only version that can go green and stay honest |
| 3 | **R3** (AD-007) | **Conditional yes** — the condition is not extra ceremony: the minted text must not re-litigate AD-006, must state the operative new ruling, and must carry a `binding` and a `falsifier` | ADs are immutable once minted; a ruling baked into the wrong record needs another irreversible record to correct. Note: manufacturing the "official text" is not an agent's act — see below |

## The sixteen, in brief

| id | ruling | verified recommendation | what would change it |
|---|---|---|---|
| **R1** | where the Agape→Eros edge lands | **Defer the routing; fix the naming now.** The design's F1–F3/F8 show zero coupling objects and no edges; my own ruling sheet could not name the misnamed mechanism either — that is the finding: read `vocab.py` (does it know `variation`?) and `service.py::triggers` first | `vocab.STAGES` has `repair` but **no** `VARIATION` member (verified); the edge cannot be routed to a stage that does not exist |
| **R2** | the arbiter's rule | **Do not rule yet** — `balance.py` gates nothing and the loop-redundancy row (15 loops in `service.py::triggers`) is unmeasured; an arbiter needs denominators | a read-only trigger-overlap sample that shows the drives actually contend |
| **R3** | AD-007 superseding AD-006 | **Conditional yes** (above) | an AD-007 draft that re-litigates AD-006 instead of superseding it |
| **R4** | the `--strict` contract | **Scoped zero-tolerance** (above) | the 12 non-overlay warnings growing instead of shrinking |
| **R5** | do `record.*` findings fail `--strict` on an overlay | **No** — drop `--strict` for the overlay's lint; raise overlay violations as explicit `[WARN]`s | a measured overlay gate that people actually read |
| **R6** | census + redundancy on the heartbeat | **No** (with CI/daily-report gates if they are ever scheduled), plus a delete budget per lint rule family | census cost moving off 1.33 s, or a class actually orphaning |
| **R7** | explicit migration step | **Yes, now** (above) | a shipped migration that cannot fail because its DB-open caller is dead — the safety property is the point |
| **R8** | drop `shell=True` | **Yes — at two sites, not one:** `drivers.py:362` (the harness launch) and `service.py:1384` (the driver build command). Sequence: arg-listify the **build** command first (a pure precursor), then the launch — which needs a driver-template parser, so it is a release-gated change, not a patch | the template parser breaking a driver's quoting; that is why the build site goes first |
| **R9** | `holon.toml` ownership | **Layered**: instance owns values; kernel owns key names, types, defaults, unknown-key policy; instance owns policy dials, kernel owns their shape; kernel never writes the instance file | a config key that genuinely cannot be typed without instance context |
| **R10–R12** | `holon onboard`'s genesis | **Not in evidence** — the pack named H27 but did not slice its record. Open a delta round with `docs/design/2026-11-18-onboarding-surface-audit.md` sliced in | that record existing and being sliceable |
| **R13** | bind an employee to jcode | **Defer, bounded** — close it explicitly ("not in this plan's scope; to be scheduled") rather than holding a register row indefinitely; H6's row says the seam's conformance is 1/5 | a scheduled follow-up row that names jcode |
| **R14** | the browser charter | **Not in evidence, and correctly deferred** — it is instance law in `$HOLON_HOME/bylaws/units/browser.toml`, not this repo's to rule | — |
| **R15** | the 93 overlay warnings | **Move the dated records to the overlay physically**, with a per-file inventory first (owner + path + why it is there). Do **not** exclude `docs/design/` from `--strict` — that blinds `scrub.home` on the very records that carry operator paths | the inventory showing a record cannot move (a path must stay stable) |
| **R16** | does the dream engine run | **No — keep it off, with a larger bar than the plan's**: require a demonstrable reader AND a measured lift in recall/use. The store is **2,374 items, 1,795 (76 %) never recalled, 43 (1.8 %) retired** (the two-drives design's live measurement, `D-ANALYSIS` lines 139–141) | a reader landing AND a measured lift — a dream that only writes unread rows is the unattended write the module exists to avoid |

## What the round corrected in the plan itself

1. **The plan's R1 premise is wrong for isolation.py.** `tests/test_isolation.py` runs the real
   broker and runner over real sockets, including a test named
   `test_a_harness_runs_through_the_runner_and_hands_its_result_in_through_the_broker`. What
   remains is the **adapter** half: five of nine adapter trees have zero test references
   (`claude-code`, `hermes`, `jcode`, `systemd`, `zeroclaw`). R1 should be re-scoped to that, and
   its cost estimate falls.
2. **Two stale numbers in my own evidence, both fixed in the round:** the law count (ten, not
   eleven) and the import-pack finding count (0 at HEAD, not 16 — the peer's W5.3 closure landed at
   15:11, after my measurement).
3. **One stale doc, fixed:** `docs/ARCHITECTURE.md` said the rubric was "twelve packs"; it is 24,
   and the row now points at `lint.PACKS` as the count so it cannot drift again.

## What is still unknowable from this repo

- **Queue depth at the five chokepoints**, per-unit outcome counts, and loop redundancy — the
  `[UNCONFIRMED]` rows. R2 and any future ranking stay guesswork until R4-class instrumentation
  lands.
- **Whether any of this is enough** — the plan's own R1/R4 pairing says it: the cross-seam tests and
  the denominators are what turn every later ruling from preference into evidence.