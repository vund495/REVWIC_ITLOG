"""Các khối HTML cho giao diện Smart WMS 5G (thuần trình bày, dữ liệu lấy từ kết quả mô phỏng)."""
from __future__ import annotations

import html
import json
import re
from typing import Any

from .benchmark_data import load_benchmark_data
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
# Tổng quan: trước/sau điều phối thay đổi ở đâu + bằng chứng 30 seed
# ---------------------------------------------------------------------------
def _short_sec(value: Any) -> str:
    try:
        val = float(value)
    except (TypeError, ValueError):
        return "—"
    if val < 0.5:
        return f"{val * 1000:.0f} ms"
    return f"{val:.3f} s".replace(".", ",")


def _fnum(value: Any, digits: int = 2) -> str:
    try:
        return f"{float(value):.{digits}f}".replace(".", ",")
    except (TypeError, ValueError):
        return "—"


def _fp(value: Any) -> str:
    try:
        p = float(value)
    except (TypeError, ValueError):
        return "—"
    if p < 0.001:
        return "<0,001"
    return f"{p:.3f}".replace(".", ",")


_RATE_METRICS = {
    "detection_rate",
    "approval_rate",
    "video_carry_share",
    "on_time_share",
    "stale_share",
    "obs_queue_mismatch_share",
    "verdict_pass_rate",
}


def _metric_text(metric: str, value: Any) -> str:
    if value is None:
        return "—"
    try:
        val = float(value)
    except (TypeError, ValueError):
        return "—"
    if metric == "drop_rate":
        if abs(val) < 0.0001:
            return f"{val * 100:.3f}%".replace(".", ",")
        return f"{val * 100:.2f}%".replace(".", ",")
    if metric in _RATE_METRICS:
        digits = 2 if metric == "stale_share" else 1
        return f"{val * 100:.{digits}f}%".replace(".", ",")
    if metric == "delay_p95_s":
        return _short_sec(val)
    if metric == "capacity_mbps":
        return f"{val:.1f} Mbps".replace(".", ",")
    if metric in {"data_age_p95_s", "data_age_max_s", "data_age_p50_s"}:
        return f"{val:.1f} s".replace(".", ",")
    if metric in {
        "mae_B2",
        "rmse_B2",
        "f1_B2",
        "precision_B2",
        "recall_B2",
        "pr_auc_B2",
        "obs_queue_mae",
        "obs_queue_mismatch_share",
    }:
        return _fnum(val, 3)
    if metric in {"lead_mean_min", "lead_median_min", "approval_latency_mean_min"}:
        return _fnum(val, 2)
    return f"{val:g}".replace(".", ",")


def _diff_text(metric: str, diff: Any) -> str:
    if diff is None:
        return "—"
    try:
        val = float(diff)
    except (TypeError, ValueError):
        return "—"
    if metric in _RATE_METRICS or metric == "drop_rate":
        digits = 3 if metric == "drop_rate" else 1
        return f"{val * 100:+.{digits}f} pp".replace(".", ",")
    if metric == "delay_p95_s":
        return _fnum(val, 3)
    if metric in {"mae_B2", "rmse_B2", "f1_B2", "precision_B2", "recall_B2", "pr_auc_B2"}:
        return f"{val:+.3f}".replace(".", ",")
    if metric in {"lead_mean_min", "lead_median_min"}:
        return f"{val:+.2f}".replace(".", ",")
    return f"{val:+g}".replace(".", ",")


def _bench_mean(data: dict[str, Any], metric: str, net: str, stat: str = "mean") -> Any:
    try:
        return data["summary"][metric][net][stat]
    except (KeyError, TypeError):
        return None


