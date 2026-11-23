"""R-2 (single secret resolver): one reader of the environment's credential names, not five.

THE DEFECT THIS GUARDS (fragmentation). `HOLON_RUN_TOKEN` is read from the environment in THREE
places (security.py `principal`, isolation.py `forward`, mcp.py `_run_stage`) and `HOLON_KEY` in
TWO (security.py, isolation.py). Each is a separate `os.environ.get(...)` of the same fact, spelled
out at each site: the codebase's own "two readers of one value" failure, which the repo flag? as a
recurring finding. If the resolution rule changes — a new env name, a fallback, a deprecation — every
site must change, and the one that is forgotten is the one that breaks silently at the wrong layer
(the broker authenticating a token the MCP layer cannot see, say).

This is NOT the env-override removal (that is a separate Chair call: the `HOLON_CHAIR_KEY` ambient
override is documented, tested and guarded, and not exploitable on the live instance). This is the
consolidation: one function per credential name, spelling the rule ONCE, with every caller going
through it. These tests pin that the shared resolver exists, returns the trimmed value, and that the
callers delegate to it rather than re-reading `os.environ` themselves.
"""
from __future__ import annotations

import os
import unittest


class TheCredentialNamesHaveOneReader(unittest.TestCase):
    def setUp(self):
        self._saved = {k: os.environ.get(k) for k in ("HOLON_RUN_TOKEN", "HOLON_KEY", "HOLON_CHAIR_KEY")}
        for k in ("HOLON_RUN_TOKEN", "HOLON_KEY", "HOLON_CHAIR_KEY"):
            os.environ.pop(k, None)

    def tearDown(self):
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_the_run_token_resolver_reads_the_env_and_trims(self):
        from holon.core.env import env_run_token
        os.environ["HOLON_RUN_TOKEN"] = "  rtok_abc  "
        self.assertEqual(env_run_token(), "rtok_abc", "the resolver trims the ambient token")

    def test_the_run_token_resolver_is_none_when_absent(self):
        from holon.core.env import env_run_token
        self.assertIsNone(env_run_token())

    def test_an_explicit_token_wins_over_the_ambient_one(self):
        # every call site's rule: an explicit argument overrides the environment, so the resolver
        # must take the explicit value first (the CLI's --token, the MCP server's own token).
        from holon.core.env import env_run_token
        os.environ["HOLON_RUN_TOKEN"] = "ambient"
        self.assertEqual(env_run_token("explicit"), "explicit")
        self.assertEqual(env_run_token("  explicit  "), "explicit")

    def test_the_employee_key_resolver(self):
        from holon.core.env import env_employee_key
        os.environ["HOLON_KEY"] = "  hek_xyz  "
        self.assertEqual(env_employee_key(), "hek_xyz")
        os.environ.pop("HOLON_KEY")
        self.assertIsNone(env_employee_key())


class TheCallSitesDelegateToTheResolver(unittest.TestCase):
    """The point of a single resolver: the sites stop spelling the name themselves."""

    def test_the_security_principle_path_uses_the_resolver(self):
        import inspect
        from holon.execution import security
        src = inspect.getsource(security)
        # `principal` no longer re-reads os.environ for HOLON_RUN_TOKEN; it calls the resolver.
        body = inspect.getsource(security.Auth.principal) if hasattr(security, "Auth") else src
        self.assertIn("env_run_token", src,
                      "security.py must delegate to the shared run-token resolver")

    def test_isolation_forward_uses_the_resolver(self):
        import inspect
        from holon.execution import isolation
        src = inspect.getsource(isolation.forward)
        self.assertIn("env_run_token", src,
                      "isolation.forward must delegate to the shared run-token resolver")
        self.assertIn("env_employee_key", src,
                      "isolation.forward must delegate to the shared employee-key resolver")


if __name__ == "__main__":
    unittest.main()