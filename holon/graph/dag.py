"""Cross-repo acyclic DAG engine for goals/objectives (Phase 13B).

Layer: L1 (`holon.graph.dag`, stdlib-only, strictly read-only, zero LLM calls).

Consumes a `WorkspaceGraph` (federated `holding` + `ventures/*` + `services/*` +
`plugins/*`) and answers the questions a Board/HOD actually asks:

  * Is the objective graph still a DAG? (`cycles`, depth, deadlock, dangling)
  * What is each objective honestly attaining? (`compute_attainment` — `None`
    when no KPI probe reading exists; never a fabricated 100.0)
  * What is the longest dependency chain? (`critical_path`)
  * Which single node unblocks the most downstream work? (`top_bottlenecks`)
  * What breaks downstream if this node changes? (`impact_of`)
  * What can start now? (`execution_frontier`)
  * Which leaf objectives have no enacting process at all?
    (`missing_process_proposals` — fed to HOD evolution briefs)

Every algorithm is iterative (explicit stacks / Kahn topological order / int
bitsets): a 1,000-node or depth-50 graph cannot raise `RecursionError`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable

from holon.graph.models import GapFinding, GraphNode, WorkspaceGraph

MAX_DEPTH = 6
GOAL_KINDS = frozenset({"objective", "initiative"})
DEAD_STATES = frozenset({"retired", "cancelled", "deprecated", "failed"})
READY_STATES = frozenset({"proposed", "approved", "active"})
NON_TERMINAL_STATES = frozenset({"draft", "proposed", "approved", "active", "blocked"})

# Relations normalized to dependency edges `dependent -> dependency`.
# "fwd": the declared src depends on dst.  "rev": the declared dst depends on
# src (the relation names the prerequisite, e.g. `feeds`, `enables`, `blocks`).
_DEP_REL: dict[str, str] = {
    # explicit objective-level dependencies
    "depends_on": "fwd", "requires": "fwd", "blocked_by": "fwd",
    "blocks": "rev", "enables": "rev", "feeds": "rev", "unblocks": "rev",
    # decomposition (child depends on its parent definition)
    "decomposes_from": "fwd", "derives_from": "fwd", "parent": "fwd",
    "decomposed_into": "rev",
    # support attachments: the goal depends on the machinery bound to it
    "enacts": "rev", "enacted_by": "fwd",
    "measures": "rev", "measured_by": "fwd",
    "threatens": "rev", "threatened_by": "fwd",
    "guards": "rev", "guarded_by": "fwd", "enforces": "rev", "enforced_by": "fwd",
    "constrains": "rev", "constrained_by": "fwd",
    "mitigates": "rev", "mitigated_by": "fwd",
    # cross-repo alignment & feeds
    "aligns_to": "fwd", "consumes_feed": "fwd",
}

# Subset that expresses an authored *dependency* (used by deadlock checks).
_EXPLICIT_DEP_REL = frozenset({
    "depends_on", "requires", "blocked_by",
    "blocks", "enables", "feeds", "unblocks",
    "decomposes_from", "derives_from", "parent", "decomposed_into",
})

# Decomposition-only relations (parent/child structure, drives depth).
_DECOMP_REL = frozenset({"decomposes_from", "decomposed_into", "derives_from", "parent"})

_NUM_RE = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?")
_TRUE_RE = re.compile(r"^(true|1|yes)$", re.IGNORECASE)


def _truthy(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return bool(_TRUE_RE.match(str(val or "").strip()))


def _parse_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        return float(val)
    m = _NUM_RE.search(str(val))
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", ""))
    except ValueError:
        return None


def _first_number(*vals: Any) -> float | None:
    for v in vals:
        n = _parse_float(v)
        if n is not None:
            return n
    return None


def _lower_is_better(direction: Any, target_text: str) -> bool:
    d = str(direction or "").strip().lower()
    if d in ("lower_is_better", "lower", "minimize", "ceiling"):
        return True
    if d in ("higher_is_better", "higher", "maximize", "target"):
        return False
    t = str(target_text or "").strip()
    return t.startswith(("<", "≤"))


def _clamp100(v: float) -> float:
    return round(max(0.0, min(100.0, v)), 1)


@dataclass
class DagIndex:
    """Indexed dependency view over a `WorkspaceGraph`.

    `deps[n]`      — prerequisites of `n` (n depends on each member)
    `dependents[n]`— nodes that depend on `n` (work-order successors)
    `explicit_deps`— subset of `deps` from authored depends_on/decompose/feed edges
    `children`/`parents` — decomposition tree adjacency (goal nodes only counted)
    `scc`          — Tarjan component id per qid; `cyclic` marks components >1/self-loop
    """

    graph: WorkspaceGraph
    deps: dict[str, set[str]] = field(default_factory=dict)
    dependents: dict[str, set[str]] = field(default_factory=dict)
    explicit_deps: dict[str, set[str]] = field(default_factory=dict)
    children: dict[str, set[str]] = field(default_factory=dict)
    parents: dict[str, set[str]] = field(default_factory=dict)
    scc: dict[str, int] = field(default_factory=dict)
    comp_members: dict[int, list[str]] = field(default_factory=dict)
    comp_children: dict[int, set[int]] = field(default_factory=dict)  # work-order (dep -> dependent)
    cyclic_comps: set[int] = field(default_factory=set)
    dangling: list[tuple[str, str, str]] = field(default_factory=list)  # (src, rel, dst)

    @property
    def nodes(self) -> dict[str, GraphNode]:
        return self.graph.entities

    def node(self, qid: str) -> GraphNode | None:
        return self.graph.entities.get(qid)

    def is_goal(self, qid: str) -> bool:
        n = self.graph.entities.get(qid)
        return bool(n and n.kind in GOAL_KINDS)

    def in_cycle(self, qid: str) -> bool:
        cid = self.scc.get(qid)
        return cid is not None and cid in self.cyclic_comps


def resolve_node(graph: WorkspaceGraph, node_id: str) -> str | None:
    """Accept a qualified `ns:ID`, a bare `ID`, or `ns`-relative `ID`."""
    if node_id in graph.entities:
        return node_id
    hits = [q for q in graph.entities if q.rsplit(":", 1)[-1] == node_id or q.endswith(f":{node_id}")]
    if len(hits) == 1:
        return hits[0]
    if hits:
        # prefer an exact `ns:ID` tail match on the shortest namespace
        hits.sort(key=len)
        return hits[0]
    return None


def build(graph: WorkspaceGraph) -> DagIndex:
    """Index `graph` into dependency/decomposition adjacency + Tarjan SCCs."""
    idx = DagIndex(graph=graph)
    seen_edges: set[tuple[str, str, str]] = set()
    for e in graph.edges:
        key = (e.src, e.rel, e.dst)
        if key in seen_edges:
            continue
        seen_edges.add(key)
        direction = _DEP_REL.get(e.rel)
        if direction is None:
            continue
        dependent, dependency = (e.src, e.dst) if direction == "fwd" else (e.dst, e.src)
        if e.dst not in graph.entities or e.src not in graph.entities:
            idx.dangling.append((e.src, e.rel, e.dst))
            # Keep authored dependency intent visible to deadlock/frontier checks
            # even when the target node is missing from the federated graph.
            if e.rel in _EXPLICIT_DEP_REL:
                idx.explicit_deps.setdefault(dependent, set()).add(dependency)
            continue
        if e.rel in _DECOMP_REL and not (
            graph.entities[e.src].kind in GOAL_KINDS and graph.entities[e.dst].kind in GOAL_KINDS
        ):
            continue  # decomposition only binds goal-kind nodes
        idx.deps.setdefault(dependent, set()).add(dependency)
        idx.dependents.setdefault(dependency, set()).add(dependent)
        if e.rel in _EXPLICIT_DEP_REL:
            idx.explicit_deps.setdefault(dependent, set()).add(dependency)
        if e.rel in _DECOMP_REL:
            # decompose relations: src=child -> dst=parent for fwd names;
            # decomposed_into is src=parent -> dst=child.
            if e.rel == "decomposed_into":
                child, parent = e.dst, e.src
            else:
                child, parent = e.src, e.dst
            if child != parent and child in graph.entities and parent in graph.entities:
                idx.children.setdefault(parent, set()).add(child)
                idx.parents.setdefault(child, set()).add(parent)
    _tarjan(idx)
    return idx


def _tarjan(idx: DagIndex) -> None:
    """Iterative Tarjan SCC over `deps` (dependent -> dependency)."""
    index_of: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    comp_of: dict[str, int] = {}
    members: dict[int, list[str]] = {}
    next_index = 0
    next_comp = 0

    for root in sorted(idx.deps):
        if root in index_of:
            continue
        work: list[tuple[str, int]] = [(root, 0)]
        while work:
            node, pi = work[-1]
            if pi == 0:
                index_of[node] = low[node] = next_index
                next_index += 1
                stack.append(node)
                on_stack.add(node)
            recurse = False
            deps = sorted(idx.deps.get(node, ()))
            i = pi
            while i < len(deps):
                w = deps[i]
                if w not in index_of:
                    work[-1] = (node, i + 1)
                    work.append((w, 0))
                    recurse = True
                    break
                if w in on_stack:
                    low[node] = min(low[node], index_of[w])
                i += 1
            if recurse:
                continue
            if i >= len(deps):
                work.pop()
                if work:
                    parent = work[-1][0]
                    low[parent] = min(low[parent], low[node])
                if low[node] == index_of[node]:
                    comp: list[str] = []
                    while True:
                        w = stack.pop()
                        on_stack.discard(w)
                        comp.append(w)
                        if w == node:
                            break
                    cid = next_comp
                    next_comp += 1
                    members[cid] = sorted(comp)
                    for m in comp:
                        comp_of[m] = cid
    idx.scc = comp_of
    idx.comp_members = members
    # condensation in work-order direction (dependency -> dependent)
    comp_children: dict[int, set[int]] = {}
    for dependent, prereqs in idx.deps.items():
        cd = comp_of.get(dependent)
        if cd is None:
            continue
        for p in prereqs:
            cp = comp_of.get(p)
            if cp is None or cp == cd:
                continue
            comp_children.setdefault(cp, set()).add(cd)
    idx.comp_children = comp_children
    for cid, mem in members.items():
        if len(mem) > 1 or any(m in idx.deps.get(m, ()) for m in mem):
            idx.cyclic_comps.add(cid)


def cycles(idx: DagIndex) -> list[list[str]]:
    """Each cyclic SCC as a sorted qid list (self-loops included)."""
    return [mem for cid, mem in sorted(idx.comp_members.items()) if cid in idx.cyclic_comps]


def _comp_topo(idx: DagIndex) -> list[int]:
    """Kahn topological order of the condensation DAG (work-order direction)."""
    indeg = {c: 0 for c in idx.comp_members}
    for src, dsts in idx.comp_children.items():
        for d in dsts:
            indeg[d] = indeg.get(d, 0) + 1
    queue = sorted(c for c, d in indeg.items() if d == 0)
    order: list[int] = []
    qi = 0
    while qi < len(queue):
        c = queue[qi]
        qi += 1
        order.append(c)
        for d in sorted(idx.comp_children.get(c, ())):
            indeg[d] -= 1
            if indeg[d] == 0:
                queue.append(d)
                # keep the ready set sorted so output is deterministic
                queue[qi:] = sorted(queue[qi:])
    # any leftover components are unreachable via Kahn (shouldn't happen post-SCC)
    seen = set(order)
    order.extend(sorted(c for c in idx.comp_members if c not in seen))
    return order


def _depths(idx: DagIndex) -> dict[str, int]:
    """Decomposition depth per node: 1 + longest child chain (iterative post-order)."""
    depth: dict[str, int] = {}
    active: set[str] = set()
    for n in idx.graph.entities:
        if n in depth:
            continue
        stack: list[tuple[str, bool]] = [(n, False)]
        while stack:
            node, expanded = stack.pop()
            if expanded:
                kids = [c for c in idx.children.get(node, ()) if c in idx.graph.entities and c not in active]
                depth[node] = 1 + max((depth.get(c, 1) for c in kids), default=0)
                active.discard(node)
                continue
            if node in depth or node in active:
                continue
            active.add(node)
            stack.append((node, True))
            for c in sorted(idx.children.get(node, ())):
                if c in idx.graph.entities and c not in depth and c not in active:
                    stack.append((c, False))
    return depth


def depth_violations(idx: DagIndex, max_depth: int = MAX_DEPTH) -> list[tuple[str, int]]:
    """`(qid, depth)` for every node whose decomposition chain exceeds `max_depth`."""
    return sorted(
        ((q, d) for q, d in _depths(idx).items() if d > max_depth),
        key=lambda x: (-x[1], x[0]),
    )


def compute_attainment(
    idx: DagIndex,
    readings: dict[str, float] | None = None,
) -> dict[str, dict[str, Any]]:
    """Evidence-grounded attainment rollup. `None` attainment is honest N/A —
    a leaf with zero live KPI probe readings is NEVER reported as 100.0 or 0.0."""
    readings = readings or {}
    probes_of = _probe_map(idx)
    aligned_of: dict[str, set[str]] = {}
    for e in idx.graph.edges:
        if e.rel == "aligns_to" and e.src in idx.graph.entities and e.dst in idx.graph.entities:
            # An initiative (holding IN-*) aggregates attainment from the goal-kind
            # nodes aligned to it — the link may be declared on either endpoint
            # (venture OBs declare `aligns_to: holding:IN-*`).  Objectives never
            # aggregate aligns_to peers: the OB is the measured unit, the IN is
            # the rollup.  Mutual initiative<->initiative alignment is cycle-safe
            # via the `active` guard in the post-order pass below.
            for holder, other in ((e.src, e.dst), (e.dst, e.src)):
                hn = idx.graph.entities[holder]
                on = idx.graph.entities[other]
                if hn.kind == "initiative" and on.kind in GOAL_KINDS and holder != other:
                    aligned_of.setdefault(holder, set()).add(other)

    def _probe_score(p: GraphNode) -> float | None:
        actual = readings.get(p.qid, readings.get(p.id, None))
        if actual is None:
            # Phase 23A honesty: only a FRESH persisted reading (`ok`/`miss`)
            # feeds attainment. `stale`/`error`/`unconfigured`/`paused` probes
            # contribute honest N/A — an expired `kpi_actual` must never coast
            # a rollup at 100%. An explicit `readings` override is fresh
            # caller-supplied evidence and bypasses the persisted-state gate.
            if kpi_probe_status(p) not in _KPI_MEASURED_STATES:
                return None
            actual = _parse_float(p.fields.get("kpi_actual"))
        if actual is None:
            return None
        target = _first_number(p.fields.get("kpi_target"), p.fields.get("target_value"))
        if target is None or target <= 0:
            return None
        if _lower_is_better(p.fields.get("kpi_direction"), str(p.fields.get("kpi_target") or p.fields.get("target_value") or "")):
            return 100.0 if actual <= target else _clamp100(target / actual * 100.0)
        return _clamp100(actual / target * 100.0)

    out: dict[str, dict[str, Any]] = {}
    goal_children: dict[str, list[str]] = {
        q: sorted(c for c in idx.children.get(q, ())
                  if idx.graph.entities.get(c) and idx.graph.entities[c].kind in GOAL_KINDS)
        for q in idx.graph.entities
        if idx.graph.entities[q].kind in GOAL_KINDS
    }
    aligned_children: dict[str, list[str]] = {
        q: sorted(c for c in aligned_of.get(q, ())
                  if c not in set(goal_children.get(q, ()))
                  and idx.graph.entities.get(c))
        for q in idx.graph.entities
        if idx.graph.entities[q].kind in GOAL_KINDS
    }

    def _eval(qid: str) -> dict[str, Any]:
        node = idx.graph.entities[qid]
        kids = goal_children.get(qid, [])
        aligned = aligned_children.get(qid, [])
        aligned_set = set(aligned)
        pool = kids + aligned
        probes = [idx.graph.entities[p] for p in probes_of.get(qid, ()) if p in idx.graph.entities]
        probe_scores = [s for s in (_probe_score(p) for p in probes) if s is not None]

        req_blocked = req_dead = False
        weighted_num = weighted_den = 0.0
        measured = aligned_measured = 0
        for c in pool:
            cres = out.get(c) or {"attainment": None, "status": "unmeasured"}
            cnode = idx.graph.entities[c]
            required = cnode.fields.get("required", True)
            required = True if required in (None, "") else _truthy(required)
            if required and cres["status"] == "blocked":
                req_blocked = True
            if required and cnode.state in DEAD_STATES:
                req_dead = True
            w = _parse_float(cnode.fields.get("weight"))
            w = 1.0 if w is None or w <= 0 else w
            if cres["attainment"] is not None:
                measured += 1
                if c in aligned_set:
                    aligned_measured += 1
                weighted_num += w * float(cres["attainment"])
                weighted_den += w

        if pool:
            attainment = _clamp100(weighted_num / weighted_den) if measured else None
            measured_ratio = round(measured / len(pool), 3)
        elif probe_scores:
            attainment = round(sum(probe_scores) / len(probe_scores), 1)
            measured_ratio = 1.0 if probes else None
        else:
            attainment = None
            measured_ratio = None

        own_state = str(node.state or "").strip().lower()
        if req_blocked or own_state == "blocked":
            status = "blocked"
        elif req_dead or own_state in DEAD_STATES:
            status = "at_risk"
        elif attainment is None:
            status = "unmeasured"
        else:
            status = "on_track"

        kpi_states: dict[str, int] = {}
        for p in probes:
            s = kpi_probe_status(p)
            kpi_states[s] = kpi_states.get(s, 0) + 1

        return {
            "attainment": attainment,
            "status": status,
            "measured_ratio": measured_ratio,
            "children_total": len(kids),
            "children_measured": sum(1 for c in kids if (out.get(c) or {}).get("attainment") is not None),
            "aligned_total": len(aligned),
            "aligned_measured": aligned_measured,
            "probes_linked": len(probes),
            "probes_measured": len(probe_scores),
            "kpi_states": kpi_states,
            "label": "N/A (no KPI data)" if attainment is None else f"{attainment:.1f}/100",
        }

    # Iterative post-order over the rollup forest (decomp children + aligns_to
    # aligned goals for initiatives); cycle-safe via `active`.
    rollup_children = {
        q: sorted(set(goal_children.get(q, ())) | set(aligned_children.get(q, ())))
        for q in goal_children
    }
    active: set[str] = set()
    for root in sorted(rollup_children):
        if root in out:
            continue
        stack: list[tuple[str, bool]] = [(root, False)]
        while stack:
            qid, expanded = stack.pop()
            if expanded:
                if qid not in out:
                    out[qid] = _eval(qid)
                active.discard(qid)
                continue
            if qid in out or qid in active:
                continue
            active.add(qid)
            stack.append((qid, True))
            for c in rollup_children.get(qid, []):
                if c not in out and c not in active:
                    stack.append((c, False))
    for qid in sorted(rollup_children):
        if qid not in out:
            out[qid] = _eval(qid)
    return out


def critical_path(idx: DagIndex) -> dict[str, Any]:
    """Longest dependency chain across the DAG (condensation-safe, iterative)."""
    order = _comp_topo(idx)
    # predecessors of each component in work order
    comp_prereqs: dict[int, list[int]] = {c: [] for c in idx.comp_members}
    for p, dsts in idx.comp_children.items():
        for d in dsts:
            comp_prereqs.setdefault(d, []).append(p)
    # weight = member count; dist[c] = longest chain ENDING at c (work order)
    dist: dict[int, int] = {}
    parent: dict[int, int | None] = {}
    for c in order:
        best, best_p = 0, None
        for p in comp_prereqs.get(c, ()):
            cand = dist.get(p, 0)
            if cand > best:
                best, best_p = cand, p
        dist[c] = best + len(idx.comp_members.get(c, ()))
        parent[c] = best_p
    if not dist:
        return {"length": 0, "chain": [], "cycles": cycles(idx)}
    end = max(dist, key=lambda c: (dist[c], -c))
    chain_comps: list[int] = []
    c: int | None = end
    while c is not None:
        chain_comps.append(c)
        c = parent.get(c)
    chain_comps.reverse()
    chain: list[str] = []
    for cid in chain_comps:
        chain.extend(idx.comp_members.get(cid, ()))
    return {
        "length": dist[end],
        "chain": chain,
        "end": chain[-1] if chain else None,
        "cycles": cycles(idx),
    }


def top_bottlenecks(idx: DagIndex, limit: int = 10) -> list[dict[str, Any]]:
    """Nodes ranked by exact downstream transitive fan-out (bitset DP, iterative)."""
    nodes_sorted = sorted(idx.graph.entities)
    bit = {q: 1 << i for i, q in enumerate(nodes_sorted)}
    order = _comp_topo(idx)
    comp_mask: dict[int, int] = {}
    for c in reversed(order):
        mask = 0
        for m in idx.comp_members.get(c, ()):
            mask |= bit[m]
        for d in idx.comp_children.get(c, ()):
            mask |= comp_mask.get(d, 0)
        comp_mask[c] = mask

    out: list[dict[str, Any]] = []
    for qid in nodes_sorted:
        cid = idx.scc.get(qid)
        if cid is None:
            continue
        mask = comp_mask.get(cid, 0) & ~bit[qid]
        # exclude same-component peers (they are cyclic peers, not downstream)
        for m in idx.comp_members.get(cid, ()):
            if m != qid:
                mask &= ~bit[m]
        cnt = mask.bit_count()
        if cnt == 0:
            continue
        goals = 0
        repos: set[str] = set()
        tmp = mask
        i = 0
        while tmp:
            if tmp & 1:
                n = idx.graph.entities.get(nodes_sorted[i])
                if n is not None:
                    repos.add(n.ns)
                    if n.kind in GOAL_KINDS:
                        goals += 1
            tmp >>= 1
            i += 1
        node = idx.graph.entities[qid]
        out.append({
            "qid": qid,
            "kind": node.kind,
            "ns": node.ns,
            "title": node.title,
            "downstream_count": cnt,
            "objectives_unlocked": goals,
            "repos_affected": sorted(repos),
        })
    out.sort(key=lambda r: (-r["downstream_count"], r["qid"]))
    return out[:limit]


def impact_of(idx: DagIndex, node_id: str) -> dict[str, Any]:
    """Reverse BFS: every node downstream of `node_id` (dependents closure)."""
    qid = resolve_node(idx.graph, node_id)
    if qid is None:
        return {"node": node_id, "found": False, "impacted": [], "count": 0}
    seen = {qid}
    queue = [qid]
    impacted: list[str] = []
    while queue:
        cur = queue.pop()
        for nxt in sorted(idx.dependents.get(cur, ())):
            if nxt in seen or nxt not in idx.graph.entities:
                continue
            seen.add(nxt)
            impacted.append(nxt)
            queue.append(nxt)
    by_kind: dict[str, int] = {}
    by_repo: dict[str, int] = {}
    cross_repo: list[str] = []
    src_ns = idx.graph.entities[qid].ns
    for q in impacted:
        n = idx.graph.entities[q]
        by_kind[n.kind] = by_kind.get(n.kind, 0) + 1
        by_repo[n.ns] = by_repo.get(n.ns, 0) + 1
        if n.ns != src_ns:
            cross_repo.append(q)
    node = idx.graph.entities[qid]
    return {
        "node": qid,
        "found": True,
        "kind": node.kind,
        "ns": node.ns,
        "title": node.title,
        "state": node.state,
        "count": len(impacted),
        "impacted": sorted(impacted),
        "by_kind": dict(sorted(by_kind.items())),
        "by_repo": dict(sorted(by_repo.items())),
        "cross_repo": sorted(cross_repo),
    }


def _attached_processes(idx: DagIndex, qid: str) -> list[str]:
    """Non-retired processes enacting/measured-bound to goal `qid`."""
    out: list[str] = []
    for e in idx.graph.edges:
        other = None
        if e.rel == "enacts" and e.dst == qid:
            other = e.src
        elif e.rel == "enacted_by" and e.src == qid:
            other = e.dst
        if other and other in idx.graph.entities:
            n = idx.graph.entities[other]
            if n.kind == "process" and n.state not in DEAD_STATES:
                out.append(other)
    return sorted(set(out))


def _kpi_count(idx: DagIndex, qid: str) -> int:
    return sum(
        1 for e in idx.graph.edges
        if (e.rel == "measures" and e.dst == qid and idx.graph.entities.get(e.src, GraphNode("", "", "", "", "", "", "")).kind == "probe")
        or (e.rel == "measured_by" and e.src == qid and idx.graph.entities.get(e.dst, GraphNode("", "", "", "", "", "", "")).kind == "probe")
    )


# ── KPI probe honesty (Phase 23A) ──────────────────────────────────────────
#
# A probe node's measurement state is read from what `kpi_runner` persisted:
# `kpi_status` frontmatter (`ok|miss|stale|error|unconfigured`), `state:
# paused`, or — when nothing was ever written — `unmeasured`. `stale`/`error`/
# `unconfigured`/`paused` readings never feed attainment: an expired or failed
# probe is honest N/A, not a coasting 100%.

_KPI_MEASURED_STATES = frozenset({"ok", "miss"})
_KPI_UNMEASURED_STATES = frozenset({"paused", "unmeasured"})


def kpi_probe_status(node: GraphNode) -> str:
    """Honest measurement state of one `KPI-*` probe node.

    Returns `ok | miss | stale | error | unconfigured | paused | unmeasured`.
    `unmeasured` means no `kpi_actual` reading was ever persisted.
    """
    state = str(node.state or "").strip().lower()
    st = str(node.fields.get("kpi_status") or "").strip().lower()
    if state == "paused" or st == "paused":
        return "paused"
    if st in ("ok", "miss", "stale", "error", "unconfigured"):
        return st
    if _parse_float(node.fields.get("kpi_actual")) is None:
        return "unmeasured"
    return "ok"


def probe_metric_role(node: GraphNode) -> str | None:
    """`outcome | leading | counter` triad role declared on a probe, or None."""
    r = str(node.fields.get("metric_role") or node.fields.get("kpi_role") or "").strip().lower()
    return r if r in ("outcome", "leading", "counter") else None


def objective_track(node: GraphNode) -> str:
    """Outcome vs hygiene/reliability class for an `OB-*` objective.

    Reads the optional `ob_track:`/`track:` frontmatter; undeclared objectives
    are `outcome` — an objective IS the outcome layer, and hygiene/reliability
    guardrails are the declared exception.
    """
    t = str(node.fields.get("ob_track") or node.fields.get("track") or "").strip().lower()
    return t if t in ("outcome", "hygiene", "reliability") else "outcome"


def _probe_map(idx: DagIndex) -> dict[str, list[str]]:
    """goal qid -> qids of linked `probe` nodes (`measures`/`measured_by`)."""
    probes_of: dict[str, list[str]] = {}
    for e in idx.graph.edges:
        if e.rel == "measures" and e.src in idx.graph.entities and idx.graph.entities[e.src].kind == "probe":
            probes_of.setdefault(e.dst, []).append(e.src)
        elif e.rel == "measured_by" and e.dst in idx.graph.entities and idx.graph.entities[e.dst].kind == "probe":
            probes_of.setdefault(e.src, []).append(e.dst)
    return probes_of


def _risk_count(idx: DagIndex, qid: str) -> int:
    return sum(
        1 for e in idx.graph.edges
        if (e.rel == "threatens" and e.dst == qid and idx.graph.entities.get(e.src, GraphNode("", "", "", "", "", "", "")).kind == "risk")
        or (e.rel == "threatened_by" and e.src == qid and idx.graph.entities.get(e.dst, GraphNode("", "", "", "", "", "", "")).kind == "risk")
    )


def execution_frontier(idx: DagIndex, *, scope: str | None = None) -> dict[str, Any]:
    """Ready leaf objectives: upstream deps satisfied AND infrastructure exists."""
    ready: list[dict[str, Any]] = []
    missing_infra: list[dict[str, Any]] = []
    waiting: list[dict[str, Any]] = []
    for qid in sorted(idx.graph.entities):
        node = idx.graph.entities[qid]
        if node.kind != "objective" or node.state not in READY_STATES:
            continue
        if scope and node.ns != scope:
            continue
        if idx.children.get(qid):
            continue  # not a leaf
        unmet: list[dict[str, str]] = []
        for dep in sorted(idx.explicit_deps.get(qid, ())):
            dn = idx.graph.entities.get(dep)
            if dn is None:
                unmet.append({"dep": dep, "reason": "missing"})
            elif dep in idx.graph.entities and dn.state in DEAD_STATES:
                unmet.append({"dep": dep, "reason": f"dead:{dn.state}"})
            elif dn.state == "blocked":
                unmet.append({"dep": dep, "reason": "blocked"})
            elif idx.in_cycle(dep):
                unmet.append({"dep": dep, "reason": "deadlocked"})
        procs = _attached_processes(idx, qid)
        row = {
            "qid": qid, "ns": node.ns, "title": node.title, "state": node.state,
            "processes": len(procs), "kpis": _kpi_count(idx, qid),
        }
        if unmet:
            waiting.append({**row, "unmet": unmet})
        elif not procs:
            missing_infra.append(row)
        else:
            ready.append(row)
    return {
        "ready": ready,
        "blocked_by_missing_infra": missing_infra,
        "waiting_on_deps": waiting,
        "counts": {"ready": len(ready), "missing_infra": len(missing_infra), "waiting": len(waiting)},
    }


def missing_process_proposals(idx: DagIndex) -> list[dict[str, Any]]:
    """Structured proposals for leaf OB-* with zero enacting processes.

    Fed straight into HOD evolution briefs: each entry names the objective, its
    repo, mental model, a suggested lane, how many downstream goals it blocks,
    and an actionable rationale.
    """
    out: list[dict[str, Any]] = []
    for qid in sorted(idx.graph.entities):
        node = idx.graph.entities[qid]
        if node.kind != "objective" or node.state not in NON_TERMINAL_STATES:
            continue
        if idx.children.get(qid):
            continue
        if _attached_processes(idx, qid):
            continue
        # downstream goal-kind fan-out this objective blocks
        seen = {qid}
        queue = [qid]
        blocked_goals = 0
        while queue:
            cur = queue.pop()
            for nxt in idx.dependents.get(cur, ()):
                if nxt in seen or nxt not in idx.graph.entities:
                    continue
                seen.add(nxt)
                queue.append(nxt)
                if idx.graph.entities[nxt].kind in GOAL_KINDS:
                    blocked_goals += 1
        has_kpi = _kpi_count(idx, qid) > 0
        lane = "script" if has_kpi else "agent"
        model = str(node.fields.get("mental_model") or "undeclared")
        out.append({
            "objective_id": qid,
            "repo": node.ns,
            "title": node.title,
            "state": node.state,
            "mental_model": model,
            "suggested_lane": lane,
            "blocking_downstream_count": blocked_goals,
            "rationale": (
                f"Leaf objective `{node.id}` ({node.state}) has 0 enacting P-* process: "
                f"attainment cannot be measured and no deterministic or agentic loop exists. "
                f"Suggested `{lane}` lane"
                + (" (KPI probe already linked — deterministic plumbing first)." if has_kpi
                   else " (no KPI probe linked — pair the process draft with a KPI-* probe).")
                + f" Blocks {blocked_goals} downstream goal(s)."
            ),
        })
    return out


def dag_findings(idx: DagIndex) -> list[GapFinding]:
    """DAG integrity findings for `validator.validate_workspace` (read-only)."""
    findings: list[GapFinding] = []

    def _emit(code: str, sev: str, cat: str, repo: str, eid: str, msg: str, why: str, rem: str, alt: str) -> None:
        findings.append(GapFinding(code, sev, cat, repo, eid, msg, why, rem, alt))

    for cyc in cycles(idx):
        first = idx.graph.entities.get(cyc[0])
        _emit(
            "DAG_CYCLE", "error", "dag_cycle", first.ns if first else "workspace", cyc[0],
            f"dependency cycle detected: {' -> '.join(cyc)}",
            "Cycles make attainment, critical path, and frontier computation undecidable.",
            f"Break the cycle among {', '.join(cyc)} by removing or re-pointing one dependency edge.",
            "hod",
        )

    for src, rel, dst in idx.dangling:
        sn = idx.graph.entities.get(src)
        _emit(
            "DAG_DANGLING_EDGE", "error", "dag_dangling_edge", sn.ns if sn else "workspace", src,
            f"dangling DAG edge `{src}` -[{rel}]-> `{dst}` (target not in federated graph)",
            "Broken cross-repo edges silently decouple objectives from their prerequisites.",
            f"Create `{dst}` in its owning repo or fix the `{rel}` reference on `{src}`.",
            "hod",
        )

    for qid, depth in depth_violations(idx):
        n = idx.graph.entities.get(qid)
        _emit(
            "DAG_DEPTH_EXCEEDED", "error", "dag_depth_exceeded", n.ns if n else "workspace", qid,
            f"decomposition depth {depth} exceeds max_depth={MAX_DEPTH} at `{qid}`",
            "Deeper chains than the engine budgets cannot be rolled up or scheduled deterministically.",
            f"Flatten the decomposition under `{qid}` or split it into sibling objectives.",
            "hod",
        )

    # DAG_BLOCKED_DEADLOCK: non-terminal OBs whose explicit dependency is dead/missing/cyclic.
    for qid in sorted(idx.graph.entities):
        node = idx.graph.entities[qid]
        if node.kind != "objective" or node.state not in NON_TERMINAL_STATES:
            continue
        for dep in sorted(idx.explicit_deps.get(qid, ())):
            dn = idx.graph.entities.get(dep)
            if dn is None:
                _emit(
                    "DAG_BLOCKED_DEADLOCK", "error", "dag_blocked_deadlock", node.ns, qid,
                    f"objective `{node.id}` depends on missing node `{dep}`",
                    "A missing prerequisite deadlocks the objective silently.",
                    f"Restore `{dep}` or remove the dependency edge on `{node.id}`.",
                    "hod",
                )
            elif dn.state in DEAD_STATES:
                _emit(
                    "DAG_BLOCKED_DEADLOCK", "error", "dag_blocked_deadlock", node.ns, qid,
                    f"objective `{node.id}` depends on `{dep}` which is `{dn.state}`",
                    "Building on a retired/cancelled prerequisite guarantees rework.",
                    f"Re-point `{node.id}` at a live prerequisite or retire `{node.id}` too.",
                    "hod",
                )
            elif dn.state == "blocked":
                _emit(
                    "DAG_BLOCKED_DEADLOCK", "warning", "dag_blocked_deadlock", node.ns, qid,
                    f"objective `{node.id}` depends on `{dep}` which is `blocked`",
                    "A blocked prerequisite stalls every dependent without surfacing why.",
                    f"Unblock `{dep}` first or re-sequence `{node.id}` behind a live prerequisite.",
                    "hod",
                )
            elif idx.in_cycle(dep):
                _emit(
                    "DAG_BLOCKED_DEADLOCK", "error", "dag_blocked_deadlock", node.ns, qid,
                    f"objective `{node.id}` depends on `{dep}` which sits in a dependency cycle",
                    "A cyclic prerequisite can never reach a satisfied state.",
                    f"Resolve the cycle containing `{dep}` before scheduling `{node.id}`.",
                    "hod",
                )

    # GAP_INVERSION: P0/P1 or root OBs need an inverse-thinking RK-* pre-mortem.
    for qid in sorted(idx.graph.entities):
        node = idx.graph.entities[qid]
        if node.kind != "objective" or node.state not in NON_TERMINAL_STATES:
            continue
        priority = str(node.fields.get("priority") or "").strip().upper()
        is_root = not idx.parents.get(qid) and not any(
            e.rel == "aligns_to" for e in idx.graph.outgoing(qid)
        )
        if (priority in ("P0", "P1") or is_root) and _risk_count(idx, qid) == 0:
            _emit(
                "GAP_INVERSION", "warning", "gap_inversion", node.ns, qid,
                f"{'P0/P1 ' if priority in ('P0', 'P1') else 'root '}objective `{node.id}` has 0 inverse-thinking RK-* pre-mortem risks",
                "First-principles plans without a pre-mortem miss the failure mode that actually kills them.",
                f"Draft `objectives/risks/RK-xxx.md` with `threatens: {node.id}` naming how `{node.id}` silently fails.",
                "hod",
            )

    # GAP_INVERSION (risk side): open RK-* with no linked G-* guard.
    for qid in sorted(idx.graph.entities):
        node = idx.graph.entities[qid]
        if node.kind != "risk" or node.state != "open":
            continue
        guarded = any(
            idx.graph.entities.get(e.src if e.dst == qid else e.dst, GraphNode("", "", "", "", "", "", "")).kind == "guard"
            for e in idx.graph.edges
            if e.rel in ("guards", "guarded_by", "mitigated_by", "mitigates", "enforced_by", "enforces")
            and (e.src == qid or e.dst == qid)
        )
        if not guarded:
            _emit(
                "GAP_INVERSION", "warning", "gap_inversion", node.ns, qid,
                f"open risk `{node.id}` has 0 linked G-* guard",
                "An unguarded pre-mortem risk is a worry, not a control.",
                f"Link a `guards/G-xxx.md` via `guards:`/`mitigated_by:` or downgrade `{node.id}` to `accepted`.",
                "hod",
            )

    # GAP_DECOMPOSITION: root/compound OBs with no children AND no KPI probe.
    for qid in sorted(idx.graph.entities):
        node = idx.graph.entities[qid]
        if node.kind != "objective" or node.state not in NON_TERMINAL_STATES:
            continue
        level = str(node.fields.get("level") or "unit").strip().lower()
        is_root = not idx.parents.get(qid)
        if not (is_root or level in ("north_star", "strategic")):
            continue
        if idx.children.get(qid) or _kpi_count(idx, qid) > 0:
            continue
        _emit(
            "GAP_DECOMPOSITION", "warning", "gap_decomposition", node.ns, qid,
            f"root/compound objective `{node.id}` has 0 child objectives and 0 KPI-* probes",
            "An undecomposed root is a slogan: nothing measurable, nothing executable, nothing to roll up.",
            f"Decompose `{node.id}` first-principles (`holon graph decompose`) and/or attach a `KPI-*` probe; "
            f"inverse check: name the RK-* that would prove `{node.id}` was never real.",
            "hod",
        )

    # GAP_UNMEASURED: an approved/active OB-* whose KPIs are ALL paused or never
    # measured (or which has none) is a commitment without instrumentation.
    # `draft`/`proposed` objectives are excluded — they are not yet commitments.
    # A second, info-level surface notes `metric_triad_gaps`: an outcome-class
    # OB with probes but no `metric_role: counter` guardrail can be gamed by
    # moving the wrong number.
    probe_map = _probe_map(idx)
    for qid in sorted(idx.graph.entities):
        node = idx.graph.entities[qid]
        if node.kind != "objective" or node.state not in ("approved", "active"):
            continue
        if idx.children.get(qid):
            continue  # decomposed parents are measured through their children
        probes = [idx.graph.entities[p] for p in probe_map.get(qid, ())
                  if p in idx.graph.entities]
        states = [kpi_probe_status(p) for p in probes]
        lacks_counter = bool(probes) and not any(
            probe_metric_role(p) == "counter" for p in probes)
        triad_note = (" metric_triad_gaps: no `metric_role: counter` guardrail KPI linked."
                      if lacks_counter else "")
        if not probes or all(s in _KPI_UNMEASURED_STATES for s in states):
            detail = ("0 KPI-* probes linked" if not probes else
                      f"{len(probes)} KPI-* probe(s), all paused/unmeasured "
                      f"({', '.join(sorted(set(states)))})")
            _emit(
                "GAP_UNMEASURED", "warning", "gap_unmeasured", node.ns, qid,
                f"approved/active objective `{node.id}` is unmeasured: {detail}",
                "An approved objective with no live KPI reading is a commitment without instrumentation.",
                f"Attach a `KPI-*` probe via `measures:`/`measured_by:` and run `holon graph probe --apply`."
                f"{triad_note}",
                "hod",
            )
        elif lacks_counter and objective_track(node) == "outcome":
            _emit(
                "GAP_UNMEASURED", "info", "metric_triad_gaps", node.ns, qid,
                f"outcome objective `{node.id}` has KPI probes but no `metric_role: counter` guardrail",
                "An outcome metric without a counter guardrail can be gamed by moving the wrong number.",
                f"Tag a guardrail KPI measuring `{node.id}` with `metric_role: counter`.",
                "hod",
            )
    return findings


__all__ = [
    "DagIndex",
    "GOAL_KINDS",
    "MAX_DEPTH",
    "NON_TERMINAL_STATES",
    "READY_STATES",
    "build",
    "compute_attainment",
    "critical_path",
    "cycles",
    "dag_findings",
    "depth_violations",
    "execution_frontier",
    "impact_of",
    "kpi_probe_status",
    "missing_process_proposals",
    "objective_track",
    "probe_metric_role",
    "resolve_node",
    "top_bottlenecks",
]
