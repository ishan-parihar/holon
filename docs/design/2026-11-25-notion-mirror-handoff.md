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

**The four data sources are shared with the "LifeOS" integration as read-only. The mirror needs
edit.** Notion answers `GET` with 200 and `PATCH` with 404 for a resource the integration can see
but not change, which is exactly what happens here:

```
GET   /v1/data_sources/8a626a66-…   -> 200   (16 properties, readable)
PATCH /v1/data_sources/8a626a66-…   -> 404   object_not_found
```

The mirror dies in `upgrade_schema()` → `check(repair=True)` → `update_data_source()`, which PATCHes
the schema on every start. So it cannot get past startup.

**Do not re-share the pages.** They are already shared — that is what the 200 proves. The share
*level* is the defect, not the share.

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

- **Re-sharing the pages.** Already shared; the 200 on GET proves it.
- **Rotating the token.** The token authenticates fine (`GET /v1/users/me` returns the LifeOS bot).
  The Telegram token is a separate, deferred matter owned by a parallel session.
- **The data source ids being stale.** All four resolve. `reconciled_at` is old (2026-11-06) but
  nothing depends on it for this.
- **Editing the audit's S1 row.** It said "re-share the data source". That was written before the
  share happened and is corrected in `6a281ea`; the remaining act is the share *level*.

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