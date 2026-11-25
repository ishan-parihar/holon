# Review round 4 — disposition (whole-architecture audit)

Reviewer: gemini-4-hydrogen/xhigh, fresh context, pack 31,528 B from HEAD e31733f.
Send: first attempt wedged 60 min past its 2100s timeout with no reply (SEND-wedged.log);
re-sent with --timeout 1500, which reported `TIMEOUT ... progress 0` and archived 26,758 chars.
The content is a real answer to all four questions, so the progress detector missed again.

## CORRECTION TO AN EARLIER CLAIM OF MINE

I told the Chair "779 of 864 ready stages have no recurring parent, so no clock will ever fire
for them" and built a question on it. **REFUTED, and I verified the refutation myself**:
`Work.claim` (work.py:520-575) filters `status='ready'`, `stage IN (...)`, an EXISTS on the
parent work being open, and the employee's department/stage pool. There is **no** filter on
`requested_by LIKE 'recurring:%'`. Any employee wake can claim any ready stage in their pool.
The 779 is a true count of a false premise.

What survives: claim takes ONE task per call (`ORDER BY ... LIMIT 1`); employee wakes inside
`_tick_locked` are gated by `if foreground:`; and 27 schedules point at non-active employees,
whose wakes are refused. The bottleneck is real but differently shaped.

## Adopted

| finding | verdict | action |
|---|---|---|
| Q3 verifiability: a repo-owned check manifest, AD/RG bindings resolved to runnable targets, reverse check that every invariant script is bound | CONFIRMED, design accepted | the owner's own requirement; implementation next |
| `script_spawn_cap` fails open to 0 on a parse error and continues past due scripts | CONFIRMED | fix |
| probation split-brain: refused stage claims in `_tick_locked`, yet eligible in `resolve_approver`/`max_employee_grade` | CONFIRMED | fix |
| `_gated_modes` probes only `_stage` or `"execute"` twice, missing `verify` gates on `:-` keys | CONFIRMED | fix; this is the 41% mislabel's mechanism |

## Not adopted

| finding | verdict | why |
|---|---|---|
| delete `Claimant.is_head`/`is_ceo` | CONFIRMED dead | already queued as U6; low rank |
| merge the 15 outputs joins / two `max_employee_grade` / four refusal helpers | CONFIRMED/PLAUSIBLE | real but large; the refusal merge is the one that pays |
| delete `.audit-tmp/` + unused `tools/` | PLAUSIBLE (no tree in pack) | the Chair already approved deleting the 81; `.audit-tmp/` goes with it |

## The lesson

Two rounds running, the finding that mattered most was the one that **refuted me**. A pack that
only confirms is a pack whose questions were built on the same premise as its evidence.
