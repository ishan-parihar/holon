# What this round asks

Three prior rounds found eleven defects across these two files. All are closed. This is the fourth
round on the same code and the questions are narrower than before.

## 1. Read `breaker.py` and `lifecycle.py` end to end and answer one question

**Does any reader in these two files ask about a different set than its writer records?**

That is the whole shape. Eleven instances have been closed. If a twelfth exists, name it with file
and function. If none does, say so plainly — a clean answer is worth as much as a finding.

Specifically worth your attention, because each was a fix in the last three rounds and each widened
one side of a pair:

- `subject_keys_for` (new in round 37) returns every `(key, stage)` a task can be gated under, and
  `record_run_outcome` acts on all of them. `gated_task_ids` matches on the same set. Do the three
  agree in every case, including a task whose work is NOT recurring?
- `sweep_orphans` (round 38) now covers `tasks` by status, `schedules` by row, `adopted_automations`
  by row. `template:` is never swept. Is there a fourth population it should cover, or one it now
  wrongly covers?
- `gated_subject_keys` (round 39) returns `[]` for a ref that resolves to nothing. Does any caller
  need to distinguish "no such automation" from "not gated"?

## 2. The strictness rule from round 39

The rule adopted: **naming a key is strict; asking about one is lenient.** `subject_key_for` raises
for a missing row; `gated_subject_keys` and `is_gated` degrade to empty/false.

Is that the right split? Name a caller where it is wrong — where a lenient answer hides a real
problem, or a strict one crashes a path that should continue.

## 3. Rank what is left

Order by who it hurts: stops healthy work > lets broken work run > audit. The prior round's ordering
was accepted; challenge it if the last three fixes changed the balance.

## Rules

- Cite file and function. A finding without a locator cannot be verified.
- Label each `confirmed` (traced in the source in front of you) or `plausible`.
- Name what would falsify it.
- Say plainly if the shape is gone. That is a real answer and I will record it as one.
