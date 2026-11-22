# D — evidence, with class, population and basis

| figure | class | population | basis | owner |
|---|---|---|---|---|
| **229** lint findings (6 errors, 223 warnings) | `[LIVE]` | `holon lint --strict` on a scratch `$HOLON_HOME` at `783a5b4` | whole distribution, strict | this round's `lint.txt` |
| **113** `record.status`, **75** `scrub.home`, **27** `record.topic`, **11** `genome.*` | `[LIVE]` | same run, grouped by rule | same | same |
| **21** files carry `/home/ishanp/` under `docs/design/` | `[LIVE]` | `grep -rl` over the tree | authored surface | this round |
| **5** errors at pristine HEAD (1 `ad.bound`, 4 `genome.E510`) | `[LIVE]` | `git archive HEAD` in a temp dir | HEAD, not the working tree | this round |
| **+1** `bind.config` in the working tree, absent at HEAD | `[LIVE]` | same comparison | diff of the two error sets | this round |
| **113** records with no `status:` of **138** total | `[LIVE]` | `docs/design/*.md` | whole corpus | this round |
| **8** records with a wrong status value (4 `active`, 1 each `review`/`ratified`/`proposal`/`canonical`) | `[LIVE]` | the `record.status` findings | whole corpus | this round |
| **59** of 134 → **105** of 138 records with no status | `[LIVE]` | earlier §15 measure vs today | whole corpus, different HEAD | this round |
| `doctor.run` **2.9 s** fresh / **20.9 s** live | `[LIVE]` | one call each | wall clock | this round |
| `lint.run` **7.4 s** fresh / **14.0 s** live | `[LIVE]` | one call each | wall clock | this round |
| `api.telegram.org` `getMe` **20.6 s** → `HTTPError` | `[LIVE]` | one call from this host | wall clock | this round |
| `dry` **2.3 s** of an **8.2 s** lint; five packs = **96 %** | `[LIVE]` | 24 packs timed individually, fresh instance | per-pack wall clock | this round |
| **0** errors that are a kernel defect | `[LIVE]` | the 6 errors, each attributed | git authorship + pristine-HEAD diff | this round |
| queue depth at the five chokepoints | `[UNCONFIRMED]` | — | the arbiter's denominator **cannot be produced from this repository**: `work.db` here is 8 KB with zero tables, and borrowing from the venture runtime would violate law 10 | §14 |
| the suite's total runtime | `[UNCONFIRMED]` | 110 test files | a per-module timing was started and has not returned | this round |

**Corrections to earlier rounds, kept because a deleted wrong number gets re-derived.** §15.4 said
`doctor` 21.3 s + `lint` 15.6 s was the heartbeat cost; §16.10 replaced it with 2.9 s + 7.4 s on a fresh
instance; this round finds the live figure is 20.9 s + 14.0 s and the **cause is one 20.6 s HTTPS call**,
not computation. All three were measured; only the last names a mechanism.
