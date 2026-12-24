"""Các khối HTML cho giao diện Smart WMS 5G (thuần trình bày, dữ liệu lấy từ kết quả mô phỏng)."""
from __future__ import annotations

import html
import json
import re
from typing import Any

from .sim_runner import (
    INPUT_LABELS,
    NETWORK_SHORT,
    SCENARIO_LABELS,
    ZONE_COLORS,
    ZONE_IDS,
    ZONE_NAMES,
    clock,
    input_value_text,
)

STATIC_URL = "app/static"
LOGO_DARK_URL = f"{STATIC_URL}/brand/logo-dark.svg"

SKILL_LABELS = {"handling": "Bốc xếp", "order": "Xử lý đơn"}
ALERT_LEVELS = [
    ("an_toan", "An toàn", "#16A34A"),
    ("theo_doi", "Theo dõi", "#22C3E6"),
    ("canh_bao", "Cảnh báo", "#F97316"),
    ("qua_tai", "Quá tải", "#DC2626"),
]
ALERT_COLORS = {key: color for key, _, color in ALERT_LEVELS}


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def num(value: Any, digits: int = 2) -> str:
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def pct(value: Any, digits: int = 0) -> str:
    try:
        return f"{float(value) * 100:.{digits}f}%"
    except (TypeError, ValueError):
        return "—"


def integer(value: Any) -> str:
    try:
        return f"{float(value):,.0f}"
    except (TypeError, ValueError):
        return "—"


# ---------------------------------------------------------------------------
# Icon SVG nội tuyến (không dùng emoji)
# ---------------------------------------------------------------------------
def _svg(body: str, viewbox: str = "0 0 24 24") -> str:
    return (
        f'<svg viewBox="{viewbox}" fill="none" stroke="currentColor" stroke-width="1.9" '
        f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{body}</svg>'
    )


ICONS = {
    "chart": _svg('<path d="M4 19V5"/><path d="M4 19h16"/><path d="m7 15 4-4 3 2 5-6"/>'),
    "target": _svg('<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4"/><circle cx="12" cy="12" r="1"/>'),
    "signal": _svg('<path d="M5 20v-4"/><path d="M9.5 20V12"/><path d="M14 20V8"/><path d="M18.5 20V4"/>'),
    "shuffle": _svg('<path d="M4 7h3c4 0 5 10 9 10h4"/><path d="m17 14 3 3-3 3"/><path d="M4 17h3c1.6 0 2.8-1.6 3.8-4"/><path d="M14 7h6"/><path d="m17 4 3 3-3 3"/>'),
    "clock": _svg('<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>'),
    "calendar": _svg('<rect x="4" y="5.5" width="16" height="14" rx="3"/><path d="M8 3.5v4M16 3.5v4M4 10h16"/>'),
    "wifi": _svg('<path d="M3.5 9.5a13 13 0 0 1 17 0"/><path d="M6.5 13a8.5 8.5 0 0 1 11 0"/><path d="M9.5 16.3a4 4 0 0 1 5 0"/><circle cx="12" cy="19.2" r=".9" fill="currentColor" stroke="none"/>'),
    "seed": _svg('<path d="M12 3v4M12 17v4M3 12h4M17 12h4"/><rect x="8" y="8" width="8" height="8" rx="2.5"/>'),
    "timer": _svg('<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 1.8"/><path d="M9.5 2.8h5"/>'),
    "check": _svg('<path d="m5 12.5 4.2 4.2L19 7"/>'),
    "info": _svg('<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5"/><circle cx="12" cy="7.8" r=".9" fill="currentColor" stroke="none"/>'),
    "shield": _svg('<path d="M12 3.2 19 6v5.2c0 4.4-2.9 7.6-7 9.6-4.1-2-7-5.2-7-9.6V6l7-2.8Z"/><path d="m8.8 12.2 2.2 2.2 4.2-4.4"/>'),
    "arrow": _svg('<path d="M4 12h15"/><path d="m13 6 6 6-6 6"/>'),
    "warn": _svg('<path d="M12 4 3.5 19h17L12 4Z"/><path d="M12 10v4"/><circle cx="12" cy="16.6" r=".9" fill="currentColor" stroke="none"/>'),
    "spark": _svg('<path d="M12 3.5 13.8 9l5.7 1.8-5.7 1.9L12 18.5l-1.8-5.8-5.7-1.9L10.2 9 12 3.5Z"/><path d="M19 16.5v3M17.5 18h3"/>'),
    "server": _svg('<rect x="4" y="4.5" width="16" height="6" rx="2"/><rect x="4" y="13.5" width="16" height="6" rx="2"/><path d="M8 7.5h.01M8 16.5h.01"/>'),
    "download": _svg('<path d="M12 4v11"/><path d="m7.5 11 4.5 4.5L16.5 11"/><path d="M5 19.5h14"/>'),
    "play": _svg('<path d="M8 5.5v13l10.5-6.5L8 5.5Z"/>'),
    "empty": _svg('<circle cx="12" cy="12" r="8.5"/><path d="m8.8 12.2 2.2 2.2 4.2-4.4"/>'),
    "bolt": _svg('<path d="M13 3 5.5 13.5H11L10 21l7.5-10.5H12L13 3Z"/>'),
    "sliders": _svg('<path d="M4 7h9"/><path d="M18 7h2"/><circle cx="15.5" cy="7" r="2.2"/><path d="M4 17h3"/><path d="M11.5 17H20"/><circle cx="9" cy="17" r="2.2"/>'),
}


def icon(name: str) -> str:
    return ICONS.get(name, "")


