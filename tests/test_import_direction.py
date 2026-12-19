"""The import-direction gate (H23's F1; `2026-11-19-outline-plan-remaining-gaps.md` W5.3).

ARCHITECTURE.md draws a DAG and nothing checked it. The audit named two edges running against the
declared direction; the pack's first run found sixteen and a five-layer cycle. That is the point of
the row: a layer diagram nobody can falsify is decoration.

These tests pin the PACK, not the graph -- the graph's reconciliation is a separate decision (which
side is wrong), and a test that asserted "there are no reverse edges" would fail the moment someone
fixed one honestly.

Three things are load-bearing:

  1. **The pack sees the real edges.** If the AST walk broke, the pack would report a clean tree and
     every other assertion here would pass vacuously. So the first test counts real edges.
  2. **A planted bad import fails.** A pack that cannot fail is not a gate.
  3. **Relative imports resolve.** A pack that skipped `from ..core import db` would miss the edges
     that matter most, since half the kernel uses them.
"""

import ast
import unittest
from pathlib import Path

from holon.integrity import imports


class ThePackSeesTheTree(unittest.TestCase):
    def test_it_finds_a_substantial_number_of_real_edges(self):
        """The vacuity guard. A broken AST walk or a wrong root reports zero and passes everything."""
        es = imports.edges()
        self.assertGreater(len(es), 100, f"only {len(es)} edges found; the walk is broken")

    def test_every_reported_edge_names_a_real_file(self):
        for where, _, _, _, _ in imports.reverse_edges():
            self.assertTrue((imports.PKG.parent / where).is_file(),
                            f"{where} is not a file the pack should be naming")

    def test_the_audit_s_two_named_edges_are_reconciled(self):
        """Phase 1 resolved both originally audited upward edges:
        - `context.py -> work` moved under `TYPE_CHECKING`
        - `doctor.py -> service` moved to `kernel_lib.operation_commands`
        """
        rev = {(w, m) for w, _, m, _, _ in imports.reverse_edges()}
        self.assertNotIn(("holon/capabilities/context.py", "holon.execution.work"), rev)
        self.assertNotIn(("holon/integrity/doctor.py", "holon.execution.service"), rev)

    def test_no_runtime_import_cycles_exist_in_holon(self):
        """Permanent Phase 1 Tarjan AST zero-cycle gate over all non-vendor holon modules."""
        sccs = imports.runtime_sccs()
        self.assertEqual(sccs, [], f"runtime import cycles detected: {sccs}")

    def test_a_coarse_layer_cycle_has_no_unacknowledged_edges(self):
        # Module-level Tarjan SCCs are strictly empty (`runtime_sccs() == []`). Any coarse
        # package-level pair (`execution <-> integrity`) involves only acknowledged edges so
        # `findings()` remains empty.
        self.assertEqual(imports.findings(), [])


class TheRankingIsWhatTheDiagramSays(unittest.TestCase):
    def test_core_and_bylaws_are_the_bottom_layer(self):
        self.assertEqual(imports._RANK["core"], 0)
        self.assertEqual(imports._RANK["bylaws"], 0,
                         "bylaws is data every layer reads; ranking it above capabilities invented "
                         "five false reverse edges in the first version of this pack")

    def test_execution_sits_above_capabilities_and_integrity(self):
        self.assertGreater(imports._RANK["execution"], imports._RANK["capabilities"])
        self.assertGreater(imports._RANK["execution"], imports._RANK["integrity"])

    def test_unranked_directories_produce_no_layer(self):
        for name in ("tools", "migrations", "skills", "vendor"):
            self.assertIsNone(imports._layer_of(f"holon.{name}.thing"),
                              f"holon/{name} is not a layer in ARCHITECTURE.md")
        self.assertIsNone(imports._layer_of("holon"),
                          "the package root is not a layer")


class TheAnalysisRules(unittest.TestCase):
    """The pure functions, against synthetic edges -- a fixture, not the tree."""

    # capabilities -> core is DOWNWARD (rank 1 to 0); the other two are UPWARD (1->2 and 1->2).
    # The first version of this fixture labelled capabilities -> execution "downward" and the test
    # failed for the right reason -- the rank model was right and the fixture was wrong.
    E = [("a.py", "capabilities", "holon.core.db", "core", "module"),
         ("b.py", "capabilities", "holon.execution.work", "execution", "module"),
         ("c.py", "integrity", "holon.execution.service", "execution", "module")]

    def test_a_downward_edge_is_not_reverse(self):
        self.assertEqual(imports.reverse_edges(self.E[:1]), [],
                         "capabilities -> core is the intended direction")

    def test_an_upward_edge_is_reverse(self):
        rev = imports.reverse_edges(self.E)
        self.assertEqual(len(rev), 2, "capabilities->execution and integrity->execution are both up")

    def test_a_same_layer_edge_is_not_reverse(self):
        same = [("x.py", "integrity", "holon.integrity.doctor", "integrity", "module")]
        self.assertEqual(imports.reverse_edges(same), [],
                         "a layer importing its own module is the normal case")


