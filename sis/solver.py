"""High-level 4-stage solver combining LP, Rotational SLP, Basin Hopping, and Seed Search."""

from __future__ import annotations

import math
import time
import numpy as np

from sis.geometry import DEFAULT_CLEARANCE, is_valid_float, normalize, repair, side
from sis.seeds import grid_seed, tilted_band_seed
from sis.stages.basin import shake
from sis.stages.lp import fixed_angle_lp
from sis.stages.slp import rotational_slp


def polish_packing(
    p: np.ndarray,
    *,
    seed: int = 0,
    lp_rounds: int = 18,
    slp_rounds: int = 20,
    seconds: float = 8.0,
    tie: float = 0.0,
    clearance: float = DEFAULT_CLEARANCE,
) -> np.ndarray:
    """Run Stage 1 (Fixed-Angle LP) followed by Stage 2 (Rotational SLP), keeping best valid."""
    best = normalize(p)
    best_L = side(best)
    started = time.monotonic()

    q, _ = fixed_angle_lp(
        best,
        seed=seed,
        rounds=lp_rounds,
        seconds=seconds * 0.5,
        tie=tie,
        clearance=clearance,
    )
    if is_valid_float(q, tol=0.0) and side(q) < best_L - 1e-12:
        best = q
        best_L = side(best)

    remaining = max(0.2, seconds - (time.monotonic() - started))
    q2, _ = rotational_slp(
        best,
        seed=seed + 1,
        rounds=slp_rounds,
        seconds=remaining,
        tie=tie,
        clearance=clearance,
    )
    if is_valid_float(q2, tol=0.0) and side(q2) < best_L - 1e-12:
        best = q2

    return best


def optimize_packing(
    p_init: np.ndarray,
    *,
    seed: int = 0,
    seconds: float = 12.0,
    basin_hops: int = 3,
    clearance: float = DEFAULT_CLEARANCE,
) -> tuple[np.ndarray, dict]:
    """Run Stage 1 -> Stage 2 -> Stage 3 (basin hopping + LP/SLP recovery) on an initial packing."""
    started = time.monotonic()
    best = repair(p_init, clearance=clearance)
    if best is None or not is_valid_float(best, tol=0.0):
        best = normalize(p_init)
    best_L = side(best)
    initial_L = best_L

    # Initial Stage 1 + Stage 2 polish
    best = polish_packing(
        best,
        seed=seed,
        seconds=min(seconds * 0.4, 5.0),
        clearance=clearance,
    )
    best_L = side(best)

    # Stage 3: Basin hopping loop with Stage 1+2 recovery
    hops_done = 0
    for hop in range(basin_hops):
        remaining = seconds - (time.monotonic() - started)
        if remaining < 0.8:
            break
        hops_done += 1
        hop_budget = remaining / max(1, basin_hops - hop)
        shaken, info = shake(
            best,
            seed=seed + 100 * (hop + 1),
            seconds=min(hop_budget * 0.45, 4.0),
            clearance=clearance,
        )
        if info.get("energy", 1.0) >= 1e-5:
            continue
        recovered = polish_packing(
            shaken,
            seed=seed + 100 * (hop + 1) + 7,
            seconds=min(hop_budget * 0.55, 5.0),
            tie=1e-4,
            clearance=clearance,
        )
        if is_valid_float(recovered, tol=0.0) and side(recovered) < best_L - 1e-12:
            best = recovered
            best_L = side(best)

    return best, {
        "initial_L": initial_L,
        "final_L": best_L,
        "L_gain": initial_L - best_L,
        "hops": hops_done,
        "elapsed": time.monotonic() - started,
    }


def solve_from_scratch(
    n: int,
    *,
    seed: int = 0,
    seconds: float = 15.0,
    extra_seeds: list[np.ndarray] | None = None,
    clearance: float = DEFAULT_CLEARANCE,
) -> tuple[np.ndarray, dict]:
    """Solve puzzle n from scratch using structured seeds + multi-stage optimisation."""
    if n <= 0:
        return np.empty((0, 3), dtype=float), {"initial_L": 0.0, "final_L": 0.0}
    if n == 1:
        return grid_seed(1), {"initial_L": 1.0, "final_L": 1.0}

    candidates = [
        grid_seed(n, clearance=clearance),
        tilted_band_seed(n, angle=math.pi / 4.0, clearance=clearance),
        tilted_band_seed(n, angle=math.pi / 6.0, clearance=clearance),
    ]
    if extra_seeds:
        candidates.extend(extra_seeds)

    # Deduplicate/rank initial seeds by side length and optimize top ones
    candidates.sort(key=side)
    best = candidates[0]
    best_L = side(best)
    started = time.monotonic()

    n_trials = min(len(candidates), 3)
    for idx in range(n_trials):
        remaining = seconds - (time.monotonic() - started)
        if remaining < 0.5:
            break
        trial, _ = optimize_packing(
            candidates[idx],
            seed=seed + idx * 31,
            seconds=remaining / max(1, n_trials - idx),
            basin_hops=2,
            clearance=clearance,
        )
        if is_valid_float(trial, tol=0.0) and side(trial) < best_L - 1e-12:
            best = trial
            best_L = side(best)

    return best, {
        "n": n,
        "final_L": best_L,
        "score": best_L / math.sqrt(n) - 1.0,
        "elapsed": time.monotonic() - started,
    }