# ---------------------------------------------------------------------------
# Hero + trạng thái chạy
# ---------------------------------------------------------------------------
def hero_html() -> str:
    nodes = [
        ("S0", "Cấu hình", False),
        ("S1", "Sự kiện", False),
        ("S2", "Mạng", False),
        ("S3", "Ingest", False),
        ("S4", "Đặc trưng", False),
        ("S5", "Dự báo", True),
        ("S6", "Tối ưu", True),
        ("S7", "Duyệt", False),
        ("S8", "Phản hồi", False),
        ("S9", "Đánh giá", False),
    ]
    flow = "".join(
        f'<div class="rw-flow-node{" hot" if hot else ""}"><b>{code}</b><span>{esc(label)}</span></div>'
        for code, label, hot in nodes
    )
    return (
        '<section class="rw-hero">'
        '<div class="rw-hero-inner">'
        '<div>'
        '<div class="rw-hero-top">'
        f'<img class="rw-hero-logo" src="{LOGO_DARK_URL}" alt="REV WIC">'
        '<span class="rw-hero-divider"></span>'
        '<div class="rw-hero-kicker">Smart WMS 5G<span>Đề tài dự thi REV WIC 2026</span></div>'
        "</div>"
        "<h1>Trung tâm điều hành kho thông minh</h1>"
        '<p class="rw-hero-desc">Chạy trọn pipeline S0 → S9 ngay trên trình duyệt: SimPy mô phỏng kho, '
        "LightGBM dự báo điểm nghẽn trước 15 phút và OR-Tools CP-SAT đề xuất điều chuyển nhân lực.</p>"
        '<div class="rw-hero-tags">'
        '<span class="rw-hero-tag"><i></i>Mô phỏng thật mỗi lần chạy</span>'
        '<span class="rw-hero-tag"><i></i>SimPy · LightGBM · CP-SAT</span>'
        '<span class="rw-hero-tag"><i></i>5 profile mạng</span>'
        "</div>"
        "</div>"
        '<aside class="rw-hero-panel" aria-label="Quy trình mô phỏng">'
        '<div class="rw-hero-panel-head"><span class="rw-live"><span class="rw-live-dot"></span>Mô phỏng trực tiếp</span>'
        '<span class="rw-panel-meta">S0 → S9 · 10 phase</span></div>'
        f'<div class="rw-flow">{flow}</div>'
        '<div class="rw-hero-panel-foot"><span>Đầu ra: <b>hàng chờ · dự báo · đề xuất</b></span><span><b>~8 giây</b>/lần</span></div>'
        "</aside>"
        "</div>"
        "</section>"
    )


def run_strip_html(result: dict[str, Any]) -> str:
    def pill(svg_name: str, text: str, extra: str = "") -> str:
        cls = f"rw-runpill {extra}".strip()
        return f'<span class="{cls}">{icon(svg_name)}{text}</span>'

    overrides = result.get("overrides") or {}
    custom_pill = (
        pill("sliders", f'Số liệu tự nhập <b>{len(overrides)} tham số</b>', "custom")
        if overrides
        else ""
    )
    return (
        '<div class="rw-runstrip">'
        '<span class="rw-runpill accent"><span class="rw-live-dot"></span>Kết quả mô phỏng thật</span>'
        + pill("calendar", f'Kịch bản <b>{esc(result["scenario_label"])}</b>')
        + pill("wifi", f'Mạng <b>{esc(result["network_label"])}</b>')
        + custom_pill
        + pill("seed", f'Seed <b>{result["seed"]}</b>')
        + pill("timer", f'Thời gian chạy <b>{result["elapsed_s"]:.1f} giây</b>')
        + pill("clock", f'<b>{esc(result["ran_at"])}</b>')
        + "</div>"
    )


def pending_banner_html(current: tuple, last: tuple | None) -> str:
    if last is None or tuple(current) == tuple(last):
        return ""
    scenario, network, seed = current[0], current[1], current[2]
    cur_ov = dict(current[3]) if len(current) > 3 and current[3] else {}
    last_ov = dict(last[3]) if len(last) > 3 and last[3] else {}
    custom = ""
    if cur_ov != last_ov:
        if cur_ov:
            custom = f" · <b>số liệu tự nhập</b> ({len(cur_ov)} tham số)"
        else:
            custom = " · <b>trở về số liệu giả định gốc</b>"
    return (
        '<div class="rw-banner">' + icon("info")
        + f'<div>Thiết lập vừa thay đổi: <b>{esc(SCENARIO_LABELS.get(scenario, scenario))}</b> · mạng '
        f'<b>{esc(NETWORK_SHORT.get(network, network))}</b> · seed <b>{seed}</b>{custom}. '
        "Bấm <b>Chạy mô phỏng</b> ở thanh bên để áp dụng cấu hình mới.</div></div>"
    )


def loading_html(custom: bool = False) -> str:
    suffix = " với số liệu tự nhập" if custom else ""
    return (
        '<div class="rw-loading">'
        f'<div class="rw-loading-icon">{icon("spark")}</div>'
        f"<div><b>Đang chạy mô phỏng S0 → S9{suffix}</b>"
        "<span>SimPy dựng sự kiện kho · mô phỏng mạng từng giây · LightGBM dự báo · CP-SAT tối ưu điều phối.</span></div>"
        "</div>"
    )


