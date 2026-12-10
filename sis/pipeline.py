"""End-to-end submission pipeline: CSV I/O, cross-n transfer, polish, and Stage 4 certification."""

from __future__ import annotations

import csv
import json
import math
import sys
import time
from pathlib import Path
import numpy as np

from sis.geometry import is_valid_float, score_from_side, side
from sis.seeds import delete_one_candidates, grid_seed, insert_one_candidates
from sis.solver import optimize_packing, polish_packing


def read_submission_csv(path: str | Path) -> dict[int, list[dict[str, str]]]:
    """Read a Kaggle submission CSV into {n: [row_dict, ...]} preserving exact decimal strings."""
    groups: dict[int, list[dict[str, str]]] = {}
    with Path(path).open(newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"id", "n", "square_id", "x", "y", "angle"}
        if not required <= set(reader.fieldnames or []):
            raise ValueError(f"Missing required columns in {path}")
        for index, row in enumerate(reader):
            n = int(row["n"])
            if int(row["id"]) != index or not 1 <= n <= 1000:
                raise ValueError(f"Invalid row id={row['id']} or n={row['n']}")
            groups.setdefault(n, []).append(row)
    for n, rows in groups.items():
        if len(rows) != n or [int(r["square_id"]) for r in rows] != list(range(n)):
            raise ValueError(f"Incomplete or unordered puzzle {n}")
    return groups


