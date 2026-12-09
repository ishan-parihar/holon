-- Observability Phase 1: causal trace ids, per-run telemetry, pre-GC failure digests.
--
-- `trace_id` is the work's `root_id` propagated down: a run, a dispatch row and the audit events
-- they emit all carry the id of the work they belong to, so `holon trace <work>` (Phase 2) joins
-- the whole causal chain without reconstructing it from timestamps. tasks needs no column —
-- `root_id` already IS the trace id for every node in the graph.
--
-- `runs.telemetry` is a bounded JSON document of what only the run itself can say: context
-- budget/truncation, KB and memory recall counts, tool errors, guard blocks. One writer
-- (`Work.set_run_telemetry`), read by cost/efficiency surfaces; never a second facts table.
--
-- `runs.failure_digest` is the structured failure record `gc` used to let die with the run
-- directory: exit code, signal, a capped driver.log tail, lane and class — written at close and
-- backfilled by gc before it deletes the directory that held the evidence.
ALTER TABLE runs ADD COLUMN trace_id TEXT;
ALTER TABLE runs ADD COLUMN telemetry TEXT;
ALTER TABLE runs ADD COLUMN failure_digest TEXT;
ALTER TABLE dispatches ADD COLUMN trace_id TEXT;
ALTER TABLE events ADD COLUMN trace_id TEXT;
