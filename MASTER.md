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
- **Kaggle CLI:** `kaggle` 2.2.5 (+ `six`) installed in `paradox` on 2026-12-13 for reading public notebooks. It is a research tool, not a solver dependency, so it is not in `environment.yml`. Credentials are set up by the user (`kaggle auth login`, or a token in `~/.kaggle/access_token`); never commit or print them.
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
  | `results/submissions/merged_v1.csv` | **22.0771326196** | Certified best-of merge: baseline (910 n) + public feed AHFE0924/Squares-Feeder `latest_public.csv` of 2026-12-10 (90 n). Official verifier: 22.07713261964606, 0/1000 rejected. Rebuilt byte-for-byte by `python -I experiments/merge_sources.py OUT baseline=baseline.csv feed=experiments/sources/feed_latest_public_2026-12-10.csv` (SHA-256 `9ef765bc…`). **Kaggle (2026-12-10): 22.0771326196.** |
  | `results/submissions/merged_v2.csv` | **22.0752008543** | `refresh.py` 2026-12-10 19:51Z: +95 feed puzzles (8 reach the world record). Verifier 22.075200854334767, 0 rejected (SHA-256 `f4a6c507…`). **Kaggle (2026-12-10): 22.0752008543.** |
  | `results/submissions/merged_v3.csv` | **22.0748627303** | `refresh.py` 2026-12-11 19:18Z: +38 feed puzzles (2 reach the record; min pair gap 1e-10). Verifier 22.074862730276216, 0 rejected (SHA-256 `5294e24b…`). **Kaggle (2026-12-11): 22.0748627302.** |
  | `results/submissions/merged_v4.csv` | **22.0732098448** | `daily_refresh.sh` 2026-12-13 20:35Z: +74 feed puzzles (n=745 reaches the record); score gap to the record table 0.0468 → 0.0452. Verifier 22.0732098448, 0 rejected (SHA-256 `94306c80…`). **Kaggle (2026-12-13): 22.0732098447.** |
  | `results/submissions/merged_v5.csv` | **22.0730230820** | 2026-12-13: merged_v4 + the `submission.csv` outputs of three public Kaggle notebooks fetched with the Kaggle CLI (goodpjw2008 *Hopper Records*, kalidenaiarys *22.0730238494*, proamari *Anatomy of the Best Packings*), via `refresh.py --no-download --extra`. Real gains on 3 puzzles (805: 1.2e-4, 500: 6.7e-5, 793: 8e-7); 303 more are tighter clearance margins (7e-8 in total). Verifier 22.073023082036023, 0 rejected (SHA-256 `291bb973…`). **Kaggle (2026-12-13, via the CLI): 22.0730230820.** |
  | `results/submissions/merged_v6.csv` | **22.0727253533** | `daily_refresh.sh` 2026-12-14 06:08Z: +8 puzzles from the new Hopper Records output (199, 210, 264, 298, 500, 696, 793, 843). Verifier 22.0727253533, 0 rejected (SHA-256 `24a866ee…`). **Kaggle (2026-12-14, via the CLI): 22.0727253532; rank 172 (it had slipped to 247 overnight on v5).** |
  | `results/submissions/merged_v7.csv` | **22.0726850373** | First refresh with the 9-notebook list (2026-12-14 06:37Z): kmmmvs 18 puzzles, jazivxt 5, prvsiyan 1, seddiktrk 1; real gains on 2 (925, 730), the rest margin trims. Verifier 22.0726850373, 0 rejected (SHA-256 `40299194…`). **Kaggle (2026-12-14, via the CLI): 22.0726850373; rank 162 of 3,099.** |
  | `results/submissions/merged_v8.csv` | **22.0723698299** | Ladder climbs (`experiments/climb.py`, 2026-12-14): 308 (from 273), 707 (from 654), 749 (from 694), 866 (from 807), then a deeper re-run (targets 25/40/60% toward the record, 4 cut pairs, 2 seeds) lowering 707, 749, 866 again; gain 3.15e-4 over v7. Verifier 22.0723698299, 0 rejected (SHA-256 `feab6556…`). Identical to `best.csv`. **Kaggle (2026-12-14, via the CLI): 22.0723698298; rank 141 of 3,105.** |
  | `results/submissions/merged_v9.csv` | **22.0723503298** | 2026-12-15: `best.csv` after v8 = the 762 climb (8.8e-6) + `daily_refresh.sh` 04:49Z (Hopper Records 20 puzzles, kalidenaiarys 3, prvsiyan 2; real gains 696, 785, 761, 730, 748; 6.0e-6) + seddiktrk re-fetched at 05:16Z (5 puzzles, 4.8e-7) + climb round 4 (747 from 692, 4.2e-6). 1.95e-5 over v8. kmmmvs's latest run had no output. Verifier 22.0723503298, 0 rejected (SHA-256 `31dd7cb6…`). **Kaggle (2026-12-15, via the CLI): 22.0723503298; rank 169 of 3,135** (v8 had slipped to 166 of 3,133 overnight). |
  | `results/submissions/merged_v10.csv` | **22.0701375968** | `daily_refresh.sh` 2026-12-15 20:05Z: +50 puzzles, 48 of them from the new Hopper Records output (notebook now *lb-22-07043*), 1 each from malyshevdanil, seddiktrk, kalidenaiarys; gain 2.21e-3 over v9, the largest single refresh so far. Verifier 22.070137596775414, 0 rejected (SHA-256 `1b31f2f5…`). **Kaggle (2026-12-15, via the CLI): 22.0701375967; rank 100 of 3,163.** |
  | `results/submissions/merged_v11.csv` | **22.0697001675** | `daily_refresh.sh` 2026-12-16 05:52Z on top of `best.csv` (v10 + our 553 climb): +50 puzzles, Hopper Records 34, jazivxt *Boxed In Sub* 15, feed 2, kmmmvs 1 (seddiktrk download failed, skipped); gain 4.08e-4. Verifier 22.0697001675, 0 rejected (SHA-256 `a588a4cf…`). **Kaggle (2026-12-16, via the CLI): 22.0697001675; rank 104 of 3,179.** |
  | `results/submissions/merged_v12.csv` | **22.0696184950** | `daily_refresh.sh` 2026-12-16 18:06Z: +32 puzzles, Hopper Records 27 (notebook now *lb-22-06981*), dennis6886 5; gain 8.17e-5 over v11. seddiktrk download failed (second refresh in a row). Verifier 22.0696184950, 0 rejected (SHA-256 `cf2e9268…`). Not yet submitted. |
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

