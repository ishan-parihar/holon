-- 0021: the capability taxonomy — what each item IS, what DOMAIN it serves, and how
-- load-bearing it is. read API v5, additive: no column is reshaped or removed, so a v4-era
-- consumer reading by name sees the same rows as before; the new columns are appended.
--
-- WHY. The registry could answer "what exists" but not "what is this for". Every filter an
-- agentic loop needs — "which route publishes?", "which is core rather than incidental?", "is
-- this ours or an external system?" — had nowhere to live, so the only way to answer was to
-- read every `note` as prose. Measured 2026-11-12 on the live instance: 38 declared services
-- and 175 undeclared entry points, with no dimension to sort either set by.
--
-- `kind`    — what the item IS: script | automation | cli | doc | project | surface | mcp.
-- `function` — the DOMAIN it serves (a slug the operator chooses: research, publish, measure,
--              browse, message, …). One word, so it sorts and filters.
-- `utility`  — how load-bearing: core | shared | incidental. "core" is the route a department
--              would be broken without; "incidental" is a convenience.
--
-- `architecture` is NOT a column. It is DERIVED — a capability in a `surface` unit is
-- surface-layer, in an `external` unit is external, otherwise pool-layer — because a declared
-- architecture field would be a second source of truth for a fact the category already owns.

ALTER TABLE unit_services ADD COLUMN kind TEXT;      -- script | automation | cli | doc | project | surface | mcp
ALTER TABLE unit_services ADD COLUMN function TEXT;   -- the domain it serves (operator's slug)
ALTER TABLE unit_services ADD COLUMN utility TEXT;    -- core | shared | incidental

UPDATE api_meta SET value='5' WHERE key='api_version';

DROP VIEW IF EXISTS api_services;
CREATE VIEW api_services AS
SELECT slug AS unit, service, command, accepts, returns, effect, args, output, note, health,
       kind, function, utility
FROM unit_services;
