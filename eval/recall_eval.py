#!/usr/bin/env python3
"""Does hybrid ranking beat bm25 alone on THIS organization's memory?

Holon ranked one stream until 2026-11-17: `bm25(items_fts) LIMIT ?`. memory-wire 0.10 fuses two
with Reciprocal Rank Fusion and ships constants it measured (`RRF_K` 60, overlap weight 0.25,
`eval/SWEEP_FUSION.md`). Adopting a measured configuration is not the same as measuring it here:
this script is the measurement, because a borrowed constant is a hypothesis until the local corpus
agrees.

**The golden set is a proxy, and its bias is the first thing to read.** There is no hand-labelled
relevance data in a Holon instance. What exists is `items.uses`, incremented by `mark_used` when an
item reaches a brief — so "this item was used for this work" is a real judgement the organization
made, and it is the best ground truth available without inventing one. Two biases follow, and they
run in opposite directions:

  * *Selection bias* — only items that were surfaced can have been used, so the set under-represents
    the memory that never reaches a brief. That is the M-5 problem, not a ranking problem.
  * *Popularity bias* — an item used by many works appears in many queries' expected sets, which
    flatters any ranker that surfaces incumbents. `uses`-aware ranking would score well here for the
    wrong reason.

So read the output as a comparison between two rankers on one corpus, not as an absolute quality
figure. A delta is meaningful; a level is not.

Usage:
    python3 eval/recall_eval.py --memory <memory.db> --work <work.db>
    python3 eval/recall_eval.py --memory ... --work ... --json
    python3 eval/recall_eval.py --memory ... --work ... --limit 200

Exit code is 0 whenever the evaluation ran: this is a report, not a gate. A gate on a live corpus
goes red when the corpus changes, which teaches the reader to skim it; the deterministic half of
this lives in `tests/test_core.py` against a fixed fixture.
"""

from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from holon.capabilities.memory import Memory  # noqa: E402
from holon.core.db import connect  # noqa: E402

CUTS = (1, 5, 10)


def task_scopes(wconn: sqlite3.Connection, dept_id: str | None, project_ref: str | None) -> list[str]:
    """The scopes a brief for this task would search, mirroring `context.compile_context`.

    This matters more than any other line in the file. The brief searches the employee's own scope,
    the department's and `org` — not the whole corpus — so evaluating an unscoped query measures a
    retrieval the organization never performs, against a field five times larger, and every ranker
    scores near zero. The first version of this script did exactly that and reported R@1 = 0.0.
    """
    scopes = []
    if project_ref:
        scopes.append(project_ref)
    if dept_id:
        r = wconn.execute("SELECT slug FROM departments WHERE id=?", (dept_id,)).fetchone()
        if r:
            scopes.append(f"dept:{r[0]}")
    scopes.append("org")
    return list(dict.fromkeys(scopes))


def golden_set(memory, mconn: sqlite3.Connection, wconn: sqlite3.Connection,
               min_items: int = 2) -> tuple[list[tuple[str, str, list[str], list[str]]], str]:
    """`(queries, basis)` — the relevance set, and which of the two available bases built it.

    **Preferred basis: `usage_log` (migration 0007).** One row per (item, reader), so the query is
    the title and intent of the run that actually READ the item. That is real ground truth: the
    organization's own judgement about what was relevant to a piece of work.

    **Fallback basis: `items.provenance` + `items.uses`.** The run that WROTE the item, attributed
    with the counter any later run may have raised. It is wrong in a specific way — an item
    consolidated by a research stage is judged by whichever later stage read it, and nothing
    recorded that edge — so it is a proxy and is labelled as one everywhere it is reported.
    A database migrated before 0007 has no usage_log rows and lands here.

    `min_items=2` because a single expected item cannot distinguish two orderings: every ranker
    that finds it scores 1.0. Two or more is where ranking starts to mean something.
    """
    has_usage = mconn.execute(
        "SELECT 1 FROM sqlite_master WHERE name='usage_log'").fetchone() is not None
    if has_usage and mconn.execute("SELECT count(*) FROM usage_log").fetchone()[0]:
        used: dict[str, list[str]] = {}
        for row in memory.usage_edges():
            used.setdefault(row["run_id"], []).append(row["item_id"])
        basis = "usage_log (the run that read the item)"
    else:
        used = {}
        runs = {r[0]: r[1] for r in wconn.execute("SELECT id, task_id FROM runs")}
        for provenance, item_id in mconn.execute(
                "SELECT provenance, id FROM items WHERE superseded_by IS NULL AND uses > 0"
                " AND provenance LIKE 'work:%'"):
            task_id = runs.get(provenance.split(":", 1)[1])
            if task_id:
                used.setdefault(task_id, []).append(item_id)
        basis = ("items.provenance PROXY (the run that wrote the item; usage_log has no rows "
                 "-- migrate to 0007 and read again)")
    out = []
    for key, expected in used.items():
        if len(set(expected)) < min_items:
            continue
        # The two bases do not key the same way, and conflating them is why the first run of this
        # script reported R@1 = 0.0 for both rankers. On `usage_log` the key is a RUN id, so the
        # query must reach its task through `runs`. On the proxy basis it is already a task id.
        if basis.startswith("usage_log"):
            row = wconn.execute(
                "SELECT w.title, w.intent, w.dept_id, w.project_ref FROM runs r JOIN tasks w ON w.id=r.task_id"
                " WHERE r.id=?", (key,)).fetchone()
        else:
            row = wconn.execute("SELECT title, intent, dept_id, project_ref FROM tasks WHERE id=?",
                                (key,)).fetchone()
        if not row:
            continue
        out.append((f"{row[0] or ''} {row[1] or ''}".strip(), key,
                    sorted(set(expected)), task_scopes(wconn, row[2], row[3])))
    return out, basis


