"""Mô hình băng thông & độ tươi dữ liệu cho S2 (mỗi giây, có deadline 1 s).

Hai phần dùng chung cho S2, train.py, notebook và kiểm thử:

    compute_budget(warehouse)
        Cộng nhu cầu từ khối ``traffic`` trong ``configs/warehouse.yaml``:
        5 cụm × 5 camera × 4 Mbps × 1,10 overhead, AGV control/video, AI metadata,
        telemetry/PDA; cộng dự phòng 25% → nhu cầu chiều lên cần thiết.

    simulate_traffic(network, profile, budget, warehouse, seed)
        Mô phỏng từng giây từ 08:00 đến 20:00 (43.200 giây):
        - realtime (AGV control + telemetry + PDA): ưu tiên; nếu có slicing
          (5G SA / OUTAGE) thì được phần dành riêng ``urllc_reserved_mbps``;
        - video/eMBB (camera + AGV video + AI metadata): hàng đợi hữu hạn theo
          deadline ``video_deadline_s``; phần không kịp tới trong deadline bị bỏ;
        - năng lực từng giây lấy từ ``uplink`` của profile; Wi-Fi 6 rơi xuống
          ``capacity_bad_mbps`` theo chuỗi Gilbert–Elliott; OUTAGE = 0 trong cửa sổ.

Mọi số là GIẢ ĐỊNH mô phỏng có nguồn trong YAML, không phải số đo thực địa.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .config import Config, unwrap


# ---------------------------------------------------------------- ngân sách
def compute_budget(warehouse: Config) -> dict[str, Any]:
    """Tính nhu cầu băng thông chiều lên từ khối ``traffic`` (giả định có nguồn)."""
    g = lambda key: float(unwrap(warehouse.get(f"traffic.{key}")))  # noqa: E731

    clusters = int(g("clusters"))
    cams_per_cluster = int(g("cameras_per_cluster"))
    cameras = clusters * cams_per_cluster
    camera_mbps = g("camera_mbps")
    overhead = g("camera_overhead_factor")
    agv_count = int(g("agv_count"))
    agv_ctrl_each = g("agv_ctrl_mbps")
    agv_video_each = g("agv_video_mbps")
    ai_meta_each = g("ai_metadata_mbps_per_camera")
    zone_tel_each = g("zone_telemetry_mbps_per_cluster")
    other_endpoints = int(g("other_endpoints"))
    other_each = g("other_mbps")
    headroom = g("design_headroom_factor")
    freshness_target = g("freshness_target_s")
    video_deadline = g("video_deadline_s")
    high_res_camera = g("high_res_camera_mbps")

    per_cluster_camera = cams_per_cluster * camera_mbps * overhead
    camera_total = cameras * camera_mbps * overhead
    agv_ctrl_total = agv_count * agv_ctrl_each
    agv_video_total = agv_count * agv_video_each
    ai_meta_total = cameras * ai_meta_each
    zone_tel_total = clusters * zone_tel_each
    other_total = other_endpoints * other_each

    video = camera_total + agv_video_total + ai_meta_total
    realtime = agv_ctrl_total + zone_tel_total + other_total
    total = video + realtime
    required = total * headroom

    high_camera_total = cameras * high_res_camera * overhead
    high_total = total - camera_total + high_camera_total
    high_required = high_total * headroom

    raw_camera = cameras * camera_mbps
    raw_camera_high = cameras * high_res_camera
    return {
        "assumptions": {
            "clusters": clusters,
            "cameras_per_cluster": cams_per_cluster,
            "cameras_total": cameras,
            "camera_mbps": camera_mbps,
            "camera_overhead_factor": overhead,
            "agv_count": agv_count,
            "agv_ctrl_mbps_each": agv_ctrl_each,
            "agv_video_mbps_each": agv_video_each,
            "ai_metadata_mbps_per_camera": ai_meta_each,
            "zone_telemetry_mbps_per_cluster": zone_tel_each,
            "other_endpoints": other_endpoints,
            "other_mbps_each": other_each,
            "design_headroom_factor": headroom,
            "freshness_target_s": freshness_target,
            "video_deadline_s": video_deadline,
            "high_res_camera_mbps": high_res_camera,
        },
        "classes_mbps": {
            "camera_video": round(camera_total, 4),
            "agv_video": round(agv_video_total, 4),
            "ai_metadata": round(ai_meta_total, 4),
            "agv_control": round(agv_ctrl_total, 4),
            "zone_telemetry": round(zone_tel_total, 4),
            "other_endpoints": round(other_total, 4),
        },
        "demand_mbps": {
            "video_embb": round(video, 4),
            "realtime_urllc": round(realtime, 4),
            "total": round(total, 4),
        },
        "per_cluster_camera_mbps": round(per_cluster_camera, 4),
        "required_uplink_mbps": round(required, 4),
        "sensitivity_high_res": {
            "camera_mbps": high_res_camera,
            "camera_video_mbps": round(high_camera_total, 4),
            "total_demand_mbps": round(high_total, 4),
            "required_uplink_mbps": round(high_required, 4),
        },
        "storage_raw_tb_per_day": {
            "baseline": round(raw_camera * 86400.0 / 8.0 / 1e6, 4),
            "high_res": round(raw_camera_high * 86400.0 / 8.0 / 1e6, 4),
        },
    }


# ---------------------------------------------------------------- mô phỏng
def simulate_traffic(
    network: str,
    profile: dict[str, Any],
    budget: dict[str, Any],
    warehouse: Config,
    seed: int,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Mô phỏng băng thông từng giây cho một profile mạng.

    Trả về ``(series, summary)``:
        series  — 43.200 dòng (mỗi giây) để xem/kiểm tra;
        summary — tổng hợp + verdict ĐẠT/KHÔNG ĐẠT + lý do + ví dụ vài giây cụ thể.
    """
    day_seconds = int(warehouse.get("sim.day_minutes")) * 60
    deadline = float(unwrap(warehouse.get("traffic.video_deadline_s")))
    rt_d = float(budget["demand_mbps"]["realtime_urllc"])
    vid_d = float(budget["demand_mbps"]["video_embb"])
    total_d = rt_d + vid_d

    uplink = profile.get("uplink") or {}
    cap_rated = float(unwrap(uplink.get("capacity_mbps", 0.0)))
    reserved = float(unwrap(uplink.get("urllc_reserved_mbps", 0.0)))
    radio = profile.get("radio") or {}
    slicing = bool(radio.get("slicing", False)) and reserved > 0.0
    urllc = bool(radio.get("urllc", False))
    mobility = bool(radio.get("mobility", False))

    delay_cfg = profile.get("delay") or {}
    base_p95_s = float(delay_cfg.get("p95_ms", 0.0)) / 1000.0
    freshness_target = float(budget["assumptions"]["freshness_target_s"])

    cap = _capacity_series(network, profile, uplink, day_seconds, seed, cap_rated)

    # Mảng kết quả từng giây
    rt_served = np.zeros(day_seconds, dtype=float)
    rt_dropped = np.zeros(day_seconds, dtype=float)
    vid_served = np.zeros(day_seconds, dtype=float)
    vid_dropped = np.zeros(day_seconds, dtype=float)
    backlog_end = np.zeros(day_seconds, dtype=float)
    vid_delay_q = np.zeros(day_seconds, dtype=float)

    backlog = 0.0
    for s in range(day_seconds):
        c = float(cap[s])
        if c <= 0.0:
            rt_cap = 0.0
            rt_s = 0.0
            vid_cap = 0.0
        else:
            # 5G SA có lát cắt dành riêng; profile khác dùng chung, chỉ ưu tiên mềm.
            rt_cap = min(c, reserved) if slicing else c
            rt_s = min(rt_d, rt_cap)
            vid_cap = max(0.0, c - rt_s)
        rt_served[s] = rt_s
        rt_dropped[s] = rt_d - rt_s

        avail = backlog + vid_d
        served = min(avail, vid_cap)
        unserved = avail - served
        max_backlog = vid_cap * deadline
        if unserved > max_backlog:
            dropped = unserved - max_backlog
            unserved = max_backlog
        else:
            dropped = 0.0
        backlog = unserved
        vid_served[s] = served
        vid_dropped[s] = dropped
        backlog_end[s] = backlog
        if vid_cap > 0.0:
            vid_delay_q[s] = min(deadline, backlog / vid_cap)
        elif vid_d > 0.0:
            vid_delay_q[s] = deadline

    series = pd.DataFrame(
        {
            "second": np.arange(day_seconds, dtype=int),
            "clock": [_clock(s) for s in range(day_seconds)],
            "capacity_mbps": np.round(cap, 4),
            "rt_demand_mbps": round(rt_d, 4),
            "rt_served_mbps": np.round(rt_served, 4),
            "rt_dropped_mbps": np.round(rt_dropped, 4),
            "vid_demand_mbps": round(vid_d, 4),
            "vid_served_mbps": np.round(vid_served, 4),
            "vid_dropped_mbps": np.round(vid_dropped, 4),
            "vid_backlog_mb": np.round(backlog_end, 4),
            "vid_delay_s": np.round(vid_delay_q, 4),
        }
    )

    served_video_total = float(vid_served.sum())
    served_rt_total = float(rt_served.sum())
    video_carry = served_video_total / (vid_d * day_seconds) if vid_d > 0 else 1.0
    rt_carry = served_rt_total / (rt_d * day_seconds) if rt_d > 0 else 1.0
    on_time = (served_video_total + served_rt_total) / (total_d * day_seconds)
    cap_avg = float(cap.mean())
    base_delay_q = float(np.quantile(vid_delay_q, 0.95)) if day_seconds else 0.0
    video_delay_p95 = base_delay_q + base_p95_s
    queue_max = float(backlog_end.max())

    reasons: list[str] = []
    if budget["required_uplink_mbps"] > cap_avg + 1e-9:
        reasons.append(
            f"thiếu băng thông UL: cần {budget['required_uplink_mbps']:.1f} Mbps "
            f"(đã cộng dự phòng {budget['assumptions']['design_headroom_factor']:.2f}×) "
            f"> năng lực {cap_avg:.1f} Mbps"
        )
    if not slicing:
        reasons.append("không có network slicing")
    if not urllc:
        reasons.append("không có URLLC native")
    if video_carry < 0.99:
        reasons.append(
            f"video chỉ nhận {video_carry * 100:.1f}% nhu cầu (<99%) — "
            f"camera/AGV video bị bỏ {100 * (1 - video_carry):.1f}%"
        )
    if rt_carry < 0.9999:
        reasons.append(f"realtime chỉ nhận {rt_carry * 100:.2f}% (<99,99%)")
    if video_delay_p95 > freshness_target + 1e-9:
        reasons.append(
            f"độ trễ video p95 {video_delay_p95:.2f} s > mục tiêu {freshness_target:.1f} s"
        )
    if cap_avg <= 0.0:
        reasons.append("mất toàn bộ kết nối")
    verdict = "ĐẠT" if not reasons else "KHÔNG ĐẠT"

    high = budget["sensitivity_high_res"]
    meets_high_res = bool(
        high["required_uplink_mbps"] <= cap_avg + 1e-9
        and slicing
        and urllc
        and video_carry >= 0.99
        and rt_carry >= 0.9999
        and video_delay_p95 <= freshness_target + 1e-9
    )

    summary: dict[str, Any] = {
        "network": network,
        "label": profile.get("label", network),
        "radio": {"slicing": slicing, "urllc": urllc, "mobility": mobility},
        "offered_mbps": round(total_d, 4),
        "required_uplink_mbps": budget["required_uplink_mbps"],
        "capacity_mbps_avg": round(cap_avg, 4),
        "capacity_mbps_min": round(float(cap.min()), 4),
        "capacity_mbps_max": round(float(cap.max()), 4),
        "capacity_series_seconds": int(day_seconds),
        "served_video_mbps_avg": round(served_video_total / day_seconds, 4),
        "served_realtime_mbps_avg": round(served_rt_total / day_seconds, 4),
        "video_carry_share": round(video_carry, 6),
        "camera_carry_share": round(video_carry, 6),
        "realtime_carry_share": round(rt_carry, 6),
        "on_time_share": round(on_time, 6),
        "freshness_target_s": freshness_target,
        "video_delay_p95_s": round(video_delay_p95, 4),
        "video_delay_max_s": round(float(vid_delay_q.max()) + base_p95_s, 4),
        "video_backlog_max_mb": round(queue_max, 4),
        "verdict": verdict,
        "reasons": reasons,
        "meets_high_res": meets_high_res,
        "high_res_required_mbps": high["required_uplink_mbps"],
        "examples": _examples(series, cap_rated),
    }
    return series, summary


