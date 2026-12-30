"""Unit tests for Stage 1 (LP), Stage 2 (SLP), Stage 3 (Basin Hopping), and solver."""

import math
import numpy as np

from sis.geometry import is_valid_float, side
from sis.seeds import tilted_band_seed
from sis.solver import optimize_packing, solve_from_scratch
from sis.stages.basin import penalty, shake
from sis.stages.lp import fixed_angle_lp
from sis.stages.slp import rotational_slp


def test_fixed_angle_lp_compresses_slack_grid():
    # 4 squares with artificial gaps should compress back to ~2.0
    p = np.array([
        [0.5, 0.5, 0.0],
        [1.6, 0.5, 0.0],
        [0.5, 1.6, 0.0],
        [1.6, 1.6, 0.0],
    ])
    L0 = side(p)
    q, history = fixed_angle_lp(p, rounds=10, seconds=3.0)
    assert is_valid_float(q, tol=0.0)
    assert side(q) < L0 - 0.05
    assert math.isclose(side(q), 2.0, abs_tol=1e-6)
    assert len(history) >= 1


def test_rotational_slp_improves_tilted_n5():
    # n=5 tilted band can be improved by rotational SLP
    p = tilted_band_seed(5, angle=math.pi / 4.0)
    L0 = side(p)
    q, _ = rotational_slp(p, rounds=15, seconds=4.0)
    assert is_valid_float(q, tol=0.0)
    assert side(q) <= L0 + 1e-12


def test_rotational_slp_straightens_nearly_aligned_grid():
    # Slightly turned squares must be able to reach the kink at 0 without overshooting it
    grid = np.array([[x, y] for x in range(3) for y in range(3)], dtype=float) * 1.03
    for seed in (0, 2, 4):
        angles = np.random.default_rng(seed).uniform(-1e-3, 1e-3, 9)
        p = np.column_stack((grid, angles))
        q, _ = rotational_slp(p, rounds=60, seconds=4.0)
        assert is_valid_float(q, tol=0.0)
        assert math.isclose(side(q), 3.0, abs_tol=1e-8)


def test_penalty_and_shake_n5():
    p = tilted_band_seed(5, angle=math.pi / 4.0)
    val, grad = penalty(p.ravel(), 5, side(p), np.array([[0, 1]]))
    assert val >= 0.0
    assert grad.shape == (15,)

    trial, info = shake(p, seed=7, steps=100, seconds=2.0)
    assert is_valid_float(trial, tol=0.0)
    assert "energy" in info


def test_solve_from_scratch_n5_beats_grid():
    best, info = solve_from_scratch(5, seed=1, seconds=6.0)
    assert is_valid_float(best, tol=0.0)
    # Grid for n=5 has L=3.0; tilted/optimized n=5 is <= 2.83
    assert info["final_L"] < 2.85
    q, opt_info = optimize_packing(best, seed=2, seconds=3.0, basin_hops=1)
    assert is_valid_float(q, tol=0.0)
    assert opt_info["final_L"] <= info["final_L"] + 1e-12
