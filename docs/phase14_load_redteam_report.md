# Phase 14 — Operational Load Red-Team & Scalability Report

Branch `arch/phase14-load-redteam` (from `arch/phase13b-dag-objectives` @ `2e35516`).
Harness: `tests/test_phase14_load_redteam.py` — 6 scenarios, all sandboxes under
`tempfile.TemporaryDirectory()`; live `~/holon` touched read-only only.

## Scorecard

| # | Scenario | Result | Key measurements |
|---|----------|--------|------------------|
| S1 | Multi-shard WAL stress + fault isolation | PASS | 8 shards × 4 threads × 60 ops (240 work ops + 48 memory.db ops), ~8.3s wall; **0** malformed/locked errors on healthy shards; `PRAGMA quick_check == ok` on all 9 DBs; corrupt `trading-ops.db` → `KernelPool` excluded it, fired `db_corrupt_alarm`, other 7 shards ticked 100% |
| S2 | 1,000-failure autoimmune storm + 60/25/15 | PASS | 1,000 `record_failure` calls → **5** `immune_incidents` rows (`hit_count=200` each), **0** raw `Incident:` tasks; 2 cross-venture clusters detected; `quiet_until` 6h → 12h exponential; 20-slot dispatch under 1,040-item backlog → exactly **12 operational / 3 evolution / 5 immune** |
| S3 | 8-vector adversarial bypass battery | PASS | **8/8 denied fail-closed**: unsigned draft clause, `entry_sha256` drift, expired clause, `spend_usd>0`, rate-limit (12 concurrent → exactly 3 ALLOW / 9 RATE_LIMIT), hod/emp board-action escalation ×5, undeclared `cap invoke` external side-effect (blocked + hash-chained `contract_denied` event + deduped `board_gate_requests` hit_count=2, execute_fn never ran), path traversal ×3; HOOK_UNAVAILABLE also fail-closed |
| S4 | Evolution burst / cooldown / crystallize / kernel-mutate | PASS | 30 ops → 6 due triggers → cycle enqueues exactly 6 (stage-inclusive count corrected to 6 work rows); re-cycle dedupes to 0; 15-min cooldown blocks re-trigger; +16min → 6 due; 5 emp reviews → hod cascade due; crystallize replay pass→`lane="script"`+`requires_permit_resign`, mismatch→rejected, rollback→`lane="agent"`; kernel-mutate: protected-gate tamper, import cycle, PEP 701 nested-quote, failing test all rejected; valid mutation promoted with `pre-evo-m-ok` tag; post-swap SLO drop → watchdog forward-commit rollback |
| S5 | 2,500-node DAG + E310/E315 | PASS | 2,500 nodes / 10,103 edges (8 repos, diamond fan-outs, depth-100 chain, 4-node cross-repo cycle): build **12ms**, critical_path **15ms** (len 105), top_bottlenecks **201ms**, compute_attainment **7ms**, impact_of **<1ms**, dag_findings **1,262ms** — **total ≈1.5s** (budget 5.0s), 0 RecursionError; `DAG_CYCLE` + `DAG_DEPTH_EXCEEDED` deterministic; planted `.env`+`leak.secret.json` → E310 hits, `repo_status`/`sync_repo` blocked, `board._refuse_sensitive` E315, `genome compile` E315 — **zero canary bytes** in any output |
| S6 | Live `~/holon` read-only probe | PASS | graph validate/dag/critical-path ≈0.29s each; permit audit 0.28s; evolve status 0.29s; brief 0.41s; brief hod/trading-ops 0.39s; plugin/cap list ≈0.40s; web console :8733 → **401** in 0.02s; `quick_check=ok` on holding.db, memory.db, telemetry.db + 6 venture + 1 service shards; `holon.service`/`holon-broker.service`/`holon-web-console.service` active; `janitor scan` **14.6s** (was 66.2s — see F2) |

## Real defects found & fixed under stress

