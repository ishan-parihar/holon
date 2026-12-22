"""F6 guard: `service.py` is being split into `kernel_*` modules. The split is only safe while
`holon.execution.service` keeps re-exporting every name it used to define at module level --
`holon/integrity/lint.py`, `holon/integrity/doctor.py`, `holon/mcp.py`, `install.py` and a dozen
test modules all import `load_config`, `command_resolves`, `CONFIG_KEYS`, `Kernel` and friends
FROM `service`. A moved name that is not imported back is an ImportError in a heartbeat path,
not a lint finding."""

import types
import unittest

import holon.execution.kernel_checks as checks
import holon.execution.kernel_dispatch as dispatch
import holon.execution.kernel_housekeeping as housekeeping
import holon.execution.kernel_lib as kernel_lib
import holon.execution.service as service


class TheSplitKeepsTheOldImportSurface(unittest.TestCase):
    """Every module-level name `kernel_lib` defines must also resolve on `service`."""

    def test_every_kernel_lib_name_is_reachable_from_service(self):
        # imported modules (`stat`) are not names the split moved — the contract
        # is the functions and constants callers import
        missing = [n for n in dir(kernel_lib)
                   if not n.startswith("__")
                   and not isinstance(getattr(kernel_lib, n), types.ModuleType)
                   and not hasattr(service, n)]
        self.assertEqual(missing, [],
                         "names moved to kernel_lib that service.py does not re-export: "
                         f"{missing}")

    def test_every_housekeeping_method_is_still_a_kernel_method(self):
        """The mixin's methods resolve through `Kernel`'s MRO -- a method left behind in
        service.py AND copied into the mixin would shadow silently, and one dropped from both
        is an AttributeError on the heartbeat path."""
        missing = [n for n in dir(housekeeping.HousekeepingMixin)
                   if not n.startswith("__") and not hasattr(service.Kernel, n)]
        self.assertEqual(missing, [],
                         "housekeeping methods Kernel does not inherit: " f"{missing}")

    def test_every_dispatch_method_is_still_a_kernel_method(self):
        missing = [n for n in dir(dispatch.DispatchMixin)
                   if not n.startswith("__") and not hasattr(service.Kernel, n)]
        self.assertEqual(missing, [],
                         "dispatch methods Kernel does not inherit: " f"{missing}")

    def test_every_checks_method_is_still_a_kernel_method(self):
        missing = [n for n in dir(checks.ChecksMixin)
                   if not n.startswith("__") and not hasattr(service.Kernel, n)]
        self.assertEqual(missing, [],
                         "checks methods Kernel does not inherit: " f"{missing}")

    def test_the_names_callers_actually_import_still_resolve(self):
        # the measured import surface: every `from holon.execution.service import X` in the repo
        for name in ("Kernel", "load_config", "command_resolves", "operation_commands",
                     "CONFIG_KEYS", "DEFAULT_CONFIG", "KernelRules", "Claimed"):
            self.assertTrue(hasattr(service, name), f"service.{name} is gone")


if __name__ == "__main__":
    unittest.main()
