# Phase 4 notes — Signed external-action contracts, altitude authority & Board gate queue

Phase 4 adds the L3 governance plane (`holon/planes/governance/`) enforcing fail-closed,
HMAC-SHA256-signed external-action contracts (`external_actions.contract.toml`), a pure
4-altitude authority matrix (`board`/`chair`, `ceo`, `hod`, `emp`), a deduplicated SQLite
Board gate queue (`board_gate_requests`), a read-only Process ↔ Contract cross-auditor, and
the `permit` CLI group (subcommands: `status`, `verify`, `audit`, `sign`, `revoke`, `queue`). Existing `[autonomy]` modes (`supervised`, `delegated`,
`autonomous`) stay intact; `contract_scoped` is added as an opt-in preset.

## 1. Key modules (L3 `holon/planes/governance/`)

- `contracts.py` — v1 `external_actions.contract.toml` loader, stdlib TOML serializer,
  `canonical_clause_digest`, constant-time `sign_clause` / `verify_clause_signature`,
  traversal-safe `compute_entry_sha256`, 8-gate fail-closed `verify_external_action`,
  atomic SQLite daily rate limiter (`external_action_usage`, `WAL + synchronous=FULL +
  busy_timeout=30000`), and emergency `revoke_clause` kill-switch.
- `authority.py` — pure deterministic `authorize_action(actor_altitude, action_kind, context)`
  across `board`/`chair`, `ceo`, `hod`, and `emp`.
- `gate_queue.py` — deduplicated `board_gate_requests` queue in `holding.db` (multi-repo)
  or `var/db/holding.db`; repeated blocks collapse on SHA-256 `fingerprint` into one row with
  incremented `hit_count`. Only `chair`/`board` may call `decide_request`.
- `contract_audit.py` — read-only cross-audit consuming `holon.graph.loader` (L3 → L1,
  keeping `holon/graph/` free of upward imports). Emits `GAP_CONTRACT`, `GAP_CONTRACT_STALE`,
  `GAP_SPEND_POLICY`, and advisory `GAP_OUTBOUND_HEURISTIC` warnings on `internal` scripts.

## 2. Signing key placement (outside Git)

- Never commit or store signing keys inside any venture, service, holding, or plugin repo.
- Default runtime path: `~/.config/holon/chair.key` (mode `0600`), overridable via
  `HOLON_CHAIR_KEY_FILE` or `--key-file <path>`.
- `resolve_chair_key` rejects any key path that resolves inside `repo_root` and fails closed
  (`INVALID_SIGNATURE`) whenever the key is missing, empty, or unreadable.
- Unsigned `"signed_by = 'chair'"` strings are never trusted.

## 3. Contract v1 schema (`external_actions.contract.toml`)

```toml
schema_version = 1
repo = "career-pipeline"
max_spend_usd = 0.0
contract_status = "draft"      # draft | active | suspended

[[clauses]]
id = "EA-001"
name = "Submit vetted remote job applications"
channel = "job_portal_submit"
allowed_processes = ["P-001"]
entry_sha256 = "<sha256-hex>"
max_per_day = 15
max_spend_usd = 0.0
validator_guards = ["G-001"]
rollback_or_kill_switch = "revoke"
status = "active"              # draft | active | revoked | expired
signed_by = "chair"
signed_at = "2026-12-19T00:00:00Z"
expires_at = ""
spend_override_approved = false
signature = "<hmac-sha256-hex>"
```

## 4. Fail-closed verification order

1. `FINANCIAL_SPEND_BLOCKED` — `spend_usd < 0` or `spend_usd > 0` without signed
   `spend_override_approved=true` within both repo and clause `max_spend_usd`.
