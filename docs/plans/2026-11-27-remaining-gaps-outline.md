# The remaining implementation gaps — an outline-plan

**Audited** 2026-11-27T06:45 IST, whole repo plus the live estate. **Assumed load:** one operator, one
machine, a systemd user bus, and a Notion workspace the operator owns. Findings are ordered by what
breaks if nothing changes; each names a concrete case. Nothing here is a duplicate of a row in
`TODO.md` or of the peer's `2026-11-26-remaining-gaps-ponytail-audit.md`.

**A gate is red right now**, so this plan is not optional reading: `holon lint --strict` reports
**2 errors**, and a red `--strict` is the standing state `AGENTS.md` says the sync script must be
green to run.

---

## Must fix

### 1. The gate is red: a ledger row names a test nobody wrote

**What this is:** `holon lint --strict` fails with two `ref.guard` errors:
`docs/REGRESSION.md` names guard `test_a_wake_covers_every_stage_with_waiting_work`, which does not
exist.

**Problem:** The row came in with the peer's `d0a3e38` ("the collapse I was asked for was wrong").
`ref.guard` exists so a guard cannot be deleted silently — a row naming a missing test is the
check's own success case, so the error is correct and the row is wrong. Until it is fixed,
`--strict` is red, and the ledger's whole claim ("a guard cannot be deleted silently") is now a
claim the tree refutes twice a day.

**Fix:** Either write the guard (a test that a wake covers every stage with waiting work — the
commit describes the rule) or correct the row to name the test that actually carries it. The commit
message names the rule precisely enough to write it.

**If we skip it:** Every agent reads 2 errors and learns to ignore them, which is how 6 `ref.guard`
errors became the standing state for months.

---

### 2. The mirror deletes on restart, and its ledger has already lost the pages

**What this is:** `serve()` seeds `last_rec = 0.0` (`adapters/notion/holon_notion.py:992`), so
`now - 0.0 >= reconcile_every` is true on the **first** loop iteration and `reconcile()` runs
immediately at startup.

**Problem:** Measured live: `sync.db` tracks **806 pages against 2,094** in Notion — 1,288 Work
pages whose `Holon ID` no ledger row holds, every one of them bot-authored. The pre-existing
`reconcile()` trashed any page "ours and untracked"; my `20c9a43` narrowed that to genuine twins
(1,288 → **144**), so the mass-deletion is fixed. But the immediate-fire remains, and the cause of
the ledger losing 1,288 holon ids is **still unknown** — so the next loss rebuilds the condition.

**Fix:** Seed `last_rec` to *now*, so a reconcile is never the first thing a fresh service does and
an operator can see the push/reconcile order in the log. Then find the cause: is `sync.db` inside
`holon backup`'s trees, and did a migration or a rebuild drop rows? Read `backup.py`'s TREES
(`adapters` is in it) and the databases-ride-their-own-copy line against the actual file.

**A second consequence, measured the same day, and it is the more dangerous one.** `push()` decides
"new or update" by joining on `(entity, holon_id)`; a row the ledger does not have is a **create**.
Measured 2026-11-27T07:30 IST: **1,676 live work pages, 1,144 of whose `Holon ID` is a live kernel
task id and is absent from the ledger**. So the next push does not merely re-push those rows — it
creates a *second* page for each, taking the Work database from 1,676 to **2,820** pages, with no
way to tell the pairs apart except by title. **The mirror must not be started until the ledger is
repaired or deliberately rebuilt.** This is now the blocking fact for the whole mirror row, and it
is not a deletion risk but a duplication one: the ledger's loss is invisible in the data and
corrupts every pass it touches.

**If we skip it:** The next ledger loss restarts the same arithmetic, and the mirror that has never
reconciled for 21 days is the one operator-visible surface for the Chair.

---

### 3. Four duplicate database pairs in the Life-OS, none owned, one already drifted

**What this is:** `/v1/search` finds two data sources named `Axes`, two `Stage Lines`, two
`Stage Cells`, two `Stage Ladder`. No Status property distinguishes them, and the relations point at
the **A** copy of each.

**Problem:** Measured row counts — `Axes` 5/0, `Stage Lines` 48/48, `Stage Cells` **100/37**,
`Stage Ladder` 17/17. `Stage Cells`'s two copies have already drifted by **63 rows**, which is the
genome's law 1 ("two documents answering one question will drift") at the database level. The
relations silently bind the live KB to whichever copy someone picked.

**Fix:** Not code — the operator decides which copy of each pair is authoritative and archives the
other with a tombstone, exactly as `docs/archive/` does for documents. Until then, the schema tool
records the *A* copy and `RELATIONS.md` names the ambiguity.