9. **Findings (2026-12-11):**
   - *Feed refreshes* added +0.0019 (95 n) and +0.0003 (38 n), so the gap is now **348 puzzles / 0.0468** (largest single gap 0.0006, n=738). The feed's `live-1/2/3` branches (the owner's own optimizer) are frozen since 2026-11-20 at 22.108 and beat us nowhere. Its per-n `sources.tsv` is not public, so we cannot tell which notebook produced each new record.
   - *SA rerun with polishing of near-feasible ends* (`sa_batch.py --finish-E 1e-9`, 8 gap puzzles × frac 0.1/0.3, 3e8 moves): 0/16. Runs end at E ≈ 1e-11 to 2e-6, which is no better than simply scaling the start packing down. The four that reached E < 1e-9 (206, 269 ×2, 372) have record gaps of only 2e-5 to 2e-4, so the repair dilation used up the whole margin.
   - *Integer-side family:* for every K ≤ 31 the record packs n_max = K²+K+c (c = 4 at K=22 rising to 8 at K=31) into a side just below K+1. We have sub-integer packings at every K except **605, 762, 819 and 1000**, where we sit at the trivial K+1 (worth 0.0003 in total). Our near-integer packings (818, 877) are two tilted bands (~16° and ~74°) along the top and left walls meeting at the top-left corner. The missing n_max needs one more square at the same K, i.e. the bands resized: the same band-generator problem as Finding 8. Their n+1 neighbour is the trivial grid, so deleting a square from it cannot help.

