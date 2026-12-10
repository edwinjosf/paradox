"""Polish an existing/baseline submission CSV with LP/SLP, Basin Hopping, and Cross-n transfers."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from sis.pipeline import polish_submission


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_csv", type=Path, help="Input baseline submission CSV")
    parser.add_argument("output_csv", type=Path, help="Output improved submission CSV")
    parser.add_argument("--total-seconds", type=float, default=120.0, help="Total search budget")
    parser.add_argument("--per-puzzle-seconds", type=float, default=6.0, help="Budget per puzzle")
    parser.add_argument("--targets", type=int, nargs="*", default=None, help="Optional specific n list")
    parser.add_argument("--no-certify", action="store_true", help="Skip mpmath interval check")
    parser.add_argument("--no-cross-n", action="store_true", help="Disable cross-n transfers")
    parser.add_argument("--seed", type=int, default=42, help="Base RNG seed")
    parser.add_argument("--quiet", action="store_true", help="Suppress progress lines on stderr")
    parser.add_argument("--report", type=Path, default=None, help="Optional JSON report path")
    args = parser.parse_args()

    report = polish_submission(
        args.input_csv,
        args.output_csv,
        targets=args.targets,
        total_seconds=args.total_seconds,
        per_puzzle_seconds=args.per_puzzle_seconds,
        seed=args.seed,
        certify=not args.no_certify,
        cross_n=not args.no_cross_n,
        verbose=not args.quiet,
    )
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
