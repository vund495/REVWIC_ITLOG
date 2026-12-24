"""S8 — Phản hồi & học lại.

Vì đang ở chế độ chạy bóng, S8 ghi *kết quả thật nếu đề xuất được thực thi*
theo chân lý mô phỏng, nhưng đánh dấu ``executed=False``.
TODO: vòng kín thật — áp dụng quyết định vào trạng thái S3 và huấn luyện lại S5.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ..core.artifacts import require_columns
from ..core.config import unwrap
from ..core.context import Context


class S8Feedback:
    key = "S8"
    title = "Phản hồi & học lại"

    def run(self, ctx: Context) -> None:
        log = ctx.store.read_df("action_log")
        forecast = ctx.store.read_df("forecast")
        truth = ctx.store.read_df("ground_truth")

        model = str(ctx.policy.get("forecast.model"))
        horizon = int(ctx.policy.section("optimize")["horizon_min"])
        threshold = float(unwrap(ctx.policy.get("forecast.alert_threshold")))

        fc = forecast[(forecast["model"] == model) & (forecast["H"] == horizon)].copy()
        future = truth[["tick_min", "zone", "queue_len", "congested"]].rename(
            columns={"queue_len": "actual_queue", "congested": "actual_congested"}
        )
        future["tick_min"] = future["tick_min"] - horizon

        merged = fc.merge(future, on=["tick_min", "zone"], how="left")

        rows = []
        for _, action in log.iterrows():
            moves = json.loads(action["moves_json"]) if action["moves_json"] else []
            if not moves:
                rows.append(
                    {
                        "rec_id": action["rec_id"],
                        "tick_min": int(action["tick_min"]),
                        "decision": action["decision"],
                        "target_zone": "",
                        "p_forecast": np.nan,
                        "actual_queue": np.nan,
                        "actual_congested": np.nan,
                        "alert_hit": np.nan,
                        "executed": False,
                        "shadow_mode": True,
                    }
                )
                continue
            for move in moves:
                target = move["to"]
                hit = merged[
                    (merged["tick_min"] == int(action["tick_min"]))
                    & (merged["zone"] == target)
                ]
                p_forecast = float(hit["p_congested"].iloc[0]) if len(hit) else np.nan
                actual_q = float(hit["actual_queue"].iloc[0]) if len(hit) else np.nan
                actual_c = hit["actual_congested"].iloc[0] if len(hit) else np.nan
                alert_hit = (
                    bool((p_forecast >= threshold) == bool(actual_c))
                    if pd.notna(actual_c) and pd.notna(p_forecast)
                    else np.nan
                )
                rows.append(
                    {
                        "rec_id": action["rec_id"],
                        "tick_min": int(action["tick_min"]),
                        "decision": action["decision"],
                        "target_zone": target,
                        "p_forecast": p_forecast,
                        "actual_queue": actual_q,
                        "actual_congested": actual_c,
                        "alert_hit": alert_hit,
                        "executed": False,
                        "shadow_mode": True,
                    }
                )

        feedback = pd.DataFrame(rows)
        if feedback.empty:
            feedback = pd.DataFrame(
                columns=[
                    "rec_id",
                    "tick_min",
                    "decision",
                    "target_zone",
                    "p_forecast",
                    "actual_queue",
                    "actual_congested",
                    "alert_hit",
                    "executed",
                    "shadow_mode",
                ]
            )
        require_columns(
            feedback,
            ["rec_id", "tick_min", "decision", "target_zone", "p_forecast", "actual_queue"],
            "feedback",
        )
        ctx.store.write_df("feedback", feedback)
        ctx.note(
            f"S8 OK · {len(feedback)} dòng phản hồi · chạy bóng nên chưa tác động trạng thái"
        )
