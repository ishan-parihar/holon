# Logbook migration: Streams

Run from a machine that can reach api.notion.com, with `NOTION_TOKEN` set to the LifeOS integration token
(export it in your shell; never write it into a file or commit it).

1. `python3 backfill_logbook.py --selftest`   offline check of the title classifier
2. `python3 backfill_logbook.py`              dry run: prints the plan, writes plan.json, changes nothing
3. `python3 backfill_logbook.py --apply --limit 20`   trial: write 20 pages, inspect them in Notion
4. `python3 backfill_logbook.py --apply`      full run (about 8,000 pages is roughly 45 minutes at 3 req/s; resumable)
5. `python3 backfill_logbook.py --apply --retype`   second pass, only once you accept Type following Stream.Type
6. `python3 verify_logbook.py`                read-only verification against the live workspace

The dry run also writes `narrative_candidates.csv`: long Mind/Interaction/Work entries that match no stream.
They are listed for your review and are never moved or rewritten. Review the `Involves` links in plan.json
before applying: first names are matched only when exactly one Person has that name, and `--self-names`
(default `ishan`) stops the owner's own name from becoming a link.

Not touched by the script: Sealed rows, Access values that already exist, Interaction rows
(399 are research notes, not interactions: a typing decision is yours), and any title the
classifier cannot place. Those stay `Captured`.

Phase D (removing Subtype, Week/Month/Quarter Label, Amount and Trajectory.Metric) is
deliberately not scripted: do it only after verify_logbook.py passes.
