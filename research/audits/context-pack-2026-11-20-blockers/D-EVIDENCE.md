# D-EVIDENCE — every figure, with its class, population, basis and owner path

Classes: `[LIVE]` measured on the tree at `be552e1` this round. `[CERT]` fixed by a committed
artefact. `[PRIOR]` measured in an earlier round and not re-derived here. `[UNCONFIRMED]` no
measurement exists.

## D1 — the gate

| measure | value | class | population | basis | owner |
|---|---|---|---|---|---|
| `holon lint --strict`, pristine archive | 1 error, 105 warnings | `[LIVE]` | `git archive HEAD` | one run | this round |
| warnings inside `docs/design/` | 93 | `[LIVE]` | same | `grep -v` on the rule column | this round |
| warnings outside `docs/design/` | 12 | `[LIVE]` | same | same | this round |
| design records with no frontmatter | 58 | `[LIVE]` | `docs/design/*.md` | `grep -L '^status:'` | this round |
| design records whose `status:` is not in frontmatter position | 76 | `[UNCONFIRMED]` | `docs/design/*.md` | not re-derivable from 58 and 130 | **2026-11-20 review** |
| design records total | 130 | `[LIVE]` | same | `ls` | this round |
| working tree | 1 error, 200 warnings | `[LIVE]` | the checkout | one run | this round |
| the one error | `ad.bound` on `docs/decisions/AD-006` | `[LIVE]` | same | same | this round |

The 105 are `record.status` 76, `scrub.home` 11, `genome.*` 11, `record.topic` 7 on a pristine HEAD. **The 76 is `[UNCONFIRMED]` and the pack cannot re-derive it** (2026-11-20 review): 76 record.status warnings are all placed inside `docs/design/`, but only 58 of 130 design records have no `^status:` line, and 51 carry a capital `^Status:`. The arithmetic of the 105 holds across every split; the 76 does not follow from 58 and 130. Two candidate mechanisms — 18 files whose `status:` is present but not in frontmatter position, or design files outside `docs/design/*.md` — are not separated by anything in this pack.

## D2 — the laws

| measure | value | class | owner |
|---|---|---|---|
| laws with a mechanism | 9 of 10 | `[CERT]` | `research/audits/context-pack-2026-11-19-round1/MEASURED-LAWS.md` |
| laws without one | 1 — law 9, tests first | `[CERT]` | same |
| law 9's mechanism now | `tools/tests_first_gate.py`, in CI | `[CERT]` | `5a3a17f` |
| its guard tests | 8 | `[LIVE]` | `tests/test_tests_first_gate.py` |
| its catch rate | 2 of the last 40 commits (`6d144e5`, `a174952`) | `[LIVE]` | `git log` |
| law 3's database opens | 4, all readonly-capable, 0 blind | `[LIVE]` | `measure_law_mechanisms.py` |

## D3 — the code surface

| measure | value | class | population | basis | owner |
|---|---|---|---|---|---|
| modules in `holon/core/` | 5 (1,447 lines) | `[LIVE]` | authored `.py`, `__init__` excluded | `ls` / `cat` | this round |
| modules in `holon/execution/` | 21 (14,366 lines) | `[LIVE]` | same | same | this round |
| modules in `holon/capabilities/` | 8 (3,193 lines) | `[LIVE]` | same | same | this round |
| modules in `holon/integrity/` | 14 (7,064 lines) | `[LIVE]` | same | same | this round |
| authored total | 26,070 lines | `[LIVE]` | the four layers | sum | this round |
| execution's share | 55.1 % | `[LIVE]` | same | 14,366 / 26,070 | this round |
| `holon/vendor/genome.py` | 8,645 lines, excluded | `[CERT]` | one pinned file | sha256 in `holon/capabilities/kb.py` | this round |
| test files / lines | 103 / 37,912 | `[LIVE]` | `tests/*.py` | `ls` / `cat` | this round |
| lint rules | 58 | `[LIVE]` | `holon/integrity/lint.py` | parsed | this round |
| lint packs | 24 | `[CERT]` | `lint.PACKS` | the tuple | `docs/ARCHITECTURE.md` |

Exclusion named beside the numbers: generated residue (`__pycache__`, build output) is not counted,
and neither are the nine untracked operator-owned records under `docs/design/`.

## D4 — the two drives

| measure | value | class | owner |
|---|---|---|---|
| `evolution_intake_every_min` default | `0` — disarmed | `[CERT]` | `holon/execution/service.py:333` |
| behaviour when 0 | returns `[]` before collecting | `[LIVE]` | `service.py:5149` |
| `balance.py` | `reading()` + `brief()`, gates nothing | `[LIVE]` | `holon/integrity/balance.py:509,539` |
| its callers | one: `cli.py:725-726`, which prints | `[LIVE]` | `holon/cli.py` |
| functions in `variation.py` | 35 | `[LIVE]` | `holon/execution/variation.py` |
| `vocab.STAGES` | 8 members, `repair` present, **`variation` absent** | `[LIVE]` | `holon/core/vocab.py` |

## D5 — the seams

| seam | crossed by a test with the far side's real artifact? | class | owner |
|---|---|---|---|
| agent → broker → runner | **yes** — a real driver through the runner and back through the broker | `[LIVE]` | `tests/test_isolation.py::Isolated::test_a_harness_runs_through_the_runner_and_hands_its_result_in_through_the_broker` |
| kernel → runner | **yes, as of this round** — was empty | `[LIVE]` | `tests/test_runner_seam_contract.py` (7), `c74941e` |
| kernel → broker as a process | no test drives the broker loop in its own process | `[UNCONFIRMED]` | — |
| adapter → kernel | partial: conformance for some adapters | `[LIVE]` | `tests/test_deepseek_harness.py` (16) |
| adapters with no test naming their directory | 5 of 9: `claude-code`, `hermes`, `jcode`, `systemd`, `zeroclaw` | `[LIVE]` | `grep -rl 'adapters/<name>' tests/` |

## D6 — the chokepoints

| chokepoint | what queues behind it | queue depth measured? |
|---|---|---|
| one Chair key per instance | terminal-work replans; failing-check incidents | **no** `[UNCONFIRMED]` |
| one agent UID | every agent-executed process crosses the trust boundary as one identity | **no** `[UNCONFIRMED]` |
| one broker | every organisational read, transition and capability call from an agent | **no** `[UNCONFIRMED]` |
| one heartbeat (`doctor_every_min`) | every live-state check and its incidents | **no** `[UNCONFIRMED]` |
| single-writer SQLite + sequential hash chain (`Work._set`) | every status change across the departments and loops | **no** `[UNCONFIRMED]` |

## D7 — the memory store

| measure | value | class | basis | owner |
|---|---|---|---|---|
| items | 2,962 | `[LIVE]` | `SELECT count(*) FROM items` | `~/holon/capabilities/memory/memory.db`, opened `mode=ro` |
| never used | 2,285 (77 %) | `[LIVE]` | `uses=0 OR uses IS NULL` | same |
| superseded | 68 (2.3 %) | `[LIVE]` | `superseded_by IS NOT NULL` | same |

The column is `uses`. The prior round named it `recall_count`, which does not exist in the schema.

## D8 — what has never been measured

- queue depth at the five chokepoints `[UNCONFIRMED]`
- per-unit invocation and outcome counts `[UNCONFIRMED]`
- whether the 15 scheduled loops overlap or contend `[UNCONFIRMED]`
- the two drives' relative throughput `[UNCONFIRMED]`
- whether a `--strict` gate on authored surfaces alone would be green today `[UNCONFIRMED]`