-- Where a capability's DATA lives, when it is not the brick's own `store` sibling.
--
-- The brick/store split makes `roots` the publishable code tree, and the data moves to a store
-- beside it. For a capability whose store is somewhere else -- beside the brick rather than under
-- it, or a single file, or a path the operator chose -- the manifest says so, and this column is
-- where the sync writes it. `NULL` means "the `store` sibling of the first root", which is the
-- rule for every unit that does not declare one.
ALTER TABLE units ADD COLUMN store TEXT;
