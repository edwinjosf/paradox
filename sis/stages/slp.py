"""Stage 2: Bounded Rotational Sequential Linear Program (SLP)."""

from __future__ import annotations

import numpy as np

from sis.geometry import DEFAULT_CLEARANCE
from sis.stages._lp_core import run_trust_region_lp


def rotational_slp(
    p: np.ndarray,
    *,
    seed: int = 0,
    rounds: int = 20,
    seconds: float = 6.0,
    trust: float = 0.015,
    tie: float = 0.0,
    clearance: float = DEFAULT_CLEARANCE,
) -> tuple[np.ndarray, list[dict]]:
    """Run Stage 2 (Rotational SLP) with kink handling and exact dilation repair."""
    return run_trust_region_lp(
        p,
        free_angles=True,
        seed=seed,
        rounds=rounds,
        seconds=seconds,
        trust=trust,
        tie=tie,
        clearance=clearance,
    )
