"""A driver's `[env]` must not declare a boundary the harness never reads.

MEASURED 2026-11-16, RE-VERIFIED 2026-11-22. `adapters/operant/driver.toml` set
`OPERANT_MEMORY_DIR = "{run_memory}"`, and the kernel resolved the placeholder and created
`<run>/memory` as promised -- so both halves did their job and the boundary they appeared to make
together did not exist. Operant never reads that variable:

    strings ~/.local/bin/operant | grep OPERANT_MEMORY_DIR   ->  0 lines

Its only memory-adjacent env var is `OPERANT_SESSION_ID`, and its store is a single
`$HERMES_HOME/memory_wire.sqlite`. Every run on an instance shares ONE bank.

That is the failure this file guards: a config value nobody reads is worse than no value, because
it is read by the next agent as a guarantee. The kernel keeps the `{run_memory}` mechanism -- it is
generic, and a driver that honours it may use it -- but a driver must not claim a boundary its own
harness ignores.
"""
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


class ADriverEnvIsNotABoundaryNothingReads(unittest.TestCase):

    def test_operant_does_not_declare_an_env_var_it_cannot_read(self):
        text = (REPO / "adapters" / "operant" / "driver.toml").read_text()
        # the claim must be gone as a SETTING; the comment that explains why stays, so compare
        # non-comment lines only
        env_lines = [l for l in text.split("[env]", 1)[1].splitlines()
                     if l.strip() and not l.strip().startswith("#")]
        self.assertFalse(any("OPERANT_MEMORY_DIR" in l for l in env_lines),
                         "operant's driver still sets a variable operant never reads")
        flat = " ".join(text.split())
        self.assertIn("never reads that variable", flat,
                      "the correction must stay: a silent removal is how the next agent puts it back")

    def test_the_kernel_still_offers_the_placeholder(self):
        """The mechanism is generic and stays. A future driver that honours it may use it."""
        src = (REPO / "holon" / "execution" / "drivers.py").read_text()
        self.assertIn('"run_memory"', src,
                      "the {run_memory} placeholder is gone; a driver that honours it cannot ask")

    def test_the_readme_does_not_claim_provider_isolation(self):
        """The adapter's README was already honest -- this pins it so the config cannot drift back."""
        text = " ".join((REPO / "adapters" / "operant" / "README.md").read_text().split())
        self.assertIn("claims no provider-level isolation", text)
        self.assertIn("shares ONE bank", text,
                      "the README must state what is actually true about the store")
