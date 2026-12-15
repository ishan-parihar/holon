-- B5: tombstone-aware automation lifecycle (CAS generation + intent replay).
--
-- WHY A REBUILD. SQLite cannot extend a CHECK constraint in place, and the state
-- enum gains draining/tombstoned/purged/quarantined (vocab.AUTOMATION_STATES, law 5).
-- No other table foreign-keys automation_lifecycle (verified over holon/migrations),
-- so recreating it cannot break inbound references. The copy below is one INSERT..SELECT
-- inside the migration transaction: every adopted/wake/operation row keeps its exact
-- state -- this is the committed migration map for the live census.
--
-- generation/intent_id/intent_state carry the compare-and-swap: a transition applies
-- only at the generation the caller read, and replaying the intent that already landed
-- is a no-op instead of a second, divergent write. subject_path names the filesystem
-- subject a tombstone protects, so Home.ensure() can refuse to recreate it.
--
-- PURGED IS A STATE, NOT A DELETE. The row and its hash-chained events are the audit
-- history (purge_orphan precedent); nothing here deletes a row.

CREATE TABLE automation_lifecycle_new (
  kind         TEXT NOT NULL CHECK (kind IN ('operation', 'wake', 'adopted')),
  ref          TEXT NOT NULL,
  state        TEXT NOT NULL DEFAULT 'testing'
               CHECK (state IN ('proposed', 'testing', 'production', 'retired',
                                'draining', 'tombstoned', 'purged', 'quarantined')),
  since        TEXT NOT NULL,
  changed_by   TEXT,
  dossier      TEXT,
  note         TEXT,
  probed       INTEGER NOT NULL DEFAULT 0,
  generation   INTEGER NOT NULL DEFAULT 0,
  intent_id    TEXT,
  intent_state TEXT,
  subject_path TEXT,
  PRIMARY KEY (kind, ref)
);

INSERT INTO automation_lifecycle_new
    (kind, ref, state, since, changed_by, dossier, note, probed)
SELECT kind, ref, state, since, changed_by, dossier, note, probed
FROM automation_lifecycle;

DROP TABLE automation_lifecycle;

ALTER TABLE automation_lifecycle_new RENAME TO automation_lifecycle;

CREATE INDEX idx_lifecycle_state ON automation_lifecycle(state);
