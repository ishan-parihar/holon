-- 0009: dream_runs + dream_mutations -- the offline hindsight pass.
--
-- Consolidation is deterministic and per-run: it records what a run DID. Nothing re-reads the run
-- afterwards against what the organization already believes, so a run whose summary contradicts its
-- own exit code leaves no trace beyond the log. That is the gap this closes: a dream pass reads the
-- logs, clusters them, and proposes changes as ROWS -- so a cancelled or disapproved dream loses
-- nothing, and the commit is a single reviewable step.
--
-- Two tables, deliberately:
--   dream_runs       one row per pass: the watermark it read from and to, what it found, what it did
--   dream_mutations  one row per proposed change, state='proposed' until a Chair approves it
--
-- The analyzer is READ-ONLY on memory.db (it reads items and logs). Only the organizer's commit
-- writes, and it writes through Memory.add_item -- one writer, law 3 -- so every committed mutation
-- also gets its memory_versions row from 0008 for free.
--
-- No dream_preferences: a preference loop with no data is the R2 defect again. The 6-tab HTML report
-- is a later batch; `dream report --json` is the first cut.

CREATE TABLE dream_runs (
    run_id         TEXT PRIMARY KEY,
    started_at     TEXT NOT NULL,
    finished_at    TEXT,
    status         TEXT NOT NULL,           -- running | proposed | committed | rejected | failed
    watermark_from TEXT,
    watermark_to   TEXT,
    records        INTEGER NOT NULL DEFAULT 0,
    clusters       INTEGER NOT NULL DEFAULT 0,
    mutations      INTEGER NOT NULL DEFAULT 0,
    committed      INTEGER NOT NULL DEFAULT 0,
    rationale      TEXT
);

CREATE TABLE dream_mutations (
    mutation_id TEXT PRIMARY KEY,
    run_id      TEXT NOT NULL REFERENCES dream_runs(run_id),
    item_id     TEXT,                        -- set when committed (the item it created or changed)
    operation   TEXT NOT NULL,               -- lesson | fact | quarantine | supersede
    node_id     TEXT,                        -- the existing item this touches, when it touches one
    content     TEXT NOT NULL,
    rationale   TEXT NOT NULL,
    evidence    TEXT,                        -- JSON: the records that produced this
    state       TEXT NOT NULL DEFAULT 'proposed',  -- proposed | committed | rejected
    created_at  TEXT NOT NULL,
    decided_at  TEXT
);

CREATE INDEX dream_mutations_run ON dream_mutations(run_id, state);
CREATE INDEX dream_runs_status ON dream_runs(status, started_at);
