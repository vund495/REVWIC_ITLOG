"""Chạy pipeline S0–S9.

Ví dụ:
    python -m wms_sim.run --scenario 11.11 --network 5G_SA
    python -m wms_sim.run --scenario 11.11 --all-networks
    python -m wms_sim.run --only S0,S1,S2
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from .core.artifacts import Store, show_backend
from .core.config import Config
from .core.context import Context
from .phases.s0_config import S0Config
from .phases.s1_events import S1Events
from .phases.s2_network import S2Network
from .phases.s3_ingest import S3Ingest
from .phases.s4_features import S4Features
from .phases.s5_forecast import S5Forecast
from .phases.s6_optimize import S6Optimize
from .phases.s7_approve import S7Approve
from .phases.s8_feedback import S8Feedback
from .phases.s9_evaluate import S9Evaluate

PACKAGE_DIR = Path(__file__).resolve().parent
ROOT_DIR = PACKAGE_DIR.parent
DEFAULT_CONFIG_DIR = ROOT_DIR / "configs"
DEFAULT_OUTPUT_DIR = ROOT_DIR / "outputs"

PHASES = [
    S0Config(),
    S1Events(),
    S2Network(),
    S3Ingest(),
    S4Features(),
    S5Forecast(),
    S6Optimize(),
    S7Approve(),
    S8Feedback(),
    S9Evaluate(),
]


def run_pipeline(
    config_dir: str | Path = DEFAULT_CONFIG_DIR,
    out_dir: str | Path | None = None,
    scenario: str = "11.11",
    network: str = "5G_SA",
    seed: int = 7,
    only: str | list[str] | None = None,
    quiet: bool = False,
) -> Context:
    config_dir = Path(config_dir)
    if out_dir is None:
        out_dir = DEFAULT_OUTPUT_DIR / f"{scenario}__{network}__seed{seed}"
    out_dir = Path(out_dir)

    warehouse = Config.load(config_dir / "warehouse.yaml")
    network_profiles = Config.load(config_dir / "network_profiles.yaml")
    policy = Config.load(config_dir / "policy.yaml")

    ctx = Context(
        store=Store(out_dir),
        warehouse=warehouse,
        network_profiles=network_profiles,
        policy=policy,
        scenario=scenario,
        network=network,
        seed=int(seed),
        config_dir=config_dir,
        out_dir=out_dir,
    )

    selected = _select_phases(only)
    for phase in selected:
        phase.run(ctx)
        if not quiet:
            print(f"  [{phase.key}] {phase.title}")

    ctx.store.save_manifest(
        {
            "scenario": scenario,
            "network": network,
            "seed": int(seed),
            "config_dir": str(config_dir),
            "artifact_backend": show_backend(),
            "phases": [p.key for p in selected],
            "notes": ctx.log,
        }
    )
    if not quiet:
        for line in ctx.log:
            print(f"  · {line}")
        print(f"  → {out_dir}")
    return ctx


def _select_phases(only: str | list[str] | None):
    if not only:
        return PHASES
    keys = only if isinstance(only, list) else [k.strip() for k in only.split(",") if k.strip()]
    wanted = {k.upper() for k in keys}
    unknown = wanted - {p.key for p in PHASES}
    if unknown:
        raise SystemExit(f"--only có phase không tồn tại: {sorted(unknown)}")
    return [p for p in PHASES if p.key in wanted]


def main(argv: list[str] | None = None) -> int:
    # Windows console mặc định cp1252; ép UTF-8 để in tiếng Việt.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Smart WMS 5G — mô phỏng S0–S9")
    parser.add_argument("--scenario", default="11.11", help="normal | 11.11")
    parser.add_argument("--network", default="5G_SA", help="5G_SA | 5G_NSA | WIFI6 | 4G | OUTAGE")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_DIR))
    parser.add_argument("--out", default=None, help="thư mục kết quả")
    parser.add_argument("--all-networks", action="store_true", help="chạy cả 5 profile mạng")
    parser.add_argument("--only", default=None, help="ví dụ S0,S1,S2")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    config_dir = Path(args.config)
    profiles = Config.load(config_dir / "network_profiles.yaml").section("profiles")

    if args.all_networks:
        out_root = Path(args.out) if args.out else DEFAULT_OUTPUT_DIR / "comparison"
        out_root.mkdir(parents=True, exist_ok=True)
        run_dirs: dict[str, Path] = {}
        for name in profiles:
            target = out_root / f"{args.scenario}__{name}__seed{args.seed}"
            print(f"\n▶ {name}")
            run_pipeline(
                config_dir=config_dir,
                out_dir=target,
                scenario=args.scenario,
                network=name,
                seed=args.seed,
                only=args.only,
                quiet=args.quiet,
            )
            run_dirs[name] = target
        if not args.only:
            comparison = compare_runs(run_dirs)
            path = out_root / "comparison.csv"
            comparison.to_csv(path, index=False, encoding="utf-8")
            print("\n=== So sánh năm nhánh mạng ===")
            print(comparison.to_string(index=False))
            print(f"\n→ {path}")
        return 0

    run_pipeline(
        config_dir=config_dir,
        out_dir=args.out,
        scenario=args.scenario,
        network=args.network,
        seed=args.seed,
        only=args.only,
        quiet=args.quiet,
    )
    return 0


def compare_runs(run_dirs: dict[str, Path]) -> pd.DataFrame:
    rows = []
    for network, directory in run_dirs.items():
        metrics_path = Path(directory) / "metrics.json"
        if not metrics_path.exists():
            continue
        payload = json.loads(metrics_path.read_text(encoding="utf-8"))
        horizon = str(payload["primary_horizon"])
        b2 = payload["models"].get("B2", {}).get(horizon, {})
        traffic_path = Path(directory) / "traffic_summary.json"
        traffic = (
            json.loads(traffic_path.read_text(encoding="utf-8"))
            if traffic_path.exists()
            else {}
        )
        rows.append(
            {
                "network": network,
                "scenario": payload["scenario"],
                "mae_B2": _round(b2.get("mae")),
                "rmse_B2": _round(b2.get("rmse")),
                "f1_B2": _round(b2.get("f1")),
                "pr_auc_B2": _round(b2.get("pr_auc")),
                "lead_mean_min": _round(payload["early_warning"].get("mean_lead_min")),
                "detection_rate": _round(payload["early_warning"].get("detection_rate")),
                "approval_rate": _round(payload["actions"].get("approval_rate")),
                "data_age_p95_s": _round(payload["data_quality"].get("data_age_p95_s")),
                "data_age_max_s": _round(payload["data_quality"].get("data_age_max_s")),
                "drop_rate": _round(payload["data_quality"].get("drop_rate")),
                "stale_share": _round(payload["data_quality"].get("stale_share")),
                "capacity_mbps": _round(traffic.get("capacity_mbps_avg")),
                "video_carry_share": _round(traffic.get("video_carry_share")),
                "on_time_share": _round(traffic.get("on_time_share")),
                "traffic_delay_p95_s": _round(traffic.get("video_delay_p95_s")),
                "traffic_verdict": traffic.get("verdict"),
            }
        )
    return pd.DataFrame(rows)


def _round(value):
    return None if value is None else round(float(value), 4)


if __name__ == "__main__":
    sys.exit(main())
