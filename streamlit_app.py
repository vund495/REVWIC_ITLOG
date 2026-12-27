"""Smart WMS 5G — giao diện Streamlit chạy mô phỏng thật (REV WIC 2026).

Entrypoint: streamlit run streamlit_app.py
Mỗi lần chạy gọi ``python -m wms_sim.run`` (S0–S9) trong thư mục tạm rồi dựng
dashboard từ chính artifact của lần chạy đó. Giao diện dùng bộ nhận diện
REV WIC 2026 (navy / blue / cyan, Be Vietnam Pro).
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from web import charts
from web import components as ui
from web.sim_runner import (
    DEFAULT_INPUTS,
    NETWORK_NOTES,
    NETWORK_ORDER,
    NETWORK_SHORT,
    NETWORK_UPLINK_DEFAULT,
    SCENARIO_LABELS,
    SCENARIO_ORDER,
    ZONE_IDS,
    ZONE_MIN_STAFF,
    SimulationError,
    canonical_overrides,
    run_simulation,
)
from web.theme import LOGO_DARK_URL, build_css

ROOT = Path(__file__).resolve().parent
FAVICON = ROOT / "static" / "brand" / "favicon.png"

st.set_page_config(
    page_title="Smart WMS 5G · REV WIC 2026",
    page_icon=str(FAVICON) if FAVICON.is_file() else None,
    layout="wide",
    initial_sidebar_state="expanded",
)

# Font + theme Streamlit + CSS component (inject một lần mỗi rerun).
st.markdown(f"<style>{build_css()}</style>", unsafe_allow_html=True)


@st.cache_data(show_spinner=False, max_entries=24)
def run_cached(scenario: str, network: str, seed: int, overrides_key: tuple = ()) -> dict:
    """Cache theo (kịch bản, mạng, seed, số liệu tự nhập) để đổi tab không chạy lại."""
    return run_simulation(scenario, network, seed, dict(overrides_key) if overrides_key else None)


# ---------------------------------------------------------------------------
# Sidebar: bộ nhận diện + thiết lập mô phỏng + trạng thái lần chạy
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown(
        '<div class="rw-side-brand">'
        f'<img class="rw-side-logo" src="{LOGO_DARK_URL}" alt="REV WIC">'
        '<div class="rw-side-product"><b>Smart WMS 5G</b><span class="rw-side-badge">REV WIC 2026</span></div>'
        '<div class="rw-side-tagline">Dự báo điểm nghẽn &amp; điều phối nhân lực kho thương mại điện tử ứng dụng 5G.</div>'
        "</div>",
        unsafe_allow_html=True,
    )
    st.markdown('<div class="rw-side-title">Thiết lập mô phỏng</div>', unsafe_allow_html=True)

    scenario = st.selectbox(
        "Kịch bản",
        SCENARIO_ORDER,
        index=0,
        format_func=lambda key: SCENARIO_LABELS[key],
        key="rw_scenario",
    )
    network = st.selectbox(
        "Mạng kết nối",
        NETWORK_ORDER,
        index=0,
        format_func=lambda key: NETWORK_SHORT[key],
        key="rw_network",
    )
    st.markdown(
        f'<div class="rw-side-note">{ui.esc(NETWORK_NOTES.get(network, ""))}</div>',
        unsafe_allow_html=True,
    )
    seed = int(
        st.number_input(
            "Seed mô phỏng (ngày mô phỏng)",
            min_value=1,
            max_value=9999,
            value=30,
            step=1,
            key="rw_seed",
        )
    )

    zone_short = {
        "receiving": "Nhận hàng",
        "putaway": "Cất hàng",
        "picking": "Lấy hàng",
        "packing": "Đóng gói",
        "shipping": "Xuất hàng",
    }
    overrides: dict[str, int | float] = {}
    with st.expander("Số liệu đầu vào (tuỳ chọn)", expanded=False):
        st.caption(
            "Nhập quy mô kho, nhân sự, camera/AGV và năng lực uplink của bạn. "
            "Không bật thì dùng bộ giả định gốc trong sim/configs."
        )
        use_custom = st.toggle("Dùng số liệu tự nhập", value=False, key="rw_custom_on")
        if use_custom:
            st.markdown('<div class="rw-side-sub">Vận hành kho</div>', unsafe_allow_html=True)
            orders = int(
                st.number_input(
                    "Đơn nền mỗi giờ",
                    min_value=20,
                    max_value=500,
                    value=int(DEFAULT_INPUTS["orders_per_hour"]),
                    step=10,
                    key="rw_in_orders",
                )
            )
            staff_vals: dict[str, int] = {}
            staff_cols = st.columns(2)
            for idx, zid in enumerate(ZONE_IDS):
                with staff_cols[idx % 2]:
                    staff_vals[zid] = int(
                        st.number_input(
                            zone_short[zid],
                            min_value=int(ZONE_MIN_STAFF[zid]),
                            max_value=60,
                            value=int(DEFAULT_INPUTS[f"staff_{zid}"]),
                            step=1,
                            key=f"rw_in_staff_{zid}",
                        )
                    )

            st.markdown(
                '<div class="rw-side-sub">Camera, AGV &amp; dự phòng</div>', unsafe_allow_html=True
            )
            clusters = int(
                st.number_input(
                    "Số cụm camera",
                    min_value=1,
                    max_value=10,
                    value=int(DEFAULT_INPUTS["clusters"]),
                    step=1,
                    key="rw_in_clusters",
                )
            )
            cams = int(
                st.number_input(
                    "Camera mỗi cụm",
                    min_value=1,
                    max_value=10,
                    value=int(DEFAULT_INPUTS["cameras_per_cluster"]),
                    step=1,
                    key="rw_in_cams",
                )
            )
            cam_mbps = float(
                st.number_input(
                    "Băng thông mỗi camera (Mbps)",
                    min_value=1.0,
                    max_value=16.0,
                    value=float(DEFAULT_INPUTS["camera_mbps"]),
                    step=0.5,
                    key="rw_in_cam_mbps",
                )
            )
            agv = int(
                st.number_input(
                    "Số AGV",
                    min_value=0,
                    max_value=20,
                    value=int(DEFAULT_INPUTS["agv_count"]),
                    step=1,
                    key="rw_in_agv",
                )
            )
            agv_video = float(
                st.number_input(
                    "Video mỗi AGV (Mbps)",
                    min_value=0.0,
                    max_value=4.0,
                    value=float(DEFAULT_INPUTS["agv_video_mbps"]),
                    step=0.5,
                    key="rw_in_agv_video",
                )
            )
            headroom = float(
                st.number_input(
                    "Dự phòng thiết kế (×)",
                    min_value=1.0,
                    max_value=2.0,
                    value=float(DEFAULT_INPUTS["design_headroom_factor"]),
                    step=0.05,
                    key="rw_in_headroom",
                )
            )

            st.markdown('<div class="rw-side-sub">Mạng đang chọn</div>', unsafe_allow_html=True)
            uplink_default = float(NETWORK_UPLINK_DEFAULT.get(network, 400.0))
            uplink = float(
                st.number_input(
                    f"Năng lực uplink {NETWORK_SHORT[network]} (Mbps)",
                    min_value=10.0,
                    max_value=2000.0,
                    value=uplink_default,
                    step=10.0,
                    key=f"rw_in_uplink_{network}",
                )
            )
            st.caption(
                f"Mặc định profile {network}: {uplink_default:g} Mbps. "
                "Sửa nếu bạn muốn mô phỏng năng lực uplink thực tế hơn."
            )

            candidates: dict[str, tuple[int | float, int | float]] = {
                "orders_per_hour": (orders, DEFAULT_INPUTS["orders_per_hour"]),
                **{
                    f"staff_{zid}": (
                        staff_vals[zid],
                        DEFAULT_INPUTS[f"staff_{zid}"],
                    )
                    for zid in ZONE_IDS
                },
                "clusters": (clusters, DEFAULT_INPUTS["clusters"]),
                "cameras_per_cluster": (cams, DEFAULT_INPUTS["cameras_per_cluster"]),
                "camera_mbps": (cam_mbps, DEFAULT_INPUTS["camera_mbps"]),
                "agv_count": (agv, DEFAULT_INPUTS["agv_count"]),
                "agv_video_mbps": (agv_video, DEFAULT_INPUTS["agv_video_mbps"]),
                "design_headroom_factor": (headroom, DEFAULT_INPUTS["design_headroom_factor"]),
            }
            for key, (value, default) in candidates.items():
                if isinstance(default, int):
                    if int(value) != int(default):
                        overrides[key] = int(value)
                elif abs(float(value) - float(default)) > 1e-9:
                    overrides[key] = round(float(value), 4)
            if abs(uplink - uplink_default) > 1e-9:
                overrides["uplink_capacity_mbps"] = round(uplink, 4)

    overrides_key = canonical_overrides(overrides)

    run_clicked = st.button(
        "Chạy mô phỏng",
        type="primary",
        key="rw_run",
    )
    sidebar_last = st.empty()
    st.markdown(
        '<div class="rw-side-foot"><b>Lưu ý:</b> toàn bộ số liệu là mô phỏng có ghi nguồn, '
        "không phải số đo thực địa. Mỗi lần bấm chạy là một lần engine S0–S9 thực thi lại; "
        "kết quả tái lập theo seed.</div>",
        unsafe_allow_html=True,
    )

current = (scenario, network, seed, overrides_key)

# ---------------------------------------------------------------------------
# Hero + chạy mô phỏng
# ---------------------------------------------------------------------------
st.markdown(ui.hero_html(), unsafe_allow_html=True)

last_run: tuple[str, str, int, tuple] | None = st.session_state.get("last_run")


def _show_error(exc: Exception) -> None:
    st.markdown(
        '<div class="rw-error"><h4>Không chạy được mô phỏng</h4>'
        "<p>Engine S0–S9 trả về lỗi hoặc thiếu artifact. Xem chi tiết bên dưới rồi thử lại "
        "với kịch bản / mạng / seed / số liệu tự nhập khác.</p></div>",
        unsafe_allow_html=True,
    )
    st.code(str(exc), language="text")


if last_run is None or run_clicked:
    loading = st.empty()
    loading.markdown(ui.loading_html(custom=bool(overrides_key)), unsafe_allow_html=True)
    try:
        with st.spinner("Đang chạy mô phỏng S0 → S9 (khoảng 8 giây)..."):
            result = run_cached(*current)
    except SimulationError as exc:
        loading.empty()
        _show_error(exc)
        st.stop()
    loading.empty()
    st.session_state["last_run"] = current
    last_run = current
else:
    try:
        result = run_cached(*last_run)
    except SimulationError as exc:
        st.session_state.pop("last_run", None)
        _show_error(exc)
        st.stop()

assert last_run is not None

# Cập nhật ô trạng thái trong sidebar sau khi có kết quả.
_n_overrides = len(result.get("overrides") or {})
_custom_note = f"<br>số liệu tự nhập · {_n_overrides} tham số" if _n_overrides else ""
sidebar_last.markdown(
    '<div class="rw-side-last"><div class="k">Lần chạy gần nhất</div>'
    f'<div class="v">{ui.esc(result["scenario_label"])}</div>'
    f'<div class="s">{ui.esc(result["network_label"])} · seed {result["seed"]}{_custom_note}<br>'
    f'{result["elapsed_s"]:.1f} giây · {ui.esc(result["ran_at"])}</div></div>',
    unsafe_allow_html=True,
)

# Cảnh báo khi người dùng đổi thiết lập nhưng chưa bấm chạy.
if tuple(current) != tuple(last_run):
    st.markdown(ui.pending_banner_html(current, last_run), unsafe_allow_html=True)

st.markdown(ui.run_strip_html(result), unsafe_allow_html=True)
st.markdown(ui.kpis_html(result), unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Các tab nội dung
# ---------------------------------------------------------------------------
tab_ops, tab_forecast, tab_network, tab_log, tab_why = st.tabs(
    [
        "Tổng quan vận hành",
        "Dự báo & mô hình",
        "Mạng 5G & băng thông",
        "Nhật ký & nguồn",
        "Vì sao chọn 5G",
    ]
)

with tab_ops:
    recs = result["recommendation"].get("recommendations", [])
    if recs:
        times = " · ".join(dict.fromkeys(str(r.get("clock", "")) for r in recs))
        rec_note = f"Đường đứt màu cam: thời điểm CP-SAT đề xuất điều chuyển ({ui.esc(times)})."
    else:
        rec_note = "Không có vạch đề xuất màu cam vì không khu nào vượt ngưỡng rủi ro."

    with st.container(border=True):
        st.markdown(
            ui.chart_header_html(
                "Dòng thời gian · 08:00–20:00",
                "Diễn biến hàng chờ theo khu",
                "Chu kỳ quyết định 5 phút",
            ),
            unsafe_allow_html=True,
        )
        st.altair_chart(
            charts.queue_chart(result["truth"], result),
            width="stretch",
            theme=None,
        )
        st.markdown(
            '<p class="rw-chart-note">Mỗi điểm là một phút trong ca, đọc trực tiếp từ '
            "<b>ground_truth.parquet</b> của lần chạy này (chu kỳ quyết định 5 phút). Di chuột lên "
            f"biểu đồ để xem hàng chờ 5 khu và nhân sự tại mốc đang chọn. {rec_note}</p>",
            unsafe_allow_html=True,
        )

    col_rec, col_alert = st.columns([1.32, 1], gap="medium")
    with col_rec:
        st.markdown(ui.recommendations_html(result), unsafe_allow_html=True)
    with col_alert:
        st.markdown(ui.alerts_html(result), unsafe_allow_html=True)

with tab_forecast:
    st.markdown(
        '<p class="rw-lede">Ba mức nền dự báo cùng chạy trên một bộ đặc trưng: <b>B0</b> giữ nguyên hàng chờ, '
        "<b>B1</b> ngoại suy chất lỏng, <b>B2</b> kết hợp B1 với phần dư LightGBM (hoặc công thức khi thiếu mô hình). "
        "Chỉ số bên dưới được tính trên chính ngày mô phỏng vừa chạy.</p>",
        unsafe_allow_html=True,
    )
    st.markdown(ui.model_cards_html(result), unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown(
            ui.chart_header_html(
                "So sánh ba mức nền",
                "MAE theo chân trời dự báo",
                "B0 · B1 · B2",
            ),
            unsafe_allow_html=True,
        )
        st.altair_chart(
            charts.model_mae_chart(result["metrics"]),
            width="stretch",
            theme=None,
        )
        st.markdown(
            '<p class="rw-chart-note"><b>MAE</b> càng thấp càng tốt; <b>F1</b> và <b>PR-AUC</b> đánh giá khả năng '
            "phát hiện nghẽn (lớp dương rất hiếm nên PR-AUC phù hợp hơn ROC-AUC). Di chuột để xem đủ MAE, F1, "
            "PR-AUC và số mẫu tại từng chân trời.</p>",
            unsafe_allow_html=True,
        )

    col_early, col_quality = st.columns(2, gap="medium")
    with col_early:
        st.markdown(ui.early_warning_card_html(result), unsafe_allow_html=True)
    with col_quality:
        st.markdown(ui.data_quality_card_html(result), unsafe_allow_html=True)

with tab_network:
    _a = result["traffic_budget"].get("assumptions", {})
    _cam_total = int(_a.get("cameras_total", 25))
    _cam_rate = float(_a.get("camera_mbps", 4.0))
    _headroom_txt = f"{float(_a.get('design_headroom_factor', 1.25)):g}".replace(".", ",")
    st.markdown(
        '<p class="rw-lede">Mô phỏng mạng từng giây trong <b>43.200 giây</b> (08:00–20:00) cho profile đang chọn. '
        f"Nhu cầu gồm <b>{_cam_total} camera</b> ({_cam_rate:g} Mbps/camera), video AGV, AI metadata, điều khiển AGV, "
        f"telemetry khu và thiết bị khác; yêu cầu thiết kế cộng thêm dự phòng <b>{_headroom_txt}×</b>.</p>",
        unsafe_allow_html=True,
    )
    col_verdict, col_budget = st.columns([0.95, 1.05], gap="medium")
    with col_verdict:
        st.markdown(ui.network_verdict_html(result), unsafe_allow_html=True)
    with col_budget:
        st.markdown(ui.network_budget_html(result), unsafe_allow_html=True)

    col_break, col_delivery = st.columns(2, gap="medium")
    with col_break:
        st.markdown(ui.network_breakdown_html(result), unsafe_allow_html=True)
    with col_delivery:
        st.markdown(ui.network_delivery_html(result), unsafe_allow_html=True)

with tab_log:
    st.markdown(ui.pipeline_card_html(result), unsafe_allow_html=True)

    col_art, col_info = st.columns([1.08, 0.92], gap="medium")
    with col_art:
        st.markdown(ui.artifacts_card_html(result), unsafe_allow_html=True)
    with col_info:
        st.markdown(ui.run_info_card_html(result), unsafe_allow_html=True)

    base_name = f"smart-wms-{result['scenario']}-{result['network']}-seed{result['seed']}"
    col_dl1, col_dl2 = st.columns(2, gap="medium")
    with col_dl1:
        st.download_button(
            "Tải báo cáo tóm tắt (summary.md)",
            data=ui.summary_md_text(result),
            file_name=f"{base_name}-summary.md",
            mime="text/markdown",
            icon=":material/download:",
            width="stretch",
            key="dl_summary",
        )
    with col_dl2:
        st.download_button(
            "Tải đề xuất điều phối (recommendation.json)",
            data=ui.recommendation_json_text(result),
            file_name=f"{base_name}-recommendation.json",
            mime="application/json",
            icon=":material/download:",
            width="stretch",
            key="dl_recommendation",
        )

with tab_why:
    st.markdown(ui.why_5g_html(), unsafe_allow_html=True)
    st.markdown(ui.seed_evidence_html(), unsafe_allow_html=True)
    st.markdown(ui.dispatch_scope_html(result), unsafe_allow_html=True)

st.markdown(ui.disclaimer_html(custom=bool(result.get("overrides"))), unsafe_allow_html=True)
st.markdown(
    '<div class="rw-main-footer"><span><b>Smart WMS 5G</b> · Đề tài dự thi REV WIC 2026 · '
    "Trường Đại học Giao thông vận tải TP.HCM</span>"
    '<span>Bộ nhận diện REV WIC 2026 · revwic.vn</span></div>',
    unsafe_allow_html=True,
)
