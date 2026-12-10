"""Tests for Stage 4 official interval-arithmetic certification and CSV pipeline."""

import pytest

from sis.pipeline import array_to_rows, build_grid_groups, polish_submission, write_submission_csv
from sis.seeds import grid_seed


def test_pipeline_without_mpmath(tmp_path):
    in_csv = tmp_path / "in.csv"
    out_csv = tmp_path / "out.csv"
    groups = {n: array_to_rows(n, grid_seed(n)) for n in range(1, 7)}
    write_submission_csv(in_csv, groups)

    report = polish_submission(
        in_csv,
        out_csv,
        targets=[2, 3, 5],
        total_seconds=8.0,
        per_puzzle_seconds=2.5,
        certify=False,
    )
    assert out_csv.exists()
    assert report["final_score"] <= report["baseline_score"]


def test_interval_certification_if_mpmath_available():
    pytest.importorskip("mpmath")
    from sis.certification import certify_packing

    ok, score, reason = certify_packing(4, grid_seed(4))
    assert ok and reason == "ok"
    assert score == pytest.approx(0.0, abs=1e-12)
