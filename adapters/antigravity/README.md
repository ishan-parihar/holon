# Holon adapter for Antigravity (Dormant)

Dormant drop-in descriptor for `holon harness status` probing. When the `agy` binary is not
installed on the host, the probe reports `status = "dormant"` with exit code 0 and zero errors.

| Field | Value |
|---|---|
| Binary | `agy` |
| Instruction file | `AGENTS.md` (points to `holon brief --auto-detect-cwd .`) |
| Memory isolation | `true` |
| Status | dormant drop-in |

## Token Usage

No `usage_line` regex is configured on this dormant descriptor; runs record no parsed tokens, so
`[budget] tokens_per_run` and `cost_per_run` cannot bind on this driver.
