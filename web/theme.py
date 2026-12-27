"""Bộ nhận diện REV WIC 2026 + CSS cho giao diện Streamlit.

Màu và typography lấy theo site chính thức revwic.vn:
    navy #0A1E4A · blue #1D5BFF · cyan #22C3E6 · bg #F4F7FC · Be Vietnam Pro.
"""
from __future__ import annotations

STATIC_URL = "app/static"
LOGO_DARK_URL = f"{STATIC_URL}/brand/logo-dark.svg"
LOGO_LIGHT_URL = f"{STATIC_URL}/brand/logo-light.svg"

BRAND = {
    "navy": "#0A1E4A",
    "navy2": "#0E2760",
    "blue": "#1D5BFF",
    "blue2": "#2F7FFF",
    "cyan": "#22C3E6",
    "bg": "#F4F7FC",
    "line": "#DCE3EF",
    "muted": "#4A5878",
    "ok": "#16A34A",
    "warn": "#F97316",
    "danger": "#C2410C",
}

_WEIGHTS = (400, 500, 600, 700, 800)
_UNICODE = {
    "vietnamese": (
        "U+0102-0103,U+0110-0111,U+0128-0129,U+0168-0169,U+01A0-01A1,"
        "U+01AF-01B0,U+0300-0301,U+0303-0304,U+0308-0309,U+0323,U+0329,"
        "U+1EA0-1EF9,U+20AB"
    ),
    "latin": "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD",
}


def _font_faces() -> str:
    chunks: list[str] = []
    for subset in ("vietnamese", "latin"):
        for weight in _WEIGHTS:
            file = f"be-vietnam-pro-{subset}-{weight}-normal.woff2"
            chunks.append(
                "@font-face{"
                "font-family:'Be Vietnam Pro';font-style:normal;font-display:swap;"
                f"font-weight:{weight};"
                f"src:url('{STATIC_URL}/fonts/{file}') format('woff2');"
                f"unicode-range:{_UNICODE[subset]};"
                "}"
            )
    return "\n".join(chunks)