# ---------------------------------------------------------------------------
# KPI
# ---------------------------------------------------------------------------
def kpis_html(result: dict[str, Any]) -> str:
    m = result["metrics"]
    ts = result["traffic_summary"]
    rec = result["recommendation"]
    early = m.get("early_warning", {})
    models = m.get("models", {})

    # 1. Sai số dự báo B2 @15′
    b2 = models.get("B2", {}).get("15", {})
    b0 = models.get("B0", {}).get("15", {})
    b1 = models.get("B1", {}).get("15", {})
    mae = float(b2.get("mae", 0.0))
    mae_b0 = float(b0.get("mae", 0.0))
    mae_b1 = float(b1.get("mae", 0.0))
    onsets = int(early.get("onsets", 0))
    if mae_b0 > 0 and mae < mae_b0:
        chip1 = f'<span class="rw-chip rw-chip-ok">Giảm {(1 - mae / mae_b0) * 100:.0f}% so với B0</span>'
    elif onsets == 0 and mae == 0:
        chip1 = '<span class="rw-chip rw-chip-neutral">Ngày không nghẽn</span>'
    else:
        chip1 = '<span class="rw-chip rw-chip-blue">B2 @15′</span>'
    sub1 = chip1 + f'<span>F1 {num(b2.get("f1"))} · PR-AUC {num(b2.get("pr_auc"))}</span>'

    # 2. Cảnh báo sớm
    if onsets > 0:
        detected = int(early.get("detected", 0))
        lead = early.get("mean_lead_min")
        val2 = pct(early.get("detection_rate", 0.0))
        unit2 = ""
        chip2 = f'<span class="rw-chip rw-chip-blue">{detected}/{onsets} đợt được phát hiện</span>'
        sub2 = chip2 + (f'<span>báo trước TB {float(lead):.1f}′</span>' if lead is not None else "")
    else:
        val2, unit2 = "0", "đợt nghẽn"
        sub2 = '<span class="rw-chip rw-chip-neutral">Ngày không nghẽn</span><span>không phát sinh cảnh báo sớm</span>'

    # 3. Ngân sách băng thông
    verdict = str(ts.get("verdict", "—"))
    verdict_ok = verdict == "ĐẠT"
    cap_avg = float(ts.get("capacity_mbps_avg", 0.0))
    required = float(ts.get("required_uplink_mbps", 0.0))
    carry = float(ts.get("video_carry_share", 0.0))
    chip3 = (
        f'<span class="rw-chip {"rw-chip-ok" if verdict_ok else "rw-chip-bad"}">{esc(verdict)}</span>'
    )
    sub3 = chip3 + f'<span>cần {required:.1f} Mbps · video nhận {carry * 100:.1f}%</span>'

    # 4. Đề xuất điều phối
    recs = rec.get("recommendations", [])
    n_rec = len(recs)
    moves = int(rec.get("total_moves") or sum(len(r.get("moves", [])) for r in recs))
    actions = m.get("actions", {})
    approval = actions.get("approval_rate")
    if n_rec > 0:
        sub4 = f'<span class="rw-chip rw-chip-amber">{moves} lượt chuyển người</span>'
        if approval is not None:
            sub4 += f'<span>trưởng ca duyệt {pct(approval)}</span>'
    else:
        sub4 = '<span class="rw-chip rw-chip-neutral">Không cần điều chuyển</span><span>các khu dưới ngưỡng rủi ro</span>'

    cards = [
        ("blue", "chart", "Sai số dự báo @15′", f"{mae:.2f}", "đơn", sub1),
        ("cyan", "target", "Tỉ lệ phát hiện nghẽn sớm", val2, unit2, sub2),
        ("navy", "signal", "Năng lực uplink trung bình", f"{cap_avg:.1f}", "Mbps", sub3),
        ("orange", "shuffle", "Đề xuất điều phối CP-SAT", str(n_rec), "đề xuất", sub4),
    ]
    items = []
    for color, ic, label, value, unit, sub in cards:
        unit_html = f'<span class="rw-kpi-unit">{esc(unit)}</span>' if unit else ""
        items.append(
            f'<div class="rw-kpi {color}">'
            f'<div class="rw-kpi-top"><span class="rw-kpi-icon">{icon(ic)}</span><span class="rw-kpi-label">{esc(label)}</span></div>'
            f'<div class="rw-kpi-value">{value}{unit_html}</div>'
            f'<div class="rw-kpi-sub">{sub}</div>'
            "</div>"
        )
    return '<div class="rw-kpi-grid">' + "".join(items) + "</div>"


# ---------------------------------------------------------------------------
# Đề xuất điều phối + phân bố cảnh báo
# ---------------------------------------------------------------------------
def recommendations_html(result: dict[str, Any]) -> str:
    rec = result["recommendation"]
    recs = rec.get("recommendations", [])
    threshold = float(rec.get("alert_threshold", 0.6))
    horizon = int(rec.get("horizon_min", 15))
    total_moves = int(rec.get("total_moves") or sum(len(r.get("moves", [])) for r in recs))
    pill = f'<span class="rw-pill orange">{len(recs)} đề xuất · {total_moves} lượt chuyển</span>'
    head = (
        '<div class="rw-card-head"><div><div class="rw-kicker">OR-Tools CP-SAT</div>'
        "<h3>Đề xuất điều phối nhân lực</h3></div>" + pill + "</div>"
    )
    if not recs:
        body = (
            '<div class="rw-empty">'
            f'<div class="rw-empty-icon">{icon("empty")}</div>'
            "<div><h4>Không có đề xuất điều phối trong ngày này</h4>"
            f"<p>Không khu nào vượt ngưỡng rủi ro {threshold * 100:.0f}% ở chân trời {horizon} phút. "
            "Hệ thống giữ nguyên nhân lực và tiếp tục theo dõi.</p></div></div>"
        )
        return f'<div class="rw-card">{head}{body}</div>'

    cards = []
    for r in recs:
        moves = r.get("moves", [])
        move_count = sum(int(mv.get("count", 0)) for mv in moves)
        blocks = []
        for mv in moves:
            src = ZONE_NAMES.get(mv.get("from"), mv.get("from", "?"))
            dst = ZONE_NAMES.get(mv.get("to"), mv.get("to", "?"))
            p_from = float(mv.get("p_from", 0.0))
            p_to = float(mv.get("p_to", 0.0))
            walk = float(mv.get("walk_min", 0.0))
            skill = SKILL_LABELS.get(str(mv.get("skill", "")), str(mv.get("skill", "—")))
            risk_cls = "rw-chip-bad" if p_to >= 0.85 else ("rw-chip-amber" if p_to >= threshold else "rw-chip-blue")
            chips = (
                f'<span class="rw-chip {risk_cls}">Rủi ro đích {p_to * 100:.0f}%</span>'
                f'<span class="rw-chip rw-chip-neutral">Rủi ro nguồn {p_from * 100:.0f}%</span>'
                f'<span class="rw-chip rw-chip-neutral">Đi bộ {walk:g}′</span>'
                f'<span class="rw-chip rw-chip-neutral">Kỹ năng {esc(skill)}</span>'
            )
            blocks.append(
                '<div class="rw-flowline">'
                f'<div class="rw-zone-box"><small>Nguồn · {p_from * 100:.0f}%</small><b>{esc(src)}</b></div>'
                f'<span class="rw-arrow">{icon("arrow")}</span>'
                f'<div class="rw-zone-box to"><small>Đích · {p_to * 100:.0f}%</small><b>{esc(dst)}</b></div>'
                "</div>"
                f'<div class="rw-rec-meta">{chips}</div>'
            )
        cards.append(
            '<div class="rw-rec">'
            '<div class="rw-rec-head">'
            f'<span class="rw-clock">{icon("clock")}{esc(r.get("clock", clock(r.get("tick_min", 0))))}</span>'
            f'<span class="rw-rec-title">Điều chuyển {move_count} người · chân trời {int(r.get("horizon_min", horizon))}′</span>'
            f'<span class="rw-chip rw-chip-amber">Lợi ích {num(r.get("benefit"), 1)} &gt; 3× chi phí {num(r.get("cost"), 1)}</span>'
            "</div>"
            + "".join(blocks)
            + f'<p class="rw-rec-explain">{esc(r.get("explain_text", ""))}</p>'
            "</div>"
        )
    foot = (
        '<div class="rw-rec-foot">' + icon("shield")
        + "<span>Chế độ chạy bóng: đề xuất được duyệt trong mô phỏng, chưa thay đổi nhân lực thực tế.</span></div>"
    )
    return f'<div class="rw-card">{head}<div class="rw-rec-list">{"".join(cards)}</div>{foot}</div>'


