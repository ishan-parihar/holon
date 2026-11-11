# tools/credibility — the credibility engine

Measure what is already true, and earn the rest. Stdlib only, like everything under
`holon/`. It **reads** the public surfaces; it never writes to any of them — this is an
instrument, not an actor.

The architecture, the six laws and the routine table are in
[`docs/architecture/the-credibility-engine.md`](../../docs/architecture/the-credibility-engine.md).
This file is how to run it.

## Run it

```sh
python3 tools/credibility/measure.py --goal /path/to/your-goal.toml \
                                    --out exports/latest \
                                    --repos your-flagship another-repo \
                                    --cache-dir data/cache \
                                    --with-evidence
```

| Flag | What it does |
|---|---|
| `--goal` | the goal TOML: criteria, thresholds, applicant. **Operator context — lives in the operator's pool or `$HOLON_HOME`, never in this distribution.** |
| `--out` | where the artefacts are written |
| `--repos` | run the readiness pass over these repositories (omit to skip it) |
| `--with-evidence` | list the individual pull requests behind the upstream count |
| `--gate` | the distribution gate (law 3): exit **2** unless every named repo passes the readiness floor. Run it *first*, separately. |
| `--token-file` | a file whose first line is a GitHub token — the shape a department grants as an `[isolation] reads` path, rather than an environment variable every other script could read |
| `--cache-dir` | where public responses are cached (see *Scale* below) |
| `--max-age-minutes` | the cache's TTL (default 60) |

It writes three files, and the routine diffs the JSON one month to month:

- **`gap-report.md`** — where you stand, how far off, why anything is unmeasured
- **`reviewer-packet.md`** — the same truth as a stranger can check it in ten minutes
- **`ledger.json`** — the machine-readable export
- **`readiness.md` / `readiness.json`** — the readiness matrix (with `--repos`)

Exit code is always 0 for a *measurement*, including one that found a failing surface: a
reading that found nothing has still done its job, and the finding is in the report. Only
a goal file that does not parse is an error, because that is a defect in the
configuration rather than a result.

**`--gate` is the one exception**, and deliberately so: it answers a single question —
may attention be spent on this repository — and its exit code *is* the answer. A lane
that runs it first cannot publish into a repository a stranger cannot act in.

## Scale: three facts that are measured, not assumed

1. **The script lane runs as the agent user**, whose `gh` resolves on PATH and answers
   nothing — it has its own home and no keyring. The transport therefore *detects* an
   authenticated `gh` rather than assuming one, and falls back to `urllib`.
2. **Unauthenticated search allows ~10 requests a minute**, and the readiness pass makes
   ~10 calls per repository. So responses are cached on disk by path+query, and a
   rate-limited surface serves a stale copy rather than being hammered or guessed.
3. **A token is optional but not free**: without one the ceiling is the unauthenticated
   one. Above ~10 repositories a read-only token at `--token-file` is the difference
   between a run and a wall.

## Write a goal

Copy `goal.example.toml`. A criterion names the metric a collector reads and the
threshold the programme states:

```toml
[[criterion]]
id          = "upstream_prs_merged_12mo"
label       = "Pull requests merged into public repositories you do not own, last 12 months"
metric      = "github.prs_merged_external_12mo"
threshold   = 100
window_days = 365
```

Metrics the collectors read today:

| Metric | Reads | Notes |
|---|---|---|
| `github.prs_merged_external_12mo` | GitHub search, `is:merged -user:<owner>` | the engine's centre of gravity; excludes your own merge traffic |
| `github.external_contributors_12mo` | per-repo search, by author identity | not by PR count — five PRs from two people is two |
| `registry.monthly_downloads` | npm / PyPI / crates.io | aggregate across `packages` |
| `github.dependents` | nothing — GitHub publishes no count | a `manual` metric: read it off the public dependents page and record `value` + `evidence_url` |
| `github.stars` | the repo | logged, never optimised for |

## The two rules that keep it honest

**Unmeasured is never zero.** A surface the collectors cannot reach reports `UNMEASURED`
with the reason. A repository with genuinely no external merges reads `0` — that is a
measurement. Only silence is unknown, and the gap report says so out loud:
*"Unmeasured is not a pass."*

**A hand-read number is marked as one.** A `manual` metric keeps its evidence URL and is
stamped `(read by hand)` in the packet, so it never passes itself off as a live API
reading.

## Tests

```sh
python3 -m unittest tests.test_credibility -v
```

Offline, against fakes: the invariant every assertion guards is that a missing reading
can never masquerade as a failing one.
