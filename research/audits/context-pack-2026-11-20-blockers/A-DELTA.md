# A-DELTA — what moved since the rulings round of 2026-11-19

The prior round (`context-pack-2026-11-19-rulings`) answered sixteen rulings. This round asks about the
**blockers**, and it exists because two of that round's load-bearing claims were falsified when the tree
was re-read, and because five changes landed after it. Everything below is a measurement with its owner.

## D1 — two claims in the prior round are wrong

| prior claim | re-derived | verdict |
|---|---|---|
| "five of nine adapter trees have zero test references (`claude-code`, `hermes`, `jcode`, `systemd`, `zeroclaw`)" | by **name**: all nine have test files (`systemd` 10, `jcode` 9, `hermes` 5, `zeroclaw` 3, `claude-code` 2). By **directory path** (`adapters/<name>`): five have zero | **false as stated**; the defensible form is "no test names the adapter directory", which is a much narrower finding |
| "the 2026-11-18 outage class is live; any writable kernel migrates on DB open" — and the fix is to "fail fast on a DB whose schema version is NEWER than the kernel's" | `holon/core/db.py:153` **already raises** `RuntimeError` on unknown migrations: *"this instance was migrated by a newer Holon"* | **the fail-fast half already exists.** What is missing is the explicit step and the pre-migration snapshot |

Both matter to the rulings: the first shrinks R1's residue, the second shrinks R7's cost to the
snapshot-and-step half.

## D2 — R1 is further along than either document says

The prior round concluded "the plan's R1 premise is wrong for isolation.py — the seam is tested". That is
**half right**, and the half it missed was found by writing the test:

  * the **agent → broker → runner** round trip **is** tested, and the test passes:
    `tests/test_isolation.py::Isolated::test_a_harness_runs_through_the_runner_and_hands_its_result_in_through_the_broker`
  * the **kernel → runner** direction had **no test at all** — `grep -rn exec_argv tests/` was empty.
    Writing one found a real defect: the runner handed an argv **list** to `Popen(shell=True)`, which on
    POSIX **disables** the shell, so `argv[0]` ran and the rest was dropped. `[python, script.py]` where
    the script exits 7 returned `(0, "", "")`. Fixed in `isolation.py`; `tests/test_runner_seam_contract.py`
    (7 tests) pins both shapes; ledger row added (`c74941e`).

So R1's residue is now: the broker's far side as a real process, and a second adapter's conformance.

## D3 — R4's law census landed

`research/audits/context-pack-2026-11-19-round1/measure_law_mechanisms.py`, run at `be552e1`:
**9 of 10 laws have a mechanism.** Law 9 (tests first) has none and cannot have one in the kernel — it is
a property of the commit, not the tree. It is now enforced in CI by `tools/tests_first_gate.py`
(`5a3a17f`), with 8 guard tests, mutation-proved twice. Catch rate on the last 40 commits: **2**, both real
(`6d144e5`, `a174952`).

## D4 — the gate, re-priced twice

| measurement | value | owner |
|---|---|---|
| pristine `git archive HEAD` | **1 error, 105 warnings** | this round |
| of which inside `docs/design/` | **93** | this round |
| of which outside | **12** (`genome.W006` ×5, `genome.W014` ×5, two plan-topic pairs) | this round |
| design records with no frontmatter | **58** | this round |
| working tree (with the operator's untracked records) | 1 error, 200 warnings | this round |
| the one error | `ad.bound` on `docs/decisions/AD-006` | this round |

The prior round was told "223 warnings". The number is **105 on a clean checkout**, and 93 of those are
records the universal repo is forbidden to rewrite.

## D5 — the memory store moved

| measure | prior round | now | owner |
|---|---|---|---|
| items | 2,374 | **2,962** | `~/holon/capabilities/memory/memory.db`, read-only |
| never used (`uses=0`) | "1,795 (76 %) never recalled" | **2,285 (77 %)** | same |
| superseded | "43 (1.8 %) retired" | **68 (2.3 %)** | same |

The column is `uses`, not `recall_count` — the prior round's column name does not exist in the schema.

## D6 — the vocabulary fact that gates D1

`holon/core/vocab.py`: `STAGES = ('research','shape','plan','approve','execute','verify','retro','repair')`.
**There is no `variation` member.** The design's verb table routes the Agape→Eros edge to
`task_class='variation'` — a stage that does not exist. Verified this round.

## D7 — what is excluded from this pack

Operator-private state, credentials, and untracked scratch. The nine untracked operator-owned records
under `docs/design/` are excluded by name, as are the peer workstreams currently in flight
(`docs/design/2026-11-18-the-canonical-lifeos-model.md` and its canon, which is a different subject).