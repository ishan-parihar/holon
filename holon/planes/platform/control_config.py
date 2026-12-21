"""Pure Config Defaults & Validators for `[immune]`, `[evolution]`, `[janitor]`, `[board]`.

Layer: L3 (`holon.planes.platform.control_config`, stdlib-only).

Strictly backwards-compatible with legacy `holon.toml` files where these sections are omitted.
"""

from __future__ import annotations

import copy
import tomllib
import warnings
from pathlib import Path
from typing import Any

DEFAULT_CONTROL_CONFIG: dict[str, dict[str, Any]] = {
    "immune": {
        "base_cooldown_h": 6.0,
        "max_cooldown_h": 168.0,
        "operational_min_pct": 60,
        "immune_max_pct": 25,
        "evolution_min_pct": 15,
    },
    "evolution": {
        "emp_ops_n": 5,
        "emp_fail_streak": 2,
        "emp_cooldown_m": 15,
        "hod_emp_evolutions_n": 5,
        "hod_ops_n": 25,
        "hod_cooldown_h": 6,
        "ceo_hod_audits_n": 6,
        "ceo_ops_n": 100,
        "ceo_cooldown_h": 24,
        "staleness_days": 7,
        # Sprint 5: `*_every_ops` aliases (0 = inherit the legacy `*_ops_n`).
        "emp_every_ops": 0,
        "hod_every_ops": 0,
        "ceo_every_ops": 0,
        # Cost circuit breakers: deterministic intake is always $0; agentic
        # evolution dispatch is OFF unless explicitly armed, and then capped.
        "auto_dispatch_agentic_evo": False,
        "max_agentic_evo_per_day_dept": 2,
        "max_agentic_evo_per_day_ceo": 1,
    },
    "janitor": {
        "enabled": True,
        "max_git_blob_mb": 5.0,
        "quarantine_retention_days": 30,
        "auto_apply": False,
        "safe_auto_quarantine": False,
        "respect_layout_manifest": True,
        "auto_categorize": False,
        "auto_archive": False,
        "default_max_flat_files": 12,
    },
    "board": {
        "budget_chars": 24000,
        "freshness_days": 7,
        "default_cadence": "weekly",
    },
    # Phase 17A: opt-in live KPI-* probe runner inside the control-plane cycle.
    # OFF by default — probes execute repo scripts/SQL read-only, so an operator
    # arms it deliberately; `kpi_probe_interval_s` gates how often it may run.
    "graph": {
        "auto_probe_kpis": False,
        "kpi_probe_interval_s": 3600,
    },
}


