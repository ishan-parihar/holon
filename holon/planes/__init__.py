"""Native core support planes for the Holon Agentic OS (L3).

Phase 1 collapses the three legacy support departments (`ops`, `platform-ops`, `tools`) into
native, acyclic kernel support planes:

  - `holon.planes.immune`   — replaces legacy `ops` (incidents, healing, breakers, smoke)
  - `holon.planes.platform` — replaces legacy `platform-ops` (supervisor, isolation, backup, disk, DB)
  - `holon.planes.registry` — replaces legacy `tools` (plugins, skills, drivers, tools catalog, graduation)

Live DB rows for those legacy departments are NOT deleted in Phase 1; `docs/phase1_notes.md`
records the Phase 2 migration mapping.
"""

from __future__ import annotations

from holon.planes import immune, platform, registry

LEGACY_DEPT_TO_PLANE = {
    "ops": "immune",
    "platform-ops": "platform",
    "tools": "registry",
}

PLANES = {
    "immune": immune.PLANE,
    "platform": platform.PLANE,
    "registry": registry.PLANE,
}

__all__ = ["LEGACY_DEPT_TO_PLANE", "PLANES", "immune", "platform", "registry"]
