"""Chạy mô phỏng Smart WMS 5G thật (S0–S9) và đọc các artifact trả về cho giao diện."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
SIM_DIR = ROOT / "sim"
CONFIG_DIR = SIM_DIR / "configs"

TIMEOUT_S = 240


class SimulationError(RuntimeError):
    """Lỗi khi gọi engine mô phỏng hoặc đọc artifact."""


def _load_yaml(name: str) -> dict[str, Any]:
    return yaml.safe_load((CONFIG_DIR / name).read_text(encoding="utf-8"))


_WAREHOUSE = _load_yaml("warehouse.yaml")
_NETWORKS = _load_yaml("network_profiles.yaml")["profiles"]

ZONE_IDS: list[str] = [z["id"] for z in _WAREHOUSE["zones"]]
ZONE_NAMES: dict[str, str] = {z["id"]: z["name"] for z in _WAREHOUSE["zones"]}
ZONE_STAFF: dict[str, int] = {z["id"]: int(z["staff"]) for z in _WAREHOUSE["zones"]}
ZONE_COLORS: dict[str, str] = {
    "receiving": "#1D5BFF",
    "putaway": "#22C3E6",
    "picking": "#F97316",
    "packing": "#0A1E4A",
    "shipping": "#0A7A92",
}

SIM_START_MIN = 8 * 60
DAY_MINUTES = int(_WAREHOUSE["sim"]["day_minutes"])

# Nhãn ngắn gọn cho sidebar; nhãn đầy đủ lấy từ network_profiles.yaml / traffic_summary.
NETWORK_ORDER: list[str] = ["5G_SA", "5G_NSA", "WIFI6", "4G", "OUTAGE"]
NETWORK_SHORT: dict[str, str] = {
    "5G_SA": "5G SA + MEC nội hạt",
    "5G_NSA": "5G NSA (không slicing)",
    "WIFI6": "Wi-Fi 6 (cao điểm)",
    "4G": "4G LTE",
    "OUTAGE": "Mất kết nối 10 phút",
}
NETWORK_NOTES: dict[str, str] = {k: str(v.get("note", "")).strip() for k, v in _NETWORKS.items()}

SCENARIO_ORDER: list[str] = ["11.11", "normal"]
SCENARIO_LABELS: dict[str, str] = {}
for _key in SCENARIO_ORDER:
    _raw = _WAREHOUSE["orders"]["scenarios"][_key]
    _mult = float(_raw["peak_multiplier"])
    _mult_txt = f"{_mult:g}".replace(".", ",")
    _base = "Cao điểm 11.11" if _key == "11.11" else "Ngày thường"
    SCENARIO_LABELS[_key] = f"{_base} · {_mult_txt}× tải nền"


def clock(tick_min: int | float) -> str:
    """Đổi phút kể từ 08:00 sang giờ HH:MM."""
    total = SIM_START_MIN + int(round(float(tick_min)))
    return f"{total // 60:02d}:{total % 60:02d}"


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def run_simulation(scenario: str, network: str, seed: int) -> dict[str, Any]:
    """Chạy ``python -m wms_sim.run`` trong thư mục tạm và trả về dữ liệu đã đọc.

    Mỗi lần gọi là một lần chạy thật của pipeline S0–S9 (SimPy + LightGBM + CP-SAT).
    Không ghi gì vào ``sim/outputs`` và không giữ file tạm sau khi trả về.
    """
    if scenario not in SCENARIO_ORDER:
        raise SimulationError(f"Kịch bản không hợp lệ: {scenario}")
    if network not in NETWORK_ORDER:
        raise SimulationError(f"Profile mạng không hợp lệ: {network}")
    seed = int(seed)

    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="wms_live_") as tmp:
        out = Path(tmp)
        cmd = [
            sys.executable,
            "-m",
            "wms_sim.run",
            "--scenario",
            scenario,
            "--network",
            network,
            "--seed",
            str(seed),
            "--out",
            str(out),
        ]
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        try:
            proc = subprocess.run(
                cmd,
                cwd=SIM_DIR,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT_S,
                env=env,
            )
        except subprocess.TimeoutExpired as exc:
            raise SimulationError(
                f"Mô phỏng vượt quá {TIMEOUT_S} giây chờ. Hãy thử lại với seed khác."
            ) from exc
        except OSError as exc:
            raise SimulationError(f"Không khởi chạy được engine mô phỏng: {exc}") from exc

        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "không có thông báo lỗi").strip()
            raise SimulationError(
                f"Engine mô phỏng dừng với mã {proc.returncode}:\n{detail[-2000:]}"
            )

        required = [
            "ground_truth.parquet",
            "metrics.json",
            "recommendation.json",
            "traffic_summary.json",
            "traffic_budget.json",
            "run_manifest.json",
        ]
        missing = [name for name in required if not (out / name).is_file()]
        if missing:
            raise SimulationError("Thiếu artifact sau khi chạy: " + ", ".join(missing))

        truth = pd.read_parquet(out / "ground_truth.parquet")
        metrics = _read_json(out / "metrics.json")
        recommendation = _read_json(out / "recommendation.json")
        traffic_summary = _read_json(out / "traffic_summary.json")
        traffic_budget = _read_json(out / "traffic_budget.json")
        manifest = _read_json(out / "run_manifest.json")
        summary_path = out / "summary.md"
        summary_md = summary_path.read_text(encoding="utf-8") if summary_path.is_file() else ""

    elapsed = time.perf_counter() - started
    return {
        "scenario": scenario,
        "network": network,
        "seed": seed,
        "scenario_label": SCENARIO_LABELS[scenario],
        "network_short": NETWORK_SHORT[network],
        "network_label": str(traffic_summary.get("label") or NETWORK_SHORT[network]),
        "network_note": NETWORK_NOTES.get(network, ""),
        "ran_at": datetime.now().strftime("%H:%M:%S · %d/%m/%Y"),
        "elapsed_s": elapsed,
        "truth": truth,
        "metrics": metrics,
        "recommendation": recommendation,
        "traffic_summary": traffic_summary,
        "traffic_budget": traffic_budget,
        "manifest": manifest,
        "summary_md": summary_md,
    }
