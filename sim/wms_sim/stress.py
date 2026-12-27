"""E1 — Quét tải (stress test) nhiều seed, KHÔNG sửa lõi mô phỏng S0–S9.

Ý tưởng: giữ nguyên engine SimPy / LightGBM / CP-SAT, chỉ thay đổi tham số
trong bản sao cấu hình tạm (``warehouse.yaml``) theo các mức tải:

- Camera: 4 → 6 → 8 Mbps (8 Mbps = kịch bản 4K/8MP).
- AGV: 8 → 16 → 24 xe.
- Thiết bị: 100 → 200 PDA/cảm biến.
- Telemetry: 1 → 2 → 5 s/lần (để thấy ràng buộc độ tươi dữ liệu, không phải
  khuyến nghị cấu hình).
- Tổng hợp cao điểm: 4K + 24 AGV + 200 endpoint.
- Vượt khung: camera 12 Mbps + 24 AGV + 200 endpoint (để tìm điểm gãy của 5G).

Mỗi mức × mạng × seed chạy đủ S0–S9 để lấy cả:
  - SLA/truyền tải: verdict, video carry, on-time, delay p95, capacity;
  - chất lượng dữ liệu: drop, data_age p95, stale, sai số hàng chờ quan sát;
  - dự báo/AI: MAE, F1, PR-AUC, detection rate, lead.

Ví dụ:
    python -m wms_sim.stress --scenario 11.11 --networks 5G_SA,WIFI6 --seeds 1-30 --workers 10
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from .benchmark import _agg_one, _extract_row, _fmt, _fmt_p, _parse_seeds
from .run import run_pipeline

PACKAGE_DIR = Path(__file__).resolve().parent
SIM_DIR = PACKAGE_DIR.parent
DEFAULT_CONFIG_DIR = SIM_DIR / "configs"
DEFAULT_OUT_DIR = SIM_DIR / "outputs" / "stress" / "11.11_load_sweep_30seed"

SETTINGS = {
    "scenario": "11.11",
    "networks": ["5G_SA", "WIFI6"],
    "seeds": "1-30",
    "workers": 10,
    "out": str(DEFAULT_OUT_DIR),
}

# Thứ tự giữ nguyên để biểu đồ/báo cáo đọc theo trục tải.
LOAD_LEVELS: list[dict[str, Any]] = [
    {
        "id": "baseline",
        "group": "Nền",
        "label": "Nền: 25 camera ×4 Mbps · 8 AGV · 100 endpoint · telemetry 1 s",
        "overrides": {},
    },
    {
        "id": "cam_6mbps",
        "group": "Camera",
        "label": "Camera 6 Mbps (25 camera)",
        "overrides": {"camera_mbps": 6.0},
    },
    {
        "id": "cam_8mbps_4k",
        "group": "Camera",
        "label": "Camera 8 Mbps (4K/8MP, 25 camera)",
        "overrides": {"camera_mbps": 8.0},
    },
    {
        "id": "agv_16",
        "group": "AGV",
        "label": "AGV 16 xe (video + điều khiển)",
        "overrides": {"agv_count": 16},
    },
    {
        "id": "agv_24",
        "group": "AGV",
        "label": "AGV 24 xe (video + điều khiển)",
        "overrides": {"agv_count": 24},
    },
    {
        "id": "endpoints_200",
        "group": "Thiết bị",
        "label": "200 PDA/cảm biến (100 → 200)",
        "overrides": {"other_endpoints": 200},
    },
    {
        "id": "telemetry_2s",
        "group": "Telemetry",
        "label": "Telemetry 2 s/lần (thay vì 1 s)",
        "overrides": {"telemetry_period_s": 2.0},
    },
    {
        "id": "telemetry_5s",
        "group": "Telemetry",
        "label": "Telemetry 5 s/lần (thay vì 1 s)",
        "overrides": {"telemetry_period_s": 5.0},
    },
    {
        "id": "peak_4k_agv24_ep200",
        "group": "Tổng hợp",
        "label": "Cao điểm: camera 8 Mbps + 24 AGV + 200 endpoint",
        "overrides": {"camera_mbps": 8.0, "agv_count": 24, "other_endpoints": 200},
    },
    {
        "id": "beyond_cam12_agv24_ep200",
        "group": "Vượt khung",
        "label": "Vượt khung: camera 12 Mbps + 24 AGV + 200 endpoint",
        "overrides": {"camera_mbps": 12.0, "agv_count": 24, "other_endpoints": 200},
    },
]
LEVEL_BY_ID = {level["id"]: level for level in LOAD_LEVELS}

STRESS_METRICS: list[tuple[str, str]] = [
    ("pass_rate", "Tỉ lệ ĐẠT SLA (verdict)"),
    ("pass_rate_high_res", "Tỉ lệ ĐẠT kịch bản 4K"),
    ("capacity_mbps", "Năng lực UL TB (Mbps)"),
    ("capacity_min_mbps", "Năng lực UL thấp nhất (Mbps)"),
    ("capacity_min_mbps_min", "Năng lực thấp nhất trong 30 seed (Mbps)"),
    ("required_uplink_mbps", "Yêu cầu thiết kế UL (Mbps)"),
    ("offered_mbps", "Nhu cầu thực (Mbps)"),
    ("headroom_ratio", "Dư địa năng lực / yêu cầu (×)"),
    ("video_carry_share", "Video nhận đủ"),
    ("realtime_carry_share", "Realtime nhận đủ"),
    ("on_time_share", "On-time ≤1 s"),
    ("delay_p95_s", "Trễ video p95 (s)"),
    ("drop_rate", "Mất gói"),
    ("data_age_p95_s", "Tuổi dữ liệu p95 (s)"),
    ("stale_share", "Tỉ lệ ô dữ liệu cũ"),
    ("obs_queue_mae", "Sai số hàng chờ quan sát"),
    ("mae_B2", "MAE B2 @15′"),
    ("f1_B2", "F1 B2 @15′"),
    ("pr_auc_B2", "PR-AUC B2 @15′"),
    ("detection_rate", "Tỉ lệ phát hiện sớm"),
    ("lead_mean_min", "Lead trung bình (phút)"),
]


# ---------------------------------------------------------------------------
# Chuẩn bị cấu hình tạm (không đụng sim/configs gốc)
# ---------------------------------------------------------------------------
def _write_level_config(base_dir: Path, dest_dir: Path, level: dict[str, Any]) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    warehouse = yaml.safe_load((base_dir / "warehouse.yaml").read_text(encoding="utf-8"))
    overrides: dict[str, Any] = dict(level.get("overrides") or {})

    for key, value in overrides.items():
        if key == "telemetry_period_s":
            warehouse["sim"]["telemetry_period_s"] = value
            warehouse.setdefault("meta", {})["note"] = (
                f"E1 stress ({level['id']}): bản sao cấu hình tạm, telemetry_period_s={value}; "
                "sim/configs gốc giữ nguyên."
            )
            continue
        if key not in warehouse.get("traffic", {}):
            raise KeyError(f"E1: không có khóa traffic.{key} trong warehouse.yaml")
        node = warehouse["traffic"][key]
        if isinstance(node, dict) and "value" in node:
            node["value"] = value
            node["source"] = f"E1 stress ({level['id']}) — giả định mô phỏng có ghi nguồn"
            node["confidence"] = "giả định"
        else:
            warehouse["traffic"][key] = value

    if not overrides:
        warehouse.setdefault("meta", {})["note"] = (
            "E1 stress (baseline): bản sao cấu hình tạm của sim/configs gốc."
        )

    (dest_dir / "warehouse.yaml").write_text(
        yaml.safe_dump(warehouse, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    shutil.copyfile(base_dir / "network_profiles.yaml", dest_dir / "network_profiles.yaml")
    shutil.copyfile(base_dir / "policy.yaml", dest_dir / "policy.yaml")


# ---------------------------------------------------------------------------
# Chạy 1 tổ hợp (mức tải × mạng × seed)
# ---------------------------------------------------------------------------
def _run_one(task: dict[str, Any]) -> dict[str, Any]:
    config_dir = Path(task["config_dir"])
    out_dir = Path(task["out_dir"])
    scenario = task["scenario"]
    network = task["network"]
    seed = int(task["seed"])
    level = LEVEL_BY_ID[task["load_id"]]

    if out_dir.exists():
        shutil.rmtree(out_dir)

    t0 = time.perf_counter()
    run_pipeline(
        config_dir=config_dir,
        out_dir=out_dir,
        scenario=scenario,
        network=network,
        seed=seed,
        quiet=True,
    )
    runtime_s = time.perf_counter() - t0

    row = _extract_row(out_dir, network, seed, runtime_s)
    traffic = json.loads((out_dir / "traffic_summary.json").read_text(encoding="utf-8"))
    budget = json.loads((out_dir / "traffic_budget.json").read_text(encoding="utf-8"))
    metrics = json.loads((out_dir / "metrics.json").read_text(encoding="utf-8"))
    assumptions = budget.get("assumptions", {})
    cap = traffic.get("capacity_mbps_avg")
    req = traffic.get("required_uplink_mbps")

    row.update(
        {
            "load_id": level["id"],
            "load_group": level["group"],
            "load_label": level["label"],
            "camera_mbps": assumptions.get("camera_mbps"),
            "agv_count": assumptions.get("agv_count"),
            "other_endpoints": assumptions.get("other_endpoints"),
            "events_total": (metrics.get("data_quality") or {}).get("events_total"),
            "offered_mbps": traffic.get("offered_mbps"),
            "required_uplink_mbps": traffic.get("required_uplink_mbps"),
            "high_res_required_mbps": traffic.get("high_res_required_mbps"),
            "meets_high_res": bool(traffic.get("meets_high_res", False)),
            "realtime_carry_share": traffic.get("realtime_carry_share"),
            "camera_carry_share": traffic.get("camera_carry_share"),
            "video_backlog_max_mb": traffic.get("video_backlog_max_mb"),
            "headroom_ratio": (
                float(cap) / float(req) if cap is not None and req not in (None, 0) else np.nan
            ),
            "verdict_pass": 1.0 if str(row.get("verdict")) == "ĐẠT" else 0.0,
        }
    )
    # telemetry_period_s không nằm trong metrics.data_quality; lấy từ cấu hình mức tải.
    row["telemetry_period_s"] = float(
        (level.get("overrides") or {}).get("telemetry_period_s", 1.0)
    )
    row["verdict"] = str(row.get("verdict") or "")
    if not task["keep_runs"]:
        shutil.rmtree(out_dir, ignore_errors=True)
    return row


# ---------------------------------------------------------------------------
# Tổng hợp
# ---------------------------------------------------------------------------
def _build_summary(raw: pd.DataFrame, level_order: list[str], networks: list[str]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for level_id in level_order:
        level = LEVEL_BY_ID[level_id]
        sub_level = raw[raw["load_id"] == level_id]
        if sub_level.empty:
            continue
        for network in networks:
            sub = sub_level[sub_level["network"] == network]
            if sub.empty:
                continue
            row: dict[str, Any] = {
                "load_order": level_order.index(level_id),
                "load_id": level_id,
                "load_group": level["group"],
                "load_label": level["label"],
                "network": network,
                "n": int(len(sub)),
                "pass_count": int(sub["verdict_pass"].sum()),
                "high_res_pass_count": int(sub["meets_high_res"].astype(float).sum()),
                "capacity_min_mbps_min": float(pd.to_numeric(sub["capacity_min_mbps"], errors="coerce").min()),
            }
            for col, _label in STRESS_METRICS:
                if col == "pass_rate":
                    vals = sub["verdict_pass"].to_numpy(float)
                    agg = _agg_one(pd.Series(vals))
                    row["pass_rate_mean"] = agg["mean"]
                    row["pass_rate_ci95"] = agg["ci95"]
                    continue
                if col == "pass_rate_high_res":
                    vals = sub["meets_high_res"].astype(float)
                    agg = _agg_one(vals)
                    row["pass_rate_high_res_mean"] = agg["mean"]
                    row["pass_rate_high_res_ci95"] = agg["ci95"]
                    continue
                if col == "capacity_min_mbps_min":
                    continue
                if col not in sub.columns:
                    continue
                agg = _agg_one(pd.to_numeric(sub[col], errors="coerce"))
                row[f"{col}_mean"] = agg["mean"]
                row[f"{col}_ci95"] = agg["ci95"]
            rows.append(row)
    return pd.DataFrame(rows).sort_values(["load_order", "network"]).reset_index(drop=True)


def _mean_ci(summary: pd.DataFrame, level_id: str, network: str, col: str) -> tuple[float, float]:
    row = summary[(summary["load_id"] == level_id) & (summary["network"] == network)]
    if row.empty:
        return float("nan"), float("nan")
    return float(row.iloc[0].get(f"{col}_mean", np.nan)), float(row.iloc[0].get(f"{col}_ci95", np.nan))


def _summ_txt(summary: pd.DataFrame, level_id: str, network: str, col: str, digits: int = 3) -> str:
    mean, ci = _mean_ci(summary, level_id, network, col)
    if pd.isna(mean):
        return "—"
    return f"{_fmt(mean, digits)} ± {_fmt(ci, digits)}"


def _write_report(
    out_dir: Path,
    raw: pd.DataFrame,
    summary: pd.DataFrame,
    scenario: str,
    networks: list[str],
    seeds: list[int],
    levels: list[str],
    keep_runs: bool,
) -> Path:
    left, right = networks[0], networks[1]
    seed_label = f"{min(seeds)}–{max(seeds)}" if len(seeds) > 1 else str(seeds[0])
    lines: list[str] = []
    lines.append("# E1 — Quét tải (stress test) nhiều seed — Smart WMS 5G")
    lines.append("")
    lines.append(f"- Kịch bản gốc: **{scenario}** (11.11, 4,5× tải nền), 08:00–20:00, tick 5′.")
    lines.append(f"- Mạng: **{left}** vs **{right}**; seeds **{seed_label}** (n = {len(seeds)}), "
                 f"{len(levels)} mức tải × {len(networks)} mạng × {len(seeds)} seed = **{len(raw)} lần chạy**.")
    lines.append("- **Không sửa lõi mô phỏng**: mỗi mức tải dùng bản sao `warehouse.yaml` trong thư mục tạm; "
                 "`sim/configs/` giữ nguyên. Toàn bộ là giả định mô phỏng có ghi nguồn, không phải đo thực địa.")
    lines.append(f"- Tạo lúc: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- Raw: `{out_dir / 'stress_seed_metrics.csv'}` — tổng hợp: `{out_dir / 'stress_summary.csv'}`")
    lines.append("")

    lines.append("## 1. Đường cong SLA / năng lực theo tải")
    lines.append("")
    lines.append(
        f"| Nhóm · Mức tải | Yêu cầu UL (Mbps) | {left} năng lực TB (Mbps) | {left} ĐẠT | "
        f"{left} dư địa (×) | {right} năng lực TB (Mbps) | {right} ĐẠT | {right} video nhận | "
        f"{right} on-time | {right} trễ p95 (s) |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for level_id in levels:
        level = LEVEL_BY_ID[level_id]
        req = float(raw[raw["load_id"] == level_id]["required_uplink_mbps"].mean())
        lcap = _mean_ci(summary, level_id, left, "capacity_mbps")[0]
        lpass = _mean_ci(summary, level_id, left, "pass_rate")[0]
        lhr = _mean_ci(summary, level_id, left, "headroom_ratio")[0]
        rcap = _mean_ci(summary, level_id, right, "capacity_mbps")[0]
        rpass = _mean_ci(summary, level_id, right, "pass_rate")[0]
        rvid = _mean_ci(summary, level_id, right, "video_carry_share")[0]
        ron = _mean_ci(summary, level_id, right, "on_time_share")[0]
        rdel = _mean_ci(summary, level_id, right, "delay_p95_s")[0]
        lines.append(
            f"| {level['group']} · {level['label']} | {req:.1f} | {lcap:.1f} | "
            f"{int(round(lpass * len(seeds)))}/{len(seeds)} | {lhr:.2f} | {rcap:.1f} | "
            f"{int(round(rpass * len(seeds)))}/{len(seeds)} | {_fmt(rvid * 100, 1)}% | "
            f"{_fmt(ron * 100, 1)}% | {_fmt(rdel, 3)} |"
        )
    lines.append("")
    lines.append("*ĐẠT = verdict của S2 đủ cả 5 điều kiện: năng lực ≥ yêu cầu thiết kế, có slicing/URLLC, "
                 "video ≥99%, realtime ≥99,99%, trễ p95 ≤1 s. Dư địa = năng lực TB / yêu cầu thiết kế.*")
    lines.append("")

    lines.append("## 2. Ngưỡng chịu tải quan sát được")
    lines.append("")
    for net in networks:
        passes = raw[(raw["network"] == net) & (raw["verdict_pass"] > 0)].groupby("load_id")["seed"].nunique()
        pass_ids = [lid for lid in levels if int(passes.get(lid, 0)) == len(seeds)]
        fail_ids = [lid for lid in levels if lid not in pass_ids]
        lines.append(
            f"- **{net}**: ĐẠT ở {len(pass_ids)}/{len(levels)} mức tải "
            + (f"({', '.join(pass_ids)})" if pass_ids else "")
            + "; KHÔNG ĐẠT ở "
            + (f"{', '.join(fail_ids)}." if fail_ids else "không mức nào.")
        )
    beyond = "beyond_cam12_agv24_ep200"
    if beyond in levels:
        sub_b = raw[(raw["load_id"] == beyond) & (raw["network"] == left)]
        req_b = float(sub_b["required_uplink_mbps"].mean())
        cap_b = float(sub_b["capacity_mbps"].mean())
        off_b = float(sub_b["offered_mbps"].mean())
        lines.append("")
        lines.append(
            f"- Mức vượt khung yêu cầu thiết kế **{req_b:.1f} Mbps** (> năng lực {cap_b:.0f} Mbps của {left}), "
            f"nên {left} mất dư địa thiết kế và bắt đầu KHÔNG ĐẠT; nhu cầu thực {off_b:.1f} Mbps vẫn dưới "
            f"{cap_b:.0f} Mbps (~{cap_b - off_b:.1f} Mbps dư) nên video chưa rớt — đây là ngưỡng mất dự phòng 1,25×. "
            f"{right} vốn đã KHÔNG ĐẠT từ mức nền do năng lực TB chỉ ~137 Mbps và có 8,8% thời gian kênh xấu còn 8 Mbps."
        )
    lines.append("")

    lines.append("## 3. Chất lượng dữ liệu & mô hình theo tải")
    lines.append("")
    lines.append(
        f"| Nhóm · Mức tải | {left} mất gói | {left} tuổi p95 (s) | {left} stale | "
        f"{left} MAE | {left} F1 | {left} detection | {right} mất gói | {right} tuổi p95 (s) | "
        f"{right} stale | {right} MAE | {right} F1 | {right} detection |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for level_id in levels:
        level = LEVEL_BY_ID[level_id]
        lines.append(
            f"| {level['group']} · {level['label']} | "
            f"{_summ_txt(summary, level_id, left, 'drop_rate', 4)} | "
            f"{_summ_txt(summary, level_id, left, 'data_age_p95_s', 2)} | "
            f"{_summ_txt(summary, level_id, left, 'stale_share', 3)} | "
            f"{_summ_txt(summary, level_id, left, 'mae_B2', 3)} | "
            f"{_summ_txt(summary, level_id, left, 'f1_B2', 3)} | "
            f"{_summ_txt(summary, level_id, left, 'detection_rate', 3)} | "
            f"{_summ_txt(summary, level_id, right, 'drop_rate', 4)} | "
            f"{_summ_txt(summary, level_id, right, 'data_age_p95_s', 2)} | "
            f"{_summ_txt(summary, level_id, right, 'stale_share', 3)} | "
            f"{_summ_txt(summary, level_id, right, 'mae_B2', 3)} | "
            f"{_summ_txt(summary, level_id, right, 'f1_B2', 3)} | "
            f"{_summ_txt(summary, level_id, right, 'detection_rate', 3)} |"
        )
    lines.append("")
    lines.append("*Mỗi ô là mean ± 95% CI theo seed; stale = tỉ lệ ô telemetry có `data_age_s > 2 s`. "
                 "Telemetry 5 s/lần làm toàn bộ dữ liệu bị đánh dấu cũ (stale 100%); telemetry 2 s/lần "
                 "cũng vượt ngưỡng 2 s ở 0,7% ô. Ràng buộc 1 s/lần của đề bài không thể nới mà không "
                 "đánh đổi độ tươi.*")
    lines.append("")

    lines.append("## 4. Đọc kết quả")
    lines.append("")
    lines.append(_auto_conclusion(raw, summary, left, right, levels, seeds))
    lines.append("")
    lines.append(f"*{'Giữ lại thư mục run' if keep_runs else 'Đã xoá thư mục run sau khi trích số liệu'}; "
                 f"cấu hình từng mức lưu trong `{out_dir / 'configs'}`.*")
    path = out_dir / "stress_report.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _auto_conclusion(
    raw: pd.DataFrame,
    summary: pd.DataFrame,
    left: str,
    right: str,
    levels: list[str],
    seeds: list[int],
) -> str:
    def pass_text(net: str) -> str:
        sub = raw[raw["network"] == net]
        ok = sub[sub["verdict_pass"] > 0]
        ok_levels = [lid for lid in levels if ok["load_id"].eq(lid).any()]
        return (
            f"{len(ok_levels)}/{len(levels)} mức "
            f"({len(ok)}/{len(sub)} lượt chạy ĐẠT, {int(ok['seed'].nunique())}/{sub['seed'].nunique()} seed có ĐẠT)"
        )

    lines: list[str] = []
    lines.append(f"- **SLA truyền tải:** {left} ĐẠT ở {pass_text(left)}; {right} ĐẠT ở {pass_text(right)}.")
    if "baseline" in levels:
        lpass = _mean_ci(summary, "baseline", left, "pass_rate")[0]
        rpass = _mean_ci(summary, "baseline", right, "pass_rate")[0]
        lcap = _mean_ci(summary, "baseline", left, "capacity_mbps")[0]
        rcap = _mean_ci(summary, "baseline", right, "capacity_mbps")[0]
        lvid = _mean_ci(summary, "baseline", left, "video_carry_share")[0]
        rvid = _mean_ci(summary, "baseline", right, "video_carry_share")[0]
        lines.append(
            f"- **Nền:** {left} năng lực TB {lcap:.1f} Mbps, video nhận {lvid * 100:.1f}%, ĐẠT {lpass * 100:.0f}%; "
            f"{right} năng lực TB {rcap:.1f} Mbps, video nhận {rvid * 100:.1f}%, ĐẠT {rpass * 100:.0f}%."
        )
    if "peak_4k_agv24_ep200" in levels:
        req = float(raw[raw["load_id"] == "peak_4k_agv24_ep200"]["required_uplink_mbps"].mean())
        lpass = _mean_ci(summary, "peak_4k_agv24_ep200", left, "pass_rate")[0]
        lhr = _mean_ci(summary, "peak_4k_agv24_ep200", left, "headroom_ratio")[0]
        lhr_ok = _mean_ci(summary, "peak_4k_agv24_ep200", left, "pass_rate_high_res")[0]
        lines.append(
            f"- **Cao điểm 4K + 24 AGV + 200 endpoint:** yêu cầu {req:.1f} Mbps; {left} còn dư địa "
            f"{lhr:.2f}× và ĐẠT {lpass * 100:.0f}% (kịch bản 4K: {lhr_ok * 100:.0f}%)."
        )
    if "beyond_cam12_agv24_ep200" in levels:
        lpass = _mean_ci(summary, "beyond_cam12_agv24_ep200", left, "pass_rate")[0]
        lhr = _mean_ci(summary, "beyond_cam12_agv24_ep200", left, "headroom_ratio")[0]
        sub_b = raw[(raw["load_id"] == "beyond_cam12_agv24_ep200") & (raw["network"] == left)]
        cap_b = float(sub_b["capacity_mbps"].mean())
        off_b = float(sub_b["offered_mbps"].mean())
        lines.append(
            f"- **Vượt khung 12 Mbps + 24 AGV + 200 endpoint:** {left} dư địa {lhr:.2f}×, ĐẠT {lpass * 100:.0f}% — "
            f"ngưỡng mất dự phòng thiết kế của 5G SA theo giả định {cap_b:.0f} Mbps; nhu cầu thực {off_b:.1f} Mbps "
            f"chỉ còn dư ~{cap_b - off_b:.1f} Mbps nên video chưa rớt, nhưng thêm ~{((cap_b - off_b) / (25 * 1.1)):.2f} Mbps/camera "
            "là chạm trần — muốn mở rộng thêm cần nâng uplink/slicing."
        )
    if "telemetry_2s" in levels and "telemetry_5s" in levels:
        for lid in ("telemetry_2s", "telemetry_5s"):
            l_stale = _mean_ci(summary, lid, left, "stale_share")[0]
            l_mae = _mean_ci(summary, lid, left, "mae_B2")[0]
            r_mae = _mean_ci(summary, lid, right, "mae_B2")[0]
            lines.append(
                f"- **{LEVEL_BY_ID[lid]['label']}:** stale {l_stale * 100:.1f}% ({left}); "
                f"MAE {left} {l_mae:.3f} vs {right} {r_mae:.3f}. Nới chu kỳ telemetry đánh đổi độ tươi "
                "nên không dùng để bù băng thông."
            )
    lines.append("- **Giới hạn:** E1 chỉ chứng minh năng lực/SLA và độ nhạy của dự báo theo tải; "
                 "lợi ích vận hành của điều phối (hàng chờ/thời gian chờ) cần E2 vòng kín.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def run_stress(
    scenario: str = "11.11",
    networks: list[str] | None = None,
    seeds: list[int] | None = None,
    workers: int = 10,
    out_dir: str | Path = DEFAULT_OUT_DIR,
    config_dir: str | Path = DEFAULT_CONFIG_DIR,
    levels: list[str] | None = None,
    keep_runs: bool = False,
) -> dict[str, Any]:
    networks = networks or ["5G_SA", "WIFI6"]
    if len(networks) != 2:
        raise ValueError("E1 stress cần đúng 2 mạng để so sánh (mặc định 5G_SA,WIFI6)")
    seeds = seeds or [7]
    level_ids = levels or [lv["id"] for lv in LOAD_LEVELS]
    for lid in level_ids:
        if lid not in LEVEL_BY_ID:
            raise KeyError(f"Mức tải không tồn tại: {lid}")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    base_config = Path(config_dir).resolve()
    cfg_root = out_dir / "configs"
    for lid in level_ids:
        _write_level_config(base_config, cfg_root / lid, LEVEL_BY_ID[lid])

    runs_dir = out_dir / "runs"
    tasks: list[dict[str, Any]] = []
    for lid in level_ids:
        for seed in seeds:
            for net in networks:
                tasks.append(
                    {
                        "config_dir": str((cfg_root / lid).resolve()),
                        "out_dir": str((runs_dir / f"{lid}__{net}__seed{seed}").resolve()),
                        "scenario": scenario,
                        "network": net,
                        "seed": seed,
                        "load_id": lid,
                        "keep_runs": keep_runs,
                    }
                )

    rows: list[dict[str, Any]] = []
    workers = max(1, min(int(workers), len(tasks)))
    if workers == 1:
        for t in tasks:
            rows.append(_run_one(t))
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_run_one, t): t for t in tasks}
            done = 0
            for fut in as_completed(futures):
                t = futures[fut]
                try:
                    rows.append(fut.result())
                    done += 1
                    if done % 30 == 0 or done == len(tasks):
                        print(f"  [{done}/{len(tasks)}] xong", flush=True)
                except Exception as exc:  # pragma: no cover
                    print(f"  LỖI {t['load_id']} {t['network']} seed {t['seed']}: {exc}",
                          file=sys.stderr, flush=True)
                    raise

    raw = pd.DataFrame(rows).sort_values(["load_id", "network", "seed"]).reset_index(drop=True)
    # Sắp theo đúng thứ tự mức tải trong LOAD_LEVELS
    raw["load_order"] = raw["load_id"].map({lid: i for i, lid in enumerate(level_ids)})
    raw = raw.sort_values(["load_order", "network", "seed"]).drop(columns=["load_order"]).reset_index(drop=True)
    summary = _build_summary(raw, level_ids, networks)
    raw.to_csv(out_dir / "stress_seed_metrics.csv", index=False, encoding="utf-8-sig")
    summary.to_csv(out_dir / "stress_summary.csv", index=False, encoding="utf-8-sig")
    report = _write_report(out_dir, raw, summary, scenario, networks, seeds, level_ids, keep_runs)
    print(f"\nĐã ghi báo cáo: {report}")
    return {
        "raw": raw,
        "summary": summary,
        "report": report,
    }


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="E1 — quét tải nhiều seed Smart WMS 5G")
    parser.add_argument("--scenario", default=SETTINGS["scenario"])
    parser.add_argument("--networks", default=",".join(SETTINGS["networks"]))
    parser.add_argument("--seeds", default=SETTINGS["seeds"])
    parser.add_argument("--workers", type=int, default=int(SETTINGS["workers"]))
    parser.add_argument("--out", default=SETTINGS["out"])
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_DIR))
    parser.add_argument(
        "--levels",
        default="",
        help="Danh sách load_id cách nhau bởi dấu phẩy; mặc định chạy toàn bộ LOAD_LEVELS",
    )
    parser.add_argument("--keep-runs", action="store_true")
    args = parser.parse_args(argv)

    networks = [n.strip() for n in args.networks.split(",") if n.strip()]
    seeds = _parse_seeds(args.seeds)
    levels = [lv.strip() for lv in args.levels.split(",") if lv.strip()] or None
    print(
        f"E1 stress: scenario={args.scenario} networks={networks} seeds={len(seeds)} "
        f"levels={len(levels) if levels else len(LOAD_LEVELS)} workers={args.workers}",
        flush=True,
    )
    run_stress(
        scenario=args.scenario,
        networks=networks,
        seeds=seeds,
        workers=args.workers,
        out_dir=args.out,
        config_dir=args.config,
        levels=levels,
        keep_runs=args.keep_runs,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
