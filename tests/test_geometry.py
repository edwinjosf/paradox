"""Unit tests for sis.geometry."""

import math
import numpy as np

from sis.geometry import corners, extents, is_valid_float, normalize, repair, score_from_side, side


def test_extents_and_corners_axis_aligned():
    p = np.array([[0.5, 0.5, 0.0]])
    assert np.allclose(extents(p), [0.5])
    c = corners(p)
    assert c.shape == (1, 4, 2)
    assert np.allclose(c.min(axis=(0, 1)), [0.0, 0.0])
    assert np.allclose(c.max(axis=(0, 1)), [1.0, 1.0])
    assert math.isclose(side(p), 1.0)
    assert math.isclose(score_from_side(1, side(p)), 0.0)


def test_extents_45_degrees():
    p = np.array([[0.0, 0.0, math.pi / 4.0]])
    expected_h = math.sqrt(2.0) / 2.0
    assert np.allclose(extents(p), [expected_h])
    q = normalize(p)
    assert np.allclose(q[0, :2], [expected_h, expected_h])
    assert math.isclose(side(q), math.sqrt(2.0), rel_tol=1e-12)


def test_is_valid_and_repair():
    # Two overlapping squares at distance 0.999
    p = np.array([[0.5, 0.5, 0.0], [1.499, 0.5, 0.0]])
    assert not is_valid_float(p, tol=0.0)
    repaired = repair(p, clearance=1e-9)
    assert repaired is not None
    assert is_valid_float(repaired, tol=0.0)

    # Grossly overlapping squares (> MAX_REPAIR_DILATION) should return None
    bad = np.array([[0.5, 0.5, 0.0], [0.6, 0.5, 0.0]])
    assert repair(bad) is None