10. **Findings (2026-12-13):**
   - *What the feed's improvements are* (merged_v3 → v4, 74 n): most are **new layouts** (under 10% of squares in the same place, typical dL 1e-4 to 7e-3). About 12 are **same-layout refinements** (92–100% of squares unchanged, dL 1e-6 to 1e-4). In those (n=983, 992), a few loose odd-angle squares move by 0.03–0.06 and rotate by 1–4°, and everything else shifts by ~1e-5.
   - *Our LP/SLP on the 175 feed-sourced puzzles* (`lp_sweep.py --source-prefix feed`): 169/175 certified, but almost all are clearance trims (1e-10 → 1e-14, ~3e-9 in L each); the largest gain is 1.7e-7 (n=500), and the total is 2.2e-8 score. Not merged; the feed's 1e-10 margin is safer. The feed packings are as jammed as the baseline's.
   - *Penalty squeeze without noise* (`squeeze.py`) on the n=983 positive control: overlap energy stalls at 8e-12 to 4e-10 for shrinks of 3e-6 to 2e-5, and the polished L ends *worse*. The leftover overlap is spread over ~1,870 contacts, not concentrated anywhere.
   - *LP duals (stress network) of n=983:* 138 squares in wall-to-wall chains carry all the stress. Only 3 of the 60 squares the feed moved are on it, so the refinement first moves loose squares out of the chains' way. That needs a combinatorial move search, and the gains are tiny (~1e-6 score per puzzle), so it was not pursued.
   - *GitHub survey:* Gloria-Deng/square-packing (C++ SA, contact LP, fault DP; leaderboard 22.07716), brandosabatini/polycrystal-packing (22.977 from scratch) and the yaracao01 bank add nothing beyond the feed. Kaggle notebooks are not reachable: no Kaggle CLI or credentials, and no browser use for this project.
   - *Strip-extension/deletion closure on merged_v4:* 4 gains totalling 1.4e-11 (not applied).

11. **Kaggle notebooks (2026-12-13, Kaggle CLI):** the competition is `squares-in-squares` (deadline 2027-07-18; our rank 209 of 3,084). The top public notebooks are mostly *merges* of each other plus local polish worth 1e-9 to 1e-11 (Contact QP, Contact Residual Search, Think/Select/Reclose); the AHFE0924 feed lags them by hours. Their histories name where new layouts first appear: prvsiyan *A Square Deal* (50% of the 12-13 layouts), goodpjw2008 *Hopper Records* register, jazivxt *Boxed In Sub* (902, 963, 988), and Ross Wade's *Growing Packings: Shared Fractions and Bands* engine. They also note that for fixed d the record side for n = k² + d is k + f with the same f across many k: the leaders scale one construction per family. Downloads are kept in `experiments/downloads/kaggle_20261213/` (outputs) and `experiments/sources/kaggle_nb_20261213/` (notebook sources, read as data, never run).
   - *Ross Wade, Growing Packings* (read 2026-12-14): the shared fractions on the per-puzzle board come from *inflation* (inserting k rows and columns through a band keeps the fractional part). His negative list matches ours: inflation, global re-jam, regional soft-to-rigid, window re-fill (an exact maximum clash-free set) and textbook L-frames all fail on the public bank. The one thing that still pays is the **Hopper**: weld edge-sharing squares into rigid bodies, solve the LP over body moves, read the contact forces from its dual, re-pack a few loose squares where the forces run, and keep the result if an incremental LP says the box can shrink (~1e-5 in L per hit). A **transplant** (one bar per band plus one grid row) moves a design to the next block (934 → 997 gained 1.4e-5). The engine (`sq_engine.py`) is in his Kaggle dataset, not downloaded.
   - *D. Ostashev, github.com/dostashev/square-packing* (MIT, read 2026-12-14): records for 12 n in 129–304, all already matched or beaten by our bank. His recipe for new layouts: construct a V-shaped tilted band explicitly, fill the corners with upright staircase blocks chosen by an integer program, re-harden on a GPU (soft-to-rigid), then exact LP/KKT polish. He also composes records from optimised rectangles (e.g. 38 squares in an (h+2)×h rectangle with h = 5.7641743 gives 175, 232 and 264). Merging two half-bands into a single V took 176, 211 and 241 below the previous bests.
   - *Composition screen (`experiments/compose.py`, 2026-12-14):* following Ostashev's 204 and 303, place two rectangles of squares in opposite corners of an S×S box (sides may differ by integers) and fill the rest with an exact upright count (both grids minus clashes, or guillotine splits; reproduces 204, 303 and the grid). Pieces are clean full-height slab cuts of our 1000 packings in all 8 symmetries: 60,700 slabs, but only 65 distinct pieces contain a tilted square. Identical pairs and all 4,225 ordered different pairs: **0 puzzles beaten**, 17 matched exactly (e.g. 198, 290, 325, 326, 362, 402, 404, 443, 486, 531, 533, 578: the bank's layouts already are such compositions). Closest strict miss +0.00136 (n = 445, 488). A wider library would need re-optimised rectangles (LP in an (h+d)×h box), not cuts of existing packings.
   - *Fault-line crossover (`experiments/crossover.py`, 2026-12-15):* slabs between any two clean vertical cuts of our 1000 packings (8 symmetries; 637 distinct slabs with tilted squares), one or two side by side at the bottom of an S×S box, uprights filling the skyline above and the leftover columns (top-anchored rows, exact per contiguous interval; also slab–columns–slab). 28,615 combinations up to S = 32: **0 puzzles beaten**; the bank is closed under this crossover as well as under the opposite-corner composition.
   - *Top-50 notebook harvest (`experiments/harvest_top.sh`, approved 2026-12-15):* the `submission.csv` of the top 50 public notebooks by score minus the daily 9 = 41 notebooks (38 had an output; 1.1 GB, deleted after each batch merge). **Nothing beyond our bank**: one batch traded 6 puzzles for 1e-14 (rounding-level margins), the other five no change. The public notebooks hold nothing we don't already have; `best.csv` 22.0723503298 (equal to `merged_v9.csv` up to that 1e-14).
   - The session-start refresh (`experiments/daily_refresh.sh`) downloads the `submission.csv` of 9 public notebooks with the Kaggle CLI (Hopper Records, jazivxt *Boxed In Sub*, prvsiyan *A Square Deal*, malyshevdanil *Living Atlas*, kmmmvs *Public Merge Daily*, dennis6886 *Verified Packing Lab*, seddiktrk *Best Packings*, kalidenaiarys, proamari) and merges them with the feed (approved 2026-12-14). Slugs are looked up by owner + stable prefix because many embed their LB score.

