"""S2 — Mô phỏng mạng (5G_SA / 5G_NSA / WIFI6 / 4G / OUTAGE).

Hai phần trên cùng một profile:

1. Kênh sự kiện (telemetry/đơn): trễ LogNormal + mất gói (Bernoulli / Gilbert–Elliott
   theo cụm cho Wi-Fi 6 / block cho OUTAGE) → ``events_net``.
2. Băng thông theo từng giây (``core/traffic.py``): 25 camera × 4 Mbps + AGV +
   metadata AI + telemetry/PDA; hàng đợi video có deadline 1 s, realtime ưu tiên
   (dành riêng 30 Mbps nếu có slicing) → ``traffic_series``, ``traffic_summary``,
   ``traffic_budget``. Đây là bằng chứng mô phỏng cho ràng buộc "chạy bằng 5G".
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.artifacts import require_columns
from ..core.context import Context
from ..core.traffic import compute_budget, simulate_traffic


class S2Network:
    key = "S2"
    title = "Mô phỏng mạng"

    def run(self, ctx: Context) -> None:
        events = ctx.store.read_df("events")
        require_columns(events, ["event_id", "ts_emit_s", "type", "zone"], "events")

        profile = ctx.network_cfg()
        rng = ctx.rng("S2")
        n = len(events)

        delay_cfg = profile["delay"]
        median_ms = float(delay_cfg.get("median_ms", 5))
        p95_ms = float(delay_cfg.get("p95_ms", median_ms * 2))
        sigma = _lognormal_sigma(median_ms, p95_ms)
        extra_ms = float(delay_cfg.get("burst_extra_ms", 0))

        delay_ms = rng.lognormal(mean=np.log(median_ms), sigma=sigma, size=n)

        loss_cfg = profile["loss"]
        model = str(loss_cfg.get("model", "bernoulli"))
        ts = events["ts_emit_s"].to_numpy(dtype=float)

        if model == "bernoulli":
            dropped = rng.random(n) < float(loss_cfg.get("p", 0.0))
            loss_state = np.zeros(n, dtype=bool)
        elif model == "gilbert_elliott":
            seconds = int(np.ceil(ts.max())) + 2
            states = _gilbert_elliott_states(rng, seconds, loss_cfg)
            idx = np.floor(ts).astype(int)
            loss_state = states[idx]
            p_loss = np.where(loss_state, float(loss_cfg["loss_bad"]), float(loss_cfg["loss_good"]))
            dropped = rng.random(n) < p_loss
            delay_ms = delay_ms + np.where(loss_state, extra_ms, 0.0)
        elif model == "block":
            start_min, end_min = loss_cfg["window_min"]
            start_s, end_s = float(start_min) * 60, float(end_min) * 60
            dropped = (ts >= start_s) & (ts < end_s)
            loss_state = dropped.copy()
        else:
            raise ValueError(f"S2: model mất gói không hỗ trợ: {model}")

        ts_arrive = np.where(dropped, np.nan, ts + delay_ms / 1000.0)

        out = events.copy()
        out["ts_arrive_s"] = ts_arrive
        out["delay_ms"] = delay_ms
        out["dropped"] = dropped.astype(bool)
        out["loss_state"] = loss_state.astype(bool)

        require_columns(out, ["event_id", "ts_emit_s", "ts_arrive_s", "dropped"], "events_net")
        ctx.store.write_df("events_net", out)

        # --- Băng thông theo từng giây + ngân sách (giả định có nguồn) ------
        budget = compute_budget(ctx.warehouse)
        series, traffic = simulate_traffic(
            ctx.network, profile, budget, ctx.warehouse, ctx.seed
        )
        ctx.store.write_json("traffic_budget", budget)
        ctx.store.write_df("traffic_series", series)
        ctx.store.write_json("traffic_summary", traffic)

        ctx.note(
            f"S2 OK · {profile.get('label', ctx.network)} · "
            f"mất {int(dropped.sum()):,}/{n:,} gói · "
            f"trễ p50={np.nanmedian(delay_ms):.1f} ms p95={np.nanpercentile(delay_ms, 95):.1f} ms"
        )
        ctx.note(
            f"S2 băng thông · cần {budget['required_uplink_mbps']:.1f} Mbps UL · "
            f"năng lực TB {traffic['capacity_mbps_avg']:.1f} Mbps · "
            f"video nhận {traffic['video_carry_share'] * 100:.1f}% · "
            f"on-time 1 s {traffic['on_time_share'] * 100:.1f}% · "
            f"{traffic['verdict']}"
            + (f" ({'; '.join(traffic['reasons'])})" if traffic["reasons"] else "")
        )


def _lognormal_sigma(median_ms: float, p95_ms: float) -> float:
    if p95_ms <= median_ms or median_ms <= 0:
        return 0.25
    return float(np.log(p95_ms / median_ms) / 1.645)


def _gilbert_elliott_states(
    rng: np.random.Generator, seconds: int, cfg: dict
) -> np.ndarray:
    """Chuỗi trạng thái good/bad theo từng giây."""
    p_good_to_bad = float(cfg.get("p_good_to_bad", 0.001))
    p_bad_to_good = float(cfg.get("p_bad_to_good", 0.05))
    states = np.zeros(seconds, dtype=bool)
    bad = False
    for second in range(seconds):
        states[second] = bad
        if bad:
            bad = rng.random() >= p_bad_to_good
        else:
            bad = rng.random() < p_good_to_bad
    return states
