"""Chạy mô phỏng Smart WMS 5G thật (S0–S9) và đọc các artifact trả về cho giao diện."""
from __future__ import annotations

import json
import os
import shutil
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


def _unwrap(node: Any) -> Any:
    return node["value"] if isinstance(node, dict) and "value" in node else node


# ---------------------------------------------------------------------------
# Số liệu đầu vào tuỳ chọn (người dùng nhập trên giao diện)
# Mặc định lấy đúng bộ giả định gốc trong sim/configs; giá trị khác mặc định sẽ
# được ghi đè vào một bản sao cấu hình trong thư mục tạm (không sửa sim/configs).
# ---------------------------------------------------------------------------
ZONE_MIN_STAFF: dict[str, int] = {
    z["id"]: int(z.get("min_staff", 1)) for z in _WAREHOUSE["zones"]
}
_TRAFFIC_DEFAULTS = _WAREHOUSE["traffic"]
NETWORK_UPLINK_DEFAULT: dict[str, float] = {
    name: float(_unwrap(profile["uplink"]["capacity_mbps"]))
    for name, profile in _NETWORKS.items()
}

DEFAULT_INPUTS: dict[str, int | float] = {
    "orders_per_hour": int(_unwrap(_WAREHOUSE["orders"]["base_per_hour"])),
    **{f"staff_{z['id']}": int(z["staff"]) for z in _WAREHOUSE["zones"]},
    "clusters": int(_unwrap(_TRAFFIC_DEFAULTS["clusters"])),
    "cameras_per_cluster": int(_unwrap(_TRAFFIC_DEFAULTS["cameras_per_cluster"])),
    "camera_mbps": float(_unwrap(_TRAFFIC_DEFAULTS["camera_mbps"])),
    "agv_count": int(_unwrap(_TRAFFIC_DEFAULTS["agv_count"])),
    "agv_video_mbps": float(_unwrap(_TRAFFIC_DEFAULTS["agv_video_mbps"])),
    "design_headroom_factor": float(_unwrap(_TRAFFIC_DEFAULTS["design_headroom_factor"])),
}

INPUT_LABELS: dict[str, str] = {
    "orders_per_hour": "Đơn nền mỗi giờ",
    "staff_receiving": "Nhân sự nhận hàng",
    "staff_putaway": "Nhân sự cất hàng",
    "staff_picking": "Nhân sự lấy hàng",
    "staff_packing": "Nhân sự đóng gói",
    "staff_shipping": "Nhân sự xuất hàng",
    "clusters": "Số cụm camera",
    "cameras_per_cluster": "Camera mỗi cụm",
    "camera_mbps": "Băng thông mỗi camera",
    "agv_count": "Số AGV",
    "agv_video_mbps": "Video mỗi AGV",
    "design_headroom_factor": "Dự phòng thiết kế",
    "uplink_capacity_mbps": "Năng lực uplink",
}
_INPUT_ORDER: list[str] = list(INPUT_LABELS)
_INPUT_UNITS: dict[str, str] = {
    "orders_per_hour": "đơn/giờ",
    "staff_receiving": "người",
    "staff_putaway": "người",
    "staff_picking": "người",
    "staff_packing": "người",
    "staff_shipping": "người",
    "clusters": "cụm",
    "cameras_per_cluster": "camera/cụm",
    "agv_count": "AGV",
    "uplink_capacity_mbps": "Mbps",
}
_INT_INPUTS = {
    "orders_per_hour",
    "staff_receiving",
    "staff_putaway",
    "staff_picking",
    "staff_packing",
    "staff_shipping",
    "clusters",
    "cameras_per_cluster",
    "agv_count",
}
_FLOAT_INPUTS = {
    "camera_mbps",
    "agv_video_mbps",
    "design_headroom_factor",
    "uplink_capacity_mbps",
}
_STAFF_KEYS = {f"staff_{zid}": zid for zid in ZONE_IDS}
_TRAFFIC_KEYS = {
    "clusters": "clusters",
    "cameras_per_cluster": "cameras_per_cluster",
    "camera_mbps": "camera_mbps",
    "agv_count": "agv_count",
    "agv_video_mbps": "agv_video_mbps",
    "design_headroom_factor": "design_headroom_factor",
}
CUSTOM_SOURCE = "Người dùng nhập trên giao diện (giả định mô phỏng)"


def input_value_text(key: str, value: Any) -> str:
    """Định dạng một giá trị tự nhập để hiển thị (kèm đơn vị)."""
    if key in ("camera_mbps", "agv_video_mbps"):
        return f"{float(value):g} Mbps"
    if key == "design_headroom_factor":
        return f"×{float(value):g}".replace(".", ",")
    raw = f"{int(round(float(value))):,}" if key in _INT_INPUTS else f"{float(value):g}"
    unit = _INPUT_UNITS.get(key, "")
    return f"{raw} {unit}".strip()


