Read, not followed. Every entry exists because something went wrong. The parent skill, <mention-page url="https://app.notion.com/p/411c18ce5aab81c4a075c6d3f271cc04"/>, gives the order of work (measure, add, migrate, verify, remove); this page gives the reasons.
## Contents
- Options and values
- Relations
- Databases, pages and sharing
- Views
- Reading and rate limits
- Migration hygiene
## Options and values
- **Renaming a select or status option in place clears the values.** The API accepts the request, keeps the old name, and resets every row that held it to the default option. 335 Synthesis rows were lost this way and restored from a dump. Add the new option, move the rows, then remove the old one.
- **Option lists are rewritten whole.** Rewriting one clears the rows that held the old names unless the ids are carried.
- **Option names match case-insensitively.** Renaming `import` to `Import` needs a stop-over name (`Imported`), or the old name stays.
## Relations
- **A relation's target cannot be changed.** Rename the property, create a new relation against the new database, write the values, then drop the old property. Dropping it is what removes the twin.
- **A dual relation is one relation under two names.** Dropping one side deletes the twin and every value on it. `Profile.Area` was renamed rather than dropped for this reason: dropping it would have destroyed 6,085 values in one call.
- **Relation values truncate at 25.** A page's relation property shows at most 25 ids. Read the rest through `GET /v1/pages/{id}/properties/{property_id}` and take `results[i].relation.id`. The item's own top-level `id` is the property id, not the page id.
## Databases, pages and sharing
- **A database's parent must be a ****`page_id`**** or the workspace.** A toggle block is refused on create and on move, so only the Notion UI can mount a database under a toggle. Areas and Skills therefore sit on the Home page.
- **`POST /v1/databases`**** ignores everything but the title** in `properties`. Patch the rest onto the data source afterwards.
- **Moving a page or database drops the integration's share.** Sharing is per-object and does not survive a move; the API then answers `404 object_not_found` for objects that plainly exist. Re-share the page that now holds them (More, then Connections, then add `LifeOS`).
## Views
- **Views are not checked for you.** A filter naming a retired option shows nothing forever and reports nothing. A view can be renamed and re-filtered through the API, but not moved to another database.
## Reading and rate limits
- **Data-source queries need ****`page_size`**** in the body.** A POST with `{}` is rejected.
- **Rate limit is about 3 requests a second.** Back off on 429 and honour `Retry-After`. Run bulk work with 5 workers, not 50.
## Migration hygiene
- **Checkpoint keys must be namespaced.** Two phases that share one key silently skip each other's work. 11 goals were typed and never linked this way.