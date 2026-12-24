"""Ba mức nền dự báo B0/B1/B2 — dùng chung cho S5 và script huấn luyện.

Tách ra khỏi S5 để bản huấn luyện LightGBM và pipeline tính **cùng một** mức nền;
nếu công thức đổi ở một nơi thì cả hai đổi theo, không lệch âm thầm.
"""

from __future__ import annotations

import numpy as np


def b0_hold(queue_now: np.ndarray, hard_buffer: np.ndarray) -> np.ndarray:
    """Giữ nguyên: q̂ = q(t), chặn trên bởi đệm vật lý."""
    return np.minimum(queue_now, hard_buffer)


def net_rate(arrival_per_min: np.ndarray, capacity_per_min: np.ndarray) -> np.ndarray:
    """Tốc độ tích luỹ ròng, chặn ở ±2× năng lực để một tick nhiễu không nổ."""
    cap = np.nan_to_num(capacity_per_min, nan=1.0)
    return np.clip(arrival_per_min - capacity_per_min, -2.0 * cap, 2.0 * cap)


def b1_liquid(
    queue_now: np.ndarray,
    arrival_per_min: np.ndarray,
    capacity_per_min: np.ndarray,
    horizon: np.ndarray,
    hard_buffer: np.ndarray,
) -> np.ndarray:
    """Chất lỏng: q̂ = clamp(q(t) + (λ̂ − μ)·H, 0, đệm vật lý)."""
    return np.minimum(
        np.maximum(0.0, queue_now + net_rate(arrival_per_min, capacity_per_min) * horizon),
        hard_buffer,
    )


def reliability(data_age_s: np.ndarray, halflife_min: float) -> np.ndarray:
    """Độ tin cậy giảm theo tuổi dữ liệu: mỗi `halflife_min` phút mất một nửa."""
    halflife_s = max(1e-6, halflife_min * 60.0)
    return np.exp(-np.log(2.0) * data_age_s / halflife_s)


def blend(b0: np.ndarray, b1: np.ndarray, rel: np.ndarray) -> np.ndarray:
    """B2 dạng công thức: trộn B1 và B0 theo độ tin cậy."""
    return rel * b1 + (1.0 - rel) * b0


def congestion_prob(
    pred: np.ndarray,
    buffer: np.ndarray,
    uncertainty: float,
    horizon: np.ndarray,
    rel: np.ndarray,
) -> np.ndarray:
    """Xác suất nghẽn + độ bất định; dữ liệu cũ thì kéo về 0,5 thay vì tự tin sai."""
    scale = np.maximum(1.0, uncertainty * buffer)
    z = (pred - buffer) / scale
    p = 1.0 / (1.0 + np.exp(-z))
    return rel * p + (1.0 - rel) * 0.5


def interval_sigma(
    buffer: np.ndarray, uncertainty: float, horizon: np.ndarray, data_age_s: np.ndarray
) -> np.ndarray:
    """Độ rộng khoảng tin cậy: tăng theo chân trời và theo tuổi dữ liệu."""
    scale = np.maximum(1.0, uncertainty * buffer)
    return scale * (1.0 + horizon / 30.0) * (1.0 + data_age_s / 60.0)