12. **Ladder climb (2026-12-14, `experiments/climb.py`):** following prvsiyan's *ladder* (sizes with the same m = K² − n; climbing a rung adds 2K + 1 squares) and Ross Wade's transplant. Checks on the bank first: the d-ladder (n → n + 2k + 1, a clean row + column) is already closed (L(n2) ≤ L(n) + 1 everywhere), the bank is monotone in n, and our m-ladder steps δ = L(n2) − L(n) − 1 match the record table's (median 0.0226 vs 0.0227), so the remaining gap is structural, not a missing climb.
   - *Operator:* duplicate the 1-wide strip of centres behind one straight vertical and one straight horizontal cut (cut pair with exactly 2K + 1 new squares and least overlap energy), scale to a target side below ours (5% or 25% of the way to the record), C-SA quench (T0 1e-6, 5e7 moves), then repair/LP/SLP/certify. Targets above ours (+0.003, +0.01) reach zero overlap but LP/SLP cannot win the slack back; hotter SA (T0 1e-5, 1e-4) and an L-BFGS pass on near-misses do not help.
   - *Sweep 1* (the 313 pairs whose upper rung trails the record): **4 certified gains**, 308 (from 273), 707 (from 654), 749 (from 694), 866 (from 807), 2.04e-4 in total; a deeper re-run of the 4 pairs (targets 25/40/60%, 4 cut pairs, 2 seeds) lowered 707, 749 and 866 by another 1.12e-4 → `merged_v8.csv` (3.15e-4 over v7). It works on single-band packings; on L-shaped two-band layouts (e.g. 755 → 812) the residual overlap spreads along whole contact chains (the extra squares need the band to change angle) and the quench stalls at E ≈ 1e-4.
   - *Round 3* (after v8): the four climbs at deeper targets (50/70/85% toward the record, 3 seeds) all stall at E ≈ 5e-7 to 5e-6, so 25–40% is the useful depth. The next rung from the improved packings: 707 → 762 takes **762 below the trivial grid** (28 → 27.9997580358, 8.8e-6); 308 → 345, 749 → 806 and 866 → 927 stall (E 1.5e-5 to 2.9e-4). `best.csv` 22.0723610644 (not submitted).
   - *Round 4* (2026-12-15): the 47 near-miss pairs of sweep 1 (E < 1e-5) plus climbs from the packings the refresh improved (696, 730, 748, 761, 762, 785), with 8 cut pairs instead of 2: 1 gain in 50 pairs (747 from 692, 4.2e-6). More cut pairs do not rescue near-misses.
   - *Two-band climb prototype* (`experiments/band_climb.py`, 2026-12-15): where a cut crosses a tilted band it follows the band's own rows and inserts one whole row (shift 1/cos θ), uprights get a plain row (shift 1); the vertical cut avoids the vertical band and the horizontal cut avoids the top band (rows are clean only in one lattice direction per band). Optional explicit *re-angle*: a linear map turns each crossed band (19.2° → ~18.7°) so N+1 rows span exactly 1 more than N. On 755 → 812 the starting overlap falls 0.068 → 0.033 → 0.008 (box 28.914 < ours 28.9192), but the quench still ends at E ≈ 2e-4 at our side, and even at +0.035 slack (δ ≈ 0.047) at 1.2e-5: the band junction and the corner upright pockets jam (the turned bands thicken by ~0.02 and their far ends push into short upright rows). Beating our δ = 0.012 needs the junctions and pockets rebuilt, not stretched. Negative.
   - *Sweep 2* (n → n + 2K, one extra square, 278 pairs with room > 0.002): 0 gains, no pair reached zero overlap.
   - *Downward check* (2026-12-15): the m-ladder is closed downwards too (no pair with L(n2) − k < L(n) for 1–3 rungs), so deleting strips from an upper rung cannot help.
   - *Round 5* (2026-12-15/16, after `merged_v10`): (a) **alternative lower rungs** (`experiments/alt_screen.py`): layouts of n from the baseline, v1–v9 and older downloads that differ structurally from the best (≤ 80% of squares matched over 8 symmetries) and leave room; 277 alternatives → 39 candidates on 36 pairs, climbed via `climb.py --pairs n:n2:path`. Closest 794 → 853 from the baseline at E 9e-8; their median best E (3.5e-4) is ten times worse than climbs from the best layouts, so a worse lower rung does not climb more easily. Negative. (b) **Fresh climbs** from the 50 packings v10 improved (37 pairs whose upper rung trails the record): near-misses only in the first pass (381 → 422 at 5e-8, 506 → 553 at 1.8e-7, 937 → 1000 at 1.5e-6). (c) **Deeper pass** on the 6 closest (targets 1–5% toward the record, 2e8 moves, 3 seeds): **506 → 553 certified at 23.9607706716** (ours 23.9614752965; score 3.0e-5; LP/SLP took it 7e-4 below ours, past the 2e-4 target). Follow-ups: 506 → 553 at 10–30% stalls (E 7e-7 to 1.5e-6); the next rung 553 → 602 stalls (E 1e-5); finishing near-misses with `--finish-E 1e-7` (40 attempts on 794 → 853 and 381 → 422, E 1e-8 to 6e-8) never recovers below our side. `best.csv` 22.0701076331 (v10 + 553; not submitted).
   - *Round 6* (2026-12-16, after `merged_v11`): fresh climbs from the 50 packings v11 improved (37 pairs whose upper rung trails the record; first pass 296 quenches, then the deeper pass on the 8 closest, 288 quenches at 1–5% targets, 2e8 moves, 3 seeds): **0 gains**. Closest 381 → 422 at E 8.3e-9 (the same wall as round 5), then 603 → 654, 876 → 937, 304 → 341, 807 → 866, 696 → 751 at 4e-7 to 8e-7. Note on tolerances: the E < 1e-9 gate only decides when to run repair/LP/SLP/certify; E ≈ 1e-8 means real overlaps of ~1e-5 to 1e-4, more than the 2.5e-5 to 3e-4 margin below our side, and relaxing the gate to 1e-7 (round 5) recovered nothing. Acceptance is the official interval-arithmetic metric (any overlap fails); our 2e-11 clearance costs ~1e-10 in L. Refresh-then-climb has given 1 gain (553) in 2 rounds.
   - *Round 7* (2026-12-16, after `merged_v12`): 22 pairs from the 32 packings v12 improved (upper rungs within 1e-4 of the record skipped), first pass 176 quenches, deeper pass on the 6 closest 216 quenches: **0 gains**; closest 937 → 1000 at E 2.2e-7, then 603 → 654, 807 → 866, 876 → 937 (4e-7 to 7e-7). Refresh-then-climb: 1 gain in 3 rounds.

