"""Shared sparse HiGHS LP/SLP solver for Stage 1 (Fixed-Angle LP) and Stage 2 (Rotational SLP)."""

from __future__ import annotations

import math
import time
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

from sis.geometry import DEFAULT_CLEARANCE, extents, normalize, pair_constraints, repair, side


def _reduce_angle(angle: np.ndarray) -> np.ndarray:
    """Reduce angles to [-pi/4, pi/4); a unit square repeats every quarter turn."""
    return (angle + math.pi / 4) % (math.pi / 2) - math.pi / 4


def _width_branches(angle: np.ndarray, reach: float, frozen: np.ndarray):
    """Yield (mask, slope, slack) for the two smooth branches of 0.5 * (cos(a) + |sin(a)|).

    The width is the larger of 0.5 * (cos a + sin a) and 0.5 * (cos a - sin a), with a kink at
    multiples of pi/2. `mask` marks where a branch holds now or could take over within a turn of
    `reach` (never for `frozen` entries, whose angle is held); `slack` is how far it lies below
    the current width. Constraining only the current branch would let the LP turn a nearly
    aligned square past the kink, and `repair` would then undo the gain.
    """
    a = _reduce_angle(angle)
    c, s = np.cos(a), np.sin(a)
    near = (np.abs(s) < reach + 1e-9) & ~frozen
    for sign, current in ((1.0, s >= 0.0), (-1.0, s < 0.0)):
        yield current | near, 0.5 * (sign * c - s), 0.5 * (np.abs(s) - sign * s)