def _capacity_series(
    network: str,
    profile: dict[str, Any],
    uplink: dict[str, Any],
    day_seconds: int,
    seed: int,
    cap_rated: float,
) -> np.ndarray:
    cap = np.full(day_seconds, cap_rated, dtype=float)
    loss = profile.get("loss") or {}
    model = str(loss.get("model", ""))
    if model == "gilbert_elliott" and "capacity_bad_mbps" in uplink:
        bad_cap = float(unwrap(uplink["capacity_bad_mbps"]))
        states = _gilbert_elliott(_traffic_rng(seed), day_seconds, loss)
        cap = np.where(states, bad_cap, cap_rated)
    elif model == "block":
        window = loss.get("window_min") or [0, 0]
        start = max(0, int(round(float(window[0]) * 60)))
        end = min(day_seconds, int(round(float(window[1]) * 60)))
        cap[start:end] = 0.0
    return cap


def _traffic_rng(seed: int) -> np.random.Generator:
    """RNG riêng của mô hình băng thông, tách khỏi RNG sự kiện S2."""
    return np.random.default_rng([int(seed), 2, 99])


def _gilbert_elliott(
    rng: np.random.Generator, n: int, cfg: dict[str, Any]
) -> np.ndarray:
    p_good_to_bad = float(cfg.get("p_good_to_bad", 0.001))
    p_bad_to_good = float(cfg.get("p_bad_to_good", 0.05))
    states = np.zeros(n, dtype=bool)
    bad = False
    for s in range(n):
        states[s] = bad
        if bad:
            bad = rng.random() >= p_bad_to_good
        else:
            bad = rng.random() < p_good_to_bad
    return states


