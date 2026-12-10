"""Structured seed generators and cross-n warm-start transfers (n <-> n +/- 1)."""

from __future__ import annotations

import math
import numpy as np

from sis.geometry import DEFAULT_CLEARANCE, extents, is_valid_float, normalize, repair, side


def grid_seed(n: int, clearance: float = 0.0) -> np.ndarray:
    """Standard axis-aligned k x k grid for n unit squares, where k = ceil(sqrt(n))."""
    if n <= 0:
        return np.empty((0, 3), dtype=float)
    k = math.ceil(math.sqrt(n))
    step = 1.0 + clearance
    pts = []
    for idx in range(n):
        r, c = divmod(idx, k)
        pts.append((0.5 + c * step, 0.5 + r * step, 0.0))
    return normalize(np.asarray(pts, dtype=float))


def tilted_band_seed(
    n: int, angle: float = math.pi / 4.0, clearance: float = DEFAULT_CLEARANCE
) -> np.ndarray:
    """Generate a valid packing of n squares tilted at `angle` on a rotated unit lattice.

    Selects the n lattice points whose rotated squares minimize the enclosing
    axis-aligned bounding square around the lattice origin.
    """
    if n <= 0:
        return np.empty((0, 3), dtype=float)
    if n == 1:
        return normalize(np.array([[0.5, 0.5, angle]], dtype=float))

    step = 1.0 + clearance
    c, s = math.cos(angle), math.sin(angle)
    m = math.ceil(math.sqrt(2.0 * n)) + 2
    u, v = np.meshgrid(np.arange(-m, m + 1), np.arange(-m, m + 1))
    u = u.ravel() * step
    v = v.ravel() * step
    xs = c * u - s * v
    ys = s * u + c * v

    # Rank lattice points by Chebyshev (L_inf) distance to origin so the subset
    # forms a compact axis-aligned square.
    order = np.argsort(np.maximum(np.abs(xs), np.abs(ys)), kind="stable")[:n]
    p = np.column_stack((xs[order], ys[order], np.full(n, angle)))
    return normalize(p)


def delete_one_candidates(p_plus1: np.ndarray, max_candidates: int = 8) -> list[np.ndarray]:
    """Generate n-square seeds by deleting one boundary-critical square from an (n+1)-packing.

    Squares touching the outer container walls are prioritised because removing
    them can immediately shrink the bounding side L before any LP/SLP polish.
    """
    p = normalize(p_plus1)
    m = len(p)
    if m <= 1:
        return []

    L = side(p)
    h = extents(p)
    wall_slack = np.minimum.reduce(
        [p[:, 0] - h, L - (p[:, 0] + h), p[:, 1] - h, L - (p[:, 1] + h)]
    )
    # Order by tightest wall contact first
    order = np.argsort(wall_slack, kind="stable")

    candidates: list[tuple[float, np.ndarray]] = []
    seen_sides: list[float] = []
    for idx in order[: max_candidates * 2]:
        sub = normalize(np.delete(p, idx, axis=0))
        sub_L = side(sub)
        if not any(abs(sub_L - s0) < 1e-12 for s0 in seen_sides):
            seen_sides.append(sub_L)
            candidates.append((sub_L, sub))
        if len(candidates) >= max_candidates:
            break

    candidates.sort(key=lambda item: item[0])
    return [c[1] for c in candidates]


def insert_one_candidates(
    p_minus1: np.ndarray,
    *,
    angles: tuple[float, ...] = (0.0, math.pi / 4.0),
    grid_res: int = 24,
    max_candidates: int = 4,
) -> list[np.ndarray]:
    """Generate n-square seeds by inserting a square into the largest pocket of an (n-1)-packing.

    If no strictly disjoint interior pocket exists within [0, L]^2, returns the
    best low-overlap insertion candidates (and boundary-adjacent placements) so
    Stage 3 (basin hopping / penalty) or repair can resolve them.
    """
    p = normalize(p_minus1)
    m = len(p)
    if m == 0:
        return [grid_seed(1)]

    L = side(p)
    xs = np.linspace(0.5, max(0.5, L - 0.5), grid_res)
    ys = np.linspace(0.5, max(0.5, L - 0.5), grid_res)
    gx, gy = np.meshgrid(xs, ys)
    probes = np.column_stack((gx.ravel(), gy.ravel()))

    # Score each probe by minimum Euclidean distance to existing centres (fast proxy for empty pocket)
    dists = np.linalg.norm(probes[:, None, :] - p[None, :, :2], axis=2).min(axis=1)
    top_indices = np.argsort(dists)[::-1][: max(4, max_candidates)]

    valid_out: list[tuple[float, np.ndarray]] = []
    near_out: list[tuple[float, np.ndarray]] = []

    for idx in top_indices:
        cx, cy = probes[idx]
        for ang in angles:
            cand = normalize(np.vstack((p, [[cx, cy, ang]])))
            if is_valid_float(cand, tol=1e-12):
                repaired = repair(cand)
                if repaired is not None:
                    valid_out.append((side(repaired), repaired))
            else:
                near_out.append((side(cand) - dists[idx], cand))

    # Also include a simple right-edge / top-edge append as a guaranteed valid fallback
    h_new = 0.5
    fallback = normalize(np.vstack((p, [[L + h_new + 1e-6, h_new, 0.0]])))
    valid_out.append((side(fallback), fallback))

    valid_out.sort(key=lambda item: item[0])
    near_out.sort(key=lambda item: item[0])
    combined = [c[1] for c in valid_out] + [c[1] for c in near_out]
    return combined[:max_candidates]
