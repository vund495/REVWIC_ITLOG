"""S9 — Đánh giá.

Đo ba mức nền trên cùng chân lý, báo cáo cả trường hợp xấu nhất:
MAE/RMSE hàng đợi, F1/PR-AUC lớp nghẽn, thời gian cảnh báo sớm,
tỉ lệ duyệt và chất lượng dữ liệu theo từng mạng.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ..core.artifacts import require_columns
from ..core.config import unwrap
from ..core.alerts import (
    ACTIONS,
    LABELS,
    TIERS,
    classify,
    load_ratio,
    queue_wait_min,
    was_downgraded,
)
from ..core.timeutil import hhmm
from ..core.context import Context


class S9Evaluate:
    key = "S9"
    title = "Đánh giá"

    def run(self, ctx: Context) -> None:
        forecast = ctx.store.read_df("forecast")
        truth = ctx.store.read_df("ground_truth")
        actions = ctx.store.read_df("action_log")
        zone_state = ctx.store.read_df("zone_state")
        net = ctx.store.read_df("events_net")
        features = ctx.store.read_df("features")

        tau = float(unwrap(ctx.policy.get("forecast.alert_threshold")))
        target_lead = float(ctx.policy.get("evaluation.early_warning_target_min"))
        lookback = float(ctx.policy.get("evaluation.lookback_min"))
        primary_h = int(ctx.policy.section("optimize")["horizon_min"])

        require_columns(truth, ["tick_min", "zone", "queue_len", "congested"], "ground_truth")
        require_columns(
            forecast, ["model", "tick_min", "zone", "H", "p_congested", "queue_pred"], "forecast"
        )

        models: dict[str, dict[str, dict]] = {}
        for (model, horizon), group in forecast.groupby(["model", "H"], sort=True):
            frame = _attach_truth(group, truth, int(horizon))
            metrics = _regression(frame)
            metrics.update(_classification(frame, tau))
            models.setdefault(str(model), {})[str(int(horizon))] = metrics

        early = _early_warning(
            forecast, truth, model="B2", horizon=primary_h, tau=tau, lookback=lookback
        )

        alerts_cfg = ctx.policy.section("alerts")
        tier_cfg = dict(alerts_cfg.get("tiers") or {})
        tier_cfg["guard"] = alerts_cfg.get("guard") or {}
        alerts = _alert_ladder(forecast, features, model="B2", horizon=primary_h, cfg=tier_cfg)

        decisions = actions["decision"].value_counts().to_dict() if len(actions) else {}
        total = int(len(actions))
        approval_rate = (
            float((actions["decision"] == "approve").mean()) if total else 0.0
        )
        modify_rate = float((actions["decision"] == "modify").mean()) if total else 0.0
        reject_rate = float((actions["decision"] == "reject").mean()) if total else 0.0

        age = zone_state["data_age_s"].dropna()
        data_quality = {
            "drop_rate": float(net["dropped"].mean()) if len(net) else 0.0,
            "data_age_p50_s": float(age.quantile(0.50)) if len(age) else None,
            "data_age_p95_s": float(age.quantile(0.95)) if len(age) else None,
            "data_age_max_s": float(age.max()) if len(age) else None,
            "stale_share": float(zone_state["is_stale"].mean()) if len(zone_state) else 0.0,
            "events_total": int(len(net)),
        }

        payload = {
            "scenario": ctx.scenario,
            "network": ctx.network,
            "seed": ctx.seed,
            "primary_horizon": primary_h,
            "alert_threshold": tau,
            "models": models,
            "forecast_meta": _forecast_meta(ctx),
            "early_warning": early,
            "alerts": alerts,
            "actions": {
                "proposals": total,
                "decisions": decisions,
                "approval_rate": approval_rate,
                "modify_rate": modify_rate,
                "reject_rate": reject_rate,
                "avg_latency_min": float(actions["latency_min"].mean()) if total else None,
                "target_lead_min": target_lead,
            },
            "data_quality": data_quality,
        }
        ctx.store.write_json("metrics", payload)
        ctx.store.write_text("summary", _summary_markdown(ctx, payload))
        ctx.note(
            f"S9 OK · B2@{primary_h}′ F1={models.get('B2', {}).get(str(primary_h), {}).get('f1', 0):.2f} · "
            f"cảnh báo sớm TB={early.get('mean_lead_min') or 0:.1f}′ · "
            f"tuổi dữ liệu p95={data_quality['data_age_p95_s'] or 0:.1f} s"
        )


def _forecast_meta(ctx: Context) -> dict | None:
    """S5 ghi nguồn của B2 (công thức hay LightGBM); thiếu tệp thì bỏ qua."""
    try:
        return ctx.store.read_json("forecast_meta")
    except FileNotFoundError:
        return None


def _attach_truth(forecast: pd.DataFrame, truth: pd.DataFrame, horizon: int) -> pd.DataFrame:
    future = truth[["tick_min", "zone", "queue_len", "congested"]].copy()
    future = future.rename(columns={"queue_len": "queue_actual", "congested": "y_congested"})
    future["tick_min"] = future["tick_min"] - horizon
    frame = forecast.merge(future, on=["tick_min", "zone"], how="left")
    return frame.dropna(subset=["queue_actual"])


def _regression(frame: pd.DataFrame) -> dict:
    if frame.empty:
        return {"n": 0, "mae": None, "rmse": None}
    error = frame["queue_pred"].to_numpy(float) - frame["queue_actual"].to_numpy(float)
    return {
        "n": int(len(frame)),
        "mae": float(np.mean(np.abs(error))),
        "rmse": float(np.sqrt(np.mean(error**2))),
        "worst_abs_error": float(np.max(np.abs(error))),
    }


def _classification(frame: pd.DataFrame, tau: float) -> dict:
    if frame.empty:
        return {"precision": None, "recall": None, "f1": None, "pr_auc": None, "alerts": 0}
    y = frame["y_congested"].astype(bool).to_numpy()
    prob = frame["p_congested"].to_numpy(float)
    pred = prob >= tau
    tp = int(np.sum(pred & y))
    fp = int(np.sum(pred & ~y))
    fn = int(np.sum(~pred & y))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "pr_auc": _average_precision(y, prob),
        "alerts": int(pred.sum()),
    }


def _average_precision(y: np.ndarray, prob: np.ndarray) -> float | None:
    if len(np.unique(y)) < 2:
        return None
    try:
        from sklearn.metrics import average_precision_score

        return float(average_precision_score(y, prob))
    except ImportError:  # pragma: no cover
        return None


def _early_warning(
    forecast: pd.DataFrame, truth: pd.DataFrame, model: str, horizon: int, tau: float, lookback: float
) -> dict:
    subset = forecast[(forecast["model"] == model) & (forecast["H"] == horizon)]
    leads: list[float] = []
    onsets_total = 0
    for zone, group in truth.groupby("zone", sort=True):
        group = group.sort_values("tick_min")
        congested = group["congested"].astype(bool).to_numpy()
        ticks = group["tick_min"].to_numpy()
        previous = np.r_[False, congested[:-1]]
        onsets = ticks[congested & ~previous]
        onsets_total += len(onsets)
        for onset in onsets:
            window = subset[
                (subset["zone"] == zone)
                & (subset["tick_min"] < onset)
                & (subset["tick_min"] >= onset - lookback)
                & (subset["p_congested"] >= tau)
            ]
            if not window.empty:
                leads.append(float(onset - window["tick_min"].max()))

    return {
        "model": model,
        "horizon_min": horizon,
        "onsets": int(onsets_total),
        "detected": len(leads),
        "detection_rate": float(len(leads) / onsets_total) if onsets_total else 0.0,
        "mean_lead_min": float(np.mean(leads)) if leads else None,
        "median_lead_min": float(np.median(leads)) if leads else None,
        "min_lead_min": float(np.min(leads)) if leads else None,
    }


def _alert_ladder(
    forecast: pd.DataFrame, features: pd.DataFrame, model: str, horizon: int, cfg: dict
) -> dict:
    """Phân loại từng phút-khu theo ρ̂ và đếm số lần phải hạ mức vì tải ngắn."""
    subset = forecast[(forecast["model"] == model) & (forecast["H"] == horizon)][
        ["tick_min", "zone"]
    ]
    cols = ["tick_min", "zone", "queue_now", "arrival_rate_5m", "capacity_per_min"]
    feats = features[features["H"] == horizon][cols].copy()
    feats["arrival_rate_5m"] = feats["arrival_rate_5m"].fillna(0.0)
    frame = subset.merge(feats, on=["tick_min", "zone"], how="left").dropna(
        subset=["queue_now", "capacity_per_min"]
    )

    counts = {tier: 0 for tier in TIERS}
    by_zone: dict[str, dict[str, int]] = {}
    downgraded = 0
    for row in frame.itertuples(index=False):
        rho = load_ratio(row.queue_now, row.arrival_rate_5m, row.capacity_per_min, horizon)
        wait = queue_wait_min(row.queue_now, row.arrival_rate_5m)
        tier = classify(rho, row.queue_now, wait, cfg)
        downgraded += int(was_downgraded(rho, row.queue_now, wait, cfg))
        counts[tier] += 1
        by_zone.setdefault(row.zone, {t: 0 for t in TIERS})[tier] += 1

    rows = sum(counts.values())
    denom = rows or 1
    return {
        "model": model,
        "horizon_min": horizon,
        "rows": int(rows),
        "thresholds": {
            "safe_max": float(cfg.get("safe_max", 0.70)),
            "watch_max": float(cfg.get("watch_max", 0.85)),
            "warn_max": float(cfg.get("warn_max", 1.00)),
        },
        "counts": counts,
        "share": {tier: counts[tier] / denom for tier in TIERS},
        "by_zone": by_zone,
        "guard_downgrades": int(downgraded),
    }


def _summary_markdown(ctx: Context, payload: dict) -> str:
    lines = [
        f"# Kết quả — {payload['scenario']} / {payload['network']} / seed {payload['seed']}",
        "",
        f"- Khung giờ mô phỏng: {hhmm(0, ctx.start_minute)}–{hhmm(ctx.day_minutes, ctx.start_minute)}, tick {ctx.tick_minutes}′",
        f"- Chân trời chính: {payload['primary_horizon']} phút; ngưỡng cảnh báo {payload['alert_threshold']:.2f}",
        "",
        "## Ba mức nền",
        "",
        "| Model | H (′) | MAE | RMSE | F1 | PR-AUC |",
        "|---|---|---|---|---|---|",
    ]
    for model, horizons in payload["models"].items():
        for horizon, m in horizons.items():
            def fmt(x):
                return "—" if x is None else f"{x:.2f}"

            lines.append(
                f"| {model} | {horizon} | {fmt(m.get('mae'))} | {fmt(m.get('rmse'))} | "
                f"{fmt(m.get('f1'))} | {fmt(m.get('pr_auc'))} |"
            )

    fm = payload.get("forecast_meta") or {}
    if fm.get("b2_source"):
        label = "LightGBM (học phần dư)" if fm["b2_source"] == "lightgbm" else "công thức (chưa huấn luyện)"
        info = fm.get("model") or {}
        note = ""
        if info.get("train_seeds"):
            note = f" · train seed {info['train_seeds']} · test seed {info.get('test_seeds')}"
        lines += ["", f"- B2: **{label}**{note}"]

    early = payload["early_warning"]
    mean_lead = early["mean_lead_min"]
    mean_lead_text = "—" if mean_lead is None else f"{mean_lead:.1f}"
    latency = payload["actions"]["avg_latency_min"]
    latency_text = "—" if latency is None else f"{latency:.1f} phút"
    lines += [
        "",
        "## Cảnh báo sớm",
        "",
        f"- Số lần nghẽn thật: {early['onsets']} · phát hiện: {early['detected']} "
        f"({early['detection_rate']:.0%})",
        f"- Cảnh báo sớm trung bình: {mean_lead_text} phút",
    ]

    alerts = payload["alerts"]
    bands = {
        "an_toan": "< 70%",
        "theo_doi": "70–85%",
        "canh_bao": "85–100%",
        "qua_tai": "trên 100%",
    }
    lines += [
        "",
        f"## Phân loại cảnh báo (ρ̂ @{alerts['horizon_min']}′)",
        "",
        "| Mức | Tỉ lệ tải | Số phút-khu | Hành động |",
        "|---|---|---|---|",
    ]
    for tier in TIERS:
        lines.append(
            f"| {LABELS[tier]} | {bands[tier]} | {alerts['counts'][tier]} "
            f"({alerts['share'][tier]:.0%}) | {ACTIONS[tier]} |"
        )
    lines += [
        "",
        f"- Hạ mức do tải ngắn (hàng chờ dưới 5 đơn hoặc non hơn 10′): "
        f"{alerts['guard_downgrades']} phút-khu",
        "",
        "## Chất lượng dữ liệu",
        "",
        f"- Mất gói: {payload['data_quality']['drop_rate']:.2%}",
        f"- Tuổi dữ liệu p95: {payload['data_quality']['data_age_p95_s'] or 0:.1f} s · "
        f"max: {payload['data_quality']['data_age_max_s'] or 0:.1f} s",
        f"- Tỉ lệ ô dữ liệu cũ: {payload['data_quality']['stale_share']:.0%}",
        "",
        "## Quyết định",
        "",
        f"- Đề xuất: {payload['actions']['proposals']} · duyệt: {payload['actions']['approval_rate']:.0%}"
        f" · sửa: {payload['actions']['modify_rate']:.0%}"
        f" · từ chối: {payload['actions']['reject_rate']:.0%}",
        f"- Độ trễ duyệt trung bình: {latency_text}",
    ]
    return "\n".join(lines) + "\n"