def validate_control_config(raw: dict[str, Any] | None = None) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Merge optional user TOML dict over defaults and return `(config, errors)`."""
    src = raw or {}
    cfg = copy.deepcopy(DEFAULT_CONTROL_CONFIG)
    errors: list[str] = []

    for section, defaults in DEFAULT_CONTROL_CONFIG.items():
        if section not in src:
            continue
        sec_val = src[section]
        if not isinstance(sec_val, dict):
            errors.append(f"[{section}] must be a TOML table")
            continue
        for k, v in sec_val.items():
            if k in defaults:
                cfg[section][k] = v

    imm = cfg["immune"]
    try:
        op_pct = int(imm["operational_min_pct"])
        im_pct = int(imm["immune_max_pct"])
        ev_pct = int(imm["evolution_min_pct"])
        if min(op_pct, im_pct, ev_pct) < 0:
            errors.append("[immune] lane percentages must be >= 0")
        if im_pct + ev_pct > 100:
            errors.append(f"[immune] immune_max_pct ({im_pct}) + evolution_min_pct ({ev_pct}) must be <= 100")
        if op_pct > 100 or im_pct > 100 or ev_pct > 100:
            errors.append("[immune] lane percentages must be <= 100")
        if float(imm["base_cooldown_h"]) <= 0 or float(imm["max_cooldown_h"]) < float(imm["base_cooldown_h"]):
            errors.append("[immune] cooldowns must satisfy 0 < base_cooldown_h <= max_cooldown_h")
    except (TypeError, ValueError):
        errors.append("[immune] percentages and cooldowns must be numeric")

    # Sprint 6 key dedup: `*_every_ops` is the ONE canonical cadence key per tier;
    # `*_ops_n` survives only as a deprecated fallback alias. A config that sets BOTH
    # and lets them disagree is the silent-divergence defect this warns about — the
    # canonical key wins (see `evolution_policy_kwargs`), and the warning names the
    # loser so the operator can delete it.
    evo_src = src.get("evolution") if isinstance(src.get("evolution"), dict) else {}
    for tier in ("emp", "hod", "ceo"):
        canon, legacy = f"{tier}_every_ops", f"{tier}_ops_n"
        canon_set = canon in evo_src
        legacy_set = legacy in evo_src
        try:
            canon_v = int(evo_src.get(canon) or 0)
            legacy_v = int(evo_src.get(legacy) or 0)
        except (TypeError, ValueError):
            canon_v = legacy_v = -1   # unparseable pair is divergence enough to name
        if legacy_set and (not canon_set or canon_v <= 0):
            # The deprecated key is the one actually in effect (absent or
            # non-positive canonical falls back to it) — say so, never silently.
            warnings.warn(
                f"[evolution] {legacy} is deprecated; rename it to {canon} "
                f"(it is the effective cadence while {canon} is unset or 0)",
                DeprecationWarning, stacklevel=2)
        elif canon_set and legacy_set and canon_v != legacy_v:
            warnings.warn(
                f"[evolution] {canon}={evo_src.get(canon)} and {legacy}={evo_src.get(legacy)} "
                f"disagree; {canon} wins — delete the {legacy} line",
                UserWarning, stacklevel=2)

    evo = cfg["evolution"]
    for key in (
        "emp_ops_n", "emp_fail_streak", "emp_cooldown_m",
        "hod_emp_evolutions_n", "hod_ops_n", "hod_cooldown_h",
        "ceo_hod_audits_n", "ceo_ops_n", "ceo_cooldown_h", "staleness_days",
    ):
        try:
            if int(evo[key]) < 1:
                errors.append(f"[evolution] {key} must be >= 1")
        except (TypeError, ValueError):
            errors.append(f"[evolution] {key} must be an integer >= 1")
    for key in ("emp_every_ops", "hod_every_ops", "ceo_every_ops",
                "max_agentic_evo_per_day_dept", "max_agentic_evo_per_day_ceo"):
        try:
            if int(evo[key]) < 0:
                errors.append(f"[evolution] {key} must be >= 0")
        except (TypeError, ValueError):
            errors.append(f"[evolution] {key} must be an integer >= 0")

    jan = cfg["janitor"]
    try:
        if float(jan["max_git_blob_mb"]) < 1.0:
            errors.append("[janitor] max_git_blob_mb must be >= 1")
        if int(jan["quarantine_retention_days"]) < 1:
            errors.append("[janitor] quarantine_retention_days must be >= 1")
        if int(jan["default_max_flat_files"]) < 1:
            errors.append("[janitor] default_max_flat_files must be >= 1")
    except (TypeError, ValueError):
        errors.append("[janitor] numeric settings are invalid")

    brd = cfg["board"]
    try:
        if int(brd["budget_chars"]) < 2000:
            errors.append("[board] budget_chars must be >= 2000")
        if int(brd["freshness_days"]) < 1:
            errors.append("[board] freshness_days must be >= 1")
    except (TypeError, ValueError):
        errors.append("[board] numeric settings are invalid")

    graph = cfg["graph"]
    try:
        if int(graph["kpi_probe_interval_s"]) < 1:
            errors.append("[graph] kpi_probe_interval_s must be >= 1")
    except (TypeError, ValueError):
        errors.append("[graph] kpi_probe_interval_s must be an integer >= 1")

    return cfg, errors


def evolution_policy_kwargs(evo_cfg: dict[str, Any]) -> dict[str, int]:
    """Resolve `[evolution]` config into `EvolutionPolicy` constructor kwargs.

    `*_every_ops` (Sprint 5 naming) overrides the legacy `*_ops_n` cadence when
    set to a positive value; 0/absent inherits `*_ops_n`.
    """
    def _n(every_key: str, ops_key: str) -> int:
        every = int(evo_cfg.get(every_key) or 0)
        return every if every > 0 else int(evo_cfg.get(ops_key) or 0)

    return {
        "emp_ops_n": _n("emp_every_ops", "emp_ops_n"),
        "emp_fail_streak": int(evo_cfg.get("emp_fail_streak") or 0),
        "emp_cooldown_m": int(evo_cfg.get("emp_cooldown_m") or 0),
        "hod_emp_evolutions_n": int(evo_cfg.get("hod_emp_evolutions_n") or 0),
        "hod_ops_n": _n("hod_every_ops", "hod_ops_n"),
        "hod_cooldown_h": int(evo_cfg.get("hod_cooldown_h") or 0),
        "ceo_hod_audits_n": int(evo_cfg.get("ceo_hod_audits_n") or 0),
        "ceo_ops_n": _n("ceo_every_ops", "ceo_ops_n"),
        "ceo_cooldown_h": int(evo_cfg.get("ceo_cooldown_h") or 0),
        "staleness_days": int(evo_cfg.get("staleness_days") or 0),
    }


def load_control_config(toml_path: Path | str | None) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Load optional `holon.toml` and return validated `(config, errors)` (missing file = defaults)."""
    if toml_path is None:
        return validate_control_config({})
    p = Path(toml_path)
    if not p.is_file():
        return validate_control_config({})
    try:
        raw = tomllib.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        return copy.deepcopy(DEFAULT_CONTROL_CONFIG), [f"failed to parse {p}: {exc}"]
    return validate_control_config(raw)


__all__ = [
    "DEFAULT_CONTROL_CONFIG",
    "evolution_policy_kwargs",
    "load_control_config",
    "validate_control_config",
]