def dispatch_scope_html(result: dict[str, Any]) -> str:
    """Trước/sau điều phối: chỉ rõ tầng nào thay đổi, tầng nào giữ nguyên."""
    rec = result.get("recommendation", {})
    recs = rec.get("recommendations", [])
    actions = result.get("metrics", {}).get("actions", {}) or {}
    decisions = actions.get("decisions", {}) or {}
    proposals = int(actions.get("proposals", len(recs)) or len(recs))
    approved = int(decisions.get("approve", 0) or 0)
    approval_rate = actions.get("approval_rate")
    avg_latency = actions.get("avg_latency_min")
    move_count = sum(len(r.get("moves", [])) for r in recs)
    people_count = sum(
        int(mv.get("count", 0)) for r in recs for mv in r.get("moves", [])
    )

    truth = result.get("truth")
    staff_txt = "—"
    variation = 0
    congested = 0
    max_q = 0.0
    if truth is not None and hasattr(truth, "columns") and not truth.empty:
        if {"tick_min", "zone", "staff"} <= set(truth.columns):
            first = truth.sort_values("tick_min").groupby("zone")["staff"].first()
            staff_txt = " · ".join(
                f"{ZONE_NAMES.get(z, z)} {int(round(float(first.get(z, 0))))}"
                for z in ZONE_IDS
            )
            variation = sum(
                1 for z in ZONE_IDS if truth[truth["zone"] == z]["staff"].nunique() > 1
            )
        if "congested" in truth.columns:
            congested = int(truth["congested"].astype(bool).sum())
        if "queue_len" in truth.columns:
            try:
                max_q = float(truth["queue_len"].max())
            except (TypeError, ValueError):
                max_q = 0.0

    alerts = result.get("metrics", {}).get("alerts", {}) or {}
    counts = alerts.get("counts", {}) or {}
    risk_min = int(counts.get("canh_bao", 0)) + int(counts.get("qua_tai", 0))
    total_alert = int(sum(int(v) for v in counts.values()))

    ts = result.get("traffic_summary", {}) or {}
    net_txt = (
        f'{result.get("network_short", "")} · {ts.get("verdict", "—")} · '
        f'video {pct(ts.get("video_carry_share"), 1)} · trễ p95 {_short_sec(ts.get("video_delay_p95_s"))}'
    )

    if recs:
        rec_after = f"{len(recs)} đề xuất · {move_count} lượt chuyển · {people_count} người"
        rec_status = ("Có thay đổi", "rw-chip-amber")
    else:
        rec_after = "0 đề xuất"
        rec_status = ("Không đổi", "rw-chip-neutral")

    if proposals or decisions:
        dec_after = (
            f"{proposals} đề xuất · {approved} duyệt · tỷ lệ {pct(approval_rate, 0)} · "
            f"trễ TB {_fnum(avg_latency, 1)}′ (chỉ ghi log, chưa áp dụng)"
        )
        dec_status = ("Có thay đổi", "rw-chip-amber")
    else:
        dec_after = "0 quyết định"
        dec_status = ("Không đổi", "rw-chip-neutral")

    staff_after = (
        f"{staff_txt} · 0 người được ghi ngược vào S1"
        if variation == 0
        else f"{staff_txt} · {variation} khu có thay đổi nhân sự"
    )
    rows = [
        (
            "Nhân sự thực tế (S1 · ground truth)",
            staff_txt,
            staff_after,
            "Không đổi" if variation == 0 else "Có thay đổi",
            "rw-chip-neutral" if variation == 0 else "rw-chip-amber",
        ),
        (
            "Hàng chờ & năng suất phục vụ (ground truth)",
            f"{congested:,} phút-khu nghẽn · hàng chờ đỉnh {max_q:.0f} đơn",
            "Giữ nguyên — chưa chạy lại S1 sau điều phối",
            "Không đổi",
            "rw-chip-neutral",
        ),
        (
            "Đề xuất điều phối (S6 · CP-SAT)",
            "0 đề xuất",
            rec_after,
            rec_status[0],
            rec_status[1],
        ),
        (
            "Duyệt & nhật ký hành động (S7)",
            "0 quyết định",
            dec_after,
            dec_status[0],
            dec_status[1],
        ),
        (
            "Cảnh báo & dự báo (S4–S5)",
            f"{risk_min}/{total_alert} phút-khu cảnh báo + quá tải",
            "Tính trên cùng dữ liệu quan sát — không đổi",
            "Không đổi",
            "rw-chip-neutral",
        ),
        (
            "SLA mạng & dữ liệu (S2)",
            net_txt,
            "Cùng profile mạng — không đổi",
            "Không đổi",
            "rw-chip-neutral",
        ),
    ]
    body = "".join(
        "<tr>"
        f"<td><b>{layer}</b></td>"
        f'<td class="rw-before">{esc(before)}</td>'
        f'<td class="rw-after">{esc(after)}</td>'
        f'<td style="white-space:nowrap"><span class="rw-chip {tone}">{esc(status)}</span></td>'
        "</tr>"
        for layer, before, after, status, tone in rows
    )
    return (
        '<div class="rw-card"><div class="rw-card-head"><div>'
        '<div class="rw-kicker">Phạm vi tác động · chế độ chạy bóng</div>'
        "<h3>Trước / sau điều phối: thay đổi ở những phần nào?</h3></div>"
        f'<span class="rw-pill {"orange" if recs else ""}">'
        f'{"S7 duyệt trong log · S8 chưa áp dụng" if recs else "Không có đề xuất"}</span></div>'
        '<div class="rw-table-wrap"><table class="rw-table rw-scope-table">'
        "<thead><tr><th>Phần / tầng</th><th>Trước điều phối</th>"
        "<th>Sau điều phối (lần chạy này)</th><th>Trạng thái</th></tr></thead>"
        f"<tbody>{body}</tbody></table></div>"
        '<div class="rw-alert-summary"><b>Đọc bảng:</b> trong lần chạy này S7 chỉ duyệt trong '
        "action log, S8 <b>chưa ghi ngược</b> nhân sự vào S1; vì vậy thay đổi duy nhất nằm ở "
        "tầng <b>đề xuất/duyệt</b>. Nhân sự, hàng chờ, cảnh báo và SLA giữ nguyên — chưa thể "
        "tuyên bố “điều phối giảm thời gian chờ” nếu chưa bật vòng kín E2.</div></div>"
    )


