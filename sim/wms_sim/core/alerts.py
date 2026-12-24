"""Thang phân loại cảnh báo theo tỷ lệ tải (ρ̂).

Bốn mức, ngưỡng khởi tạo và sẽ hiệu chỉnh theo dữ liệu thực của kho:
    An toàn   ρ̂ < 70%      duy trì nhân lực
    Theo dõi  70–85%       theo dõi xu hướng
    Cảnh báo  85–100%      chuẩn bị điều chuyển người
    Quá tải   ρ̂ > 100%     kích hoạt điều phối

Chốt chặn báo động thừa: một khu có ρ̂ cao nhưng **khối lượng nhỏ** và
**hàng chờ non** (tải ngắn) chỉ được nâng tới mức Theo dõi, không đẩy
trưởng ca điều người.
"""

from __future__ import annotations

import math

TIERS = ("an_toan", "theo_doi", "canh_bao", "qua_tai")

LABELS = {
    "an_toan": "An toàn",
    "theo_doi": "Theo dõi",
    "canh_bao": "Cảnh báo",
    "qua_tai": "Quá tải",
}

ACTIONS = {
    "an_toan": "Duy trì nhân lực",
    "theo_doi": "Theo dõi xu hướng",
    "canh_bao": "Chuẩn bị điều chuyển người",
    "qua_tai": "Kích hoạt điều phối",
}


def workload(queue_now: float, arrival_per_min: float, horizon_min: float) -> float:
    """Khối lượng việc phải xử lý trong H phút: tồn hiện tại + đơn đến dự kiến."""
    return max(0.0, float(queue_now)) + max(0.0, float(arrival_per_min)) * float(horizon_min)


def staff_needed(
    queue_now: float, arrival_per_min: float, horizon_min: float, productivity_per_min: float
) -> int:
    """N = ceil(W / (năng suất/người/phút × H)); W = tồn hiện tại + đơn đến trong H."""
    work = workload(queue_now, arrival_per_min, horizon_min)
    capacity_per_staff = max(float(productivity_per_min), 1e-9) * float(horizon_min)
    return int(math.ceil(work / capacity_per_staff))


def load_ratio(
    queue_now: float, arrival_per_min: float, capacity_per_min: float, horizon_min: float
) -> float:
    """ρ̂ = việc phải làm trong H phút / năng lực phục vụ trong H phút."""
    cap = max(float(capacity_per_min), 1e-9) * float(horizon_min)
    work = workload(queue_now, arrival_per_min, horizon_min)
    return work / cap


def queue_wait_min(queue_now: float, arrival_per_min: float) -> float:
    """Tuổi hàng chờ ước lượng theo Little: W ≈ L / λ̂ (λ̂ = 0 ⇒ không có hàng chờ)."""
    lam = float(arrival_per_min)
    if lam <= 0:
        return 0.0
    return max(0.0, float(queue_now)) / lam


def classify(rho: float, backlog: float, wait_min: float, cfg: dict) -> str:
    """Xếp mức theo ρ̂, có chốt chặn tải ngắn."""
    safe = float(cfg.get("safe_max", 0.70))
    watch = float(cfg.get("watch_max", 0.85))
    if rho >= 1.0:
        return "qua_tai"
    if rho >= watch:
        guard = cfg.get("guard") or {}
        min_backlog = float(guard.get("min_backlog_units", 5))
        min_wait = float(guard.get("min_wait_min", 10))
        if backlog < min_backlog or wait_min < min_wait:
            return "theo_doi"
        return "canh_bao"
    if rho >= safe:
        return "theo_doi"
    return "an_toan"


def was_downgraded(rho: float, backlog: float, wait_min: float, cfg: dict) -> bool:
    """ρ̂ đã vượt ngưỡng Cảnh báo nhưng bị hạ vì tải ngắn."""
    if rho < float(cfg.get("watch_max", 0.85)) or rho >= 1.0:
        return False
    return classify(rho, backlog, wait_min, cfg) == "theo_doi"
