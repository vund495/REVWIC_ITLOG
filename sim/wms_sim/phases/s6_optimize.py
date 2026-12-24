"""S6 — Tối ưu điều phối bằng OR-Tools CP-SAT.

Bài toán mỗi chu kỳ 5 phút:
    biến  n[z] ∈ [min_staff, max_staff]   số người ở khu z
    ràng buộc  tổng người theo nhóm kỹ năng không đổi
               tổng người chuyển trong tick ≤ max_moves_per_tick
               tổng người chuyển cả lần chạy ≤ ngân sách
    mục tiêu   cực tiểu thiếu hụt nhân lực có trọng số rủi ro + chi phí chuyển

Đầu ra giữ nguyên `recommendation.json`; phần ghép cặp người đi/đến dùng
khoảng cách đi bộ để chọn nguồn gần nhất.
"""

from __future__ import annotations

from collections import defaultdict

from ortools.sat.python import cp_model

from ..core.artifacts import require_columns
from ..core.alerts import load_ratio, staff_needed
from ..core.config import unwrap
from ..core.timeutil import hhmm
from ..core.context import Context


class S6Optimize:
    key = "S6"
    title = "Tối ưu điều phối (CP-SAT)"

    def run(self, ctx: Context) -> None:
        forecast = ctx.store.read_df("forecast")
        features = ctx.store.read_df("features")
        require_columns(
            forecast, ["model", "tick_min", "zone", "H", "p_congested", "queue_pred"], "forecast"
        )
        require_columns(
            features,
            ["tick_min", "zone", "H", "arrival_rate_5m", "queue_now", "capacity_per_min"],
            "features",
        )

        model_name = str(ctx.policy.get("forecast.model"))
        threshold = float(ctx.policy.get("forecast.alert_threshold"))
        warn = float(ctx.policy.get("alerts.tiers.warn_max", 0.85))
        opt = ctx.policy.section("optimize")
        horizon = int(opt["horizon_min"])
        max_per_tick = int(opt.get("max_moves_per_tick", 2))
        max_per_run = int(opt.get("max_moves_per_run", 24))
        max_extra = int(opt.get("max_extra_staff", 3))
        max_churn = int(opt.get("max_moves_per_shift", 3))
        min_ratio = float(opt.get("min_benefit_ratio", 3.0))
        weights = opt["weights"]

        subset = forecast[(forecast["model"] == model_name) & (forecast["H"] == horizon)]
        inflow = features[features["H"] == horizon][
            ["tick_min", "zone", "arrival_rate_5m", "queue_now", "capacity_per_min"]
        ]
        data = subset.merge(inflow, on=["tick_min", "zone"], how="left")
        if data.empty:
            raise ValueError(f"S6: không có dự báo model={model_name}, H={horizon}")

        zones = ctx.zones
        walk = ctx.warehouse.section("walk_matrix_min")
        staff_cfg = {z["id"]: int(z["staff"]) for z in zones}
        min_staff = {z["id"]: int(z.get("min_staff", 1)) for z in zones}
        skill = {z["id"]: str(z["skill"]) for z in zones}
        buffer = {
            z["id"]: int(z["stations"]) * int(z["buffer_per_station"]) for z in zones
        }
        rate_per_min = {
            z["id"]: float(unwrap(z["units_per_staff_hour"])) / 60.0 for z in zones
        }

        groups: dict[str, list[str]] = defaultdict(list)
        for z in zones:
            groups[skill[z["id"]]].append(z["id"])
        group_total = {g: sum(staff_cfg[z] for z in zs) for g, zs in groups.items()}
        max_staff = {
            z: min(group_total[skill[z]], staff_cfg[z] + max_extra) for z in staff_cfg
        }

        staff_now = dict(staff_cfg)
        move_zone = {z: 0 for z in staff_cfg}
        recommendations: list[dict] = []
        total_moves = 0
        rec_seq = 0

        for tick, group in data.groupby("tick_min", sort=True):
            if total_moves >= max_per_run:
                break
            g = group.set_index("zone")
            p = g["p_congested"].fillna(0.0).to_dict()
            q_now = g["queue_now"].fillna(0.0).to_dict()
            qpred = g["queue_pred"].fillna(0.0).to_dict()
            arrival = g["arrival_rate_5m"].fillna(0.0).to_dict()

            # Chỉ hành động từ mức Cảnh báo (ρ̂ ≥ watch_max) trở lên.
            rho = {
                z: load_ratio(
                    g["queue_now"].get(z, 0.0) if "queue_now" in g else 0.0,
                    arrival.get(z, 0.0),
                    g["capacity_per_min"].get(z, 0.0) if "capacity_per_min" in g else 0.0,
                    horizon,
                )
                for z in staff_cfg
            }
            if max(p.values()) < threshold or max(rho.values()) < warn:
                continue

            need = {}
            for z in staff_cfg:
                prod = max(rate_per_min[z], 1e-6)
                raw = staff_needed(q_now.get(z, 0.0), arrival.get(z, 0.0), horizon, prod)
                need[z] = int(min(max(1, raw), max_staff[z] * 2))

            solved = _solve(
                zones=list(staff_cfg),
                groups=groups,
                group_total=group_total,
                min_staff=min_staff,
                max_staff=max_staff,
                staff_now=staff_now,
                need=need,
                p=p,
                move_zone=move_zone,
                max_churn=max_churn,
                max_per_tick=max_per_tick,
                remaining=max_per_run - total_moves,
                seed=ctx.seed,
            )
            if solved is None:
                continue
            new_staff = solved

            diff = {z: new_staff[z] - staff_now[z] for z in staff_cfg}
            receivers = sorted([z for z, d in diff.items() if d > 0], key=lambda z: -p[z])
            donors = [z for z, d in diff.items() if d < 0]
            if not receivers:
                continue

            moves: list[dict] = []
            available = {z: -diff[z] for z in donors}
            for dest in receivers:
                need_count = diff[dest]
                while need_count > 0 and available:
                    source = min(
                        (z for z in available if skill[z] == skill[dest]),
                        key=lambda z: float(walk[z][dest]),
                        default=None,
                    )
                    if source is None:
                        break
                    count = min(need_count, available[source])
                    walk_min = float(walk[source][dest])
                    moves.append(
                        {
                            "from": source,
                            "to": dest,
                            "count": int(count),
                            "walk_min": walk_min,
                            "skill": skill[source],
                            "p_from": round(float(p[source]), 3),
                            "p_to": round(float(p[dest]), 3),
                        }
                    )
                    available[source] -= count
                    need_count -= count
                    if available[source] <= 0:
                        del available[source]
            if not moves:
                continue

            benefit = sum(
                max(0.0, m["p_to"] - m["p_from"])
                * max(1.0, qpred[m["to"]] - buffer[m["to"]])
                * m["count"]
                for m in moves
            )
            cost = sum(
                (m["walk_min"] * float(weights.get("move", 0.25))
                 + float(weights.get("churn", 0.4))) * m["count"]
                for m in moves
            )
            if benefit <= min_ratio * cost:
                continue

            for move in moves:
                staff_now[move["from"]] -= move["count"]
                staff_now[move["to"]] += move["count"]
                move_zone[move["to"]] += move["count"]
            total_moves += sum(m["count"] for m in moves)

            rec_seq += 1
            first = moves[0]
            recommendations.append(
                {
                    "rec_id": f"REC-{rec_seq:05d}",
                    "scenario": ctx.scenario,
                    "network": ctx.network,
                    "tick_min": int(tick),
                    "clock": hhmm(int(tick), ctx.start_minute),
                    "horizon_min": horizon,
                    "moves": moves,
                    "benefit": round(benefit, 2),
                    "cost": round(cost, 2),
                    "explain_text": (
                        f"{hhmm(int(tick), ctx.start_minute)} · CP-SAT chọn chuyển "
                        f"{sum(m['count'] for m in moves)} người tới "
                        f"{', '.join(sorted({m['to'] for m in moves}))} "
                        f"(rủi ro {max(m['p_to'] for m in moves):.0%}, "
                        f"lợi ích {benefit:.1f} > {min_ratio:.0f}× chi phí {cost:.1f}; "
                        f"đi gần nhất {first['walk_min']:.0f}′)."
                    ),
                    "engine": "cp-sat",
                }
            )

        payload = {
            "scenario": ctx.scenario,
            "network": ctx.network,
            "seed": ctx.seed,
            "forecast_model": model_name,
            "horizon_min": horizon,
            "alert_threshold": threshold,
            "engine": "cp-sat",
            "total_moves": total_moves,
            "recommendations": recommendations,
        }
        ctx.store.write_json("recommendation", payload)
        ctx.note(
            f"S6 OK · CP-SAT · {len(recommendations)} đề xuất · {total_moves} lượt chuyển người"
        )


