"""The credibility engine: measure what is already true, and earn the rest.

Stdlib only, like everything under `holon/`. The engine never writes to any of the
surfaces it reads — it is an instrument, not an actor. See
`docs/architecture/the-credibility-engine.md` for the laws it obeys.
"""

from __future__ import annotations

__all__ = ["collectors", "ledger", "readiness"]
