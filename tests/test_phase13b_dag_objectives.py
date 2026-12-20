"""Phase 13B: cross-repo DAG Goals/Objectives engine, mental-model validation,
KPI attainment rollups, critical-path/impact analysis, CLI, and surface wiring."""

from __future__ import annotations

import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path

from holon import cli
from holon.graph import dag as dag_engine
from holon.graph import loader, validator
from holon.graph.models import GraphEdge, GraphNode, WorkspaceGraph
from holon.planes.evolution.briefs import compile_evolution_brief, dag_context
from holon.planes.governance import board
from holon.planes.platform.topology_scaffold import (
    init_workspace,
    scaffold_service,
    scaffold_venture,
)


def _node(
    nid: str,
    kind: str,
    ns: str = "venture:test",
    state: str = "draft",
    *,
    title: str | None = None,
    fields: dict | None = None,
) -> GraphNode:
    return GraphNode(
        id=nid,
        qid=f"{ns}:{nid}",
        ns=ns,
        kind=kind,
        state=state,
        title=title or nid,
        path=f"{kind}s/{nid}.md",
        fields=fields or {},
    )


def _edge(src: str, rel: str, dst: str, ns: str = "venture:test") -> GraphEdge:
    return GraphEdge(src=src, rel=rel, dst=dst, ns=ns)


def _graph(nodes: list[GraphNode], edges: list[GraphEdge]) -> WorkspaceGraph:
    return WorkspaceGraph(
        home=Path("/nonexistent"),
        repos={n.ns: Path("/nonexistent") for n in nodes},
        entities={n.qid: n for n in nodes},
        edges=edges,
    )


def _codes(findings) -> set[str]:
    return {f.code for f in findings}


