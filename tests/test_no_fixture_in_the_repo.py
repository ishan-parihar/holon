"""A test that plants its fixture must plant it out of the way.

Measured 2026-10-24, by running the suite and watching what it left behind.
`test_bylaws.Bylaws.test_the_reachable_command_question_does_not_depend_on_the_cwd` builds its
fixture with `Path(self.tmp.name) / "dept"`. `KernelCase.tmp` is already a `Path`, so `.name` is
its **final component** rather than the whole path: `Path("holon-test-abc")` is relative, and
`mkdir(parents=True)` then writes `./holon-test-abc/dept/bin/tool` into whatever the cwd is --
which, for a suite run from the repository root, is the repository itself. Every assertion passed
throughout, because the resolver genuinely is cwd-independent, so the only signal was the
directory itself.

The test's own docstring read "With `bin/tool` present in the repo root", which is why the leak
survived: it looks like the intent. It is not -- the intent is a relative command that must not
resolve, and the file belongs beside every other fixture the suite makes, in the temporary
directory.

This guard does not rewrite that test. It states the invariant it broke: a test may create
anything in the temp directory and nothing in the repo, and the check is done by running the
offending test in a working directory of the guard's own and measuring both that directory and
the repository root. A relative `Path` whose `mkdir` lands in the tree is caught whatever file it
is in.

The owning session fixed the line while this guard was being written (their commit changed
`Path(self.tmp.name) / "dept"` to `self.tmp / "dept"`), so both halves pass today -- which is the
point of writing them as measured checks rather than as an assertion about a file. The second
guard reads the shape out of the suite's own AST, so the day someone writes it again, in any
file, the suite says so before the directory appears.
"""

import ast
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


class NoFixtureInTheRepo(unittest.TestCase):
    def test_the_cwd_flip_test_plants_its_fixture_outside_the_repository(self):
        """The cwd-flip test's fixture is relative, so it lands in the cwd. Run it in a working
        directory of this guard's own and measure both that directory and the repository root:
        neither may gain a directory, or a test has planted its fixture somewhere it will rot.

        Counted rather than spotted, because the leak's shape is stable: `holon-test-<run>/`
        with a `dept/bin/tool` inside it, one per run.

        **Why the cwd is controlled rather than the aftermath cleaned up.** The defect is a
        relative `Path` resolving against the cwd, so the cwd is the mechanism. Three earlier
        versions of this guard tried to clean up after the fact and each was measured and
        rejected: (1) removing everything that appeared during the subprocess deleted a
        *concurrent* session's fixture too, because another session was running the same suite in
        this same tree (verified with `ps`) and writes the identical directory; (2) filtering by
        content (`dept/bin/tool`) separated nothing, since it is the same test writing the same
        shape; (3) sniffing the subprocess's stdout for the directory name found nothing at all,
        because the leaked test prints no identifier -- that version was worse than the defect,
        reporting OK with a leaked directory left behind. Running the test in a directory the
        guard created makes all three moot: the repository is only read, never written.

        The sandbox is named per run, because a fixed name is shared by two concurrent workers and
        one then sees the other's fixture in its own before/after (measured with a leftover
        planted by a simulated second worker)."""
        def planted(where):
            return sorted(p.name for p in Path(where).glob("holon-test-*") if p.is_dir())

        # a private working directory of this run's own, removed by cleanup
        sandbox = Path(tempfile.mkdtemp(prefix=f"fixture-guard-{REPO.name}-"))
        self.addCleanup(shutil.rmtree, sandbox, ignore_errors=True)

        repo_before = planted(REPO)
        sandbox_before = planted(sandbox)
        proc = subprocess.run(
            [sys.executable, "-m", "unittest",
             "tests.test_bylaws.BylawsManifest.test_the_reachable_command_question_does_not_depend_on_the_cwd"],
            cwd=str(sandbox), capture_output=True, text=True, timeout=900,
            env={**os.environ, "PYTHONPATH": str(REPO)},
        )
        self.assertEqual(0, proc.returncode, proc.stderr[-1500:])

        # The repository root is the thing that matters: measured on its own, and it may not gain
        # a directory whatever the suite does.
        self.assertEqual(repo_before, planted(REPO),
                         "the repository root gained a directory: whatever the suite planted there "
                         "is not cleaned up")
        # And the defect is still observable where the relative path now resolves: a fixture in
        # the working directory means the path is still relative.
        self.assertEqual(sandbox_before, planted(sandbox),
                         "a test planted its fixture in the working directory it was run in: "
                         f"{sorted(set(planted(sandbox)) - set(sandbox_before))} appeared. A Path "
                         "built from `.name` is relative, so it lands in the cwd -- build it from "
                         "the temporary directory instead, and clean up in tearDown")

    def test_no_path_in_the_suite_is_built_from_a_directory_name(self):
        """The defect is one shape: `Path(some_tmp.name)`. `KernelCase.tmp` is already absolute,
        so `.name` takes the final component and throws the rest away -- and a relative Path
        resolves against the cwd rather than the temp dir. Nothing in the suite may do it.

        The scan reads code, not prose: this file discusses the shape to name it, so it is
        excluded from its own check, and the parse is an AST walk rather than a pattern that would
        match the sentence describing the pattern."""
        hits = []
        for path in sorted((REPO / "tests").glob("*.py")):
            if path.name == Path(__file__).name:
                continue
            try:
                tree = ast.parse(path.read_text())
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                if not (isinstance(func, ast.Name) and func.id == "Path" and node.args):
                    continue
                arg = node.args[0]
                # Path(X.name) where X mentions the temp directory
                if (isinstance(arg, ast.Attribute) and arg.attr == "name"
                        and "tmp" in ast.dump(arg.value)):
                    hits.append(f"{path.name}:{node.lineno}")
        self.assertEqual([], hits,
                         "a relative Path is built from a temp directory's name: "
                         + ", ".join(hits) + ". Build it from the directory itself (it is "
                         "already absolute), and remove the fixture in tearDown")


