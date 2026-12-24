"""Ghi/đọc artifact giữa các phase.

Hợp đồng dữ liệu là thứ duy nhất các phase được phép nhìn thấy.
Parquet được ưu tiên khi có ``pyarrow``; nếu không, ghi CSV cùng tên
(chỉ khác đuôi) để khung vẫn chạy được ngay.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

try:  # pragma: no cover - phụ thuộc môi trường
    import pyarrow  # noqa: F401

    _HAS_PARQUET = True
except ImportError:  # pragma: no cover
    _HAS_PARQUET = False


class ContractError(ValueError):
    """Artifact vi phạm hợp đồng dữ liệu giữa hai phase."""


class Store:
    """Thư mục artifact của một lần chạy."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.files: dict[str, str] = {}

    # -- bảng ---------------------------------------------------------
    def write_df(self, name: str, frame: pd.DataFrame) -> Path:
        if not isinstance(frame, pd.DataFrame):
            raise TypeError("write_df chỉ nhận DataFrame")
        # Xoá bản cũ khác định dạng để tránh đọc nhầm artifact của lần chạy trước.
        for suffix in (".parquet", ".csv"):
            stale = self.root / f"{name}{suffix}"
            if stale.exists():
                stale.unlink()
        if _HAS_PARQUET:
            path = self.root / f"{name}.parquet"
            frame.to_parquet(path, index=False)
        else:
            path = self.root / f"{name}.csv"
            frame.to_csv(path, index=False, encoding="utf-8")
        self.files[name] = path.name
        return path

    def read_df(self, name: str) -> pd.DataFrame:
        parquet = self.root / f"{name}.parquet"
        if parquet.exists():
            return pd.read_parquet(parquet)
        csv = self.root / f"{name}.csv"
        if csv.exists():
            return pd.read_csv(csv)
        raise FileNotFoundError(f"Chưa có artifact '{name}' trong {self.root}")

    # -- JSON ---------------------------------------------------------
    def write_json(self, name: str, payload: Any) -> Path:
        path = self.root / f"{name}.json"
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        self.files[name] = path.name
        return path

    def read_json(self, name: str) -> Any:
        path = self.root / f"{name}.json"
        if not path.exists():
            raise FileNotFoundError(f"Chưa có artifact '{name}' trong {self.root}")
        return json.loads(path.read_text(encoding="utf-8"))

    def write_text(self, name: str, text: str) -> Path:
        path = self.root / f"{name}.md"
        path.write_text(text, encoding="utf-8")
        self.files[name] = path.name
        return path

    def save_manifest(self, meta: dict[str, Any]) -> Path:
        payload = {"meta": meta, "files": dict(sorted(self.files.items()))}
        return self.write_json("run_manifest", payload)


def require_columns(frame: pd.DataFrame, required: list[str], artifact: str) -> None:
    missing = [c for c in required if c not in frame.columns]
    if missing:
        raise ContractError(f"{artifact}: thiếu cột {missing}; hiện có {list(frame.columns)}")


def require_unique(frame: pd.DataFrame, keys: list[str], artifact: str) -> None:
    if frame.empty:
        raise ContractError(f"{artifact}: bảng rỗng, không thể kiểm tra khoá {keys}")
    duplicated = frame.duplicated(subset=keys)
    if duplicated.any():
        sample = frame.loc[duplicated, keys].head(3).to_dict("records")
        raise ContractError(f"{artifact}: khoá {keys} bị trùng, ví dụ {sample}")


def show_backend() -> str:
    return "parquet" if _HAS_PARQUET else "csv (cài pyarrow để dùng parquet)"