def alerts_html(result: dict[str, Any]) -> str:
    alerts = result["metrics"].get("alerts", {})
    counts = alerts.get("counts", {})
    by_zone = alerts.get("by_zone", {})
    thresholds = alerts.get("thresholds", {})
    share = alerts.get("share", {})
    total = int(sum(int(counts.get(k, 0)) for k, _, _ in ALERT_LEVELS)) or 1

    safe_max = float(thresholds.get("safe_max", 0.7)) * 100
    watch_max = float(thresholds.get("watch_max", 0.85)) * 100
    warn_max = float(thresholds.get("warn_max", 1.0)) * 100
    ranges = {
        "an_toan": f"&lt;{safe_max:.0f}%",
        "theo_doi": f"{safe_max:.0f}–{watch_max:.0f}%",
        "canh_bao": f"{watch_max:.0f}–{warn_max:.0f}%",
        "qua_tai": f"&gt;{warn_max:.0f}%",
    }
    legend = "".join(
        f'<span class="rw-legend-item"><span class="rw-legend-dot" style="background:{color}"></span>{esc(label)} {ranges[key]}</span>'
        for key, label, color in ALERT_LEVELS
    )
    rows = []
    for zid in ZONE_IDS:
        zc = by_zone.get(zid, {})
        ztotal = int(sum(int(v) for v in zc.values()))
        if ztotal <= 0:
            ztotal = 1
        segs = []
        for key, _, color in ALERT_LEVELS:
            c = int(zc.get(key, 0))
            if c > 0:
                segs.append(
                    f'<span class="rw-alert-seg" style="width:{c / ztotal * 100:.2f}%;background:{color}" '
                    f'title="{esc(ZONE_NAMES.get(zid, zid))} · {esc(dict((k, l) for k, l, _ in ALERT_LEVELS)[key])}: {c} phút-khu"></span>'
                )
        risk = int(zc.get("canh_bao", 0)) + int(zc.get("qua_tai", 0))
        rows.append(
            '<div class="rw-alert-row">'
            f'<span class="rw-alert-name" title="{esc(ZONE_NAMES.get(zid, zid))}">{esc(ZONE_NAMES.get(zid, zid))}</span>'
            f'<div class="rw-alert-bar">{"".join(segs)}</div>'
            f'<span class="rw-alert-pct" title="Cảnh báo + quá tải">{risk / ztotal * 100:.0f}%</span>'
            "</div>"
        )
    safe_pct = float(share.get("an_toan", 0.0)) * 100
    guard = int(alerts.get("guard_downgrades", 0))
    summary = (
        f'<div class="rw-alert-summary"><b>{int(counts.get("an_toan", 0))}/{total} phút-khu an toàn ({safe_pct:.0f}%)</b>. '
        f"Tỉ lệ bên phải là phần cảnh báo + quá tải. Hạ mức do tải ngắn: <b>{guard} phút-khu</b>.</div>"
    )
    return (
        '<div class="rw-card"><div class="rw-card-head"><div><div class="rw-kicker">ρ̂ theo B2 @15′</div>'
        "<h3>Phân bố mức cảnh báo theo khu</h3></div>"
        f'<span class="rw-pill">{total} phút-khu</span></div>'
        f'<div class="rw-legend">{legend}</div>{"".join(rows)}{summary}</div>'
    )


