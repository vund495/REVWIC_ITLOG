"""S1 — Sinh sự kiện bằng SimPy (mô phỏng sự kiện rời rạc).

Mô hình 5 khu nối tiếp, mỗi khu có:
    - đệm hữu hạn (SimPy Store) → nghẽn tự sinh, chặn cứng khi đầy
    - ``staff`` tiến trình phục vụ song song → năng suất theo số người
    - thời gian phục vụ LogNormal → đuôi dài, không phải hằng số

Đầu ra giữ nguyên hợp đồng cũ:
    events       — order_in + telemetry zone_state
    ground_truth — trạng thái thật theo phút
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import simpy

from ..core.artifacts import require_columns, require_unique
from ..core.config import unwrap
from .base import Context


class S1Events:
    key = "S1"
    title = "Sinh sự kiện (SimPy)"

    def run(self, ctx: Context) -> None:
        wh = ctx.warehouse
        rng = ctx.rng("S1")

        zones = ctx.zones
        ids = [z["id"] for z in zones]
        staff = [int(z["staff"]) for z in zones]
        buffers = [int(z["stations"]) * int(z["buffer_per_station"]) for z in zones]
        units_per_hour = [float(unwrap(z["units_per_staff_hour"])) for z in zones]
        capacity_per_min = [staff[i] * units_per_hour[i] / 60.0 for i in range(len(zones))]

        hard_factor = float(wh.get("sim.hard_buffer_factor", 2.5))
        service_sigma = float(wh.get("sim.service_sigma", 0.30))
        telemetry_period = float(wh.get("sim.telemetry_period_s", 5))
        day = ctx.day_minutes

        env = simpy.Environment()
        stores = [
            simpy.Store(env, capacity=max(buffers[i], int(round(buffers[i] * hard_factor))))
            for i in range(len(zones))
        ]
        in_service = [0] * len(zones)
        blocked = [0] * len(zones)

        event_rows: list[dict] = []
        truth_rows: list[dict] = []
        order_seq = 0
        snap_seq = 0

        def record_zone_state(i: int) -> None:
            nonlocal snap_seq
            now = float(env.now)
            queue = len(stores[i].items)
            wip = queue + in_service[i] + blocked[i]
            event_rows.append(
                {
                    "event_id": f"st-{snap_seq:07d}-{ids[i]}",
                    "ts_emit_s": now,
                    "type": "zone_state",
                    "zone": ids[i],
                    "priority": "normal",
                    "queue_len": float(queue),
                    "staff": staff[i],
                    "capacity_per_min": capacity_per_min[i],
                    "wip": float(wip),
                    "in_service": in_service[i],
                    "blocked": blocked[i],
                }
            )
            snap_seq += 1

        def snapshotter() -> simpy.events.ProcessGenerator:
            while env.now <= day * 60 + 1e-9:
                for i in range(len(zones)):
                    record_zone_state(i)
                yield env.timeout(telemetry_period)

        def truth_clock() -> simpy.events.ProcessGenerator:
            minute = 0
            while minute <= day:
                for i in range(len(zones)):
                    queue = len(stores[i].items)
                    truth_rows.append(
                        {
                            "tick_min": minute,
                            "zone": ids[i],
                            "queue_len": float(queue),
                            "staff": staff[i],
                            "capacity_per_min": capacity_per_min[i],
                            "buffer": buffers[i],
                            "utilization": in_service[i] / max(1, staff[i]),
                            "blocked": blocked[i],
                            "congested": bool(queue >= buffers[i]),
                        }
                    )
                minute += 1
                yield env.timeout(60)

        def worker(i: int) -> simpy.events.ProcessGenerator:
            mean_s = 3600.0 / max(units_per_hour[i], 1e-9)
            while True:
                item = yield stores[i].get()
                in_service[i] += 1
                service_s = float(
                    rng.lognormal(
                        mean=np.log(mean_s) - 0.5 * service_sigma**2,
                        sigma=service_sigma,
                    )
                )
                yield env.timeout(service_s)
                in_service[i] -= 1
                if i + 1 < len(zones):
                    blocked[i] += 1
                    yield stores[i + 1].put(item)
                    blocked[i] -= 1
                # khu cuối: đơn rời kho

        def order(t: float, priority: str) -> simpy.events.ProcessGenerator:
            nonlocal order_seq
            order_seq += 1
            seq = order_seq
            oid = f"ORD-{seq:06d}"
            yield env.timeout(max(0.0, t - env.now))
            event_rows.append(
                {
                    "event_id": f"ord-{seq:06d}",
                    "ts_emit_s": float(t),
                    "type": "order_in",
                    "zone": ids[0],
                    "priority": priority,
                    "queue_len": np.nan,
                    "staff": staff[0],
                    "capacity_per_min": capacity_per_min[0],
                    "wip": np.nan,
                    "in_service": np.nan,
                    "blocked": np.nan,
                }
            )
            yield stores[0].put(oid)

        def arrivals() -> simpy.events.ProcessGenerator:
            for minute in range(day):
                lam = _arrival_rate_per_min(ctx, minute)
                for _ in range(int(rng.poisson(lam))):
                    t = minute * 60 + float(rng.uniform(0, 60))
                    env.process(order(t, "high" if rng.random() < 0.10 else "normal"))
                yield env.timeout(0)

        env.process(arrivals())
        for i in range(len(zones)):
            for _ in range(staff[i]):
                env.process(worker(i))
        env.process(snapshotter())
        env.process(truth_clock())

        env.run(until=day * 60 + 1e-6)

        events = pd.DataFrame(event_rows).sort_values("ts_emit_s", kind="stable")
        truth = pd.DataFrame(truth_rows).sort_values(["tick_min", "zone"], kind="stable")

        require_columns(
            events, ["event_id", "ts_emit_s", "type", "zone", "priority"], "events"
        )
        require_unique(events, ["event_id"], "events")
        require_columns(
            truth,
            ["tick_min", "zone", "queue_len", "staff", "capacity_per_min", "buffer", "congested"],
            "ground_truth",
        )

        ctx.store.write_df("events", events.reset_index(drop=True))
        ctx.store.write_df("ground_truth", truth.reset_index(drop=True))

        ctx.note(
            f"S1 OK · SimPy · {order_seq:,} đơn · {len(events):,} sự kiện · "
            f"{int(truth['congested'].sum())} phút-khu nghẽn"
        )


def _arrival_rate_per_min(ctx: Context, minute: int) -> float:
    wh = ctx.warehouse
    base_per_hour = float(wh.get("orders.base_per_hour"))
    amplitude = float(wh.get("orders.seasonality_amplitude"))
    multiplier = float(ctx.scenario_cfg()["peak_multiplier"])
    windows = wh.get("orders.peak_windows_min") or []
    ramp = float(wh.get("orders.peak_ramp_min", 0))

    seasonal = 1.0 + amplitude * np.sin(2 * np.pi * minute / ctx.day_minutes)
    bump = 0.0
    for start, end in windows:
        bump = max(bump, _ramp_factor(minute, float(start), float(end), ramp))
    return max(base_per_hour / 60.0 * seasonal * (1.0 + (multiplier - 1.0) * bump), 0.0)


def _ramp_factor(minute: float, start: float, end: float, ramp: float) -> float:
    """Hệ số 0→1 quanh cửa sổ đỉnh, có ramp hai đầu."""
    if ramp <= 0:
        return 1.0 if start <= minute < end else 0.0
    if start <= minute < end:
        return 1.0
    if start - ramp <= minute < start:
        return 0.5 * (1.0 - np.cos(np.pi * (minute - (start - ramp)) / ramp))
    if end <= minute < end + ramp:
        return 0.5 * (1.0 + np.cos(np.pi * (minute - end) / ramp))
    return 0.0
