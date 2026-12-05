-- What each run loaded: the resolved skill set at brief compile, as rows (OPEN-3 / F7).
--
-- WHY. `_playbook_refinements` is a real evidence->revision loop, but it covers PLAYBOOKS only.
-- The stage briefs every agent reads (`holon/skills/holon-*/SKILL.md`, `briefs/*.md`) have no
-- equivalent, so a brief teaching a refused behaviour keeps teaching it forever. The audit's first
-- step -- a `holon skill evidence <name>` read command -- had no join: `tasks`/`runs` carry
-- `playbook`/`playbook_version` but no skill-usage column, and briefs embed skills at compile time
-- with nothing recording which skill a run loaded. A read command built before this table would
-- report zero runs forever and read as "no evidence" rather than "no sensor".
--
-- Rows rather than a JSON column, exactly as `run_capabilities` (0026): the question is per-skill
-- ("which runs loaded release-checklist?"), which wants an index, and a JSON column would put the
-- parse in every reader. The row is a record of what was RESOLVED at that run's compile, so a
-- later edit to a skill must not rewrite which runs saw which version of it.
CREATE TABLE IF NOT EXISTS run_skills (
  run_id  TEXT NOT NULL,
  skill   TEXT NOT NULL,
  dept    TEXT,
  PRIMARY KEY (run_id, skill)
);
CREATE INDEX IF NOT EXISTS idx_run_skills_skill ON run_skills(skill);
CREATE INDEX IF NOT EXISTS idx_run_skills_dept ON run_skills(dept);