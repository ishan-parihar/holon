# D-EVIDENCE — measured, with population, basis and owner

All measured 2026-11-19 in this repository unless a row says otherwise.

| # | figure | population | basis | class | owner |
|---|---|---|---|---|---|
| E1 | 32 units, 64 services | the bylaws | `holon bylaws sync` output | [LIVE] | `holon/bylaws/units/*.toml` |
| E2 | 20 open register items | `TODO.md` | genome register | [LIVE] | `genome wake` |
| E3 | 11 modules in `holon/execution/` | the directory | `ls holon/execution/*.py` minus `__init__` | [LIVE] | the tree |
| E4 | 5 modules in `holon/capabilities/`, 4 in `holon/integrity/` | the directories | same | [LIVE] | the tree |
| E5 | 11 laws | `AGENTS.md` §Laws | count of the numbered list | [LIVE] | `AGENTS.md` |
| E6 | 82 ok / 0 warn / 0 fail | kernel smokes for one department | `holon smoke --dept career-pipeline` | [LIVE] | measured twice, round 8 |
| E7 | 30 / 30 | `holon.toml` checks for that department | run as the agent user | [LIVE] | round 8 |
| E8 | 40 | guard tests in the instance's `tests/` | `pytest tests/test_outbound_gate.py tests/test_kb_write_lock.py tests/test_application_log.py tests/test_bos_shim.py tests/test_resume_figure_truth.py tests/test_shipped_loc_matches_engine.py` | [LIVE] | round 8 |
| E9 | 1,103 ledger rows; 704 failed, 99 submitted-but-unconfirmed | `applications.jsonl` | `status` field | [LIVE] | one department, not the kernel |
| E10 | 3 probes warned for two rounds | unit health probes | `holon smoke` history | [CERT] | design record, round 4 |

## What this evidence does NOT cover

- **No measurement of cross-module coupling.** Nobody has counted how many modules import
  how many others. E3/E4 are directory counts, not dependency counts.
- **No measurement of law-to-mechanism coverage.** Law 7 says every org term binds to a
  mechanism; whether all eleven laws have a *running* mechanism has never been counted.
- **No measurement of loop redundancy.** 15 loops are registered; whether any two do the
  same work is unmeasured.
- **The department figures (E6–E9) are one department**, not the kernel. They are here
  because they are the only end-to-end run anyone has measured.
- **Generated residue is excluded** from every count: no session transcripts, no caches,
  no build output, no generated reports.