def _solve(
    *,
    zones: list[str],
    groups: dict[str, list[str]],
    group_total: dict[str, int],
    min_staff: dict[str, int],
    max_staff: dict[str, int],
    staff_now: dict[str, int],
    need: dict[str, int],
    p: dict[str, float],
    move_zone: dict[str, int],
    max_churn: int,
    max_per_tick: int,
    remaining: int,
    seed: int,
) -> dict[str, int] | None:
    model = cp_model.CpModel()
    n = {
        z: model.NewIntVar(min_staff[z], max_staff[z], f"n_{z}")
        for z in zones
    }

    for skill, zs in groups.items():
        model.Add(sum(n[z] for z in zs) == group_total[skill])

    up: dict[str, cp_model.IntVar] = {}
    short: dict[str, cp_model.IntVar] = {}
    for z in zones:
        up[z] = model.NewIntVar(0, max_staff[z] - min_staff[z], f"up_{z}")
        model.Add(up[z] >= n[z] - staff_now[z])
        model.Add(move_zone[z] + up[z] <= max_churn)

        short[z] = model.NewIntVar(0, max(1, need[z]), f"short_{z}")
        model.Add(short[z] >= need[z] - n[z])

    model.Add(sum(up.values()) <= max_per_tick)
    model.Add(sum(up.values()) <= remaining)

    model.Minimize(
        sum(int(100 * (1.0 + float(p.get(z, 0.0)))) * short[z] for z in zones)
        + 20 * sum(up.values())
    )

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 1.0
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = int(seed)
    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None
    return {z: int(solver.Value(n[z])) for z in zones}
