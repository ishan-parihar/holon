-- 0033: the Record Manifest -- one row per artifact CLASS, two writers, disjoint fields
-- (docs/design/2026-11-18-the-two-drives-in-tandem.md §4.2, remediation item 3).
--
-- The design names one object as "the entire coupling" between the two drives: Branch I (Agape,
-- integrity) may set `expiry` and `supersedes`; Branch E (Eros, evolution) may set `fitness` and
-- add a class; neither may edit the other's fields. Before this migration that object existed only
-- in the record -- a grep for `manifest`, `differentia`, `assay` and `graft` across `holon/` found
-- nothing -- so the two drives shared a database and a budget and no edge (F1, F3).
--
-- WHY A TABLE AND NOT A DECLARATIVE FILE. The birth property is the reason: "adding a class is
-- Branch E's move and it *immediately* creates Branch I's census row, redundancy check and expiry
-- condition." A file the kernel read could hold the eight fields, but a class row and its
-- surveillance row would be two writes with a window between them, and a crash in that window
-- leaves a class nobody is watching -- the exact accretion the immune branch exists to prevent.
-- Two INSERTs in one `write_txn` cannot. Minimizing new KINDS is satisfied: no new database, and
-- the work database gains two tables beside `adopted_automations` (0031), which is the same
-- precedent -- a module owns its own tables and `holon/execution/work.py` stays the only writer of
-- tasks/outputs/runs.
--
-- ONE ROW PER CLASS, NOT PER FILE. A class is an artifact kind the organization keeps (a lint
-- pack, a skill, a migration, a design record). `carrier` says where it lives, `consumer` says
-- which code reads it, `surface` says what keeping it costs. Those four plus `class` are written
-- once, at birth, by Branch E.
--
-- THE TWO COLUMNS EACH BRANCH MAY WRITE, AND THE BIRTH THAT SEEKS THE OTHER TWO.
--   expiry      Branch I only. NULL means no expiry condition has been set: the honest
--               declared-but-unpopulated state, never a fabricated condition.
--   supersedes  Branch I only. The class this one replaces, or NULL.
--   fitness     Branch E only. The evidence a retention claim must carry, or the explicit string
--               'none' meaning "no evidence yet". NULL is different: it means nothing was
--               declared, and `lint`'s manifest pack fails a class that has neither it nor an
--               expiry.
--
-- `manifest_surveillance` is Branch I's census, and every row in it is written by Branch E's
-- declare in the SAME transaction as the class row. `census_state` is the expiry condition at
-- birth: 'expiry_owed' says Branch I owes this class a condition; 'satisfied' says one is set.
-- `redundancy_at` records that the redundancy check ran when the class was born (`redundancy_of`
-- is the candidate it found, NULL for none) -- the check itself is derived live from
-- (carrier, consumer), so it cannot drift from the rows it reads.
CREATE TABLE record_manifest (
  class       TEXT PRIMARY KEY,
  carrier     TEXT NOT NULL,
  owner       TEXT NOT NULL,
  consumer    TEXT NOT NULL,
  surface     TEXT NOT NULL,
  fitness     TEXT,
  supersedes  TEXT REFERENCES record_manifest(class),
  expiry      TEXT,
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);

-- The redundancy check's index: two classes with one (carrier, consumer) are the candidate
-- collision, and that is the only query the check makes.
CREATE INDEX idx_record_manifest_carrier ON record_manifest(carrier, consumer);

CREATE TABLE manifest_surveillance (
  class          TEXT PRIMARY KEY REFERENCES record_manifest(class) ON DELETE CASCADE,
  censused_at    TEXT NOT NULL,
  census_state   TEXT NOT NULL CHECK (census_state IN ('expiry_owed', 'satisfied')),
  redundancy_at  TEXT NOT NULL,
  redundancy_of  TEXT REFERENCES record_manifest(class)
);