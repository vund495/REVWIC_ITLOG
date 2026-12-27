"""Xuất số liệu benchmark 30 seed ra JSON tĩnh cho web (không sửa kết quả).

Đọc ``sim/outputs/benchmark/11.11_5GSA_vs_WIFI6`` (sản phẩm của ``wms_sim.benchmark``)
và ghi ``web/data/benchmark_11.11_5g_vs_wifi.json`` để tab "Tổng quan" hiển thị
phần "seed đặc trưng vs bao quát" kể cả khi thư mục outputs bị xoá (gitignore).

Ví dụ:
    python -m wms_sim.export_web
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from .benchmark import _agg_one, _build_paired, _mcnemar

PACKAGE_DIR = Path(__file__).resolve().parent
SIM_DIR = PACKAGE_DIR.parent
ROOT_DIR = SIM_DIR.parent
DEFAULT_BENCHMARK_DIR = SIM_DIR / "outputs" / "benchmark" / "11.11_5GSA_vs_WIFI6"
DEFAULT_OUT = ROOT_DIR / "web" / "data" / "benchmark_11.11_5g_vs_wifi.json"

METRICS: dict[str, dict[str, str]] = {
    "mae_B2": {"label": "MAE B2 @15′", "unit": "đơn", "direction": "lower"},
    "rmse_B2": {"label": "RMSE B2 @15′", "unit": "đơn", "direction": "lower"},
    "f1_B2": {"label": "F1 lớp nghẽn @15′", "unit": "", "direction": "higher"},
    "precision_B2": {"label": "Precision lớp nghẽn", "unit": "", "direction": "higher"},
    "recall_B2": {"label": "Recall lớp nghẽn", "unit": "", "direction": "higher"},
    "pr_auc_B2": {"label": "PR-AUC", "unit": "", "direction": "higher"},
    "alerts_B2": {"label": "Số cảnh báo B2 @15′", "unit": "cảnh báo", "direction": "context"},
    "detection_rate": {"label": "Tỉ lệ phát hiện sớm", "unit": "", "direction": "higher"},
    "detected": {"label": "Đợt phát hiện / tổng", "unit": "đợt", "direction": "higher"},
    "onsets": {"label": "Tổng đợt nghẽn thật", "unit": "đợt", "direction": "context"},
    "lead_mean_min": {"label": "Lead trung bình", "unit": "phút", "direction": "higher"},
    "lead_median_min": {"label": "Lead trung vị", "unit": "phút", "direction": "higher"},
    "proposals": {"label": "Đề xuất CP-SAT", "unit": "đề xuất", "direction": "context"},
    "moves": {"label": "Lượt chuyển người", "unit": "lượt", "direction": "context"},
    "approval_rate": {"label": "Tỉ lệ duyệt mô phỏng", "unit": "", "direction": "context"},
    "approval_latency_mean_min": {"label": "Trễ duyệt TB", "unit": "phút", "direction": "lower"},
    "drop_rate": {"label": "Tỉ lệ mất gói", "unit": "", "direction": "lower"},
    "data_age_p50_s": {"label": "Tuổi dữ liệu p50", "unit": "s", "direction": "lower"},
    "data_age_p95_s": {"label": "Tuổi dữ liệu p95", "unit": "s", "direction": "lower"},
    "data_age_max_s": {"label": "Tuổi dữ liệu max", "unit": "s", "direction": "lower"},
    "stale_share": {"label": "Tỉ lệ ô dữ liệu cũ", "unit": "", "direction": "lower"},
    "obs_queue_mae": {"label": "Sai số hàng chờ quan sát", "unit": "đơn", "direction": "lower"},
    "obs_queue_mismatch_share": {"label": "Tick quan sát lệch", "unit": "", "direction": "lower"},
    "capacity_mbps": {"label": "Năng lực uplink TB", "unit": "Mbps", "direction": "higher"},
    "video_carry_share": {"label": "Video nhận đủ", "unit": "", "direction": "higher"},
    "on_time_share": {"label": "On-time ≤1 s", "unit": "", "direction": "higher"},
    "delay_p95_s": {"label": "Trễ video p95", "unit": "s", "direction": "lower"},
}

SEED7_METRICS = [
    "mae_B2",
    "f1_B2",
    "pr_auc_B2",
    "detection_rate",
    "detected",
    "onsets",
    "lead_mean_min",
    "proposals",
    "moves",
    "drop_rate",
    "data_age_p95_s",
    "stale_share",
    "capacity_mbps",
    "video_carry_share",
    "on_time_share",
    "delay_p95_s",
]

SEED_CHART_FIELDS = [
    "mae_B2",
    "f1_B2",
    "pr_auc_B2",
    "detection_rate",
    "detected",
    "onsets",
    "lead_mean_min",
    "drop_rate",
    "data_age_p95_s",
    "stale_share",
    "capacity_mbps",
    "video_carry_share",
    "on_time_share",
    "delay_p95_s",
]


def _summ_one(series: pd.Series) -> dict[str, Any]:
    a = _agg_one(series)
    return {k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in a.items()}


def _episodes(row: Any, gap: int = 30) -> list[tuple[tuple[str, int], bool]]:
    """Gom onset cùng khu cách nhau ≤ gap tick thành một cụm/đợt nghẽn."""
    onset = str(row.onset_keys).split("|") if isinstance(row.onset_keys, str) and row.onset_keys else []
    detected = (
        set(str(row.detected_keys).split("|"))
        if isinstance(row.detected_keys, str) and row.detected_keys
        else set()
    )
    by_zone: dict[str, list[int]] = {}
    for key in onset:
        zone, tick = key.rsplit("@", 1)
        by_zone.setdefault(zone, []).append(int(tick))
    episodes: list[tuple[tuple[str, int], bool]] = []
    for zone, ticks in by_zone.items():
        ticks = sorted(ticks)
        cur = [ticks[0]]
        clusters: list[list[int]] = []
        for tick in ticks[1:]:
            if tick - cur[-1] <= gap:
                cur.append(tick)
            else:
                clusters.append(cur)
                cur = [tick]
        clusters.append(cur)
        for cluster in clusters:
            hit = any(f"{zone}@{tick}" in detected for tick in cluster)
            episodes.append(((zone, cluster[0]), hit))
    return episodes


def _episode_stats(raw: pd.DataFrame, left: str, right: str, gap: int = 30) -> dict[str, Any]:
    maps: dict[str, dict[tuple[int, tuple[str, int]], bool]] = {}
    per_seed: dict[str, dict[int, dict[str, Any]]] = {}
    for net in (left, right):
        mapping: dict[tuple[int, tuple[str, int]], bool] = {}
        seed_rows: dict[int, dict[str, Any]] = {}
        for row in raw[raw["network"] == net].itertuples(index=False):
            eps = _episodes(row, gap)
            for key, detected in eps:
                mapping[(int(row.seed), key)] = detected
            seed_rows[int(row.seed)] = {
                "episodes": len(eps),
                "detected": sum(1 for _, d in eps if d),
            }
        maps[net] = mapping
        per_seed[net] = seed_rows

    keys = sorted(set(maps[left]) | set(maps[right]))
    a, b = maps[left], maps[right]
    both = sum(1 for k in keys if a.get(k) and b.get(k))
    right_only = sum(1 for k in keys if (not a.get(k)) and b.get(k))
    left_only = sum(1 for k in keys if a.get(k) and (not b.get(k)))
    neither = sum(1 for k in keys if not a.get(k) and not b.get(k))
    discordant = [
        {
            "seed": k[0],
            "zone": k[1][0],
            "onset": k[1][1],
            "5g": bool(a.get(k)),
            "wifi": bool(b.get(k)),
        }
        for k in keys
        if a.get(k) != b.get(k)
    ]
    p_exact = (
        float(stats.binomtest(right_only, right_only + left_only, 0.5).pvalue)
        if right_only + left_only > 0
        else 1.0
    )

    seeds = sorted(set(per_seed[left]) & set(per_seed[right]))
    rates_left = np.array(
        [per_seed[left][s]["detected"] / max(1, per_seed[left][s]["episodes"]) for s in seeds]
    )
    rates_right = np.array(
        [per_seed[right][s]["detected"] / max(1, per_seed[right][s]["episodes"]) for s in seeds]
    )
    diff = rates_right - rates_left
    p_seed = float(stats.ttest_rel(rates_right, rates_left).pvalue) if len(seeds) > 1 else 1.0
    return {
        "gap_min": gap,
        "total_clusters": len(keys),
        "both": both,
        "left_only": left_only,
        "right_only": right_only,
        "neither": neither,
        "sensitivity_left": (both + left_only) / len(keys) if keys else None,
        "sensitivity_right": (both + right_only) / len(keys) if keys else None,
        "p_exact_mcnemar": p_exact,
        "discordant": discordant,
        "by_seed": {
            "mean_left": float(rates_left.mean()) if len(rates_left) else None,
            "mean_right": float(rates_right.mean()) if len(rates_right) else None,
            "diff_pp": float(diff.mean() * 100) if len(diff) else None,
            "p_ttest_paired": p_seed,
            "equal_seeds": int((np.abs(diff) <= 1e-12).sum()),
            "n_seeds": len(seeds),
        },
    }


def _seed7_detail(raw: pd.DataFrame, left: str, right: str) -> dict[str, Any]:
    s7 = raw[raw["seed"] == 7].set_index("network")
    row_l = s7.loc[left]
    row_r = s7.loc[right]
    onset_keys = [k for k in str(row_l["onset_keys"]).split("|") if k]
    det_l = set(str(row_l["detected_keys"]).split("|")) if row_l["detected_keys"] else set()
    det_r = set(str(row_r["detected_keys"]).split("|")) if row_r["detected_keys"] else set()

    episodes: list[dict[str, Any]] = []
    by_zone: dict[str, list[int]] = {}
    for key in onset_keys:
        zone, tick = key.rsplit("@", 1)
        by_zone.setdefault(zone, []).append(int(tick))
    for zone, ticks in by_zone.items():
        ticks = sorted(ticks)
        clusters: list[list[int]] = []
        cur = [ticks[0]]
        for tick in ticks[1:]:
            if tick - cur[-1] <= 30:
                cur.append(tick)
            else:
                clusters.append(cur)
                cur = [tick]
        clusters.append(cur)
        for cluster in clusters:
            episodes.append(
                {
                    "zone": zone,
                    "onsets": cluster,
                    "5g_detected": any(f"{zone}@{t}" in det_l for t in cluster),
                    "wifi_detected": any(f"{zone}@{t}" in det_r for t in cluster),
                }
            )

    return {
        "onsets": int(row_l["onsets"]),
        "clusters": len(episodes),
        "episodes": episodes,
        "fiveg": {m: _clean(row_l[m]) for m in SEED7_METRICS},
        "wifi": {m: _clean(row_r[m]) for m in SEED7_METRICS},
        "fiveg_detected_keys": sorted(det_l),
        "wifi_detected_keys": sorted(det_r),
        "extra_wifi_onsets": sorted(det_r - det_l),
        "trigger": {
            "tick_min": 635,
            "zone": "picking",
            "wifi_data_age_s": 8.0,
            "wifi_is_stale": True,
            "wifi_obs_queue": 21,
            "true_queue": 20,
            "wifi_p_congested": 0.642,
            "fiveg_p_congested": 0.577,
            "threshold": 0.60,
            "note": (
                "Tick 635 Wi‑Fi có dữ liệu cũ 8 s (> stale_after_s = 2 s), hàng chờ quan sát 21 "
                "thay vì thật 20 → p(B2) = 0,642 ≥ ngưỡng 0,60; 5G p = 0,577 < ngưỡng. "
                "Một cảnh báo Wi‑Fi duy nhất này phủ 4 onset cùng cụm picking (643, 650, 657, 665)."
            ),
        },
    }


def _clean(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (np.floating, float)):
        return None if np.isnan(value) else float(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    return value


def export(
    benchmark_dir: str | Path = DEFAULT_BENCHMARK_DIR,
    out_path: str | Path = DEFAULT_OUT,
) -> Path:
    benchmark_dir = Path(benchmark_dir)
    out_path = Path(out_path)
    raw = pd.read_csv(benchmark_dir / "benchmark_seed_metrics.csv")
    networks = ["5G_SA", "WIFI6"]
    left, right = networks
    raw = raw[raw["network"].isin(networks)].copy()

    summary: dict[str, dict[str, Any]] = {}
    for metric in METRICS:
        if metric not in raw.columns:
            continue
        summary[metric] = {
            net: _summ_one(pd.to_numeric(raw.loc[raw["network"] == net, metric], errors="coerce"))
            for net in networks
        }

    paired_df = _build_paired(raw, networks, [m for m in METRICS if m in raw.columns])
    paired: dict[str, dict[str, Any]] = {}
    for row in paired_df.itertuples(index=False):
        metric = str(row.metric)
        meta = METRICS.get(metric, {})
        a = pd.to_numeric(raw.loc[raw["network"] == left].set_index("seed")[metric], errors="coerce")
        b = pd.to_numeric(raw.loc[raw["network"] == right].set_index("seed")[metric], errors="coerce")
        diff = (b - a).dropna()
        paired[metric] = {
            "left": left,
            "right": right,
            "n_pairs": int(row.n_pairs),
            "diff_mean": _clean(float(row.diff_mean)),
            "diff_ci95": _clean(float(row.diff_ci95)),
            "diff_median": _clean(float(row.diff_median)),
            "p_ttest_paired": _clean(float(row.p_ttest_paired)),
            "p_wilcoxon": _clean(float(row.p_wilcoxon)),
            "wifi_higher": int((diff > 1e-12).sum()),
            "wifi_lower": int((diff < -1e-12).sum()),
            "ties": int((diff.abs() <= 1e-12).sum()),
            "direction": meta.get("direction", "context"),
        }

    onsets_5g = pd.to_numeric(raw.loc[raw["network"] == left].set_index("seed")["onsets"], errors="coerce")
    seed7 = _seed7_detail(raw, left, right)
    episodes = _episode_stats(raw, left, right)
    onset_mcnemar = _mcnemar(raw, left, right)

    seed7_rank: list[dict[str, Any]] = []
    offset = raw[raw["network"] == left].set_index("seed")
    wif = raw[raw["network"] == right].set_index("seed")
    for metric, label in [
        ("mae_B2", "MAE @15′"),
        ("f1_B2", "F1 @15′"),
        ("pr_auc_B2", "PR-AUC"),
        ("detection_rate", "Tỉ lệ phát hiện sớm"),
        ("lead_mean_min", "Lead trung bình"),
        ("detected", "Số đợt phát hiện"),
    ]:
        d = pd.to_numeric(wif[metric], errors="coerce") - pd.to_numeric(offset[metric], errors="coerce")
        if 7 not in d.index:
            continue
        val = float(d.loc[7])
        seed7_rank.append(
            {
                "metric": metric,
                "label": label,
                "seed7_diff": val,
                "mean_diff": float(d.mean()),
                "percentile": float((d <= val).mean() * 100),
                "wifi_higher_seeds": int((d > 1e-12).sum()),
                "fiveg_higher_seeds": int((d < -1e-12).sum()),
                "ties": int((d.abs() <= 1e-12).sum()),
            }
        )

    video_demand = 128.5
    wifi_mean = summary["video_carry_share"][right]["mean"]
    seed7_wifi_carry = float(seed7["wifi"]["video_carry_share"])
    video_loss_seed7 = max(0.0, 1.0 - seed7_wifi_carry) * video_demand
    video_loss_mean = max(0.0, 1.0 - float(wifi_mean)) * video_demand

    payload: dict[str, Any] = {
        "meta": {
            "scenario": "11.11",
            "scenario_label": "Cao điểm 11.11 · 4,5× tải nền",
            "networks": networks,
            "seeds": sorted(int(s) for s in raw["seed"].unique()),
            "n_seeds": int(raw["seed"].nunique()),
            "n_runs": int(len(raw)),
            "horizon_min": 15,
            "alert_threshold": 0.6,
            "source": "sim/outputs/benchmark/11.11_5GSA_vs_WIFI6/benchmark_seed_metrics.csv",
            "note": "Kết quả mô phỏng S0–S9, dữ liệu sinh theo luật; không phải đo thực địa.",
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "seeds_values_count": {str(k): int(v) for k, v in onsets_5g.value_counts().sort_index().items()},
            "onsets_mean": float(onsets_5g.mean()),
            "onsets_median": float(onsets_5g.median()),
            "onsets_min": float(onsets_5g.min()),
            "onsets_max": float(onsets_5g.max()),
            "onsets_max_seed": int(onsets_5g.idxmax()),
            "seeds_ge_10": int((onsets_5g >= 10).sum()),
            "seed7_onsets": int(seed7["onsets"]),
            "seed7_onsets_rank": int((onsets_5g > onsets_5g.loc[7]).sum()) + 1,
        },
        "metrics": {k: v for k, v in METRICS.items() if k in summary},
        "summary": summary,
        "paired": paired,
        "seed_metrics": [
            {
                "seed": int(row.seed),
                "network": str(row.network),
                **{m: _clean(getattr(row, m)) for m in SEED_CHART_FIELDS if hasattr(row, m)},
                "verdict": str(getattr(row, "verdict", "")),
            }
            for row in raw.itertuples(index=False)
        ],
        "seed7": seed7,
        "seed7_rank": seed7_rank,
        "episode_level": episodes,
        "onset_mcnemar": onset_mcnemar,
        "transport": {
            "required_uplink_mbps": 169.0,
            "high_res_required_mbps": 306.5,
            "fiveg_capacity_mbps": 400.0,
            "wifi_capacity_mean_mbps": float(summary["capacity_mbps"][right]["mean"]),
            "wifi_capacity_min_mbps": 8.0,
            "wifi_bad_state_share": max(
                0.0, (150.0 - float(summary["capacity_mbps"][right]["mean"])) / (150.0 - 8.0)
            ),
            "video_demand_mbps": video_demand,
            "video_loss_seed7_mbps": video_loss_seed7,
            "video_loss_seed7_gb_day": video_loss_seed7 * 86400.0 / 8.0 / 1000.0,
            "video_loss_mean_mbps": video_loss_mean,
            "video_loss_mean_gb_day": video_loss_mean * 86400.0 / 8.0 / 1000.0,
            "equivalent_camera_streams": (1.0 - seed7_wifi_carry) * 25.0,
            "verdict_pass_rate": {
                net: float(
                    (raw[raw["network"] == net]["verdict"].astype(str) == "ĐẠT").mean()
                )
                for net in networks
            },
            "verdict_counts": {
                net: {
                    "pass": int((raw[raw["network"] == net]["verdict"].astype(str) == "ĐẠT").sum()),
                    "total": int((raw["network"] == net).sum()),
                }
                for net in networks
            },
        },
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Xuất benchmark 30 seed ra JSON cho web")
    parser.add_argument("--benchmark-dir", default=str(DEFAULT_BENCHMARK_DIR))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args(argv)
    path = export(args.benchmark_dir, args.out)
    print(f"Đã ghi {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
