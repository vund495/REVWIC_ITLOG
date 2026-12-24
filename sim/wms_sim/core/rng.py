"""RNG tách theo phase để tái lập độc lập từng bước."""

from __future__ import annotations

import numpy as np

_PHASE_INDEX = {f"S{i}": i for i in range(10)}


def phase_rng(seed: int, phase: str | int) -> np.random.Generator:
    """Mỗi phase có dòng ngẫu nhiên riêng, phụ thuộc (seed, phase)."""
    idx = _PHASE_INDEX[phase] if isinstance(phase, str) else int(phase)
    return np.random.default_rng([int(seed), idx])
