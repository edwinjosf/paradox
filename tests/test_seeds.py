"""Unit tests for structured seeds and cross-n warm-start transfers."""

import math
import numpy as np

from sis.geometry import is_valid_float, side
from sis.seeds import (
    delete_one_candidates,
    grid_seed,
    insert_one_candidates,
    tilted_band_seed,
)


def test_grid_and_tilted_band_seeds_valid():
    for n in (1, 2, 3, 5, 10, 17):
        g = grid_seed(n)
        assert g.shape == (n, 3)
        assert is_valid_float(g, tol=0.0)

        t = tilted_band_seed(n, angle=math.pi / 4.0)
        assert t.shape == (n, 3)
        assert is_valid_float(t, tol=0.0)


def test_delete_one_and_insert_one_candidates():
    p9 = grid_seed(9)
    del_cands = delete_one_candidates(p9, max_candidates=4)
    assert len(del_cands) >= 1
    for c in del_cands:
        assert c.shape == (8, 3)
        assert is_valid_float(c, tol=0.0)

    # A 3x3 grid with one corner missing has an obvious pocket for insert-one
    p8_hole = np.delete(p9, 8, axis=0)
    ins_cands = insert_one_candidates(p8_hole, max_candidates=3)
    assert len(ins_cands) >= 1
    assert any(is_valid_float(c, tol=0.0) and side(c) <= 3.0 + 1e-5 for c in ins_cands)