class AReprIsNeverAHomePath(unittest.TestCase):
    """A Home object stringified carries its repr, and the repr is a cwd-relative path.

    Measured 2026-10-25, by running the suite and reading what it left behind: the
    isolation module's `test_the_printed_sequence_numbers_every_step_it_prints` passed
    `--home str(self.home)` to a subprocess, where `self.home` is a **Home object**.
    The repr -- `Home(root=PosixPath('/home/...'))` -- resolves as a relative path
    (slashes and all), and the kernel's bootstrap `ensure()` then built **whole
    instance trees in the repository root**, one per run, tracked by a later `git add
    -A` into an unpushed commit. The assertion passed throughout, because the CLI
    built its phantom instance happily and the plan printed numbered steps either way.

    Two guards, one per layer, both measured:

    - the kernel refuses the shape by name: `Home.resolve` raises `HomeNotSet` for a
      string that starts with `Home(`, naming the fix (`str(home.root)`). Fail-closed
      at the boundary where the phantom tree is born.
    - the suite scans its own AST for `str(X)` where `X` names a Home, so the next
      test that passes a Home object where a path goes is caught before the directory
      appears. (The bridge corpus scan is how this leak was told apart from a
      directory-left-over: run alone, the bridge module planted nothing.)
    """

    def test_the_kernel_refuses_a_home_repr_as_a_home_path(self):
        from holon.core.paths import Home, HomeNotSet
        with self.assertRaises(HomeNotSet) as m:
            Home.resolve("Home(root=PosixPath('/tmp/nowhere'))")
        self.assertIn("str(home.root)", str(m.exception),
                      "the refusal must name the fix, not just the shape")

    def test_no_test_passes_a_home_object_where_a_path_goes(self):
        """str(X.home) -- a Home object's attribute -- yields the repr when stringified, and
        the repr bootstraps a phantom instance in the cwd. The guard reads the suite's AST for
        that shape in a path argument position (`--home`, HOLON_HOME); a local `home` that is a
        Path is fine (test_adapters.py:222, test_integrity.py:522 use the name legitimately)."""
        import ast as _ast
        hits = []
        for path in sorted((REPO / "tests").glob("*.py")):
            if path.name == Path(__file__).name:
                continue
            try:
                tree = _ast.parse(path.read_text())
            except SyntaxError:
                continue
            for node in _ast_mod.walk(tree):
                if not (isinstance(node, _ast.Call) and isinstance(node.func, _ast_mod.Name)
                        and node.func.id == "str" and node.args):
                    continue
                arg = node.args[0]
                # only the attribute shape: str(X.home) where X is self/k/kernel -- a Home
                # object's attribute. A bare name (str(home)) is a local Path, not the shape.
                if (isinstance(arg, _ast_mod.Attribute) and arg.attr == "home"):
                    hits.append(f"{path.name}:{node.lineno}")
        self.assertEqual([], hits,
                         "str(X.home) on a Home object yields its repr: " + ", ".join(hits)
                         + ". Pass the root instead: str(home.root)")


