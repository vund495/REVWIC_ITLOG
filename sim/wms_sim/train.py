"""Huấn luyện B2 (LightGBM) và sinh dữ liệu huấn luyện theo quy tắc.

Chạy:
    python -m wms_sim.train                      # dùng ml.* trong configs/policy.yaml
    python -m wms_sim.train --data-only          # chỉ sinh dataset + meta, chưa huấn luyện
    python -m wms_sim.train --reuse              # huấn luyện trên dataset.parquet đã sinh
    python -m wms_sim.train --train-seeds 8-27 --test-seeds 28-37
    python -m wms_sim.train --scenarios 11.11 --networks 5G_SA --train-seeds 8-15

Việc nó làm, theo đúng thứ tự:

1. **Sinh dữ liệu có quy tắc** — với mỗi (kịch bản, mạng, seed) chạy S0–S4 rồi lấy
   `features.parquet` + `ground_truth.parquet`. Không có bước "làm nhiễu" nào: mọi dòng
   sinh ra từ cùng một bộ luật trong `configs/warehouse.yaml` (hồ sơ giờ, cửa sổ cao điểm,
   LogNormal thời gian phục vụ, đệm hữu hạn, hạ tầng mạng). Bộ luật được chụp lại vào
   `dataset_meta.json` kèm hash cấu hình để truy vết.
2. **Gắn nhãn** `y_queue = q(t+H)` và `y_congested` từ chân lý mô phỏng.
3. **Chia theo seed** — train và test không dùng chung seed, nên test là "ngày chưa thấy".
4. **Huấn luyện** LightGBM trên phần dư `y − B1` và một mô hình phân loại nghẽn.
5. **Đánh giá** trên seed test: B0, B1, B2 công thức, B2 LightGBM — cùng một bảng.

Kết quả:
    sim/data/dataset.parquet        dữ liệu huấn luyện đã gắn nhãn
    sim/data/dataset_meta.json      quy tắc sinh + hash cấu hình + số dòng
    sim/data/generation_examples.md ví dụ chi tiết cách sinh (cũng in ra khi chạy)
    sim/data/report.md / report.json  bảng so sánh trên seed test
    sim/models/b2_lightgbm.txt(.clf) mô hình S5 sẽ tự nạp
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from .core import baselines
from .core.config import Config, unwrap
from .core.traffic import compute_budget, simulate_traffic
from .ml import (
    CATEGORICAL_COLUMNS,
    CLASSIFIER_FILE,
    DESIGN_COLUMNS,
    META_FILE,
    REGRESSOR_FILE,
    design_matrix,
)
from .run import DEFAULT_CONFIG_DIR, run_pipeline

SIM_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = SIM_ROOT / "data"
DEFAULT_MODEL_DIR = SIM_ROOT / "models"
PHASES_FOR_DATA = ["S0", "S1", "S2", "S3", "S4"]


# ---------------------------------------------------------------- dữ liệu
def parse_seeds(text: str | list[int]) -> list[int]:
    """`"8-27"` → [8..27]; `"8,10,12"` và `"8-10,20"` cũng nhận."""
    if isinstance(text, list):
        return [int(x) for x in text]
    seeds: list[int] = []
    for chunk in str(text).split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "-" in chunk:
            lo, hi = chunk.split("-", 1)
            seeds.extend(range(int(lo), int(hi) + 1))
        else:
            seeds.append(int(chunk))
    return sorted(set(seeds))


def build_dataset(
    seeds: list[int],
    scenarios: list[str],
    networks: list[str],
    config_dir: Path,
    verbose: bool = True,
    capture: dict | None = None,
) -> pd.DataFrame:
    """Chạy S0–S4 cho từng tổ hợp rồi gắn nhãn tương lai. Không có ngẫu nhiên ngoài seed.

    ``capture`` (tuỳ chọn): nếu truyền dict rỗng, giữ lại artifact mẫu của lần chạy
    đầu tiên (events_net, zone_state, features, ground_truth, traffic_*) để in ví dụ.
    """
    frames: list[pd.DataFrame] = []
    total = len(seeds) * len(scenarios) * len(networks)
    done = 0
    for scenario in scenarios:
        for network in networks:
            for seed in seeds:
                frame = _one_run(
                    scenario, network, seed, config_dir, capture=capture
                )
                frames.append(frame)
                done += 1
                if verbose and (done % 10 == 0 or done == total):
                    print(f"  · {done}/{total} lần chạy ({len(frames[-1])} dòng/lần)")
    return pd.concat(frames, ignore_index=True)


def _one_run(
    scenario: str,
    network: str,
    seed: int,
    config_dir: Path,
    capture: dict | None = None,
) -> pd.DataFrame:
    tmp = Path(tempfile.mkdtemp(prefix="wms-train-"))
    try:
        ctx = run_pipeline(
            config_dir=config_dir,
            out_dir=tmp,
            scenario=scenario,
            network=network,
            seed=seed,
            only=PHASES_FOR_DATA,
            quiet=True,
        )
        feats = ctx.store.read_df("features")
        truth = ctx.store.read_df("ground_truth")
        # Ưu tiên lấy ví dụ từ nhánh 11.11 / 5G_SA (có cao điểm, có nghẽn) nếu có;
        # nếu không thì lấy lần chạy đầu tiên.
        prefer = capture is not None and (
            "events_net" not in capture
            or (
                scenario == "11.11"
                and network == "5G_SA"
                and (capture.get("scenario"), capture.get("network")) != ("11.11", "5G_SA")
            )
        )
        if prefer:
            capture.clear()
            capture.update(
                {
                    "scenario": scenario,
                    "network": network,
                    "seed": int(seed),
                    "events_net": ctx.store.read_df("events_net"),
                    "zone_state": ctx.store.read_df("zone_state"),
                    "features": feats.copy(),
                    "ground_truth": truth.copy(),
                    "traffic_summary": ctx.store.read_json("traffic_summary"),
                    "traffic_budget": ctx.store.read_json("traffic_budget"),
                }
            )
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    labels = (
        truth[["tick_min", "zone", "queue_len", "congested"]]
        .rename(
            columns={
                "tick_min": "tick_future",
                "queue_len": "y_queue",
                "congested": "y_congested",
            }
        )
    )
    feats = feats.assign(tick_future=feats["tick_min"] + feats["H"])
    merged = feats.merge(labels, on=["tick_future", "zone"], how="inner")
    merged = merged.drop(columns=["tick_future"])
    merged["scenario"] = scenario
    merged["network"] = network
    merged["seed"] = int(seed)
    return merged


# ---------------------------------------------------------------- huấn luyện
def fit_models(
    train: pd.DataFrame, params: dict, zones: list[str]
) -> tuple[object, object]:
    """Huấn luyện hai mô hình: hồi quy phần dư `y − B1` và phân loại nghẽn."""
    import lightgbm as lgb

    x_train = design_matrix(train, zones)
    residual = train["y_queue"].to_numpy(float) - train["b1"].to_numpy(float)
    congested = train["y_congested"].astype(int).to_numpy()

    common = dict(
        n_estimators=int(params.get("n_estimators", 400)),
        learning_rate=float(params.get("learning_rate", 0.05)),
        num_leaves=int(params.get("num_leaves", 31)),
        min_child_samples=int(params.get("min_data_in_leaf", 40)),
        colsample_bytree=float(params.get("feature_fraction", 0.9)),
        subsample=float(params.get("bagging_fraction", 0.9)),
        subsample_freq=int(params.get("bagging_freq", 1)),
        random_state=int(params.get("seed", 2026)),
        n_jobs=int(params.get("num_threads", 4)),
        verbose=-1,
    )

    regressor = lgb.LGBMRegressor(objective="regression_l1", **common)
    regressor.fit(x_train, residual, categorical_feature=CATEGORICAL_COLUMNS)

    classifier = lgb.LGBMClassifier(objective="binary", **common)
    classifier.fit(x_train, congested, categorical_feature=CATEGORICAL_COLUMNS)
    return regressor, classifier


def evaluate(
    test: pd.DataFrame, regressor, classifier, tau: float, zones: list[str]
) -> dict:
    """So bốn mức trên cùng seed test: B0, B1, B2 công thức, B2 LightGBM."""
    x_test = design_matrix(test, zones)
    frame = test.copy()
    frame["pred_ml"] = np.clip(
        frame["b1"].to_numpy(float) + regressor.predict(x_test),
        0.0,
        frame["hard_buffer"].to_numpy(float),
    )
    frame["p_ml"] = classifier.predict_proba(x_test)[:, 1]

    per_horizon: dict[str, dict[str, dict]] = {}
    for horizon, part in frame.groupby("H", sort=True):
        y = part["y_queue"].to_numpy(float)
        y_cls = part["y_congested"].astype(bool).to_numpy()
        entry = {
            "B0": _regression(part["b0"].to_numpy(float), y),
            "B1": _regression(part["b1"].to_numpy(float), y),
            "B2_formula": _regression(part["b2_formula"].to_numpy(float), y),
            "B2_lightgbm": _regression(part["pred_ml"].to_numpy(float), y),
        }
        entry["B2_formula"].update(_classification(part["p_formula"].to_numpy(float), y_cls, tau))
        entry["B2_lightgbm"].update(_classification(part["p_ml"].to_numpy(float), y_cls, tau))
        per_horizon[str(int(horizon))] = entry
    return per_horizon


def _regression(pred: np.ndarray, y: np.ndarray) -> dict:
    err = pred - y
    return {
        "n": int(len(y)),
        "mae": float(np.mean(np.abs(err))),
        "rmse": float(np.sqrt(np.mean(err**2))),
    }


def _classification(prob: np.ndarray, y: np.ndarray, tau: float) -> dict:
    pred = prob >= tau
    tp = int(np.sum(pred & y))
    fp = int(np.sum(pred & ~y))
    fn = int(np.sum(~pred & y))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "pr_auc": _average_precision(y, prob),
        "alerts": int(pred.sum()),
    }


def _average_precision(y: np.ndarray, prob: np.ndarray) -> float | None:
    if len(np.unique(y)) < 2:
        return None
    try:
        from sklearn.metrics import average_precision_score

        return float(average_precision_score(y, prob))
    except ImportError:  # pragma: no cover
        return None


# ---------------------------------------------------------------- IO
def _config_hash(config_dir: Path) -> str:
    digest = hashlib.sha1()
    for name in ("warehouse.yaml", "network_profiles.yaml", "policy.yaml"):
        path = config_dir / name
        if path.exists():
            digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


def _rules_snapshot(warehouse: Config) -> dict:
    """Chụp lại đúng bộ luật sinh dữ liệu để người đọc truy được vì sao có các dòng này."""
    scenarios = warehouse.section("orders.scenarios")
    return {
        "day_minutes": int(warehouse.get("sim.day_minutes", 0)),
        "start_clock": str(warehouse.get("sim.start_clock", "08:00")),
        "tick_minutes": int(warehouse.get("sim.tick_minutes", 0)),
        "telemetry_period_s": float(warehouse.get("sim.telemetry_period_s", 5)),
        "stale_after_s": float(warehouse.get("sim.stale_after_s", 30)),
        "horizons_min": [int(h) for h in warehouse.get("sim.horizons_min")],
        "hard_buffer_factor": float(warehouse.get("sim.hard_buffer_factor", 1.0)),
        "service_sigma": float(warehouse.get("sim.service_sigma", 0.0)),
        "base_per_hour": float(unwrap(warehouse.get("orders.base_per_hour"))),
        "peak_windows_min": warehouse.get("orders.peak_windows_min"),
        "peak_ramp_min": int(warehouse.get("orders.peak_ramp_min", 0)),
        "traffic_budget": compute_budget(warehouse),
        "scenarios": {
            name: {"peak_multiplier": float(cfg["peak_multiplier"])}
            for name, cfg in scenarios.items()
        },
        "zones": [
            {
                "id": z["id"],
                "staff": int(z["staff"]),
                "stations": int(z["stations"]),
                "buffer": int(z["stations"]) * int(z["buffer_per_station"]),
                "units_per_staff_hour": float(unwrap(z["units_per_staff_hour"])),
            }
            for z in warehouse.section("zones")
        ],
    }


def _report_markdown(meta: dict, per_horizon: dict) -> str:
    lines = [
        "# Huấn luyện B2 — LightGBM trên phần dư",
        "",
        f"- Train seed: {meta['train_seeds']} · test seed: {meta['test_seeds']} (không trùng nhau)",
        f"- Kịch bản: {', '.join(meta['scenarios'])} · mạng: {', '.join(meta['networks'])}",
        f"- Dòng train / test: {meta['rows_train']:,} / {meta['rows_test']:,}",
        f"- Hash cấu hình: `{meta['config_hash']}`",
        "",
        "## Sai số hàng chờ trên seed test",
        "",
        "| H (′) | B0 MAE | B1 MAE | B2 công thức | B2 LightGBM | Giảm so B1 |",
        "|---|---|---|---|---|---|",
    ]
    for horizon, entry in per_horizon.items():
        b0 = entry["B0"]["mae"]
        b1 = entry["B1"]["mae"]
        f2 = entry["B2_formula"]["mae"]
        ml = entry["B2_lightgbm"]["mae"]
        gain = (b1 - ml) / b1 * 100 if b1 else 0.0
        lines.append(
            f"| {horizon} | {b0:.2f} | {b1:.2f} | {f2:.2f} | **{ml:.2f}** | {gain:+.1f}% |"
        )

    lines += [
        "",
        "## Phân loại nghẽn trên seed test (ngưỡng 0,60)",
        "",
        "| H (′) | Mức | F1 | PR-AUC |",
        "|---|---|---|---|",
    ]
    for horizon, entry in per_horizon.items():
        for name in ("B2_formula", "B2_lightgbm"):
            m = entry[name]
            pr = "—" if m["pr_auc"] is None else f"{m['pr_auc']:.2f}"
            label = "công thức" if name == "B2_formula" else "LightGBM"
            lines.append(f"| {horizon} | {label} | {m['f1']:.2f} | {pr} |")

    lines += [
        "",
        "## Cách đọc",
        "",
        "- Test là **seed chưa dùng để train**, nên chênh lệch phản ánh khả năng ngoại suy,",
        "  không phải học thuộc.",
        "- B2 LightGBM giữ B1 làm xương sống và chỉ học phần dư; nó không thể tệ hơn B1 nhiều",
        "  trừ khi phần dư bị học sai ở vùng hiếm.",
        "- Số này là mô phỏng. Muốn có ý nghĩa thực địa phải thay `features` bằng log kho thật.",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(description="Huấn luyện B2 (LightGBM) cho Smart WMS 5G")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG_DIR))
    ap.add_argument("--data", default=str(DEFAULT_DATA_DIR), help="thư mục ghi dataset")
    ap.add_argument("--models", default=str(DEFAULT_MODEL_DIR), help="thư mục ghi mô hình")
    ap.add_argument("--train-seeds", default=None, help='ví dụ "8-27" (mặc định: ml.train_seeds)')
    ap.add_argument("--test-seeds", default=None, help='ví dụ "28-37" (mặc định: ml.test_seeds)')
    ap.add_argument("--scenarios", default=None, help="phân tách bằng dấu phẩy")
    ap.add_argument("--networks", default=None, help="phân tách bằng dấu phẩy")
    ap.add_argument("--reuse", action="store_true", help="dùng lại dataset.parquet đã có")
    ap.add_argument(
        "--data-only",
        action="store_true",
        help="chỉ sinh dữ liệu (và ghi dataset/meta) rồi dừng, chưa huấn luyện",
    )
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    config_dir = Path(args.config)
    policy = Config.load(config_dir / "policy.yaml")
    warehouse = Config.load(config_dir / "warehouse.yaml")
    ml_cfg = policy.section("ml")

    scenarios = _as_list(args.scenarios) or list(ml_cfg.get("scenarios") or ["11.11"])
    networks = _as_list(args.networks) or list(ml_cfg.get("networks") or ["5G_SA"])
    train_seeds = parse_seeds(args.train_seeds or ml_cfg.get("train_seeds", "8-27"))
    test_seeds = parse_seeds(args.test_seeds or ml_cfg.get("test_seeds", "28-37"))
    overlap = set(train_seeds) & set(test_seeds)
    if overlap:
        raise SystemExit(f"seed train và test trùng nhau: {sorted(overlap)}")

    data_dir = Path(args.data)
    model_dir = Path(args.models)
    data_dir.mkdir(parents=True, exist_ok=True)
    model_dir.mkdir(parents=True, exist_ok=True)

    rules = _rules_snapshot(warehouse)
    config_hash = _config_hash(config_dir)
    dataset_path = data_dir / "dataset.parquet"

    if args.reuse and dataset_path.exists():
        print(f"↺ Dùng lại {dataset_path}")
        dataset = pd.read_parquet(dataset_path)
    else:
        runs_train = len(train_seeds) * len(scenarios) * len(networks)
        runs_test = len(test_seeds) * len(scenarios) * len(networks)
        print(
            f"▶ Sinh dữ liệu: {len(train_seeds)} seed train + {len(test_seeds)} seed test "
            f"× {len(scenarios)} kịch bản × {len(networks)} mạng = {runs_train + runs_test} lần chạy"
        )
        capture: dict = {}
        train_raw = build_dataset(
            train_seeds, scenarios, networks, config_dir, verbose=not args.quiet, capture=capture
        )
        test_raw = build_dataset(test_seeds, scenarios, networks, config_dir, verbose=not args.quiet)
        dataset = pd.concat([train_raw, test_raw], ignore_index=True)
        dataset["split"] = np.where(dataset["seed"].isin(train_seeds), "train", "test")
        captured = capture
    if args.reuse and dataset_path.exists():
        captured = {}

    if "split" not in dataset.columns:
        dataset["split"] = np.where(dataset["seed"].isin(train_seeds), "train", "test")

    # Mức nền dùng chung với S5 (cùng công thức, cùng hằng số).
    forecast_cfg = policy.section("forecast")
    halflife = float(forecast_cfg.get("b2_halflife_min", 2.0))
    unc = float(forecast_cfg.get("uncertainty_base", 0.20))
    dataset["b0"] = baselines.b0_hold(
        dataset["queue_now"].to_numpy(float), dataset["hard_buffer"].to_numpy(float)
    )
    dataset["b1"] = baselines.b1_liquid(
        dataset["queue_now"].to_numpy(float),
        dataset["arrival_rate_5m"].to_numpy(float),
        dataset["capacity_per_min"].to_numpy(float),
        dataset["H"].to_numpy(float),
        dataset["hard_buffer"].to_numpy(float),
    )
    dataset["b2_formula"] = baselines.blend(
        dataset["b0"].to_numpy(float),
        dataset["b1"].to_numpy(float),
        baselines.reliability(dataset["data_age_s"].to_numpy(float), halflife),
    )
    dataset["p_formula"] = baselines.congestion_prob(
        dataset["b2_formula"].to_numpy(float),
        dataset["buffer"].to_numpy(float),
        unc,
        dataset["H"].to_numpy(float),
        baselines.reliability(dataset["data_age_s"].to_numpy(float), halflife),
    )

    examples_text = ""
    if not args.reuse:
        examples_text = format_generation_examples(dataset, captured, config_dir)
        (data_dir / "generation_examples.md").write_text(examples_text, encoding="utf-8")
        if not args.quiet:
            print("\n" + examples_text)

    if not (args.reuse and dataset_path.exists()):
        _write_dataset(dataset, data_dir, dataset_path, rules, config_hash, train_seeds, test_seeds)

    if args.data_only:
        counts = dataset["split"].value_counts().to_dict()
        print(
            f"■ Dữ liệu đã sinh: {len(dataset):,} dòng "
            f"(train {counts.get('train', 0):,} / test {counts.get('test', 0):,})"
        )
        print(f"  Train seed: {_compact(train_seeds)} · test seed: {_compact(test_seeds)}")
        print(f"  Kịch bản: {scenarios} · mạng: {networks} · hash cấu hình: {config_hash}")
        print(f"  → {dataset_path}")
        print(f"  → ví dụ chi tiết: {data_dir / 'generation_examples.md'}")
        print("  Chưa huấn luyện (--data-only). Bước tiếp theo: python -m wms_sim.train --reuse")
        return 0

    train = dataset[dataset["split"] == "train"]
    test = dataset[dataset["split"] == "test"]
    if train.empty or test.empty:
        raise SystemExit("Dataset thiếu phần train hoặc test — kiểm tra lại khoảng seed")

    zones = [z["id"] for z in warehouse.section("zones")]
    params = dict(ml_cfg.get("lightgbm") or {})
    print(f"▶ Huấn luyện LightGBM trên {len(train):,} dòng ({params.get('n_estimators', 400)} cây)")
    regressor, classifier = fit_models(train, params, zones)

    tau = float(unwrap(policy.get("forecast.alert_threshold")))
    per_horizon = evaluate(test, regressor, classifier, tau, zones)

    trained_at = dt.datetime.now().isoformat(timespec="seconds")
    meta = {
        "version": 1,
        "trained_at": trained_at,
        "train_seeds": _compact(train_seeds),
        "test_seeds": _compact(test_seeds),
        "scenarios": scenarios,
        "networks": networks,
        "rows_train": int(len(train)),
        "rows_test": int(len(test)),
        "zones": zones,
        "features": DESIGN_COLUMNS,
        "categorical": CATEGORICAL_COLUMNS,
        "params": params,
        "metrics_test": per_horizon,
        "config_hash": config_hash,
        "halflife_min": halflife,
        "uncertainty_base": unc,
    }

    regressor.booster_.save_model(str(model_dir / REGRESSOR_FILE))
    classifier.booster_.save_model(str(model_dir / CLASSIFIER_FILE))
    (model_dir / META_FILE).write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    report = _report_markdown(meta, per_horizon)
    (data_dir / "report.md").write_text(report, encoding="utf-8")
    (data_dir / "report.json").write_text(
        json.dumps({"meta": meta, "per_horizon": per_horizon}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    if not args.quiet:
        print(report)
        print(f"→ mô hình: {model_dir}")
        print(f"→ dữ liệu + báo cáo: {data_dir}")
    return 0


# ---------------------------------------------------------------- ví dụ sinh dữ liệu
def format_generation_examples(
    dataset: pd.DataFrame, capture: dict, config_dir: Path
) -> str:
    """Soạn phần giải thích + ví dụ cụ thể in ra lúc sinh dữ liệu."""
    wh = Config.load(Path(config_dir) / "warehouse.yaml")
    policy = Config.load(Path(config_dir) / "policy.yaml")
    budget = capture.get("traffic_budget") or compute_budget(wh)
    a = budget["assumptions"]
    cls = budget["classes_mbps"]
    dem = budget["demand_mbps"]
    sens = budget["sensitivity_high_res"]
    storage = budget["storage_raw_tb_per_day"]

    sc = capture.get("scenario", "11.11")
    nw = capture.get("network", "5G_SA")
    seed = int(capture.get("seed", int(dataset["seed"].iloc[0]) if len(dataset) else 0))
    lines: list[str] = []
    add = lines.append

    add("=" * 84)
    add("VÍ DỤ DỮ LIỆU ĐƯỢC SINH NHƯ THẾ NÀO — in lúc sinh data")
    add("=" * 84)
    add(
        f"Mẫu trích từ lần chạy đầu: kịch bản={sc} · mạng={nw} · seed={seed}. "
        "Luật gốc nằm ở configs/*.yaml."
    )

    # 1. Ngân sách băng thông
    add("")
    add("1) NGÂN SÁCH BĂNG THÔNG CHIỀU LÊN — cộng từ configs/warehouse.yaml → traffic.*")
    add(
        f"   • {a['clusters']} cụm × {a['cameras_per_cluster']} camera = {a['cameras_total']} camera; "
        f"mỗi camera {a['camera_mbps']:.1f} Mbps × overhead {a['camera_overhead_factor']:.2f} "
        f"→ 1 cụm = {budget['per_cluster_camera_mbps']:.1f} Mbps, tất cả camera = {cls['camera_video']:.1f} Mbps"
    )
    add(
        f"   • AGV: {a['agv_count']} xe × ({a['agv_ctrl_mbps_each']:.1f} điều khiển + "
        f"{a['agv_video_mbps_each']:.1f} video) = {cls['agv_control']:.1f} + {cls['agv_video']:.1f} Mbps"
    )
    add(
        f"   • AI metadata: {a['cameras_total']} × {a['ai_metadata_mbps_per_camera']:.2f} = {cls['ai_metadata']:.1f} Mbps"
    )
    add(
        f"   • Telemetry khu: {a['clusters']} × {a['zone_telemetry_mbps_per_cluster']:.2f} = {cls['zone_telemetry']:.1f} Mbps; "
        f"PDA/cảm biến: {a['other_endpoints']} × {a['other_mbps_each']:.2f} = {cls['other_endpoints']:.1f} Mbps"
    )
    add(
        f"   → Video/eMBB = {dem['video_embb']:.1f} Mbps; realtime/URLLC = {dem['realtime_urllc']:.1f} Mbps; "
        f"tổng = {dem['total']:.1f} Mbps"
    )
    add(
        f"   → Có dự phòng ×{a['design_headroom_factor']:.2f}: cần {budget['required_uplink_mbps']:.1f} Mbps chiều lên"
    )
    add(
        f"   → Kịch bản cao (camera {sens['camera_mbps']:.0f} Mbps): tổng {sens['total_demand_mbps']:.1f} Mbps, "
        f"cần {sens['required_uplink_mbps']:.1f} Mbps; lưu trữ thô {storage['baseline']:.2f} → {storage['high_res']:.2f} TB/ngày"
    )

    # 2. Mô phỏng băng thông từng profile
    add("")
    add("2) MÔ PHỎNG BĂNG THÔNG TỪNG PROFILE (core/traffic.py, mỗi giây 08:00–20:00 = 43.200 giây)")
    add(
        f"   Luật: mỗi giây đưa vào {dem['video_embb']:.1f} Mbps video + {dem['realtime_urllc']:.1f} Mbps realtime; "
        "realtime phục vụ trước (dành riêng 30 Mbps nếu slicing); video xếp hàng, quá deadline 1 s thì bỏ."
    )
    rows = []
    summaries: dict[str, dict] = {}
    profiles = Config.load(Path(config_dir) / "network_profiles.yaml").section("profiles")
    for name, profile in profiles.items():
        _, summ = simulate_traffic(name, profile, budget, wh, seed)
        summaries[name] = summ
        rows.append(
            {
                "mạng": name,
                "năng_lực_TB_Mbps": round(summ["capacity_mbps_avg"], 1),
                "video_nhận_%": round(100 * summ["video_carry_share"], 1),
                "realtime_nhận_%": round(100 * summ["realtime_carry_share"], 1),
                "on_time_1s_%": round(100 * summ["on_time_share"], 1),
                "trễ_video_p95_s": round(summ["video_delay_p95_s"], 3),
                "kết_luận": summ["verdict"],
            }
        )
    add(pd.DataFrame(rows).to_string(index=False))
    for name, summ in summaries.items():
        if summ["reasons"]:
            add(f"   • {name}: " + "; ".join(summ["reasons"]))
    add("   Ví dụ giây cụ thể:")
    for name, summ in summaries.items():
        ex = summ["examples"]
        chosen = ex["at_start"] if name == "5G_SA" else ex["worst_video_drop"]
        add(
            f"   • {name:7s} @ {chosen['clock']} (giây {chosen['second']}): năng lực {chosen['capacity_mbps']:.1f} Mbps "
            f"→ realtime nhận {chosen['rt_served_mbps']:.1f}, video nhận {chosen['vid_served_mbps']:.1f}, "
            f"bỏ {chosen['vid_dropped_mbps']:.1f} Mbps, tồn {chosen['vid_backlog_mb']:.1f} Mb, "
            f"trễ {chosen['vid_delay_s']:.2f} s"
        )
    c = budget["classes_mbps"]
    add(
        f"   Ví dụ tính tay (giây 1 của 4G, năng lực 20 Mbps): realtime = {dem['realtime_urllc']:.1f} Mbps (đủ), "
        f"còn lại cho video = 20 − {dem['realtime_urllc']:.1f} = 13.3 Mbps; video cần {dem['video_embb']:.1f} "
        f"→ thiếu {dem['video_embb'] - 13.3:.1f} Mbps/thu được 13.3 Mbps."
    )

    # 3. events_net
    ev = capture.get("events_net")
    if ev is not None and len(ev):
        add("")
        add("3) SỰ KIỆN S1 → S2 (`events_net`): ts_arrive = ts_emit + delay_ms/1000; nếu dropped thì ts_arrive rỗng")
        cols = [
            col
            for col in (
                "event_id",
                "ts_emit_s",
                "type",
                "zone",
                "priority",
                "ts_arrive_s",
                "delay_ms",
                "dropped",
            )
            if col in ev.columns
        ]
        first = ev.head(2)
        zs = ev[(ev["type"] == "zone_state") & (ev["ts_emit_s"].between(179.0, 180.0))]
        sample = pd.concat([first, zs.head(2)], ignore_index=True)[cols]
        add(sample.to_string(index=False))
        add(
            "   Giải thích: S1 ghi zone_state mỗi 1 s/lần (telemetry_period_s=1); S2 cộng trễ LogNormal "
            "và mất gói theo profile; cột delay_ms = độ trễ mạng, dropped = gói bị mất."
        )

    # 4. zone_state
    state = capture.get("zone_state")
    if state is not None and len(state):
        add("")
        add("4) TRẠNG THÁI THU NHẬN S3 (`zone_state`): data_age_s = tick_min×60 − ts_emit_s của bản ghi mới nhất đã tới")
        ticks_avail = sorted(state["tick_min"].unique().tolist())
        tick = 180 if 180 in ticks_avail else ticks_avail[min(5, len(ticks_avail) - 1)]
        sub = state[(state["tick_min"] == tick) & (state["zone"].isin(["receiving", "picking"]))]
        if sub.empty:
            sub = state[state["tick_min"] == tick].head(2)
        cols = [
            col
            for col in (
                "tick_min",
                "zone",
                "queue_len",
                "staff",
                "capacity_per_min",
                "data_age_s",
                "is_stale",
                "loss_rate_1m",
                "n_events",
            )
            if col in sub.columns
        ]
        add(sub[cols].head(2).to_string(index=False))
        add(
            f"   Giải thích: tick {tick}′ = giây {tick * 60}; tuổi dữ liệu = thời điểm tick − lúc sự kiện được phát; "
            f"is_stale = (data_age_s > {wh.get('sim.stale_after_s')} s). Đây là 5G_SA nên tuổi p95 ≈ 1 s."
        )

    # 5. features
    feats = capture.get("features")
    if feats is not None and len(feats):
        add("")
        add("5) ĐẶC TRƯNG S4 (`features`): chỉ dùng dữ liệu đã tới ở thời điểm tick, không có cột tương lai")
        sub = feats[
            (feats["tick_min"] == 180)
            & (feats["zone"] == "picking")
            & (feats["H"].isin([15, 60]))
        ]
        if sub.empty:
            sub = feats.head(2)
        cols = [
            col
            for col in (
                "tick_min",
                "zone",
                "H",
                "queue_now",
                "queue_lag_5m",
                "queue_mean_15m",
                "arrival_rate_5m",
                "capacity_per_min",
                "data_age_s",
                "is_stale",
                "loss_rate_1m",
            )
            if col in sub.columns
        ]
        add(sub[cols].round(3).to_string(index=False))
        add(
            "   Giải thích: queue_now = queue_len lúc tick; queue_lag_5m = cùng khu 5′ trước; "
            "arrival_rate_5m = max(0, (queue_now − queue_lag_5m)/5 + served_5m); "
            "capacity_per_min = staff × units_per_staff_hour / 60; data_age_s/is_stale lấy từ S3."
        )

    # 6. dataset + nhãn
    add("")
    add("6) DÒNG DỮ LIỆU HUẤN LUYỆN (`dataset`) VÀ CÁCH GẮN NHÃN")
    base = dataset[
        (dataset["scenario"] == sc)
        & (dataset["network"] == nw)
        & (dataset["seed"] == seed)
        & (dataset["tick_min"] == 180)
        & (dataset["zone"] == "picking")
        & (dataset["H"] == 15)
    ]
    row = base.iloc[0] if len(base) else dataset.iloc[0]
    tick, zone, H = int(row["tick_min"]), str(row["zone"]), int(row["H"])
    q = float(row["queue_now"])
    arr = float(row["arrival_rate_5m"])
    cap = float(row["capacity_per_min"])
    hard = float(row["hard_buffer"])
    age = float(row["data_age_s"])
    halflife = float(unwrap(policy.get("forecast.b2_halflife_min")))
    rate = float(np.clip(arr - cap, -2.0 * cap, 2.0 * cap))
    b1_calc = float(np.clip(q + rate * H, 0.0, hard))
    rel = float(np.exp(-np.log(2.0) * age / (halflife * 60.0)))
    b2_calc = rel * b1_calc + (1.0 - rel) * min(q, hard)

    sample = dataset[
        (dataset["seed"] == seed)
        & (dataset["scenario"] == sc)
        & (dataset["network"] == nw)
        & (dataset["tick_min"] == tick)
        & (dataset["zone"] == zone)
        & (dataset["H"].isin([10, 15, 30]))
    ]
    if sample.empty:
        sample = dataset.head(3)
    show_cols = [
        col
        for col in (
            "seed",
            "scenario",
            "network",
            "tick_min",
            "zone",
            "H",
            "queue_now",
            "data_age_s",
            "arrival_rate_5m",
            "capacity_per_min",
            "y_queue",
            "y_congested",
            "b0",
            "b1",
            "b2_formula",
            "split",
        )
        if col in sample.columns
    ]
    add(sample[show_cols].round(3).to_string(index=False))

    add(
        f"   Ví dụ một dòng: seed={seed}, {sc}/{nw}, tick_min={tick}, zone={zone}, H={H}′"
    )
    add(f"   • queue_now = {q:.1f} ← hàng chờ tại tick {tick}; data_age_s = {age:.2f} s")
    add(
        f"   • B0 = min(queue_now, hard_buffer) = min({q:.1f}, {hard:.0f}) = {min(q, hard):.2f}"
    )
    add(
        f"   • λ̂ − μ = {arr:.2f} − {cap:.2f} = {arr - cap:.2f}/phút, kẹp ±2μ → {rate:.2f}/phút; "
        f"B1 = clamp({q:.1f} + ({rate:.2f})×{H}, 0, {hard:.0f}) = {b1_calc:.2f}"
    )
    add(
        f"   • rel = 2^(−{age:.2f}/({halflife:.0f}×60)) = {rel:.4f}; "
        f"B2 công thức = rel×B1 + (1−rel)×B0 = {b2_calc:.2f}"
    )
    gt = capture.get("ground_truth")
    if gt is not None:
        fut = gt[(gt["tick_min"] == tick + H) & (gt["zone"] == zone)]
        if len(fut):
            frow = fut.iloc[0]
            buf_val = float(frow.get("buffer", row.get("buffer", np.nan)))
            add(
                f"   • Nhãn lấy từ ground_truth tại tick {tick + H}′ (= {tick}+{H}): "
                f"queue_len = {float(frow['queue_len']):.2f} → y_queue = {float(frow['queue_len']):.2f}; "
                f"y_congested = (queue_len ≥ buffer={buf_val:.0f}) = {bool(frow['congested'])}"
            )
        else:
            add(f"   • Nhãn y_queue/y_congested lấy từ ground_truth tại tick {tick + H}′ (không có dòng mẫu).")
    add(
        "   • Sau khi gắn nhãn: b0/b1/b2_formula/p_formula được tính lại bằng core/baselines.py "
        "(B2 công thức = trộn B1/B0 theo rel)."
    )

    add("")
    add("7) TÓM TẮT CÁCH SINH: S0 kiểm nguồn tham số → S1 SimPy sinh đơn + zone_state 1 s/lần")
    add(
        "   → S2 thêm trễ/mất gói theo profile + mô phỏng băng thông từng giây (traffic_*) "
        "→ S3 gom tick 5′ tính data_age_s/is_stale → S4 tạo đặc trưng không rò rỉ tương lai"
    )
    add("   → gắn nhãn y_queue/y_congested tại tick+H từ ground_truth.")
    add("=" * 84)
    return "\n".join(lines)


def _write_dataset(
    dataset: pd.DataFrame,
    data_dir: Path,
    path: Path,
    rules: dict,
    config_hash: str,
    train_seeds: list[int],
    test_seeds: list[int],
) -> None:
    dataset.to_parquet(path, index=False)
    dataset.head(5000).to_csv(data_dir / "dataset_sample.csv", index=False, encoding="utf-8-sig")
    meta = {
        "rows": int(len(dataset)),
        "columns": list(dataset.columns),
        "splits": dataset["split"].value_counts().to_dict(),
        "train_seeds": _compact(train_seeds),
        "test_seeds": _compact(test_seeds),
        "seeds": sorted(int(s) for s in dataset["seed"].unique()),
        "scenarios": sorted(dataset["scenario"].unique().tolist()),
        "networks": sorted(dataset["network"].unique().tolist()),
        "config_hash": config_hash,
        "rules": rules,
        "note": (
            "Mọi dòng sinh từ cùng một bộ luật trong configs/warehouse.yaml; "
            "không có nhiễu nhân tạo ngoài seed của mô phỏng."
        ),
    }
    (data_dir / "dataset_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"  → {path} ({len(dataset):,} dòng)")


def _as_list(text: str | None) -> list[str] | None:
    if not text:
        return None
    return [part.strip() for part in str(text).split(",") if part.strip()]


def _compact(seeds: list[int]) -> str:
    """[8,9,10,12] → '8-10,12' để meta đọc được bằng mắt."""
    seeds = sorted(seeds)
    chunks: list[str] = []
    start = prev = seeds[0]
    for seed in seeds[1:]:
        if seed == prev + 1:
            prev = seed
            continue
        chunks.append(f"{start}-{prev}" if prev > start else str(start))
        start = prev = seed
    chunks.append(f"{start}-{prev}" if prev > start else str(start))
    return ",".join(chunks)


if __name__ == "__main__":
    raise SystemExit(main())
