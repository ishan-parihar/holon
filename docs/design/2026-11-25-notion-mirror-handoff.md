---
status: executed
date: 2026-11-25
---

# Handoff — restore the Notion mirror (the LifeOS side)

**For:** the agent taking the Notion/LifeOS work.
**From:** the session that closed the self-healing audit (2026-11-25).
**Status:** diagnosed to a single cause. One UI action, then a restart and a verify.

---

## 1. What is broken

`holon-notion.service` is `failed (start-limit-hit)`. It has been dead since **2026-11-21 09:43**,
after 10,340 restarts. Every pass raised the same error and the unit gave up.

The mirror is the Chair's read-only dashboard: it reads the instance and writes pages into four
Notion databases. It is a **reporting** surface. The canonical interaction surface is the DSH
`holon-native` plugin (`holon_status`, `holon_tasks`, `holon_recall`, `holon_run`), whose operator
mode is read-only; every write goes through `python3 -m holon`. The Chair ruled this on 2026-11-25:
**plugin canonical, Notion as reporting, CLI as the only write path.**

## 2. The cause — one line

**The four databases are NOT shared with the "LifeOS" integration.** Genome Q6 recorded this on
2026-11-24 and it is correct. A first pass at this handoff claimed a read-only share on the
strength of `GET /v1/data_sources/<id>` returning 200; that was wrong and is corrected here.

The decisive test is search, not the object endpoint:

```
POST /v1/search  (filter: data_source)  -> 100 results, NONE mention Holon
POST /v1/data_sources/<holon-id>/query  -> 404  (all four)
GET  /v1/data_sources/<holon-id>        -> 200  (metadata only -- NOT proof of access)
PATCH /v1/data_sources/<holon-id>       -> 404
```

A 200 on the object endpoint is metadata visibility, not access. The mirror dies in
`upgrade_schema()` → `check(repair=True)` → `update_data_source()` on the first PATCH, so it never
gets past startup.

**The act is the share itself** (Connections → LifeOS on each database), not the share level.

## 3. The four resources

| key | data source id | parent database | name |
|---|---|---|---|
| `departments` | `d588b86f-afed-4bf5-89bc-c7e92d7b710f` | `817ca1f7-2c09-4b32-bf48-45ee6e8b5eca` | Holon · Departments |
| `employees` | `8a626a66-42f7-4f97-af6b-4e19c7b770f1` | `b40b0e70-bdc8-436c-9b8b-53294fce2817` | Holon · Employees |
| `work` | `b9d44990-36ef-491f-a758-af514312f84a` | `3df242af-…` | Holon · Work |
| `runs` | `64a121a1-ca45-401c-b5c3-4bd5c3bf9b41` | `e22adecd-…` | Holon · Runs |

Integration: **LifeOS**, bot id `6ca71c87-05d8-4d77-8d38-144b331d0ac1`.
Config: `$HOLON_HOME/adapters/notion/notion.json` (mode 600; the token is a `token_file` pointer,
never inline). Page map: `sync.db` in the same directory.

## 4. The act

In Notion, for each of the four parent databases: **Connections → LifeOS → Can edit**.

Then:

```sh
systemctl --user reset-failed holon-notion.service
systemctl --user start holon-notion.service
sleep 30
systemctl --user is-active holon-notion.service     # want: active
```

## 5. Verify — do not trust the restart

```sh
# the mirror must stay up across two passes, not merely start
systemctl --user show holon-notion.service -p NRestarts --value      # want: 0

# the doctor's own check for this surface
cd ~/Documents/github/my-projects/holon
HOLON_HOME=~/holon python3 -m holon doctor 2>&1 | grep -i notion

# the mirror's schema line should read "matches", not raise
timeout 12 python3 adapters/notion/holon_notion.py serve --port 8787 2>&1 | head -3
```

Pass = `active`, `NRestarts=0`, no `notion.*` finding, and the serve line prints
`schema: matches`.

## 6. Ruled out — do not spend time here

- ~~Re-sharing the pages.~~ **This was the cause** -- see §2. An earlier draft of this file
  ruled it out on a misread 200; do not trust that reasoning.
- **Rotating the token.** The token authenticates fine (`GET /v1/users/me` returns the LifeOS bot).
  The Telegram token is a separate, deferred matter owned by a parallel session.
- **The data source ids being stale.** All four resolve. `reconciled_at` is old (2026-11-06) but
  nothing depends on it for this.
- **Editing the audit's S1 row.** It said "re-share the data source" and was right. The wrong
  turn was a single intermediate claim, corrected in the audit and here.

## 7. If PATCH still 404s after the edit

Then the integration holds the **database** but not the **data source** — Notion's 2025-09-03 API
permissions the data source separately from its parent. Share the data source itself
(`…/data_sources/<id>` → Connections), not only the database, and re-run §5.

If it still fails, capture the `request_id` from the error body and stop: that is a Notion-side
permission state, not something this repo can change.

## 8. What not to touch

- `adapters/notion/holon_notion.py` — the failure is configuration, not code. The traceback is
  correct behaviour: a schema PATCH it cannot make is a real error and it should not be swallowed.
- The instance database, the heartbeat, the broker. The mirror is downstream of all of them and
  read-only.
- Another session has uncommitted work in `adapters/telegram/`, `holon/mcp.py` and four test files.
  Leave them alone; the operator commits.