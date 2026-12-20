"""`adapters/web/api/`: the modular stdlib backend for the Chair dashboard.

Sprint 7: read projections run IN-PROCESS against the shard DBs (`mode=ro`),
the federated graph, `holon.ux` views and the brief v2 compiler — zero
`subprocess.run("holon ...")` on GET hot paths (the subprocess-per-read flaw
`WEB_DASHBOARD_GAPS.md` measured). Mutations route through `actions.py` →
`holon.ux.act` / audited kernel methods only.
"""