def rank_metrics(ranked: list[str], expected: list[str]) -> dict:
    """R@k, NDCG@10 and MRR for one query, against a set of relevant ids."""
    want = set(expected)
    hits = [1 if rid in want else 0 for rid in ranked]
    out: dict = {"rr": 0.0, "ndcg": 0.0, "found": 0}
    for i, hit in enumerate(hits, 1):
        if hit:
            out["rr"] = 1.0 / i
            out["found"] += 1
            break
    for k in CUTS:
        out[f"r@{k}"] = (sum(hits[:k]) / len(want)) if want else 0.0
    dcg = sum(h / math.log2(i + 1) for i, h in enumerate(hits[:10], 1))
    ideal = sum(1 / math.log2(i + 1) for i in range(1, min(len(want), 10) + 1))
    out["ndcg"] = (dcg / ideal) if ideal else 0.0
    return out


def evaluate(memory: Memory, queries: list[tuple[str, str, list[str], list[str]]]) -> dict:
    """Run every query through both rankers and aggregate. `fuse=False` is the pre-2026-11-17 path."""
    per = {"bm25": [], "fused": []}
    for text, _task_id, expected, scopes in queries:
        row = {}
        for name, fuse in (("bm25", False), ("fused", True)):
            ranked = [i["id"] for i in memory.search(text, scopes=scopes, limit=10, fuse=fuse)]
            m = rank_metrics(ranked, expected)
            row[name] = m
            per[name].append(m)
        row["up"] = row["fused"]["rr"] > row["bm25"]["rr"]
        row["down"] = row["fused"]["rr"] < row["bm25"]["rr"]
        per.setdefault("pairs", []).append(row)
    out: dict = {"queries": len(queries)}
    for name in ("bm25", "fused"):
        rows = per[name]
        if not rows:
            continue
        out[name] = {k: round(sum(r[k] for r in rows) / len(rows), 4)
                     for k in ("r@1", "r@5", "r@10", "ndcg", "rr")}
    pairs = per.get("pairs", [])
    out["delta_rr"] = round(out.get("fused", {}).get("rr", 0) - out.get("bm25", {}).get("rr", 0), 4)
    out["up"], out["down"] = sum(1 for p in pairs if p["up"]), sum(1 for p in pairs if p["down"])
    out["ties"] = len(pairs) - out["up"] - out["down"]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--memory", required=True, help="path to memory.db")
    ap.add_argument("--work", required=True, help="path to the work graph db (runs, tasks)")
    ap.add_argument("--limit", type=int, default=0, help="evaluate only the first N queries (0 = all)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args(argv)

    mconn = connect(Path(args.memory), readonly=True)
    wconn = connect(Path(args.work), readonly=True)
    memory = Memory(mconn)
    queries, basis = golden_set(memory, mconn, wconn)
    if args.limit:
        queries = queries[: args.limit]
    if not queries:
        print("no task has two or more used memory items: nothing to rank", file=sys.stderr)
        return 0
    result = evaluate(memory, queries)
    result["basis"] = basis
    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    print(f"queries: {result['queries']}")
    print(f"basis:   {basis}")
    print(f"{'ranker':8s} {'R@1':>7s} {'R@5':>7s} {'R@10':>7s} {'NDCG@10':>9s} {'MRR':>7s}")
    for name in ("bm25", "fused"):
        if name in result:
            r = result[name]
            print(f"{name:8s} {r['r@1']:7.4f} {r['r@5']:7.4f} {r['r@10']:7.4f} "
                  f"{r['ndcg']:9.4f} {r['rr']:7.4f}")
    print(f"\ndelta MRR {result['delta_rr']:+.4f}   up {result['up']} / down {result['down']}"
          f" / tied {result['ties']}")
    print("read this as a comparison on one corpus, not a level: see this file's docstring on bias")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())