13. **Two-band junction design, started 2026-12-16** (the parked task; scripts `experiments/twoband_diag.py`, `experiments/twoband_repack.py`, C annealer with fixed squares and window jumps `experiments/sa/sa_win`). Positive control 755 → 812 (812 has since reached the record, so the pair itself cannot gain):
   - *Where the band climb jams* (`twoband_diag.py 755 812 0.012`): at δ = 0.012 (ours 0.0102) the band-aware quench stalls at E = 1.9e-4; ~30% of it sits where the horizontal band's far end meets the top-right upright pocket, ~17% at the top-left junction, the rest as light compression through the inserted core row/column (map `experiments/plots/diag_755_812_r0.png`).
   - *Windowed re-pack* (`twoband_repack.py`: re-anneal a window around each hot cluster with everything else fixed, hot start + jump moves, then a global quench): E 1.9e-4 → 3.2e-5. The junction window gives most of it; the top-right pocket does not respond. The remainder is in straight wall-to-wall force chains (bottom row through the vertical band's last row, an upright column continuing through a file of the top band, the top-right corner row), each ~1e-3 too long: a line-length problem no window can fix.
   - *Feasible first, then LP/SLP* (`--polish`): zero overlap only at δ = 0.05; LP/SLP compresses that to **δ = 0.0301** (certified valid), 0.02 above ours. δ = 0.03 and 0.02 stall at E 3e-7 and 8e-6. So a stretched 755 has an intrinsic δ ≈ 0.03.
   - *Why:* the real 812 is not a stretched 755. Its top band is one row thicker (rows of 9 instead of 8) and turned 2.9° shallower (19.2° → 16.3°, 130 → 165 squares); the left band gains 2 squares and the uprights only 17 (a stretch adds ~55). Across ten m-ladder pairs: the climbs that worked (694 → 749, 654 → 707, 807 → 866, 707 → 762) keep band angles within 0.4° and add a few squares per band (true stretches); the failing targets change structure on the way up (757 → 814: the left band turns 1.6° and loses 13 squares while uprights gain 53; 742 → 799: the left band flips its tilt sign; 845 → 906: an H band at −33.5° becomes a V band at +41°).
   - *Consequence:* for two-band targets the next rung needs a **band re-design operator** (change a band's row count and angle, give or take a row of the upright core, re-fit the ends), not a better stretch or a better quench. Next build: re-lay a band as an exact lattice with (rows, θ) as parameters inside its region, adjust the core, then window re-pack + quench + LP/SLP; positive control 755 + (top band 8 → 9 per row, 19.2° → ~16.3°) → 812 at δ ≈ 0.0102.
   - *Band re-design operator built* (`experiments/band_relay.py`): remove a band plus its odd-angle end decorations, re-lay it from scratch, fix the count, quench, window re-pack, LP/SLP/certify. A rigid lattice re-lay fits only 148 of 812's 165 band squares; **sliding sticks** (files 1 apart, each slid along its own line and filled optimally in 1-D, as in the real bands) fit 164.
     - *In-place control* (812's own band re-laid): zero overlap at L + 0.005, LP/SLP → **28.92066111 certified**, 0.0031 above the record. The re-lay plus refine loses ~0.003 in L against a hand-tuned band (the end decorations).
     - *Climb construction 755 → 812* (one core column, top-anchored squares lifted by 1, band re-laid). Comparing it column by column with the real 812 fixed four mismatches: the stick fill tolerance over-counted (fill strictly), the column also widened the top-left block (insert it through the core only), an old upright block under the band's right end was kept (clear it), and files floated in their free runs (rest them on the core). It now re-lays **165 band squares at 16.7°** with zero overlap (real: 165 at 16.3°), but the whole layout holds **800 of 812**. The missing 12 sit at the band ends: about +5 at the left junction (V-band top against the left-wall staircase), +3 between the top-left block and the band, and +2 at the right wall (real 812: an upright column above the core plus 3 in the top-right corner, where the construction runs the band to the wall). After random insertion the quench stalls at E 3.3e-3 (δ 0.012), 3.8e-3 (0.02) and 2.1e-4 (0.03). Clearing the top-right pocket (`--clear right`) or the whole top region (`--clear all`) and adding a wall-anchored upright pocket fill still gives 801-802: the band sticks take the wall space first and the pockets get nothing. 12 squares is ~0.2 in L, so a re-laid band rung is far from the record's density until the junction and end pockets are designed (the records put 8 odd-angle squares there).
     - *In-place re-lay below our L* (`experiments/relay_batch.py`, stopped early after 4 of 15 jobs): re-lay one band of our own packing at L_ours − gap/2 on the largest-gap n. The sticks fit fewer squares than the band already holds, so random insertion starts far from feasible and the quench never gets close: 914 H 170 → 167 re-laid (−23.8° → −24.2°), E 2.8e-3 flat after 4 cycles; 914 V 197 → 181, E 6.8e-2; 804 H 113 → 104 (−23.2° → −25.0°), E 7.7e-4 flat; 804 V 108 → 93 and 915 H 192 → 185 were stopped before refining. **Negative:** a re-laid band loses ~0.003 in L against a hand-tuned one (the end decorations), which is as big as the gaps it is meant to close (0.005-0.016 on these n). The operator cannot gain until band ends and junctions are designed (a decoration/pocket fill that competes with the band files for wall space), so the two-band task is parked again.

---

## Immediate Next Steps

1. ~~Submit `baseline.csv`~~: done 2026-12-10, leaderboard score 22.0823435163.
2. **Submit the newest `merged_vN.csv`** and record its Kaggle score here. Submissions so far (`kaggle competitions submissions -c squares-in-squares`): baseline 22.0823435163, v1 22.0771326196, v2 22.0752008543, v3 22.0748627302, v4 22.0732098447, v5 22.0730230820, v6 22.0727253532, v7 22.0726850373, v8 22.0723698298 (rank 141 of 3,105 on 2026-12-14), v9 22.0723503298 (rank 169 of 3,135 on 2026-12-15), v10 22.0701375967 (rank 100 of 3,163 on 2026-12-15), v11 22.0697001675 (rank 104 of 3,179 on 2026-12-16); every one matches the local verifier to 10 decimals. Submit from the CLI with `kaggle competitions submit squares-in-squares -f FILE -m ""` (empty description, the user's preference; only when the user asks).
3. **Hold position:** at the start of each Claude session run `bash experiments/daily_refresh.sh`. It runs `refresh.py` (downloads the public feed, merges, replaces `best.csv` only on a certified improvement); on an improvement it saves `merged_vN.csv`, runs the official verifier on it and deletes feed downloads that no puzzle comes from. Log: `experiments/refresh_<UTC>.log`. Submit the new `merged_vN.csv` if one appears.
4. **Report:** document the 4-stage method, the grid → baseline scores, and the negative results above (Findings 1–6) as evidence the baseline is at or beyond the state of the art for n ≤ 324.

---

## Further Steps (only if chasing score)

- **Future task (parked 2026-12-15 by the user; first pass 2026-12-16, Finding 13): two-band junction design.** Status: the band re-lay itself works (`experiments/band_relay.py`, sliding sticks: 812 in place certified 0.003 above the record), but re-laid band ends lose ~10 squares per rung (~0.003 in L in place), so neither climbs nor in-place re-lays gain yet. The missing piece is an end/junction fill in which odd-angle decorations and wall-anchored upright pockets compete with the band files for wall space. The remaining ~0.042 gap (330 n; 50 of the 80 largest gaps are two-band) sits mostly in L-shaped two-band layouts (a vertical band along one wall, a horizontal band along the top, meeting in a corner, plus upright pockets at the band ends). Stretching and re-angling existing packings is not enough (Finding 12, `experiments/band_climb.py`: the junction and corner pockets jam). The task is to *construct* these regions: parametrise each band (angle, row count, stick slides), design the junction where the bands meet and the upright staircases/pockets at the band ends (Ostashev: integer program over corner staircase blocks), then quench and LP/SLP/certify. Positive control: reproduce our own 755 and 812 (or the 755 → 812 climb with δ ≤ 0.012), then target m-ladder pairs where we hold the record at n and trail it at n2 (e.g. 755 → 812, 757 → 814, 745 → 802, 651 → 704, 742 → 799, 845 → 906).
- Any remaining gain is most plausibly at **n > 324**, where no published records exist to compare against. Candidate approach: structural seeds (fault-line / block-composition constructions) solved from scratch and compared per n with the baseline.
- If polishing is revisited, rank targets by gap to a reference packing rather than by L/√n − 1, and skip proven-optimal n.
