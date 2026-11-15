-- The automations this instance ADOPTED: foreign units it records and does not run.
--
-- The kernel already owns the clock for everything that is work (`schedules`, fired by `holon
-- tick`), and `holon operation` is the creation and inventory surface for it. What nothing owned
-- was the other estate: the systemd user timers and the crontab entries that run on this machine
-- and are not work — backups, disk, the browser stack, a dead cron daemon's leftover jobs.
--
-- They stay on their own clock, because systemd has boot ordering, cgroups, resource limits and
-- per-unit journals that the kernel does not have and should not grow. What they gain is a RECORD:
-- one owner, one department, one purpose, one cadence, and the last time this registry actually
-- observed the unit rather than assuming it.
--
-- `last_seen` is written by `holon automation reconcile`, which runs as the kernel's user (an
-- isolated agent cannot run `systemctl`: the broker serves `cli.main` and nothing else). A row
-- whose `last_seen_at` is older than its own cadence is `automation.unseen` — the registry does
-- not claim to know what it has not looked at.
CREATE TABLE adopted_automations (
  id            TEXT PRIMARY KEY,
  backend       TEXT NOT NULL CHECK (backend IN ('systemd-user','systemd-system','crontab')),
  unit          TEXT NOT NULL,
  purpose       TEXT NOT NULL,
  dept_id       TEXT REFERENCES departments(id),
  owner         TEXT,
  cadence       TEXT,
  health        TEXT,
  adopted_at    TEXT NOT NULL,
  adopted_by    TEXT NOT NULL,
  last_seen     TEXT,
  last_seen_at  TEXT,
  notes         TEXT,
  UNIQUE(backend, unit)
);