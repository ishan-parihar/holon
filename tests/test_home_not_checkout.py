"""K-3: the instance home must not be a kernel source checkout.

THE DEFECT THIS GUARDS (live, 2026-11-23). A dev checkout was run with HOLON_HOME=~/holon, so
venv/, tests/, docs/, scripts/, research/ and a second empty 8 KB work.db were written at the
instance root. `doctor scope.stray` named nine stray directories and a stray db afterwards; K-3
names the CAUSE once, up front, so an operator fixes the home rather than sweeping symptoms.

The signal is paths.looks_like_kernel_checkout -- package + migrations + a packaging file. It must
NOT fire on a legitimate instance that merely is its own git repo (the live ~/holon is one), or
every healthy install would warn. These tests prove both directions.
"""
from __future__ import annotations

import unittest
from pathlib import Path

from holon.core.paths import looks_like_kernel_checkout


class TheKernelCheckoutSignal(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-k3-"))

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _make_checkout(self, root: Path):
        (root / "holon" / "migrations").mkdir(parents=True)
        (root / "holon" / "__init__.py").write_text("")
        (root / "pyproject.toml").write_text("[project]\nname='holon'\n")

    def test_a_kernel_checkout_is_detected(self):
        self._make_checkout(self.tmp)
        self.assertTrue(looks_like_kernel_checkout(self.tmp))

    def test_an_instance_home_is_not_a_checkout(self):
        # an instance: holon.toml + execution/runtime, no migrations tree, no packaging file
        (self.tmp / "holon.toml").write_text("")
        (self.tmp / "execution" / "runtime").mkdir(parents=True)
        self.assertFalse(looks_like_kernel_checkout(self.tmp))

    def test_a_bare_git_repo_is_not_a_checkout(self):
        # a home that merely has a .git (the live instance is one) is not a kernel checkout
        (self.tmp / ".git").mkdir()
        (self.tmp / "holon.toml").write_text("")
        self.assertFalse(looks_like_kernel_checkout(self.tmp))

    def test_migrations_without_packaging_is_not_a_checkout(self):
        # the migrations tree is necessary but not sufficient: an instance would not carry it,
        # but a half-populated directory must not trip the guard either
        (self.tmp / "holon" / "migrations").mkdir(parents=True)
        (self.tmp / "holon" / "__init__.py").write_text("")
        # no pyproject.toml, no setup.py
        self.assertFalse(looks_like_kernel_checkout(self.tmp))

    def test_setup_py_counts_as_packaging(self):
        self._make_checkout(self.tmp)
        (self.tmp / "pyproject.toml").unlink()
        (self.tmp / "setup.py").write_text("from setuptools import setup; setup(name='holon')\n")
        self.assertTrue(looks_like_kernel_checkout(self.tmp))


if __name__ == "__main__":
    unittest.main()