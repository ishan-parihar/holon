# Runbook — exact commands, environment traps

| task | command | traps |
|---|---|---|
| refresh the generated zones (counts, indexes, views) | `genome emit` | stale until re-run: a generated zone shows old counts after entity writes, and hand-editing one is E006 |