import ast as _ast_mod

def _bound_to_a_name(tree, target):
    """The name a `Path(...)` call is assigned to, or None when it is used inline.

    `ast` carries no parent links, so the ancestry is built here. A class-level constant like
    `ADAPTER = Path("adapters") / ...` is bound; `mig = Path("holon/migrations/work")` inside a
    test body is ALSO an Assign, which is why binding alone is not the test -- see the caller.
    """
    for node in _ast_mod.walk(tree):
        if not isinstance(node, (_ast_mod.Assign, _ast_mod.AnnAssign)):
            continue
        value = node.value
        # the call may sit under a chain of `/` joins, and it may be one element of a
        # list/tuple constant (`UNITS = [Path("adapters") / ..., ...]` in test_install) --
        # the same shape, one node further from the assignment
        while isinstance(value, _ast_mod.BinOp):
            value = value.left
        if not (value is target or
                (isinstance(value, (_ast_mod.List, _ast_mod.Tuple))
                 and any(_contains(el, target) for el in value.elts))):
            continue
        for t in node.targets:
            if isinstance(t, _ast_mod.Name):
                return t.id
            if isinstance(t, _ast_mod.Attribute):
                return t.attr
    return None


def _contains(node, target) -> bool:
    """Is `target` anywhere inside `node`? (the `/`-join chain or a list element)"""
    if node is target:
        return True
    for child in _ast_mod.iter_child_nodes(node):
        if _contains(child, target):
            return True
    return False

def _bound_but_joined_to_file(tree, target):
    """True when the path is bound to a name that is later joined onto `__file__`.

    That is the difference between the two shapes this guard must tell apart:
      SAFE  `ADAPTER = Path("adapters") / ...` then `Path(__file__)... / self.ADAPTER`
      BROKEN `mig = Path("holon/migrations/work")` then `_lifecycle_migrations(mig)`
    Both are assignments. Only the first is anchored, and the anchor is the join.
    """
    name = _bound_to_a_name(tree, target)
    if not name:
        return False
    for node in _ast_mod.walk(tree):
        # `__file__` appearing in the same expression as the name
        if isinstance(node, _ast_mod.BinOp) and isinstance(node.op, _ast_mod.Div):
            text = _ast_mod.dump(node)
            if (f"id='{name}'" in text or f"attr='{name}'" in text) and "__file__" in text:
                return True
    # A LIST CONSTANT IS JOINED THROUGH ITS ELEMENTS, ONE INDIRECTION FURTHER.
    # `UNITS = [Path("adapters")/...]` is consumed as `[(root / u) for u in self.UNITS ...]`,
    # so the join names the loop variable, never the constant. When the bound name is iterated
    # and the loop target is divided onto `__file__`, the elements are anchored.
    for node in _ast_mod.walk(tree):
        if not isinstance(node, _ast_mod.comprehension):
            continue
        if name not in _ast_mod.dump(node.iter):
            continue
        for t in _ast_mod.walk(node.target):
            var = getattr(t, "id", None) or getattr(t, "attr", None)
            if not var:
                continue
            for use in _ast_mod.walk(tree):
                if isinstance(use, _ast_mod.BinOp) and isinstance(use.op, _ast_mod.Div):
                    d = _ast_mod.dump(use)
                    if f"id='{var}'" not in d and f"attr='{var}'" not in d:
                        continue
                    if "__file__" in d:
                        return True
                    # THE ANCHOR MAY BE ONE HOP AWAY. `root = Path(__file__)...` then
                    # `root / u` -- the join names a local that carries `__file__`. Follow the
                    # left-hand name to its own assignment before giving up.
                    left = use.left
                    base = getattr(left, "id", None)
                    if not base:
                        continue
                    for asn in _ast_mod.walk(tree):
                        if not isinstance(asn, _ast_mod.Assign):
                            continue
                        if not any(getattr(t, "id", None) == base for t in asn.targets):
                            continue
                        if "__file__" in _ast_mod.dump(asn.value):
                            return True
    return False


