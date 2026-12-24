"""S4 — Đặc trưng (features).

Mỗi dòng là (tick, zone, H) và **chỉ** dùng dữ liệu có ở thời điểm tick.
Không có cột tương lai — đây là kiểm thử chặn lỗi quan trọng nhất.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.artifacts import require_columns, require_unique
from ..core.config import unwrap
from ..core.timeutil import ticks
from ..core.context import Context


class S4Features:
    key = "S4"
    title = "Đặc trưng"

    def run(self, ctx: Context) -> None:
        state = ctx.store.read_df("zone_state")
        require_columns(
            state, ["tick_min", "zone", "queue_len", "staff", "data_age_s", "is_stale"],
            "zone_state",
        )

        all_ticks = ticks(ctx.day_minutes, ctx.tick_minutes)
        staff_cfg = {z["id"]: int(z["staff"]) for z in ctx.zones}
        buffers = {
            z["id"]: int(z["stations"]) * int(z["buffer_per_station"]) for z in ctx.zones
        }
        hard_factor = float(ctx.warehouse.get("sim.hard_buffer_factor", 2.5))
        hard_buffers = {
            z: max(buffers[z], int(round(buffers[z] * hard_factor))) for z in buffers
        }
        caps = {
            z["id"]: int(z["staff"]) * float(unwrap(z["units_per_staff_hour"])) / 60.0
            for z in ctx.zones
        }

        frames: list[pd.DataFrame] = []
        for zone in ctx.zone_ids:
            part = (
                state[state["zone"] == zone]
                .set_index("tick_min")
                .reindex(all_ticks)
                .sort_index()
            )
            part["queue_len"] = part["queue_len"].ffill().fillna(0.0)
            part["staff"] = part["staff"].fillna(staff_cfg[zone]).astype(int)
            part["capacity_per_min"] = part["capacity_per_min"].ffill().fillna(caps[zone])
            part["data_age_s"] = part["data_age_s"].ffill().fillna(float(ctx.day_minutes * 60))
            part["is_stale"] = part["is_stale"].fillna(True).astype(bool)
            part["loss_rate_1m"] = part["loss_rate_1m"].fillna(0.0)

            part["queue_lag_5m"] = part["queue_len"].shift(1)
            part["queue_lag_15m"] = part["queue_len"].shift(3)
            part["queue_mean_15m"] = part["queue_len"].rolling(3, min_periods=1).mean()
            part["queue_slope_per_min"] = (
                part["queue_len"] - part["queue_lag_15m"].fillna(part["queue_len"])
            ) / 15.0

            part["queue_lag_5m"] = part["queue_lag_5m"].fillna(part["queue_len"])
            part["queue_lag_15m"] = part["queue_lag_15m"].fillna(part["queue_len"])

            # Ước lượng việc đến từ biến thiên hàng chờ + năng lực phục vụ.
            served = np.where(part["queue_lag_5m"] > 0, part["capacity_per_min"], 0.0)
            part["arrival_rate_5m"] = np.maximum(
                0.0, (part["queue_len"] - part["queue_lag_5m"]) / 5.0 + served
            ).fillna(0.0)

            part["queue_now"] = part["queue_len"]
            part = part.reset_index().rename(columns={"index": "tick_min"})
            part["zone"] = zone
            part["buffer"] = buffers[zone]
            part["hard_buffer"] = hard_buffers[zone]
            frames.append(part)

        base = pd.concat(frames, ignore_index=True)
        keep = [
            "tick_min",
            "zone",
            "queue_now",
            "queue_lag_5m",
            "queue_lag_15m",
            "queue_mean_15m",
            "queue_slope_per_min",
            "arrival_rate_5m",
            "staff",
            "capacity_per_min",
            "buffer",
            "hard_buffer",
            "data_age_s",
            "is_stale",
            "loss_rate_1m",
        ]
        base = base[keep]

        # Nhân bản theo chân trời dự báo H: cùng một trạng thái, nhiều câu hỏi.
        out = pd.concat(
            [base.assign(H=int(h)) for h in ctx.horizons], ignore_index=True
        ).sort_values(["tick_min", "zone", "H"], kind="stable")

        require_columns(
            out,
            ["tick_min", "zone", "H", "queue_now", "queue_slope_per_min", "data_age_s", "is_stale"],
            "features",
        )
        require_unique(out, ["tick_min", "zone", "H"], "features")

        leakage = [c for c in out.columns if any(k in c.lower() for k in ("future", "target", "actual"))]
        if leakage:
            raise ValueError(f"S4: cột nghi rò rỉ tương lai: {leakage}")

        ctx.store.write_df("features", out)
        ctx.note(f"S4 OK · {len(out):,} dòng đặc trưng · {len(ctx.horizons)} chân trời H")
