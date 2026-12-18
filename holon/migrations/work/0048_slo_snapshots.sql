-- SLO evidence the estate can query, not only JSON sidecars.
--
-- The SLO verifier already computed doctor ERR, unowned >24h incidents, ready-stage
-- census, tick duration, roster drift and mint rates, then wrote two files only. A
-- scheduled check whose result no store reads is not an SLO. This table makes each run
-- a queryable row.
--
-- checked_at is the verifier's UTC ISO stamp and the primary key: one snapshot per run.
-- report_json keeps the whole payload, so the typed columns remain queryable without
-- losing any field a later verifier version adds. NOT NULL on the census/verdict
-- columns because the row exists only to carry a measured verdict.
CREATE TABLE IF NOT EXISTS slo_snapshots (
  checked_at        TEXT PRIMARY KEY,
  verdict           TEXT NOT NULL CHECK (verdict IN ('PASS', 'WARN', 'FAIL')),
  doctor_err        INTEGER,
  incidents_open    INTEGER NOT NULL,
  unowned_gt24h     INTEGER NOT NULL,
  ready_by_stage    TEXT NOT NULL,
  ready_total       INTEGER NOT NULL,
  enabled_recurring TEXT NOT NULL,
  tick_s            REAL,
  verified_artifacts_7d INTEGER,
  runs_last_1h      INTEGER NOT NULL,
  fails             TEXT NOT NULL,
  warns             TEXT NOT NULL,
  report_json       TEXT NOT NULL,
  created_at        TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_slo_snapshots_verdict_at
  ON slo_snapshots (verdict, checked_at DESC);