# ---------------------------------------------------------------------------
# Tab dự báo & mô hình
# ---------------------------------------------------------------------------
def model_cards_html(result: dict[str, Any]) -> str:
    metrics = result["metrics"]
    models = metrics.get("models", {})
    source = str(metrics.get("forecast_meta", {}).get("b2_source", "formula"))
    b2_name = "B2 · LightGBM" if source == "lightgbm" else "B2 · Công thức"
    names = {"B0": "B0 · Giữ nguyên", "B1": "B1 · Chất lỏng", "B2": b2_name}
    subs = {
        "B0": "q̂ = q(t) — giữ nguyên hàng chờ hiện tại, chặn bởi đệm vật lý.",
        "B1": "q̂ = q(t) + (λ̂ − μ)·H — ngoại suy tuyến tính theo tốc độ tích luỹ ròng.",
        "B2": (
            "B1 + phần dư do LightGBM học; xác suất nghẽn lấy từ mô hình phân loại."
            if source == "lightgbm"
            else "B1 trộn B0 theo độ tin cậy dữ liệu (chưa có mô hình LightGBM)."
        ),
    }
    b0_mae = float(models.get("B0", {}).get("15", {}).get("mae", 0.0))
    cards = []
    for key in ("B0", "B1", "B2"):
        mm = models.get(key, {}).get("15", {})
        mae = float(mm.get("mae", 0.0))
        active = key == "B2"
        chip = (
            '<span class="rw-chip rw-chip-blue">Đang vận hành</span>'
            if active
            else '<span class="rw-chip rw-chip-neutral">Mức nền</span>'
        )
        if key == "B0":
            foot = '<span>Mốc so sánh</span><span>@15′ · n = ' + str(mm.get("n", "—")) + "</span>"
        elif b0_mae > 0 and mae < b0_mae:
            foot = f'<span>Giảm {(1 - mae / b0_mae) * 100:.0f}% MAE so với B0</span><span>@15′ · n = {mm.get("n", "—")}</span>'
        else:
            foot = f'<span>Chênh lệch không đáng kể so với B0</span><span>@15′ · n = {mm.get("n", "—")}</span>'
        cards.append(
            f'<div class="rw-model{" active" if active else ""}">'
            f'<div class="rw-model-head"><span class="rw-model-title">{esc(names[key])}</span>{chip}</div>'
            f'<div class="rw-model-sub">{esc(subs[key])}</div>'
            '<div class="rw-model-metrics">'
            f'<div class="rw-mm"><span>MAE</span><b>{mae:.2f}</b></div>'
            f'<div class="rw-mm"><span>F1</span><b>{num(mm.get("f1"))}</b></div>'
            f'<div class="rw-mm"><span>PR-AUC</span><b>{num(mm.get("pr_auc"))}</b></div>'
            "</div>"
            f'<div class="rw-model-foot">{foot}</div>'
            "</div>"
        )
    return '<div class="rw-model-grid">' + "".join(cards) + "</div>"


def early_warning_card_html(result: dict[str, Any]) -> str:
    metrics = result["metrics"]
    early = metrics.get("early_warning", {})
    onsets = int(early.get("onsets", 0))
    detected = int(early.get("detected", 0))

    def lead(key: str) -> str:
        val = early.get(key)
        return "—" if val is None else f"{float(val):.1f}′"

    model = str(early.get("model", "B2"))
    horizon = int(early.get("horizon_min", 15))
    rate = float(early.get("detection_rate", 0.0))
    foot = (
        f"Mô hình {esc(model)} @ {horizon}′ · phát hiện {detected}/{onsets} đợt ({rate * 100:.0f}%). "
        "Một đợt được tính là phát hiện nếu có cảnh báo trước khi nghẽn thật xảy ra."
        if onsets > 0
        else "Không có đợt nghẽn thật nào trong ngày mô phỏng này, nên không có chỉ số cảnh báo sớm."
    )
    return (
        '<div class="rw-card"><div class="rw-card-head"><div><div class="rw-kicker">Cảnh báo sớm</div>'
        "<h3>Phát hiện điểm nghẽn trước 15′</h3></div>"
        f'<span class="rw-pill {"green" if onsets > 0 else ""}">{detected}/{onsets} đợt</span></div>'
        '<div class="rw-stat-grid">'
        f'<div class="rw-stat"><span>Đợt nghẽn thật</span><b>{onsets}</b><small>onset trong ngày mô phỏng</small></div>'
        f'<div class="rw-stat"><span>Phát hiện được</span><b>{detected}/{onsets}</b><small>tỉ lệ {rate * 100:.0f}%</small></div>'
        f'<div class="rw-stat"><span>Báo trước trung bình</span><b>{lead("mean_lead_min")}</b><small>phút trước khi nghẽn</small></div>'
        f'<div class="rw-stat"><span>Trung vị / sớm nhất</span><b>{lead("median_lead_min")} / {lead("min_lead_min")}</b><small>trung vị / min</small></div>'
        "</div>"
        f'<div class="rw-alert-summary">{foot}</div></div>'
    )


def data_quality_card_html(result: dict[str, Any]) -> str:
    metrics = result["metrics"]
    dq = metrics.get("data_quality", {})
    alerts = metrics.get("alerts", {})
    age_p95 = float(dq.get("data_age_p95_s", 0.0))
    age_max = float(dq.get("data_age_max_s", 0.0))
    stale = float(dq.get("stale_share", 0.0))
    drop = float(dq.get("drop_rate", 0.0))
    events = int(dq.get("events_total", 0))
    stale_ok = age_p95 <= 1.0 and age_max <= 2.0
    foot = (
        f"Telemetry {esc(integer(events))} sự kiện · tuổi dữ liệu p95 {age_p95:.1f} s · tối đa {age_max:.0f} s · "
        f"{pct(stale, 1)} ô dữ liệu cũ. "
        + ("Đạt mục tiêu độ tươi ≤ 1 s." if stale_ok else "Vượt mục tiêu độ tươi do profile mạng làm dữ liệu đến trễ.")
    )
    return (
        '<div class="rw-card"><div class="rw-card-head"><div><div class="rw-kicker">Chất lượng dữ liệu</div>'
        "<h3>Độ tươi telemetry &amp; mất gói</h3></div>"
        f'<span class="rw-pill {"green" if stale_ok else "orange"}">{pct(stale, 1)} ô cũ</span></div>'
        '<div class="rw-stat-grid">'
        f'<div class="rw-stat"><span>Tuổi dữ liệu p95</span><b>{age_p95:.1f} s</b><small>mục tiêu ≤ 1 s</small></div>'
        f'<div class="rw-stat"><span>Tuổi dữ liệu tối đa</span><b>{age_max:.0f} s</b><small>đỉnh trễ trong ngày</small></div>'
        f'<div class="rw-stat"><span>Tỉ lệ ô dữ liệu cũ</span><b>{pct(stale, 1)}</b><small>stale share</small></div>'
        f'<div class="rw-stat"><span>Tỉ lệ mất gói</span><b>{pct(drop, 2)}</b><small>{events and "events_total = " + integer(events) or "—"}</small></div>'
        "</div>"
        f'<div class="rw-alert-summary">{foot}</div></div>'
    )


