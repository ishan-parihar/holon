-- 0036: employees.slot -- the slot a hire was made into, so a replayed genesis is idempotent.
--
-- `hire(slot=...)` already derives roles from the department profile's slot, and then threw the slot
-- away: nothing stored which slot an employee filled. So a genesis applied twice created a SECOND
-- employee for every non-head slot, each with a fresh id and no way to ask "is this slot filled?".
--
-- Nullable: a hire made with explicit `--roles` occupies no slot, and pre-0036 rows cannot be
-- attributed to one. NULL therefore means "not a slot hire", never "the default slot".

ALTER TABLE employees ADD COLUMN slot TEXT;
