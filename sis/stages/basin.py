"""Stage 3: Perturbation (Basin Hopping) and smooth squared-overlap penalty."""

from __future__ import annotations

import math
import time
import numpy as np
from scipy.optimize import minimize
from scipy.spatial import cKDTree

from sis.geometry import DEFAULT_CLEARANCE, normalize, repair, side


def penalty(
    flat: np.ndarray, n: int, L: float, pairs: np.ndarray
) -> tuple[float, np.ndarray]:
    """Squared SAT and wall-violation energy at fixed container side L, with analytical gradient."""
    p = np.asarray(flat, dtype=float).reshape(n, 3)
    grad = np.zeros_like(p)
    a = p[:, 2]
    c, s = np.cos(a), np.sin(a)

    overlap_sq = 0.0
    if len(pairs):
        i, j = pairs.T
        d = p[j, :2] - p[i, :2]
        ux = np.column_stack((c[i], -s[i], c[j], -s[j]))
        uy = np.column_stack((s[i], c[i], s[j], c[j]))
        pr = d[:, 0, None] * ux + d[:, 1, None] * uy
        rr = np.arange(len(i))
        choice = np.abs(pr).argmax(1)
        sign = np.sign(pr[rr, choice])
        sign[sign == 0.0] = 1.0
        vx = sign * ux[rr, choice]
        vy = sign * uy[rr, choice]

        delta = a[j] - a[i]
        cd, sd = np.cos(delta), np.sin(delta)
        radius = 0.5 * (1.0 + np.abs(cd) + np.abs(sd))
        dr = 0.5 * (-sd * np.sign(cd) + cd * np.sign(sd))
        overlap = np.maximum(0.0, radius - np.abs(pr[rr, choice]))
        weight = 2.0 * overlap
        rotation = -d[:, 0] * vy + d[:, 1] * vx
        own_i = choice < 2

        np.add.at(grad[:, 0], i, weight * vx)
        np.add.at(grad[:, 1], i, weight * vy)
        np.add.at(grad[:, 0], j, -weight * vx)
        np.add.at(grad[:, 1], j, -weight * vy)
        np.add.at(grad[:, 2], i, weight * (-dr - np.where(own_i, rotation, 0.0)))
        np.add.at(grad[:, 2], j, weight * (dr - np.where(own_i, 0.0, rotation)))
        overlap_sq = float(overlap @ overlap)

    h = 0.5 * (np.abs(c) + np.abs(s))
    dh = 0.5 * (-s * np.sign(c) + c * np.sign(s))
    low = np.maximum(0.0, h[:, None] - p[:, :2])
    high = np.maximum(0.0, p[:, :2] + h[:, None] - L)
    grad[:, :2] += 2.0 * (high - low)
    grad[:, 2] += 2.0 * (low + high).sum(1) * dh
    value = overlap_sq + float(np.sum(low * low) + np.sum(high * high))
    return value, grad.ravel()


def shake(
    p: np.ndarray,
    *,
    seed: int = 0,
    steps: int = 450,
    seconds: float = 6.0,
    clearance: float = DEFAULT_CLEARANCE,
) -> tuple[np.ndarray, dict]:
    """Structure-preserving basin proposal followed by smooth penalty refinement and repair.

    Slightly shrinks the target container size, adds zero-mean Gaussian noise to
    centres and tilted angles, minimises squared SAT/wall violations with L-BFGS-B,
    and applies exact dilation repair.
    """
    p = normalize(p)
    n = len(p)
    if n <= 1:
        return p, {"energy": 0.0, "gain": 0.0}

    L0 = side(p)
    if L0 <= 1.0 + 1e-12:
        return p, {"energy": 0.0, "gain": 0.0}

    rng = np.random.default_rng(seed)
    depth = float(rng.choice([2e-5, 8e-5, 3e-4, 1e-3]))
    L = max(1.0, L0 - depth)

    q = p.copy()
    q[:, :2] = 0.5 + (q[:, :2] - 0.5) * (L - 1.0) / (L0 - 1.0)
    tilted = np.abs(np.sin(2.0 * q[:, 2])) > 0.02
    noise = float(rng.choice([0.0002, 0.001, 0.003]))
    q[:, :2] += rng.normal(0.0, noise, q[:, :2].shape)
    if tilted.any():
        q[tilted, 2] += rng.normal(0.0, noise, int(tilted.sum()))

    pairs = cKDTree(q[:, :2]).query_pairs(
        math.sqrt(2.0) + 2.0 * math.sqrt(2.0) * 0.15 + 1e-4, output_type="ndarray"
    )
    if not len(pairs):
        return p, {"energy": 0.0, "gain": 0.0}

    start = time.monotonic()
    best: list = [math.inf, q.ravel().copy()]

    def objective(flat: np.ndarray) -> tuple[float, np.ndarray]:
        value, gradient = penalty(flat, n, L, pairs)
        if value < best[0]:
            best[0] = value
            best[1] = flat.copy()
        return value, gradient

    def stop(_: np.ndarray) -> None:
        if time.monotonic() - start > seconds:
            raise TimeoutError

    bounds = [
        (float(v) - (0.15 if k % 3 < 2 else 0.06), float(v) + (0.15 if k % 3 < 2 else 0.06))
        for k, v in enumerate(q.ravel())
    ]
    try:
        minimize(
            objective,
            q.ravel(),
            jac=True,
            method="L-BFGS-B",
            bounds=bounds,
            callback=stop,
            options={"maxiter": steps, "ftol": 1e-18, "gtol": 1e-10, "maxls": 25, "maxcor": 15},
        )
    except TimeoutError:
        pass

    trial = repair(best[1].reshape(n, 3), clearance=clearance)
    if trial is not None and side(trial) < L0 + 0.005 and best[0] < 1e-5:
        return trial, {
            "energy": best[0],
            "gain": (L0 - side(trial)) / math.sqrt(n),
            "depth": depth,
            "noise": noise,
        }
    return p, {"energy": best[0], "gain": 0.0, "depth": depth, "noise": noise}