class RelativeImportsResolve(unittest.TestCase):
    def test_a_relative_import_resolves_to_an_absolute_own_module(self):
        import tempfile

        root = Path(tempfile.mkdtemp(prefix="holon-imports-"))
        pkg = root / "holon" / "capabilities"
        pkg.mkdir(parents=True)
        (root / "holon" / "__init__.py").write_text("")
        (pkg / "__init__.py").write_text("")
        f = pkg / "mod.py"
        f.write_text("from ..core import db\nfrom ...holon import x\n")
        # point the module at the fixture root
        original = imports.PKG
        imports.PKG = root / "holon"
        try:
            got = imports.imports_of(f)
        finally:
            imports.PKG = original
        self.assertIn(("holon.core", "module"), got,
                      "from ..core import db in holon/capabilities/mod.py must resolve to holon.core")


class ThePlantedBadImport(unittest.TestCase):
    """The gate has to be able to fail. A pack that reports only what is already true is a mirror."""

    def test_a_planted_reverse_edge_is_caught(self):
        import tempfile

        root = Path(tempfile.mkdtemp(prefix="holon-planted-"))
        (root / "holon" / "core").mkdir(parents=True)
        (root / "holon" / "capabilities").mkdir(parents=True)
        (root / "holon" / "__init__.py").write_text("")
        (root / "holon" / "core" / "__init__.py").write_text("")
        (root / "holon" / "capabilities" / "__init__.py").write_text("")
        (root / "holon" / "core" / "db.py").write_text("x = 1\n")
        bad = root / "holon" / "core" / "sneaky.py"
        bad.write_text("from holon.execution.service import Kernel\n")

        original = imports.PKG
        imports.PKG = root / "holon"
        try:
            rev = imports.reverse_edges()
        finally:
            imports.PKG = original
        self.assertTrue(any(m == "holon.execution.service" for _, _, m, _, _ in rev),
                        "a core module importing execution was not caught")

    def test_the_registry_entry_is_a_faithful_pipe(self):
        """The wiring, not just the analysis.

        This test used to assert that `lint.run(packs=['imports'])` surfaces `import.reverse` --
        true when the pack still reported the two deliberate edges, and false now that the tree is
        reconciled. A test whose premise is "the tree is still defective" has to be replaced rather
        than deleted when the defect is fixed, so this one checks the pipe instead: whatever
        `findings()` says, `lint.pack_imports` must hand the same rows to `Findings` unchanged.
        """
        from holon.integrity import lint
        from holon.integrity.lint import Findings

        self.assertIn("imports", lint.PACKS, "the pack is not registered; nothing runs it")

        f = Findings()
        lint.pack_imports(None, f)
        self.assertEqual([(r["severity"], r["rule"], r["where"], r["message"]) for r in f],
                         imports.findings(),
                         "lint.pack_imports drops or rewrites what the analysis found")

class LazyImportsAreNotEdges(unittest.TestCase):
    """The distinction the first version of the pack got wrong, and the architecture depends on.

    Every `from holon.cli import ...` site in the kernel is inside a function, and that is
    deliberate: a module-scope import of the interface layer would make "layer" a description rather
    than a boundary. A pack that reported lazy imports as reverse edges called the pattern that keeps
    the layers usable a defect -- five false findings, measured.
    """

    def test_the_kernels_cli_imports_are_all_lazy(self):
        # F6 split service.py into kernel_lib/kernel_housekeeping/kernel_dispatch; the lazy cli
        # import now lives in one of the mixins, so the guard scans the whole execution package's
        # kernel files rather than the one file it used to sit in.
        exdir = imports.PKG / "execution"
        files = [exdir / "service.py"] + sorted(exdir.glob("kernel_*.py"))
        cli, scoped = [], []
        for f in files:
            for m, sc in imports.imports_of(f):
                if m == "holon.cli":
                    cli.append(sc)
                    scoped.append(f.name)
        # Phase 1 moved `_instance_relative` to L0 `holon.core.paths`, eliminating the kernel's
        # `cli` import altogether. Assert no module-scope `cli` import ever returns.
        self.assertLessEqual(set(cli), {"lazy"},
                             f"a module-scope cli import in execution is exactly the error the pack "
                             f"names (in {scoped})")

    def test_a_lazy_upward_import_is_not_a_reverse_edge(self):
        lazy = [("x.py", "capabilities", "holon.execution.work", "execution", "lazy")]
        self.assertEqual(imports.reverse_edges(lazy), [],
                         "a function-local import breaks a cycle; it does not declare a dependency")

    def test_no_interface_errors_exist_in_the_tree(self):
        """And when one appears, it is an error rather than a warning."""
        self.assertEqual(imports.interface_errors(), [],
                         "a module-scope cli/mcp import appeared: the interface layer is breached")


