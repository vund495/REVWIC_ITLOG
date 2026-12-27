"""Chạy benchmark nhiều seed cho Smart WMS 5G (S0-S9).

Ví dụ:
    python -m wms_sim.benchmark --scenario 11.11 --networks 5G_SA,WIFI6 --seeds 1-30
    python -m wms_sim.benchmark --scenario 11.11 --networks 5G_SA,WIFI6 --seeds 7

Script chạy song song nhiều tiến trình, đọc artifact của từng lần chạy
(metrics.json, traffic_summary.json, recommendation.json, parquet), rồi xuất:
  - <out>/benchmark_seed_metrics.csv   : 1 dòng / (mạng, seed)
  - <out>/benchmark_summary.csv        : trung bình ± 95% CI theo mạng
  - <out>/benchmark_paired_diffs.csv   : khác biệt ghép cặp theo seed
  - <out>/benchmark_report.md          : báo cáo đầy đủ (bảng + phân rã)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from .run import run_pipeline

PACKAGE_DIR = Path(__file__).resolve().parent
SIM_DIR = PACKAGE_DIR.parent
DEFAULT_CONFIG_DIR = SIM_DIR / "configs"
DEFAULT_OUT_DIR = SIM_DIR / "outputs" / "benchmark" / "11.11_5GSA_vs_WIFI6"

ALERT_LOOKBACK_MIN = 30.0
SETTINGS = {
    "scenario": "11.11",
    "networks": ["5G_SA", "WIFI6"],
    "seeds": "1-30",
    "workers": min(8, os.cpu_count() or 1),
    "out": str(DEFAULT_OUT_DIR),
    "keep_runs": False,
    "quiet": False,
}


# ---------------------------------------------------------------------------
# Chạy 1 lần
# ---------------------------------------------------------------------------
def _run_one(task: dict[str, Any]) -> dict[str, Any]:
    config_dir = Path(task["config_dir"])
    out_dir = Path(task["out_dir"])
    scenario = task["scenario"]
    network = task["network"]
    seed = int(task["seed"])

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

    if not task["keep_runs"]:
        shutil.rmtree(out_dir, ignore_errors=True)
    return row


def _extract_row(out_dir: Path, network: str, seed: int, runtime_s: float) -> dict[str, Any]:
    metrics = json.loads((out_dir / "metrics.json").read_text(encoding="utf-8"))
    traffic = json.loads((out_dir / "traffic_summary.json").read_text(encoding="utf-8"))
    rec = json.loads((out_dir / "recommendation.json").read_text(encoding="utf-8"))
    forecast_meta = json.loads((out_dir / "forecast_meta.json").read_text(encoding="utf-8"))

    horizon = int(metrics["primary_horizon"])
    b2 = metrics["models"].get("B2", {}).get(str(horizon), {})
    ew = metrics["early_warning"]
    dq = metrics["data_quality"]
    actions = metrics["actions"]
    alerts = metrics.get("alerts", {})

    truth = pd.read_parquet(out_dir / "ground_truth.parquet")
    zone_state = pd.read_parquet(out_dir / "zone_state.parquet")
    forecast = pd.read_parquet(out_dir / "forecast.parquet")

    truth_hash = hashlib.md5(
        pd.util.hash_pandas_object(truth, index=True).to_numpy(dtype=np.uint64).tobytes()
    ).hexdigest()

    obs_mae, obs_bias, obs_mismatch = _observed_queue_error(zone_state, truth)
    detected_keys, onset_keys = _early_warning_keys(
        forecast=forecast,
        truth=truth,
        horizon=horizon,
        tau=float(metrics.get("alert_threshold", 0.60)),
        lookback=ALERT_LOOKBACK_MIN,
    )

    return {
        "scenario": metrics.get("scenario", ""),
        "network": network,
        "seed": seed,
        "runtime_s": round(runtime_s, 3),
        "truth_md5": truth_hash,
        "forecast_source": forecast_meta.get("b2_source"),
        "horizon_min": horizon,
        "alert_threshold": metrics.get("alert_threshold"),
        # AI - dự báo
        "mae_B2": b2.get("mae"),
        "rmse_B2": b2.get("rmse"),
        "f1_B2": b2.get("f1"),
        "precision_B2": b2.get("precision"),
        "recall_B2": b2.get("recall"),
        "pr_auc_B2": b2.get("pr_auc"),
        "alerts_B2": b2.get("alerts"),
        # AI - cảnh báo sớm
        "detected": ew.get("detected"),
        "onsets": ew.get("onsets"),
        "detection_rate": ew.get("detection_rate"),
        "lead_mean_min": ew.get("mean_lead_min"),
        "lead_median_min": ew.get("median_lead_min"),
        "lead_min_min": ew.get("min_lead_min"),
        "onset_keys": "|".join(onset_keys),
        "detected_keys": "|".join(detected_keys),
        # CP-SAT / duyệt (chế độ chạy bóng)
        "proposals": len(rec.get("recommendations", [])),
        "moves": rec.get("total_moves", 0),
        "approval_rate": actions.get("approval_rate"),
        "approval_latency_mean_min": actions.get("avg_latency_min"),
        # Chất lượng dữ liệu (nguyên nhân chênh lệch dự báo)
        "drop_rate": dq.get("drop_rate"),
        "data_age_p50_s": dq.get("data_age_p50_s"),
        "data_age_p95_s": dq.get("data_age_p95_s"),
        "data_age_max_s": dq.get("data_age_max_s"),
        "stale_share": dq.get("stale_share"),
        "obs_queue_mae": obs_mae,
        "obs_queue_bias": obs_bias,
        "obs_queue_mismatch_share": obs_mismatch,
        "alerts_count": alerts.get("counts", {}).get("canh_bao", 0)
        + alerts.get("counts", {}).get("qua_tai", 0),
        # Mạng / băng thông
        "capacity_mbps": traffic.get("capacity_mbps_avg"),
        "capacity_min_mbps": traffic.get("capacity_mbps_min"),
        "video_carry_share": traffic.get("video_carry_share"),
        "on_time_share": traffic.get("on_time_share"),
        "delay_p95_s": traffic.get("video_delay_p95_s"),
        "verdict": traffic.get("verdict"),
    }


def _observed_queue_error(zone_state: pd.DataFrame, truth: pd.DataFrame) -> tuple[float, float, float]:
    """Sai số của hàng chờ quan sát được (đã qua mạng) so với thực tế cùng tick."""
    obs = zone_state[["tick_min", "zone", "queue_len"]].rename(columns={"queue_len": "obs"})
    tru = truth[["tick_min", "zone", "queue_len"]].rename(columns={"queue_len": "true"})
    merged = obs.merge(tru, on=["tick_min", "zone"], how="inner").dropna(subset=["obs", "true"])
    if merged.empty:
        return float("nan"), float("nan"), float("nan")
    diff = merged["obs"].to_numpy(float) - merged["true"].to_numpy(float)
    return (
        float(np.mean(np.abs(diff))),
        float(np.mean(diff)),
        float(np.mean(np.abs(diff) > 1e-9)),
    )


def _early_warning_keys(
    forecast: pd.DataFrame, truth: pd.DataFrame, horizon: int, tau: float, lookback: float
) -> tuple[list[str], list[str]]:
    """Tái lập đúng định nghĩa cảnh báo sớm của S9 nhưng trả key từng onset."""
    subset = forecast[(forecast["model"] == "B2") & (forecast["H"] == horizon)]
    detected: list[str] = []
    all_keys: list[str] = []
    for zone, group in truth.groupby("zone", sort=True):
        group = group.sort_values("tick_min")
        congested = group["congested"].astype(bool).to_numpy()
        ticks = group["tick_min"].to_numpy()
        previous = np.r_[False, congested[:-1]]
        onsets = ticks[congested & ~previous]
        for onset in onsets:
            key = f"{zone}@{int(onset)}"
            all_keys.append(key)
            window = subset[
                (subset["zone"] == zone)
                & (subset["tick_min"] < onset)
                & (subset["tick_min"] >= onset - lookback)
                & (subset["p_congested"] >= tau)
            ]
            if not window.empty:
                detected.append(key)
    return detected, all_keys


# ---------------------------------------------------------------------------
# Tổng hợp
# ---------------------------------------------------------------------------
SUMMARY_METRICS: list[tuple[str, str, str]] = [
    ("mae_B2", "MAE @15′ (hàng chờ)", "thấp hơn tốt"),
    ("rmse_B2", "RMSE @15′", "thấp hơn tốt"),
    ("f1_B2", "F1 lớp nghẽn @15′", "cao hơn tốt"),
    ("precision_B2", "Precision lớp nghẽn", "cao hơn tốt"),
    ("recall_B2", "Recall lớp nghẽn", "cao hơn tốt"),
    ("pr_auc_B2", "PR-AUC", "cao hơn tốt"),
    ("alerts_B2", "Số cảnh báo B2 @15′ (n)", "tham khảo"),
    ("detection_rate", "Tỉ lệ phát hiện sớm", "cao hơn tốt"),
    ("detected", "Số đợt phát hiện sớm / tổng", "cao hơn tốt"),
    ("onsets", "Tổng số đợt nghẽn thật", "tham khảo"),
    ("lead_mean_min", "Lead trung bình (phút)", "dài hơn tốt*"),
    ("lead_median_min", "Lead trung vị (phút)", "dài hơn tốt*"),
    ("proposals", "Đề xuất CP-SAT (n)", "tham khảo"),
    ("moves", "Lượt chuyển người (n)", "tham khảo"),
    ("approval_rate", "Tỉ lệ duyệt mô phỏng", "tham khảo"),
    ("approval_latency_mean_min", "Độ trễ duyệt TB (phút)", "thấp hơn tốt"),
    ("drop_rate", "Tỉ lệ mất gói (mạng)", "thấp hơn tốt"),
    ("data_age_p50_s", "Tuổi dữ liệu p50 (s)", "thấp hơn tốt"),
    ("data_age_p95_s", "Tuổi dữ liệu p95 (s)", "thấp hơn tốt"),
    ("data_age_max_s", "Tuổi dữ liệu max (s)", "thấp hơn tốt"),
    ("stale_share", "Tỉ lệ ô dữ liệu cũ", "thấp hơn tốt"),
    ("obs_queue_mae", "Sai số hàng chờ quan sát vs thật", "thấp hơn tốt"),
    ("obs_queue_mismatch_share", "Tỉ lệ tick quan sát lệch vs thật", "thấp hơn tốt"),
    ("capacity_mbps", "Năng lực uplink TB (Mbps)", "cao hơn tốt"),
    ("video_carry_share", "Tỉ lệ video nhận được", "cao hơn tốt"),
    ("on_time_share", "Tỉ lệ on-time (≤1 s)", "cao hơn tốt"),
    ("delay_p95_s", "Trễ video p95 (s)", "thấp hơn tốt"),
    ("runtime_s", "Thời gian chạy mô phỏng (s)", "phụ thuộc máy"),
]


def _agg_one(series: pd.Series) -> dict[str, float]:
    x = pd.to_numeric(series, errors="coerce").dropna().to_numpy(float)
    n = len(x)
    if n == 0:
        return {"n": 0, "mean": np.nan, "std": np.nan, "ci95": np.nan, "median": np.nan, "min": np.nan, "max": np.nan}
    sd = float(np.std(x, ddof=1)) if n > 1 else 0.0
    half = float(stats.t.ppf(0.975, n - 1) * sd / np.sqrt(n)) if n > 1 else 0.0
    return {
        "n": n,
        "mean": float(np.mean(x)),
        "std": sd,
        "ci95": half,
        "median": float(np.median(x)),
        "min": float(np.min(x)),
        "max": float(np.max(x)),
    }


def _build_summary(raw: pd.DataFrame, networks: list[str], metric_cols: list[str]) -> pd.DataFrame:
    rows = []
    for net in networks:
        sub = raw[raw["network"] == net]
        for col in metric_cols:
            a = _agg_one(sub[col])
            rows.append({"network": net, "metric": col, **a})
    return pd.DataFrame(rows)


def _build_paired(raw: pd.DataFrame, networks: list[str], metric_cols: list[str]) -> pd.DataFrame:
    left, right = networks[0], networks[1]
    rows = []
    for col in metric_cols:
        a = raw[raw["network"] == left].set_index("seed")[col]
        b = raw[raw["network"] == right].set_index("seed")[col]
        joined = pd.concat([a.rename("left"), b.rename("right")], axis=1).apply(
            pd.to_numeric, errors="coerce"
        ).dropna()
        diff = (joined["right"] - joined["left"]).to_numpy(float)
        n = len(diff)
        if n == 0:
            continue
        mean_diff = float(np.mean(diff))
        sd = float(np.std(diff, ddof=1)) if n > 1 else 0.0
        half = float(stats.t.ppf(0.975, n - 1) * sd / np.sqrt(n)) if n > 1 else 0.0
        try:
            p_t = float(stats.ttest_rel(joined["right"], joined["left"]).pvalue)
        except Exception:
            p_t = float("nan")
        try:
            if np.allclose(diff, 0):
                p_w = 1.0
            else:
                p_w = float(stats.wilcoxon(diff).pvalue)
        except Exception:
            p_w = float("nan")
        rows.append(
            {
                "metric": col,
                "left_network": left,
                "right_network": right,
                "n_pairs": n,
                "diff_mean": mean_diff,
                "diff_std": sd,
                "diff_ci95": half,
                "diff_median": float(np.median(diff)),
                "right_better_count": int(np.sum(diff > 0)),
                "left_better_count": int(np.sum(diff < 0)),
                "p_ttest_paired": p_t,
                "p_wilcoxon": p_w,
            }
        )
    return pd.DataFrame(rows)


def _mcnemar(raw: pd.DataFrame, left: str, right: str) -> dict[str, Any]:
    """McNemar ghép từng đợt nghẽn (seed + zone@onset) giữa 2 mạng."""
    def _map(net: str) -> dict[tuple[int, str], bool]:
        out: dict[tuple[int, str], bool] = {}
        for row in raw[raw["network"] == net].itertuples(index=False):
            onsets = str(row.onset_keys).split("|") if row.onset_keys else []
            det = set(str(row.detected_keys).split("|")) if row.detected_keys else set()
            for k in onsets:
                out[(int(row.seed), k)] = k in det
        return out

    a = _map(left)
    b = _map(right)
    keys = sorted(set(a) | set(b))
    both = int(sum(1 for k in keys if a.get(k) and b.get(k)))
    right_only = int(sum(1 for k in keys if (not a.get(k)) and b.get(k)))
    left_only = int(sum(1 for k in keys if a.get(k) and (not b.get(k))))
    neither = int(sum(1 for k in keys if not a.get(k) and not b.get(k)))
    if right_only + left_only > 0:
        p = float(stats.binomtest(right_only, right_only + left_only, 0.5).pvalue)
    else:
        p = 1.0
    return {
        "total_pairs": len(keys),
        "both": both,
        "right_only": right_only,
        "left_only": left_only,
        "neither": neither,
        "p_exact_mcnemar": p,
    }


def _correlations(raw: pd.DataFrame, left: str, right: str) -> pd.DataFrame:
    cols = [
        "stale_share",
        "data_age_p95_s",
        "obs_queue_mae",
        "mae_B2",
        "f1_B2",
        "detection_rate",
        "lead_mean_min",
        "capacity_mbps",
        "video_carry_share",
    ]
    a = raw[raw["network"] == left].set_index("seed")[cols].apply(pd.to_numeric, errors="coerce")
    b = raw[raw["network"] == right].set_index("seed")[cols].apply(pd.to_numeric, errors="coerce")
    delta = (b - a).add_prefix("d_")
    targets = ["d_mae_B2", "d_f1_B2", "d_detection_rate", "d_lead_mean_min"]
    drivers = ["d_stale_share", "d_data_age_p95_s", "d_obs_queue_mae"]
    rows = []
    for t in targets:
        for d in drivers:
            joined = pd.concat([delta[d].rename("x"), delta[t].rename("y")], axis=1).dropna()
            if len(joined) >= 3 and joined["x"].nunique() > 1 and joined["y"].nunique() > 1:
                r, p = stats.pearsonr(joined["x"], joined["y"])
                rho, p_rho = stats.spearmanr(joined["x"], joined["y"])
            else:
                r = p = rho = p_rho = float("nan")
            rows.append(
                {
                    "driver": d,
                    "target": t,
                    "n": len(joined),
                    "pearson_r": float(r),
                    "pearson_p": float(p),
                    "spearman_rho": float(rho),
                    "spearman_p": float(p_rho),
                }
            )
    return pd.DataFrame(rows)


def _fmt(x: Any, digits: int = 3) -> str:
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    if isinstance(x, (int, np.integer)):
        return f"{int(x):,}"
    if abs(float(x)) >= 1000:
        return f"{float(x):,.1f}"
    return f"{float(x):.{digits}f}"


def _fmt_p(p: float) -> str:
    if p is None or (isinstance(p, float) and np.isnan(p)):
        return "—"
    if p < 0.001:
        return "<0,001"
    return f"{p:.3f}".replace(".", ",")


def _write_report(
    out_dir: Path,
    raw: pd.DataFrame,
    summary: pd.DataFrame,
    paired: pd.DataFrame,
    mcnemar: dict[str, Any],
    corr: pd.DataFrame,
    scenario: str,
    networks: list[str],
    seeds: list[int],
    keep_runs: bool,
) -> Path:
    left, right = networks[0], networks[1]
    seed_label = f"{min(seeds)}–{max(seeds)}" if len(seeds) > 1 else str(seeds[0])
    lines: list[str] = []
    lines.append("# Benchmark đa seed — Smart WMS 5G")
    lines.append("")
    lines.append(f"- Kịch bản: **{scenario}** (cao điểm 11.11, 4,5× tải nền), 08:00–20:00, tick 5′")
    lines.append(f"- Mạng so sánh: **{left}** vs **{right}**")
    lines.append(f"- Seeds: **{seed_label}** (n = {len(seeds)} seed × 2 mạng = {len(raw)} lần chạy)")
    lines.append("- Nguồn: engine S0–S9, dữ liệu sinh theo luật, **mô phỏng — không phải đo thực địa**")
    lines.append(f"- Tạo lúc: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- Raw runs: `{out_dir / 'benchmark_seed_metrics.csv'}`")
    lines.append("")

    # 1) Bảng so sánh trung bình
    lines.append("## 1. Bảng so sánh đa seed (mean ± 95% CI)")
    lines.append("")
    lines.append(f"| Chỉ tiêu | {left} | {right} | Chênh ({right} − {left}) | p (paired t) |")
    lines.append("|---|---:|---:|---:|---:|")
    paired_map = paired.set_index("metric").to_dict(orient="index")
    for col, label, _note in SUMMARY_METRICS:
        if col not in summary["metric"].values:
            continue
        sl = summary[(summary["network"] == left) & (summary["metric"] == col)].iloc[0]
        sr = summary[(summary["network"] == right) & (summary["metric"] == col)].iloc[0]
        pdiff = paired_map.get(col)
        if sl["n"] == 0 or sr["n"] == 0:
            continue
        digits = 3 if abs(sl["mean"]) < 100 else 1
        left_txt = f"{_fmt(sl['mean'], digits)} ± {_fmt(sl['ci95'], digits)}"
        right_txt = f"{_fmt(sr['mean'], digits)} ± {_fmt(sr['ci95'], digits)}"
        if pdiff:
            diff_txt = f"{_fmt(pdiff['diff_mean'], digits)} ± {_fmt(pdiff['diff_ci95'], digits)}"
            p_txt = _fmt_p(pdiff["p_ttest_paired"])
        else:
            diff_txt = "—"
            p_txt = "—"
        lines.append(f"| {label} | {left_txt} | {right_txt} | {diff_txt} | {p_txt} |")
    lines.append("")
    lines.append("*Lưu ý: 95% CI tính theo phân phối t với n−1 bậc tự do; p là paired t-test trên từng seed. "
                 "Với lead thời gian, dài hơn không đồng nghĩa tốt hơn nếu dữ liệu trễ/cũ.*")
    lines.append("")

    # 2) Seed 7
    seed7 = raw[raw["seed"] == 7]
    if not seed7.empty:
        lines.append("## 2. Đối chiếu riêng seed 7 (bảng trong ảnh gốc)")
        lines.append("")
        lines.append(f"| Chỉ tiêu | {left} | {right} |")
        lines.append("|---|---:|---:|")
        s7 = seed7.set_index("network")
        for col, label, _note in SUMMARY_METRICS:
            if col not in s7.columns:
                continue
            vl = s7.at[left, col] if left in s7.index else None
            vr = s7.at[right, col] if right in s7.index else None
            if pd.isna(vl) and pd.isna(vr):
                continue
            lines.append(f"| {label} | {_fmt(vl)} | {_fmt(vr)} |")
        lines.append("")

    # 3) Phân rã nguyên nhân
    lines.append("## 3. Chênh lệch do đâu?")
    lines.append("")
    truth_same = _truth_identical(raw, left, right)
    lines.append(f"- **Ground truth giống hệt nhau theo từng seed giữa 2 mạng:** {'CÓ' if truth_same else 'KHÔNG'} "
                 f"({seed_label}; cùng một luồng kho S1, cùng tham số, cùng mô hình B2 và policy).")
    lines.append("- Vì vậy toàn bộ chênh lệch ở MAE/F1/detection/lead **chỉ đi qua chất lượng dữ liệu quan sát được** "
                 "sinh bởi S2–S3: mất gói, trễ dữ liệu, `data_age_s`, cờ `is_stale`, và giá trị hàng chờ bị trễ.")
    lines.append("")

    # telemetry & forecast subset table
    lines.append("### 3.1. Chất lượng dữ liệu quan sát (nguyên nhân gốc)")
    lines.append("")
    lines.append(f"| Chỉ tiêu | {left} | {right} |")
    lines.append("|---|---:|---:|")
    for col in [
        "drop_rate",
        "data_age_p50_s",
        "data_age_p95_s",
        "data_age_max_s",
        "stale_share",
        "obs_queue_mae",
        "obs_queue_mismatch_share",
        "capacity_mbps",
        "video_carry_share",
        "on_time_share",
        "delay_p95_s",
    ]:
        if col not in summary["metric"].values:
            continue
        sl = summary[(summary["network"] == left) & (summary["metric"] == col)].iloc[0]
        sr = summary[(summary["network"] == right) & (summary["metric"] == col)].iloc[0]
        digits = 4 if col in ("drop_rate", "stale_share", "obs_queue_mismatch_share") else 3
        lines.append(f"| {col} | {_fmt(sl['mean'], digits)} ± {_fmt(sl['ci95'], digits)} | {_fmt(sr['mean'], digits)} ± {_fmt(sr['ci95'], digits)} |")
    lines.append("")

    lines.append("### 3.2. Chỉ tiêu AI & cảnh báo sớm (hệ quả qua dữ liệu quan sát)")
    lines.append("")
    lines.append(f"| Chỉ tiêu | {left} | {right} |")
    lines.append("|---|---:|---:|")
    for col in [
        "mae_B2",
        "rmse_B2",
        "f1_B2",
        "precision_B2",
        "recall_B2",
        "pr_auc_B2",
        "alerts_B2",
        "detection_rate",
        "detected",
        "onsets",
        "lead_mean_min",
        "lead_median_min",
        "proposals",
        "moves",
        "approval_rate",
    ]:
        if col not in summary["metric"].values:
            continue
        sl = summary[(summary["network"] == left) & (summary["metric"] == col)].iloc[0]
        sr = summary[(summary["network"] == right) & (summary["metric"] == col)].iloc[0]
        digits = 3 if abs(sl["mean"]) < 100 else 1
        lines.append(f"| {col} | {_fmt(sl['mean'], digits)} ± {_fmt(sl['ci95'], digits)} | {_fmt(sr['mean'], digits)} ± {_fmt(sr['ci95'], digits)} |")
    lines.append("")

    lines.append("### 3.3. Kiểm định ghép cặp từng đợt nghẽn (McNemar)")
    lines.append("")
    lines.append("| Cặp kết quả (seed × zone@onset) | Số cặp |")
    lines.append("|---|---:|")
    lines.append(f"| Cả hai mạng cùng phát hiện | {mcnemar['both']} |")
    lines.append(f"| Chỉ {right} phát hiện | {mcnemar['right_only']} |")
    lines.append(f"| Chỉ {left} phát hiện | {mcnemar['left_only']} |")
    lines.append(f"| Cả hai bỏ sót | {mcnemar['neither']} |")
    lines.append(f"| Tổng cặp | {mcnemar['total_pairs']} |")
    lines.append("")
    lines.append(f"- McNemar exact p = **{_fmt_p(mcnemar['p_exact_mcnemar'])}**")
    lines.append("")

    lines.append("### 3.4. Tương quan giữa mức suy giảm dữ liệu mạng và mức thay đổi chỉ tiêu AI (theo seed)")
    lines.append("")
    lines.append("| Biến nguyên nhân (Δ = WiFi − 5G) | Biến kết quả | Pearson r | p | Spearman ρ | p |")
    lines.append("|---|---|---:|---:|---:|---:|")
    for row in corr.itertuples(index=False):
        lines.append(
            f"| {row.driver} | {row.target} | {_fmt(row.pearson_r)} | {_fmt_p(row.pearson_p)} | "
            f"{_fmt(row.spearman_rho)} | {_fmt_p(row.spearman_p)} |"
        )
    lines.append("")

    lines.append("### 3.5. Độ ổn định theo seed & mức độ đại diện của seed 7")
    lines.append("")
    onsets_left = raw[raw["network"] == left].set_index("seed")["onsets"].astype(float)
    onsets_right = raw[raw["network"] == right].set_index("seed")["onsets"].astype(float)
    onsets_med = float(onsets_left.mean())
    lines.append(
        f"- Số đợt nghẽn thật / seed: min {onsets_left.min():.0f}, trung vị {onsets_left.median():.0f}, "
        f"TB {onsets_med:.1f}, max {onsets_left.max():.0f} (n = {len(seeds)} seed)."
    )
    if 7 in onsets_left.index:
        rank = int((onsets_left > onsets_left.loc[7]).sum()) + 1
        lines.append(
            f"- Seed 7 có **{onsets_left.loc[7]:.0f} đợt** ({onsets_left.loc[7] / onsets_med:.1f}× mức TB) — "
            f"hạng {rank}/{len(onsets_left)} về số đợt. Các số trong bảng ảnh gốc là một seed đơn lẻ, "
            f"không đại diện cho phân bố đa seed."
        )
    lines.append("")
    lines.append("| Chỉ tiêu | Cả hai bằng | " + right + " cao hơn | " + left + " cao hơn | Δ trung bình ± SD |")
    lines.append("|---|---:|---:|---:|---:|")
    for col, label in [
        ("mae_B2", "MAE @15′"),
        ("f1_B2", "F1 @15′"),
        ("pr_auc_B2", "PR-AUC"),
        ("detection_rate", "Tỉ lệ phát hiện sớm"),
        ("lead_mean_min", "Lead trung bình"),
    ]:
        a = raw[raw["network"] == left].set_index("seed")[col].astype(float)
        b = raw[raw["network"] == right].set_index("seed")[col].astype(float)
        d = (b - a).dropna()
        lines.append(
            f"| {label} | {int((d.abs() <= 1e-12).sum())} | {int((d > 1e-12).sum())} | "
            f"{int((d < -1e-12).sum())} | {_fmt(d.mean())} ± {_fmt(d.std(ddof=1) if len(d) > 1 else 0.0)} |"
        )
    lines.append("")

    # 4) Kết luận tự động ngắn
    lines.append("## 4. Đọc kết quả")
    lines.append("")
    lines.append(_auto_conclusion(summary, paired, left, right, mcnemar))
    lines.append("")
    run_note = "Giữ lại toàn bộ thư mục run" if keep_runs else "Đã xoá thư mục run sau khi trích số liệu"
    lines.append(f"*{run_note}; artifact tổng hợp nằm trong `{out_dir}`.*")

    path = out_dir / "benchmark_report.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _truth_identical(raw: pd.DataFrame, left: str, right: str) -> bool:
    a = raw[raw["network"] == left].set_index("seed")["truth_md5"]
    b = raw[raw["network"] == right].set_index("seed")["truth_md5"]
    return bool((a.sort_index() == b.sort_index()).all())


def _auto_conclusion(
    summary: pd.DataFrame, paired: pd.DataFrame, left: str, right: str, mcnemar: dict[str, Any]
) -> str:
    def get(net: str, col: str, stat: str = "mean") -> float:
        s = summary[(summary["network"] == net) & (summary["metric"] == col)]
        return float(s.iloc[0][stat]) if len(s) else float("nan")

    def p_of(col: str) -> float:
        s = paired[paired["metric"] == col]
        return float(s.iloc[0]["p_ttest_paired"]) if len(s) else float("nan")

    parts = []
    parts.append(
        f"- Dữ liệu mạng: {left} có tuổi dữ liệu p95 {get(left, 'data_age_p95_s'):.1f} s, "
        f"stale {get(left, 'stale_share') * 100:.1f}%, mất gói {get(left, 'drop_rate') * 100:.2f}%; "
        f"{right} có p95 {get(right, 'data_age_p95_s'):.1f} s, stale {get(right, 'stale_share') * 100:.1f}%, "
        f"mất gói {get(right, 'drop_rate') * 100:.2f}%."
    )
    parts.append(
        f"- Dự báo @15′: MAE {get(left, 'mae_B2'):.3f} ({left}) vs {get(right, 'mae_B2'):.3f} ({right}), "
        f"paired p = {_fmt_p(p_of('mae_B2'))}; F1 {get(left, 'f1_B2'):.3f} vs {get(right, 'f1_B2'):.3f}, "
        f"paired p = {_fmt_p(p_of('f1_B2'))}."
    )
    parts.append(
        f"- Cảnh báo sớm: phát hiện {get(left, 'detected'):.2f}/{get(left, 'onsets'):.2f} vs "
        f"{get(right, 'detected'):.2f}/{get(right, 'onsets'):.2f}; lead TB {get(left, 'lead_mean_min'):.2f}′ vs "
        f"{get(right, 'lead_mean_min'):.2f}′, paired p = {_fmt_p(p_of('lead_mean_min'))}; "
        f"McNemar p = {_fmt_p(mcnemar['p_exact_mcnemar'])}."
    )
    parts.append(
        f"- Vận chuyển: uplink {get(left, 'capacity_mbps'):.1f} vs {get(right, 'capacity_mbps'):.1f} Mbps; "
        f"video nhận {get(left, 'video_carry_share') * 100:.1f}% vs {get(right, 'video_carry_share') * 100:.1f}%; "
        f"trễ p95 {get(left, 'delay_p95_s'):.3f} s vs {get(right, 'delay_p95_s'):.3f} s."
    )
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _parse_seeds(text: str) -> list[int]:
    seeds: list[int] = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo, hi = part.split("-", 1)
            seeds.extend(range(int(lo), int(hi) + 1))
        else:
            seeds.append(int(part))
    # giữ thứ tự, bỏ trùng
    return list(dict.fromkeys(seeds))


def run_benchmark(
    scenario: str = "11.11",
    networks: list[str] | None = None,
    seeds: list[int] | None = None,
    workers: int = 1,
    out_dir: str | Path = DEFAULT_OUT_DIR,
    config_dir: str | Path = DEFAULT_CONFIG_DIR,
    keep_runs: bool = False,
) -> dict[str, Any]:
    networks = networks or ["5G_SA", "WIFI6"]
    seeds = seeds or [7]
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    runs_dir = out_dir / "runs"

    tasks = []
    for seed in seeds:
        for net in networks:
            tasks.append(
                {
                    "config_dir": str(Path(config_dir).resolve()),
                    "out_dir": str((runs_dir / f"{scenario}__{net}__seed{seed}").resolve()),
                    "scenario": scenario,
                    "network": net,
                    "seed": seed,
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
                    print(
                        f"  [{done}/{len(tasks)}] {t['network']} seed {t['seed']} xong",
                        flush=True,
                    )
                except Exception as exc:  # pragma: no cover - lỗi runtime
                    print(
                        f"  LỖI {t['network']} seed {t['seed']}: {exc}",
                        file=sys.stderr,
                        flush=True,
                    )
                    raise

    raw = pd.DataFrame(rows).sort_values(["network", "seed"]).reset_index(drop=True)
    metric_cols = [col for col, _label, _note in SUMMARY_METRICS if col in raw.columns]
    summary = _build_summary(raw, networks, metric_cols)
    paired = _build_paired(raw, networks, metric_cols)
    mcnemar = _mcnemar(raw, networks[0], networks[1])
    corr = _correlations(raw, networks[0], networks[1])

    raw.to_csv(out_dir / "benchmark_seed_metrics.csv", index=False, encoding="utf-8-sig")
    summary.to_csv(out_dir / "benchmark_summary.csv", index=False, encoding="utf-8-sig")
    paired.to_csv(out_dir / "benchmark_paired_diffs.csv", index=False, encoding="utf-8-sig")
    corr.to_csv(out_dir / "benchmark_correlations.csv", index=False, encoding="utf-8-sig")
    report = _write_report(
        out_dir, raw, summary, paired, mcnemar, corr, scenario, networks, seeds, keep_runs
    )
    print(f"\nĐã ghi báo cáo: {report}")
    return {
        "raw": raw,
        "summary": summary,
        "paired": paired,
        "mcnemar": mcnemar,
        "correlations": corr,
        "report": report,
    }


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Benchmark đa seed Smart WMS 5G")
    parser.add_argument("--scenario", default=SETTINGS["scenario"])
    parser.add_argument(
        "--networks",
        default=",".join(SETTINGS["networks"]),
        help="Danh sách mạng, cách nhau bởi dấu phẩy (mặc định 5G_SA,WIFI6)",
    )
    parser.add_argument("--seeds", default=SETTINGS["seeds"], help="vd: 1-30 hoặc 7,8,9")
    parser.add_argument("--workers", type=int, default=SETTINGS["workers"])
    parser.add_argument("--out", default=SETTINGS["out"])
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_DIR))
    parser.add_argument("--keep-runs", action="store_true")
    args = parser.parse_args(argv)

    networks = [n.strip() for n in args.networks.split(",") if n.strip()]
    seeds = _parse_seeds(args.seeds)
    print(
        f"Benchmark: scenario={args.scenario} networks={networks} seeds={len(seeds)} "
        f"({min(seeds)}–{max(seeds)}) workers={args.workers}"
    )
    run_benchmark(
        scenario=args.scenario,
        networks=networks,
        seeds=seeds,
        workers=args.workers,
        out_dir=args.out,
        config_dir=args.config,
        keep_runs=args.keep_runs,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