def seed_evidence_html() -> str:
    """Thống kê seed đặc trưng (seed 7) vs 30 seed bao quát + tiêu chí lựa chọn."""
    data = load_benchmark_data()
    if not data:
        return (
            '<div class="rw-card"><div class="rw-card-head"><div>'
            '<div class="rw-kicker">Bằng chứng đa seed</div>'
            "<h3>Thống kê seed đặc trưng vs bao quát</h3></div></div>"
            '<div class="rw-alert-summary">Chưa có tệp <code>web/data/benchmark_11.11_5g_vs_wifi.json</code>. '
            "Hãy chạy <code>python -m wms_sim.export_web</code> sau benchmark 30 seed.</div></div>"
        )
    meta = data.get("meta", {})
    s7 = data.get("seed7", {})
    episode = data.get("episode_level", {})
    onset_mc = data.get("onset_mcnemar", {})
    f5 = s7.get("fiveg", {})
    fw = s7.get("wifi", {})
    n_seeds = int(meta.get("n_seeds", 30))
    e5 = episode.get("sensitivity_left")
    ew = episode.get("sensitivity_right")
    by_seed = episode.get("by_seed", {})

    seed7_html = (
        '<div class="rw-mini-card warn">'
        '<div class="rw-mini-head"><span class="rw-chip rw-chip-amber">Seed 7 · ảnh demo gốc</span>'
        '<span class="rw-chip rw-chip-neutral">1 seed</span></div>'
        "<h4>Seed 7: 16 đợt / 4 cụm — cao nhất trong 30 seed</h4>"
        '<div class="rw-stat-grid">'
        f'<div class="rw-stat"><span>Đợt nghẽn thật</span><b>{int(s7.get("onsets", 0))}</b>'
        f'<small>{int(s7.get("clusters", 0))} cụm · TB {_fnum(meta.get("onsets_mean"), 1)} · trung vị {_fnum(meta.get("onsets_median"), 0)}</small></div>'
        f'<div class="rw-stat"><span>5G phát hiện</span><b>{int(f5.get("detected", 0))}/{int(f5.get("onsets", 0))}</b>'
        f'<small>{pct(f5.get("detection_rate"), 1)} · detection cao nhất 30 seed</small></div>'
        f'<div class="rw-stat"><span>Wi‑Fi phát hiện</span><b>{int(fw.get("detected", 0))}/{int(fw.get("onsets", 0))}</b>'
        f'<small>{pct(fw.get("detection_rate"), 1)} · hơn 5G +4 đợt</small></div>'
        '<div class="rw-stat"><span>Chênh đợt</span><b>+4</b>'
        '<small>đến từ 1 cảnh báo duy nhất ở tick 635</small></div>'
        "</div>"
        f'<p class="rw-mini-note">Seed 7 có {int(s7.get("onsets", 0))} đợt — <b>cao nhất trong 30 seed</b> '
        f'(TB {_fnum(meta.get("onsets_mean"), 1)} · trung vị {_fnum(meta.get("onsets_median"), 0)}) '
        f'và chỉ {int(meta.get("seeds_ge_10", 8))}/30 seed đạt ≥10 đợt. '
        "4 đợt Wi‑Fi bắt thêm (picking@643, 650, 657, 665) cùng nằm trong một cụm, đến từ "
        "<b>một cảnh báo duy nhất</b> ở tick 635: dữ liệu Wi‑Fi cũ 8 s (&gt;2 s), hàng chờ quan sát "
        "21 thay vì thật 20 → p(B2) = 0,642 ≥ ngưỡng 0,60; 5G p = 0,577 &lt; ngưỡng. "
        "Vì vậy 15/16 vs 11/16 là <b>hiệu ứng cụm của một cảnh báo sát ngưỡng</b>, không phải "
        "AI khác biệt.</p>"
        "</div>"
    )

    seed30_html = (
        '<div class="rw-mini-card ok">'
        '<div class="rw-mini-head"><span class="rw-chip rw-chip-blue">30 seed · 1–30 · ghép cặp</span>'
        f'<span class="rw-chip rw-chip-neutral">{meta.get("n_runs", 60)} lần chạy</span></div>'
        "<h4>30 seed: hai mạng tương đương ở tầng AI / điều phối 5′</h4>"
        '<div class="rw-stat-grid">'
        f'<div class="rw-stat"><span>MAE @15′ (5G / Wi‑Fi)</span><b>{_fnum(_bench_mean(data, "mae_B2", "5G_SA"), 3)} / {_fnum(_bench_mean(data, "mae_B2", "WIFI6"), 3)}</b>'
        f'<small>Δ {_diff_text("mae_B2", data.get("paired", {}).get("mae_B2", {}).get("diff_mean"))} · p={_fp(data.get("paired", {}).get("mae_B2", {}).get("p_ttest_paired"))}</small></div>'
        f'<div class="rw-stat"><span>F1 @15′ (5G / Wi‑Fi)</span><b>{_fnum(_bench_mean(data, "f1_B2", "5G_SA"), 3)} / {_fnum(_bench_mean(data, "f1_B2", "WIFI6"), 3)}</b>'
        f'<small>Δ {_diff_text("f1_B2", data.get("paired", {}).get("f1_B2", {}).get("diff_mean"))} · p={_fp(data.get("paired", {}).get("f1_B2", {}).get("p_ttest_paired"))}</small></div>'
        f'<div class="rw-stat"><span>Phát hiện sớm (5G / Wi‑Fi)</span><b>{pct(_bench_mean(data, "detection_rate", "5G_SA"), 1)} / {pct(_bench_mean(data, "detection_rate", "WIFI6"), 1)}</b>'
        f'<small>p={_fp(data.get("paired", {}).get("detection_rate", {}).get("p_ttest_paired"))} · 23/30 seed bằng nhau</small></div>'
        f'<div class="rw-stat"><span>Episode-level (5G / Wi‑Fi)</span><b>{pct(e5, 1)} / {pct(ew, 1)}</b>'
        f'<small>McNemar p={_fp(episode.get("p_exact_mcnemar"))} · {by_seed.get("equal_seeds", 26)}/{n_seeds} seed bằng</small></div>'
        "</div>"
        '<p class="rw-mini-note">MAE, F1, detection, lead đều không khác biệt có ý nghĩa thống kê '
        "(paired p &gt; 0,4; bootstrap CI chứa 0). Chỉ PR-AUC chênh 0,6 pp (p&lt;0,001) — độ lớn "
        "nhỏ, không đổi kết luận. Gộp onset cùng khu cách ≤30′ còn 106 cụm: 5G 86/106 = Wi‑Fi 86/106; "
        "McNemar onset 228 cặp: 177 cùng bắt, 5 chỉ Wi‑Fi, 8 chỉ 5G, 38 cùng sót (p=0,58).</p>"
        "</div>"
    )

    table_rows = [
        ("mae_B2", "MAE B2 @15′"),
        ("f1_B2", "F1 lớp nghẽn @15′"),
        ("pr_auc_B2", "PR-AUC"),
        ("detection_rate", "Tỉ lệ phát hiện sớm"),
        ("lead_mean_min", "Lead trung bình"),
    ]
    trs = []
    for metric, label in table_rows:
        paired = data.get("paired", {}).get(metric, {})
        s7_l = _metric_text(metric, f5.get(metric))
        s7_r = _metric_text(metric, fw.get(metric))
        mean_l = _metric_text(metric, _bench_mean(data, metric, "5G_SA"))
        mean_r = _metric_text(metric, _bench_mean(data, metric, "WIFI6"))
        ci_l = _bench_mean(data, metric, "5G_SA", "ci95")
        ci_r = _bench_mean(data, metric, "WIFI6", "ci95")
        mean_l = f"{mean_l} <small>±{_metric_text(metric, ci_l)}</small>"
        mean_r = f"{mean_r} <small>±{_metric_text(metric, ci_r)}</small>"
        trs.append(
            "<tr>"
            f"<td><b>{esc(label)}</b></td>"
            f'<td class="num">{s7_l}</td><td class="num">{s7_r}</td>'
            f'<td class="num">{mean_l}</td><td class="num">{mean_r}</td>'
            f'<td class="num">{_diff_text(metric, paired.get("diff_mean"))}</td>'
            f'<td class="num">{_fp(paired.get("p_ttest_paired"))}</td>'
            "</tr>"
        )

    table = (
        '<div class="rw-table-wrap"><table class="rw-table">'
        "<thead><tr><th>Chỉ tiêu</th><th class='num'>Seed 7<br>5G</th>"
        "<th class='num'>Seed 7<br>Wi‑Fi</th><th class='num'>30 seed · 5G<br>mean ± CI95</th>"
        "<th class='num'>30 seed · Wi‑Fi<br>mean ± CI95</th><th class='num'>Δ Wi‑Fi − 5G<br>(30 seed)</th>"
        "<th class='num'>p ghép cặp</th></tr></thead>"
        f"<tbody>{''.join(trs)}</tbody></table></div>"
    )

    criteria = (
        '<div class="rw-criteria"><div class="rw-mini-title">Tiêu chí chọn seed &amp; cách báo cáo</div>'
        "<ul>"
        "<li><b>Chốt trước khi chạy:</b> dùng trọn 30 seed 1–30 cho cả hai mạng, ghép cặp cùng seed "
        "(cùng ground truth — MD5 trùng); không chọn/lọc seed theo kết quả.</li>"
        "<li><b>Seed 7 là seed demo có sẵn trong ảnh gốc</b>, được báo cáo riêng để đối chiếu; "
        "kết luận lấy từ phân bố 30 seed, không lấy một seed đơn lẻ.</li>"
        "<li><b>Hai đơn vị phân tích:</b> từng onset (McNemar exact) và cụm/đợt nghẽn cùng khu "
        "cách ≤30′ (tránh một cảnh báo phủ nhiều onset); kiểm định paired t/Wilcoxon, bootstrap CI.</li>"
        "<li><b>Báo cáo cả độ nhạy:</b> loại seed 7 khỏi 30 seed vẫn không đổi kết luận "
        "(detection p=0,26; F1 p=0,30; MAE p=0,68); seed 7 là 1 trong 4/30 seed lệch episode.</li>"
        "</ul></div>"
    )
    return (
        '<div class="rw-card"><div class="rw-card-head"><div>'
        f'<div class="rw-kicker">Bằng chứng đa seed · {esc(meta.get("scenario_label", "11.11"))}</div>'
        "<h3>Seed đặc trưng vs 30 seed bao quát</h3></div>"
        f'<span class="rw-pill green">{n_seeds} seed × 2 mạng · {meta.get("n_runs", 60)} lần chạy</span></div>'
        f'<div class="rw-evidence-grid">{seed7_html}{seed30_html}</div>'
        f"{table}{criteria}"
        '<div class="rw-alert-summary">Nguồn: <code>sim/outputs/benchmark/11.11_5GSA_vs_WIFI6/'
        "benchmark_seed_metrics.csv</code> (xuất tĩnh bởi <code>python -m wms_sim.export_web</code>). "
        "Toàn bộ là kết quả mô phỏng, không phải đo thực địa.</div></div>"
    )


