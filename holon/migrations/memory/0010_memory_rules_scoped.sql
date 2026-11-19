-- 0010: memory_rules_scoped -- a rule that applies to SOME briefs, not all of them.
--
-- Today the brief is the same for every stage of a task class, so a rule like "never modify
-- `migrations/`" lives in a skill's prose and is weighed probabilistically by whichever harness
-- happens to be running. That is the wrong shape for a hard constraint: it is either in the brief or
-- it is not, and a body that never sees it cannot follow it.
--
-- So a rule is a memory item (a `constraint` or a `preference`) plus a SCOPE: which stages, which
-- paths it names, which playbooks it belongs to. The globs are evaluated by the KERNEL, so every
-- harness gets the same scoping with zero adapter-specific syntax -- the v2 red-team's F7 repair.
--
-- A row with empty globs is a rule that always applies; that is the same as today's steering and is
-- allowed rather than special-cased. `priority` orders two rules that both match; higher wins.

CREATE TABLE memory_rules_scoped (
    node_id        TEXT PRIMARY KEY REFERENCES items(id),
    stage_globs    TEXT NOT NULL DEFAULT '[]',
    path_globs     TEXT NOT NULL DEFAULT '[]',
    playbook_globs TEXT NOT NULL DEFAULT '[]',
    priority       INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT NOT NULL
);

CREATE INDEX memory_rules_priority ON memory_rules_scoped(priority DESC);
