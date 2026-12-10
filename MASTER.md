# Paradox — Master Project File

**Purpose of this file:** Paste or reference this file in a new chat to resume work with full context. Update it after finishing each milestone or major run.

**Last updated:** 2026-12-10 (Baseline verified at 22.0823; polishing and stronger perturbations found no improvements; baseline matches or beats every published record for $n \le 324$. Repo pushed to GitHub.)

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
- **Installed packages:** `numpy`, `scipy` (HiGHS LP + L-BFGS-B + `cKDTree`), `pandas`, `pytest`, `mpmath` 1.4.1, and `sis` (editable install)
- **Git:** remote `https://github.com/edwinjosf/paradox.git`, branch `main`. `CLAUDE.md`, `*.csv` and `results/` are gitignored.
- **Experiments:** `experiments/` (gitignored) holds scratch experiment scripts and data, indexed in `experiments/README.md`. Workflow: try ideas on a throwaway branch; if nothing improves, delete the branch and keep the scripts in `experiments/`; if something improves the certified score, consider merging it into `sis/`.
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

- **Tests (2026-12-10):** `python -m pytest -q` → **11 passed** (mpmath installed, no skips).
- **Submissions (local, gitignored):**
  | File | Verified score | Notes |
  |---|---|---|
  | `results/submissions/grid.csv` | 28.9377 | Trivial grid for all n; all 1000 certified. Worst valid score. |
  | `baseline.csv` | **22.0823** | Public baseline; all 1000 certified. **Submitted to Kaggle (2026-12-10): 22.0823435163**, matching the local verifier (22.082343516308566) to 10 decimals. |
  | `results/submissions/merged_v1.csv` | **22.0771326196** | Certified best-of merge: baseline (910 n) + public feed AHFE0924/Squares-Feeder `latest_public.csv` of 2026-12-10 (90 n). Official verifier: 22.07713261964606, 0/1000 rejected. Rebuilt byte-for-byte by `python -I experiments/merge_sources.py OUT baseline=baseline.csv feed=experiments/sources/feed_latest_public_2026-12-10.csv` (SHA-256 `9ef765bc…`). `best.csv` is the same file, kept current by `experiments/refresh.py`. |
- `verify_submission.py` takes ~1.5 min for 1000 puzzles.
- `polish_submission.py` now prints timestamped progress to stderr (`--quiet` turns it off).

## Findings (2026-12-10)

1. **Polishing the baseline finds nothing.** A 600 s run (10 s/puzzle) and a 60 s/puzzle run on the top-10 ranked targets accepted 0 changes. Causes found:
   - Baseline squares touch exactly (gap 0); the solver's 8e-11 clearance plus `repair()` dilation costs 1e-10 to 1e-9 in L, and acceptance thresholds were 1e-10/1e-12.
   - `optimize_packing` caps work (≤5 s polish, ≤4 s shake, fixed hop count), so large `--per-puzzle-seconds` budgets went mostly unused (~0.2 s/puzzle).
   - Fixing both (clearance 1e-14, budget-filling hops, MIN_GAIN 1e-13) on a branch **still gave 0 gains** on n = 11, 17, 22, 43, 56, 68 and 419, so the branch was discarded. The Stage 1 LP solves to optimality with ΔL = 0 at n = 56: the baseline packings are genuine local optima.
