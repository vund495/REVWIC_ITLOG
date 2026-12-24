"""Đọc YAML và kiểm tra tham số có nguồn.

Nguyên tắc S0: mỗi con số quan trọng có 4 trường
``value`` / ``range`` / ``source`` / ``confidence``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

import yaml

# Chấp nhận cả nhãn tiếng Việt trong tài liệu và nhãn tiếng Anh trong code.
CONFIDENCE_LEVELS = {
    "measured",
    "benchmark",
    "assumed",
    "đo được",
    "chuẩn",
    "giả định",
}

_MISSING = object()


class ConfigError(ValueError):
    """Cấu hình thiếu hoặc sai định dạng."""


@dataclass(frozen=True)
class Param:
    """Một tham số đã tách khỏi code, kèm nguồn và mức tin cậy."""

    path: str
    value: Any
    low: float | None
    high: float | None
    source: str
    confidence: str


def unwrap(node: Any) -> Any:
    """Trả về ``value`` nếu node là khối tham số, ngược lại trả nguyên node."""
    if isinstance(node, dict) and "value" in node:
        return node["value"]
    return node


class Config:
    """Truy cập YAML bằng đường dẫn kiểu ``a.b.c``."""

    def __init__(self, data: dict[str, Any], name: str = "config") -> None:
        if not isinstance(data, dict):
            raise ConfigError(f"{name}: nội dung gốc phải là mapping")
        self.data = data
        self.name = name

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        path = Path(path)
        if not path.exists():
            raise ConfigError(f"Không tìm thấy tệp cấu hình: {path}")
        with path.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        return cls(data, path.stem)

    def _node(self, dotted: str) -> Any:
        node: Any = self.data
        for part in dotted.split("."):
            if isinstance(node, dict):
                if part not in node:
                    raise KeyError(f"{self.name}: không có khoá '{dotted}'")
                node = node[part]
            elif isinstance(node, list):
                try:
                    node = node[int(part)]
                except (ValueError, IndexError) as exc:
                    raise KeyError(f"{self.name}: chỉ số sai trong '{dotted}'") from exc
            else:
                raise KeyError(f"{self.name}: không có khoá '{dotted}'")
        return node

    def get(self, dotted: str, default: Any = _MISSING) -> Any:
        try:
            return unwrap(self._node(dotted))
        except KeyError:
            if default is _MISSING:
                raise
            return default

    def section(self, dotted: str) -> Any:
        return self._node(dotted)

    def param(self, dotted: str) -> Param:
        node = self._node(dotted)
        if not isinstance(node, dict) or "value" not in node:
            raise ConfigError(f"{self.name}.{dotted} không phải khối tham số có 'value'")
        low, high = _parse_range(node.get("range"))
        return Param(
            path=f"{self.name}.{dotted}",
            value=node["value"],
            low=low,
            high=high,
            source=str(node.get("source", "")),
            confidence=str(node.get("confidence", "")),
        )

    def walk_params(self) -> Iterator[Param]:
        yield from _walk(self.data, "")

    def validate_sources(self) -> list[Param]:
        """Mọi khối tham số phải có source + confidence hợp lệ."""
        params = list(self.walk_params())
        problems: list[str] = []
        for p in params:
            if not p.source:
                problems.append(f"{p.path}: thiếu 'source'")
            if p.confidence not in CONFIDENCE_LEVELS:
                problems.append(
                    f"{p.path}: confidence='{p.confidence}' không thuộc {sorted(CONFIDENCE_LEVELS)}"
                )
        if problems:
            raise ConfigError("\n".join(problems))
        return params


def _parse_range(value: Any) -> tuple[float | None, float | None]:
    if not value:
        return None, None
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ConfigError(f"'range' phải là [low, high], nhận {value!r}")
    return float(value[0]), float(value[1])


def _walk(node: Any, prefix: str) -> Iterator[Param]:
    if isinstance(node, dict):
        if "value" in node:
            low, high = _parse_range(node.get("range"))
            yield Param(
                path=prefix,
                value=node["value"],
                low=low,
                high=high,
                source=str(node.get("source", "")),
                confidence=str(node.get("confidence", "")),
            )
            return
        for key, child in node.items():
            child_prefix = f"{prefix}.{key}" if prefix else str(key)
            yield from _walk(child, child_prefix)
    elif isinstance(node, list):
        for idx, child in enumerate(node):
            yield from _walk(child, f"{prefix}.{idx}")
