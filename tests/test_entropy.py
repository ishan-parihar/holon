"""Wave B task 3: the anti-entropy structural sensor (`holon/integrity/entropy.py`).

`scan(k)` is read-only and needs only `k.home.root` and `k.config`, so these tests run
against a bare temp tree — no Kernel, no databases — which is also the proof that the
sensor cannot write anything: there is nothing here it could write to.
"""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from holon.integrity import entropy


def _k(root: Path, cfg: dict | None = None):
    return SimpleNamespace(home=SimpleNamespace(root=root),
                           config={"anti_entropy": cfg or {}})


def _dept(root: Path, slug: str, name: str, text: str) -> Path:
    d = root / "departments" / slug
    d.mkdir(parents=True, exist_ok=True)
    p = d / name
    p.write_text(text)
    return p


def _fork_body(drift: int = 0, n: int = 70) -> str:
    """A plausible dept script: enough code lines to fingerprint, one drifted tail."""
    lines = ["import json", "import sys", "", "def load(path):",
             "    with open(path) as fh:", "        return json.load(fh)", ""]
    for i in range(n):
        lines.append(f"def step_{i}(value):")
        lines.append(f"    total = value + {i}")
        lines.append("    return total * 2")
        lines.append("")
    for i in range(drift):
        lines.append(f"# fork note {i}")
    return "\n".join(lines)


class EntropyScan(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))

    def test_module_size_flags_and_allowlist_exempts(self):
        big = _dept(self.tmp, "alpha", "big.py", "\n".join(f"x{i} = {i}" for i in range(80)))
        k = _k(self.tmp, {"max_module_loc": 50})
        findings = entropy.scan(k)
        size = [f for f in findings if f["rule"] == "entropy.module_size"]
        self.assertEqual(len(size), 1)
        self.assertIn(str(big), size[0]["where"])
        k2 = _k(self.tmp, {"max_module_loc": 50, "allowlist": ["big.py"]})
        self.assertEqual([f for f in entropy.scan(k2)
                          if f["rule"] == "entropy.module_size"], [])

    def test_module_size_off_by_default(self):
        _dept(self.tmp, "alpha", "big.py", "\n".join(f"x{i} = {i}" for i in range(500)))
        self.assertEqual(entropy.scan(_k(self.tmp)), [])

    def test_cross_dept_absolute_path_import_flagged(self):
        _dept(self.tmp, "alpha", "tool.py",
              'import sys\nsys.path.insert(0, "/srv/h/holon/departments/beta/kb")\n'
              'from beta.kb import thing\n')
        _dept(self.tmp, "beta", "kb.py", "THING = 1\n")
        findings = entropy.scan(_k(self.tmp))
        hits = [f for f in findings if f["rule"] == "entropy.cross_dept_import"]
        self.assertEqual(len(hits), 1)
        self.assertIn("beta", hits[0]["message"])

    def test_relative_import_climbing_out_of_dept_flagged(self):
        d = self.tmp / "departments" / "alpha" / "pkg"
        d.mkdir(parents=True)
        (d / "mod.py").write_text("from ...beta.lib import x\nVALUE = x\n")
        _dept(self.tmp, "beta", "lib.py", "X = 1\n")
        findings = entropy.scan(_k(self.tmp))
        hits = [f for f in findings if f["rule"] == "entropy.cross_dept_import"]
        self.assertEqual(len(hits), 1)

    def test_intra_dept_relative_import_is_silent(self):
        d = self.tmp / "departments" / "alpha" / "pkg"
        d.mkdir(parents=True)
        (d / "mod.py").write_text("from ..core import helper\n")
        (self.tmp / "departments" / "alpha" / "core.py").write_text("def helper():\n    pass\n")
        self.assertEqual([f for f in entropy.scan(_k(self.tmp))
                          if f["rule"] == "entropy.cross_dept_import"], [])

    def test_duplicate_fork_across_departments_flagged(self):
        _dept(self.tmp, "alpha", "kb.py", _fork_body(drift=0))
        _dept(self.tmp, "beta", "kb.py", _fork_body(drift=8))
        findings = entropy.scan(_k(self.tmp))
        forks = [f for f in findings if f["rule"] == "entropy.duplicate_fork"]
        self.assertEqual(len(forks), 1)
        self.assertIn("near-duplicate", forks[0]["message"])

    def test_same_department_copies_are_refactors_not_forks(self):
        d = self.tmp / "departments" / "alpha" / "sub"
        d.mkdir(parents=True)
        _dept(self.tmp, "alpha", "kb.py", _fork_body())
        (d / "kb_old.py").write_text(_fork_body(drift=4))
        self.assertEqual([f for f in entropy.scan(_k(self.tmp))
                          if f["rule"] == "entropy.duplicate_fork"], [])

    def test_small_files_never_fingerprint(self):
        _dept(self.tmp, "alpha", "a.py", "X = 1\n" * 30)
        _dept(self.tmp, "beta", "b.py", "X = 1\n" * 30)
        self.assertEqual([f for f in entropy.scan(_k(self.tmp))
                          if f["rule"] == "entropy.duplicate_fork"], [])

    def test_empty_instance_scans_clean(self):
        self.assertEqual(entropy.scan(_k(self.tmp)), [])
        # and a kernel-less object scans clean rather than raising
        self.assertEqual(entropy.scan(object()), [])

    def test_each_file_is_read_once_per_scan(self):
        """The three checks share one read cache: opening every `.py` once per
        check was the scan's dominant cost after the matcher prefilters (wave C,
        measured 12.3 s -> 2.9 s live). A regression here triples the I/O silently."""
        from unittest import mock
        _dept(self.tmp, "alpha", "a.py", _fork_body())
        _dept(self.tmp, "beta", "b.py", _fork_body(drift=4))
        reads = []
        real = Path.read_text
        def counting(self, *a, **kw):
            reads.append(str(self))
            return real(self, *a, **kw)
        with mock.patch.object(Path, "read_text", counting):
            entropy.scan(_k(self.tmp))
        scanned = [r for r in reads if "/departments/" in r]
        self.assertEqual(len(scanned), len(set(scanned)),
                         f"a file was read more than once: {scanned}")
        self.assertEqual(len(scanned), 2)


if __name__ == "__main__":
    unittest.main()
