---
title: memory-wire as memory infrastructure for Holon — comparison and upgrade decision
date: 2026-11-17
status: proposed
tags: [memory, retrieval, ranking, comparison, adoption, eval]
---

# memory-wire as memory infrastructure for Holon — comparison and upgrade decision

**Question asked:** could `agentic-utility/memory/memory-wire` serve as better memory infrastructure
for the agentic operating system than Holon's own `capabilities/memory.py`?

**Answer:** no as a *substrate*, yes as a *source of two mechanisms* — one of which was adopted and
one of which is adopted but switched off, because measurement here does not support turning it on.
The audit's real yield was a third thing neither surface had: the reason nothing could be measured.

**Coverage.** memory-wire `0.10.0` read at its working tree (Rust, 31,480 lines across 57 modules,
790 MB with its caches, its own git repository). Holon read at `47920f3`. Holon's corpus measured
read-only from the live instance (2,067 live items, 811 runs, 52 tasks with used memory). Single
reader — no subagent studies were dispatched.

---

## 1. What each surface is

| | Holon memory | memory-wire |
|---|---|---|
| **Kind** | a governance substrate inside the kernel | a retrieval service beside it |
| **Storage** | SQLite, 7 tables (0007 adds `usage_log`), FTS5 | SQLite, bank-isolated, FTS5 |
| **Ranking** | bm25, single stream (`LIMIT ?`) | bm25 **+ token overlap**, fused by RRF (k=60, w 1.0/0.25) |
| **Deduplication** | fingerprint + Jaccard ≥ 0.85 supersession, exact-match reinforcement | byte-identical content, `document_id` upsert |
| **Consolidation** | promotion ladder emp → dept → org at Jaccard 0.6 | **none** |
| **Authority** | scope fence on write, steering kinds Chair-only, pinned | none — banks are namespaces with a config block |
| **Provenance** | `provenance` = `work:<run_id>` on every item, plus a `links` graph | `tags` + capture `context` |
| **Forgetting** | `review_by` (0007-era) + `gc` retention windows | opt-in TTL `sweep` |
| **Evaluation** | **none until this record** | LoCoMo 1,531-query dev set, 500-question weight grid, NDCG/MRR/R@ |
| **Access** | in-process, one writer (law 3) | MCP stdio + HTTP, 4 tools, daemon |
| **Footprint** | stdlib, no model files | 8.9 MB binary; 65 MB with the optional `embed` feature |

## 2. Where memory-wire is plainly better

**It measures, and Holon did not.** This is the decisive difference and it is not close.
memory-wire's README reports a coordinate-descent sweep over the vector weight with per-arm up/down
counts, and *ships the vector stream at weight 0.0* because its own table says the dense arm buys
+1.4pp R@5 at 0.25 while NDCG@10 and MRR move backwards, for +53.8 MB. It also records the reading
that does *not* flatter it ("NDCG@10 and MRR both peak at 0.10, where they improve together").
Holon had no recall benchmark of any kind: `recall_log` counted hits, and nothing defined a hit.

**Two ranked streams fused by RRF.** bm25 asks which rows match the query terms with the right
rarity; token overlap asks which rows contain more of the query's distinct terms. They disagree
exactly where one long matching document outscores several short on-topic ones.

**Truncate, never drop.** A token-budget trim that cuts a result's content and marks the cut, rather
than dropping the tail of the list. Dropping silently answers a narrower question than the caller
asked.

**Operational surface.** `memories` paging, per-id fetch/delete, `stats`, per-bank config, a doctor,
backup tests. Holon's equivalent is `memory search/show/state` plus `gc`.

## 3. Where Holon is plainly better, and why it cannot be replaced

- **Authority.** memory-wire has no notion of a department that may not write another department's
  constraints. Holon's fence is the reason an agent can be told "follow these" and mean it.
- **Consolidation.** Nothing in memory-wire decides that a lesson learned by two employees is the
  same lesson. That is the organization learning, and it is absent by design there.
- **Provenance and audit.** Every Holon item names the run that produced it, and supersession is a
  graph edge. memory-wire's `document_id` is a write-side handle with no reader.
