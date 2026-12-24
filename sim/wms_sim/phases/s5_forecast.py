"""S5 — Dự báo nghẽn.

Ba mức bắt buộc:
    B0 giữ nguyên   q̂ = q(t)
    B1 chất lỏng    q̂ = clamp(q(t) + (λ̂ − μ)·H, 0, đệm vật lý)
    B2 lai          B1 co theo độ tin cậy của dữ liệu (M1: mô hình biết mình đang mù)

B2 có hai dạng, cùng tên để giữ hợp đồng artifact:
    * **công thức** (mặc định khi chưa có mô hình): trộn B1 và B0 theo tuổi dữ liệu
    * **học** (khi có `models/b2_lightgbm.txt`): B1 + phần dư do LightGBM dự báo,
      xác suất nghẽn lấy từ mô hình phân loại

Huấn luyện: ``python -m wms_sim.train`` (xem README mục "Huấn luyện B2").
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..core import baselines
from ..core.artifacts import require_columns
from ..core.context import Context
from ..ml import load_learned

SIM_ROOT = Path(__file__).resolve().parents[2]


class S5Forecast:
    key = "S5"
    title = "Dự báo nghẽn"

    def run(self, ctx: Context) -> None:
        feats = ctx.store.read_df("features")
        require_columns(
            feats,
            ["tick_min", "zone", "H", "queue_now", "queue_slope_per_min", "arrival_rate_5m", "buffer", "hard_buffer", "data_age_s"],
            "features",
        )

        policy = ctx.policy.section("forecast")
        halflife_min = float(policy.get("b2_halflife_min", 2.0))
        unc = float(policy.get("uncertainty_base", 0.20))
        use_learned = bool(policy.get("use_learned", True))
        model_dir = _model_dir(ctx, policy)
        learned = load_learned(model_dir) if use_learned else None

        q = feats["queue_now"].to_numpy(dtype=float)
        arrival = feats["arrival_rate_5m"].to_numpy(dtype=float)
        cap = feats["capacity_per_min"].to_numpy(dtype=float)
        buffer = feats["buffer"].to_numpy(dtype=float)
        hard = feats["hard_buffer"].to_numpy(dtype=float)
        horizon = feats["H"].to_numpy(dtype=float)
        age = feats["data_age_s"].to_numpy(dtype=float)

        b0 = baselines.b0_hold(q, hard)
        b1 = baselines.b1_liquid(q, arrival, cap, horizon, hard)
        rel = baselines.reliability(age, halflife_min)
        b2 = baselines.blend(b0, b1, rel)

        p_from_model = None
        if learned is not None:
            b2 = np.clip(b1 + learned.residual(feats), 0.0, hard)
            p_from_model = learned.prob(feats)

        frames = []
        for model, pred in (("B0", b0), ("B1", b1), ("B2", b2)):
            p = baselines.congestion_prob(pred, buffer, unc, horizon, rel)
            if model == "B2" and p_from_model is not None:
                # Mô hình đã học cả xác suất; vẫn co về 0,5 khi dữ liệu cũ.
                p = rel * p_from_model + (1.0 - rel) * 0.5
            sigma = baselines.interval_sigma(buffer, unc, horizon, age)

            frames.append(
                pd.DataFrame(
                    {
                        "model": model,
                        "tick_min": feats["tick_min"].to_numpy(),
                        "zone": feats["zone"].to_numpy(),
                        "H": feats["H"].to_numpy(),
                        "p_congested": p,
                        "queue_pred": pred,
                        "ci_low": np.maximum(0.0, pred - 1.96 * sigma),
                        "ci_high": pred + 1.96 * sigma,
                        "reliability": rel,
                        "data_age_s": age,
                        "is_stale": feats["is_stale"].to_numpy(),
                    }
                )
            )

        forecast = pd.concat(frames, ignore_index=True)
        require_columns(
            forecast,
            ["model", "tick_min", "zone", "H", "p_congested", "queue_pred", "ci_low", "ci_high"],
            "forecast",
        )
        ctx.store.write_df("forecast", forecast)

        source = "lightgbm" if learned is not None else "formula"
        meta = {
            "b2_source": source,
            "model_dir": str(model_dir),
            "halflife_min": halflife_min,
            "uncertainty_base": unc,
        }
        if learned is not None:
            meta["model"] = {
                key: learned.meta.get(key)
                for key in ("version", "trained_at", "train_seeds", "test_seeds", "rows_train", "config_hash")
                if key in learned.meta
            }
        ctx.store.write_json("forecast_meta", meta)

        label = "LightGBM (phần dư)" if learned is not None else "công thức"
        ctx.note(
            f"S5 OK · 3 mức nền B0/B1/B2 · B2={label} · {len(forecast):,} dòng dự báo"
        )


def _model_dir(ctx: Context, policy) -> Path:
    """Thư mục mô hình: mặc định `sim/models`, cho phép ghi đè trong policy."""
    configured = policy.get("learned_model_dir")
    if configured:
        path = Path(str(configured))
        return path if path.is_absolute() else (ctx.config_dir.parent / path).resolve()
    return SIM_ROOT / "models"
