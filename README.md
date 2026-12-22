# Holon


- [Page index](docs/PAGE-INDEX.md) — every active doc and the question it owns.

**An agentic operating system that runs as an organization.** Persistent AI employees work in
departments under heads, led by a CEO, governed by a charter and supervised by you, the Chair.
Every piece of work leaves the organization smarter: lessons accumulate in employees, recur
across colleagues, and are promoted into department and company knowledge that every later brief
carries. Authority to approve is earned from verified results and lost on failures.

![Holon architecture](assets/readme/hero.svg)

**60-second start:** `curl -fsSL https://raw.githubusercontent.com/ishan-parihar/holon/main/install.sh | bash` — Python ≥3.11 + SQLite, zero dependencies. Then `holon init`.

[![CI](https://github.com/ishan-parihar/holon/actions/workflows/ci.yml/badge.svg)](https://github.com/ishan-parihar/holon/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
![Dependencies](https://img.shields.io/badge/dependencies-0-success)

## Why an organization, not a task runner

Most agent systems hire anonymous contractors that do a job and vanish; nothing adds up. Holon
employees keep an identity, roles, a manager, a memory and a record, so the organization
compounds: departments get measurably better at their jobs, and the feedback loops between
employees, departments and the company keep evolving how the work itself is done
([docs/INTENT.md](docs/INTENT.md)).

- **Persistent employees, portable bodies.** Identity and memory belong to the organization, so
  an employee can change harness and keep its career.
- **Checked, not trusted.** Every CLI call is authenticated, every result is judged against a
  rubric, every machine-checkable claim is actually checked, and the audit trail is
  hash-chained.
- **Harness-agnostic.** The kernel names no harness (`holon lint` enforces it); bodies plug in
  through adapters.
- **Zero dependencies.** Python ≥ 3.11 standard library and SQLite ≥ 3.35.
- **Self-healing.** Leases, retries and incidents: a stage that keeps failing opens work for the
  IT department; `holon doctor` checks live state on every heartbeat.

## Installation

Requirements: Linux with Python ≥ 3.11 and SQLite ≥ 3.35. Nothing else.

One line (bootstraps the checkout, then hands off to `install.py`):

```sh
curl -fsSL https://raw.githubusercontent.com/ishan-parihar/holon/main/install.sh | bash
```

or from a checkout:

```sh
git clone https://github.com/ishan-parihar/holon && cd holon
python3 install.py        # instance at ~/holon (SQLite + Chair key, 0600), `holon` on PATH
```

`install.py` checks the dependencies, creates or migrates the instance, puts a `holon` launcher
in `--bin-dir` (default `~/bin`), and ends with `holon doctor` and an onboarding runbook: which
adapter to install, whom to hire, how to run and approve your first task. `--systemd
--heartbeat` installs the 2-minute `holon tick` timer (or the `holon.service` supervisor daemon
with `--supervisor`). A pip install also works: `pip install .` then `HOLON_HOME=~/holon holon init`.

## Usage

Give the employees a body — any OpenAI-compatible model endpoint — then hire. Five adapters ship an
installer and they all take the same shape; a sixth (`claude-code`) is driver-only. Here is jcode;
the table below says which is which:

```sh
python3 adapters/jcode/install.py --holon-home ~/holon \
    --base-url http://localhost:8000/v1 --model <model> --api-key-file ~/.config/holon/model.key
holon adapter test jcode          # conformance: a few real runs in a scratch organization

export HOLON_HOME=~/holon
holon hr hire --dept executive --slot ceo --name Ada --title CEO \
     --driver jcode --jd @jd/ceo.md --reason "founding CEO" --status active
# @jd/ceo.md resolves against the working directory first, then $HOLON_HOME -- so a runbook written
# for the instance root works on a machine that has never run Holon
holon dept create it --name "IT" --mission "Keep hosts, tools and credentials healthy" --profile light
holon hr hire --dept it --slot lead --name Bo --title "Head of IT" \
     --driver jcode --jd @jd/head-of-it.md --reason "founding head"
holon task add "Free disk space on the file server" --intent "Get / under 75% used" --dept it
holon schedule add --kind wake --cron "*/10 * * * *" --as <employee-id>
holon tick
```

Work then flows through the pipeline, and you steer it:

```sh
holon status                      # what needs you
holon plan approve <id> --note "…"     # or: holon plan reject <id> --note "what to change"
holon task tree <id>              # the holarchy under a piece of work
holon metrics --dept it           # the feedback loops' sensors
holon lint && holon doctor        # integrity: artifacts and live state
holon help                        # every command, and who may run it
```

```text
work ─► research? ─► shape? ─► plan ─► approve ─► execute ─► verify ─► done
             (bylaws rules decide)      (graded G0–G4, routed to the lowest approver whose
                                         earned authority covers it: head → CEO → Chair)
```

A plan may split work into child work in any department; rework appends `execute#2` / `plan#2`;
failures and repeated rejections queue a retro whose actions become new work.

## Harnesses (the employees' bodies)

Five of the nine ship an installer (`zeroclaw`, `hermes`, `jcode`, `operant`, `deepseek-harness`);
`claude-code`, `codex`, `devin`, and `antigravity` are driver-only adapters. Each installer
takes `--holon-home` and the same model flags, so the runbook above works with any of them by
changing the path and `--driver`.

| Adapter | Harness | Notes |
|---|---|---|
| `adapters/zeroclaw` | [ZeroClaw](https://github.com/zeroclaw-labs/zeroclaw) | sandboxed agent aliases per scope; Holon as native MCP tools |
| `adapters/hermes` | [Hermes](https://github.com/nousresearch/hermes-agent) | one-shot sessions & boardroom-capable; see its README for read-only limits |
| `adapters/jcode` | [jcode](https://github.com/1jehuang/jcode) | about 3 MB per headless session |
| `adapters/operant` | [Operant](https://github.com/ishan-parihar/operant) | Rust harness; `memory_isolated = false` until operant honours per-run memory dir |
| `adapters/claude-code` | Claude Code | driver only; not yet through conformance |
| `adapters/deepseek-harness` | [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) | native bundle (brief, skills, typed submit, policy guard) over an isolated headless profile |
| `adapters/codex` | Codex | driver only; multi-harness shim support |
| `adapters/devin` | Devin | driver only; multi-harness shim support |
| `adapters/antigravity` | Antigravity (`agy`) | driver only; active (`agy 1.6.1`) |

Anything else: copy `holon/execution/drivers/generic-shell.toml` into your instance's
`config/drivers/` and point it at whatever runs one agent turn — or use **pull mode**: any agent
runtime claims work with `holon claim` and hands in results with `holon submit` or the MCP
server (`holon mcp`, run-token authenticated). The full contract for harness authors is
[docs/CONTRACT.md](docs/CONTRACT.md).

## How it works

- **Lanes.** Work runs cheapest-first, and the classifier picks the lane: with no decision model configured, one-off work lands in `full`. A script the kernel runs, one fast session for operation
  work, the full pipeline when it is needed. Each operation has a rubric, and its last verified
  run is its gold standard, shown to the next executor and its judge.
- **Learning loops.** Every stage's learnings consolidate into employee memory; failures and
  metrics open department retros whose actions become work; playbooks (a job's protocol and
  rubric as a versioned skill) refine themselves from evidence after verified runs.
- **Security.** Agents run as their own OS user and reach the organization only through a broker;
  run tokens authenticate every call; the Chair key never reaches a harness; observe stages are
  read-only, enforced by driver posture and fingerprinted workdirs.
- **Operator surfaces.** The Chair's dashboard is the ux command family — `holon ux pulse`,
  `holon ux inbox`, `holon ux dept-scorecard`, `holon ux evolution`, `holon ux trace` — served
  to the web console and both Telegram surfaces from one projection layer (`holon/ux/`). The
  Notion mirror was retired in UX Wave 1.

State lives in the instance, never in this repo:

```text
$HOLON_HOME/
  holon.toml                            configuration (docs/BYLAWS.md §6)
  skills/[@<dept>/]<skill>/             skills tailored for the organization or one department
  bylaws/<profile>.toml                 instance bylaws profiles
  config/drivers/*.toml                 harness drivers (adapters install them)
  execution/runtime/work.db             organization, work graph, runs, outputs, messages, audit trail
  execution/runtime/runs/<run>/         BRIEF.md, brief.json, identity.md, context.md, result.json, driver.log
  capabilities/memory/memory.db         institutional memory
  capabilities/strategy/trajectory.db   goals tree (read-only to the kernel)
  capabilities/logbook/logbook.db       the Chair's logbook (read-only to the kernel)
```

Docs: [INTENT](docs/INTENT.md) · [BYLAWS](docs/BYLAWS.md) (departments, roles, every config key)
· [CONTRACT](docs/CONTRACT.md) (for harness authors) · [ARCHITECTURE](docs/ARCHITECTURE.md) (how
the kernel, the instance and the agents fit together) · [COMMANDS](docs/COMMANDS.md) (every
command, generated from the registry) · [TOOLS](docs/TOOLS.md) (the distribution's own
scripts, and where each is declared — a capability, or one row in this index) ·
[the skills library](holon/skills) ·
[adapter READMEs](adapters/), which record what each real harness does ·
[STATUS](docs/STATUS.md) (the live index: where Holon sits, standing decisions, what is next) ·
the design corpus (kept with the operator instance) (dated records and how to read them) ·
[the register](TODO.md) (what is open, one row per item, with its owner and its evidence) ·
[the archived gaps outline](docs/plans/2026-10-31-remaining-gaps-outline.md) (archived 2026-11-05;
its rows are closed or carried by the register).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). The gates: `python3 -m unittest discover -s tests -t .`
and `python3 -m holon --home "$(mktemp -d)" lint --strict` (Python 3.11 and 3.13 in CI). A
defect found by a real run gets a guard test and a regression-ledger row in the same commit; this
repository stays free of instance and operator specifics (AGENTS.md).

## License

[MIT](LICENSE) © 2026 Ishan Parihar
