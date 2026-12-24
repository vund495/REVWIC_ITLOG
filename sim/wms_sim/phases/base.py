"""Giao diện chung của một phase."""

from __future__ import annotations

from typing import Protocol

from ..core.context import Context


class Phase(Protocol):
    key: str
    title: str

    def run(self, ctx: Context) -> None: ...
