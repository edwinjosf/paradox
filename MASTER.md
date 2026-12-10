# Paradox — Master Project File

**Purpose of this file:** Paste or reference this file in a new chat to resume work with full context. Update it after finishing each milestone or major run.

**Last updated:** 2026-12-09 (Clean-slate rework of the `paradox` codebase: 4-stage LP/SLP/Basin-Hopping/Interval-Certification pipeline, structured & cross-$n$ seed transfers, CLI scripts, and test suite.)

---

## Project Overview

**Paradox** is a geometric optimisation project for the **Kaggle *Squares in Squares* competition** (*Packing N Unit Squares into the Smallest Square*), developed by **Snigdha, Edwin, and Raghav** (Group: Paradox, Course: Z2007 — Introduction to Optimization, IIT Madras Zanzibar).

- **Problem:** For each $n = 1, 2, \dots, 1000$, pack $n$ non-overlapping unit squares (side length $1$, free to rotate) into the smallest possible axis-aligned square container $[0, L_n]^2$.
- **Decision variables:** For each square $i \in \{1, \dots, n\}$, centre coordinates $(x_i, y_i)$ and rotation angle $\theta_i$ (radians).
- **Per-puzzle score:**
  $$\text{score}(n) = \frac{L_n}{\sqrt{n}} - 1 \ge 0$$
  Lower is better. Total score is $\sum_{n=1}^{1000} \text{score}(n)$. Perfect squares ($n = k^2$) achieve $\text{score}(n) = 0$ on a plain $k \times k$ grid.
- **Dual goal:**
  1. **Maximize certified Kaggle submission score** (primary priority) by improving on a baseline CSV using our 4-stage solver + cross-$n$ transfers, while strictly certifying every change with interval arithmetic.
  2. **Clean, defensible implementation** aligned 1-to-1 with the Z2007 project report.

---

## Environment

- **OS:** macOS (Apple Silicon)
- **Repo:** `/Users/edwin/Documents/GitHub/paradox`
- **Conda env:** `paradox` (Python 3.12.16 at `/opt/homebrew/Caskroom/miniforge/base/envs/paradox/bin/python`)
- **Installed packages:** `numpy`, `scipy` (HiGHS LP + L-BFGS-B + `cKDTree`), `pandas`, `pytest`
- **Pending package:** `mpmath` (required for Stage 4 official interval-arithmetic certification; not yet installed in `paradox` — see Immediate Next Steps).
- **Always run commands inside `paradox`:**
  ```bash
  conda activate paradox
  pip install -e ".[dev]"
  ```

---

## Repo Structure (Current)

```
paradox/
├── .gitignore                 # Ignores __pycache__, *.csv, results/submissions/, results/runs/, kaggle.json
├── MASTER.md                  # This file — full project context & next steps
├── README.md                  # Quick-start setup & CLI usage
├── pyproject.toml             # Package metadata (sis v0.2.0), dependencies, pytest config
├── environment.yml            # Conda environment spec
├── sis/
│   ├── __init__.py            # Public geometry exports
│   ├── geometry.py            # Core primitives: extents, normalize, side, corners,
│   │                          #   pair_constraints (cKDTree), is_valid_float, repair (dilation)
│   ├── seeds.py               # Our additions: grid_seed, tilted_band_seed,
│   │                          #   delete_one_candidates (n+1 -> n), insert_one_candidates (n-1 -> n)
│   ├── certification.py       # Stage 4: Official Kaggle metric (float SAT pre-check +
│   │                          #   mpmath interval arithmetic + pandas CSV round-trip)
│   ├── solver.py              # High-level orchestrator: polish_packing, optimize_packing,
│   │                          #   solve_from_scratch
│   ├── pipeline.py            # CSV I/O, target ranking, cross-n transfer + Stage 4 gating
│   └── stages/
│       ├── __init__.py
│       ├── _lp_core.py        # Shared sparse HiGHS trust-region LP/SLP builder
│       ├── lp.py              # Stage 1: Fixed-Angle Sparse LP
│       ├── slp.py             # Stage 2: Bounded Rotational SLP (kink slopes + repair)
│       └── basin.py           # Stage 3: Basin Hopping (shake + squared-overlap penalty L-BFGS-B)
├── scripts/
│   ├── solve.py               # Solve puzzles n_start..n_end from scratch
│   ├── polish_submission.py   # Improve a baseline CSV with adaptive ranking & Stage 4 cert
│   └── verify_submission.py   # Run official Stage 4 interval certification on any CSV
└── tests/
    ├── test_geometry.py       # Extents, corners, 45° rotation, SAT validity, repair
    ├── test_stages.py         # Stage 1 LP, Stage 2 SLP, Stage 3 shake, solve_from_scratch(5)
    ├── test_seeds.py          # Grid/tilted-band seeds, delete-one & insert-one transfers
    └── test_certification.py  # End-to-end pipeline + mpmath interval check
```

---

## Mathematical & Algorithmic Pipeline

