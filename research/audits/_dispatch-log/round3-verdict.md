# Review round 3 — disposition of every finding

Reviewer: gemini-4-hydrogen/xhigh, fresh context. Pack `PACK-AS-SENT.md` (26,509 B) re-sliced
from HEAD c8e02ca. Send reported `TIMEOUT ... progress 0` and archived 21,035 chars; the content
is a real answer to all nine questions, so the progress detector missed the marker again.

## Adopted

| finding | verdict | fix |
|---|---|---|
| `measured_writes` adopted-unit branch: comment says "the reason is stated", dict has no top-level `reason` | **CONFIRMED, fixed** | top-level `reason` added (b5378e8) |

Nuance recorded honestly: the reason WAS present, nested in `tokens.note`. A discoverability
defect, not missing data. The reviewer called it an omission.

## Not adopted

| finding | verdict | evidence |
|---|---|---|
| `"ran": True` on a regressed probe could mislead a caller into `probed=1` | **NOT A DEFECT** | `ran` means the probe executed; the adjacent `verdict` reads `"regressed since: the newest run did not succeed"`, and the comment above it states a regressed subject must not get `probed=1` (dossier.py:272-276) |
| gate population grew 57 → 77 | **CONFIRMED, already recorded** | Q8, the Chair's one-class ruling |
| `check_id` empty on all gates | **CONFIRMED, already recorded** | `[breaker] class_checks` unset — Chair config |
| refusal population not in the pack | **UNCONFIRMED by the reviewer's own note** | the live sample is in the repo; rounds 179/191 measured it |

## The recurring lesson

A reviewer's CONFIRMED means *the code says what they think it says*, not that the consequence
follows. Two candidates, one fix, one non-issue — and the difference was one read of the caller.
