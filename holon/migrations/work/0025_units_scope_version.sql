-- The capability graph needs three facts the units table does not carry.
--
-- `scope` names WHICH of the two kinds of capability a unit is (the ask that started this:
-- a department's own automation is a capability, and a general one is another). `org` is a
-- shared capability any entitled run may use; `dept` is a department's own, pooled by exactly
-- one. It defaults to `org`, which is what every unit synced before this migration is.
--
-- `version` and `updated_at` make a change VISIBLE to the people it affects -- the mechanism by
-- which the capability layer compounds instead of accumulates. No range solving, no lockfile:
-- the brief reports the version, the impact query shows the blast radius, and that is the whole
-- of it. A registry that enforced versions would need a resolver and would be abandoned by the
-- first person who had to read its errors.
ALTER TABLE units ADD COLUMN scope TEXT NOT NULL DEFAULT 'org';
ALTER TABLE units ADD COLUMN version TEXT;
ALTER TABLE units ADD COLUMN updated_at TEXT;
