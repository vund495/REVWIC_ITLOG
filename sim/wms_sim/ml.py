"""Mô hình học cho S5 — LightGBM trên phần dư của mức nền B1.

Vai trò: B1 (chất lỏng) sai có hệ thống vì nó tuyến tính và bỏ qua hình dạng đến/đi.
LightGBM học **phần dư** `q_thật − B1` từ đặc trưng quan sát được, nên vẫn giữ B1 làm
xương sống và chỉ sửa chỗ B1 lệch.

Hai mô hình, cùng một ma trận đặc trưng:
    * hồi quy  — phần dư hàng chờ (objective ``regression_l1``, khớp chỉ số MAE)
    * phân loại — xác suất nghẽn ở t+H (thay sigmoid thủ công)

Nếu chưa có tệp mô hình, S5 tự quay về B2 dạng công thức. Không có mô hình thì
pipeline vẫn chạy đủ, chỉ khác là B2 không học.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

#: Cột đưa vào mô hình — phải giống nhau lúc train và lúc suy diễn.
DESIGN_COLUMNS = [
    "zone",
    "tick_min",
    "H",
    "queue_now",
    "queue_lag_5m",
    "queue_lag_15m",
    "queue_mean_15m",
    "queue_slope_per_min",
    "arrival_rate_5m",
    "staff",
    "capacity_per_min",
    "buffer",
    "hard_buffer",
    "data_age_s",
    "is_stale",
    "loss_rate_1m",
    "net_rate_min",
    "load_ratio_now",
    "utilization",
]

CATEGORICAL_COLUMNS = ["zone"]

META_FILE = "b2_lightgbm_meta.json"
REGRESSOR_FILE = "b2_lightgbm.txt"
CLASSIFIER_FILE = "b2_lightgbm_clf.txt"


def design_matrix(feats: pd.DataFrame, zones: list[str] | None = None) -> pd.DataFrame:
    """Dựng ma trận đặc trưng từ `features.parquet` (chỉ dùng dữ liệu tại tick t)."""
    frame = feats.copy()
    cap = frame["capacity_per_min"].to_numpy(dtype=float)
    arrival = frame["arrival_rate_5m"].to_numpy(dtype=float)

    frame["net_rate_min"] = arrival - cap
    frame["load_ratio_now"] = frame["queue_now"] / frame["buffer"].replace(0, np.nan)
    frame["utilization"] = np.where(cap > 0, arrival / np.where(cap > 0, cap, 1.0), np.nan)
    frame["is_stale"] = frame["is_stale"].astype(int)

    matrix = frame[DESIGN_COLUMNS].copy()
    if zones is not None:
        matrix["zone"] = pd.Categorical(matrix["zone"], categories=zones)
    else:
        matrix["zone"] = matrix["zone"].astype("category")
    return matrix


@dataclass
class LearnedForecast:
    """Cặp mô hình LightGBM đã nạp từ đĩa."""

    regressor: object
    classifier: object | None
    meta: dict

    @property
    def zones(self) -> list[str]:
        return list(self.meta.get("zones") or [])

    def residual(self, feats: pd.DataFrame) -> np.ndarray:
        return np.asarray(self.regressor.predict(design_matrix(feats, self.zones)), dtype=float)

    def prob(self, feats: pd.DataFrame) -> np.ndarray | None:
        if self.classifier is None:
            return None
        return np.asarray(
            self.classifier.predict(design_matrix(feats, self.zones)), dtype=float
        )


def load_learned(model_dir: str | Path) -> LearnedForecast | None:
    """Nạp mô hình nếu có đủ tệp; thiếu bất kỳ thứ gì thì trả None (dùng B2 công thức)."""
    root = Path(model_dir)
    meta_path = root / META_FILE
    reg_path = root / REGRESSOR_FILE
    if not (meta_path.exists() and reg_path.exists()):
        return None
    try:
        import lightgbm as lgb
    except ImportError:  # pragma: no cover - tuỳ môi trường
        return None

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    regressor = lgb.Booster(model_file=str(reg_path))
    clf_path = root / CLASSIFIER_FILE
    classifier = lgb.Booster(model_file=str(clf_path)) if clf_path.exists() else None
    return LearnedForecast(regressor=regressor, classifier=classifier, meta=meta)