def _clock(second: int) -> str:
    total = 8 * 3600 + int(second)
    return f"{total // 3600:02d}:{(total % 3600) // 60:02d}:{total % 60:02d}"


def _row(series: pd.DataFrame, idx: int) -> dict[str, Any]:
    row = series.iloc[int(idx)]
    return {
        "second": int(row["second"]),
        "clock": str(row["clock"]),
        "capacity_mbps": float(row["capacity_mbps"]),
        "rt_served_mbps": float(row["rt_served_mbps"]),
        "rt_dropped_mbps": float(row["rt_dropped_mbps"]),
        "vid_served_mbps": float(row["vid_served_mbps"]),
        "vid_dropped_mbps": float(row["vid_dropped_mbps"]),
        "vid_backlog_mb": float(row["vid_backlog_mb"]),
        "vid_delay_s": float(row["vid_delay_s"]),
    }


def _examples(series: pd.DataFrame, cap_rated: float) -> dict[str, Any]:
    """Vài giây cụ thể để người đọc thấy luật sinh: t=0, giây rơi mạnh nhất, giây trễ nhất."""
    out: dict[str, Any] = {"at_start": _row(series, 0)}
    worst_drop = int(series["vid_dropped_mbps"].to_numpy().argmax())
    out["worst_video_drop"] = _row(series, worst_drop)
    worst_delay = int(series["vid_delay_s"].to_numpy().argmax())
    out["worst_delay"] = _row(series, worst_delay)
    reduced = np.where(series["capacity_mbps"].to_numpy() < cap_rated - 1e-9)[0]
    if len(reduced):
        out["first_capacity_drop"] = _row(series, int(reduced[0]))
    return out
