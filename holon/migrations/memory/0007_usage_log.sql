-- 0007: usage_log — WHO recalled an item, not only how often.
--
-- `items.uses` counts that an item reached a brief and nothing more, so the organization can say a
-- memory has been useful 40 times and cannot say for what. That is not a cosmetic gap: it is why
-- no ranking change can be evaluated here. Building a relevance set from `uses` means guessing
-- which read raised the counter, and the only honest guess — the run that WROTE the item, from its
-- `provenance` — is the wrong run: an item consolidated by a research stage is judged relevant by
-- whichever later stage read it, and nothing recorded that edge.
--
-- So every ranking question ("does hybrid fusion beat bm25", "is the novelty slot finding anything")
-- had no ground truth to be answered against. This table is the edge: one row per (item, reader).
-- `run_id` NULL is allowed because `compile_context` can be called without one (tests, previews),
-- and a preview that used nothing must not fabricate a reader.
--
-- The memory capability stays the only writer (law 3). Growth is one row per surfaced item per
-- bundle, which is the same order as `context_log` and is collected by the same retention window
-- once a Chair names one -- this file adds no config key, because a window nobody sets is a
-- control with a writer and no reader.

CREATE TABLE usage_log (
  item_id  TEXT NOT NULL,
  run_id   TEXT,
  ts       TEXT NOT NULL,
  PRIMARY KEY (item_id, run_id, ts)
);

CREATE INDEX idx_usage_log_item ON usage_log(item_id);
CREATE INDEX idx_usage_log_run  ON usage_log(run_id);
CREATE INDEX idx_usage_log_ts   ON usage_log(ts);