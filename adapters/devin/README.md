# Holon adapter for Devin

Thin descriptor registering Devin for `holon harness status` probing and `AGENTS.md` shim
generation (`holon harness install-shims`). No credentials are read during probing.

| Field | Value |
|---|---|
| Binary | `devin` |
| Instruction file | `AGENTS.md` (points to `holon brief --auto-detect-cwd .`) |
| Memory isolation | `true` |
| Status | active descriptor |

## Token Usage

No `usage_line` regex is configured on this thin descriptor; runs record no parsed tokens, so
`[budget] tokens_per_run` and `cost_per_run` cannot bind on this driver.
