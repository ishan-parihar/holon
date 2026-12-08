-- Trust disposition on adopted automations (2026-12-08, two-plane trust law).
--
-- WHY. An adopted row answered "who runs this and when" but never "which trust plane owns it":
-- a permanent systemd unit (operator credentials, channel ingress, the N-1 watchdog) and an
-- internalize candidate (agent-safe under the runner's uid + kernel_env) looked identical, so
-- `internalize` could be pointed at a unit whose job REQUIRES the operator's keyring — the
-- 2026-11-15 failure class (109+30+18 native fires, 0 done, every one `missing --account`).
--
-- THE THREE DISPOSITIONS:
--   internalize-candidate  the default: nothing classified it yet; the preflight still guards
--   permanent-systemd      deliberately on the operator plane: master credentials, channel
--                          ingress, or operator git/keyring access — never re-litigated
--   permanent-watchdog     the N-1 survivor outside holon.service by design
--
-- `disposition_reason` is the audit line: WHY this plane, recorded at classification, so a
-- later reader does not have to re-derive the credential argument from the unit file.
ALTER TABLE adopted_automations ADD COLUMN disposition TEXT NOT NULL DEFAULT 'internalize-candidate';
ALTER TABLE adopted_automations ADD COLUMN disposition_reason TEXT;
ALTER TABLE adopted_automations ADD COLUMN disposition_at TEXT;
ALTER TABLE adopted_automations ADD COLUMN disposition_by TEXT;