- **F1 — Fresh-database migration race (`holon/core/db.py`).** Two openers of the
  same brand-new shard DB both probed "zero tables", both ran `migrate`, and the
  second died on `table departments already exists` (each file's `done` check is a
  snapshot taken before that file's own `BEGIN IMMEDIATE`). A second window then
  surfaced `SchemaBehind` when a peer saw the half-applied schema mid-flight, and
  `PRAGMA journal_mode=WAL` could return `database is locked` without waiting.
  Fix: `<db>.migrate.lock` file mutex (`O_EXCL`, 30s deadline, 300s stale-break)
  around the whole migrate; `init_or_check`'s probe+migrate decision moved inside
  the lock; `busy_timeout` armed before `journal_mode=WAL` plus a bounded retry on
  the mode switch. Verified: 32 racing first-open kernels, 0 errors.
- **F2 — `janitor scan` quadratic harness re-discovery (`holon/planes/platform/janitor.py`).**
  `_is_protected` → `_protected_filenames` → `secondary_instruction_files`
  re-parsed every `adapters/*/driver.toml` **once per walked path** — 20,187
  `tomllib.loads` calls, 48.2s of a 66.2s live scan. Fix: per-process memo,
  reset at each `scan_workspace` entry (adapter set is distribution-static).
  Live scan now **14.6s with byte-identical findings** (75 findings / 9 repos).

Test-side corrections (not product defects): evolution task counts must filter
`stage IS NULL` (stage rows inherit `task_class`); DAG edge endpoints must use
each node's real `{ns}:{id}` qid (OB numbering → repo mapping); a mid-flight DB
overwrite can be healed by the closing WAL checkpoint, so S1 re-corrupts after
all connections close; `.env` needs `git add -f` under global gitignores.

## Remaining known limits & scale ceilings

- `dag_findings` dominates the DAG pipeline (1.26s of ~1.5s at 2,500 nodes /
  10k edges, emitting 4,671 findings). Ceiling: ~10k-node federated graphs stay
  under the 5s budget; beyond that, gap-analysis cost grows ~linearly with
  findings×checks — candidate for incremental/linted caching, not blocking.
- `top_bottlenecks` exact bitset DP is 201ms at 2,500 nodes; memory is
  O(components × node-bitset) — fine to ~50k nodes, revisit beyond.
- `janitor scan` remains ~15s on the live estate (secret-regex over every text
  file is inherent I/O); cadence-bound, not interactive — do not put it on a
  hot path without a `repo_filter`.
- `.migrate.lock` is per-host filesystem semantics; stale-break at 300s assumes
  migrations complete in seconds (they do — 48 files <2s). NFS homes would need
  the same test re-run.
- Contract rate limiting serializes on `BEGIN IMMEDIATE` per call — correct
  under concurrency (12 racers → exactly 3 allows) but throughput-capped at
  ~one check per commit; fine for clause volumes, noted for bulk callers.
- Immune `hit_count`/`evidence_samples_json` grow unboundedly per cause_hash;
  samples are append-capped internally, `hit_count` is a counter — no action.

## W401 Chair review summary (6 lines — do NOT stamp without review)

1. Phase 14 stress suite green: 6/6 scenarios, all defects fixed in-tree.
2. Fixed a real first-boot migration race (`db.migrate.lock`) — multi-service
   simultaneous open of a fresh shard no longer crashes or false-refuses.
3. Fixed `janitor scan` 4.5× slowdown (66s→15s live) via adapter-TOML memoization.
4. DAG engine holds 2,500 nodes/10k edges in ~1.5s; ceiling ~10k nodes documented.
5. Adversarial battery 8/8 fail-closed; immune storm dedupes 1,000→5 rows;
   60/25/15 quota exact under backlog; evolution cooldown/crystallize/rollback sound.
6. Recommend merge `arch/phase14-load-redteam` → `main` as `v2.3.0-battle-tested`
   after Chair W401 review of `docs/ARCHITECTURE.md` + `docs/TOOLS.md`.
