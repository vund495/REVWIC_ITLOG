"""Kiểm thử khung S0–S9: hợp đồng artifact, nghẽn tự sinh, tái lập, rò rỉ tương lai."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from wms_sim.run import DEFAULT_CONFIG_DIR, run_pipeline


@pytest.fixture(scope="session")
def run_5g(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("run_1111_5g")
    run_pipeline(
        config_dir=DEFAULT_CONFIG_DIR,
        out_dir=out,
        scenario="11.11",
        network="5G_SA",
        seed=42,
        quiet=True,
    )
    return out


@pytest.fixture(scope="session")
def run_wifi(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("run_1111_wifi")
    run_pipeline(
        config_dir=DEFAULT_CONFIG_DIR,
        out_dir=out,
        scenario="11.11",
        network="WIFI6",
        seed=42,
        quiet=True,
    )
    return out


def test_artifacts_and_contracts(run_5g: Path) -> None:
    expected = {
        "s0_bundle": "json",
        "events": "csv|parquet",
        "ground_truth": "csv|parquet",
        "events_net": "csv|parquet",
        "traffic_budget": "json",
        "traffic_series": "csv|parquet",
        "traffic_summary": "json",
        "zone_state": "csv|parquet",
        "features": "csv|parquet",
        "forecast": "csv|parquet",
        "recommendation": "json",
        "action_log": "csv|parquet",
        "feedback": "csv|parquet",
        "metrics": "json",
        "summary": "md",
        "run_manifest": "json",
    }
    for name, kind in expected.items():
        assert any((run_5g / f"{name}.{ext}").exists() for ext in kind.split("|")), name

    truth = _read(run_5g, "ground_truth")
    assert not truth.duplicated(subset=["tick_min", "zone"]).any()
    assert {"queue_len", "congested", "buffer"} <= set(truth.columns)

    features = _read(run_5g, "features")
    assert not features.duplicated(subset=["tick_min", "zone", "H"]).any()

    forecast = _read(run_5g, "forecast")
    assert set(forecast["model"]) == {"B0", "B1", "B2"}


def test_one_second_freshness_and_traffic_pass_on_5g(run_5g: Path) -> None:
    from wms_sim.core.config import Config

    wh = Config.load(DEFAULT_CONFIG_DIR / "warehouse.yaml")
    assert float(wh.get("sim.telemetry_period_s")) == 1.0
    assert float(wh.get("sim.stale_after_s")) <= 3.0

    state = _read(run_5g, "zone_state")
    assert state["data_age_s"].dropna().quantile(0.95) <= 1.1
    assert state["is_stale"].mean() < 0.05

    traffic = json.loads((run_5g / "traffic_summary.json").read_text(encoding="utf-8"))
    assert traffic["verdict"] == "ĐẠT", traffic["reasons"]
    assert traffic["capacity_mbps_avg"] >= traffic["required_uplink_mbps"]
    assert traffic["video_carry_share"] == 1.0
    assert traffic["realtime_carry_share"] == 1.0
    assert traffic["video_delay_p95_s"] <= 1.0


def test_traffic_budget_and_network_verdicts() -> None:
    from wms_sim.core.config import Config
    from wms_sim.core.traffic import compute_budget, simulate_traffic

    wh = Config.load(DEFAULT_CONFIG_DIR / "warehouse.yaml")
    net = Config.load(DEFAULT_CONFIG_DIR / "network_profiles.yaml")
    budget = compute_budget(wh)

    # Giả định đề bài: 5 cụm × 5 camera × 4 Mbps × overhead 1,10 = 110 Mbps
    assert budget["assumptions"]["clusters"] == 5
    assert budget["assumptions"]["cameras_total"] == 25
    assert budget["per_cluster_camera_mbps"] == 22.0
    assert budget["classes_mbps"]["camera_video"] == 110.0
    assert budget["demand_mbps"]["video_embb"] == 128.5
    assert budget["demand_mbps"]["total"] == 135.2
    assert budget["required_uplink_mbps"] == 169.0

    profiles = net.section("profiles")
    assert {"5G_SA", "5G_NSA", "WIFI6", "4G", "OUTAGE"} <= set(profiles)
    results = {
        name: simulate_traffic(name, profile, budget, wh, 7)[1]
        for name, profile in profiles.items()
    }

    # 5G SA là cấu hình vận hành duy nhất ĐẠT (kể cả kịch bản camera 8 Mbps).
    assert results["5G_SA"]["verdict"] == "ĐẠT", results["5G_SA"]["reasons"]
    assert results["5G_SA"]["meets_high_res"] is True
    assert results["5G_SA"]["capacity_mbps_avg"] == 400.0

    # 4G thiếu băng thông: chỉ nhận ~10% video.
    assert results["4G"]["verdict"] == "KHÔNG ĐẠT"
    assert results["4G"]["video_carry_share"] < 0.2
    assert any("thiếu băng thông" in r for r in results["4G"]["reasons"])

    # 5G NSA không slicing/URLLC + UL 120 Mbps < 169 Mbps cần.
    assert results["5G_NSA"]["verdict"] == "KHÔNG ĐẠT"
    assert results["5G_NSA"]["radio"]["slicing"] is False
    assert any("slicing" in r for r in results["5G_NSA"]["reasons"])

    # Wi-Fi 6 mất cụm: năng lực tụt khi kênh xấu → trễ p95 > 1 s, video rớt > 1%.
    assert results["WIFI6"]["verdict"] == "KHÔNG ĐẠT"
    assert results["WIFI6"]["video_carry_share"] < 0.99
    assert results["WIFI6"]["video_delay_p95_s"] > 1.0

    # Mất kết nối 10 phút làm on-time rớt dưới mức 99%.
    assert results["OUTAGE"]["verdict"] == "KHÔNG ĐẠT"
    assert results["OUTAGE"]["on_time_share"] < 0.99


def test_congestion_arises_only_on_peak(run_5g: Path, tmp_path: Path) -> None:
    peak = _read(run_5g, "ground_truth")
    assert peak["congested"].any(), "cao điểm phải tự sinh nghẽn"

    normal = tmp_path / "normal"
    run_pipeline(
        config_dir=DEFAULT_CONFIG_DIR,
        out_dir=normal,
        scenario="normal",
        network="5G_SA",
        seed=42,
        quiet=True,
    )
    truth = _read(normal, "ground_truth")
    assert not truth["congested"].any(), "ngày thường không nên nghẽn"


def test_same_seed_is_reproducible(run_5g: Path, tmp_path: Path) -> None:
    again = tmp_path / "again"
    run_pipeline(
        config_dir=DEFAULT_CONFIG_DIR,
        out_dir=again,
        scenario="11.11",
        network="5G_SA",
        seed=42,
        quiet=True,
    )
    first = _read(run_5g, "ground_truth")
    second = _read(again, "ground_truth")
    pd.testing.assert_frame_equal(first, second)
    assert _digest(first) == _digest(second)


def test_no_future_leakage(run_5g: Path) -> None:
    features = _read(run_5g, "features")
    state = _read(run_5g, "zone_state")

    suspicious = [c for c in features.columns if any(k in c for k in ("future", "target", "actual"))]
    assert not suspicious

    merged = features.merge(
        state[["tick_min", "zone", "queue_len", "available"]],
        on=["tick_min", "zone"],
        how="left",
    )
    observed = merged[merged["available"] == True]  # noqa: E712
    assert len(observed) > 0
    assert np.allclose(observed["queue_now"], observed["queue_len"])


def test_network_degrades_data_age(run_5g: Path, run_wifi: Path) -> None:
    g5 = json.loads((run_5g / "metrics.json").read_text(encoding="utf-8"))
    wifi = json.loads((run_wifi / "metrics.json").read_text(encoding="utf-8"))
    age_5g = g5["data_quality"]["data_age_p95_s"]
    age_wifi = wifi["data_quality"]["data_age_p95_s"]
    assert age_wifi > age_5g, f"Wi-Fi phải có tuổi dữ liệu p95 cao hơn: {age_wifi} vs {age_5g}"

    stale_5g = g5["data_quality"]["stale_share"]
    stale_wifi = wifi["data_quality"]["stale_share"]
    assert stale_wifi >= stale_5g


def test_learned_model_is_optional(tmp_path: Path) -> None:
    """Không có mô hình thì S5 vẫn chạy bằng B2 công thức; ma trận đặc trưng không NaN."""
    from wms_sim.ml import DESIGN_COLUMNS, design_matrix, load_learned

    assert load_learned(tmp_path) is None, "thư mục rỗng phải trả None"

    frame = pd.DataFrame(
        {
            "zone": ["picking", "picking"],
            "tick_min": [10, 15],
            "H": [15, 15],
            "queue_now": [3.0, 4.0],
            "queue_lag_5m": [2.0, 3.0],
            "queue_lag_15m": [1.0, 2.0],
            "queue_mean_15m": [2.0, 3.0],
            "queue_slope_per_min": [0.1, 0.1],
            "arrival_rate_5m": [5.0, 6.0],
            "staff": [14, 14],
            "capacity_per_min": [10.0, 10.0],
            "buffer": [24, 24],
            "hard_buffer": [240, 240],
            "data_age_s": [5.0, 5.0],
            "is_stale": [False, True],
            "loss_rate_1m": [0.0, 0.0],
        }
    )
    matrix = design_matrix(frame)
    assert list(matrix.columns) == DESIGN_COLUMNS
    assert not matrix.drop(columns=["zone"]).isna().any().any()
    assert matrix["load_ratio_now"].iloc[0] == 3.0 / 24


def test_workload_and_staff_needed_formula() -> None:
    """S6 dùng cùng W = tồn hiện tại + đơn đến × H với alerts; quy đổi phút/giờ đúng."""
    from wms_sim.core.alerts import load_ratio, staff_needed, workload

    queue_now = 10.0
    arrival_per_min = 178.0 / 15.0
    horizon_min = 15.0
    productivity_per_hour = 44.0
    productivity_per_min = productivity_per_hour / 60.0

    assert workload(queue_now, arrival_per_min, horizon_min) == pytest.approx(188.0)
    assert staff_needed(queue_now, arrival_per_min, horizon_min, productivity_per_min) == 18
    assert load_ratio(queue_now, arrival_per_min, 154.0 / 15.0, horizon_min) == pytest.approx(
        188.0 / 154.0
    )


def _read(root: Path, name: str) -> pd.DataFrame:
    parquet = Path(root) / f"{name}.parquet"
    if parquet.exists():
        return pd.read_parquet(parquet)
    return pd.read_csv(Path(root) / f"{name}.csv")


def _digest(frame: pd.DataFrame) -> str:
    return hashlib.md5(frame.to_csv(index=False).encode("utf-8")).hexdigest()
