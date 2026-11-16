-- 0022: a dispatch's OUTCOME is a row, not a line in a log nobody reads.
--
-- WHY. The heartbeat spawns each dispatch as a child process and does not wait for it; the
-- child's stderr went to `execution/runtime/dispatch.log` -- and that file had NO consumer.
-- Measured live 2026-11-12: a dispatch died 246 times in an hour with every guard green. The
-- clock ticked, every schedule still read live, the doctor was silent, the backup ran, and the
-- only evidence was a traceback in a log nothing read. The AOS had a liveness check for its
-- clock and none for its work, and the report that found this said the same thing: "until
-- that is closed, every green guard in this system is a statement about a heartbeat rather
-- than a statement about the organization."
--
-- So the outcome is a ROW. The tick writes the dispatch BEFORE it spawns the child, because the
-- child may die before it can write anything -- an OOM kill, a SIGKILL, a crash in the
-- interpreter itself -- and a dispatch that started and never reported is detectable: it has
-- no outcome and its run is not alive.
--
-- No foreign keys on purpose: the table records what a DISPATCH did, and a dispatch may name a
-- schedule or an employee that has since been removed. The run it claimed is a plain reference
-- for the same reason.

CREATE TABLE dispatches (
  id           TEXT PRIMARY KEY,
  schedule_id  TEXT,
  employee_id  TEXT,
  stage        TEXT,
  spawned_at   TEXT NOT NULL,
  finished_at  TEXT,
  outcome      TEXT,
  why          TEXT,
  run_id       TEXT
);
CREATE INDEX idx_dispatches_spawned ON dispatches(spawned_at);
CREATE INDEX idx_dispatches_open ON dispatches(finished_at);