BASE_CSS = """
:root{
  --rw-navy:#0A1E4A; --rw-navy2:#0E2760; --rw-blue:#1D5BFF; --rw-blue2:#2F7FFF;
  --rw-cyan:#22C3E6; --rw-bg:#F4F7FC; --rw-line:#DCE3EF; --rw-muted:#4A5878;
  --rw-ok:#16A34A; --rw-warn:#F97316; --rw-danger:#C2410C;
}

html, body, .stApp, .stApp *{
  font-family:'Be Vietnam Pro', system-ui, -apple-system, 'Segoe UI', sans-serif;
}
.stApp{ background:var(--rw-bg); color:var(--rw-navy); }
/* Giữ font Material Symbols cho icon của Streamlit (font Be Vietnam Pro của .stApp * sẽ ghi đè nếu không khai báo lại) */
.stApp [data-testid="stIconMaterial"]{
  font-family:"Material Symbols Rounded" !important; font-weight:400 !important; font-style:normal !important;
  letter-spacing:normal !important; text-transform:none !important; white-space:nowrap !important;
  direction:ltr !important; font-feature-settings:"liga" !important; -webkit-font-feature-settings:"liga" !important;
}

/* Ẩn chrome mặc định của Streamlit để giao diện giống một sản phẩm hoàn chỉnh */
header[data-testid="stHeader"]{ display:none !important; }
[data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stStatusWidget"]{ display:none !important; }
[data-testid="stAppViewContainer"] > .main{ padding-top:0 !important; }
.block-container, [data-testid="stMainBlockContainer"]{
  padding-top:1.35rem !important;
  padding-bottom:3rem !important;
  max-width:1380px !important;
}

/* Scrollbar mảnh */
::-webkit-scrollbar{ width:10px; height:10px; }
::-webkit-scrollbar-thumb{ background:#C9D6EE; border-radius:999px; border:2px solid var(--rw-bg); }

/* ------------------------------ Sidebar ------------------------------ */
section[data-testid="stSidebar"]{
  background:
    radial-gradient(320px 220px at 100% 0%, rgba(34,195,230,.20), transparent 65%),
    radial-gradient(300px 260px at 0% 100%, rgba(29,91,255,.28), transparent 70%),
    linear-gradient(180deg,#071535 0%,#0A1E4A 46%,#0E2760 100%) !important;
  border-right:1px solid rgba(201,214,238,.14);
}
[data-testid="stSidebarContent"]{ padding:1.15rem 1.1rem 1.4rem !important; }
[data-testid="stSidebarCollapseButton"] button,
[data-testid="stSidebarCollapsedControl"] button{ color:#C9D6EE !important; }
[data-testid="stSidebar"] [data-testid="stVerticalBlock"]{ gap:.55rem; }

.rw-side-brand{ display:flex; flex-direction:column; gap:12px; padding-bottom:16px; margin-bottom:4px; border-bottom:1px solid rgba(201,214,238,.14); }
.rw-side-logo{ height:54px; width:auto; align-self:flex-start; display:block; filter:drop-shadow(0 6px 18px rgba(34,195,230,.25)); }
.rw-side-product{ display:flex; align-items:center; gap:9px; flex-wrap:wrap; }
.rw-side-product b{ font-size:18px; font-weight:800; color:#FFFFFF; letter-spacing:-.02em; }
.rw-side-badge{ font-size:10px; font-weight:700; letter-spacing:.08em; text-transform:uppercase; color:#9FE7F7; background:rgba(34,195,230,.14); border:1px solid rgba(34,195,230,.32); padding:3px 8px; border-radius:999px; }
.rw-side-tagline{ font-size:12px; line-height:1.55; color:#9FB3D9; }

.rw-side-title{ display:flex; align-items:center; gap:8px; margin:8px 0 12px; font-size:10.5px; font-weight:800; letter-spacing:.14em; text-transform:uppercase; color:#9FE7F7; }
.rw-side-title::after{ content:""; height:1px; flex:1; background:linear-gradient(90deg, rgba(159,231,247,.4), transparent); }

[data-testid="stSidebar"] label{ color:#C9D6EE !important; font-weight:600 !important; font-size:12.5px !important; }
[data-testid="stSidebar"] label p{ font-size:12.5px !important; color:#C9D6EE !important; }
[data-testid="stSidebar"] [data-baseweb="select"] > div{
  background:#FFFFFF !important; color:#0A1E4A !important;
  border:1px solid rgba(201,214,238,.28) !important; border-radius:12px !important;
  min-height:44px; font-weight:600; font-size:13.5px;
  box-shadow:0 6px 18px rgba(3,10,30,.18) !important;
}
[data-testid="stSidebar"] [data-baseweb="select"] svg{ color:#4A5878 !important; fill:#4A5878 !important; }
[data-testid="stSidebar"] [data-baseweb="select"] span{ color:#0A1E4A !important; font-weight:600; }
[data-testid="stSidebar"] [data-baseweb="select"] [aria-label="Clear"]{ display:none; }
[data-testid="stSidebar"] .stNumberInput div[data-baseweb="input"]{
  background:#FFFFFF !important; border:1px solid rgba(201,214,238,.28) !important;
  border-radius:12px !important; overflow:hidden; box-shadow:0 6px 18px rgba(3,10,30,.18);
}
[data-testid="stSidebar"] .stNumberInput input{ color:#0A1E4A !important; font-weight:700 !important; -webkit-text-fill-color:#0A1E4A !important; }
[data-testid="stSidebar"] .stNumberInput button{ background:#F1F5FB !important; color:#0A1E4A !important; border-color:#DCE3EF !important; }
[data-testid="stSidebar"] .stNumberInput button svg{ fill:#0A1E4A !important; color:#0A1E4A !important; }
[data-testid="stSidebar"] [data-baseweb="input"]{ background:#FFFFFF !important; }

[data-testid="stSidebar"] .stButton > button{
  width:100%; min-height:46px; border-radius:12px; border:none !important;
  background:linear-gradient(95deg,#1D5BFF 0%,#2F7FFF 52%,#22C3E6 100%) !important;
  color:#FFFFFF !important; font-weight:700 !important; font-size:14px !important;
  letter-spacing:.01em; box-shadow:0 12px 28px rgba(29,91,255,.38) !important;
  transition:transform .15s ease, box-shadow .15s ease, filter .15s ease;
}
[data-testid="stSidebar"] .stButton > button:hover{
  transform:translateY(-1px); filter:brightness(1.06); box-shadow:0 16px 32px rgba(34,195,230,.38) !important;
}
[data-testid="stSidebar"] .stButton > button:active{ transform:translateY(0); }
[data-testid="stSidebar"] .stButton > button p{ color:#FFFFFF !important; font-weight:700 !important; display:inline-flex; align-items:center; gap:9px; }
[data-testid="stSidebar"] .stButton > button p::before{
  content:""; display:inline-block; width:0; height:0;
  border-left:8px solid currentColor; border-top:5px solid transparent; border-bottom:5px solid transparent;
}

.rw-side-note{ font-size:11.5px; line-height:1.55; color:#9FB3D9; margin:-2px 0 2px; padding:10px 12px; background:rgba(255,255,255,.05); border:1px solid rgba(201,214,238,.12); border-radius:11px; }
.rw-side-note b{ color:#DCE7FF; font-weight:600; }
.rw-side-last{ margin-top:4px; padding:12px 13px; border-radius:14px; background:rgba(7,21,53,.5); border:1px solid rgba(201,214,238,.14); }
.rw-side-last .k{ font-size:10px; font-weight:800; letter-spacing:.12em; text-transform:uppercase; color:#9FE7F7; margin-bottom:6px; }
.rw-side-last .v{ font-size:12.5px; font-weight:700; color:#FFFFFF; line-height:1.5; }
.rw-side-last .s{ font-size:11px; color:#9FB3D9; margin-top:4px; line-height:1.5; }
.rw-side-foot{ margin-top:6px; padding-top:12px; border-top:1px solid rgba(201,214,238,.14); font-size:10.5px; line-height:1.55; color:#7C8BA8; }
.rw-side-foot b{ color:#9FB3D9; font-weight:600; }

/* ------------------------------ Tabs (Streamlit 1.69 dùng react-aria) ------------------------------ */
.stTabs{ margin-top:2px; }
.stTabs [role="tablist"]{
  gap:6px !important; background:#FFFFFF !important; border:1px solid var(--rw-line) !important; border-radius:16px !important;
  padding:6px !important; box-shadow:0 8px 24px rgba(10,30,74,.05) !important; flex-wrap:wrap !important;
  width:fit-content !important; max-width:100% !important; height:auto !important;
}
.stTabs [data-testid="stTab"]{
  width:auto !important; height:auto !important; min-height:40px !important; padding:9px 16px !important;
  border-radius:11px !important; margin:0 !important; border:none !important;
  color:var(--rw-muted) !important; background:transparent !important; cursor:pointer;
  transition:background .15s ease, color .15s ease, box-shadow .15s ease;
}
.stTabs [data-testid="stTab"]:hover{ background:#F1F6FF !important; color:var(--rw-navy) !important; }
.stTabs [data-testid="stTab"][aria-selected="true"]{
  background:linear-gradient(120deg,#0A1E4A,#0E2760) !important; color:#FFFFFF !important;
  box-shadow:0 8px 18px rgba(10,30,74,.22) !important;
}
.stTabs [data-testid="stTab"] p{ font-size:13.5px !important; font-weight:600 !important; margin:0 !important; color:inherit !important; line-height:1.35 !important; }
.stTabs [data-testid="stTab"][aria-selected="true"] p{ color:#FFFFFF !important; font-weight:700 !important; }
.stTabs .react-aria-SelectionIndicator{ display:none !important; }
.stTabs [data-testid="stTabPanel"]{ padding-top:16px !important; }

/* ------------------------------ Containers / charts ------------------------------ */
[data-testid="stVerticalBlockBorderWrapper"]{
  background:#FFFFFF; border:1px solid var(--rw-line) !important; border-radius:20px !important;
  padding:16px 18px 10px !important; box-shadow:0 10px 28px rgba(10,30,74,.05);
}
[data-testid="stVerticalBlockBorderWrapper"] > div{ border:none !important; }
[data-testid="stVegaLiteChart"], .stVegaLiteChart{ background:transparent !important; }
[data-testid="stVegaLiteChart"] canvas, .stVegaLiteChart canvas{ border-radius:10px; }

/* Nút tải báo cáo */
.stDownloadButton > button{
  width:100%; min-height:44px; border-radius:12px !important;
  border:1px solid var(--rw-line) !important; background:#FFFFFF !important; color:var(--rw-navy) !important;
  font-weight:700 !important; font-size:13px !important; box-shadow:0 6px 16px rgba(10,30,74,.05) !important;
}
.stDownloadButton > button:hover{ border-color:var(--rw-blue) !important; color:var(--rw-blue) !important; background:#F7FAFF !important; }
.stDownloadButton > button p{ font-weight:700 !important; display:inline-flex; align-items:center; justify-content:center; gap:8px; }
.stDownloadButton > button [data-testid="stIconMaterial"]{ color:var(--rw-blue) !important; font-size:18px !important; }

/* Ẩn thanh công cụ nổi của Streamlit trên thẻ biểu đồ để không đè nhãn tiêu đề */
[data-testid="stLayoutWrapper"]:has(.rw-chart-head) [data-testid="stElementToolbar"]{ display:none !important; }

/* Spinner + alert của Streamlit */
.stSpinner > div{ border-top-color:var(--rw-blue) !important; border-right-color:var(--rw-cyan) !important; }
.stSpinner p{ color:var(--rw-muted) !important; font-weight:600; }
[data-testid="stAlert"]{ border-radius:14px; }

/* ------------------------------ Hero ------------------------------ */
.rw-hero{
  position:relative; overflow:hidden; border-radius:26px; padding:30px 34px 30px;
  background:
    radial-gradient(900px 380px at 88% -20%, rgba(34,195,230,.30), transparent 62%),
    radial-gradient(720px 320px at 2% 115%, rgba(29,91,255,.42), transparent 66%),
    linear-gradient(120deg,#071535 0%,#0A1E4A 48%,#0E2760 100%);
  border:1px solid rgba(201,214,238,.16);
  box-shadow:0 28px 64px rgba(10,30,74,.26);
  color:#FFFFFF; margin-bottom:16px;
}
.rw-hero::before{
  content:""; position:absolute; inset:0; pointer-events:none;
  background-image:linear-gradient(rgba(201,214,238,.07) 1px, transparent 1px), linear-gradient(90deg, rgba(201,214,238,.07) 1px, transparent 1px);
  background-size:42px 42px;
  -webkit-mask-image:linear-gradient(90deg, transparent 0%, #000 45%, #000 100%);
  mask-image:linear-gradient(90deg, transparent 0%, #000 45%, #000 100%);
}
.rw-hero::after{
  content:""; position:absolute; width:340px; height:340px; right:-130px; top:-150px; border-radius:50%;
  border:1px solid rgba(34,195,230,.28);
  box-shadow:0 0 0 38px rgba(34,195,230,.055), 0 0 0 78px rgba(34,195,230,.035), 0 0 0 122px rgba(34,195,230,.02);
  pointer-events:none;
}
.rw-hero-inner{ position:relative; z-index:1; display:grid; grid-template-columns:minmax(0,1.55fr) minmax(270px,.9fr); gap:28px; align-items:center; }
.rw-hero-top{ display:flex; align-items:center; gap:14px; flex-wrap:wrap; margin-bottom:16px; }
.rw-hero-logo{ height:56px; width:auto; display:block; filter:drop-shadow(0 8px 20px rgba(34,195,230,.22)); }
.rw-hero-divider{ width:1px; height:38px; background:linear-gradient(180deg, transparent, rgba(201,214,238,.4), transparent); }
.rw-hero-kicker{ font-size:11px; font-weight:700; letter-spacing:.14em; text-transform:uppercase; color:#9FE7F7; line-height:1.6; }
.rw-hero-kicker span{ display:block; color:#C9D6EE; font-weight:600; letter-spacing:.04em; text-transform:none; font-size:11.5px; }
.rw-hero h1{ color:#FFFFFF; font-size:clamp(27px,3vw,40px); font-weight:800; line-height:1.1; letter-spacing:-.025em; margin:0 0 12px; padding:0; }
.rw-hero-desc{ color:#C9D6EE; font-size:14.5px; line-height:1.62; margin:0; max-width:680px; }
.rw-hero-tags{ display:flex; flex-wrap:wrap; gap:8px; margin-top:18px; }
.rw-hero-tag{ display:inline-flex; align-items:center; gap:7px; padding:6px 11px; border-radius:999px; background:rgba(255,255,255,.07); border:1px solid rgba(201,214,238,.16); font-size:11.5px; font-weight:600; color:#DCE7FF; }
.rw-hero-tag i{ width:6px; height:6px; border-radius:50%; background:#22C3E6; box-shadow:0 0 0 3px rgba(34,195,230,.18); display:inline-block; }
.rw-hero-panel{
  background:rgba(7,21,53,.55); border:1px solid rgba(201,214,238,.17); border-radius:20px;
  padding:16px 16px 14px; -webkit-backdrop-filter:blur(6px); backdrop-filter:blur(6px);
}
.rw-hero-panel-head{ display:flex; align-items:center; justify-content:space-between; gap:10px; margin-bottom:12px; }
.rw-live{ display:inline-flex; align-items:center; gap:8px; font-size:11px; font-weight:800; letter-spacing:.1em; text-transform:uppercase; color:#9FE7F7; }
.rw-live-dot{ width:8px; height:8px; border-radius:50%; background:#22C3E6; box-shadow:0 0 0 5px rgba(34,195,230,.18); }
.rw-panel-meta{ font-size:10.5px; color:#9FB3D9; font-weight:600; letter-spacing:.04em; }
.rw-flow{ display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:6px; }
.rw-flow-node{ display:flex; flex-direction:column; align-items:center; justify-content:center; gap:2px; padding:7px 2px 6px; border-radius:10px; background:rgba(255,255,255,.05); border:1px solid rgba(255,255,255,.09); min-width:0; }
.rw-flow-node b{ font-size:11px; font-weight:800; color:#FFFFFF; letter-spacing:.03em; line-height:1.2; }
.rw-flow-node span{ font-size:8.5px; color:#9FB3D9; font-weight:600; letter-spacing:.01em; white-space:nowrap; line-height:1.3; }
.rw-flow-node.hot{ background:rgba(34,195,230,.15); border-color:rgba(34,195,230,.42); }
.rw-flow-node.hot b{ color:#9FE7F7; }
.rw-flow-node.hot span{ color:#C9F3FB; }
.rw-hero-panel-foot{ margin-top:11px; padding-top:10px; border-top:1px solid rgba(201,214,238,.12); display:flex; justify-content:space-between; gap:8px; flex-wrap:wrap; font-size:10.5px; color:#9FB3D9; }
.rw-hero-panel-foot b{ color:#DCE7FF; font-weight:700; }

/* ------------------------------ Run strip ------------------------------ */
.rw-runstrip{ display:flex; flex-wrap:wrap; align-items:center; gap:8px; margin:0 0 14px; }
.rw-runpill{ display:inline-flex; align-items:center; gap:7px; padding:7px 12px; border-radius:999px; background:#FFFFFF; border:1px solid var(--rw-line); font-size:12px; color:var(--rw-muted); box-shadow:0 2px 8px rgba(10,30,74,.04); white-space:nowrap; }
.rw-runpill b{ color:var(--rw-navy); font-weight:700; }
.rw-runpill svg{ width:14px; height:14px; color:var(--rw-blue); flex:none; }
.rw-runpill.accent{ background:#0A1E4A; border-color:#0A1E4A; color:#C9D6EE; }
.rw-runpill.accent b{ color:#FFFFFF; }
.rw-runpill.ok{ background:#F0FDF4; border-color:#BBF7D0; color:#166534; }
.rw-runpill.ok b{ color:#166534; }
.rw-runpill.custom{ background:#FFF3E8; border-color:#FED7AA; color:#C2410C; }
.rw-runpill.custom b{ color:#C2410C; }
.rw-runpill.custom svg{ color:#EA580C; }

/* Banner thông báo thiết lập đã đổi */
.rw-banner{ display:flex; align-items:flex-start; gap:11px; padding:12px 15px; border-radius:14px; background:#EEF4FF; border:1px solid #C7D9FF; color:#1E3A8A; font-size:13px; line-height:1.55; margin-bottom:14px; }
.rw-banner svg{ width:18px; height:18px; flex:none; margin-top:1px; color:#1D5BFF; }
.rw-banner b{ font-weight:700; }

/* Loading card */
.rw-loading{ display:flex; align-items:center; gap:14px; padding:18px 20px; border-radius:18px; background:#FFFFFF; border:1px solid var(--rw-line); margin-bottom:14px; box-shadow:0 8px 24px rgba(10,30,74,.05); }
.rw-loading-icon{ width:42px; height:42px; border-radius:12px; background:#EEF4FF; color:#1D5BFF; display:flex; align-items:center; justify-content:center; flex:none; }
.rw-loading-icon svg{ width:22px; height:22px; }
.rw-loading b{ display:block; font-size:14px; color:var(--rw-navy); font-weight:700; margin-bottom:2px; }
.rw-loading span{ font-size:12.5px; color:var(--rw-muted); line-height:1.5; }

/* ------------------------------ KPI cards ------------------------------ */
.rw-kpi-grid{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:14px; margin-bottom:16px; }
.rw-kpi{ position:relative; overflow:hidden; background:#FFFFFF; border:1px solid var(--rw-line); border-radius:18px; padding:18px 18px 16px; box-shadow:0 10px 28px rgba(10,30,74,.05); min-width:0; }
.rw-kpi::before{ content:""; position:absolute; left:0; top:0; right:0; height:4px; background:var(--rw-accent, var(--rw-blue)); }
.rw-kpi.blue{ --rw-accent:#1D5BFF; --rw-icon-bg:rgba(29,91,255,.09); }
.rw-kpi.cyan{ --rw-accent:#22C3E6; --rw-icon-bg:rgba(34,195,230,.14); }
.rw-kpi.navy{ --rw-accent:#0A1E4A; --rw-icon-bg:rgba(10,30,74,.08); }
.rw-kpi.orange{ --rw-accent:#F97316; --rw-icon-bg:rgba(249,115,22,.11); }
.rw-kpi-top{ display:flex; align-items:center; gap:10px; margin-bottom:11px; }
.rw-kpi-icon{ width:34px; height:34px; border-radius:10px; display:inline-flex; align-items:center; justify-content:center; background:var(--rw-icon-bg, rgba(29,91,255,.09)); color:var(--rw-accent, var(--rw-blue)); flex:none; }
.rw-kpi-icon svg{ width:18px; height:18px; }
.rw-kpi-label{ font-size:12px; font-weight:600; color:var(--rw-muted); line-height:1.35; }
.rw-kpi-value{ font-size:33px; font-weight:800; color:var(--rw-navy); letter-spacing:-.03em; line-height:1.05; display:flex; align-items:baseline; gap:6px; font-variant-numeric:tabular-nums; }
.rw-kpi-unit{ font-size:13px; font-weight:600; color:var(--rw-muted); letter-spacing:0; }
.rw-kpi-sub{ margin-top:9px; font-size:11.5px; color:var(--rw-muted); display:flex; flex-wrap:wrap; gap:6px; align-items:center; line-height:1.5; }

.rw-chip{ display:inline-flex; align-items:center; gap:5px; padding:3px 8px; border-radius:999px; font-size:10.5px; font-weight:700; white-space:nowrap; border:1px solid transparent; line-height:1.4; }
.rw-chip-ok{ background:rgba(22,163,74,.10); color:#15803D; border-color:rgba(22,163,74,.22); }
.rw-chip-bad{ background:rgba(194,65,12,.10); color:#C2410C; border-color:rgba(194,65,12,.22); }
.rw-chip-blue{ background:rgba(29,91,255,.09); color:#1D4ED8; border-color:rgba(29,91,255,.18); }
.rw-chip-amber{ background:rgba(249,115,22,.10); color:#C2410C; border-color:rgba(249,115,22,.22); }
.rw-chip-neutral{ background:#F1F5FB; color:#4A5878; border-color:#DCE3EF; }

/* ------------------------------ Cards / typography ------------------------------ */
.rw-card{ background:#FFFFFF; border:1px solid var(--rw-line); border-radius:20px; padding:20px 22px; box-shadow:0 10px 28px rgba(10,30,74,.05); height:100%; }
.rw-kicker{ font-size:10.5px; font-weight:800; letter-spacing:.13em; text-transform:uppercase; color:var(--rw-blue); margin-bottom:5px; }
.rw-card h3, .rw-chart-head h3{ font-size:17px; font-weight:700; color:var(--rw-navy); margin:0; padding:0; line-height:1.3; letter-spacing:-.01em; }
.rw-card-head{ display:flex; align-items:flex-start; justify-content:space-between; gap:12px; margin-bottom:14px; flex-wrap:wrap; }
.rw-pill{ display:inline-flex; align-items:center; gap:6px; padding:5px 10px; border-radius:999px; background:#EEF4FF; color:#1D4ED8; font-size:11px; font-weight:700; white-space:nowrap; }
.rw-pill.orange{ background:#FFF3E8; color:#C2410C; }
.rw-pill.green{ background:#ECFDF3; color:#15803D; }
.rw-chart-head{ display:flex; align-items:flex-start; justify-content:space-between; gap:12px; padding:4px 4px 4px; flex-wrap:wrap; }
.rw-chart-note{ font-size:11.5px; color:var(--rw-muted); line-height:1.55; margin:0; padding:0 4px 4px; }
.rw-chart-note b{ color:var(--rw-navy); font-weight:700; }
.rw-lede{ font-size:13.5px; color:var(--rw-muted); line-height:1.65; margin:0 0 14px; max-width:960px; }
.rw-lede b{ color:var(--rw-navy); font-weight:700; }
.rw-stack{ display:flex; flex-direction:column; gap:16px; }

/* Recommendations */
.rw-rec-list{ display:flex; flex-direction:column; gap:12px; }
.rw-rec{ border:1px solid var(--rw-line); border-radius:16px; padding:14px 16px 13px; background:linear-gradient(180deg,#FAFCFF,#FFFFFF); border-left:4px solid var(--rw-warn); }
.rw-rec-head{ display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap; margin-bottom:10px; }
.rw-clock{ display:inline-flex; align-items:center; gap:6px; font-weight:800; font-size:12.5px; color:#FFFFFF; background:#0A1E4A; padding:4px 10px; border-radius:8px; font-variant-numeric:tabular-nums; }
.rw-clock svg{ width:13px; height:13px; color:#9FE7F7; }
.rw-rec-title{ font-size:13.5px; font-weight:700; color:var(--rw-navy); }
.rw-flowline{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; margin:4px 0 10px; }
.rw-zone-box{ display:inline-flex; flex-direction:column; gap:1px; padding:8px 12px; border-radius:12px; border:1px solid var(--rw-line); background:#FFFFFF; }
.rw-zone-box small{ font-size:9.5px; text-transform:uppercase; letter-spacing:.07em; color:var(--rw-muted); font-weight:700; }
.rw-zone-box b{ font-size:12.5px; color:var(--rw-navy); font-weight:700; }
.rw-zone-box.to{ border-color:rgba(249,115,22,.36); background:#FFF7ED; }
.rw-zone-box.to b{ color:#C2410C; }
.rw-arrow{ color:#F97316; display:inline-flex; align-items:center; }
.rw-arrow svg{ width:22px; height:22px; }
.rw-rec-meta{ display:flex; flex-wrap:wrap; gap:6px; margin-bottom:8px; }
.rw-rec-explain{ font-size:12px; color:var(--rw-muted); line-height:1.6; margin:0; }
.rw-rec-foot{ margin-top:12px; padding-top:11px; border-top:1px dashed #E3E9F3; display:flex; align-items:flex-start; gap:8px; font-size:11.5px; color:var(--rw-muted); line-height:1.55; }
.rw-rec-foot svg{ width:15px; height:15px; color:var(--rw-blue); flex:none; margin-top:1px; }
.rw-empty{ display:flex; gap:14px; align-items:flex-start; padding:18px; border:1px dashed #C9D6EE; border-radius:16px; background:#F8FAFE; }
.rw-empty-icon{ width:42px; height:42px; border-radius:12px; background:#E8F0FF; color:#1D5BFF; display:flex; align-items:center; justify-content:center; flex:none; }
.rw-empty-icon svg{ width:22px; height:22px; }
.rw-empty h4{ margin:0 0 4px; font-size:14.5px; color:var(--rw-navy); font-weight:700; }
.rw-empty p{ margin:0; font-size:12.5px; color:var(--rw-muted); line-height:1.6; }

/* Alert stacked bars */
.rw-legend{ display:flex; flex-wrap:wrap; gap:6px 12px; margin-bottom:14px; }
.rw-legend-item{ display:inline-flex; align-items:center; gap:6px; font-size:11px; color:var(--rw-muted); font-weight:600; }
.rw-legend-dot{ width:9px; height:9px; border-radius:3px; flex:none; }
.rw-alert-row{ display:grid; grid-template-columns:132px minmax(0,1fr) 38px; gap:10px; align-items:center; margin-bottom:11px; }
.rw-alert-name{ font-size:11.5px; font-weight:600; color:var(--rw-navy); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.rw-alert-bar{ height:12px; border-radius:999px; background:#EEF1F6; overflow:hidden; display:flex; gap:2px; }
.rw-alert-seg{ height:100%; border-radius:999px; min-width:2px; }
.rw-alert-pct{ font-size:11.5px; font-weight:700; color:var(--rw-muted); text-align:right; font-variant-numeric:tabular-nums; }
.rw-alert-summary{ margin-top:14px; padding-top:12px; border-top:1px dashed #E3E9F3; font-size:11.5px; color:var(--rw-muted); line-height:1.65; }
.rw-alert-summary b{ color:var(--rw-navy); font-weight:700; }

/* Model cards */
.rw-model-grid{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:14px; margin-bottom:16px; }
.rw-model{ position:relative; background:#FFFFFF; border:1px solid var(--rw-line); border-radius:18px; padding:16px 16px 14px; box-shadow:0 8px 22px rgba(10,30,74,.04); min-width:0; }
.rw-model.active{ border-color:rgba(29,91,255,.42); background:linear-gradient(180deg,#F5F9FF,#FFFFFF 62%); box-shadow:0 16px 34px rgba(29,91,255,.13); }
.rw-model.active::before{ content:""; position:absolute; left:0; right:0; top:0; height:4px; border-radius:18px 18px 0 0; background:linear-gradient(90deg,#1D5BFF,#22C3E6); }
.rw-model-head{ display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:4px; }
.rw-model-title{ font-size:14px; font-weight:800; color:var(--rw-navy); letter-spacing:-.01em; }
.rw-model-sub{ font-size:11.5px; color:var(--rw-muted); line-height:1.5; min-height:34px; margin-bottom:4px; }
.rw-model-metrics{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:8px; margin-top:10px; }
.rw-mm{ background:#F4F7FC; border-radius:10px; padding:8px 9px; min-width:0; }
.rw-mm span{ display:block; font-size:9.5px; text-transform:uppercase; letter-spacing:.07em; color:var(--rw-muted); font-weight:700; margin-bottom:2px; }
.rw-mm b{ font-size:17px; font-weight:800; color:var(--rw-navy); font-variant-numeric:tabular-nums; }
.rw-model-foot{ margin-top:11px; display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap; font-size:11px; color:var(--rw-muted); }

/* Stat tiles */
.rw-stat-grid{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px; }
.rw-stat{ background:#F8FAFE; border:1px solid #E6ECF6; border-radius:13px; padding:11px 13px; min-width:0; }
.rw-stat span{ display:block; font-size:10.5px; font-weight:600; color:var(--rw-muted); margin-bottom:3px; line-height:1.4; }
.rw-stat b{ font-size:18px; font-weight:800; color:var(--rw-navy); font-variant-numeric:tabular-nums; line-height:1.2; }
.rw-stat small{ display:block; margin-top:2px; font-size:10.5px; color:var(--rw-muted); line-height:1.45; }

/* Network verdict */
.rw-verdict{ position:relative; overflow:hidden; border-radius:20px; padding:21px 22px 20px; color:#FFFFFF; height:100%; border:1px solid rgba(201,214,238,.12); box-shadow:0 18px 40px rgba(10,30,74,.18); display:flex; flex-direction:column; }
.rw-verdict.ok{ background:radial-gradient(420px 220px at 100% 0%, rgba(34,195,230,.40), transparent 64%), linear-gradient(135deg,#063B3A 0%,#0A1E4A 72%); }
.rw-verdict.bad{ background:radial-gradient(420px 220px at 100% 0%, rgba(249,115,22,.46), transparent 64%), linear-gradient(135deg,#3B1208 0%,#0A1E4A 72%); }
.rw-verdict-top{ display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; margin-bottom:13px; }
.rw-verdict-kicker{ font-size:10.5px; font-weight:800; letter-spacing:.14em; text-transform:uppercase; color:#9FE7F7; }
.rw-verdict-status{ display:inline-flex; align-items:center; gap:7px; padding:6px 12px; border-radius:999px; font-size:12px; font-weight:800; background:rgba(255,255,255,.12); border:1px solid rgba(255,255,255,.22); color:#FFFFFF; letter-spacing:.02em; }
.rw-verdict-status.ok{ background:rgba(34,197,94,.22); border-color:rgba(74,222,128,.45); color:#DCFCE7; }
.rw-verdict-status.bad{ background:rgba(249,115,22,.26); border-color:rgba(251,146,60,.5); color:#FFEDD5; }
.rw-verdict-status i{ width:7px; height:7px; border-radius:50%; background:currentColor; display:inline-block; }
.rw-verdict h3{ color:#FFFFFF; font-size:21px; font-weight:800; letter-spacing:-.02em; margin:0 0 6px; line-height:1.25; }
.rw-verdict p{ color:#C9D6EE; font-size:12.5px; line-height:1.6; margin:0 0 14px; }
.rw-verdict-stats{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:8px; margin-top:auto; padding-top:10px; }
.rw-vstat{ background:rgba(255,255,255,.07); border:1px solid rgba(255,255,255,.11); border-radius:12px; padding:9px 10px; min-width:0; }
.rw-vstat span{ display:block; font-size:9.5px; text-transform:uppercase; letter-spacing:.07em; color:#9FB3D9; font-weight:700; margin-bottom:3px; line-height:1.35; }
.rw-vstat b{ font-size:15px; color:#FFFFFF; font-weight:800; font-variant-numeric:tabular-nums; white-space:nowrap; }

/* Network budget bars */
.rw-bars{ display:flex; flex-direction:column; gap:12px; margin-top:2px; }
.rw-bar-row{ display:grid; grid-template-columns:minmax(130px,1.05fr) minmax(0,1.65fr) 92px; gap:10px; align-items:center; }
.rw-bar-label{ font-size:11.5px; color:var(--rw-navy); font-weight:600; line-height:1.35; }
.rw-bar-label small{ display:block; font-size:10px; color:var(--rw-muted); font-weight:500; margin-top:1px; }
.rw-bar-track{ height:12px; border-radius:999px; background:#EEF2F9; overflow:hidden; }
.rw-bar-fill{ height:100%; border-radius:999px; min-width:3px; }
.rw-bar-fill.zero{ min-width:0; }
.rw-bar-fill.c-demand{ background:linear-gradient(90deg,#22C3E6,#7FD3FF); }
.rw-bar-fill.c-required{ background:linear-gradient(90deg,#1D5BFF,#2F7FFF); }
.rw-bar-fill.c-capacity{ background:linear-gradient(90deg,#0A1E4A,#1D5BFF); }
.rw-bar-fill.c-high{ background:linear-gradient(90deg,#F97316,#FDBA74); }
.rw-bar-fill.c-min{ background:linear-gradient(90deg,#0A7A92,#22C3E6); }
.rw-bar-val{ font-size:12px; font-weight:800; color:var(--rw-navy); text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
.rw-bar-val.over{ color:#C2410C; }
.rw-reasons{ display:flex; flex-direction:column; gap:7px; margin-top:12px; }
.rw-reason{ display:flex; align-items:flex-start; gap:8px; padding:9px 11px; border-radius:11px; background:#FFF8F1; border:1px solid #FDE2C8; font-size:11.5px; color:#7C2D12; line-height:1.55; }
.rw-reason svg{ width:14px; height:14px; flex:none; margin-top:2px; color:#EA580C; }
.rw-reason.ok{ background:#F0FDF4; border-color:#BBF7D0; color:#166534; }
.rw-reason.ok svg{ color:#16A34A; }

/* Breakdown chips */
.rw-breakdown{ display:flex; flex-wrap:wrap; gap:8px; }
.rw-bd-item{ display:flex; flex-direction:column; gap:1px; padding:8px 11px; border-radius:12px; background:#F8FAFE; border:1px solid #E6ECF6; min-width:106px; flex:1 1 106px; }
.rw-bd-item span{ font-size:10px; color:var(--rw-muted); font-weight:600; line-height:1.35; }
.rw-bd-item b{ font-size:13px; color:var(--rw-navy); font-weight:800; font-variant-numeric:tabular-nums; }
.rw-bd-item.total{ background:#0A1E4A; border-color:#0A1E4A; }
.rw-bd-item.total span{ color:#9FB3D9; }
.rw-bd-item.total b{ color:#FFFFFF; }

/* Pipeline timeline */
.rw-timeline{ display:flex; flex-direction:column; }
.rw-step{ display:grid; grid-template-columns:40px minmax(0,1fr) auto; gap:12px; align-items:flex-start; padding:11px 0; border-bottom:1px dashed #E3E9F3; }
.rw-step:last-child{ border-bottom:none; padding-bottom:2px; }
.rw-step-code{ width:40px; height:29px; border-radius:9px; background:#E8F0FF; color:#1D4ED8; font-size:11px; font-weight:800; display:inline-flex; align-items:center; justify-content:center; letter-spacing:.02em; }
.rw-step.hot .rw-step-code{ background:#E6F8FC; color:#0A7A92; }
.rw-step-text{ font-size:12.5px; color:#26324F; line-height:1.6; padding-top:3px; }
.rw-step-badge{ font-size:9.5px; letter-spacing:.09em; text-transform:uppercase; font-weight:800; color:#15803D; background:rgba(22,163,74,.10); border:1px solid rgba(22,163,74,.22); padding:3px 7px; border-radius:999px; margin-top:3px; }
.rw-artifacts{ display:flex; flex-wrap:wrap; gap:7px; }
.rw-artifact{ display:inline-flex; align-items:center; gap:6px; padding:5px 9px; border-radius:8px; background:#F4F7FC; border:1px solid #E3E9F3; font-family:'Be Vietnam Pro', ui-monospace, monospace; font-size:11px; color:#26324F; font-weight:600; }
.rw-artifact i{ width:5px; height:5px; border-radius:50%; background:#22C3E6; display:inline-block; }
.rw-disclaimer{ display:flex; gap:12px; align-items:flex-start; padding:14px 16px; border-radius:16px; background:linear-gradient(120deg,#EEF4FF,#F7FBFF); border:1px solid #C7D9FF; }
.rw-disclaimer svg{ width:20px; height:20px; color:#1D5BFF; flex:none; margin-top:1px; }
.rw-disclaimer b{ display:block; font-size:12.5px; font-weight:700; color:var(--rw-navy); margin-bottom:3px; }
.rw-disclaimer p{ margin:0; font-size:12px; color:var(--rw-muted); line-height:1.65; }
.rw-disclaimer code{ background:#E3EDFF; color:#1E3A8A; padding:1px 5px; border-radius:5px; font-size:11px; }

/* Network radio chips */
.rw-radio-row{ display:flex; flex-wrap:wrap; gap:7px; margin-top:12px; }
.rw-radio-chip{ display:inline-flex; align-items:center; gap:6px; padding:5px 9px; border-radius:999px; font-size:10.5px; font-weight:600; border:1px solid rgba(255,255,255,.16); background:rgba(255,255,255,.07); color:#DCE7FF; white-space:nowrap; }
.rw-radio-chip i{ width:6px; height:6px; border-radius:50%; background:#22C3E6; box-shadow:0 0 0 3px rgba(34,195,230,.18); display:inline-block; }
.rw-radio-chip.off{ color:#9FB3D9; background:rgba(255,255,255,.03); }
.rw-radio-chip.off i{ background:#7C8BA8; box-shadow:none; }

/* Key-value list */
.rw-kv-list{ display:flex; flex-direction:column; }
.rw-kv{ display:grid; grid-template-columns:minmax(110px,.8fr) minmax(0,1.4fr); gap:12px; align-items:baseline; padding:8px 0; border-bottom:1px dashed #E3E9F3; }
.rw-kv:last-child{ border-bottom:none; }
.rw-kv span{ font-size:11.5px; color:var(--rw-muted); font-weight:600; }
.rw-kv b{ font-size:12.5px; color:var(--rw-navy); font-weight:700; line-height:1.5; overflow-wrap:anywhere; }

/* Số liệu đầu vào tự nhập */
.rw-custom{ margin-top:12px; padding-top:11px; border-top:1px dashed #E3E9F3; }
.rw-custom-head{ font-size:10px; font-weight:800; letter-spacing:.12em; text-transform:uppercase; color:#C2410C; margin-bottom:7px; }
.rw-custom-chips{ display:flex; flex-wrap:wrap; gap:6px; }
.rw-custom-chip{ display:inline-flex; align-items:baseline; gap:5px; padding:5px 9px; border-radius:999px; background:#FFF7ED; border:1px solid #FED7AA; color:#9A3412; font-size:10.5px; font-weight:600; line-height:1.4; }
.rw-custom-chip b{ color:#C2410C; font-weight:800; font-variant-numeric:tabular-nums; }
.rw-custom-note{ margin-top:8px; font-size:10.5px; color:var(--rw-muted); line-height:1.55; }
.rw-custom-note code{ background:#EEF2F9; color:#1E3A8A; padding:1px 5px; border-radius:5px; font-size:10px; }

/* Sidebar: expander số liệu đầu vào trong nền tối */
[data-testid="stSidebar"] [data-testid="stExpander"]{ margin-top:2px; }
[data-testid="stSidebar"] [data-testid="stExpander"] details{
  border:1px solid rgba(201,214,238,.18) !important; border-radius:12px !important;
  background:rgba(255,255,255,.04) !important; overflow:hidden;
}
[data-testid="stSidebar"] [data-testid="stExpander"] summary{
  padding:10px 12px !important; font-size:12.5px !important; font-weight:700 !important; color:#DCE7FF !important;
  background:rgba(255,255,255,.05) !important; border-radius:0 !important;
}
[data-testid="stSidebar"] [data-testid="stExpander"] details[open] > summary{
  background:rgba(255,255,255,.04) !important;
  border-bottom:1px solid rgba(201,214,238,.14) !important;
  box-shadow:none !important;
}
[data-testid="stSidebar"] [data-testid="stExpander"] summary p{ color:#DCE7FF !important; font-size:12.5px !important; font-weight:700 !important; }
[data-testid="stSidebar"] [data-testid="stExpander"] details > summary:hover{ background:rgba(255,255,255,.09) !important; }
[data-testid="stSidebar"] [data-testid="stExpander"] summary svg{ color:#9FE7F7 !important; fill:#9FE7F7 !important; }
[data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stExpanderDetails"]{ padding:4px 12px 12px !important; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p{ color:#9FB3D9 !important; font-size:11px !important; line-height:1.5 !important; }
[data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stVerticalBlock"]{ gap:.45rem; }
.rw-side-sub{ margin:10px 0 2px; font-size:10px; font-weight:800; letter-spacing:.12em; text-transform:uppercase; color:#9FE7F7; }
.rw-artifacts + .rw-alert-summary code{ background:#E3EDFF; color:#1E3A8A; padding:1px 5px; border-radius:5px; font-size:11px; }

/* Footer */
.rw-main-footer{ display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px; margin-top:22px; padding-top:14px; border-top:1px solid var(--rw-line); font-size:11px; color:var(--rw-muted); line-height:1.6; }
.rw-main-footer b{ color:var(--rw-navy); font-weight:700; }

/* Form / lỗi */
/* Bảng & bằng chứng trên tab Tổng quan */
.rw-table-wrap{ overflow-x:auto; margin-top:10px; border:1px solid #E6ECF6; border-radius:13px; }
.rw-table{ width:100%; border-collapse:collapse; font-size:11.5px; line-height:1.5; background:#FFFFFF; }
.rw-table th{ text-align:left; padding:9px 10px; background:#F5F8FE; color:var(--rw-muted); font-size:10.5px; font-weight:800; letter-spacing:.03em; border-bottom:1px solid #E6ECF6; white-space:nowrap; }
.rw-table td{ padding:9px 10px; border-top:1px solid #EEF2F8; color:var(--rw-navy); vertical-align:top; }
.rw-table tbody tr:first-child td{ border-top:none; }
.rw-table td b{ font-weight:700; }
.rw-table th.num, .rw-table td.num{ text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
.rw-table td small{ display:block; color:var(--rw-muted); font-size:10px; font-weight:500; }
.rw-scope-table td.rw-before{ color:var(--rw-muted); width:27%; }
.rw-scope-table td.rw-after{ width:30%; }
.rw-evidence-grid{ display:grid; grid-template-columns:1fr 1fr; gap:14px; margin-bottom:14px; }
.rw-mini-card{ border:1px solid #E3EAF6; border-radius:16px; padding:14px 15px; background:#F8FAFE; }
.rw-mini-card.warn{ background:#FFF9F2; border-color:#FAD7B5; }
.rw-mini-card.ok{ background:#F5FAFF; border-color:#CFE0FF; }
.rw-mini-head{ display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:8px; flex-wrap:wrap; }
.rw-mini-card h4{ margin:0 0 10px; font-size:14px; line-height:1.4; color:var(--rw-navy); font-weight:800; }
.rw-mini-card .rw-stat{ background:#FFFFFF; }
.rw-mini-note{ margin:11px 0 0; font-size:11.5px; line-height:1.65; color:var(--rw-muted); }
.rw-mini-note b{ color:var(--rw-navy); font-weight:700; }
.rw-mini-title{ font-size:11px; font-weight:800; letter-spacing:.08em; text-transform:uppercase; color:var(--rw-blue); margin:14px 0 8px; }
.rw-criteria{ margin-top:14px; padding:12px 14px; border:1px dashed #CBD9F2; border-radius:13px; background:#F8FAFE; }
.rw-criteria .rw-mini-title{ margin-top:0; }
.rw-criteria ul, .rw-conclusion ul{ margin:0; padding-left:18px; }
.rw-criteria li, .rw-conclusion li{ font-size:11.8px; line-height:1.65; color:var(--rw-muted); margin-bottom:5px; }
.rw-criteria li b, .rw-conclusion li b{ color:var(--rw-navy); font-weight:700; }
.rw-conclusion{ margin-top:14px; padding:12px 15px; border:1px solid #BFE8D0; border-radius:13px; background:#F3FCF7; }
.rw-conclusion .rw-mini-title{ margin-top:0; color:#15803D; }

.rw-error{ background:#FFF7ED; border:1px solid #FDBA74; border-radius:16px; padding:16px 18px; }
.rw-error h4{ margin:0 0 6px; color:#9A3412; font-size:14.5px; font-weight:700; }
.rw-error p{ margin:0; color:#7C2D12; font-size:12.5px; line-height:1.6; }

/* ------------------------------ Responsive ------------------------------ */
@media (max-width: 1180px){
  .rw-kpi-grid{ grid-template-columns:repeat(2,minmax(0,1fr)); }
  .rw-hero-inner{ grid-template-columns:1fr; gap:20px; }
  .rw-hero-panel{ max-width:560px; }
  .rw-model-grid{ grid-template-columns:1fr; }
  .rw-model-sub{ min-height:0; }
  .rw-evidence-grid{ grid-template-columns:1fr; }
}
@media (max-width: 760px){
  .rw-hero{ padding:22px 20px; border-radius:20px; }
  .rw-hero-divider{ display:none; }
  .rw-kpi-grid{ grid-template-columns:1fr; }
  .rw-bar-row{ grid-template-columns:1fr; gap:4px; }
  .rw-bar-val{ text-align:left; }
  .rw-verdict-stats{ grid-template-columns:1fr; }
  .rw-model-metrics{ grid-template-columns:1fr 1fr 1fr; }
  .stTabs [data-testid="stTab"]{ padding:8px 11px; }
  .rw-alert-row{ grid-template-columns:96px minmax(0,1fr) 36px; }
}
"""


def build_css() -> str:
    """CSS hoàn chỉnh (font nhúng + theme Streamlit + component)."""
    return _font_faces() + "\n" + BASE_CSS
