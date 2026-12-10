"""Shared sparse HiGHS LP/SLP solver for Stage 1 (Fixed-Angle LP) and Stage 2 (Rotational SLP)."""

from __future__ import annotations

import math
import time
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

from sis.geometry import DEFAULT_CLEARANCE, extents, normalize, pair_constraints, repair, side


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
    with one-sided kink slope constraints at multiples of pi/2.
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

    for iteration in range(rounds):
        remaining = seconds - (time.monotonic() - started)
        if remaining < 0.05:
            break

        L = side(p)
        h = extents(p)
        theta = p[:, 2]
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
            delta = theta[j] - theta[i]
            cd, sd = np.cos(delta), np.sin(delta)
            dr = 0.5 * (-sd * np.sign(cd) + cd * np.sign(sd))
            own_i = choice < 2
            cols = np.column_stack((cols, stride * i + 2, stride * j + 2))
            vals = np.column_stack(
                (
                    vals,
                    -dr - np.where(own_i, rotation, 0.0),
                    dr - np.where(own_i, 0.0, rotation),
                )
            )
        add_block(cols, vals, gap - clearance)

        # One-sided kink slope constraints for |cos(delta)| or |sin(delta)| near 0
        if free_angles:
            kink = np.flatnonzero(np.minimum(np.abs(cd), np.abs(sd)) < 1e-8)
            if len(kink):
                for derivative in (-0.5, 0.5):
                    v = vals[kink].copy()
                    v[:, 4] = -derivative - np.where(own_i[kink], rotation[kink], 0.0)
                    v[:, 5] = derivative - np.where(own_i[kink], 0.0, rotation[kink])
                    add_block(cols[kink], v, gap[kink] - clearance)

        # Container boundary constraints [0, L + dL]^2
        indices = np.arange(n)
        dh = 0.5 * (-np.sin(theta) * np.sign(np.cos(theta)) + np.cos(theta) * np.sign(np.sin(theta)))
        aligned = (
            np.flatnonzero(np.minimum(np.abs(np.cos(theta)), np.abs(np.sin(theta))) < 1e-8)
            if free_angles
            else np.empty(0, dtype=int)
        )
        for dim in (0, 1):
            for upper in (False, True):
                slopes = [(indices, dh)] if free_angles else [(indices, None)]
                if free_angles and len(aligned):
                    slopes.extend(
                        [
                            (aligned, np.full(len(aligned), -0.5)),
                            (aligned, np.full(len(aligned), 0.5)),
                        ]
                    )
                for ids, derivative in slopes:
                    cc = np.column_stack((stride * ids + dim, np.full(len(ids), stride * n)))
                    vv = np.tile([1.0 if upper else -1.0, -1.0 if upper else 0.0], (len(ids), 1))
                    if free_angles:
                        cc = np.column_stack((cc, stride * ids + 2))
                        vv = np.column_stack((vv, derivative))
                    bb = L - p[ids, dim] - h[ids] if upper else p[ids, dim] - h[ids]
                    add_block(cc, vv, bb)

        objective = np.zeros(stride * n + 1)
        objective[-1] = 1.0
        A = coo_matrix(
            (np.concatenate(values), (np.concatenate(rows), np.concatenate(columns))),
            shape=(offset, stride * n + 1),
        ).tocsr()
        movement = np.tile(
            [step, step, min(0.025, step * 0.35)] if free_angles else [step, step], n
        )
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
                break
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