class TheInterfaceRuleCanFire(unittest.TestCase):
    """A rule that has never fired is not a rule. There are zero interface errors in the tree today,
    so the only way to know the check works is to plant one -- the same discipline the other packs
    follow, and the mutation check that killed this rule left the suite green until this existed.
    """

    def test_a_module_scope_cli_import_from_a_lower_layer_is_an_error(self):
        import shutil
        import tempfile

        root = Path(tempfile.mkdtemp(prefix="holon-iface-"))
        try:
            for d in ("core", "capabilities", "execution", "integrity"):
                (root / "holon" / d).mkdir(parents=True)
                (root / "holon" / d / "__init__.py").write_text("")
            (root / "holon" / "__init__.py").write_text("")
            # cli imports integrity back (a legal downward edge), so the planted upward edge also
            # closes a cycle. Without this the cycle rule can never fire and a mutation that deletes
            # it goes unnoticed -- measured: that mutation left the suite green.
            # W1-3: the CLI is a package now. Keep the planted upward edge module-scope so the
            # interface and cycle rules still see the same import path as production.
            (root / "holon" / "cli").mkdir(parents=True)
            (root / "holon" / "cli" / "__init__.py").write_text(
                "import holon.integrity.sneaky\nREGISTRY = []\n")
            (root / "holon" / "integrity" / "sneaky.py").write_text(
                "from holon.cli import REGISTRY\n")

            original = imports.PKG
            imports.PKG = root / "holon"
            try:
                bad = imports.interface_errors()
                rows = imports.findings()
            finally:
                imports.PKG = original

            self.assertTrue(any(e[2] == "holon.cli" for e in bad),
                            "a module-scope cli import from integrity was not caught")
            self.assertIn("import.interface", {r[1] for r in rows},
                          "and the pack must report it as an error, not a warning")
            self.assertEqual([r[0] for r in rows if r[1] == "import.interface"], ["error"])
            self.assertIn("import.cycle", {r[1] for r in rows},
                          "the planted upward edge closes a cycle; an unreported cycle is a dead rule")
        finally:
            shutil.rmtree(root, ignore_errors=True)


class TheReconciledShapeIsAsserted(unittest.TestCase):
    """Falsifier 5 in the plan: these edges are deliberate, so the DOC is what was wrong.

    ARCHITECTURE.md now records `integrity` as cross-cutting and `capabilities -> execution` as the
    Work type. The pack asserts that shape instead of reporting it back as a finding -- and asserts
    it in both directions, because an allowlist that only ever shrinks is how a deliberate
    dependency quietly disappears while the document still describes it.

    `DELIBERATE_UPWARD` names MODULES, not layers: `doctor.py` reads three of `holon.execution`
    at module scope (`org`, `autonomy`, `service`), so it is three entries beside
    `context.py`'s one -- four, and each is asserted here. The earlier wording said "the two
    edges", which was true of the layers and false of the allowlist; a name that misstates its
    invariant is how the next reader misreads it.
    """

    def test_every_acknowledged_edge_still_exists(self):
        up = {(w, m) for w, _, m, _, _ in imports.reverse_edges()}
        for pair in imports.DELIBERATE_UPWARD:
            self.assertIn(pair, up,
                          f"{pair} is documented as deliberate but is gone from the code")

    def test_there_are_no_upward_edges_beyond_the_acknowledged(self):
        self.assertEqual(imports.unacknowledged(), [],
                         "a third module-scope upward edge appeared and nobody has ruled on it")

    def test_a_new_upward_edge_is_reported(self):
        extra = list(imports.edges("module")) + [
            ("holon/integrity/newthing.py", "integrity", "holon.cli", "cli", "module")]
        self.assertEqual(len(imports.unacknowledged(extra)), 1,
                         "an unacknowledged upward edge must be a finding")

    def test_a_healthy_tree_produces_no_findings_from_this_pack(self):
        """The gate is green on the shape the architecture actually has."""
        self.assertEqual(imports.findings(), [],
                         "the pack still reports the two deliberate edges as findings")