def chart_header_html(kicker: str, title: str, pill: str = "", pill_class: str = "") -> str:
    pill_html = f'<span class="rw-pill {pill_class}">{esc(pill)}</span>' if pill else ""
    return (
        '<div class="rw-chart-head"><div>'
        f'<div class="rw-kicker">{esc(kicker)}</div><h3>{esc(title)}</h3></div>'
        f"{pill_html}</div>"
    )


# ---------------------------------------------------------------------------
# Tab mạng 5G & băng thông
# ---------------------------------------------------------------------------
def _radio_row(radio: dict[str, Any]) -> str:
    items = [
        ("Network slicing", bool(radio.get("slicing"))),
        ("URLLC native", bool(radio.get("urllc"))),
        ("Mobility", bool(radio.get("mobility"))),
    ]
    chips = "".join(
        f'<span class="rw-radio-chip {"on" if ok else "off"}"><i></i>{esc(label)}: {"Có" if ok else "Không"}</span>'
        for label, ok in items
    )
    return f'<div class="rw-radio-row">{chips}</div>'


def network_verdict_html(result: dict[str, Any]) -> str:
    ts = result["traffic_summary"]
    verdict = str(ts.get("verdict", "—"))
    ok = verdict == "ĐẠT"
    required = float(ts.get("required_uplink_mbps", 0.0))
    cap_avg = float(ts.get("capacity_mbps_avg", 0.0))
    cap_min = float(ts.get("capacity_mbps_min", 0.0))
    desc = str(result.get("network_note") or "")
    title = "Đạt ngân sách băng thông" if ok else "Không đạt ngân sách băng thông"
    return (
        f'<div class="rw-verdict {"ok" if ok else "bad"}">'
        '<div class="rw-verdict-top"><span class="rw-verdict-kicker">Đánh giá profile mạng</span>'
        f'<span class="rw-verdict-status {"ok" if ok else "bad"}"><i></i>{esc(verdict)}</span></div>'
        f"<h3>{esc(title)}</h3>"
        f'<p><b style="color:#fff">{esc(result["network_label"])}</b> — {esc(desc)}</p>'
        + _radio_row(ts.get("radio", {}))
        + '<div class="rw-verdict-stats">'
        f'<div class="rw-vstat"><span>Yêu cầu UL</span><b>{required:.1f} Mbps</b></div>'
        f'<div class="rw-vstat"><span>Năng lực TB</span><b>{cap_avg:.1f} Mbps</b></div>'
        f'<div class="rw-vstat"><span>Năng lực thấp nhất</span><b>{cap_min:.1f} Mbps</b></div>'
        "</div></div>"
    )


def network_budget_html(result: dict[str, Any]) -> str:
    ts = result["traffic_summary"]
    budget = result["traffic_budget"]
    verdict = str(ts.get("verdict", "—"))
    ok = verdict == "ĐẠT"
    offered = float(ts.get("offered_mbps", 0.0))
    required = float(ts.get("required_uplink_mbps", 0.0))
    cap_avg = float(ts.get("capacity_mbps_avg", 0.0))
    cap_min = float(ts.get("capacity_mbps_min", 0.0))
    high_req = float(ts.get("high_res_required_mbps", 0.0))
    assumptions = budget.get("assumptions", {})
    headroom = float(assumptions.get("design_headroom_factor", 1.25))
    cam_total = int(assumptions.get("cameras_total", 25))
    cam_rate = float(assumptions.get("camera_mbps", 4.0))
    high_rate = float(assumptions.get("high_res_camera_mbps", 8.0))
    scale = max(offered, required, cap_avg, cap_min, high_req, 1.0)

    def row(label: str, sub: str, value: float, cls: str, over: bool = False) -> str:
        width = max(0.0, min(100.0, value / scale * 100.0))
        zero = " zero" if value <= 0 else ""
        val_cls = " over" if over else ""
        return (
            '<div class="rw-bar-row">'
            f'<div class="rw-bar-label">{esc(label)}<small>{esc(sub)}</small></div>'
            f'<div class="rw-bar-track"><div class="rw-bar-fill {cls}{zero}" style="width:{width:.1f}%"></div></div>'
            f'<div class="rw-bar-val{val_cls}">{value:.1f} Mbps</div>'
            "</div>"
        )

    rows = (
        row(
            "Nhu cầu đề bài",
            f"{cam_total} camera × {cam_rate:g} Mbps + AGV + AI + thiết bị khác",
            offered,
            "c-demand",
        )
        + row(
            "Yêu cầu thiết kế UL",
            f"Đã cộng dự phòng {str(headroom).replace('.', ',')}×",
            required,
            "c-required",
        )
        + row("Năng lực UL trung bình", f"Profile {result['network_short']}", cap_avg, "c-capacity", over=cap_avg < required)
        + row("Năng lực UL thấp nhất", "Thời điểm kênh xấu nhất", cap_min, "c-min", over=cap_min < required)
        + row(
            f"Kịch bản camera {high_rate:g} Mbps",
            f"Yêu cầu {high_req:.1f} Mbps — {'đạt' if ts.get('meets_high_res') else 'không đạt'}",
            high_req,
            "c-high",
            over=cap_avg < high_req,
        )
    )

    reasons = ts.get("reasons") or []
    if ok:
        reason_html = (
            '<div class="rw-reasons"><div class="rw-reason ok">' + icon("check")
            + f"<span>Đủ năng lực cho nhu cầu {offered:.1f} Mbps (yêu cầu {required:.1f} Mbps sau dự phòng), "
            "video và realtime đều được truyền đủ, độ trễ p95 trong mục tiêu 1 s.</span></div></div>"
        )
    else:
        items = "".join(
            f'<div class="rw-reason">{icon("warn")}<span>{esc(reason)}</span></div>' for reason in reasons
        )
        reason_html = f'<div class="rw-reasons">{items}</div>'

    return (
        '<div class="rw-card"><div class="rw-card-head"><div><div class="rw-kicker">Ngân sách băng thông</div>'
        "<h3>Nhu cầu và năng lực uplink</h3></div>"
        '<span class="rw-pill">Đơn vị: Mbps</span></div>'
        f'<div class="rw-bars">{rows}</div>{reason_html}'
        '<div class="rw-alert-summary">Nhu cầu được mô phỏng theo từng giây trong 43.200 giây (08:00–20:00); '
        "các mức băng thông là giả định thiết kế có ghi nguồn trong cấu hình mô phỏng.</div>"
        "</div>"
    )


