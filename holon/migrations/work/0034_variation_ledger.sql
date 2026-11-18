-- 0034: the Differentia and the Assay -- Branch E's variation ledger
-- (docs/design/2026-11-18-the-two-drives-in-tandem.md §4.4, remediation item #5).
--
-- The record names two objects and three gates:
--
--   "The Differentia records what was tried, on which dimension, at what cost; the Assay records
--    fitness before and after, with `min_samples` -- the same rule metrics already use. Nothing is
--    retained without an assay; nothing is promoted past a skill without N independent successes;
--    every graft is reversible."
--
-- Before this migration none of it existed. `holon/integrity/balance.py` says so in its own
-- reasons: `experiments_opened` reports "no variation ledger exists: nothing records an experiment
-- AS an experiment, so 'opened' has no table to count", and `shortfalls_without_experiment`
-- reports "there is no experiment ledger to join against". Both are unmeasured parts of the
-- balance reading, and the direction of the error is toward MORE exploration debt. These three
-- tables are the source those two parts were missing.
--
-- WHY THREE TABLES AND NOT ONE. A shortfall, a variation and an assay answer three different
-- questions and are written at three different moments by three different callers:
--
--   shortfalls    STATED. Written by the intake loop from sources that already exist (a metric
--                 breach, a repeated manual workaround, a proposal message, a stalled objective).
--                 One row per shortfall, deduped on `key`, with `occurrences` counting the times
--                 the source said it again -- so "this keeps being stated" is a number.
--   differentia   TRIED. One row per experiment: the dimension it opens, the surface it will add,
--                 the work that ran it, and what that cost. A shortfall may have MANY variations --
--                 that is what makes "N independent successes" countable rather than aspirational.
--   assays        MEASURED. Fitness before and after, each side with its own `n`, and the
--                 `min_samples` the verdict needed. One variation may be measured more than once
--                 (the window fills after the experiment closes), so this is a history, not a flag.
--
-- WHY THE COST IS STORED AND NULLABLE. `runs.cost` is NULL on an instance whose harness prints no
-- cost figure (measured 2026-11-16: 781 runs, not one carrying a cost). A variation whose cost
-- reads `0` would then mean "free", which is the substitution the balance reading refuses: a
-- fabricated zero is indistinguishable from health. `cost` is NULL when nothing was priced, and
-- `runs` says how many runs the trial actually used, so the reader sees the denominator.
--
-- WHAT IS NOT HERE, DELIBERATELY. No `state` CHECK constraint on `differentia.rung`: a rung is a
-- `vocab.PROMOTION_RUNGS` member written through `variation.promote`, and the guard that matters is
-- the one that refuses a promotion past a skill without N successes -- a CHECK cannot count. No
-- `successes` column either: the count is DERIVED from `assays` (distinct `work_id`s whose assay
-- improved and was complete), because a stored counter is a second definition of the gate that no
-- query can check.

-- ── the intake: a stated shortfall, deduped on its key ────────────────────────────────────
CREATE TABLE shortfalls (
  key          TEXT PRIMARY KEY,
  source       TEXT NOT NULL,
  subject      TEXT,
  dept_id      TEXT,
  statement    TEXT NOT NULL,
  work_id      TEXT,
  occurrences  INTEGER NOT NULL DEFAULT 1,
  first_seen   TEXT NOT NULL,
  last_seen    TEXT NOT NULL,
  state        TEXT NOT NULL
);

-- The two questions a reader asks: "what is still unexperimented" and "what did one source say".
CREATE INDEX idx_shortfalls_state ON shortfalls(state, source);
CREATE INDEX idx_shortfalls_dept ON shortfalls(dept_id, state);

-- ── the Differentia: what was tried, on which dimension, at what cost ─────────────────────
CREATE TABLE differentia (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  shortfall       TEXT NOT NULL REFERENCES shortfalls(key),
  dimension       TEXT NOT NULL,
  surface         TEXT NOT NULL,
  work_id         TEXT,
  runs            INTEGER,
  tokens          INTEGER,
  cost            REAL,
  rung            TEXT,
  revert          TEXT,
  manifest_class  TEXT REFERENCES record_manifest(class),
  state           TEXT NOT NULL,
  created_at      TEXT NOT NULL,
  closed_at       TEXT,
  grafted_at      TEXT,
  reverted_at     TEXT,
  updated_at      TEXT NOT NULL
);

-- One shortfall's variations, oldest first: the ledger a reader walks to see what was tried.
CREATE INDEX idx_differentia_shortfall ON differentia(shortfall, created_at);
-- The loop's own query: variations whose experiment has closed and that nobody has measured yet.
CREATE INDEX idx_differentia_state ON differentia(state, closed_at);

-- ── the Assay: fitness before and after, with the sample counts ───────────────────────────
CREATE TABLE assays (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  variation     INTEGER NOT NULL REFERENCES differentia(id),
  metric        TEXT NOT NULL,
  before_value  REAL,
  before_n      INTEGER,
  after_value   REAL,
  after_n       INTEGER,
  min_samples   INTEGER NOT NULL,
  window_days   INTEGER NOT NULL,
  improved      INTEGER,
  complete      INTEGER NOT NULL,
  reason        TEXT,
  judged_at     TEXT NOT NULL
);

-- The newest measurement of a variation, and the history behind it.
CREATE INDEX idx_assays_variation ON assays(variation, judged_at);