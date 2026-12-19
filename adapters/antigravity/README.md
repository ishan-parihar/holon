# Holon adapter for Antigravity

Active descriptor for `holon harness status` and multi-harness execution (`agy` CLI,
verified live as `agy 1.6.1`).

| Field | Value |
|---|---|
| Binary | `agy` |
| Instruction file | `AGENTS.md` (points to `holon brief --auto-detect-cwd .`) |
| Memory isolation | `true` |
| Status | active (`dormant = false`) |

## Token Usage

No `usage_line` regex is configured yet on this descriptor; runs record no parsed tokens, so
`[budget] tokens_per_run` and `cost_per_run` cannot bind on this driver.