def network_breakdown_html(result: dict[str, Any]) -> str:
    budget = result["traffic_budget"]
    classes = budget.get("classes_mbps", {})
    demand = budget.get("demand_mbps", {})
    assumptions = budget.get("assumptions", {})
    labels = {
        "camera_video": "Camera video (eMBB)",
        "agv_video": "AGV video",
        "ai_metadata": "AI metadata",
        "agv_control": "Điều khiển AGV",
        "zone_telemetry": "Telemetry khu",
        "other_endpoints": "Thiết bị khác",
    }
    items = []
    for key, label in labels.items():
        if key in classes:
            value = float(classes[key])
            items.append(f'<div class="rw-bd-item"><span>{esc(label)}</span><b>{value:.1f} Mbps</b></div>')
    total = float(demand.get("total", sum(float(v) for v in classes.values())))
    items.append(f'<div class="rw-bd-item total"><span>Tổng nhu cầu</span><b>{total:.1f} Mbps</b></div>')
    headroom = float(assumptions.get("design_headroom_factor", 1.25))
    required = float(budget.get("required_uplink_mbps", total * headroom))
    head = (
        '<div class="rw-card-head"><div><div class="rw-kicker">Cấu phần nhu cầu</div>'
        "<h3>Phân rã băng thông uplink</h3></div>"
        f'<span class="rw-pill">×{str(headroom).replace(".", ",")} dự phòng</span></div>'
    )
    foot = (
        f'<div class="rw-alert-summary">Tổng nhu cầu <b>{total:.1f} Mbps</b> × hệ số dự phòng '
        f'<b>{str(headroom).replace(".", ",")}</b> → yêu cầu thiết kế <b>{required:.1f} Mbps</b>. '
        f"Giả định: {int(assumptions.get('cameras_total', 0))} camera 4MP H.265, "
        f"{int(assumptions.get('agv_count', 0))} AGV, {int(assumptions.get('other_endpoints', 0))} thiết bị khác.</div>"
    )
    return f'<div class="rw-card">{head}<div class="rw-breakdown">{"".join(items)}</div>{foot}</div>'


def network_delivery_html(result: dict[str, Any]) -> str:
    ts = result["traffic_summary"]
    delay = float(ts.get("video_delay_p95_s", 0.0))
    delay_txt = f"{delay * 1000:.0f} ms" if delay < 1 else f"{delay:.2f} s"
    meta = {
        "camera": (float(ts.get("camera_carry_share", 0.0)), 0.99),
        "video": (float(ts.get("video_carry_share", 0.0)), 0.99),
        "realtime": (float(ts.get("realtime_carry_share", 0.0)), 0.9999),
        "ontime": (float(ts.get("on_time_share", 0.0)), 0.99),
    }
    pills = []
    for _, (val, target) in meta.items():
        ok = val >= target - 1e-9
        pills.append(f'<span class="rw-chip {"rw-chip-ok" if ok else "rw-chip-bad"}">{pct(val, 2)}</span>')
    delay_ok = delay <= 1.0
    head = (
        '<div class="rw-card-head"><div><div class="rw-kicker">Chất lượng truyền tải</div>'
        "<h3>Tỉ lệ nhận đủ &amp; độ trễ video</h3></div>"
        f'<span class="rw-pill {"green" if ts.get("verdict") == "ĐẠT" else "orange"}">{esc(ts.get("verdict", "—"))}</span></div>'
    )
    body = (
        '<div class="rw-stat-grid">'
        f'<div class="rw-stat"><span>Camera video nhận đủ</span><b>{pct(meta["camera"][0], 1)}</b><small>mục tiêu ≥ 99%</small></div>'
        f'<div class="rw-stat"><span>Video tổng nhận đủ</span><b>{pct(meta["video"][0], 1)}</b><small>mục tiêu ≥ 99%</small></div>'
        f'<div class="rw-stat"><span>Realtime nhận đủ</span><b>{pct(meta["realtime"][0], 2)}</b><small>AGV control + telemetry</small></div>'
        f'<div class="rw-stat"><span>Độ trễ video p95</span><b>{delay_txt}</b><small>mục tiêu ≤ 1 s</small></div>'
        "</div>"
        f'<div class="rw-alert-summary">On-time 1 s: <b>{pct(meta["ontime"][0], 2)}</b> '
        f'({"đạt" if meta["ontime"][0] >= 0.99 else "không đạt"} mục tiêu 99%) · '
        f'video GPS/GLS delay p95 {"đạt" if delay_ok else "vượt"} mục tiêu 1 s. '
        f"Backlog video tối đa: {num(ts.get('video_backlog_max_mb'), 2)} MB.</div>"
    )
    return f'<div class="rw-card">{head}{body}</div>'


# ---------------------------------------------------------------------------
# Tab nhật ký & nguồn
# ---------------------------------------------------------------------------
_STEP_RE = re.compile(r"^(S\d+)\s+OK\s+·\s+(.*)$")
_STEP_PREFIX_RE = re.compile(r"^(S\d+)\s+(.*)$")


