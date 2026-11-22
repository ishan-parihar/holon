# A-STATE — the job-outreach pipeline of the Holon runtime

One department, `career-pipeline`. Its objective is to land its operator a job above
$100k. Six components joined by files. ONE INTENDED writer per store, but five scripts
write `kb/items/*.md` (`kb.py` plus four guarded callers); they are safe only because
round 7 put the lock in the write primitive, not because they are few.

1. **Collection/scoring** — `departments/career-pipeline/kb/kb.py` writes
   `kb/items/*.md`, one markdown file per posting. 574 items.
   `save_item` is a read-modify-write of a whole file.
2. **Queue** — `capabilities/outreach-ops/mass_apply.py::build_queue(items=…)`, a pure
   function of the items it is given.
3. **Decide** — `outreach_gate.py --assert-closed`, `grounding.py check`,
   `lint_proposal.py`.
4. **Execute** — `scripts/bos_apply.py` → `~/.local/bin/bos` (a 7-subcommand shim) →
   `bos-remote.py` → BrowserOS neo MCP → a real browser. A sticky page pin at
   `~/.local/share/bos/page.pin` keeps one application on one tab.
5. **Record** — `capabilities/outreach-ops/application_log.py`, the single writer of
   `departments/career-pipeline/data/applications.jsonl` (schema 1, append-only).
6. **Notify** — `scripts/daily_apply_digest.py`, 11:00 daily, at-most-once.

Timers: `holon-liveness` 06:32, `resume-variant` Mon 06:20, `resume-figures` Mon 06:40,
`holon-feed-bridge` 06:45, `inbox-scanner` 09:00/18:00 (failing), `daily-apply-digest`
11:00, `holon-tick` every 2 min.

**Round-7 changes, just landed:** `write_item` is now atomic (temp + `os.replace`);
`kb_base.file_lock()` serialises KB read-modify-writes on its own lock file; all seven
mutating `kb.py` commands carry a `@transactional` decorator; `application_log report`
prints a status tally that reconciles; the digest refuses to present reply counts when
the inbox scanner has not succeeded within 36h.