def _clean_overrides(overrides: dict[str, Any] | None) -> dict[str, Any]:
    """Chuẩn hoá + kiểm tra danh sách tham số tự nhập, giữ thứ tự hiển thị."""
    clean: dict[str, Any] = {}
    for key, value in (overrides or {}).items():
        if value is None:
            continue
        if key in _INT_INPUTS:
            clean[key] = int(round(float(value)))
        elif key in _FLOAT_INPUTS:
            clean[key] = round(float(value), 4)
        else:
            raise SimulationError(f"Tham số tự nhập không được hỗ trợ: {key}")
    return {k: clean[k] for k in _INPUT_ORDER if k in clean}


def canonical_overrides(overrides: dict[str, Any] | None) -> tuple[tuple[str, Any], ...]:
    """Dạng tuple băm được để làm khoá cache / so sánh thiết lập."""
    return tuple(_clean_overrides(overrides).items())


def _mark_param(node: dict[str, Any], value: Any) -> None:
    node["value"] = value
    node["source"] = CUSTOM_SOURCE
    node["confidence"] = "giả định"


def _write_custom_config(cfg_dir: Path, network: str, overrides: dict[str, Any]) -> None:
    """Ghi bản sao 3 YAML vào thư mục tạm với các giá trị người dùng nhập."""
    cfg_dir.mkdir(parents=True, exist_ok=True)
    warehouse = yaml.safe_load((CONFIG_DIR / "warehouse.yaml").read_text(encoding="utf-8"))
    networks = yaml.safe_load((CONFIG_DIR / "network_profiles.yaml").read_text(encoding="utf-8"))

    if "orders_per_hour" in overrides:
        _mark_param(warehouse["orders"]["base_per_hour"], overrides["orders_per_hour"])

    staff_overrides = {k: v for k, v in overrides.items() if k in _STAFF_KEYS}
    if staff_overrides:
        for zone in warehouse["zones"]:
            key = f"staff_{zone['id']}"
            if key not in staff_overrides:
                continue
            staff = max(1, int(staff_overrides[key]))
            zone["staff"] = staff
            # Giữ ràng buộc min_staff <= staff để CP-SAT luôn có miền khả thi.
            zone["min_staff"] = min(int(zone.get("min_staff", 1)), staff)
        warehouse["staff_pool"]["total"] = sum(int(z["staff"]) for z in warehouse["zones"])

    for key, yaml_key in _TRAFFIC_KEYS.items():
        if key in overrides:
            _mark_param(warehouse["traffic"][yaml_key], overrides[key])

    if "uplink_capacity_mbps" in overrides:
        profile = networks["profiles"][network]
        uplink = profile["uplink"]
        rated = float(overrides["uplink_capacity_mbps"])
        _mark_param(uplink["capacity_mbps"], rated)
        if "capacity_bad_mbps" in uplink:
            bad = min(float(_unwrap(uplink["capacity_bad_mbps"])), rated)
            _mark_param(uplink["capacity_bad_mbps"], bad)

    warehouse.setdefault("meta", {})["note"] = (
        "Bản sao cấu hình trong thư mục tạm của lần chạy giao diện: "
        f"{len(overrides)} tham số do người dùng nhập, gắn nhãn giả định mô phỏng; "
        "không phải số đo thực địa. Bản gốc sim/configs/ giữ nguyên."
    )
    (cfg_dir / "warehouse.yaml").write_text(
        yaml.safe_dump(warehouse, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    (cfg_dir / "network_profiles.yaml").write_text(
        yaml.safe_dump(networks, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    shutil.copyfile(CONFIG_DIR / "policy.yaml", cfg_dir / "policy.yaml")


def clock(tick_min: int | float) -> str:
    """Đổi phút kể từ 08:00 sang giờ HH:MM."""
    total = SIM_START_MIN + int(round(float(tick_min)))
    return f"{total // 60:02d}:{total % 60:02d}"


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def run_simulation(
    scenario: str,
    network: str,
    seed: int,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Chạy ``python -m wms_sim.run`` trong thư mục tạm và trả về dữ liệu đã đọc.

    Mỗi lần gọi là một lần chạy thật của pipeline S0–S9 (SimPy + LightGBM + CP-SAT).
    Nếu ``overrides`` có giá trị, một bản sao 3 tệp YAML được ghi vào thư mục tạm
    với các tham số người dùng nhập (nguồn ghi rõ "Người dùng nhập trên giao diện",
    độ tin cậy "giả định") rồi truyền qua ``--config``. Không ghi gì vào
    ``sim/outputs`` hay ``sim/configs`` và không giữ file tạm sau khi trả về.
    """
    if scenario not in SCENARIO_ORDER:
        raise SimulationError(f"Kịch bản không hợp lệ: {scenario}")
    if network not in NETWORK_ORDER:
        raise SimulationError(f"Profile mạng không hợp lệ: {network}")
    seed = int(seed)
    clean = _clean_overrides(overrides)

    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="wms_live_") as tmp:
        tmp_path = Path(tmp)
        out = tmp_path / "out"
        out.mkdir()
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
        if clean:
            cfg_dir = tmp_path / "configs"
            _write_custom_config(cfg_dir, network, clean)
            cmd.extend(["--config", str(cfg_dir)])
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
        "overrides": clean,
        "custom_inputs": bool(clean),
    }
