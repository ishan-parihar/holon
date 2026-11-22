# VERIFICATION — round 3 (job-outreach), reviewer Gemini 4 Hydrogen

## Provenance

- Round dir: `research/audits/context-pack-2026-11-19-joboutreach` (uniquely named;
  `round1`, `round2`, `round2-aos` belong to other sessions and are not reused).
- Venue `aistudio`, `gemini-4-hydrogen/xhigh`, page 209, sent 06:41:09, captured 07:06:29.
- `send` verified the pack before posting: **sha256 72e686b2c532abed…, 10,592 B, matches a
  fresh rebuild from the spec.** The 2026-11-19 shared-tree defence fired as intended.
- **Subject check passed:** this system's terms appear 40× (career-pipeline 5, kb.py 9,
  bos_apply 7, application_log 6, applications.jsonl 6, mass_apply 4,
  daily_apply_digest 3); a different subject's terms appear 0× (arbiter, Agape,
  two drives, migration, census). The reply audits THIS pack.

## Their finding, verified against the pack

| # | finding | verdict | evidence |
|---|---|---|---|
| V1 | my prompt said "seven open defects"; the pack lists six | **VERIFIED — my error** | `E-ANALYSIS` "## Defects still open" has six bullets; the prompt says seven |
| V2 | E2's buckets sum to 1,100, not E1's 1,103 | **VERIFIED — my error** | omitted `partial-fill` 1, `posting-closed` 1, `submitted-unverified` 1 from the table |
| V3 | the outbound gate's "probed with a real refusal" is not evidence | **VERIFIED** | E-ANALYSIS gives no command, test name, date or ledger id; E5 lists 32 tests and **none covers `outreach_gate.py` or `grounding.py`** |
| V4 | `grounding.py check` and `lint_proposal.py` are claimed as enforcement with zero tests | **VERIFIED** | absent from E5's five test files |
| V5 | "each with one writer" contradicts the five other writers of `kb/items/*.md` | **VERIFIED — my contradiction** | A-STATE says one writer; E-ANALYSIS says five scripts write the same store |
| V6 | a lost update survives moving the lock into `write_item` | **PARTLY VERIFIED** | `write_item` locks only the WRITE, never the read-modify-write. Today's callers are covered (`liveness.py`/`resume_variant.py` call `kb.py`, which is decorated), but any future script that reads, modifies and calls `write_item` directly is unprotected. The primitive cannot protect a read. |
| V7 | 704 of 1,103 rows failed and the pack never asks why | **VERIFIED** | E2 gives the count; no section analyses the failure population |
| V8 | the two smoke paths with different users invalidate the green light | **VERIFIED** | already stated in E-ANALYSIS; the reviewer ranks it first, correctly |

## Their finding, not in evidence

- Why 2 rows are missing between E1 and E2 (answered above: three omitted buckets, so
  the gap is 3, and the reviewer's 2 came from the same omission).
- What `--approval <token> --reason` actually checks (signature, expiry, target
  binding) — not in the pack.
- Whether `email-fallback` items pass through `outreach_gate.py`.

## What this changes

1. **The outbound gate needs a test, not a probe.** V3/V4 are the same defect: the two
   controls the LAW leans on hardest have no guard. Add
   `tests/test_outbound_gate.py` proving a missing/invalid/expired approval refuses,
   and one for `grounding.py check`.
2. **`write_item`'s lock cannot protect a read.** Either move the read into the
   primitive (a `update_item(id, **fields)` that locks across read-modify-write) or
   document that callers must use `@transactional`. Today's callers are safe; the
   primitive is not.
3. **Fix my pack's arithmetic before the next round.** E2 must sum to E1.
4. **Answer the failure population.** 704 failed rows with no analysis is the largest
   unexamined number in the system.

## Not adopted

Its OWASP LLM06 and "Are You Still the Agent I Authorized?" citations are reasonable
framing for V3 but are not measurements of this system.
