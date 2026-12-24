"""Kiểm thử phần số liệu đầu vào tuỳ chọn của web app (không cần chạy engine S0–S9)."""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml

from web.components import summary_md_text
from web.sim_runner import (
    CONFIG_DIR,
    CUSTOM_SOURCE,
    DEFAULT_INPUTS,
    INPUT_LABELS,
    NETWORK_UPLINK_DEFAULT,
    ZONE_IDS,
    ZONE_MIN_STAFF,
    SimulationError,
    _clean_overrides,
    _write_custom_config,
    canonical_overrides,
    input_value_text,
)


def _read_yaml(name: str) -> dict:
    return yaml.safe_load((CONFIG_DIR / name).read_text(encoding="utf-8"))


def _digest_configs() -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(CONFIG_DIR.glob("*.yaml"))}


def test_default_inputs_match_original_configs() -> None:
    warehouse = _read_yaml("warehouse.yaml")
    networks = _read_yaml("network_profiles.yaml")

    assert DEFAULT_INPUTS["orders_per_hour"] == warehouse["orders"]["base_per_hour"]["value"]
    for zone in warehouse["zones"]:
        assert DEFAULT_INPUTS[f"staff_{zone['id']}"] == zone["staff"]
        assert ZONE_MIN_STAFF[zone["id"]] == zone["min_staff"]
    assert sum(DEFAULT_INPUTS[f"staff_{zid}"] for zid in ZONE_IDS) == warehouse["staff_pool"]["total"]

    traffic = warehouse["traffic"]
    for key in (
        "clusters",
        "cameras_per_cluster",
        "camera_mbps",
        "agv_count",
        "agv_video_mbps",
        "design_headroom_factor",
    ):
        assert DEFAULT_INPUTS[key] == traffic[key]["value"]

    for name, profile in networks["profiles"].items():
        assert NETWORK_UPLINK_DEFAULT[name] == profile["uplink"]["capacity_mbps"]["value"]
    assert set(INPUT_LABELS) == set(DEFAULT_INPUTS) | {"uplink_capacity_mbps"}


def test_canonical_overrides_orders_and_rounds() -> None:
    raw = {
        "uplink_capacity_mbps": 150,
        "staff_picking": 18.0,
        "orders_per_hour": 220,
        "camera_mbps": 3.50001,
        "agv_count": None,
    }
    assert canonical_overrides(raw) == (
        ("orders_per_hour", 220),
        ("staff_picking", 18),
        ("camera_mbps", 3.5),
        ("uplink_capacity_mbps", 150.0),
    )
    assert canonical_overrides(None) == ()
    with pytest.raises(SimulationError):
        canonical_overrides({"unknown_param": 1})


def test_input_value_text_formats_units() -> None:
    assert input_value_text("orders_per_hour", 1100) == "1,100 đơn/giờ"
    assert input_value_text("staff_picking", 18) == "18 người"
    assert input_value_text("clusters", 6) == "6 cụm"
    assert input_value_text("camera_mbps", 4.0) == "4 Mbps"
    assert input_value_text("agv_video_mbps", 2.0) == "2 Mbps"
    assert input_value_text("design_headroom_factor", 1.25) == "×1,25"
    assert input_value_text("uplink_capacity_mbps", 150.0) == "150 Mbps"


