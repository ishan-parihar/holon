-- What each run had in scope: the capability closure at dispatch, as rows.
--
-- The auditor's question is "which bricks were exercised today", and the ledger could not answer
-- it: `dispatches` records that a stage ran and `runs` records that a body ran, but neither says
-- which capabilities were on offer. The brief on disk lists them, and reconstructing the answer
-- from 2,231 briefs a day is not an answer.
--
-- Rows rather than a JSON column because the question is per-capability ("which runs could use
-- crm?"), which wants an index, and because a JSON column would put the parse in every reader.
-- The version is denormalised from `units` on purpose: the row is a record of what was OFFERED at
-- that moment, and a capability that is re-versioned later must not rewrite history.
CREATE TABLE IF NOT EXISTS run_capabilities (
  run_id  TEXT NOT NULL,
  unit    TEXT NOT NULL,
  version TEXT,
  PRIMARY KEY (run_id, unit)
);
CREATE INDEX IF NOT EXISTS idx_run_capabilities_unit ON run_capabilities(unit);