class TestFederatedEdgeResolution(unittest.TestCase):
    def test_three_repo_federation_resolves_cross_repo_edges(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            init_workspace(home, init_git=False)
            holding = home / "holding"
            venture = scaffold_venture(home, "trading-ops", init_git=False)
            service = scaffold_service(home, "opportunity-recon", init_git=False)

            (holding / "goal-pipeline" / "initiatives").mkdir(parents=True, exist_ok=True)
            (holding / "goal-pipeline" / "initiatives" / "IN-001.md").write_text(
                '---\nid: "IN-001"\nkind: "initiative"\nstate: "chartered"\n'
                'title: "Cashflow"\n---\n',
                encoding="utf-8",
            )
            (service / "objectives").mkdir(parents=True, exist_ok=True)
            (service / "objectives" / "OB-001-feed.md").write_text(
                '---\nid: "OB-001"\nkind: "objective"\nstate: "active"\n'
                'title: "Feed"\nlevel: unit\nhorizon: daily\n'
                'specific: "s"\nmeasurable: "m"\n'
                'relations:\n  aligns_to: [holding:IN-001]\n---\n',
                encoding="utf-8",
            )
            (service / "scripts").mkdir(parents=True, exist_ok=True)
            (service / "scripts" / "feed.py").write_text("print(1)\n", encoding="utf-8")
            (service / "processes").mkdir(parents=True, exist_ok=True)
            (service / "processes" / "P-001.md").write_text(
                '---\nid: "P-001"\nkind: "process"\nstate: "active"\n'
                'title: "Feed job"\nlane: script\nentry: "scripts/feed.py"\n'
                'external_action_clause: "internal"\n'
                'relations:\n  enacts: [OB-001]\n---\n',
                encoding="utf-8",
            )
            (venture / "objectives").mkdir(parents=True, exist_ok=True)
            (venture / "objectives" / "OB-001.md").write_text(
                '---\nid: "OB-001"\nkind: "objective"\nstate: "draft"\n'
                'title: "Consume feed"\nlevel: unit\nhorizon: weekly\n'
                'specific: "s"\nmeasurable: "m"\nmental_model: "first_principles"\n'
                'relations:\n  aligns_to: [holding:IN-001]\n'
                '  depends_on: ["service:opportunity-recon:OB-001"]\n---\n',
                encoding="utf-8",
            )

            graph = loader.load_workspace_graph(home)
            self.assertIn("holding:IN-001", graph.entities)
            self.assertIn("service:opportunity-recon:OB-001", graph.entities)
            self.assertIn("venture:trading-ops:OB-001", graph.entities)

            idx = dag_engine.build(graph)
            vq = "venture:trading-ops:OB-001"
            sq = "service:opportunity-recon:OB-001"
            # venture OB depends on the service OB (cross-repo edge resolved).
            self.assertIn(sq, idx.deps.get(vq, set()))
            self.assertIn(vq, idx.dependents.get(sq, set()))
            # aligns_to holding initiative is also a dependency edge.
            self.assertIn("holding:IN-001", idx.deps.get(vq, set()))
            # service process enacts service OB -> OB depends on its machinery.
            self.assertIn("service:opportunity-recon:P-001", idx.deps.get(sq, set()))
            # resolve_node accepts bare and qualified ids (bare OB-001 is
            # ambiguous across repos -> deterministic shortest-qid pick).
            self.assertEqual(dag_engine.resolve_node(graph, "OB-001"), "venture:trading-ops:OB-001")

    def test_resolve_node_qualified_and_bare(self) -> None:
        nodes = [
            _node("OB-001", "objective", "venture:a"),
            _node("OB-001", "objective", "venture:b"),
            _node("P-001", "process", "venture:a"),
        ]
        graph = _graph(nodes, [])
        self.assertEqual(dag_engine.resolve_node(graph, "venture:b:OB-001"), "venture:b:OB-001")
        self.assertEqual(dag_engine.resolve_node(graph, "P-001"), "venture:a:P-001")
        # ambiguous bare id resolves deterministically (shortest qid tail)
        self.assertIsNotNone(dag_engine.resolve_node(graph, "OB-001"))
        self.assertIsNone(dag_engine.resolve_node(graph, "OB-999"))


class TestDagFindings(unittest.TestCase):
    def _objs(self, *specs) -> list[GraphNode]:
        return [_node(s[0], "objective", s[1] if len(s) > 1 else "venture:test",
                      s[2] if len(s) > 2 else "draft", fields=s[3] if len(s) > 3 else {})
                for s in specs]

    def test_self_loop_cycle(self) -> None:
        a = "venture:test:OB-001"
        g = _graph(
            self._objs(("OB-001",)),
            [_edge(a, "depends_on", a)],
        )
        idx = dag_engine.build(g)
        self.assertTrue(any("OB-001" in q for c in dag_engine.cycles(idx) for q in c))
        codes = _codes(dag_engine.dag_findings(idx))
        self.assertIn("DAG_CYCLE", codes)

    def test_two_node_cycle(self) -> None:
        a, b = "venture:test:OB-001", "venture:test:OB-002"
        g = _graph(self._objs(("OB-001",), ("OB-002",)),
                   [_edge(a, "depends_on", b), _edge(b, "depends_on", a)])
        idx = dag_engine.build(g)
        self.assertEqual(len(dag_engine.cycles(idx)), 1)
        self.assertIn("DAG_CYCLE", _codes(dag_engine.dag_findings(idx)))

    def test_cross_repo_three_node_cycle(self) -> None:
        a = "holding:IN-001"
        b = "service:svc:OB-001"
        c = "venture:v:OB-001"
        nodes = [
            _node("IN-001", "initiative", "holding", "chartered"),
            _node("OB-001", "objective", "service:svc", "active"),
            _node("OB-001", "objective", "venture:v", "active"),
        ]
        edges = [
            _edge(a, "depends_on", b, "holding"),
            _edge(b, "depends_on", c, "service:svc"),
            _edge(c, "depends_on", a, "venture:v"),
        ]
        g = _graph(nodes, edges)
        idx = dag_engine.build(g)
        self.assertEqual(len(dag_engine.cycles(idx)), 1)
        cyc = dag_engine.cycles(idx)[0]
        self.assertEqual(set(cyc), {a, b, c})
        self.assertIn("DAG_CYCLE", _codes(dag_engine.dag_findings(idx)))

    def test_dangling_edge_and_deadlock_missing(self) -> None:
        a = "venture:test:OB-001"
        g = _graph(self._objs(("OB-001",)), [_edge(a, "depends_on", "venture:test:OB-999")])
        idx = dag_engine.build(g)
        self.assertTrue(idx.dangling)
        codes = _codes(dag_engine.dag_findings(idx))
        self.assertIn("DAG_DANGLING_EDGE", codes)
        self.assertIn("DAG_BLOCKED_DEADLOCK", codes)

    def test_deadlock_on_retired_and_blocked_deps(self) -> None:
        a = "venture:test:OB-001"
        dead = "venture:test:OB-002"
        blk = "venture:test:OB-003"
        nodes = self._objs(("OB-001",), ("OB-002", "venture:test", "retired"), ("OB-003", "venture:test", "blocked"))
        g = _graph(nodes, [_edge(a, "depends_on", dead), _edge(a, "depends_on", blk)])
        findings = dag_engine.dag_findings(dag_engine.build(g))
        deadlocks = [f for f in findings if f.code == "DAG_BLOCKED_DEADLOCK"]
        self.assertTrue(any(f.severity == "error" for f in deadlocks))
        self.assertTrue(any(f.severity == "warning" for f in deadlocks))

    def test_depth_exceeded(self) -> None:
        # chain OB-001 <- OB-002 <- ... <- OB-008 (depth 8 > MAX_DEPTH 6)
        nodes = self._objs(*[(f"OB-{i:03}",) for i in range(1, 9)])
        edges = []
        for i in range(2, 9):
            edges.append(_edge(f"venture:test:OB-{i:03}", "decomposes_from", f"venture:test:OB-{i-1:03}"))
        idx = dag_engine.build(_graph(nodes, edges))
        viol = dag_engine.depth_violations(idx)
        self.assertTrue(viol)
        self.assertTrue(all(d > dag_engine.MAX_DEPTH for _, d in viol))
        self.assertIn("DAG_DEPTH_EXCEEDED", _codes(dag_engine.dag_findings(idx)))

    def test_gap_inversion_and_decomposition(self) -> None:
        root = "venture:test:OB-001"
        leaf = "venture:test:OB-002"
        rk = "venture:test:RK-001"
        nodes = self._objs(
            ("OB-001", "venture:test", "draft", {"priority": "P0", "level": "strategic"}),
            ("OB-002", "venture:test", "draft", {"level": "unit"}),
        ) + [
            _node("RK-001", "risk", "venture:test", "open", fields={"severity": "high"}),
        ]
        edges = [
            _edge(leaf, "decomposes_from", root),
            _edge(rk, "threatens", leaf),  # risk covers leaf, not root
        ]
        findings = dag_engine.dag_findings(dag_engine.build(_graph(nodes, edges)))
        inv = [f for f in findings if f.code == "GAP_INVERSION"]
        # root OB-001 is P0 with 0 risks -> inversion warning; RK-001 open w/o guard -> warning
        self.assertTrue(any(f.entity_id.endswith("OB-001") for f in inv))
        self.assertTrue(any(f.entity_id.endswith("RK-001") for f in inv))
        # OB-002 is a unit leaf -> no inversion; but OB-001 root has a child -> no decomp gap
        self.assertFalse(any(f.code == "GAP_DECOMPOSITION" and f.entity_id.endswith("OB-001") for f in findings))

        # root with no children and no KPI -> GAP_DECOMPOSITION
        solo = _graph(self._objs(("OB-001", "venture:test", "draft", {"level": "strategic"})), [])
        findings2 = dag_engine.dag_findings(dag_engine.build(solo))
        self.assertIn("GAP_DECOMPOSITION", _codes(findings2))

    def test_missing_process_proposals(self) -> None:
        covered = "venture:test:OB-001"
        bare = "venture:test:OB-002"
        proc = "venture:test:P-001"
        nodes = self._objs(("OB-001",), ("OB-002",)) + [
            _node("P-001", "process", "venture:test", "active"),
        ]
        edges = [
            _edge(proc, "enacts", covered),
            _edge("venture:test:OB-002", "depends_on", covered),  # downstream blocked count
        ]
        idx = dag_engine.build(_graph(nodes, edges))
        props = dag_engine.missing_process_proposals(idx)
        ids = {p["objective_id"] for p in props}
        self.assertIn("venture:test:OB-002", ids)
        self.assertNotIn("venture:test:OB-001", ids)
        p = next(p for p in props if p["objective_id"] == "venture:test:OB-002")
        self.assertEqual(p["repo"], "venture:test")
        self.assertIn("suggested_lane", p)
        self.assertIn("mental_model", p)
        self.assertGreaterEqual(p["blocking_downstream_count"], 0)


class TestComputeAttainment(unittest.TestCase):
    def _leaf_with_probe(self, *, direction="higher_is_better", target="100",
                         actual="", state="active", readings=None):
        ob = "venture:test:OB-001"
        kpi = "venture:test:KPI-001"
        nodes = [
            _node("OB-001", "objective", "venture:test", state),
            _node("KPI-001", "probe", "venture:test", "active",
                  fields={"kpi_direction": direction, "kpi_target": target,
                          "kpi_actual": actual, "target_value": f">= {target}"}),
        ]
        edges = [_edge(kpi, "measures", ob)]
        return dag_engine.build(_graph(nodes, edges)), readings or {}

    def test_unmeasured_leaf_is_none_never_fabricated(self) -> None:
        idx, _ = self._leaf_with_probe(actual="")
        res = dag_engine.compute_attainment(idx)
        r = res["venture:test:OB-001"]
        self.assertIsNone(r["attainment"])
        self.assertEqual(r["label"], "N/A (no KPI data)")
        self.assertEqual(r["status"], "unmeasured")

    def test_higher_and_lower_is_better(self) -> None:
        idx, rd = self._leaf_with_probe(direction="higher_is_better", target="100", actual="", readings={"venture:test:KPI-001": 40.0})
        self.assertEqual(dag_engine.compute_attainment(idx, rd)["venture:test:OB-001"]["attainment"], 40.0)
        idx2, rd2 = self._leaf_with_probe(direction="higher_is_better", target="100", actual="", readings={"venture:test:KPI-001": 250.0})
        self.assertEqual(dag_engine.compute_attainment(idx2, rd2)["venture:test:OB-001"]["attainment"], 100.0)
        idx3, rd3 = self._leaf_with_probe(direction="lower_is_better", target="5", actual="", readings={"venture:test:KPI-001": 10.0})
        self.assertEqual(dag_engine.compute_attainment(idx3, rd3)["venture:test:OB-001"]["attainment"], 50.0)
        idx4, rd4 = self._leaf_with_probe(direction="lower_is_better", target="5", actual="", readings={"venture:test:KPI-001": 0.0})
        self.assertEqual(dag_engine.compute_attainment(idx4, rd4)["venture:test:OB-001"]["attainment"], 100.0)

    def test_probe_field_actual_used_without_readings(self) -> None:
        idx, _ = self._leaf_with_probe(target="200", actual="50")
        self.assertEqual(dag_engine.compute_attainment(idx)["venture:test:OB-001"]["attainment"], 25.0)

    def test_weighted_parent_rollup_and_measured_ratio(self) -> None:
        root, c1, c2 = "venture:test:OB-001", "venture:test:OB-002", "venture:test:OB-003"
        nodes = [
            _node("OB-001", "objective", "venture:test", "active"),
            _node("OB-002", "objective", "venture:test", "active", fields={"weight": "1.0", "required": "true"}),
            _node("OB-003", "objective", "venture:test", "active", fields={"weight": "3.0", "required": "true"}),
            _node("KPI-002", "probe", "venture:test", "active",
                  fields={"kpi_direction": "higher_is_better", "kpi_target": "100", "kpi_actual": "50"}),
            _node("KPI-003", "probe", "venture:test", "active",
                  fields={"kpi_direction": "higher_is_better", "kpi_target": "100", "kpi_actual": "100"}),
        ]
        edges = [
            _edge(c1, "decomposes_from", root),
            _edge(c2, "decomposes_from", root),
            _edge("venture:test:KPI-002", "measures", c1),
            _edge("venture:test:KPI-003", "measures", c2),
        ]
        res = dag_engine.compute_attainment(dag_engine.build(_graph(nodes, edges)))
        parent = res[root]
        # (1.0*50 + 3.0*100) / 4.0 = 87.5
        self.assertEqual(parent["attainment"], 87.5)
        self.assertEqual(parent["measured_ratio"], 1.0)
        self.assertEqual(parent["children_measured"], 2)

    def test_unmeasured_children_drop_out_of_rollup_honestly(self) -> None:
        root, c1, c2 = "venture:test:OB-001", "venture:test:OB-002", "venture:test:OB-003"
        nodes = [
            _node("OB-001", "objective", "venture:test", "active"),
            _node("OB-002", "objective", "venture:test", "active", fields={"weight": "1.0"}),
            _node("OB-003", "objective", "venture:test", "active", fields={"weight": "1.0"}),
            _node("KPI-002", "probe", "venture:test", "active",
                  fields={"kpi_direction": "higher_is_better", "kpi_target": "100", "kpi_actual": "80"}),
        ]
        edges = [
            _edge(c1, "decomposes_from", root),
            _edge(c2, "decomposes_from", root),
            _edge("venture:test:KPI-002", "measures", c1),
        ]
        res = dag_engine.compute_attainment(dag_engine.build(_graph(nodes, edges)))
        parent = res[root]
        self.assertEqual(parent["attainment"], 80.0)  # only measured child counts
        self.assertEqual(parent["measured_ratio"], 0.5)
        self.assertEqual(parent["children_total"], 2)
        self.assertIsNone(res[c2]["attainment"])

    def test_required_blocked_and_dead_children_flip_parent(self) -> None:
        root, cb, cd, cu = ("venture:test:OB-00%d" % i for i in (1, 2, 3, 4))
        nodes = [
            _node("OB-001", "objective", "venture:test", "active"),
            _node("OB-002", "objective", "venture:test", "blocked", fields={"required": "true"}),
            _node("OB-003", "objective", "venture:test", "retired", fields={"required": "true"}),
            _node("OB-004", "objective", "venture:test", "active", fields={"required": "false"}),
        ]
        edges = [
            _edge(cb, "decomposes_from", root),
            _edge(cd, "decomposes_from", root),
            _edge(cu, "decomposes_from", root),
        ]
        res = dag_engine.compute_attainment(dag_engine.build(_graph(nodes, edges)))
        self.assertEqual(res[root]["status"], "blocked")  # blocked wins over dead
        # remove the blocked child -> dead required child yields at_risk
        g2 = _graph(nodes[0:1] + nodes[2:], [_edge(cd, "decomposes_from", root), _edge(cu, "decomposes_from", root)])
        res2 = dag_engine.compute_attainment(dag_engine.build(g2))
        self.assertEqual(res2[root]["status"], "at_risk")


class TestAlignsToAttainmentRollup(unittest.TestCase):
    """Phase 14 Step 1.1: holding IN-* initiatives roll up attainment from
    cross-repo goal-kind nodes linked via `aligns_to` (either endpoint)."""

    def _measured_ob(self, nid: str = "OB-001", ns: str = "venture:alpha",
                     *, attainment_probe: float = 50.0, state: str = "active",
                     fields: dict | None = None) -> tuple[list, list]:
        f = {"kpi_direction": "higher_is_better", "kpi_target": "100",
             "kpi_actual": str(attainment_probe)}
        f.update(fields or {})
        return (
            [_node(nid, "objective", ns, state, fields=f),
             _node(f"KPI-{nid}", "probe", ns, "active", fields=f)],
            [_edge(f"{ns}:KPI-{nid}", "measures", f"{ns}:{nid}")],
        )

    def test_initiative_rolls_up_aligned_cross_repo_ob(self) -> None:
        in_node = _node("IN-001", "initiative", "holding", "chartered")
        ob_nodes, ob_edges = self._measured_ob()
        # Link declared on the VENTURE side: OB aligns_to holding:IN-001
        edges = ob_edges + [_edge("venture:alpha:OB-001", "aligns_to", "holding:IN-001", ns="venture:alpha")]
        g = _graph([in_node] + ob_nodes, edges)
        res = dag_engine.compute_attainment(dag_engine.build(g))
        r = res["holding:IN-001"]
        self.assertEqual(r["attainment"], 50.0)
        self.assertEqual(r["aligned_total"], 1)
        self.assertEqual(r["aligned_measured"], 1)
        self.assertEqual(r["status"], "on_track")

    def test_link_declared_on_initiative_side_also_rolls_up(self) -> None:
        in_node = _node("IN-001", "initiative", "holding", "chartered")
        ob_nodes, ob_edges = self._measured_ob()
        edges = ob_edges + [_edge("holding:IN-001", "aligns_to", "venture:alpha:OB-001", ns="holding")]
        g = _graph([in_node] + ob_nodes, edges)
        res = dag_engine.compute_attainment(dag_engine.build(g))
        self.assertEqual(res["holding:IN-001"]["attainment"], 50.0)

    def test_zero_aligned_kpi_data_stays_na(self) -> None:
        in_node = _node("IN-001", "initiative", "holding", "chartered")
        ob_nodes, ob_edges = self._measured_ob(attainment_probe=0.0)
        # Strip the probe measurement so the OB is unmeasured.
        ob_nodes[0].fields["kpi_actual"] = ""
        ob_nodes[1].fields["kpi_actual"] = ""
        edges = ob_edges + [_edge("venture:alpha:OB-001", "aligns_to", "holding:IN-001", ns="venture:alpha")]
        g = _graph([in_node] + ob_nodes, edges)
        res = dag_engine.compute_attainment(dag_engine.build(g))
        r = res["holding:IN-001"]
        self.assertIsNone(r["attainment"])
        self.assertEqual(r["label"], "N/A (no KPI data)")
        self.assertEqual(r["aligned_total"], 1)
        self.assertEqual(r["aligned_measured"], 0)

    def test_required_blocked_aligned_child_flips_initiative(self) -> None:
        in_node = _node("IN-001", "initiative", "holding", "chartered")
        ob_nodes, ob_edges = self._measured_ob(state="blocked", fields={"required": "true"})
        edges = ob_edges + [_edge("venture:alpha:OB-001", "aligns_to", "holding:IN-001", ns="venture:alpha")]
        g = _graph([in_node] + ob_nodes, edges)
        res = dag_engine.compute_attainment(dag_engine.build(g))
        self.assertEqual(res["holding:IN-001"]["status"], "blocked")

    def test_objective_does_not_aggregate_aligns_to_peer(self) -> None:
        in_node = _node("IN-001", "initiative", "holding", "chartered")
        ob1_nodes, ob1_edges = self._measured_ob("OB-001", "venture:alpha", attainment_probe=80.0)
        ob2_nodes, ob2_edges = self._measured_ob("OB-002", "venture:beta", attainment_probe=20.0)
        edges = (ob1_edges + ob2_edges
                 + [_edge("venture:alpha:OB-001", "aligns_to", "venture:beta:OB-002", ns="venture:alpha")])
        g = _graph([in_node] + ob1_nodes + ob2_nodes, edges)
        res = dag_engine.compute_attainment(dag_engine.build(g))
        # OB-001 must NOT roll up OB-002 via aligns_to — the OB is the measured unit.
        self.assertEqual(res["venture:alpha:OB-001"]["attainment"], 80.0)
        self.assertEqual(res["venture:alpha:OB-001"]["aligned_total"], 0)
        self.assertEqual(res["venture:beta:OB-002"]["attainment"], 20.0)


class TestCriticalPathBottlenecksImpactFrontier(unittest.TestCase):
    def test_critical_path_longest_chain(self) -> None:
        # A <- B <- C <- D (each depends_on previous)
        nodes = [_node(f"OB-00{i}", "objective", "venture:test", "active") for i in range(1, 5)]
        edges = [
            _edge("venture:test:OB-002", "depends_on", "venture:test:OB-001"),
            _edge("venture:test:OB-003", "depends_on", "venture:test:OB-002"),
            _edge("venture:test:OB-004", "depends_on", "venture:test:OB-003"),
            _edge("venture:test:OB-003", "depends_on", "venture:test:OB-001"),  # shortcut
        ]
        idx = dag_engine.build(_graph(nodes, edges))
        cp = dag_engine.critical_path(idx)
        self.assertEqual(cp["length"], 4)
        self.assertEqual(cp["chain"][0], "venture:test:OB-001")
        self.assertEqual(cp["chain"][-1], "venture:test:OB-004")
        self.assertEqual(cp["cycles"], [])

    def test_top_bottlenecks_ranks_fanout(self) -> None:
        hub = "venture:test:P-001"
        nodes = [_node("P-001", "process", "venture:test", "active")] + [
            _node(f"OB-00{i}", "objective", "venture:test", "active") for i in range(1, 6)
        ]
        edges = [_edge(f"venture:test:OB-00{i}", "enacts", hub) for i in range(1, 6)]
        # wait: enacts is process->objective; reverse so OBs depend on hub via enacted_by? use depends_on instead
        edges = [_edge(f"venture:test:OB-00{i}", "depends_on", hub) for i in range(1, 6)]
        idx = dag_engine.build(_graph(nodes, edges))
        bn = dag_engine.top_bottlenecks(idx)
        self.assertEqual(bn[0]["qid"], hub)
        self.assertGreaterEqual(bn[0]["downstream_count"], 5)

    def test_impact_of_reverse_bfs_cross_repo(self) -> None:
        svc_p = "service:svc:P-001"
        v_ob = "venture:v:OB-001"
        h_in = "holding:IN-001"
        nodes = [
            _node("P-001", "process", "service:svc", "active"),
            _node("OB-001", "objective", "venture:v", "active"),
            _node("IN-001", "initiative", "holding", "chartered"),
        ]
        edges = [
            _edge(v_ob, "depends_on", svc_p, "venture:v"),
            # holding initiative depends on the venture objective -> downstream of the service process
            _edge(h_in, "depends_on", v_ob, "holding"),
        ]
        idx = dag_engine.build(_graph(nodes, edges))
        imp = dag_engine.impact_of(idx, "service:svc:P-001")
        self.assertTrue(imp["found"])
        self.assertIn(v_ob, imp["impacted"])
        self.assertIn(h_in, imp["impacted"])
        self.assertIn("venture:v", imp["by_repo"])
        self.assertIn("holding", imp["by_repo"])
        missing = dag_engine.impact_of(idx, "NOPE-1")
        self.assertFalse(missing["found"])

    def test_execution_frontier_ready_infra_waiting(self) -> None:
        ns = "venture:test"
        ready_ob, infra_ob, wait_ob, dep = (f"{ns}:OB-00{i}" for i in (1, 2, 3, 4))
        proc_ok = f"{ns}:P-001"
        nodes = [
            _node("OB-001", "objective", ns, "approved"),
            _node("OB-002", "objective", ns, "approved"),
            _node("OB-003", "objective", ns, "approved"),
            _node("OB-004", "objective", ns, "retired"),
            _node("P-001", "process", ns, "active"),
            _node("P-002", "process", ns, "retired"),
        ]
        edges = [
            _edge(proc_ok, "enacts", ready_ob),
            # OB-002's only process is retired -> blocked_by_missing_infra
            _edge(f"{ns}:P-002", "enacts", infra_ob),
            # OB-003 waits on retired OB-004
            _edge(wait_ob, "depends_on", dep),
        ]
        idx = dag_engine.build(_graph(nodes, edges))
        fr = dag_engine.execution_frontier(idx)
        ready_ids = {r["qid"] for r in fr["ready"]}
        infra_ids = {r["qid"] for r in fr["blocked_by_missing_infra"]}
        wait_ids = {r["qid"] for r in fr["waiting_on_deps"]}
        self.assertIn(ready_ob, ready_ids)
        self.assertIn(infra_ob, infra_ids)
        self.assertIn(wait_ob, wait_ids)
        w = next(r for r in fr["waiting_on_deps"] if r["qid"] == wait_ob)
        self.assertEqual(w["unmet"][0]["reason"], "dead:retired")
        # draft OBs never appear in the frontier
        draft = f"{ns}:OB-009"
        nodes.append(_node("OB-009", "objective", ns, "draft"))
        fr2 = dag_engine.execution_frontier(dag_engine.build(_graph(nodes, edges)))
        self.assertNotIn(draft, {r["qid"] for r in fr2["ready"] + fr2["blocked_by_missing_infra"] + fr2["waiting_on_deps"]})

    def test_execution_frontier_waiting_on_dead_dep(self) -> None:
        ns = "venture:test"
        ob, dep = f"{ns}:OB-001", f"{ns}:OB-002"
        nodes = [
            _node("OB-001", "objective", ns, "approved"),
            _node("OB-002", "objective", ns, "retired"),
            _node("P-001", "process", ns, "active"),
        ]
        edges = [
            _edge(f"{ns}:P-001", "enacts", ob),
            _edge(ob, "depends_on", dep),
        ]
        fr = dag_engine.execution_frontier(dag_engine.build(_graph(nodes, edges)))
        waiting = fr["waiting_on_deps"]
        self.assertEqual(len(waiting), 1)
        self.assertEqual(waiting[0]["unmet"][0]["reason"], "dead:retired")


class TestDeepGraphPerformance(unittest.TestCase):
    def test_1000_node_dag_no_recursionerror_under_1s(self) -> None:
        ns = "venture:stress"
        n = 1000
        nodes = [_node(f"OB-{i:04}", "objective", ns, "active") for i in range(n)]
        edges: list[GraphEdge] = []
        # binary-tree decomposition (depth ~10) + a long dependency chain
        for i in range(1, n):
            parent = (i - 1) // 2
            edges.append(_edge(f"{ns}:OB-{i:04}", "decomposes_from", f"{ns}:OB-{parent:04}"))
        for i in range(1, n):
            edges.append(_edge(f"{ns}:OB-{i:04}", "depends_on", f"{ns}:OB-{i-1:04}") if i % 7 == 0 else
                         _edge(f"{ns}:OB-{i:04}", "depends_on", f"{ns}:OB-{max(0, i-3):04}"))
        g = _graph(nodes, edges)
        t0 = time.perf_counter()
        idx = dag_engine.build(g)
        t_build = time.perf_counter() - t0
        t0 = time.perf_counter()
        cp = dag_engine.critical_path(idx)
        t_cp = time.perf_counter() - t0
        t0 = time.perf_counter()
        att = dag_engine.compute_attainment(idx)
        t_att = time.perf_counter() - t0
        t0 = time.perf_counter()
        bn = dag_engine.top_bottlenecks(idx, limit=5)
        t_bn = time.perf_counter() - t0
        self.assertLess(t_build + t_cp + t_att + t_bn, 1.0,
                        f"too slow: build={t_build:.3f} cp={t_cp:.3f} att={t_att:.3f} bn={t_bn:.3f}")
        self.assertGreater(cp["length"], 0)
        self.assertEqual(len(att), n)
        self.assertTrue(bn)


class _CliHarness:
    """Run `holon` CLI commands against a temp home capturing stdout."""

    @staticmethod
    def run(home: Path, *argv: str) -> tuple[int, str]:
        buf = io.StringIO()
        with redirect_stdout(buf):
            try:
                rc = cli.main(["--home", str(home), *argv])
            except SystemExit as e:
                rc = int(e.code or 0)
        return rc, buf.getvalue()


def _write_ob(repo: Path, oid: str, title: str, state: str = "draft", extra: str = "") -> None:
    d = repo / "objectives"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{oid.lower()}.md").write_text(
        f"---\nid: {oid}\nkind: objective\nstate: {state}\ntitle: {title}\n"
        f"level: unit\nhorizon: weekly\nspecific: s\nmeasurable: m\n{extra}---\n\n# {title}\n",
        encoding="utf-8",
    )


