"""Đọc số liệu benchmark 30 seed đã xuất sẵn cho tab Tổng quan.

Dữ liệu được sinh từ artifact ``sim/outputs/benchmark/11.11_5GSA_vs_WIFI6`` bằng
``python -m wms_sim.export_web`` và lưu cố định trong ``web/data/`` để giao diện
không phụ thuộc thư mục outputs (bị gitignore / có thể bị xoá).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

DATA_FILE = Path(__file__).resolve().parent / "data" / "benchmark_11.11_5g_vs_wifi.json"


@lru_cache(maxsize=1)
def load_benchmark_data() -> dict[str, Any] | None:
    if not DATA_FILE.is_file():
        return None
    try:
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
