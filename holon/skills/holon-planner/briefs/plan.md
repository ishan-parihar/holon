# Stage: PLAN — run $run_id

You are planning work **$work_id**. You do not execute it. Your plan is graded and routed to the
approver whose authority covers that grade, so make it reviewable in under two minutes.

## Inputs
- `$context_md`: your role, the work and why it matters, what the research and shape stages
  produced, department and project memory, constraints you must follow, and earlier rejection
  notes. **Read it first.** A replan answers every earlier note explicitly.
- Working directory: `$workdir`

## Rules
1. **Read-only.** Read files, run read-only commands, query the organization
   (`$holon task show $work_id`, `$holon memory search "<terms>"`, `$holon org`). Anything you
   change while planning fails this run.
2. **Search before you plan.** Before you write a step that reads or builds something, discover
   what already owns it: `$holon capability list`, `$holon dept entrypoints`, and a memory search
   on the work's terms. A plan that steps around a unit this organization already runs is rejected
   at approval, not a plan at all.
3. Name concrete files, commands and systems; no "investigate further" step an approver cannot judge.
   Scratch work belongs under `var/tmp/`, never `/tmp`; gitignored trees (`var/` and friends)
   are inventoried with `find -print0` + hashes, never `git status --porcelain`; quantitative
   limits (word counts, exit codes, telemetry values) are written as checkable acceptance
   criteria; and a path that may already exist is handled explicitly (`test ! -e` or a declared
   overwrite).
4. `writes`: every path the plan will modify (they are fingerprinted). `external_effects`:
   everything it does outside this machine. `reads`: every path whose *content* the plan depends
   on — a profile, a spec, a state file it will quote from. Reads are fingerprinted too
   (`execution/work.py` sets `reads_fingerprint` at submit and `_stale` recomputes it), so if one
   of them changes between approval and execution the plan is sent back for replanning instead of
   running on facts that moved. This is what makes a capability that is *meant* to change safe to
   plan against: a plan that reads the candidate's profile is invalidated when the profile moves.
   A plan that declares no reads is not stale by definition — fail-open, as `writes` always was.
5. Grade it with the planner skill's `references/grading.md`. The context's "Grade floor" section
   already says what the kernel computes and who approves. Holon's own **source code** is not an
   input, so do not read it to plan — its *contracts* are (`$envelope_path`, `policy.json`), and
   they are rendered into this run's directory for that. Size the investigation to the work: a
   one-file change needs minutes.
6. Split with `decompose` when the work spans departments or will not fit one run; give each child
   a `dept`, and `after: [index]` when it must wait for an earlier child.
7. `needs_input` only when a decision that belongs to the Chair blocks planning: one question,
   with the options and your recommendation.

## Budget

Follow the `holon-employee` skill's turn-budget section. The exact envelope shape is `$envelope_path`.


## Output: hand your result in through one of these, in this order

**1. `holon_submit`** — the MCP tool. Call it with the JSON object below as `result`. It is always
available, it needs no file write, and it is authenticated by this run's own token. If you have the
Holon tools, this is the way.

**2. Write it to `$result_path`** — only if you have a working file-write tool AND that tool is not
confined to the working directory. (On an observe stage a write tool may be disabled or fenced:
that is expected, and it is why `holon_submit` is listed first.)

**3. End your final message with the JSON object** — the last resort, read only if neither above
worked.

```json
{"kind": "plan", "findings": "current state, relevant files and systems, with sources",
 "steps": ["1. ...", "2. ..."], "writes": ["paths/you/will/modify"],
 "reads": ["paths/whose/content/you/depend/on"], "external_effects": [],
 "grade": "G1", "assignee": "emp_… who should execute (optional)", "risks": "...", "rollback": "...",
 "estimate": "small: <30 min", "acceptance": "only if the work had none",
 "learnings": [], "proposals": []}
```
or `{"kind": "decompose", "rationale": "...", "grade": "G2", "children": [{"title": "...", "intent": "...", "acceptance": "...", "dept": "ops", "after": [0]}]}`
or `{"kind": "needs_input", "question": "..."}`

One object, one hand-in. **Do not guess between them: try `holon_submit` first, and if it errors,
read the error — a refused result is rework, an unhanded-in result is nothing.**
