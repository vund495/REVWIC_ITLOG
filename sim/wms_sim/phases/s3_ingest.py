"""S3 — Thu nhận & trạng thái (mỗi 5 phút).

Hai mốc thời gian tách tuyệt đối:
    ts_emit  — lúc sự kiện xảy ra trong kho  → dùng để gom trạng thái
    ts_arrive— lúc hệ thống nhận được         → chỉ dùng để tính tuổi dữ liệu

Nếu gom theo ts_arrive, mạng chậm sẽ làm sự kiện "dịch" sang phút sau
và chuỗi thời gian bị bóp méo — lỗi không nhìn thấy bằng mắt.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.artifacts import require_columns
from ..core.timeutil import ticks
from ..core.context import Context


class S3Ingest:
    key = "S3"
    title = "Thu nhận & trạng thái"

    def run(self, ctx: Context) -> None:
        net = ctx.store.read_df("events_net")
        require_columns(net, ["ts_emit_s", "ts_arrive_s", "type", "zone", "dropped"], "events_net")

        zs = net[net["type"] == "zone_state"].copy()
        zs["emit_min"] = np.floor(zs["ts_emit_s"] / 60.0).astype(int)

        grouped = zs.groupby(["emit_min", "zone"])["dropped"].agg(["sum", "count"])
        loss_rate = (grouped["sum"] / grouped["count"]).unstack(fill_value=0.0)
        n_events = grouped["count"].unstack(fill_value=0)

        ok = zs[~zs["dropped"]].sort_values("ts_arrive_s", kind="stable")
        records = list(
            ok[
                [
                    "ts_emit_s",
                    "ts_arrive_s",
                    "zone",
                    "queue_len",
                    "staff",
                    "wip",
                    "capacity_per_min",
                ]
            ].itertuples(index=False)
        )
        arrive = np.array([r.ts_arrive_s for r in records], dtype=float)

        staff_cfg = {z["id"]: int(z["staff"]) for z in ctx.zones}
        latest: dict[str, object] = {}
        pos = 0
        rows: list[dict] = []

        for tick in ticks(ctx.day_minutes, ctx.tick_minutes):
            cutoff = tick * 60.0
            while pos < len(records) and arrive[pos] <= cutoff:
                rec = records[pos]
                prev = latest.get(rec.zone)
                # Sự kiện đến muộn không được ghi đè trạng thái mới hơn.
                if prev is None or rec.ts_emit_s >= prev.ts_emit_s:
                    latest[rec.zone] = rec
                pos += 1

            prev_minute = tick - 1
            for zone in ctx.zone_ids:
                loss = _lookup(loss_rate, prev_minute, zone, 0.0)
                count = _lookup(n_events, prev_minute, zone, 0)
                rec = latest.get(zone)
                if rec is None:
                    rows.append(
                        {
                            "tick_min": tick,
                            "zone": zone,
                            "queue_len": np.nan,
                            "staff": staff_cfg[zone],
                            "wip": np.nan,
                            "capacity_per_min": np.nan,
                            "data_age_s": np.nan,
                            "is_stale": True,
                            "loss_rate_1m": float(loss),
                            "n_events": int(count),
                            "available": False,
                        }
                    )
                    continue
                age = cutoff - rec.ts_emit_s
                rows.append(
                    {
                        "tick_min": tick,
                        "zone": zone,
                        "queue_len": float(rec.queue_len),
                        "staff": int(rec.staff),
                        "wip": float(rec.wip),
                        "capacity_per_min": float(rec.capacity_per_min),
                        "data_age_s": float(age),
                        "is_stale": bool(age > ctx.stale_after_s),
                        "loss_rate_1m": float(loss),
                        "n_events": int(count),
                        "available": True,
                    }
                )

        state = pd.DataFrame(rows)
        require_columns(
            state,
            [
                "tick_min",
                "zone",
                "queue_len",
                "staff",
                "data_age_s",
                "is_stale",
                "loss_rate_1m",
            ],
            "zone_state",
        )
        ctx.store.write_df("zone_state", state)

        stale_share = float(state["is_stale"].mean())
        ctx.note(
            f"S3 OK · {len(state):,} dòng trạng thái · "
            f"tuổi dữ liệu p95={state['data_age_s'].quantile(0.95):.1f} s · "
            f"stale={stale_share:.0%}"
        )


def _lookup(table: pd.DataFrame, minute: int, zone: str, default):
    if minute in table.index and zone in table.columns:
        value = table.at[minute, zone]
        if pd.notna(value):
            return value
    return default
