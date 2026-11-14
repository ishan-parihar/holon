-- Five indexes on `tasks` were declared in 0001 and then deleted by 0017, which rebuilt the table
-- (`tasks_new`, copy, DROP, RENAME) and recreated none of them. SQLite drops an index with the table
-- it belongs to, so every install that migrated past 0017 lost `idx_tasks_status`, `idx_tasks_dept`,
-- `idx_tasks_assignee`, `idx_tasks_project` and `idx_tasks_parent` -- and nothing noticed, because no
-- check compared the indexes a migration declares with the indexes the database has.
--
-- Measured on the live instance (2026-11-14: 3,251 tasks, 1,490 in a body-waking lane): `tasks`
-- carried exactly two indexes, the primary key and `idx_tasks_dept_created`. Every read of the board
-- was therefore `SCAN tasks` + `USE TEMP B-TREE FOR ORDER BY` -- 2.44 ms at this size, on the query
-- the claim runs per dispatch and the board runs per view, growing linearly with history forever.
--
-- `IF NOT EXISTS` on every one: an instance that never lost them, or that already re-created one by
-- hand, is left exactly as it is, and the migration is idempotent.
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status, priority, created_at);
CREATE INDEX IF NOT EXISTS idx_tasks_dept ON tasks(dept_id, status);
CREATE INDEX IF NOT EXISTS idx_tasks_assignee ON tasks(assignee, status);
CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_ref);
CREATE INDEX IF NOT EXISTS idx_tasks_parent ON tasks(parent_id);