2. **Stronger basin hopping also fails.** Scratch experiment (60 s/n on n = 17, 22, 43, 68; 180–770 tries each): large noise (σ up to 0.1), angle swaps, rotating n/8 squares by ±0.4 rad, re-randomising a local cluster; target L shrunk by 1e-3 to 3e-2; L-BFGS-B relax (3000 iters) → repair → LP/SLP → certify. Zero wins. Best residual overlap energy is the same for every move type and scales as ≈1e-6·(shrink/1e-3)², i.e. every attempt relaxes back into the same basin.
3. **Baseline vs published records** (David Ellsworth's update of Friedman's *Squares in Squares* table, https://kingbird.myphotos.cc/packing/squares_in_squares.html): for all n ≤ 324 (unlisted n use the trivial ⌈√n⌉ record), the baseline is **never worse** than the record. It equals it on 239 n and **beats** it on 86 (e.g. n = 51, 84, 103, 108, 126, 176). Record values for n = 109–239 were taken from a summary of the page and are less certain. No records were available for 324 < n ≤ 1000, apart from n = 626 (equal).
4. **Structural seeds for n > 324 cannot beat the baseline** (scripts in `experiments/`):
   - The baseline is already closed under *strip extension* (a packing of side s plus an L-shaped 1-wide strip gives side s+1 with ⌊s⌋+⌊s+1⌋ more squares; block composition reduces to repeated strips) and under *deletion* (L is monotone in n).
   - Göbel strips (types 1 and 2) and Göbel squares (formulas from Ellsworth's pages), plus the trivial grid, closed under strip extension and deletion: total **24.14** vs baseline 22.08. They tie the baseline on 483 n and never beat it.
   - Hole exploitation: for the 257 n > 324 where L(n) = L(n+1), deleting an edge or random square from the (n+1) packing and running LP+SLP (clearance 1e-14) gave no gain on the 8 n tested (325, 345–351).
   - Conclusion: the baseline sits well beyond known constructions; beating it would need substantially new methods or heavy compute, not seeds.
5. **Internet survey + new methods (2026-12-10)** (scripts in `experiments/`):
   - Public competitor repos show the public frontier ≈ **22.08** (= our baseline) and leaderboard #1 ≈ 22.035. The remaining ~0.05 sits in n = K²+m, K ≥ 25, m ≈ 10–30, where private teams use **tilted-stick bands** with optimised band ends. Other public methods (NPT hard-particle MC, soft-to-rigid compression, GPU penalty search, contact LP) only gain on weaker packings.
   - **Stage 1+2 exhausted:** LP+SLP over all 969 non-square n found 6 certified gains totalling 6e-10 score. Baseline packings are jammed (e.g. n=645: 1630/1965 neighbour pairs in contact; best SLP step ~6e-10).
   - **Tilted-stick bands:** our construction (upright core + top/right bands, partial-stick ends) is valid but needs L 0.07–0.11 larger than the baseline; at the baseline's L it fits 5–18 extra squares vs the baseline's 10–25. Polishing (+0.001–0.009) and greedy pocket insertion (+0 squares) don't close it. Without end losses bands would fit 25–42, so the deficit is entirely band ends / the band corner, which need purpose-designed end gadgets.
   - **Band-end gadget search** (`gadget.py`, `gadget_wide.py`): end windows of 7 and 10 units, pattern fixed beyond, random restarts minimising overlap (every free pair checked; a first version only checked initially-near pairs and gave false positives with ~1-unit overlaps). +1 square fits at 3 of the 4 end types, +2 at none. Totals: K=28 m=20 reaches 14+2 = 16 extra squares (baseline 20), K=30 m=20 reaches 13+4 = 17 (baseline 20). +2 per end everywhere would have beaten the baseline at K=28. Conclusion: band ends need structured (non-random) gadget design; random search does not find them.
   - **Grader note** (from competitor repos): exact contacts at non-dyadic coordinates can fail certification; always certify the float64 values Kaggle parses.
6. **Target ranking is misleading.** `rank_targets` sorts by L/√n − 1, so it picks small n (2, 3, 5, 6, 7, 10 ...) that are proven optimal and can never improve.
7. **Public frontier and record structure (branch `experiment/explore`, scripts in `experiments/`, index in `experiments/README.md`):**
   - The public frontier is the AHFE0924 feed (scrapes every public notebook every 4 h). Merging it with the baseline gives **22.0771326196**: +0.0052 from 90 feed puzzles; the baseline keeps 909 puzzles where the feed is ~3e-9 looser (its dilation). This is ~9e-8 below the feed's own auto-submission. GeiserX, bestbryant, Minuii, DigitalEuan, ZQ, evand and Ellsworth's catalogue add nothing.
   - Leaderboard (2026-12-10): #1 "Cats and boxes" 22.0282, #2 22.0360, #3 22.0390. The per-puzzle world-record table (host snapshot v70, via yaracao01's gap map → `experiments/worldL.json`) sums to 22.0280.
   - **354 gap puzzles** (score gap 0.0491); 96% of it at n > 324. In every one, our (n−1) packing fits inside the record side (median slack 0.0126): each record fits exactly one more square at that side. Only 5 of the 354 record values are strip-extension lifts and none are deletions, so they are one-off per-n packings, not one family. Gaps appear at nearly every m for each K ≥ 19 (e.g. m=1: record f falls from 0.5329 at K=19 to 0.4895 at K=31; ours from 0.5355 to 0.5032).
   - Gap layouts (plots in `experiments/plots/`): one or two tilted grains at ~21–29° (or 61–69°) or 45°, spanning the box or L-shaped along two walls, inside an upright crystal whose columns are slip-shifted and partly twisted by 1–2.5°; odd-angle squares fill the grain edges.
8. **Ways to add the +1 square, all negative (2026-12-10):**
   - *Layout generator* (`gen2.py`): upright staircase + tilted grain filled row by row exactly (greedy over forbidden intervals, slip lines) + upright pocket fill. Positive control n=234 at the feed's 15.8046: 229 vs 234. Holding the feed's own uprights fixed, it rebuilds only 89/101 (n=234) and 232/244 (n=730) tilted squares: real grains are relaxed (angle drifts ~1°) and edge-decorated, which an exact lattice cannot express.
   - *Generate shrunk, then relax* (`relax.py`): residual overlap 0.01–0.03.
   - *+1 insertion window* (`insert.py`) and *ruin-and-recreate* (`ruin.py`): controls fail (energies 0.015–0.03 and 2e-5); 0 gains on 206, 269, 271.
   - *C simulated annealing* (`sa/sa.c`, ~3M moves/s, 15,000× ruin.py): fixed-side control n=90 (grid → 9.99404) stalls at E≈3e-5 after 6e8 moves. Fixed side on the six smallest gaps (155, 206, 232, 266, 269, 372) at 30% and 100% of the gap: 0/24 feasible.
   - *Compression SA from (n+k) minus k squares* (`sa/sa2.c`, Ellsworth's recipe): 305−2 only reaches 17.94567 (our 303 is 17.9018); 305−1 does not shrink. Vacancies cannot shorten every row/column, so they don't move L.
   - *K²+1 family* (13 gap puzzles, ≈0.003): the records fall smoothly with K (f = 0.5329 at K=19 to 0.4895 at K=31; ours 0.5355 to 0.5032), yet in area the record saves < 0.5 unit (n=842: waste 27.97 vs our 28.45). Our layouts are one leaning band of ≈22° rows through an upright crystal; ~12 of the waste sits at band edges, ~15 in the f-gaps of columns outside the band. Three band generators (`band1/2/3.py`: rigid lattice, sliding rows, parallelogram band with staircase stacks) never beat the plain K² grid at our side; per-column balance for a crossing band is ≈ −0.23 (slope triangle tanθ + stack rounding outweigh f). Generate-at-larger-s + LP/SLP: 626 at 25.7 → 25.6576 (ours 25.5118). Inverse strip extension over all packings: 0 gains.
   - Conclusion: the remaining 0.049 needs new layouts (grain angle/placement plus relaxed, decorated boundaries), not local search from our packings or exact-lattice generators. Every public team reports the same wall.

---

## Immediate Next Steps

1. ~~Submit `baseline.csv`~~: done 2026-12-10, leaderboard score 22.0823435163.
2. **Submit `results/submissions/merged_v1.csv`** (22.0771326196) and record its Kaggle score here.
3. **Hold position:** every few days run `python -I experiments/refresh.py` (downloads the public feed, merges, replaces `best.csv` only on a certified improvement) and submit `best.csv` if it improves.
4. **Report:** document the 4-stage method, the grid → baseline scores, and the negative results above (Findings 1–6) as evidence the baseline is at or beyond the state of the art for n ≤ 324.

---

## Further Steps (only if chasing score)

- Any remaining gain is most plausibly at **n > 324**, where no published records exist to compare against. Candidate approach: structural seeds (fault-line / block-composition constructions) solved from scratch and compared per n with the baseline.
- If polishing is revisited, rank targets by gap to a reference packing rather than by L/√n − 1, and skip proven-optimal n.
