"""Sprint 2 contract: the vendored genome CLI carries the rules natively.

`holon/vendor/genome.py` is the canonical project-genome build
(2026.12.20-5). This guard proves the rules that used to need
`scripts/genome_apply_f1.py` — and the new schema_version=3 spine — are in
the shipped bytes, so no post-vendor patch step can ever be required again.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

VENDOR = Path(__file__).resolve().parents[1] / "holon" / "vendor" / "genome.py"


class GenomeV3Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = VENDOR.read_text()

    def test_version_is_the_canonical_v3_build(self):
        m = re.search(r'^VERSION = "([^"]+)"', self.src, re.M)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), "2026.12.20-6")

    def test_f1_rules_are_native(self):
        for marker in ("W00A", "W00B", "def _reasoned_entries(",
                       "def _is_reasoned(", "The dates are not part of the question"):
            self.assertIn(marker, self.src, f"F1 marker missing: {marker}")

    def test_v3_objective_rules_native(self):
        for code in ("OB001", "OB002", "OB003", "OB004", "OB005",
                     "OB006", "OB007", "OB008", "OB009"):
            self.assertIn(f'"{code}"', self.src, f"{code} not minted natively")

    def test_v3_process_rules_native(self):
        for code in ("PR001", "PR002", "PR003", "PR004", "PR005",
                     "PR006", "PR007"):
            self.assertIn(f'"{code}"', self.src, f"{code} not minted natively")

    def test_structured_json_channel_native(self):
        self.assertIn("V3_STRUCTURED", self.src)
        self.assertIn('"structured"', self.src)
        self.assertIn('"fix_hint"', self.src)

    def test_apply_f1_script_is_deprecated_noop(self):
        script = (Path(__file__).resolve().parents[1]
                  / "scripts" / "genome_apply_f1.py")
        src = script.read_text()
        self.assertIn("DEPRECATED", src)
        # main() must return before any patch logic runs.
        body = src[src.index("def main()"):src.index("def _main_legacy")]
        self.assertIn("return 0", body)
        self.assertNotIn("VENDOR.write_text", body)


if __name__ == "__main__":
    unittest.main()