**Measured 2026-11-27T07:55 IST, and it settles three of the four pairs without a decision:**

| pair | A rows | B rows | B ⊂ A? | verdict |
|---|---|---|---|---|
| `Axes` | 5 | **0** | trivially | **B is empty. Archive B.** |
| `Stage Lines` | 48 | 48 | **exactly equal** | **B is a full duplicate. Archive B.** |
| `Stage Ladder` | 17 | 17 | **exactly equal** | **B is a full duplicate. Archive B.** |
| `Stage Cells` | **816** | 37 | **B ⊂ A (37 of 816)** | **uncertain — needs the operator** |

B has a property A lacks in no case (`Axes` B lacks `Strategic Rows`), and in every case B's rows are
a subset of A's. So A is a superset everywhere: **archiving B loses nothing, in all four pairs**, and
three of the four need no decision at all — an empty database and two full duplicates are not
contested authority, they are residue.

`Stage Cells` is the exception worth an operator's eye: A holds 816 rows, B holds 37, and B's 37 are
all in A. That is either A's 816 including 779 B never had (A is the real one), or A accumulated
cruft around the 37 that matter. 816 against a canon of **four drive cells** is finding 5, and it is
the same decision: count the 779 by cell before deciding.

**If we skip it:** A KB is being built on four databases whose authoritative copy is whoever wrote
the relation last.

---

### 4. The workspace holds a superseded canon, and the genome holds the ratified one

**What this is:** The live `Axes` store's five rows are `Systemic, Resourcefulness, Social,
Spiritual, Psychological` — the taxonomy AD-006 replaced. The genome ratified four
(`axis-physical`, `axis-immaterial-subjective`, `axis-material-systemic`, `axis-social`).

**Problem:** One writer per database is violated in the direction that matters: the *store* asserts
the retired model, so `Trajectory.Axis` points rows at the superseded five. This is the E514 class
of defect — a gate that passes while the data underneath it says otherwise.

**Fix:** Decide which canon the store carries. Either the four AD-006 axes are written into it (and
the old five archived with a dated note), or the genome's four are re-derived from the store and the
AD is amended. **Do not** silently keep both.

**If we skip it:** Every architecture statement about "the axes" is true of one file and false of
the other, and nothing names which.

---

## Should fix

### 5. `816 Stage Cells` against a canon of four drive cells — ANSWERED, and my framing was wrong

**What this is:** The `Stage Cells` data source holds **816 rows**. The genome's canon declares
**four** drive cells.

**Problem — and the correction first:** I framed this as a conflict between a store and a genome.
Measured 2026-11-27T08:00 IST, the store is not describing drive cells at all. Its `Key` column
names them `cell-<line>-<rung>`, and its `Stage #` column counts **1..17 with every rung present and
48 rows at each**: **816 = 48 stage lines × 17 rungs**, each key unique.

So the store holds one row per (line, rung) cell of the ladder the canon already describes — 48 lines
against the genome's **15**, 17 rungs against its **17**, and 10 altitudes (Spiral:
infrared…turquoise) against the genome's **4 drive cells**. **Three vocabularies are stacked in one
property set**, and "4 drive cells" was my own conflation of a different axis of the same canon.

**Fix:** not "extend or archive" — decide which of the three vocabularies the store carries, and name
it. It is a `Stage Cells` table keyed by line and rung, and its `Altitude` column carries a Spiral
reading the genome has no field for. The genome's 15 lines and 4 drive cells are a different cut of
the same material, not a contradiction of it.

**What is now settled:** the store is complete and self-consistent (48 × 17, unique keys, no gaps),
so it is not cruft and it is not a stale excerpt. The B copy's 37 rows are the stale excerpt — they
are 37 specific `(line, rung)` cells.

**If we skip it:** The largest store in the canon is read with the wrong question, and the 15-vs-48
and 4-vs-10 differences are the actual gaps — in the genome's own vocabulary, not in Notion.

---

### 6. An instance config with one table declared twice, and no lint that would catch it

**What this is:** `holon.toml` carried `[scope.dept.platform-ops]` **twice**, and `tomllib`
refused to parse it: `Cannot declare ('scope', 'dept', 'platform-ops') twice`. A peer fixed it while
I was reading the error.

**Problem:** The file is 1,215 lines of hand-edited instance state with **no lint that parses it**
until something imports it — so a duplicate table is invisible until the mirror, the broker or the
kernel itself next starts. That is a whole-instance outage from one duplicated header.

