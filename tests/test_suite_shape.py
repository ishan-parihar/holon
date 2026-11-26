"""The suite's own shape: a guard that cannot be collected is not a guard.

Two defects this file exists to stop, both measured on this tree:

1. **A class defined twice.** Python binds the LAST definition, so the first copy is dead. It has
   now happened three times in this repository — `tools/weekly_dimension_rollup.py` (the dead copy
   held the CORRECT three-kind delegation, so the live copy was wrong), `tests/test_audit_remediation.py`
   (three methods), and `tests/test_telegram_surface.py`. The third is the worst: the dead copy of
   `ARefusedSendIsReported` held `test_a_server_error_is_named_and_not_retried`, the only guard for
   the R-2 rule that a 5xx response must not be retried, because resending can answer twice. The
   guard was inert while the fix itself survived in `adapters/telegram/holon_telegram.py:1619-1628`
   — commit `7c47053` introduced the duplication and shipped the fix it then unprotected.

2. **A method that is not collected.** A source-level assertion ("this test exists") cannot catch an
   inert guard; only a census against what the loader actually collects can. This file walks every
   test module, asks `unittest`'s loader what it collected, and compares that against what the source
   defines.

RULE: a name defined twice in one module is a defect, and a test method that exists in source but is
not collected is a defect. Both fail here.
"""

from __future__ import annotations

import ast
import collections
import importlib
import pathlib
import unittest

TESTS_DIR = pathlib.Path(__file__).resolve().parent


def _test_modules() -> list[pathlib.Path]:
    return sorted(TESTS_DIR.glob("test_*.py"))


class OneDefinitionPerName(unittest.TestCase):
    """Rule 1: no class or top-level function is defined twice in one module.

    The language keeps the last definition, so the first is dead code that still reads as live — and
    when the two bodies differ, the live one may be the wrong one.
    """

    def test_no_module_defines_a_name_twice(self):
        offenders: list[str] = []
        for path in _test_modules():
            tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
            seen: collections.Counter[str] = collections.Counter()
            for node in tree.body:
                if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    seen[node.name] += 1
            for name, n in sorted(seen.items()):
                if n > 1:
                    offenders.append(f"{path.name}: {name} x{n}")
        self.assertEqual([], offenders,
                         "a name defined twice is dead code: the first copy never runs, and where "
                         "the bodies differ the live copy may be the wrong one")


class EveryDefinedTestIsCollected(unittest.TestCase):
    """Rule 2: a test method that exists in source but is not collected is inert.

    This is the census the duplicate-definition guard structurally cannot make: deleting the dead
    copy fixes the duplicate, but the guard it silently dropped stays dropped unless something
    compares the source against the loader.
    """

    def _defined_methods(self, path: pathlib.Path) -> set[str]:
        tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
        out: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                for method in node.body:
                    if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                            and method.name.startswith("test"):
                        out.add(f"{node.name}.{method.name}")
        return out

    def _collected(self, path: pathlib.Path) -> set[str]:
        importlib.invalidate_caches()
        mod = importlib.import_module(f"tests.{path.stem}")
        suite = unittest.defaultTestLoader.loadTestsFromModule(mod)
        raw: set[str] = set()

        def walk(s):
            for t in s:
                if isinstance(t, unittest.TestSuite):
                    walk(t)
                else:
                    raw.add(t.id())
        walk(suite)
        # `id()` is `tests.<module>.<Class>.<method>`; normalise to `<Class>.<method>`
        return {".".join(one.split(".")[-2:]) for one in raw}

    def test_every_defined_test_method_is_collected_by_the_loader(self):
        missing: list[str] = []
        for path in _test_modules():
            for name in sorted(self._defined_methods(path) - self._collected(path)):
                missing.append(f"{path.name}: {name}")
        self.assertEqual([], missing,
                         "a test defined in source but not collected by the loader is inert — "
                         "usually a second definition of its class, which binds last and leaves "
                         "the first copy's methods unreachable")


if __name__ == "__main__":
    unittest.main()