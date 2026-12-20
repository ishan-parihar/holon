#!/usr/bin/env python3
"""Compatibility wrapper for `holon.ux.web_console`.

Phase 1 relocated the stdlib-only Web Command Center auth/session module inside the `holon`
package (`holon/ux/web_console.py`) so `holon/cli/web.py` never reaches outside the package tree
via dynamic `importlib` path loading. Scripts and tests importing `tools.web_console` continue to
work unchanged.
"""

from holon.ux.web_console import (  # noqa: F401
    COOKIE_NAME,
    DEFAULT_HOSTS,
    SECURITY_HEADERS,
    TOKEN_HEADER,
    ChairProof,
    RateLimiter,
    WebAuth,
    WebAuthNotConfigured,
    _instance_web_config,
    client_ip,
    html_csp,
    host_name,
    is_loopback_host,
    issue_hs256_jwt,
    needs_confirm,
    verify_access_jwt,
    verify_hs256_jwt,
    web_auth_path,
)
