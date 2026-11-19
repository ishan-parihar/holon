# The scheduled-loop census (R4)

`measure_loops.py`, run at `3d2a599`. It exists because "15 scheduled loops" was repeated in five
rounds and never counted. The count is **five**, and the difference matters: the other ten keys the
first pass counted are thresholds and durations.

| loop | cadence | default | armed | read by |
|---|---|---|---|---|
| `doctor_every_min` | every 30 min | 30 | yes | `service.py` |
| `lint_every_min` | every 30 min | 30 | yes | `service.py` |
| `backup_every_h` | every 24 h | 24 | yes | `service.py`, `doctor.py` |
| `dept_retro_days` | every 7 days | 7 | yes | `service.py` |
| `review_every_days` | every 7 days | 7 | yes | `service.py`, `variation.py` |
| `evolution_intake_every_min` | — | **0** | **no** | `service.py` |
| `evolution_retry_days` | — | **0** | **no** | `service.py` |

## The overlap, which is what the number was standing in for

Two pairs share a cadence:

- **30 minutes:** `doctor_every_min` and `lint_every_min`. Two full passes on the same clock, one of
  which (the lint) re-reads the tree the other is checking live state for.
- **7 days:** `dept_retro_days` and `review_every_days`. Two seven-day passes, in different sections
  (`cadence` and `objectives`), read by different modules.

Neither pair is a defect on its own — but the census is the first artefact that shows the two
"coincidences" are structural rather than accidental, and that is what a merge decision needs.

## What the first pass got wrong, and why it is kept

The first version classified **any** non-zero numeric key with a reader as a loop and reported **13**.
That counted `incident_repeat_threshold` (3), `promotion_successes` (3), `build_regression_samples`
(10) and `min_samples` (5) as schedules. It is the same category error the review rounds kept
catching: a count over the wrong population reads as a finding and is worse than no count.

The distinction that is **not** in the data — `_days` meaning "how often" versus "how long" — is
declared in a `DURATIONS` set at the top of the script rather than guessed, so a reader can argue
with it.

## What this does not measure

**Queue depth at the five chokepoints.** It needs a running instance, and the A-side instance home's
`work.db` is 8 KB with **zero tables** (`sqlite_master` empty) — there is no A-side runtime to read.
A queue depth borrowed from the venture runtime would violate `AGENTS.md` law 10, so the chokepoints
are reported as structural (one each) and the depth stays `[UNCONFIRMED]`.

That is the answer to the question the arbiter (D2) waits on: **the denominator cannot be produced
from this repository**, and any arbiter ruling made now is a preference. R4's remaining work is to
say that plainly wherever the arbiter is discussed, not to keep promising a measurement that has
nowhere to come from.