- **Law 3 and the audit chain.** One writer per database is what makes the concurrency story
  tractable. A second store behind an HTTP door is a second writer with no chain.

So a swap would trade governance and provenance for retrieval quality — in the wrong direction,
because Holon's memory *steers agents*. A worse-steering memory that retrieves better is worse.

## 4. What was adopted, and the measurement that decided each

### 4.1 Adopted: truncate-never-drop (on)

`trim_to_budget(items, budget, measure=...)` with the borrowed `TRUNCATION_MARKER` shape, wired into
both recall sections of the bundle. The caller passes its own formatter so the budget is spent on
the bytes it actually emits — a second approximation of the rendered size is the R5 mistake with a
different name. No measurement needed: the alternative (drop the tail) is strictly lossy.

### 4.2 Adopted, measured twice, and now ON: two-stream RRF

**Corrected 2026-11-18.** The first measurement said no, and it was wrong -- not ambiguous, wrong.
It built its relevance set from `items.provenance`, which names the run that **wrote** an item; the
reader is a different run entirely, and nothing had recorded that edge. Migration 0007 records it.
With the eval keyed on `usage_log` -- runs joined to their tasks, the same join the proxy path
needed and did not have -- the answer inverts:

| ranker | R@1 | R@5 | R@10 | NDCG@10 | MRR |
|---|---|---|---|---|---|
| bm25 alone | 0.0128 | 0.1221 | 0.2805 | 0.4377 | 0.5093 |
| bm25 + overlap (RRF) | 0.0286 | 0.1402 | 0.2777 | 0.4796 | **0.6917** |

**delta MRR +0.1824; up 10 / down 2 / tied 6 of 18 queries.** The default is now on.

The tell was there in the first run and I did not read it: R@1 was **0.0 for both rankers**, which
is not a comparison, it is a broken fixture. Two lessons worth keeping:

1. A measurement built on a proxy is not a weak measurement, it is an unlabelled one. The script
   labelled its basis in its own output and I still read the number rather than the label.
2. The earlier verdict ("fusion is slightly behind") was quoted in three places as settled. A
   decisive-looking number from a mis-keyed join is worse than no number, because it stops the
   question being asked again.

The absolute values are low because `usage_log` records every item that **reached** a brief --
steering items retrieved by `live_items` and novelty items from `never_used` among them -- and no
search-only ranker can return an item it never retrieved. That caps both rankers equally, so the
comparison stands and the level does not.

### 4.2-history Superseded: the first reading (kept because it was quoted as settled)

The kernels are in (`rrf_fuse`, `overlap_score`, `query_tokens`, constants `RRF_K=60`,
`OVERLAP_WEIGHT=0.25`, `CHARS_PER_TOKEN=4`), the widened candidate pool is in, and the default is
**off**. The measurement, from `eval/recall_eval.py` on 33 queries:

| ranker | R@1 | R@5 | R@10 | NDCG@10 | MRR |
|---|---|---|---|---|---|
| bm25 alone | 0.0000 | 0.1101 | 0.1778 | 0.1112 | **0.1287** |
| bm25 + overlap (RRF) | 0.0000 | 0.1101 | 0.1861 | 0.1068 | **0.1113** |

**delta MRR −0.0174; up 3 / down 8 / tied 22.** Fusion is slightly behind on this corpus, which is
the same shape of result memory-wire got for its dense arm. A borrowed constant is a hypothesis;
this is the local test, and it says no. The path stays because the next eval may say otherwise.

Two caveats belong beside that table rather than under it. n=33 is small enough that 3-up/8-down is
not significant. And R@1 is 0.0 for **both** rankers, which says the top result is essentially never
a used item — a statement about this corpus and this query construction, not about either ranker.

### 4.3 Not adopted: memory-wire as a service

Not now, and the reason is falsifiable. memory-wire would be an excellent recall service behind
`compile_context`'s `wider` search — the cross-domain path where governance does not apply. It
should be reconsidered if a *correct* eval (4.4) shows Holon's recall materially worse than a
two-stream ranker on the same corpus. That is a measurement to run, not an opinion to hold.