class TestCliAndSurfaces(unittest.TestCase):
    def _home(self, root: Path) -> tuple[Path, Path]:
        home = root / "home"
        init_workspace(home, init_git=False)
        v = scaffold_venture(home, "trading-ops", init_git=False)
        _write_ob(v, "OB-001", "Parent objective", state="approved",
                  extra='mental_model: "first_principles"\npriority: "P1"\n')
        _write_ob(v, "OB-002", "Child objective", state="draft",
                  extra='decomposes_from: "OB-001"\nmental_model: "inverse"\n')
        (v / "objectives" / "risks").mkdir(parents=True, exist_ok=True)
        (v / "objectives" / "risks" / "rk-001.md").write_text(
            '---\nid: "RK-001"\nkind: risk\nstate: open\ntitle: "fail mode"\n'
            'severity: high\nmitigation_status: unmitigated\n'
            'relations:\n  threatens: [OB-001]\n---\n',
            encoding="utf-8",
        )
        return home, v

    def test_graph_dag_impact_critical_path_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home, _v = self._home(Path(td))
            rc, out = _CliHarness.run(home, "graph", "dag", "--json")
            self.assertEqual(rc, 0)
            payload = json.loads(out)
            self.assertIn("critical_path", payload)
            self.assertIn("top_bottlenecks", payload)
            self.assertIn("frontier", payload)
            self.assertIn("attainment", payload)
            self.assertIn("missing_process_proposals", payload)

            rc, out = _CliHarness.run(home, "graph", "critical-path", "--json")
            self.assertEqual(rc, 0)
            cp = json.loads(out)
            self.assertIn("chain", cp)
            self.assertIn("length", cp)

            rc, out = _CliHarness.run(home, "graph", "impact", "OB-001", "--json")
            self.assertEqual(rc, 0)
            imp = json.loads(out)
            self.assertTrue(imp["found"])
            self.assertGreaterEqual(imp["count"], 0)

            rc, out = _CliHarness.run(home, "graph", "dag")
            self.assertEqual(rc, 0)
            self.assertIn("critical_path", out)
            self.assertIn("top_bottlenecks", out)

    def test_graph_decompose_always_writes_draft(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home, v = self._home(Path(td))
            rc, out = _CliHarness.run(
                home, "graph", "decompose", "trading-ops",
                "--id", "OB-001", "--title", "Reduce application latency",
                "--model", "inverse", "--json",
            )
            self.assertEqual(rc, 0)
            payload = json.loads(out)
            self.assertEqual(payload["state"], "draft")
            self.assertEqual(payload["mental_model"], "inverse")
            # the scaffolded file must exist and declare state: draft — never approved
            written = Path(payload["path"])
            self.assertTrue(written.is_file())
            text = written.read_text(encoding="utf-8")
            self.assertIn('state: draft', text)
            self.assertNotIn('state: "approved"', text)
            self.assertNotIn("state: approved", text)
            # decompose under holding is refused
            rc2, _ = _CliHarness.run(home, "graph", "decompose", "holding",
                                     "--id", "IN-001", "--title", "x")
            self.assertNotEqual(rc2, 0)

    def test_validator_report_includes_dag_findings(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home, v = self._home(Path(td))
            # introduce a cross-repo-style cycle inside the venture
            _write_ob(v, "OB-003", "Cycle A", state="draft",
                      extra='depends_on: "OB-004"\n')
            _write_ob(v, "OB-004", "Cycle B", state="draft",
                      extra='depends_on: "OB-003"\n')
            graph = loader.load_workspace_graph(home)
            report = validator.validate_workspace(graph)
            codes = _codes(report.findings)
            self.assertIn("DAG_CYCLE", codes)

    def test_board_pack_brief_and_evolution_brief_dag_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home, _v = self._home(Path(td))
            pack = board.generate_board_pack(
                home, now=datetime(2026, 12, 21, tzinfo=timezone.utc), write_files=True,
            )
            bp = pack["board_pack"]
            self.assertIn("dag", bp)
            self.assertIn("critical_path_length", bp["dag"])
            self.assertIn("missing_process_proposals", bp["dag"])
            pack_dir = home / "holding" / "board" / "packs"
            pack_md = next(pack_dir.glob("*/BOARD_PACK.md"))
            text = pack_md.read_text(encoding="utf-8")
            self.assertIn("DAG Critical Path", text)
            self.assertIn("Missing-Process Proposals", text)
            # E315-style leak guard: no secrets/key material in pack artifacts
            for artifact in pack_dir.rglob("*"):
                if artifact.is_file():
                    blob = artifact.read_text(encoding="utf-8", errors="ignore")
                    self.assertNotIn("PRIVATE KEY", blob)
                    self.assertNotIn("chair_key =", blob)

            brief = compile_evolution_brief("hod", "trading-ops", dag_context(home, "trading-ops"))
            self.assertIn("Missing-Process Proposals", brief)
            self.assertIn("DAG:", brief)

            # capabilities brief carries the dag block + honest frontier line
            from holon.capabilities.brief import compile_brief
            cb = compile_brief(home, altitude="hod", scope="trading-ops")
            self.assertIn("dag", cb)
            self.assertIn("frontier", cb["dag"])
            self.assertIn("DAG frontier", cb["markdown"])

            # exec view exposes dag metrics to the web console objectives pane
            from holon.ux.exec_views import objectives_and_gaps
            view = objectives_and_gaps(home, venture="trading-ops")
            self.assertIn("dag", view)
            self.assertIn("critical_path", view["dag"])
            self.assertIn("missing_process_proposals", view["dag"])


if __name__ == "__main__":
    unittest.main()