2. `CONTRACT_MISSING_OR_INACTIVE` — missing/unreadable file or `contract_status != "active"`.
3. `CLAUSE_UNAPPROVED_OR_EXPIRED` — missing clause, `status != "active"`, or expired/invalid `expires_at`.
4. `INVALID_SIGNATURE` — missing/in-repo key or HMAC-SHA256 mismatch (constant-time).
5. `SCOPE_MISMATCH` — channel mismatch or `process_id` not in `allowed_processes`.
6. `PIPELINE_HASH_DRIFT` — empty/missing/traversal entry path or live SHA-256 mismatch.
7. `GUARD_FAILED_OR_MISSING` — any required `validator_guards` entry missing or not `True`.
8. `RATE_LIMIT_EXCEEDED` — daily `max_per_day` exceeded (atomic `BEGIN IMMEDIATE` increment on `ALLOW`).

## 5. Altitude authority matrix

| Altitude | Allowed | Special / Denied |
|---|---|---|
| `board` / `chair` | `objective.{approve,amend_active,retire,create_approved}`, `permit.{sign,revoke}`, `spend.approve`, `adr.waive` | Constitutional authority |
| `ceo` | `venture.{create,retire}`, `service.{create,retire}`, `holding.manage`, `graduation.promote_org`, `permit.revoke` (kill-switch) | `kernel.mutate` → `ALLOW_WITH_GATE` (`requires_constitutional_gate=True`); denied on board actions |
| `hod` | `role.{hire,fire,reassign}`, `adr.{create,amend}`, `guard.{create,amend}`, `process.{create,retire,promote_crystallization}`, `objective.{draft,propose}`, `permit.draft` | Denied on `objective.approve/amend_active/retire`, `permit.{sign,revoke}`, `kernel.mutate`, `spend.approve`, `adr.waive` |
| `emp` | Zero-friction `process.{execute_internal,refactor_owned,write_owned_script,write_owned_prompt,draft_crystallization}` when owned & same venture | `process.execute_external` delegates strictly to `verify_external_action` (queues Board on `DENY`); denied on foreign scopes & higher-altitude actions |

## 6. `board_gate_requests` contract (for Phase 6 `BOARD_PACK.md`)

Columns: `id`, `fingerprint` (UNIQUE SHA-256 over `[repo, action_kind, target_id, process_id, reason_code]`),
`repo`, `action_kind`, `target_id`, `process_id`, `reason_code`, `summary`, `evidence_json`,
`requested_by`, `status` (`pending|approved|deferred|rejected|superseded`), `hit_count`,
`first_seen_at`, `last_seen_at`, `decided_by`, `decided_at`, `decision_note`.

Phase 6 board-pack generators should read `list_requests(db_path, status="pending", readonly=True)`
ordered by `last_seen_at DESC, hit_count DESC` to surface high-frequency blocked actions once.

## 7. CLI surface (the `permit` command group)

Does not collide with existing `holon contract schemas`:

- `holon permit status [--venture <slug> | --all] [--format text|json]` (`any`, read-only, DB-free)
- `holon permit verify --venture <slug> --process <P-xxx> --channel <ch> [--spend <amt>] [--entry <rel>] [--guards-json <json>] [--key-file <path>] [--consume] [--enqueue]` (`any`, dry-run & DB-free unless `--consume`/`--enqueue`)
- `holon permit audit [--venture <slug> | --all] [--key-file <path>] [--format text|json] [--strict]` (`any`, read-only, DB-free)
- `holon permit sign --venture <slug> --clause <EA-xxx> [--entry <rel>] [--key-file <path>] [--allow-spend] [--expires-at <iso>]` (`chair`)
- `holon permit revoke --venture <slug> --clause <EA-xxx> --reason <str>` (`chair`; CEO emergency revoke also available via governance API `revoke_clause`)
- `holon permit queue [--status pending|all] [--format text|json]` (`any`, read-only, DB-free)

## 8. `contract_scoped` cutover note

Enable per instance or per department in `holon.toml` under `[autonomy]` (see `docs/BYLAWS.md` §5):
`mode = "contract_scoped"`. Existing `supervised`, `delegated`, and `autonomous` modes remain
unchanged. Before enabling `contract_scoped` on live ventures, sign each active `EA-*` clause
with an out-of-repo Chair key and verify `holon permit audit --all --strict` exits `0`.
