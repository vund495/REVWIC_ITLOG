"""S0 — Cấu hình & hiệu chỉnh.

Mục tiêu: tách toàn bộ con số khỏi code, xác nhận mỗi tham số có nguồn,
và kiểm tra tính nhất quán tối thiểu trước khi sinh dữ liệu.
"""

from __future__ import annotations

from collections import Counter

from ..core.config import ConfigError
from ..core.context import Context


class S0Config:
    key = "S0"
    title = "Cấu hình & hiệu chỉnh"

    def run(self, ctx: Context) -> None:
        warehouse_params = ctx.warehouse.validate_sources()
        network_params = ctx.network_profiles.validate_sources()
        policy_params = ctx.policy.validate_sources()

        zones = ctx.zones
        ids = [z["id"] for z in zones]
        if len(ids) != len(set(ids)):
            raise ConfigError(f"S0: zone id bị trùng: {ids}")

        walk = ctx.warehouse.section("walk_matrix_min")
        missing = [(a, b) for a in ids for b in ids if b not in walk.get(a, {})]
        if missing:
            raise ConfigError(f"S0: walk_matrix thiếu cặp {missing[:5]}")

        total_staff = sum(int(z["staff"]) for z in zones)
        declared = int(ctx.warehouse.get("staff_pool.total"))
        if total_staff != declared:
            raise ConfigError(
                f"S0: tổng staff theo khu = {total_staff}, staff_pool.total = {declared}"
            )

        scenario = ctx.scenario_cfg()
        profile = ctx.network_cfg()
        if "delay" not in profile or "loss" not in profile:
            raise ConfigError(f"S0: profile mạng '{ctx.network}' thiếu delay/loss")

        all_params = warehouse_params + network_params + policy_params
        confidence = Counter(p.confidence for p in all_params)

        ctx.store.write_json(
            "s0_bundle",
            {
                "scenario": ctx.scenario,
                "scenario_description": scenario.get("description", ""),
                "network": ctx.network,
                "network_label": profile.get("label", ctx.network),
                "seed": ctx.seed,
                "zones": ids,
                "zone_names": {z["id"]: z["name"] for z in zones},
                "staff_total": total_staff,
                "staff_flexible": int(ctx.warehouse.get("staff_pool.flexible")),
                "tick_minutes": ctx.tick_minutes,
                "day_minutes": ctx.day_minutes,
                "horizons_min": ctx.horizons,
                "artifact_backend": "parquet/csv",
                "params_total": len(all_params),
                "params_by_confidence": dict(sorted(confidence.items())),
            },
        )
        ctx.note(
            f"S0 OK · {len(ids)} khu · {total_staff} nhân sự · "
            f"{len(all_params)} tham số ({dict(confidence)})"
        )
