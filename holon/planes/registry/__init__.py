"""Registry Plane (`holon.planes.registry`) — native replacement for legacy `tools`.

Groups plugin lifecycle, skills library inspection, driver catalog, shared command catalog,
redundancy consolidation, and graduation scanning behind one acyclic L3 interface.
"""

from __future__ import annotations

from typing import Any

from holon.bylaws import units
from holon.capabilities import plugins
from holon.capabilities.skills import Library
from holon.core import plugin_hooks, runtime_hooks
from holon.core.paths import Home
from holon.execution import automations, drivers, graduation

PLANE = {
    "id": "registry",
    "replaces_dept": "tools",
    "layer": 3,
    "capabilities": (
        "plugins",
        "skills",
        "drivers",
        "commands_catalog",
        "consolidate",
        "graduation_scan",
    ),
}


def consolidate(k) -> dict[str, Any]:
    """Join redundancy reports across skills, units, and automations without hiding failures."""
    home = k.home
    rows: dict[str, list[dict[str, Any]]] = {"skill": [], "unit": [], "automation": []}
    unmeasured: list[dict[str, str]] = []

    try:
        rows["skill"] = [
            {"name": d["name"], "departments": d["depts"], "kind": d.get("kind"), "org": d.get("org")}
            for d in Library(home).duplicates()
        ]
    except Exception as e:
        unmeasured.append({"source": "skills.duplicates", "reason": f"{type(e).__name__}: {e}"})

    try:
        rows["unit"] = units.audit(k, days=7).get("redundant", [])
    except Exception as e:
        unmeasured.append({"source": "units.audit", "reason": f"{type(e).__name__}: {e}"})

    try:
        groups = automations.duplicate_groups(k)
        rows["automation"] = [
            {
                "kind": g.get("kind"),
                "refs": g.get("refs") or g.get("rows") or [],
                "purpose": g.get("purpose"),
            }
            for g in (groups if isinstance(groups, list) else [])
        ]
    except Exception as e:
        unmeasured.append({"source": "automations.duplicate_groups", "reason": f"{type(e).__name__}: {e}"})

    total = sum(len(v) for v in rows.values())
    return {"total": total, "rows": rows, "unmeasured": unmeasured}


def commands_catalog() -> list[dict[str, Any]]:
    """Return the registered CLI command catalog (empty when CLI layer is not loaded)."""
    fn = runtime_hooks.get("cli.manifest")
    return list(fn()) if fn is not None else []


def drivers_available(home: Home) -> dict[str, Any]:
    """List available drivers for `home` (including driver plugin hooks)."""
    return drivers.available(home)


def skills_summary(home: Home) -> dict[str, Any]:
    """Summarize installed skills and cross-department duplicates."""
    lib = Library(home)
    names = sorted(lib.names())
    return {"count": len(names), "names": names, "duplicates": lib.duplicates()}


def graduation_scan(k, **kwargs: Any) -> Any:
    """Delegate graduation scanning to `holon.execution.graduation`."""
    fn = getattr(graduation, "candidates", None) or getattr(graduation, "scan", None)
    return fn(k, **kwargs) if fn is not None else []


# Register consolidator hook so L1 `plugins.consolidate(k)` delegates cleanly without importing L2/L3.
runtime_hooks.register("registry.consolidate", consolidate)

__all__ = [
    "PLANE",
    "commands_catalog",
    "consolidate",
    "drivers_available",
    "graduation_scan",
    "plugin_hooks",
    "plugins",
    "skills_summary",
]
