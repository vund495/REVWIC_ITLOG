"""Streamlit wrapper cho dashboard Smart WMS 5G (WIC-2026).

Chạy local:  streamlit run streamlit_app.py
Deploy:       đặt file này cùng requirements.txt và docs/smart-wms-5g-dashboard.html
              trong repo; entrypoint là streamlit_app.py.
"""
from __future__ import annotations

from pathlib import Path
import re

import streamlit as st

ROOT = Path(__file__).resolve().parent
DASHBOARD = ROOT / "docs" / "smart-wms-5g-dashboard.html"

st.set_page_config(
    page_title="Smart WMS 5G — Demo",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Bỏ padding/header mặc định để dashboard chiếm toàn bộ khung.
st.markdown(
    """
    <style>
      [data-testid="stHeader"] {display: none;}
      [data-testid="stAppViewContainer"] > .main {padding: 0 !important;}
      .block-container {padding: 0 !important; max-width: 100% !important;}
      iframe {display: block; width: 100% !important; border: 0;}
    </style>
    """,
    unsafe_allow_html=True,
)

html = DASHBOARD.read_text(encoding="utf-8")
# Link Markdown tương đối không dùng được khi HTML nằm trong iframe srcdoc của Streamlit.
html = re.sub(
    r'<a\s+href="pipeline-smart-wms-5g\.html"[^>]*>.*?</a>',
    '<span style="color:var(--muted);font-size:13px">Bản demo Streamlit · WIC-2026</span>',
    html,
    count=1,
    flags=re.S,
)

st.iframe(html, height="content")
