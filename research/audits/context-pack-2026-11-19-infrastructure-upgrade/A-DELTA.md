# A-DELTA — what is new since the round of 2026-11-19T15:24

This round exists because the previous one left two of its own inputs falsified. Every line below is
a measurement with its owner, not a conclusion.

## D1. The previous reply's structural findings, and what verification did to them

The round `context-pack-2026-11-19-agentic-experience` replied at 15:37 (33,292 bytes, Hydrogen at
xhigh). Its subject check passed: the token `Holon` appears 45× in that pack and 61× in the reply,
`kernel` 19×/21×, `32 units` 6×/13×. Its six sections were bottlenecks, redundancies, fragmentation,
integration gaps, the upgrade question, and what is structurally invisible.

Each finding was then re-derived against the tree. The verdicts:

| the reply's claim | re-derived | verdict |
|---|---|---|
| the pack's "13 module names vs 11 files" in `holon/execution/` is a fragmentation signal | `ls holon/execution/*.py \| grep -v __init__ \| wc -l` on a pristine `git archive HEAD` = **21** | the discrepancy is real; **both numbers in the pack were wrong** |
| B-ASK says "five-laws core", AGENTS.md says eleven | `grep -cE '^[0-9]+\. \*\*' AGENTS.md` = **10** | the inconsistency is real; **both numbers were wrong** |
| Law 7 binds one-directionally (org term → mechanism, never the reverse) | `bind.config` and `ref.guard` are both one-way | **verified** |
| five single points of serialisation: one Chair key, one agent UID, one broker, one heartbeat, single-writer SQLite with a sequential hash chain | each named in `A-STATE`/`E-ANALYSIS` of the prior pack as deliberate | **verified as design** |
| queue depth for Chair approvals and incidents is unmeasured | zero figures in that pack's EVIDENCE | **verified** |
| no merge/split/delete mechanism for units (L7 has no baseline) | `bylaws sync` counts declared units only | **verified** |
| **no test crosses a seam with the far side's real artifact (L4)** | `tests/test_push_and_schedules.py` dispatches through a driver end-to-end and never enters the isolation runner or broker; no test greps for one | **verified, and load-bearing for this round** |

The reply's own answer to "the single change" was to make L4 real. This round does not assume that is
right; it asks.

## D2. Two figures in the prior pack were falsified by re-derivation

- `E3` claimed `11 modules in holon/execution/`, class `[LIVE]`, population "the directory", basis
  "`ls holon/execution/*.py` minus `__init__`". Re-run on a pristine archive at `b6fa3f2`: **21**.
- The law count was given as both "five" (B-ASK) and "eleven" (A-STATE, E5). Counted: **10**.

Both were carried by a pack whose reading contract asks the reviewer to keep each figure's evidence
class. A `[LIVE]` figure that is wrong on re-derivation is worse than an absent one, because it is
the class the reviewer is told to trust most.

## D3. W5 closed, with commits

| row | commit | guard |
|---|---|---|
| W5.1 tick's exclusive lock | `4a94357`, `e08dda1` | `tests/test_tick_lock.py` (6) |
| W5.2 AD contract pack | `47b79f0` | `tests/test_ad_frontmatter.py` (9) |
| W5.3 import-direction gate | `3b5f6ef`, `7109123` | `tests/test_import_direction.py` (22) |
| W5.4 genome layer row | in `d996468` | verified at `docs/ARCHITECTURE.md:103` |
| W5.5 scrub exemption | in `d996468` | convention at `holon/integrity/lint.py` ~1706 |

One error stands at HEAD: `ad.bound` on `docs/decisions/AD-006`. `genome rec amend` is refused
(`records.mode is immutable`), `rec supersede --by AD-007` is refused (no such record), and
`genome ad` mints with `Status: Active` — so clearing it is a ratification, not an edit.

## D4. The register was reconciled against the tree

Eight of the register's twelve "open" rows were already closed, and two were mis-scoped:

- closed with a named mechanism: H23, H24, H25, H26, H28, H29
- closed by a **different** mechanism than the row asked for: H30 — `NoDeadVocabulary` still scans
  only `holon/` and `tests/` and passes, because `DIGEST_DECISION` now has in-kernel readers; the
  non-kernel surface is `pack_surface`'s job
- kernel half done, rest belongs to the DSH Command Center: H19
- **H11 re-scoped**: the kernel half is guarded; "no employee is bound to jcode" is a runtime
  observation, and law 10 forbids attributing it to the distribution
- **H22 re-scoped**: the charter is `$HOLON_HOME/bylaws/units/browser.toml` — instance law

## D5. The two drives have never been audited

The prior pack and reply contain **zero** occurrences of `Agape` and zero of `Eros`. Measured state:

- `evolution_intake_every_min` defaults to `0` (`holon/execution/service.py:333`), so the intake is
  disarmed; `service.py:5149` returns `[]` when it is 0
- `holon/integrity/balance.py` exposes `reading()` and `brief()` and **gates nothing**; its only
  caller is `holon/cli.py:725-726`, which prints
- `holon/execution/variation.py` holds 35 functions — the Differentia, the Assay and the gates
- `holon/execution/{automations,failure,manifest,portability,ventures,config,policy}.py` were added
  to the map since the prior round

So the self-healing drive has a running mechanism and the self-evolving drive has an unarmed one,
and nothing has ever weighed the two against each other from outside the system.

## D6. What is excluded from this pack

Operator-private state, credentials, and untracked scratch are not packed. The nine untracked records
under `docs/design/` (operator-owned, dated 2026-11-16 and 2026-11-18) are excluded by name: they are
the operator's own overlay content, and their 105 `record.status` / 69 `scrub.home` warnings are a
property of that overlay rather than of this distribution.