def test_write_custom_config_patches_temp_copy_only(tmp_path: Path) -> None:
    before = _digest_configs()
    orig_warehouse = _read_yaml("warehouse.yaml")
    orig_networks = _read_yaml("network_profiles.yaml")
    orig_policy = (CONFIG_DIR / "policy.yaml").read_bytes()

    overrides = _clean_overrides(
        {
            "orders_per_hour": 220,
            "staff_picking": 18,
            "staff_shipping": 1,  # dưới min_staff gốc (3) → phải clamp min_staff
            "clusters": 6,
            "camera_mbps": 3.5,
            "uplink_capacity_mbps": 150,
        }
    )
    _write_custom_config(tmp_path, "5G_SA", overrides)

    assert {p.name for p in tmp_path.iterdir()} == {"warehouse.yaml", "network_profiles.yaml", "policy.yaml"}
    warehouse = yaml.safe_load((tmp_path / "warehouse.yaml").read_text(encoding="utf-8"))
    networks = yaml.safe_load((tmp_path / "network_profiles.yaml").read_text(encoding="utf-8"))

    orders = warehouse["orders"]["base_per_hour"]
    assert orders["value"] == 220
    assert orders["source"] == CUSTOM_SOURCE
    assert orders["confidence"] == "giả định"
    assert warehouse["orders"]["scenarios"] == orig_warehouse["orders"]["scenarios"]

    orig_zones = {z["id"]: z for z in orig_warehouse["zones"]}
    zones = {z["id"]: z for z in warehouse["zones"]}
    assert zones["receiving"] == orig_zones["receiving"]
    assert zones["picking"] == {**orig_zones["picking"], "staff": 18}
    assert zones["shipping"] == {**orig_zones["shipping"], "staff": 1, "min_staff": 1}
    assert warehouse["staff_pool"]["total"] == sum(z["staff"] for z in warehouse["zones"]) == 43

    assert warehouse["traffic"]["clusters"] == {
        **orig_warehouse["traffic"]["clusters"],
        "value": 6,
        "source": CUSTOM_SOURCE,
        "confidence": "giả định",
    }
    assert warehouse["traffic"]["camera_mbps"]["value"] == 3.5
    assert warehouse["traffic"]["agv_count"] == orig_warehouse["traffic"]["agv_count"]
    assert "6 tham số do người dùng nhập" in warehouse["meta"]["note"]

    uplink = networks["profiles"]["5G_SA"]["uplink"]
    assert uplink["capacity_mbps"] == {
        **orig_networks["profiles"]["5G_SA"]["uplink"]["capacity_mbps"],
        "value": 150,
        "source": CUSTOM_SOURCE,
        "confidence": "giả định",
    }
    assert networks["profiles"]["5G_SA"]["uplink"]["urllc_reserved_mbps"] == (
        orig_networks["profiles"]["5G_SA"]["uplink"]["urllc_reserved_mbps"]
    )
    assert networks["profiles"]["WIFI6"] == orig_networks["profiles"]["WIFI6"]

    assert (tmp_path / "policy.yaml").read_bytes() == orig_policy
    assert _digest_configs() == before  # bản gốc sim/configs/ không bị sửa


@pytest.mark.parametrize(("rated", "expected_bad"), [(100.0, 8), (5.0, 5)])
def test_write_custom_config_clamps_wifi6_bad_capacity(
    tmp_path: Path, rated: float, expected_bad: float
) -> None:
    orig_networks = _read_yaml("network_profiles.yaml")
    _write_custom_config(tmp_path, "WIFI6", _clean_overrides({"uplink_capacity_mbps": rated}))
    networks = yaml.safe_load((tmp_path / "network_profiles.yaml").read_text(encoding="utf-8"))

    uplink = networks["profiles"]["WIFI6"]["uplink"]
    assert uplink["capacity_mbps"]["value"] == rated
    assert uplink["capacity_mbps"]["source"] == CUSTOM_SOURCE
    assert uplink["capacity_bad_mbps"]["value"] == expected_bad
    assert uplink["capacity_bad_mbps"]["confidence"] == "giả định"
    assert uplink["urllc_reserved_mbps"] == orig_networks["profiles"]["WIFI6"]["uplink"]["urllc_reserved_mbps"]
    assert networks["profiles"]["5G_SA"] == orig_networks["profiles"]["5G_SA"]


def test_summary_md_appends_custom_section_only_when_overridden() -> None:
    base = {"summary_md": "## Quyết định\n- ĐẠT\n", "overrides": {}}
    assert summary_md_text(base) == "## Quyết định\n- ĐẠT\n"

    custom = {
        "summary_md": "## Quyết định\n- ĐẠT\n",
        "overrides": {"orders_per_hour": 220, "uplink_capacity_mbps": 150.0},
    }
    text = summary_md_text(custom)
    assert text.startswith("## Quyết định\n- ĐẠT\n")
    section = text[text.index("## Số liệu đầu vào tự nhập") :]
    assert "không phải số đo thực địa" in section
    assert "- Đơn nền mỗi giờ: **220 đơn/giờ**" in section
    assert "- Năng lực uplink: **150 Mbps**" in section
    assert "`sim/configs/` giữ nguyên" in section
