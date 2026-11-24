-- 0041: a forum topic's binding to an employee, minted by the kernel (AD-007, 2026-11-24).
--
-- WHY A TABLE AND NOT A FILE. AD-007 says a topic's `emp:<id>` is **minted by the kernel** at topic
-- creation, and the adapter stores what it is given. A file beside the offset would make the
-- adapter the writer of its own identity map -- which is the 2026-10-22 rejection one layer down:
-- *"a thread that re-derives 'who' from a platform-side channel id builds a second identity beside
-- the one the kernel enforces"*.
--
-- So the mapping lives in the work store, beside the employees it points at, and the adapter reads
-- it through `holon topic list`. The falsifier AD-007 names -- "a topic whose emp:<id> was inferred
-- from a platform-side channel id rather than minted by the kernel" -- is detectable here, because
-- `minted_by` records what created the row and only the kernel's own bind path writes it.
--
-- WHY THE FK IS NOT TO employees. It is: an employee who is fired takes their topics with them,
-- which is the truth -- a conversation with someone who has left is a conversation that should
-- stop. `ON DELETE CASCADE` rather than a sweep, so the row cannot outlive the person.
--
-- WHY `topic_id` IS UNIQUE WITH `chat_id`. The pair is the conversation's identity on the platform
-- (`message_thread_id` is only unique within its chat), so it is the natural key and the one the
-- adapter already uses for its pending state.

CREATE TABLE IF NOT EXISTS topic_bindings (
    chat_id     INTEGER NOT NULL,
    topic_id    INTEGER NOT NULL,
    employee_id TEXT    NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    title       TEXT    NOT NULL DEFAULT '',
    minted_by   TEXT    NOT NULL DEFAULT 'kernel',
    created_at  TEXT    NOT NULL,
    PRIMARY KEY (chat_id, topic_id)
);

CREATE INDEX IF NOT EXISTS idx_topic_bindings_employee
    ON topic_bindings(employee_id);