## 5. The finding that mattered most: nothing could be measured, because usage was unattributed

Building any relevance set requires knowing which items were judged relevant to which work. Holon
recorded `items.uses` — an integer — and nothing else. So the only available proxy attributed an
item to the run that **wrote** it (`provenance = work:<run_id>`), and that is the wrong run: an item
consolidated by a research stage is judged by whichever later stage read it, and no edge recorded
that. Every ranking question was unanswerable, and the first version of this eval reported R@1 = 0.0
for a second, dumber reason too — it evaluated an unscoped query against the whole 2,067-item corpus
while a real brief searches the employee's, the department's and `org`.

**Migration 0007 adds `usage_log(item_id, run_id, ts)`**, written by `mark_used(ids, run_id=...)`,
so the counter and the reader edge are recorded at the same moment and by the same caller that
already knew both. `run_id=None` still counts the use and writes no row: a preview that used nothing
must not fabricate a reader. `readers_of(item_id)` is the read. The eval prefers this basis and
labels the proxy when it has to fall back, so a number's provenance is visible in its own output.

This is the same defect class as R2 in `2026-11-17-memory-tranche-red-team.md` — a field with a
writer and no reader — one layer down. `uses` had a writer and no *dimension*.

## 6. Upgrades, in the order they pay

| # | Upgrade | Source | Size | State |
|---|---|---|---|---|
| **U1** | Truncate-never-drop recall budget | memory-wire `TRUNCATION_MARKER` | S | **done** |
| **U2** | Usage attributed to its reader (0007 + `usage_log` + `readers_of`) | neither — Holon's own gap | S | **done** |
| **U3** | Recall eval with R@k / NDCG / MRR and a labelled basis | memory-wire's `eval/` discipline | M | **done** (`eval/recall_eval.py`) |
| **U4** | Two-stream RRF fusion | memory-wire `src/recall.rs` | S | **done, ON** (§4.2) |
| **U5** | Re-run U3 once `usage_log` has rows, then decide U4 | this record | S | **done 2026-11-18** — 28 queries, basis `usage_log` at 498 rows / 175 items (was 314 / 155): bm25 RR 0.5060 vs fused **0.7946**, delta **+0.2886**, up 18 / down 2 / tied 8. Fusion ON confirmed (§4.2) |
| **U6** | Reconsider memory-wire as the `wider` recall service | this record §4.3 | L | **answered NO 2026-11-18** — U5 is done and the capability memory-wire was to supply (two-stream RRF over a usage-attributed basis, `src/recall.rs`) is now internal and measured ahead. Adopting it as an external `wider` service would add a dependency, a second index and a second writer of the same evidence for no measured gain. Reopen only if a future eval puts the internal path behind |

## 7. Falsifiers

1. ~~**U4 is wrong** if a correct eval (post-0007, usage-log basis, more queries) puts fusion ahead.~~ **FIRED 2026-11-18.** U5 ran that eval: 28 queries on the usage_log basis, fused RR 0.7946 vs bm25 0.5060. U4 was wrong, fusion is ON, and §4.2-history keeps the superseded reading.
   Then flip the default and record the numbers here.
2. **U1 is wrong** if a truncated item misleads more than a dropped one does. Test: count bundles
   where a `[truncated]` marker sits inside a *constraint* rather than a lesson.
3. **The no-swap conclusion is wrong** if Holon's recall is far worse than memory-wire's on an
   identical corpus with identical queries. That is directly testable — both are SQLite + FTS5 and
   memory-wire speaks HTTP — and it is the honest way to settle it.
4. **U2 is unnecessary** if some other path already records the reader. I grepped: nothing did.

## 8. Not checked

- memory-wire's daemon, hooks, MCP transport, doctor, sweep and connect modules beyond their README
  descriptions and `src/recall.rs`.
- No memory-wire build was run and no benchmark of it was reproduced; every figure quoted for it is
  its own README's.
- The `embed` feature's behaviour (off by default, and its README's evidence against it is the
  reason it stays off here).
- Whether `usage_log` growth needs a retention window before it has any rows to judge.
- Anything about the B-side program.