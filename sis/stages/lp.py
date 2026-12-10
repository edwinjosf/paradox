"""Stage 1: Fixed-Angle Sparse Linear Program (LP)."""

from __future__ import annotations

import numpy as np

from sis.geometry import DEFAULT_CLEARANCE
from sis.stages._lp_core import run_trust_region_lp


def fixed_angle_lp(
    p: np.ndarray,
    *,
    seed: int = 0,
    rounds: int = 18,
    seconds: float = 6.0,
    trust: float = 0.04,
    tie: float = 0.0,
    clearance: float = DEFAULT_CLEARANCE,
) -> tuple[np.ndarray, list[dict]]:
    """Run Stage 1 (Fixed-Angle LP) to compress container side L with angles held fixed."""
    return run_trust_region_lp(
        p,
        free_angles=False,
        seed=seed,
        rounds=rounds,
        seconds=seconds,
        trust=trust,
        tie=tie,
        clearance=clearance,
    )