1. **Stage 1 — Fixed-Angle Sparse LP (`sis/stages/lp.py` via `_lp_core.py`):**
   - Holds $\theta_i$ fixed; $h_i(\theta_i)$ and $r_{ij}(\theta_i, \theta_j)$ are constants.
   - Uses `cKDTree` to prune pairs within $\sqrt{2} + 2\sqrt{2}\rho + 10^{-4}$.
   - Solves a sparse HiGHS LP in $(\Delta x, \Delta y, \Delta L)$ with trust-region radius $\rho$ and safety clearance $\varepsilon = 8 \times 10^{-11}$.
   - Adapts $\rho$: grows ($\times 1.3$, capped at `trust`) on accepted steps, shrinks ($\times 0.4$) when stalled.

2. **Stage 2 — Bounded Rotational SLP (`sis/stages/slp.py` via `_lp_core.py`):**
   - Allows $\theta_i$ to vary using first-order linearisations of $h_i(\theta_i)$, $r_{ij}$, and separating axes.
   - Adds one-sided kink slope constraints ($\pm 0.5$) when $|\cos\theta|$ or $|\sin\theta|$ is within $10^{-8}$ of $0$ (multiples of $\pi/2$).
   - Runs backtracking line search ($\alpha \in \{1, 0.5, 0.25, 0.125, 0.0625\}$) followed by `repair()` and strict $L$ decrease check.

3. **Stage 3 — Basin Hopping (`sis/stages/basin.py`):**
   - `shake()` shrinks target $L$ by `depth` $\in \{2\times 10^{-5}, 8\times 10^{-5}, 3\times 10^{-4}, 10^{-3}\}$, rescales centres, adds Gaussian noise to centres and tilted angles, and minimises `penalty()` (squared SAT + wall violations) via bounded `L-BFGS-B`.
   - Applies `repair()`, then `solver.py` re-runs Stage 1 + Stage 2 to compress the new basin.

4. **Stage 4 — Interval Certification (`sis/certification.py`):**
   - Exact Kaggle `official_metric.py` implementation: `roundtrip_rows()` via `pandas` CSV serialization, float SAT pre-check (`sort_and_sweep`), and escalating-precision `mpmath` interval arithmetic (`verify_puzzle`, `evaluate_single_puzzle`).
   - Unmodified puzzles in `polish_submission()` retain their exact original decimal strings.

5. **Our Own Additions (`sis/seeds.py` & `sis/pipeline.py`):**
   - **Tilted-band seeds (`tilted_band_seed`):** Packs $n$ squares on a rotated unit lattice ($\theta = \pi/4, \pi/6$, etc.) ranked by Chebyshev distance to minimise bounding $L$.
   - **Cross-$n$ Delete-One (`delete_one_candidates`):** Deletes boundary-critical squares from $(n+1)$-packings to seed $n$, then polishes with LP/SLP.
   - **Cross-$n$ Insert-One (`insert_one_candidates`):** Finds the largest empty pocket in $(n-1)$-packings via grid probing, inserts an $n$-th square, and polishes.
   - **Adaptive Target Ranking (`rank_targets`):** Prioritises non-square puzzles with the largest current `score(n)` gap above $\sqrt{n}$.

---

## Current Status & Verification

- **Last test run (2026-12-09):** `pytest -v` in `paradox` env → **10 passed, 1 skipped** in `1.46s`.
  - Skipped: `test_interval_certification_if_mpmath_available` (waiting on `mpmath` install).
- **CLI smoke test (2026-12-09):** `python scripts/solve.py 2 6 --seconds 2` → exited `0` (`n=5` achieved `L=2.8284271249`, `score=0.2649110641`).

---

## Immediate Next Steps

1. **Install `mpmath` and editable package in `paradox`:**
   ```bash
   conda activate paradox
   pip install mpmath
   pip install -e ".[dev]"
   python -m pytest -v
   ```
   Confirm all **11/11 tests pass** (0 skipped).
2. **Acquire/place a baseline CSV** (e.g., `baseline.csv` from the public Kaggle leader, ~22.08234) and verify it:
   ```bash
   python scripts/verify_submission.py baseline.csv
   ```
3. **Run `polish_submission.py`** with a generous time budget to harvest improvements from Stage 1–3 + cross-$n$ transfers, certified by Stage 4:
   ```bash
   python scripts/polish_submission.py baseline.csv results/submissions/submission.csv \
     --total-seconds 600 --per-puzzle-seconds 10 --report results/runs/polish_report.json
   ```
4. **Verify final submission** and submit `results/submissions/submission.csv` to Kaggle:
   ```bash
   python scripts/verify_submission.py results/submissions/submission.csv
   ```

---

## Further Steps (Score Maximization & Report)

- **Targeted multi-start basin hopping:** Run longer `per_puzzle_seconds` (e.g., 30–60s) on the top 50–100 highest-gap puzzles from `rank_targets()`.
- **Fault-line & composition seeds:** Extend `sis/seeds.py` with block-composition / fault-line constructors for medium $n$ ($20 \le n \le 200$).
- **Parallelise `polish_submission.py`:** Add `multiprocessing.Pool` across independent puzzle targets `n` to scale search throughput on multi-core CPUs.
- **Update Project Report:** Record the final certified score breakdown (Grid vs. Baseline vs. Our Solver/Cross-$n$ Contributions) and reproducible CLI commands.
