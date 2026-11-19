# Round 2 — verification of the reviewer's findings, and what each one becomes

Reviewer: Gemini 4 Hydrogen (`gemini-4-hydrogen`, effort `xhigh`), AI Studio, pack sent inline
2026-11-19 06:02 IST, reply captured 06:17 after the adapter's 900 s settle timeout. The reply audits
THIS pack (0 hits on the peer's vocabulary, 41 on this subject's), so it is admissible.

Verification followed the protocol: does the cited artefact exist, is the population right, is the
basis right, was the arithmetic recomputed. Three verdicts are kept apart — *theirs, verified*,
*mine, prompted by theirs*, *not in evidence*.

## Their finding, verified

| # | finding | verified how |
|---|---|---|
| V1 | `measure.py`'s six "reversibility probes" were lexical, not behavioural | `measure.py:99-106` used `str.index`, `in`, and `count(...)==1`. Dead code passes all six. **Fixed this round**: the probes now run the guarding tests (14 tests, all pass) and the script's own JSON is the verdict. |
| V2 | the migration count's basis was unstated (34 vs newest 0035) | the count was simply wrong: it globbed `*.sql` and missed `0004_work_graph.py`. 34 sql + 1 py = 35, numbered 0001–0035 with no gap. **Fixed**: `measure.py` counts both. |
| V3 | the prompt said "eight lenses"; the pack defines seven | `REVIEWER-PROMPT.md:46` said eight; `G-LENSES.md` defines L1–L7. **Fixed**: the prompt no longer restates a count. |
| V4 | the Agape→Eros edge routes into Agape, not Eros | the design's own verb table (`2026-11-18-the-two-drives-in-tandem.md:62`) puts `repair` under **Agape**; `service.py:_recurring_findings` opens `task_class="repair"` and `_add_stage(w, "repair")`. So the mechanism named as the edge stays inside Agape. **Verified. Filed as a decision — see D1.** |
| V5 | the arbiter does not exist in code | `balance.py` provides four readings and gates nothing; the record says so itself (`E-EVIDENCE`: "The arbiter is not built"). **Verified. Filed as D2.** |
| V6 | `lint --strict` exits 0 on an overlay while `record.*` findings are exempt | `lint.py`'s `OVERLAY_RECORD_PREFIX = "record."`; measured 0 errors / 215 warnings, exit 0. **Verified; the carve-out is deliberate, its blast radius is the question. Filed as D3.** |
| V7 | `census` and `redundancy` are not scheduled on the heartbeat | `triggers()` registers 15 loops, neither among them; `tests.test_census.TheCensusStaysOffTheHeartbeat` pins census OFF deliberately (1.33 s walk). **Verified; the trade is deliberate but the reviewer's point — that nothing periodic notices redundancy — stands. Filed as D4.** |

## Their finding, verified, and already known

- Branch E ships disarmed (`evolution_intake_every_min = 0`) and has never run against live state.
  Open by decision since the programme landed; the review makes the cost concrete: a two-drive surface
  that is inert on one side.
- Two production outages on 2026-11-18 from a writable kernel opening the live instance
  (auto-migrate on open). Root-caused and guarded by `tests/test_no_write_probe.py`; the reviewer's
  further point — that migration should require an explicit step rather than riding on open — is a
  design change, not a guard. **Filed as D5.**
- The 1,866-test suite timing out twice under load average 35 while concurrent `genome lint` processes
  each burned 84% CPU. Recomputed: 1,825 s quiet vs 3,600 s twice = 1.97×. **Verified; environmental,
  and the honest state is "not completed in that round".**

## Their finding from outside the pack (admissible: URL + read date given)

Four mechanisms standard in comparable systems and absent here. Recorded as **inputs to D2**, not as
findings about the code:

1. error-budget release freeze — halt evolution when integrity debt is critical (SRE workbook).
2. cooldown / hysteresis on the arbiter — no dwell interval on a 2-minute heartbeat.
3. score invalidation when a contract, schema or provider changes — retention assays exist, automatic
   invalidation does not.
4. sandboxed candidate validation before a live graft — `isolation.off`, and the outages above.

## Not in evidence

- Whether the runtime behaviours hold in production: the pack carried no kernel `.py` file except
  `measure.py`, so the reviewer could not read `balance.py`, `manifest.py`, `variation.py` or
  `service.py`. That is a gap in the PACK, not in the system — a future round slices those files in.
- Whether `Memory.restore`, `gc`, or repair have executed reversals on live state. Only the graft crash
  window was proven, by fault injection and mutation.

## Arithmetic recomputed

- 581 + 272 + 880 + 217 = 1,950 lines; 1,950 / 39,687 = 4.91%. Correct.
- 61 + 91 + 11 = 163 files; 39,687 + 35,726 + 4,218 = 79,631 lines. Correct.
- 15 triggers, 22 lint packs, 35 migrations (was published as 34 — see V2), 10 findings with 9 closed.

## What this round changes

- `measure.py` and `REVIEWER-PROMPT.md` corrected as above; the pack rebuilt (56,496 B) so the record
  matches what a re-run would send.
- Four decisions filed for the operator (D1–D4), one of which (D1) is a defect in a mechanism this
  programme claimed to have built.
