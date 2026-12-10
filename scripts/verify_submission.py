"""Run Stage 4 official interval-arithmetic certification on a submission CSV."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from sis.certification import MAX_N, _evaluate_puzzles_parallel, _parse_submission_csv


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("submission_csv", type=Path, help="Path to submission CSV")
    parser.add_argument(
        "--n", type=int, nargs="*", default=None, help="Optional subset of puzzle sizes to check"
    )
    args = parser.parse_args()

    text = args.submission_csv.read_text()
    puzzles = _parse_submission_csv(text)
    puzzle_ns = set(args.n) if args.n else set(range(1, MAX_N + 1))

    # Filter out global row id column if present in the parsed rows
    total, results = _evaluate_puzzles_parallel(puzzles, puzzle_ns)
    rejected = [
        {"n": n, "score": s, "reason": reason}
        for n, s, _, reason in results
        if reason != "ok"
    ]
    summary = {
        "submission": str(args.submission_csv),
        "puzzles_checked": len(puzzle_ns),
        "total_score": total,
        "rejected_count": len(rejected),
        "rejected": rejected[:20],
    }
    print(json.dumps(summary, indent=2))
    if rejected:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
