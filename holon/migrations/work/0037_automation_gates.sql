-- The breaker: a per-subject circuit breaker with a half-open probe.
--
-- WHY A TABLE AND NOT A QUERY. The old breaker (`backed_off()`) DERIVED its state from `runs`
-- joined to `tasks`, grouped by `(parent_id, stage)`. That cannot work for recurring work, because
-- every firing is a NEW work with a NEW `parent_id`: measured 2026-11-20, one template had 286
-- works and 151 failures while its schedule read `failure_streak=0`, so the breaker never engaged
-- once on the estate's worst offender. Deriving state from a per-firing row means the state resets
-- every firing. A breaker has to remember across firings, so it needs a row of its own.
--
-- THE KEY IS THE SUBJECT, NOT THE WORK. `subject_key` names what is actually failing:
--   template:<task_id>   a recurring operation, stable across every firing  <- the fix
--   work:<task_id>       one-off work
--   employee:<id>        a dispatch target that failed before it claimed anything
--   schedule:<id>        a wake schedule's own dispatch
--
-- HALF-OPEN, NOT A CLOCK. A clock re-arms a broken thing on a timer, which is how a job that fails
-- 151 times gets 151 more chances. `state='gated'` releases to `'probing'` only when the bound check
-- passes after `gated_at`, or an operator releases it; `probing` allows exactly ONE run, and a
-- failure re-locks without refunding the retry budget.
--
-- THREE STATES, because a subject that is retrying but has not yet spent its budget is neither
-- gated nor probing. Representing it as "no row" would lose the streak, and the streak is the whole
-- point: it has to survive across firings. `retrying` is a row that is counting.
--
--   retrying  -- inside its retry budget; the next failure counts
--   gated     -- budget spent; nothing runs until a check passes or an operator releases it
--   probing   -- exactly one run is allowed; success clears, failure re-locks

CREATE TABLE IF NOT EXISTS automation_gates (
  subject_key TEXT NOT NULL,          -- 'template:<id>' | 'work:<id>' | 'employee:<id>' | 'schedule:<id>'
  stage       TEXT NOT NULL,          -- the pipeline stage this breaker is about
  state       TEXT NOT NULL DEFAULT 'retrying'
              CHECK (state IN ('retrying', 'gated', 'probing')),
  mode        TEXT NOT NULL,          -- agent | operational | efficacy | rubric
  streak      INTEGER NOT NULL DEFAULT 0,
  gated_at    TEXT,
  probe_at    TEXT,
  check_id    TEXT,                   -- the doctor/smoke check whose passing re-arms an operational gate
  note        TEXT,
  PRIMARY KEY (subject_key, stage)
);

-- The breaker is consulted on every claim and every firing, so the lookup must be a primary-key
-- hit. The index exists to make that explicit rather than assumed.
CREATE INDEX IF NOT EXISTS idx_gates_state ON automation_gates(state);