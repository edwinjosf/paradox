"""Solve puzzles n_start..n_end from scratch using structured seeds and the 4-stage solver."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from sis.pipeline import array_to_rows, build_grid_groups, write_submission_csv
from sis.solver import solve_from_scratch


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("n_start", type=int, help="First puzzle n to solve")
    parser.add_argument("n_end", type=int, help="Last puzzle n to solve (inclusive)")
    parser.add_argument("--seconds", type=float, default=10.0, help="Seconds per puzzle")
    parser.add_argument("--seed", type=int, default=42, help="Base RNG seed")
    parser.add_argument("--output", type=Path, default=None, help="Optional output submission CSV")
    args = parser.parse_args()

    groups = build_grid_groups(max_n=1000) if args.output else {}
    results = []
    for n in range(args.n_start, args.n_end + 1):
        packing, info = solve_from_scratch(n, seed=args.seed + n, seconds=args.seconds)
        results.append(info)
        if args.output:
            groups[n] = array_to_rows(n, packing)
        print(
            f"n={n:4d}  L={info['final_L']:.10f}  score={info['score']:.10f}  "
            f"({info['elapsed']:.2f}s)",
            flush=True,
        )

    if args.output:
        write_submission_csv(args.output, groups)
        print(f"Wrote submission to {args.output}")
    else:
        print(json.dumps({"solved": len(results)}, indent=2))


if __name__ == "__main__":
    main()
