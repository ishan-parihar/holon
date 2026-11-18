-- 0035: the bytes a graft replaced, so the reversal is data rather than prose (item #6).
--
-- `differentia.revert` holds the TEXT of how to undo a graft, and until 0035 nothing performed it:
-- `revert_graft` set a state and kept the sentence. "Every graft is reversible" was a property of a
-- text field.
--
-- The first mechanical rung is `skill -> playbook`: the kernel owns `capabilities/playbooks.py`, so
-- a promotion can write a playbook -- and to undo that honestly it must be able to put back what was
-- there, or remove what it created. One row per graft, NULL `prior` meaning "there was no playbook
-- here, so the undo deletes what was made".
--
-- The rungs above a playbook (bylaw, law) write nothing and need no bytes: law is the Chair's to
-- author, so those grafts are recorded as PROPOSED and this table stays empty for them.
CREATE TABLE variation_graft_files (
  variation INTEGER PRIMARY KEY REFERENCES differentia(id) ON DELETE CASCADE,
  prior     TEXT,          -- JSON {filename: text}, or NULL when the playbook did not exist
  name      TEXT NOT NULL,
  dept      TEXT NOT NULL
);