def why_5g_html() -> str:
    """Vì sao chọn 5G thay vì Wi‑Fi 6: bằng chứng SLA/capacity, không dựa vào MAE/F1."""
    data = load_benchmark_data()
    if not data:
        return ""
    t = data.get("transport", {})
    paired = data.get("paired", {})
    summary = data.get("summary", {})
    counts = t.get("verdict_counts", {})
    count5 = counts.get("5G_SA", {}).get("pass", 0)
    countw = counts.get("WIFI6", {}).get("pass", 0)
    total5 = counts.get("5G_SA", {}).get("total", 30)
    totalw = counts.get("WIFI6", {}).get("total", 30)
    cap5 = float(t.get("fiveg_capacity_mbps", 400.0))
    req = float(t.get("required_uplink_mbps", 169.0))
    high = float(t.get("high_res_required_mbps", 306.5))
    capw = float(t.get("wifi_capacity_mean_mbps", 137.26))
    bad_share = float(t.get("wifi_bad_state_share", 0.09))
    video5 = _bench_mean(data, "video_carry_share", "5G_SA")
    videow = _bench_mean(data, "video_carry_share", "WIFI6")
    on5 = _bench_mean(data, "on_time_share", "5G_SA")
    onw = _bench_mean(data, "on_time_share", "WIFI6")
    delay5 = _bench_mean(data, "delay_p95_s", "5G_SA")
    delayw = _bench_mean(data, "delay_p95_s", "WIFI6")
    age5 = _bench_mean(data, "data_age_p95_s", "5G_SA")
    agew = _bench_mean(data, "data_age_p95_s", "WIFI6")
    stale5 = _bench_mean(data, "stale_share", "5G_SA")
    stalew = _bench_mean(data, "stale_share", "WIFI6")
    drop5 = _bench_mean(data, "drop_rate", "5G_SA")
    dropw = _bench_mean(data, "drop_rate", "WIFI6")
    loss_mbps = float(t.get("video_loss_mean_mbps", 11.41))
    loss_gb = float(t.get("video_loss_mean_gb_day", 123.24))
    streams = (1.0 - float(videow)) * 25.0 if videow is not None else 2.2
    rows = [
        (
            "Uplink trung bình",
            f"Yêu cầu {_fnum(req, 1)} Mbps; 4K {_fnum(high, 1)} Mbps",
            f"<b>{_fnum(cap5, 1)} Mbps</b> — dư {_fnum(cap5 / req, 2)}× nền, {_fnum(cap5 / high, 2)}× 4K",
            f"<b>{_fnum(capw, 1)} Mbps</b> — min 8,0 Mbps; kênh xấu ~{pct(bad_share, 1)} thời gian",
            "5G đạt; Wi‑Fi không đạt 169",
        ),
        (
            "Verdict SLA (30 seed)",
            "Đủ cả 5 điều kiện S2",
            f"<b>{count5}/{total5} ĐẠT</b>",
            f"<b>{countw}/{totalw} ĐẠT</b>",
            "5G 100% · Wi‑Fi 0%",
        ),
        (
            "Video nhận đủ",
            "Mục tiêu ≥ 99%",
            f"<b>{pct(video5, 1)}</b>",
            f"{pct(videow, 1)} — mất ~{_fnum(loss_mbps, 1)} Mbps ≈ {loss_gb:.0f} GB/ngày "
            f"(≈ {streams:.1f}/25 luồng camera)",
            "5G đạt; Wi‑Fi thiếu",
        ),
        (
            "On-time ≤1 s / trễ p95",
            "≥ 99% / ≤ 1 s",
            f"<b>{pct(on5, 1)}</b> / {_short_sec(delay5)}",
            f"{pct(onw, 1)} / {_short_sec(delayw)}",
            "5G đạt; Wi‑Fi vượt trễ",
        ),
        (
            "Tuổi dữ liệu p95 / stale",
            "≤ 1 s; stale thấp",
            f"<b>{_fnum(age5, 1)} s</b> / {_metric_text('stale_share', stale5)}",
            f"{_fnum(agew, 1)} s / {_metric_text('stale_share', stalew)}",
            "5G giữ độ tươi",
        ),
        (
            "Mất gói",
            "Càng thấp càng tốt",
            f"<b>{_metric_text('drop_rate', drop5)}</b>",
            f"{_metric_text('drop_rate', dropw)}",
            "5G thấp hơn nhiều bậc",
        ),
        (
            "Kịch bản 4K",
            f"{_fnum(high, 1)} Mbps",
            f"{_fnum(cap5, 1)} Mbps ≥ {_fnum(high, 1)} — dư {_fnum(cap5 / high, 2)}×",
            f"{_fnum(capw, 1)} Mbps < {_fnum(high, 1)} — thiếu {_fnum(high - capw, 1)} Mbps",
            "5G còn headroom; Wi‑Fi không",
        ),
    ]
    body = "".join(
        f"<tr><td><b>{label}</b></td><td>{req_txt}</td><td>{v5}</td><td>{vw}</td><td>{concl}</td></tr>"
        for label, req_txt, v5, vw, concl in rows
    )
    pr_p = paired.get("pr_auc_B2", {}).get("p_ttest_paired")
    return (
        '<div class="rw-card"><div class="rw-card-head"><div>'
        '<div class="rw-kicker">Kết luận lựa chọn mạng</div>'
        "<h3>Vì sao chọn 5G thay vì Wi‑Fi 6?</h3></div>"
        f'<span class="rw-pill green">SLA 30/30 vs 0/30</span></div>'
        '<p class="rw-lede" style="margin-top:0">Không dựa vào chênh lệch MAE/F1 (30 seed: MAE p='
        f'{_fp(paired.get("mae_B2", {}).get("p_ttest_paired"))}, F1 p={_fp(paired.get("f1_B2", {}).get("p_ttest_paired"))}, '
        f'phát hiện sớm p={_fp(paired.get("detection_rate", {}).get("p_ttest_paired"))}). '
        "Chọn 5G vì <b>Wi‑Fi 6 không đạt ràng buộc truyền tải/SLA</b> ngay ở tải nền, còn 5G có "
        "dư địa cho video realtime, dữ liệu tươi 1 s và mở rộng 4K.</p>"
        '<div class="rw-table-wrap"><table class="rw-table">'
        "<thead><tr><th>Hạng mục</th><th>Yêu cầu / ngưỡng</th><th>5G SA + MEC</th>"
        "<th>Wi‑Fi 6 (cao điểm)</th><th>Kết luận</th></tr></thead>"
        f"<tbody>{body}</tbody></table></div>"
        '<div class="rw-conclusion"><div class="rw-mini-title">Kết luận để trả lời giảng viên</div>'
        "<ul>"
        "<li><b>Ở tầng AI/điều phối 5 phút, 5G và Wi‑Fi tương đương</b> — không khẳng định 5G làm "
        "AI chính xác hơn. Chỉ PR-AUC chênh 0,6 pp (p&lt;0,001) nhưng độ lớn nhỏ và không đổi kết luận"
        f" (p={_fp(pr_p)}).</li>"
        "<li><b>Giá trị 5G nằm ở SLA truyền tải, độ mới dữ liệu, video realtime và headroom 4K:</b> "
        f"30/30 seed ĐẠT so với 0/30 của Wi‑Fi; uplink {_fnum(cap5, 0)} vs {_fnum(capw, 1)} Mbps; "
        f"tuổi dữ liệu p95 {_fnum(age5, 1)} s vs {_fnum(agew, 1)} s; video nhận đủ "
        f"{pct(video5, 1)} vs {pct(videow, 1)}; trễ p95 {_short_sec(delay5)} vs {_short_sec(delayw)}.</li>"
        "<li><b>Hệ quả vận hành:</b> Wi‑Fi tiết kiệm hạ tầng nhưng phải chấp nhận mất video/telemetry "
        "theo cụm và không có slicing/URLLC dành riêng; 5G SA + MEC đáp ứng đồng thời camera 4K, "
        "AGV và telemetry 1 s mà vẫn còn dư địa phát triển.</li>"
        "</ul></div></div>"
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