def pipeline_card_html(result: dict[str, Any]) -> str:
    manifest = result.get("manifest", {})
    notes = manifest.get("meta", {}).get("notes", [])
    steps = []
    last_code = "S0"
    for i, note in enumerate(notes):
        text = str(note)
        m = _STEP_RE.match(text)
        if m:
            code, body, status = m.group(1), m.group(2), "OK"
        else:
            # Ghi chú bổ sung (ví dụ "S2 băng thông · ..."): vẫn thuộc phase đã nêu.
            p = _STEP_PREFIX_RE.match(text)
            if p:
                code, body = p.group(1), p.group(2)
            else:
                code = last_code or f"S{i}"
                body = text
            status = "OK"
        last_code = code
        hot = code in {"S5", "S6"}
        steps.append(
            f'<div class="rw-step{" hot" if hot else ""}">'
            f'<span class="rw-step-code">{esc(code)}</span>'
            f'<div class="rw-step-text">{esc(body)}</div>'
            f'<span class="rw-step-badge">{esc(status)}</span></div>'
        )
    return (
        '<div class="rw-card"><div class="rw-card-head"><div><div class="rw-kicker">Nhật ký thực thi</div>'
        "<h3>Pipeline S0 → S9 trong lần chạy này</h3></div>"
        f'<span class="rw-pill">{len(notes)} phase</span></div>'
        f'<div class="rw-timeline">{"".join(steps)}</div></div>'
    )


def artifacts_card_html(result: dict[str, Any]) -> str:
    manifest = result.get("manifest", {})
    files = manifest.get("files", {})
    chips = "".join(f'<span class="rw-artifact"><i></i>{esc(name)}</span>' for name in files.values())
    meta = manifest.get("meta", {})
    return (
        '<div class="rw-card"><div class="rw-card-head"><div><div class="rw-kicker">Artifact</div>'
        "<h3>Các tệp do pipeline sinh ra</h3></div>"
        f'<span class="rw-pill">{len(files)} tệp</span></div>'
        f'<div class="rw-artifacts">{chips}</div>'
        '<div class="rw-alert-summary">Mỗi lần chạy ghi artifact vào thư mục tạm, đọc xong sẽ xoá; '
        "không ghi vào <code>sim/outputs</code>. Backend artifact: "
        f"<b>{esc(meta.get('artifact_backend', 'parquet'))}</b>.</div></div>"
    )


def run_info_card_html(result: dict[str, Any]) -> str:
    metrics = result["metrics"]
    fmeta = metrics.get("forecast_meta", {})
    model = fmeta.get("model", {}) if isinstance(fmeta.get("model"), dict) else {}
    source = str(fmeta.get("b2_source", "formula"))
    overrides = result.get("overrides") or {}
    input_mode = f"Tự nhập · {len(overrides)} tham số" if overrides else "Giả định gốc (sim/configs)"
    rows = [
        ("Kịch bản", result["scenario_label"]),
        ("Mạng", result["network_label"]),
        ("Seed", str(result["seed"])),
        ("Dữ liệu đầu vào", input_mode),
        ("Thời gian chạy", f'{result["elapsed_s"]:.1f} giây'),
        ("Thời điểm", result["ran_at"]),
        ("B2 source", "LightGBM (đã nạp mô hình)" if source == "lightgbm" else "Công thức (fallback)"),
    ]
    if model:
        rows.append(("Mô hình B2", f'v{model.get("version", "?")} · train seed {model.get("train_seeds", "?")} · test seed {model.get("test_seeds", "?")}'))
        if model.get("trained_at"):
            rows.append(("Huấn luyện lúc", str(model["trained_at"])))
    body = "".join(
        f'<div class="rw-kv"><span>{esc(k)}</span><b>{esc(v)}</b></div>' for k, v in rows
    )
    custom_html = ""
    if overrides:
        chips = "".join(
            f'<span class="rw-custom-chip">{esc(INPUT_LABELS.get(k, k))} <b>{esc(input_value_text(k, v))}</b></span>'
            for k, v in overrides.items()
        )
        custom_html = (
            '<div class="rw-custom"><div class="rw-custom-head">Số liệu tự nhập cho lần chạy này</div>'
            f'<div class="rw-custom-chips">{chips}</div>'
            '<div class="rw-custom-note">Ghi đè vào bản sao cấu hình trong thư mục tạm, gắn nhãn giả định; '
            "không sửa <code>sim/configs/</code>.</div></div>"
        )
    return (
        '<div class="rw-card"><div class="rw-card-head"><div><div class="rw-kicker">Lần chạy</div>'
        "<h3>Thông tin mô phỏng</h3></div>"
        f'<span class="rw-pill">{esc(result["scenario"])} · seed {result["seed"]}</span></div>'
        f'<div class="rw-kv-list">{body}</div>{custom_html}</div>'
    )


def disclaimer_html(custom: bool = False) -> str:
    extra = (
        " Lần chạy này dùng <b>số liệu tự nhập trên giao diện</b>: các giá trị được ghi đè vào "
        "bản sao cấu hình trong thư mục tạm, gắn nhãn giả định và không lưu vào <code>sim/configs/</code>."
        if custom
        else ""
    )
    return (
        '<div class="rw-disclaimer">' + icon("info")
        + "<div><b>Toàn bộ số liệu là kết quả mô phỏng</b>"
        "<p>Các tham số nằm trong <code>sim/configs/*.yaml</code> và đều được ghi nguồn, độ tin cậy; "
        "không phải số đo thực địa tại kho. AI trong phạm vi mô phỏng gồm B2 LightGBM, OR-Tools CP-SAT và "
        "các chỉ số cảnh báo; không có thị giác máy tính, không gọi LLM/API bên ngoài. Quyết định điều phối chạy ở chế độ chạy bóng."
        f"{extra}</p></div></div>"
    )


def summary_md_text(result: dict[str, Any]) -> str:
    text = result.get("summary_md", "")
    overrides = result.get("overrides") or {}
    if overrides:
        lines = [
            "",
            "## Số liệu đầu vào tự nhập",
            "",
            "Người dùng nhập trên giao diện (giả định mô phỏng, không phải số đo thực địa):",
            "",
        ]
        for key, value in overrides.items():
            lines.append(f"- {INPUT_LABELS.get(key, key)}: **{input_value_text(key, value)}**")
        lines += [
            "",
            "Các giá trị trên chỉ ghi đè bản sao cấu hình trong thư mục tạm; `sim/configs/` giữ nguyên.",
        ]
        text = text.rstrip("\n") + "\n" + "\n".join(lines) + "\n"
    return text


def recommendation_json_text(result: dict[str, Any]) -> str:
    return json.dumps(result["recommendation"], ensure_ascii=False, indent=2)
