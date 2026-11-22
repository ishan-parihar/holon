# A-STATE — what is being reviewed, and what was asked for

## The question

Round 1 of this re-architecture (Hydrogen, 2026-11-21, 34,660 B pack / 25,378 B reply) recommended a
design. Five implementations have since landed. **This round asks whether the implementation honours
the recommendation** — not whether the design was right. Where the two disagree, that is the finding.

## The Chair's settled rulings the implementation must satisfy

- **R2** — every automation must execute for `[testing, production]`; unattended execution is
  `testing` until the operator reviews quality, then a status flip for full autonomy.
- **R3** — "no run ceiling and no active budget enforcement. The infrastructure for it can remain,
  but everything must be limitless, and autonomous."
- **R4** — four states; testing runs on the **real** cadence against **real** work; only the Chair
  flips `testing → production`.
- **R5** — a dossier per automation; the load-bearing pair is **what it actually wrote, measured**
  and **a twice-run regression probe**.
- **R6** — backoff retained, but its condition must distinguish an agent failure, an operational
  failure, an efficacy failure, and a rubric/validation failure.
- **R7** — the lifecycle covers operations, wake schedules and adopted units; **testing is the
  migration default**.

## The five implementations under review

| # | artefact | lines |
|---|---|---|
| 1 | `holon/execution/breaker.py` | 263 |
| 2 | `holon/execution/lifecycle.py` | 156 |
| 3 | `holon/execution/dossier.py` | 212 |
| 4 | migrations `0037_automation_gates.sql`, `0038_automation_lifecycle.sql` | — |
| 5 | `holon/execution/service.py` wiring, `holon/execution/work.py` hook, `holon/cli.py` surface | — |

Plus 1,109 lines of guards across `tests/test_breaker.py` (571), `tests/test_lifecycle.py` (172),
`tests/test_dossier.py` (194), `tests/test_unlimited.py` (172).

## What this round is not

It is not a re-litigation of the design, and it is not a request for encouragement. If the
implementation is faithful, say so and say what it still gets wrong. If it diverges from the
recommendation, name the divergence and its consequence.