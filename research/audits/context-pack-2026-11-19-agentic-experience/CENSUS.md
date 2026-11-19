# The execution-layer census — the review's instrument, run

The agentic-experience review asked (§3, L7): *is `holon/execution/` one module split N ways, 21
that should be ~4, or sparse acyclic leaves that are valid seams?* Directory counts cannot tell;
this is the measurement that can. `census_execution.py` (kept here, stdlib-only, re-runnable)
computes per-module fan-in/fan-out, strongly connected components (Tarjan), and co-change frequency
from the last 200 commits touching `holon/execution/`.

## The answer: sparse acyclic leaves around one hub — valid seams, not fragmentation

| measure | value | reading |
|---|---|---|
| modules | 21 | |
| module-scope edges between them | **13** | sparse: a 21-node graph with 13 edges is mostly isolated leaves |
| nontrivial SCCs | **0** | the graph is a **DAG** — no cycles, no "one module split N ways" pathology |
| fan-out top | service 5, schedules 2, drivers 2, then 1s | one hub, thin spokes |
| fan-in top | schedules 2, cron 2, work 2, briefs 2, then 1s | nothing is a universal dependency |
| co-change top | service~work 14, isolation~service 11, schedules~service 6, briefs~service 5, service~ventures 5 | `service.py` is the hub everything changes with — the coordinator a kernel should have |

**The fragmentation hypothesis is refuted for the execution layer.** The review's merge/split
question resolves to *valid seams*: 21 modules, 13 edges, no SCCs. The two co-change pairs that
always move together (`service~work` 14, `isolation~service` 11) are already distinct concerns —
the kernel's rules, the work graph, the trust boundary — and merging any pair would fuse a
coordinator with a mechanism, which is the opposite of the design.

**Where fragmentation actually lived** was the prose, not the code: the map in AGENTS.md listed 13
modules while the tree carried 21 (closed in A1/`611c552`). The structural question the review
could not settle is settled: the tree is acyclic; the doc was the drifted thing.

## Reproduce

```
python3 research/audits/context-pack-2026-11-19-agentic-experience/census_execution.py
```

Population: `holon/execution/*.py` minus `__init__`, at HEAD. Co-change: last 200 commits touching
`holon/execution/`. Excluded: `holon/vendor/`, `__pycache__`.
