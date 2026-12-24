"""Biểu đồ Altair cho giao diện (dùng palette và font REV WIC 2026)."""
from __future__ import annotations

from typing import Any

import altair as alt
import pandas as pd

from .sim_runner import DAY_MINUTES, ZONE_COLORS, ZONE_IDS, ZONE_NAMES, clock

FONT = "Be Vietnam Pro"
AXIS_LABEL = "#4A5878"
AXIS_TITLE = "#4A5878"
AXIS_LINE = "#DCE3EF"
GRID = "#E8EEF8"


def _num(value: Any) -> float:
    """None / chuỗi rỗng (ngày không nghẽn) quy về 0.0 để biểu đồ không lỗi."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _axis(title: str, **kwargs: Any) -> alt.Axis:
    return alt.Axis(
        title=title,
        labelColor=AXIS_LABEL,
        titleColor=AXIS_TITLE,
        titleFontSize=12,
        titleFontWeight=600,
        labelFontSize=11,
        domainColor=AXIS_LINE,
        tickColor=AXIS_LINE,
        gridColor=GRID,
        titlePadding=14,
        labelPadding=8,
        **kwargs,
    )


def _legend() -> alt.Legend:
    return alt.Legend(
        orient="top",
        title=None,
        labelColor="#0A1E4A",
        labelFontSize=12,
        labelFontWeight=600,
        symbolType="stroke",
        symbolStrokeWidth=3,
        symbolSize=160,
        columnPadding=18,
        padding=6,
    )


def _configure(chart: alt.TopLevelMixin) -> alt.TopLevelMixin:
    return (
        chart.configure(
            background="transparent",
            font=FONT,
            view=alt.ViewConfig(stroke=None),
        )
        .configure_legend(labelLimit=220)
    )


_SHORT_ZONE = {"receiving": "Nhận", "putaway": "Cất", "picking": "Lấy", "packing": "Đóng gói", "shipping": "Xuất"}


def queue_chart(truth: pd.DataFrame, result: dict[str, Any]) -> alt.TopLevelMixin:
    """Đường hàng chờ 5 khu theo thời gian + vạch thời điểm CP-SAT đề xuất điều phối.

    Dữ liệu được xoay thành một dòng mỗi mốc phút để lớp bắt sự kiện (hit layer) phủ
    toàn bộ chiều cao biểu đồ: di chuột ở bất kỳ đâu cũng hiện tooltip đủ 5 khu.
    """
    df = truth[["tick_min", "zone", "queue_len", "staff"]].copy()
    q = df.pivot_table(index="tick_min", columns="zone", values="queue_len", aggfunc="first")
    s = df.pivot_table(index="tick_min", columns="zone", values="staff", aggfunc="first")
    wide = (
        q.add_prefix("q_")
        .join(s.add_prefix("s_"))
        .reset_index()
        .sort_values("tick_min")
        .reset_index(drop=True)
    )
    wide["Giờ"] = wide["tick_min"].map(clock)
    wide["Nhân sự"] = [
        " · ".join(f"{_SHORT_ZONE[z]} {row[f's_{z}']:.0f}" for z in ZONE_IDS) for _, row in wide.iterrows()
    ]
    qcols = [f"q_{z}" for z in ZONE_IDS]
    long = wide.melt(
        id_vars=["tick_min", "Giờ"], value_vars=qcols, var_name="zone_col", value_name="queue_len"
    )
    long["zone"] = long["zone_col"].str.slice(2)
    long["Khu"] = long["zone"].map(ZONE_NAMES)
    zone_domain = [ZONE_NAMES[z] for z in ZONE_IDS]
    zone_range = [ZONE_COLORS[z] for z in ZONE_IDS]

    x = alt.X(
        "tick_min:Q",
        title="Giờ trong ca",
        scale=alt.Scale(domain=[0, DAY_MINUTES], nice=False),
        axis=_axis(
            "Giờ trong ca",
            values=list(range(0, DAY_MINUTES + 1, 60)),
            labelExpr="format(8 + floor(datum.value / 60), '02d') + ':00'",
            grid=False,
            tickMinStep=60,
        ),
    )
    y = alt.Y(
        "queue_len:Q",
        title="Số đơn đang chờ",
        axis=_axis("Số đơn đang chờ", tickCount=5, grid=True, gridDash=[3, 4], format=".0f"),
    )
    color = alt.Color("Khu:N", scale=alt.Scale(domain=zone_domain, range=zone_range), legend=_legend())
    color_plain = alt.Color("Khu:N", scale=alt.Scale(domain=zone_domain, range=zone_range), legend=None)

    nearest = alt.selection_point(
        nearest=True,
        on="pointerover",
        fields=["tick_min"],
        empty=False,
        clear="pointerout",
    )

    lines = alt.Chart(long).mark_line(
        strokeWidth=2.7, interpolate="monotone", strokeCap="round", strokeJoin="round"
    ).encode(x=x, y=y, color=color)

    layers: list[alt.TopLevelMixin] = [lines]

    recs = result.get("recommendation", {}).get("recommendations", [])
    if recs:
        rec_rows = []
        for rec in recs:
            moves = rec.get("moves", [])
            text = "; ".join(
                f"{mv.get('count', 0)} người {ZONE_NAMES.get(mv.get('from'), mv.get('from'))} → "
                f"{ZONE_NAMES.get(mv.get('to'), mv.get('to'))}"
                for mv in moves
            )
            rec_rows.append(
                {
                    "tick_min": rec.get("tick_min"),
                    "Giờ": rec.get("clock", clock(rec.get("tick_min", 0))),
                    "Đề xuất": text,
                    "Lợi ích": rec.get("benefit", 0.0),
                }
            )
        rec_df = pd.DataFrame(rec_rows).drop_duplicates(subset=["tick_min"])
        rec_rules = (
            alt.Chart(rec_df)
            .mark_rule(color="#F97316", strokeWidth=1.6, strokeDash=[5, 4], opacity=0.95)
            .encode(
                x=alt.X("tick_min:Q", axis=None),
                tooltip=[
                    alt.Tooltip("Giờ:N", title="Đề xuất lúc"),
                    alt.Tooltip("Đề xuất:N", title="Điều chuyển"),
                    alt.Tooltip("Lợi ích:Q", title="Lợi ích", format=".1f"),
                ],
            )
        )
        layers.append(rec_rules)

    hover_rule = (
        alt.Chart(wide)
        .mark_rule(color="#94A3B8", strokeWidth=1, strokeDash=[3, 4])
        .encode(
            x=alt.X("tick_min:Q", axis=None),
            opacity=alt.condition(nearest, alt.value(0.6), alt.value(0)),
        )
    )
    points = (
        alt.Chart(long)
        .mark_point(filled=True, size=78, opacity=1)
        .encode(
            x=x,
            y=y,
            color=color_plain,
            opacity=alt.condition(nearest, alt.value(1), alt.value(0)),
        )
    )

    tooltips: list[alt.Tooltip] = [alt.Tooltip("Giờ:N", title="Giờ")]
    for zid in ZONE_IDS:
        tooltips.append(alt.Tooltip(f"q_{zid}:Q", title=ZONE_NAMES[zid], format=".0f"))
    tooltips.append(alt.Tooltip("Nhân sự:N", title="Nhân sự"))

    # Vạch bắt sự kiện trong suốt, phủ kín theo trục thời gian (các mốc cách ~1 px).
    hit = (
        alt.Chart(wide)
        .mark_rule(opacity=0, strokeWidth=4)
        .encode(x=alt.X("tick_min:Q", axis=None), tooltip=tooltips)
        .add_params(nearest)
    )

    layers.extend([hover_rule, points, hit])
    chart = alt.layer(*layers).properties(height=345)
    return _configure(chart)


def model_mae_chart(metrics: dict[str, Any]) -> alt.TopLevelMixin:
    """So sánh MAE của B0/B1/B2 theo các chân trời 10–60 phút."""
    rows = []
    for model in ("B0", "B1", "B2"):
        for horizon, mm in metrics.get("models", {}).get(model, {}).items():
            rows.append(
                {
                    "Mô hình": model,
                    "H": int(horizon),
                    "MAE": _num(mm.get("mae")),
                    "F1": _num(mm.get("f1")),
                    "PR-AUC": _num(mm.get("pr_auc")),
                    "n": int(_num(mm.get("n"))),
                }
            )
    df = pd.DataFrame(rows)
    order = [10, 15, 20, 30, 60]
    chart = (
        alt.Chart(df)
        .mark_line(
            strokeWidth=2.8,
            point=alt.OverlayMarkDef(filled=True, size=70, strokeWidth=2),
            interpolate="monotone",
        )
        .encode(
            x=alt.X(
                "H:O",
                title="Chân trời dự báo (phút)",
                sort=order,
                axis=_axis("Chân trời dự báo (phút)", labelAngle=0, grid=False),
            ),
            y=alt.Y(
                "MAE:Q",
                title="MAE (đơn)",
                axis=_axis("MAE (đơn)", tickCount=5, grid=True, gridDash=[3, 4], format=".4~f"),
            ),
            color=alt.Color(
                "Mô hình:N",
                scale=alt.Scale(domain=["B0", "B1", "B2"], range=["#9AA8C2", "#22C3E6", "#1D5BFF"]),
                legend=_legend(),
            ),
            tooltip=[
                alt.Tooltip("Mô hình:N", title="Mô hình"),
                alt.Tooltip("H:O", title="Chân trời (phút)"),
                alt.Tooltip("MAE:Q", title="MAE (đơn)", format=".2f"),
                alt.Tooltip("F1:Q", title="F1", format=".2f"),
                alt.Tooltip("PR-AUC:Q", title="PR-AUC", format=".2f"),
                alt.Tooltip("n:Q", title="Số mẫu", format=",d"),
            ],
        )
        .properties(height=300)
    )
    return _configure(chart)
