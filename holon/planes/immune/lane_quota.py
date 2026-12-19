"""Hard anti-starvation slot & budget allocator across operational, immune & evolution lanes.

Layer: L3 (`holon.planes.immune.lane_quota`, pure stdlib).

Defaults guarantee:
  - `immune` cannot consume more than 25% of slots while other lanes have demand.
  - `evolution` receives a reserved floor of at least 15% (never 0 when `total_slots >= 3`).
  - `operational` receives at least 60% floor and first claim on idle capacity.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

LANES: tuple[str, ...] = ("operational", "immune", "evolution")


@dataclass(frozen=True)
class LaneConfig:
    """Configurable slot-allocation percentages (sum of min floors <= 100)."""

    operational_min_pct: int = 60
    immune_max_pct: int = 25
    evolution_min_pct: int = 15

    def __post_init__(self) -> None:
        for name, val in (
            ("operational_min_pct", self.operational_min_pct),
            ("immune_max_pct", self.immune_max_pct),
            ("evolution_min_pct", self.evolution_min_pct),
        ):
            if not isinstance(val, int) or isinstance(val, bool) or val < 0 or val > 100:
                raise ValueError(f"{name} must be an integer in [0, 100], got {val!r}")
        if self.operational_min_pct + self.evolution_min_pct > 100:
            raise ValueError(
                f"operational_min_pct ({self.operational_min_pct}) + "
                f"evolution_min_pct ({self.evolution_min_pct}) exceeds 100%"
            )


def allocate_slots(
    total_slots: int,
    demand: dict[str, int],
    config: LaneConfig | dict | None = None,
) -> dict[str, int]:
    """Deterministically allocate `total_slots` across `operational`, `immune`, and `evolution`."""
    if isinstance(config, dict):
        cfg = LaneConfig(
            operational_min_pct=int(config.get("operational_min_pct", 60)),
            immune_max_pct=int(config.get("immune_max_pct", 25)),
            evolution_min_pct=int(config.get("evolution_min_pct", 15)),
        )
    else:
        cfg = config or LaneConfig()
    slots = max(0, int(total_slots))
    dem = {lane: max(0, int(demand.get(lane, 0) or 0)) for lane in LANES}
    alloc = {"operational": 0, "immune": 0, "evolution": 0}
    if slots == 0:
        return alloc

    # Compute hard cap & floors deterministically.
    immune_cap = math.floor(slots * cfg.immune_max_pct / 100)
    evo_floor = math.ceil(slots * cfg.evolution_min_pct / 100) if cfg.evolution_min_pct > 0 else 0
    if slots >= 3 and cfg.evolution_min_pct > 0 and evo_floor < 1:
        evo_floor = 1
    evo_floor = min(evo_floor, slots)
    op_floor = min(math.floor(slots * cfg.operational_min_pct / 100), slots - evo_floor)

    remaining = slots

    # 1. Guaranteed floors (evolution first so it is never 0 when slots >= 3 and it has demand).
    evo_take = min(dem["evolution"], evo_floor, remaining)
    alloc["evolution"] += evo_take
    remaining -= evo_take

    op_take = min(dem["operational"], op_floor, remaining)
    alloc["operational"] += op_take
    remaining -= op_take

    # 2. Hard-capped immune share.
    imm_take = min(dem["immune"], immune_cap, remaining)
    alloc["immune"] += imm_take
    remaining -= imm_take

    # 3. Spill idle capacity smoothly: operational -> evolution -> immune (only if others satisfied).
    if remaining > 0:
        op_extra = min(dem["operational"] - alloc["operational"], remaining)
        alloc["operational"] += op_extra
        remaining -= op_extra

    if remaining > 0:
        evo_extra = min(dem["evolution"] - alloc["evolution"], remaining)
        alloc["evolution"] += evo_extra
        remaining -= evo_extra

    non_immune_unsatisfied = (
        (dem["operational"] - alloc["operational"])
        + (dem["evolution"] - alloc["evolution"])
    )
    if remaining > 0 and non_immune_unsatisfied == 0:
        imm_extra = min(dem["immune"] - alloc["immune"], remaining)
        alloc["immune"] += imm_extra
        remaining -= imm_extra

    return alloc