def write_submission_csv(path: str | Path, groups: dict[int, list[dict[str, str]]]) -> Path:
    """Write {n: rows} to a Kaggle submission CSV with sequential global row IDs."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["id", "n", "square_id", "x", "y", "angle"])
        writer.writeheader()
        index = 0
        for n in sorted(groups):
            for row in groups[n]:
                writer.writerow(
                    {
                        "id": index,
                        "n": row["n"],
                        "square_id": row["square_id"],
                        "x": row["x"],
                        "y": row["y"],
                        "angle": row["angle"],
                    }
                )
                index += 1
    return out


def rows_to_array(rows: list[dict[str, str]]) -> np.ndarray:
    """Convert CSV row dicts to an (n, 3) float64 array."""
    return np.array([[float(r[k]) for k in ("x", "y", "angle")] for r in rows], dtype=float)


def array_to_rows(n: int, packing: np.ndarray) -> list[dict[str, str]]:
    """Convert an (n, 3) array to CSV row dicts using repr() for full float64 precision."""
    return [
        {
            "n": str(n),
            "square_id": str(i),
            "x": repr(float(pt[0])),
            "y": repr(float(pt[1])),
            "angle": repr(float(pt[2])),
        }
        for i, pt in enumerate(packing)
    ]


def build_grid_groups(max_n: int = 1000) -> dict[int, list[dict[str, str]]]:
    """Generate a complete baseline dictionary using trivial grid packings for n=1..max_n."""
    return {n: array_to_rows(n, grid_seed(n)) for n in range(1, max_n + 1)}


def _is_perfect_square(n: int) -> bool:
    r = math.isqrt(n)
    return r * r == n


def rank_targets(groups: dict[int, list[dict[str, str]]]) -> list[int]:
    """Rank non-perfect-square puzzles by current score (highest gap above sqrt(n) first)."""
    scored = []
    for n, rows in groups.items():
        if _is_perfect_square(n):
            continue
        p = rows_to_array(rows)
        scored.append((score_from_side(n, side(p)), n))
    scored.sort(reverse=True)
    return [n for _, n in scored]


def polish_submission(
    input_path: str | Path,
    output_path: str | Path,
    *,
    targets: list[int] | None = None,
    total_seconds: float = 120.0,
    per_puzzle_seconds: float = 6.0,
    seed: int = 42,
    certify: bool = True,
    cross_n: bool = True,
    verbose: bool = False,
) -> dict:
    """Improve a submission CSV using LP/SLP, Basin Hopping, Cross-n transfers, and Stage 4 cert.

    Unmodified puzzles retain their exact original decimal strings.
    With ``verbose``, progress lines are written to stderr (flushed) as puzzles are processed.
    """

    def log(msg: str) -> None:
        if verbose:
            print(f"[{time.monotonic() - started:7.1f}s] {msg}", file=sys.stderr, flush=True)

    if certify:
        from sis.certification import certify_packing

    started = time.monotonic()
    original = read_submission_csv(input_path)
    groups = {n: [r.copy() for r in rows] for n, rows in original.items()}

    baseline_scores = {n: score_from_side(n, side(rows_to_array(rows))) for n, rows in original.items()}
    current_scores = baseline_scores.copy()

    target_list = targets if targets is not None else rank_targets(groups)
    log(f"baseline score {math.fsum(baseline_scores.values()):.10f}; {len(target_list)} targets")
    accepted: list[dict] = []

    def try_admit(n: int, candidate: np.ndarray, mode: str) -> bool:
        if len(candidate) != n or not is_valid_float(candidate, tol=0.0):
            return False
        cand_score = score_from_side(n, side(candidate))
        if cand_score >= current_scores[n] - 1e-12:
            return False
        if certify:
            ok, cert_score, reason = certify_packing(n, candidate)
            if not ok or cert_score >= current_scores[n] - 1e-12:
                return False
            new_score = cert_score
        else:
            new_score = cand_score

        before = current_scores[n]
        groups[n] = array_to_rows(n, candidate)
        current_scores[n] = new_score
        log(f"  n={n} {mode}: {before:.10f} -> {new_score:.10f} (gain {before - new_score:.3e})")
        accepted.append(
            {
                "n": n,
                "mode": mode,
                "before": before,
                "after": new_score,
                "gain": before - new_score,
            }
        )
        return True

    for idx, n in enumerate(target_list):
        if time.monotonic() - started >= total_seconds:
            break
        if n not in groups or _is_perfect_square(n):
            continue

        budget = min(per_puzzle_seconds, total_seconds - (time.monotonic() - started))
        if budget < 0.3:
            break

        log(
            f"[{idx + 1}/{len(target_list)}] n={n} score={current_scores[n]:.10f} "
            f"accepted={len(accepted)} total_gain={math.fsum(baseline_scores.values()) - math.fsum(current_scores.values()):.3e}"
        )
        incumbent = rows_to_array(groups[n])
        # 1. Direct 4-stage polish + basin hopping on incumbent
        cand, _ = optimize_packing(
            incumbent,
            seed=seed + n,
            seconds=budget * (0.65 if cross_n else 1.0),
            basin_hops=2,
        )
        try_admit(n, cand, "lp_slp_basin")

        # 2. Cross-n transfer: delete-one from (n + 1)
        if cross_n and (n + 1) in groups and (time.monotonic() - started) < total_seconds:
            p_plus1 = rows_to_array(groups[n + 1])
            for sub_idx, del_seed in enumerate(delete_one_candidates(p_plus1, max_candidates=3)):
                if side(del_seed) < side(rows_to_array(groups[n])) + 0.05:
                    polished = polish_packing(
                        del_seed,
                        seed=seed + n * 10 + sub_idx,
                        seconds=min(1.5, budget * 0.2),
                    )
                    try_admit(n, polished, "cross_n_delete")

        # 3. Cross-n transfer: insert-one from (n - 1)
        if cross_n and (n - 1) in groups and (time.monotonic() - started) < total_seconds:
            p_minus1 = rows_to_array(groups[n - 1])
            for sub_idx, ins_seed in enumerate(insert_one_candidates(p_minus1, max_candidates=2)):
                if is_valid_float(ins_seed, tol=0.0):
                    polished = polish_packing(
                        ins_seed,
                        seed=seed + n * 10 + 50 + sub_idx,
                        seconds=min(1.5, budget * 0.2),
                    )
                    try_admit(n, polished, "cross_n_insert")

    log(f"writing {output_path}")
    write_submission_csv(output_path, groups)
    baseline_total = math.fsum(baseline_scores.values())
    final_total = math.fsum(current_scores.values())
    report = {
        "input_path": str(input_path),
        "output_path": str(output_path),
        "baseline_score": baseline_total,
        "final_score": final_total,
        "gain": baseline_total - final_total,
        "accepted_count": len(accepted),
        "changed_puzzles": sorted({a["n"] for a in accepted}),
        "accepted": accepted,
        "elapsed_seconds": time.monotonic() - started,
        "certified": certify,
    }
    return report