def run_trust_region_lp(
    p: np.ndarray,
    *,
    free_angles: bool = False,
    seed: int = 0,
    rounds: int = 15,
    seconds: float = 8.0,
    trust: float = 0.04,
    tie: float = 0.0,
    clearance: float = DEFAULT_CLEARANCE,
) -> tuple[np.ndarray, list[dict]]:
    """Iteratively compress container side L using sparse trust-region LP/SLP steps.

    When `free_angles=False` (Stage 1), only centre coordinates (x, y) and L vary.
    When `free_angles=True` (Stage 2), angles theta also vary using first-order
    linearisations of h_i(theta_i), r_ij(theta_i, theta_j), and separating directions,
    with one constraint per slope wherever a step could cross the kink at a multiple of pi/2.
    Upright squares keep their angle until the packing stops shrinking and are then freed: most
    squares of a large packing are upright, and turning them all makes each LP too slow.
    """
    p = normalize(p)
    n = len(p)
    if n <= 1:
        return p, []

    started = time.monotonic()
    rng = np.random.default_rng(seed)
    history: list[dict] = []
    step = trust
    stride = 3 if free_angles else 2
    hold_upright = free_angles

    for iteration in range(rounds):
        remaining = seconds - (time.monotonic() - started)
        if remaining < 0.05:
            break

        turn = min(0.025, step * 0.35)
        L = side(p)
        h = extents(p)
        theta = p[:, 2]
        frozen = np.zeros(n, dtype=bool)
        if hold_upright:
            frozen = np.abs(_reduce_angle(theta)) < 1e-9
        radius = math.sqrt(2.0) + 2.0 * math.sqrt(2.0) * step + 1e-4
        pairs, ux, uy, projection, support = pair_constraints(p, radius)
        if not len(pairs):
            break

        i, j = pairs.T
        rr = np.arange(len(i))
        absolute = np.abs(projection)
        choice = absolute.argmax(axis=1)
        if tie > 0.0:
            valid = (absolute >= support[:, None] - 1e-9) & (
                absolute >= absolute.max(1)[:, None] - tie
            )
            lottery = rng.random(absolute.shape)
            lottery[~valid] = -1.0
            use = valid.any(1)
            choice[use] = lottery[use].argmax(axis=1)

        sign = np.sign(projection[rr, choice])
        sign[sign == 0.0] = 1.0
        vx = sign * ux[rr, choice]
        vy = sign * uy[rr, choice]
        gap = absolute[rr, choice] - support
        if free_angles:  # leave out pairs that cannot touch within this step
            keep = gap < 2.0 * math.sqrt(2.0) * step + (radius + 1.0) * turn
            i, j, choice, vx, vy, gap = (v[keep] for v in (i, j, choice, vx, vy, gap))

        rows: list[np.ndarray] = []
        columns: list[np.ndarray] = []
        values: list[np.ndarray] = []
        rhs: list[np.ndarray] = []
        offset = 0

        def add_block(cols: np.ndarray, vals: np.ndarray, bound: np.ndarray) -> None:
            nonlocal offset
            bound = np.asarray(bound, dtype=float)
            count = len(bound)
            if count:
                rows.append(np.repeat(np.arange(offset, offset + count), cols.shape[1]))
                columns.append(cols.ravel())
                values.append(vals.ravel())
                rhs.append(bound)
                offset += count

        # Non-overlap constraints: -s_ij * a^T (dc_j - dc_i) + ... <= gap - clearance
        cols = np.column_stack((stride * i, stride * i + 1, stride * j, stride * j + 1))
        vals = np.column_stack((vx, vy, -vx, -vy))
        if free_angles:
            d = p[j, :2] - p[i, :2]
            rotation = -d[:, 0] * vy + d[:, 1] * vx
            own_i = choice < 2
            axis_i = np.where(own_i, rotation, 0.0)
            axis_j = np.where(own_i, 0.0, rotation)
            cols = np.column_stack((cols, stride * i + 2, stride * j + 2))
            for on, slope, slack in _width_branches(
                theta[j] - theta[i], 2.0 * turn, frozen[i] & frozen[j]
            ):
                branch = np.column_stack((vals, -slope - axis_i, slope - axis_j))
                add_block(cols[on], branch[on], (gap + slack)[on] - clearance)
        else:
            add_block(cols, vals, gap - clearance)

        # Container boundary constraints [0, L + dL]^2
        walls = (
            list(_width_branches(theta, turn, frozen))
            if free_angles
            else [(np.ones(n, dtype=bool), None, np.zeros(n))]
        )
        for dim in (0, 1):
            for upper in (False, True):
                for on, slope, slack in walls:
                    ids = np.flatnonzero(on)
                    cc = np.column_stack((stride * ids + dim, np.full(len(ids), stride * n)))
                    vv = np.tile([1.0 if upper else -1.0, -1.0 if upper else 0.0], (len(ids), 1))
                    if free_angles:
                        cc = np.column_stack((cc, stride * ids + 2))
                        vv = np.column_stack((vv, slope[ids]))
                    room = L - p[ids, dim] if upper else p[ids, dim]
                    add_block(cc, vv, room - h[ids] + slack[ids])

        objective = np.zeros(stride * n + 1)
        objective[-1] = 1.0
        A = coo_matrix(
            (np.concatenate(values), (np.concatenate(rows), np.concatenate(columns))),
            shape=(offset, stride * n + 1),
        ).tocsr()
        movement = np.tile(
            [step, step, turn] if free_angles else [step, step], n
        )
        if free_angles:
            movement[2::3][frozen] = 0.0
        fit = linprog(
            objective,
            A_ub=A,
            b_ub=np.concatenate(rhs),
            bounds=list(zip(-movement, movement)) + [(-step, step)],
            method="highs",
            options={
                "primal_feasibility_tolerance": 1e-10,
                "dual_feasibility_tolerance": 1e-9,
                "time_limit": max(0.05, min(2.0, remaining)),
            },
        )

        candidate = None
        if fit.success:
            move = fit.x[: stride * n].reshape(n, stride)
            alphas = (1.0, 0.5, 0.25, 0.125, 0.0625) if free_angles else (1.0,)
            for alpha in alphas:
                q = p.copy()
                q[:, :stride] += alpha * move
                q = repair(q, clearance=clearance)
                if q is not None and side(q) < L - 1e-10:
                    if candidate is None or side(q) < side(candidate):
                        candidate = q

        if candidate is None:
            step *= 0.4
            if step < 2e-7:
                if not frozen.any():
                    break
                hold_upright, step = False, trust
        else:
            p = candidate
            history.append(
                {
                    "iteration": iteration,
                    "before": L,
                    "after": side(p),
                    "free_angles": free_angles,
                }
            )
            step = min(trust, step * 1.3)

    return p, history
