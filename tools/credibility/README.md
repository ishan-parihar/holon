# tools/credibility — the credibility engine

Measure what is already true, and earn the rest. Stdlib only, like everything under
`holon/`. It **reads** the public surfaces; it never writes to any of them — this is an
instrument, not an actor.

The architecture, the six laws and the routine table are in
[`docs/architecture/the-credibility-engine.md`](../../docs/architecture/the-credibility-engine.md).
This file is how to run it.

## Run it

```sh
python3 tools/credibility/measure.py --goal tools/credibility/goal.claude-for-oss.toml \
                                    --out exports/latest \
                                    --repos holon operant switchpost \
                                    --with-evidence
```

| Flag | What it does |
|---|---|
| `--goal` | the goal TOML: criteria, thresholds, applicant. **Operator context — lives in `$HOLON_HOME`.** |
| `--out` | where the three artefacts are written |
| `--repos` | run the readiness pass over these repositories (omit to skip it) |
| `--with-evidence` | list the individual pull requests behind the upstream count |

It writes three files, and the routine diffs the JSON one month to month:

- **`gap-report.md`** — where you stand, how far off, why anything is unmeasured
- **`reviewer-packet.md`** — the same truth as a stranger can check it in ten minutes
- **`ledger.json`** — the machine-readable export

Exit code is always 0 for a *measurement*, including one that found a failing surface: a
reading that found nothing has still done its job, and the finding is in the report. Only
a goal file that does not parse is an error, because that is a defect in the
configuration rather than a result.

## Write a goal

Copy `goal.claude-for-oss.toml`. A criterion names the metric a collector reads and the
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
