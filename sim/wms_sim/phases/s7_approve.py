"""S7 — Duyệt & thực thi (mô phỏng con người).

Ghi cả ba loại quyết định: duyệt / sửa / từ chối kèm lý do.
Chế độ mặc định là *chạy bóng*: không thật sự đổi người.
"""

from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd

from ..core.artifacts import require_columns, require_unique
from ..core.context import Context


class S7Approve:
    key = "S7"
    title = "Duyệt & thực thi"

    def run(self, ctx: Context) -> None:
        payload = ctx.store.read_json("recommendation")
        recs = payload.get("recommendations", [])
        cfg = ctx.policy.section("approval")
        rng = ctx.rng("S7")

        p_approve = float(cfg.get("approve", 0.7))
        p_modify = float(cfg.get("modify", 0.15))
        median = float(cfg.get("latency_median_min", 4.0))
        sigma = float(cfg.get("latency_sigma", 0.35))
        reasons = list(cfg.get("reject_reasons", ["Không có lý do"]))

        rows = []
        for rec in recs:
            u = float(rng.random())
            if u < p_approve:
                decision = "approve"
                reason = ""
                effective = rec["moves"]
            elif u < p_approve + p_modify:
                decision = "modify"
                reason = "Giảm số người chuyển"
                effective = [
                    {**move, "count": max(1, int(math.ceil(move["count"] / 2)))}
                    for move in rec["moves"]
                ]
            else:
                decision = "reject"
                reason = str(reasons[int(rng.integers(0, len(reasons)))])
                effective = []

            latency = float(rng.lognormal(mean=math.log(median), sigma=sigma))
            rows.append(
                {
                    "rec_id": rec["rec_id"],
                    "tick_min": int(rec["tick_min"]),
                    "decision": decision,
                    "reason": reason,
                    "latency_min": round(latency, 2),
                    "planned_moves": len(rec["moves"]),
                    "effective_moves": len(effective),
                    "planned_people": sum(int(m["count"]) for m in rec["moves"]),
                    "effective_people": sum(int(m["count"]) for m in effective),
                    "moves_json": json.dumps(effective, ensure_ascii=False),
                    "explain_text": rec.get("explain_text", ""),
                    "shadow_mode": True,
                }
            )

        log = pd.DataFrame(rows)
        if log.empty:
            log = pd.DataFrame(
                columns=[
                    "rec_id",
                    "tick_min",
                    "decision",
                    "reason",
                    "latency_min",
                    "planned_moves",
                    "effective_moves",
                    "planned_people",
                    "effective_people",
                    "moves_json",
                    "explain_text",
                    "shadow_mode",
                ]
            )
        else:
            require_unique(log, ["rec_id"], "action_log")
        require_columns(log, ["rec_id", "tick_min", "decision", "latency_min"], "action_log")

        ctx.store.write_df("action_log", log)
        approve_share = float((log["decision"] == "approve").mean()) if len(log) else 0.0
        ctx.note(
            f"S7 OK · {len(log)} quyết định · duyệt {approve_share:.0%} · "
            f"chế độ chạy bóng (không đổi người thật)"
        )
