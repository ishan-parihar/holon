# E — ownership of every finding, measured

The 229 findings at `783a5b4` are NOT 229 agent tasks. Classified by owner.

| rule | count | who authored the flagged content | verdict |
|---|---|---|---|
| `record.status` | 113 | operator (`lens` / `ishan-parihar`) | **the operator's records.** 8 name a wrong status value (4× `active`, 1× `review`, `ratified`, `proposal`, `canonical`); **105 have no status line at all** |
| `scrub.home` | 75 | operator, **21 distinct files** | **a universal/overlay leak.** AGENTS.md: design records published in the public repo must be scrubbed; these name `/home/ishanp/` |
| `record.topic` | 27 | operator | near-duplicate plans, incl. **3 records answering "what is left"** (`2026-11-08`, `2026-11-19`, `2026-11-20` plans) |
| `genome.W006` | 7 | operator | plan duplication (same class, one instance per pair) |
| `genome.W014` | 5 | operator | **5 asks open 13 days** — the lint's own remediation is "re-ask the operator or withdraw it" |
| `genome.E510` | **4 errors** | operator (`lens`) | 4 initiatives compound onto a `superseded` axis. The remedy lint names is `genome move IN-00N stale --evidence AX-00N` — a **judgement about the operator's own goals** |
| `ad.bound` | **1 error** | the Chair | AD-006 has no binding. AD-007 is the Chair's to ratify |
| `bind.config` | **1 error** | **a peer's uncommitted file** | `[classifier] key_var` is set in the operator's `holon.toml` and read by `capabilities/decisions.py:32`, but is documented in **neither** `docs/BYLAWS.md §6` nor `config.py`. **Absent from pristine HEAD** — the peer introduced it and has not committed |

## What this means

**Every error at HEAD is either the Chair's (AD-006 → AD-007), a peer's uncommitted edit
(`bind.config`), or an operator governance decision (4× `genome.E510`).** Not one is a kernel defect.

## So the architecture question is not "which warning to fix"

It is: **why does a lint that produces 229 findings produce almost none an agent can lawfully close?**

Three structural answers, each a real finding:

1. **The lint knows the content's owner and does not use it.** A warning whose subject line
   could carry `owner=operator|chair|kernel|peer` would let `--strict` stop reporting, as its
   own advisory already suggests, "warnings nobody will read". Today the owner is computable
   from `git log` and is not recorded anywhere, so every consumer re-derives it or ignores it.

2. **Two error classes need a document entry, not a code change.** `bind.config`'s fix is one
   line in `docs/BYLAWS.md §6` — a file no peer has edited. `ad.bound`'s fix is a decision the
   Chair has not made. The lint reports both as though a patch were waiting.

3. **The operator's design records carry no status, and the lint's remedy is 138 one-line
   edits the operator has not authorised.** That is a bulk-edit question, not a code question,
   and it has been outstanding since at least §13.
