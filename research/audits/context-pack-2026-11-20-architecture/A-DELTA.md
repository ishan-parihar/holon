# A — what changed since the last round

The drives round (`d98f580`) asked where the built parts fail to meet. It found four defects in my own
pack and named five joins. Since then:

| change | commit | what it proved |
|---|---|---|
| Branch I's writers get a door | `a3e9a3d` | `manifest.set_expiry` / `set_supersedes` were complete and had **zero callers**; `manifest review` printed the queue they'd have cleared |
| The arbiter gets a decider | `ec56808` | `balance.reading()` had computed four measures since the two-drives work began and **its only caller printed them** |
| A reverted graft teaches | `a16eb84` | `variation.revert_graft` had one caller and fed nothing; now writes a `lesson` |
| `build_cmd` is an argv | `0be1120` | a `;` in a driver file was a second command nobody declared |
| One `_iso`, one file digest, three queries home | `b51fa41`, `dc37181`, `870cc97` | four byte-identical helpers; two meanings under one `_sha`; 4 cross-module SQL literals |
| `dry` stops the quadratic | `8789ab4` | every paragraph vs every other, over a corpus that grows with the docs |

**Four rows were WITHDRAWN on measurement, not deferred:** G3's second half (the join already existed),
G4 (a new top-level package is *unranked*, so it would leave the import-direction guard), O1's
diagnosis (a network timeout, not computation), and X4 (260 helpers, only 2 in 3+ modules — not a
problem).

**And the ownership measurement above is the change that matters most:** at `783a5b4` the lint
produces 229 findings and **zero errors are a kernel defect**.

## The three shapes this session kept finding

1. **Capability with no caller.** `isolation.run` dropped an argv and exited 0. `manifest.set_expiry`
   was complete and unreachable. `balance.reading()` had no reader that acted.
2. **A plan that was wrong about its own subject.** "Five of six exist" above a five-row table.
   "`Work._set` doesn't feed the assay" — it reads `k.metrics()` and always did.
3. **A measurement taken on the wrong surface.** `doctor` 21.3 s (live) vs 2.9 s (fresh); the same
   call measured three times gave 37 s, 10 s and 20.9 s, and the cause is one HTTPS round-trip.