**Fix:** Have `holon doctor` (or `lint`) parse `holon.toml` and report a TOMLDecodeError as its own
check, rather than letting it surface as a service failing to start. The peer's fix closed the
instance; the *cause* — a 1,215-line file nothing validates — is open.

**If we skip it:** The next duplicate header takes the broker, the heartbeat and the mirror down
together, and the operator learns from a service that will not start.

---

### 7. `window_days` does not survive, because the instance is read-only to an agent

**What this is:** I set `window_days = 90` in the instance's `notion.json`; a later read shows it
`None`. The instance is on a read-only mount for this session.

**Problem:** My committed window fix is inert until that key exists, so a mirror started now pushes
all 8,510 work rows at the paced rate — hours for the first pass, and a Notion holding an archive
rather than a dashboard.

**Fix:** The operator writes it (the README documents the key). The gap worth closing is that the
*mirror never told anyone* the window was unset: `serve()` should log `window_days` and the row
count it is about to push at startup, so an unconfigured window is visible before the hours are
spent.

**If we skip it:** The first push is a multi-hour surprise, and the operator watches a log that says
nothing about why.

**MEASURED 2026-11-27T08:55 IST, live, with the fix on: the first push takes over ten minutes, and
the liveness stamp does not move while it runs.** `serve()`'s `.clock/last_tick` is written at the
*end* of the try block -- AFTER the push -- so a `push()` that takes an hour leaves the stamp frozen
for an hour. `holon doctor` and the heartbeat would report the mirror as dead while it is doing the
heaviest work it will ever do. Measured on the live instance: 2 seconds of CPU in 317, one
established Notion connection, 7 rows hashed, three log lines, and `last_tick` unchanged over five
seconds.

**The mirror that is working reads exactly like the mirror that died.** This is round 18 of the
ledger inverted -- `_notion_mirror` had two branches and a dead one read as an erroring one -- and
it is the same class: a liveness signal that cannot distinguish the two states. **Fix:** stamp
`last_tick` from the push's own progress (every N rows, or on every API call), not once per loop
iteration.

---

### 8. The KB declares thirteen stores; nothing remembers why

**What this is:** `docs/lifeos/SCHEMA.md` and `RELATIONS.md` now cover 13 stores, derived live. The
choice of which stores to read lives in `.instance/lifeos.json` — an operator-owned config.

**Problem:** Nothing in the repository records *why* those 13 and not the 100+ the workspace holds,
or what a reader must do when a fourteenth appears. The last time a list like that went stale it
took nine days and four drifted stores to find it.

**Fix:** One paragraph in `docs/lifeos/DEPARTMENT.md` — the department owns the store list, it
re-derives at the weekly cadence, and a new store is the department's to add. `dump_schema.py`
already refuses a configured-but-unread store, so the failure mode is already guarded; the owner
is not named.

**If we skip it:** Thirteen is a number in a file rather than a decision anyone can re-derive.

---

## Nice to have

### 9. `docs/lifeos/DEPARTMENT.md` names seats; the department has none

**What this is:** The `lifeos` department exists with profile `light` and three empty slots
(`lead`, `maker`, `checker`).

**Problem:** A mandate with nobody to hold it is the state that let the schema drift for nine days.
The precedent — `freelance-agency` stayed **paused rather than be staffed past a pause** — says
deliberate emptiness is allowed, but only when the record says so.

**Fix:** One `holon dept set-head` once the operator names a lead. Nothing else.

**If we skip it:** The mandate stays a proposal, which is what it was on 2026-11-26.

---

## Verdict

**Healthy in shape, unhealthy in two specific places.** Fix 1 first (the red gate, ~30 minutes) and
2 next (the immediate reconcile plus the ledger-loss cause), because both are the *mechanism* that
is supposed to notice the rest. Then let the operator decide 3–6: they are all decisions about
which copy of a thing is real, and an agent guessing wrong writes over the operator's own data.

**Lean:** −2 duplicate `Axes`/`Stage Lines`/`Stage Cells`/`Stage Ladder` databases, and one
holon.toml header, are deletions available as soon as the operator names the authoritative copy.

**Not checked:** the peer-owned files (`adapters/telegram/*`, `holon/cli.py`, `holon/execution/*`,
`holon/mcp.py`) and the 100+ non-canon data sources beyond the 13; **the cause of the ledger's
1,288 lost holon ids** (finding 2 asks the question; I measured the loss, not its cause).

**How to run this plan:** `genome plan` from this file with the four Must-fix/Should-fix rows whose
owner is the repo (1, 2, 6, 7, 8); rows 3, 4, 5 and 9 are the operator's decisions and belong in
`docs/STATUS.md` §5, not in a work queue.