"""Tiện ích thời gian mô phỏng: phút thứ m, nhãn HH:MM."""

from __future__ import annotations


def hhmm(minute: int, start_minute: int = 8 * 60) -> str:
    total = int(start_minute + minute)
    return f"{total // 60:02d}:{total % 60:02d}"


def ticks(day_minutes: int, step_minutes: int) -> list[int]:
    return list(range(0, int(day_minutes) + 1, int(step_minutes)))