class AGuardReadsTheRepoNotTheCwd(unittest.TestCase):
    """A guard that reads the repository by a cwd-relative path reads nothing at all.

    Measured 2026-10-25, by running the suite from a directory that is not the repository
    root: `tests/test_core.py::NoDeadVocabulary` read `pathlib.Path("holon")` and
    `pathlib.Path("tests")`, both of which resolve against the **working directory**. From
    anywhere else the glob matched nothing, every mention counted as zero, and the guard
    failed claiming `vocab.ROLES` had no reader -- a finding about where the suite was run,
    not about the code. The failure was therefore a false positive produced by the guard
    itself, and the same shape would have hidden a REAL dead enumeration on any run that
    was not launched from the repository root.

    The check is run, not asserted about: the guard under test is executed in a working
    directory of this guard's own, and it must pass there. The defect is still observable
    from that directory -- the pre-fix guard failed there -- so this is a real check rather
    than a null one.

    The second half is a scan: no test may read a repository tree through a cwd-relative
    path. The shape is `Path("holon")` / `Path("tests")` / `Path("docs")` -- a literal
    relative path naming a tree of the distribution. `Path(__file__).resolve().parents[1]`
    is the fix the repository already uses everywhere else (`tests/helpers.py:13`).
    """

    def test_the_vocabulary_guard_passes_from_any_directory(self):
        import os
        import shutil
        import subprocess
        import sys
        import tempfile

        sandbox = Path(tempfile.mkdtemp(prefix=f"cwd-guard-{REPO.name}-"))
        self.addCleanup(shutil.rmtree, sandbox, ignore_errors=True)
        proc = subprocess.run(
            [sys.executable, "-m", "unittest",
             "tests.test_core.NoDeadVocabulary.test_every_vocabulary_member_has_a_reader"],
            cwd=str(sandbox), capture_output=True, text=True, timeout=900,
            env={**os.environ, "PYTHONPATH": str(REPO)},
        )
        self.assertEqual(0, proc.returncode,
                         "the vocabulary guard must read the repository, not the working "
                         f"directory: run from {sandbox} it failed.\n{proc.stderr[-1500:]}")

    def test_no_test_reads_a_repository_tree_through_a_relative_path(self):
        """The shape is a literal relative path naming a tree of the distribution.

        `Path("holon")` resolves against the cwd; `Path(__file__).resolve().parents[1]`
        resolves against the file. A guard that reads the code under test must use the
        second one. This file is excluded from its own scan (it names the shape to
        describe it)."""
        import ast as _ast

        trees = {"holon", "tests", "docs", "schemas", "adapters"}
        hits = []
        for path in sorted((REPO / "tests").glob("*.py")):
            if path.name == Path(__file__).name:
                continue
            try:
                tree = _ast.parse(path.read_text())
            except SyntaxError:
                continue
            for node in _ast_mod.walk(tree):
                if not isinstance(node, _ast.Call):
                    continue
                func = node.func
                # Path("holon") / pathlib.Path("holon")
                if isinstance(func, _ast_mod.Name) and func.id == "Path":
                    pass
                elif (isinstance(func, _ast_mod.Attribute) and func.attr == "Path"
                      and isinstance(func.value, _ast_mod.Name) and func.value.id == "pathlib"):
                    pass
                else:
                    continue
                if not node.args:
                    continue
                arg = node.args[0]
                if isinstance(arg, _ast.Constant) and isinstance(arg.value, str) \
                        and arg.value.split("/")[0] in trees:
                    # A MODULE CONSTANT IS NOT A CWD-RELATIVE READ. The defect this
                    # guard exists for is a test that opens the tree through a path
                    # that depends on where the process stands. A class-level
                    # `Path("adapters") / ...` that is only ever joined onto
                    # `Path(__file__)...` is not one -- measured 2026-11-23, three
                    # of the five hits were exactly that (test_adapters' `ADAPTER`,
                    # test_install's `UNITS`), read as violations by a guard that
                    # could not tell a literal from its join.
                    #
                    # The discriminator is the JOIN, not the assignment:
                    # `test_lifecycle_behaviour.py:51` binds its path to a local
                    # and hands it straight to a reader, which is the real thing.
                    # So a hit is excused only when the name it is bound to is
                    # later joined onto `__file__` somewhere in the same file.
                    if not _bound_but_joined_to_file(tree, node):
                        hits.append(f"{path.name}:{node.lineno} {arg.value!r}")
        self.assertEqual([], hits,
                         "a guard that reads the tree under test through a cwd-relative path "
                         "reads nothing when run from anywhere else: " + ", ".join(hits)
                         + ". Use Path(__file__).resolve().parents[1] instead")
