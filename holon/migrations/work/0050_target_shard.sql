-- Cross-shard delegation columns on `tasks` (Wave-3 C-04).
--
-- `delegate_task` writes TWO rows on TWO shards: a tracking stub on the origin
-- shard and the executable child on the target shard. These columns are how
-- each side names the other without a foreign key across database files
-- (SQLite cannot FK across ATTACHed shards here, and Law 3 keeps every
-- capability's database single-writer).
--
--   target_shard        on the ORIGIN stub: the scope the work was delegated to
--                       (`venture:<slug>`, `service:<slug>`, `plugin:<slug>`).
--   origin_shard        on the TARGET child: the scope the delegation came from.
--   origin_task_id      on the TARGET child: the origin stub's task id.
--   delegation_status   lifecycle of the link: `delegated` (stub, in flight),
--                       `in_progress` (child, in flight), then `completed` /
--                       `failed` / `cancelled` / `needs_input` once
--                       `sync_delegations` propagates the child's state back.
--   external_assignee_ref  the cross-shard counterpart's task id — the assignee
--                       an FK-checked `assignee` column cannot name, because the
--                       employee lives in another shard's `employees` table.
--
-- All five are additive and NULL on every existing row: zero breaking change.
ALTER TABLE tasks ADD COLUMN target_shard TEXT DEFAULT NULL;
ALTER TABLE tasks ADD COLUMN origin_shard TEXT DEFAULT NULL;
ALTER TABLE tasks ADD COLUMN origin_task_id TEXT DEFAULT NULL;
ALTER TABLE tasks ADD COLUMN delegation_status TEXT DEFAULT NULL;
ALTER TABLE tasks ADD COLUMN external_assignee_ref TEXT DEFAULT NULL;
