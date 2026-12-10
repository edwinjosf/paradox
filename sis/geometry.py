"""Core geometric primitives, SAT overlap checks, and dilation repair.

A packing is an (n, 3) float64 array where each row is (x, y, theta),
representing the centre coordinates and rotation angle (in radians) of a unit square.
"""

from __future__ import annotations

import math
import numpy as np
from scipy.spatial import cKDTree

DEFAULT_CLEARANCE = 8e-11
MAX_REPAIR_DILATION = 1.003


def extents(p: np.ndarray) -> np.ndarray:
    """Return half-width h_i(theta_i) = 0.5 * (|cos theta_i| + |sin theta_i|) for each square."""
    p = np.asarray(p, dtype=float)
    return 0.5 * (np.abs(np.cos(p[:, 2])) + np.abs(np.sin(p[:, 2])))


def normalize(p: np.ndarray) -> np.ndarray:
    """Shift centres so the bounding box starts at (0, 0)."""
    q = np.array(p, dtype=float, copy=True)
    if len(q) == 0:
        return q
    h = extents(q)[:, None]
    q[:, :2] -= (q[:, :2] - h).min(axis=0)
    return q


def side(p: np.ndarray) -> float:
    """Return the enclosing axis-aligned square side length L."""
    p = np.asarray(p, dtype=float)
    if len(p) == 0:
        return 0.0
    h = extents(p)[:, None]
    span = (p[:, :2] + h).max(axis=0) - (p[:, :2] - h).min(axis=0)
    return float(np.max(span))


def score_from_side(n: int, L: float) -> float:
    """Return the per-puzzle competition score L / sqrt(n) - 1."""
    return float(L / math.sqrt(n) - 1.0)


def corners(p: np.ndarray) -> np.ndarray:
    """Return the (n, 4, 2) corner coordinates of all unit squares."""
    p = np.asarray(p, dtype=float)
    c = np.cos(p[:, 2])
    s = np.sin(p[:, 2])
    # Local corners in CCW order: (+0.5, +0.5), (-0.5, +0.5), (-0.5, -0.5), (+0.5, -0.5)
    dx = 0.5 * np.array([1.0, -1.0, -1.0, 1.0])
    dy = 0.5 * np.array([1.0, 1.0, -1.0, -1.0])
    cx = p[:, 0:1] + c[:, None] * dx - s[:, None] * dy
    cy = p[:, 1:2] + s[:, None] * dx + c[:, None] * dy
    return np.stack((cx, cy), axis=-1)


def pair_constraints(
    p: np.ndarray, radius: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Find nearby pairs within `radius` and compute their 4 SAT projections and support widths.

    Returns (pairs, ux, uy, projection, support) where:
      - pairs: (m, 2) int array of indices (i < j)
      - ux, uy: (m, 4) unit normal components for the 4 candidate axes (2 from i, 2 from j)
      - projection: (m, 4) signed centre-difference projections a^T (c_j - c_i)
      - support: (m,) separation width r_ij = 0.5 * (1 + |cos(dtheta)| + |sin(dtheta)|)
    """
    p = np.asarray(p, dtype=float)
    if len(p) < 2:
        empty_pairs = np.empty((0, 2), dtype=int)
        empty4 = np.empty((0, 4), dtype=float)
        return empty_pairs, empty4, empty4, empty4, np.empty(0, dtype=float)

    pairs = cKDTree(p[:, :2]).query_pairs(radius, output_type="ndarray")
    if len(pairs) == 0:
        empty4 = np.empty((0, 4), dtype=float)
        return pairs, empty4, empty4, empty4, np.empty(0, dtype=float)

    i, j = pairs.T
    a = p[:, 2]
    c, s = np.cos(a), np.sin(a)
    ux = np.column_stack((c[i], -s[i], c[j], -s[j]))
    uy = np.column_stack((s[i], c[i], s[j], c[j]))
    d = p[j, :2] - p[i, :2]
    projection = d[:, 0, None] * ux + d[:, 1, None] * uy
    delta = a[j] - a[i]
    support = 0.5 * (1.0 + np.abs(np.cos(delta)) + np.abs(np.sin(delta)))
    return pairs, ux, uy, projection, support


def is_valid_float(p: np.ndarray, tol: float = 0.0) -> bool:
    """Check whether all pairs are separated by at least `support - tol` in float SAT."""
    p = np.asarray(p, dtype=float)
    if len(p) < 2:
        return True
    if not np.all(np.isfinite(p)):
        return False
    pairs, _, _, projection, support = pair_constraints(p, math.sqrt(2.0) + 1e-4)
    if len(pairs) == 0:
        return True
    max_sep = np.abs(projection).max(axis=1)
    return bool(np.all(max_sep >= support - tol))


def repair(p: np.ndarray, clearance: float = DEFAULT_CLEARANCE) -> np.ndarray | None:
    """Dilate centres (never unit-square sides) to enforce >= `clearance` separation.

    Returns None if the required dilation exceeds MAX_REPAIR_DILATION.
    """
    q = normalize(p)
    if len(q) < 2:
        return q
    pairs, _, _, projection, support = pair_constraints(q, math.sqrt(2.0) + 1e-5)
    if len(pairs):
        distance = np.abs(projection).max(axis=1)
        factor = float(np.max((support + clearance) / np.maximum(distance, 1e-30)))
        if factor > MAX_REPAIR_DILATION:
            return None
        q[:, :2] *= max(1.0, factor)
    return normalize(q)
