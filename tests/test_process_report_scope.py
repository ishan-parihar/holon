"""Regression: dept reports must not leak another scope's process ids.

Live defect (2026-12-21, `brief --altitude ceo`): the `venture:oss-growth`
row read `drift=service:opportunity-recon:PR-003`. Every repo declares its
own `PR-003`; `scope_process_reports` iterated the venture's node but
`collect_process_report` re-resolved the bare id through `_find_process`,
whose suffix match returned the alphabetically-first repo's node — the
service's `service:opportunity-recon:PR-003` — so its qid (and mode drift)
was attributed to the venture row.
"""

from __future__ import annotations

import unittest
from pathlib import Path

from holon.graph.models import GraphNode, WorkspaceGraph
from holon.execution import process_report as pr


def _proc(ns: str, pid: str) -> GraphNode:
    return GraphNode(
        id=pid, qid=f"{ns}:{pid}", ns=ns, kind="process", state="active",
        title=f"{ns} {pid}", path=f"{ns}/processes/{pid}.md",
        fields={"mode": "deterministic"},
    )


def _graph() -> WorkspaceGraph:
    g = WorkspaceGraph(home=Path("/nonexistent"),
                       repos={"service:opportunity-recon": Path("/x"),
                              "venture:oss-growth": Path("/y")})
    # Insertion order puts the service first, mirroring the live defect:
    # the unscoped suffix match must not win over the scoped one.
    for ns in ("service:opportunity-recon", "venture:oss-growth"):
        n = _proc(ns, "PR-003")
        g.entities[n.qid] = n
    return g


_RUN_STATS = {"PR-003": {"runs": 5, "succeeded": 4, "success_rate": 0.8,
                         "lane": "agentic", "deterministic_runs": 1,
                         "failure_classes": [], "last_run_at": "2026-01-02"}}


class ScopedProcessReportTest(unittest.TestCase):
    def test_each_scope_reports_only_its_own_process(self):
        g = _graph()
        for ns, scope in (("venture:oss-growth", "venture:oss-growth"),
                          ("service:opportunity-recon", "service:opportunity-recon")):
            data = pr.build_dept_report(g, scope, ns=ns, run_stats=_RUN_STATS)
            self.assertEqual(len(data["processes"]), 1, scope)
            self.assertEqual(data["processes"][0]["process_id"], f"{ns}:PR-003")
            self.assertEqual(data["mode_drift"], [f"{ns}:PR-003"], scope)

    def test_find_process_prefers_scoped_namespace(self):
        g = _graph()
        node = pr._find_process(g, "PR-003", ns="venture:oss-growth")
        self.assertIsNotNone(node)
        self.assertEqual(node.qid, "venture:oss-growth:PR-003")
        # Unscoped callers keep the legacy suffix-match behaviour.
        node = pr._find_process(g, "PR-003")
        self.assertIsNotNone(node)

    def test_collect_process_report_scoped_by_ns(self):
        g = _graph()
        rep = pr.collect_process_report(
            g, "PR-003", scope="venture:oss-growth",
            run_stats=_RUN_STATS, ns="venture:oss-growth")
        self.assertEqual(rep.process_id, "venture:oss-growth:PR-003")
        self.assertTrue(any("mode drift" in n for n in rep.notes))


if __name__ == "__main__":
    unittest.main()
