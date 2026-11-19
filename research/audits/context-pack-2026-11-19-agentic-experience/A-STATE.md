# A-STATE — what the Holon kernel is, and its unit tree

Holon is an agentic-organisation runtime: a kernel that runs departments of agents as a
work graph, with a Chair (the operator) above them. This pack audits the KERNEL
architecture, not one department.

**The loop.** Work flows research → shape → plan → approve → execute → verify → retro.
`holon/core/vocab.py` owns every enumeration; `holon/core/contract.py` owns the result
shape per stage and generates the validators and schemas. `holon/execution/work.py` is
the ONLY writer of tasks, task_needs, outputs and runs.

**The kernel's parts** (from the repository's own map):
- `holon/core/{vocab,contract,db,ids,paths}.py` — vocabulary, contract, SQLite with
  checksum migrations and a hash-chained audit trail, ids, instance paths.
- `holon/execution/{work,org,bylaws,autonomy,service,security,briefs,drivers,grading,
  schedules,staleness,cron,isolation}.py` — the work graph, departments and authority,
  bylaws, autonomy policy, the service kernel, the Chair and employee keys, the harness
  contract and scheduling, the trust boundary (agents run as a separate UID through a
  broker).
- `holon/capabilities/{memory,context,skills,playbooks,decisions}.py` — memory (only
  writer of memory.db), context bundles, the skills library, versioned department skills,
  the decision-model client.
- `holon/integrity/{lint,doctor,conformance,backup}.py` — the rubric, live-state checks,
  adapter conformance, backup and restore.
- `holon/mcp.py` — the organisation as MCP tools.

**Two stacks, never one.** Stack A is this kernel and its overlay. Stack B is the
operator's production venture runtime (Paperclip, ZeroClaw, the Hermes organism, the
VPS). They share vocabulary and nothing else.

**Measured scale** (this repository, 2026-11-19):
- 32 units and 64 services in the bylaws (`holon bylaws sync` → "32 units, 64 services").
- 20 open register items in `TODO.md` (genome wake: "REGISTER 20 open").
- 15 loops registered in `holon/execution/schedules.py::triggers()`
  (measured 2026-11-19, by the round-2-aos reviewer; re-derive with
  `python3 -c "from holon.execution import schedules; print(len(schedules.triggers()))"`).
- The kernel's own test suite is run by CI on Python 3.11 and 3.13.

**OFF-PACK, deliberately** (rule 10 — the pack is posted to a third-party model):
- `docs/STATUS.md` — the operator's own deployment notes and standing decisions.
- `adapters/deepseek-harness/home/.env` — credentials.
- `organism/` and the venture runtime — stack B, a different system.
- `docs/design/` records that carry operator context; only scrubbed records are packed.
