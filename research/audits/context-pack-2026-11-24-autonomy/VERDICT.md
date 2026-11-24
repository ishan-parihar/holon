# Review round 2 — disposition of every finding

Reviewer: gemini-4-hydrogen/xhigh, fresh context, pack `PACK-AS-SENT.md` (25,403 B,
re-sliced from HEAD at 17:12Z). The send reported `TIMEOUT ... progress 0` and archived
22,541 chars; the content is a real answer to all nine questions (it opens by reconciling
the LIVE and PRIOR snapshots), so the progress detector missed the completion marker.

## Verified against the tree

| # | reviewer's candidate | verdict | evidence |
|---|---|---|---|
| 1 | `Breaker.release` does not verify `by == "chair"` (called PLAUSIBLE) | **NOT A DEFECT** | the only caller is `cli.py:2819`, and the command is declared `@command("lifecycle release", "chair", ...)` — law 8 puts the actor class on the registry, and `by` is the audit note, not the gate |
| 2 | `release()` always sets `probing`, so a deleted work / retired schedule leaves a row no probe can clear (called PLAUSIBLE) | **NOT REALIZED** | live: 75 gated, **2** probing, 9 retrying — both probing rows carry `probe_at=17:56:41`, i.e. probed one minute earlier. The escape hatch is exercised, not stuck |
| 3 | 81.1% of failures arrive with `failure_class` absent, collapsing into the `("agent", 1)` fallback | **NOT A LIVE DEFECT -- the figure is stale** | re-measured live 2026-11-24: **19 of 912 (2.1%)** unknown, 97.9% classified (permission 370, command_error 196, result_landed 154, no_output 97 …). The 81.1% came from an **undated** comment at `breaker.py:102`; a fresh reviewer read it as current and reported it as an open defect. Comment now dated and re-measured. The cost half is round 193 |
| 4 | "336 refusals in 30 min were falsely blamed on 37 gates" | **FIXED** | round 179 removed exactly that comparison |
| 5 | token usage reported on 6 / 1,074 runs | **CONFIRMED, mechanism fixed** | round 193: `usage_from_lines` now honours an optional `cost` group; no driver declares one yet |

## Not adopted

Nothing. Every candidate either verifies as already-correct, already-fixed, or unrealized
on the live estate. Recorded so a later round does not re-open the two PLAUSIBLE edges
without new evidence.
