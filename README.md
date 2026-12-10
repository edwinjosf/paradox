# Paradox — Packing Unit Squares in a Square

4-stage local-optimisation and interval-certification solver for packing $n = 1 \dots 1000$ rotating unit squares into the smallest axis-aligned square $[0, L]^2$.

Objective per puzzle: `score(n) = L / sqrt(n) - 1` (lower is better).

## Architecture

```
sis/
  geometry.py        Exact corners, bounding side L, SAT check, dilation repair
  seeds.py           Structured seeds (grid, tilted-band) & cross-n (n +/- 1) transfers
  stages/
    _lp_core.py      Shared sparse HiGHS trust-region LP/SLP builder
    lp.py            Stage 1: Fixed-Angle Sparse LP
    slp.py           Stage 2: Bounded Rotational SLP with kink slopes & repair
    basin.py         Stage 3: Basin Hopping (shake + squared-overlap penalty L-BFGS-B)
  certification.py   Stage 4: Official Kaggle interval-arithmetic metric (mpmath)
  solver.py          End-to-end 4-stage solver (polish_packing, optimize_packing, solve_from_scratch)
  pipeline.py        CSV I/O, target ranking, cross-n transfer & certified submission builder
scripts/
  solve.py               Solve puzzles n_start..n_end from scratch
  polish_submission.py   Improve a baseline CSV with adaptive ranking & Stage 4 certification
  verify_submission.py   Run official Stage 4 interval certification on any submission CSV
tests/                   Unit & integration tests
```

## Setup

```bash
conda activate paradox
pip install -e ".[dev]"
python -m pytest -q
```

## Usage

Polish an existing/baseline submission CSV and certify every changed puzzle:
```bash
python scripts/polish_submission.py baseline.csv submission.csv --total-seconds 300 --per-puzzle-seconds 8
```

Verify any submission CSV with the official interval-arithmetic metric:
```bash
python scripts/verify_submission.py submission.csv
```

Solve puzzles from scratch:
```bash
python scripts/solve.py 2 30 --seconds 10
```
