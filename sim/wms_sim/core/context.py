"""Context dùng chung cho mọi phase."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .artifacts import Store
from .config import Config
from .rng import phase_rng


@dataclass
class Context:
    store: Store
    warehouse: Config
    network_profiles: Config
    policy: Config
    scenario: str
    network: str
    seed: int
    config_dir: Path
    out_dir: Path
    log: list[str] = field(default_factory=list)

    # -- truy cập nhanh ----------------------------------------------
    @property
    def zones(self) -> list[dict[str, Any]]:
        return list(self.warehouse.section("zones"))

    @property
    def zone_ids(self) -> list[str]:
        return [z["id"] for z in self.zones]

    @property
    def zone_by_id(self) -> dict[str, dict[str, Any]]:
        return {z["id"]: z for z in self.zones}

    @property
    def day_minutes(self) -> int:
        return int(self.warehouse.get("sim.day_minutes"))

    @property
    def tick_minutes(self) -> int:
        return int(self.warehouse.get("sim.tick_minutes"))

    @property
    def start_minute(self) -> int:
        text = str(self.warehouse.get("sim.start_clock", "08:00"))
        hour, minute = text.split(":")
        return int(hour) * 60 + int(minute)

    @property
    def horizons(self) -> list[int]:
        return [int(h) for h in self.warehouse.get("sim.horizons_min")]

    @property
    def stale_after_s(self) -> float:
        return float(self.warehouse.get("sim.stale_after_s"))

    def scenario_cfg(self) -> dict[str, Any]:
        scenarios = self.warehouse.section("orders.scenarios")
        if self.scenario not in scenarios:
            raise KeyError(
                f"Kịch bản '{self.scenario}' không có trong warehouse.yaml; "
                f"chọn một trong {sorted(scenarios)}"
            )
        return dict(scenarios[self.scenario])

    def network_cfg(self) -> dict[str, Any]:
        profiles = self.network_profiles.section("profiles")
        if self.network not in profiles:
            raise KeyError(
                f"Mạng '{self.network}' không có trong network_profiles.yaml; "
                f"chọn một trong {sorted(profiles)}"
            )
        return dict(profiles[self.network])

    def rng(self, phase: str) -> np.random.Generator:
        return phase_rng(self.seed, phase)

    def note(self, message: str) -> None:
        self.log.append(message)
