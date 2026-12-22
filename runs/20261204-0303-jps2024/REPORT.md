# Experiment report: 20261204-0303-jps2024

**All results: assumed site layout, illustrative prices, real JPS 2024 rainfall (one year).** Prices are not supplier quotes; the 8-roof x 3-tank layout is assumed; rainfall is one real year (2024) from JPS station Sg. Klang di Taman Sri Muda (3015084).

- Git commit: `73310b03e07b56652f7ced9e4773ed8673ca22db` (clean tree)
- Quick (smoke) run: False
- Started 2026-12-04T03:03:03, finished 2026-12-04T03:06:21; Python 3.12.16; numpy 2.5.5, pandas 3.1.2, scipy 1.18.1, matplotlib 3.11.2, yaml 6.0.4, openpyxl 3.1.5
- Experiments in this folder: e0, kn, e2, e3, ec, e1, e4
- Supply target used by e2/e3/ec: 3,750 m3/yr (knee from kn, decision D2)
- Every number in this file is generated from `raw/*.csv` by `python -m experiments report`.
- The cost-supply curve (kn, e4) is an epsilon-constraint sweep of a single-objective GA, not a multi-objective GA. 'Best known' is not 'proven optimal'.

## e0: engine and data checks

### What was tested
Engine unit tests, rainfall-cleaning tests, data sanity and (when available) JS/Python parity, before any experiment.

### Results
| Check | Status | Detail |
|---|---|---|
| pytest engine + rainfall | pass | 64 passed, 0 failed |
| rainfall series | pass | 366 days, 2826.5 mm, no missing or negative values |
| raw workbook sha256 | pass | 9688b0d362c2d2f6... matches SHA256SUMS |
| site file | pass | 8 roofs x 3 tank sites, 8,450 m2 roof (ASSUMED layout); demand 14.3 m3/day |
| JS vs Python parity | skipped | rwh_ui/parity_check.py not built yet |

### Findings
- 4 of 5 checks passed.

### Problems and deviations
- JS parity: rwh_ui/parity_check.py not built yet.

## kn: target selection (knee, decision D2)

### What was tested
An epsilon-constraint sweep of the single-objective GA with the UNTUNED start settings; per target the cheapest feasible cost over the kn seeds. The knee (furthest below the chord of the normalised curve) becomes the supply target for tuning and the final runs.

### Settings
- GA: SM = Rank, CM = One-point, MM = Random reset, PC = 0.6, PM = 0.02, PS = 20, 250 generations; seeds [300, 301, 302, 303, 304]; targets 250 to 5,000 m3/yr (20 targets); evaluations per run 5,020.

### Results
| Target (m3/yr) | Feasible runs | Best cost | Supply (m3/yr) | Reliability | Overflow | Distance below chord |
|---|---|---|---|---|---|---|
| 250 | 5/5 | RM4,000 | 540 | 10% | 86% | 0.000 |
| 500 | 5/5 | RM4,000 | 540 | 10% | 86% | 0.053 |
| 750 | 5/5 | RM6,000 | 1,003 | 19% | 74% | 0.079 |
| 1,000 | 5/5 | RM6,000 | 1,003 | 19% | 74% | 0.131 |
| 1,250 | 5/5 | RM8,000 | 1,345 | 26% | 60% | 0.157 |
| 1,500 | 5/5 | RM10,000 | 1,630 | 31% | 52% | 0.183 |
| 1,750 | 5/5 | RM12,000 | 1,865 | 36% | 45% | 0.209 |
| 2,000 | 5/5 | RM14,000 | 2,068 | 40% | 39% | 0.235 |
| 2,250 | 5/5 | RM15,500 | 2,251 | 43% | 68% | 0.267 |
| 2,500 | 5/5 | RM16,250 | 2,517 | 48% | 63% | 0.310 |
| 2,750 | 5/5 | RM18,250 | 2,762 | 53% | 61% | 0.336 |
| 3,000 | 5/5 | RM21,750 | 3,002 | 58% | 59% | 0.342 |
| 3,250 | 5/5 | RM24,000 | 3,313 | 63% | 54% | 0.364 |
| 3,500 | 5/5 | RM26,250 | 3,521 | 67% | 65% | 0.387 |
| 3,750 **(knee)** | 5/5 | RM30,100 | 3,768 | 72% | 61% | 0.388 |
| 4,000 | 5/5 | RM34,600 | 4,019 | 77% | 67% | 0.381 |
| 4,250 | 5/5 | RM38,600 | 4,262 | 82% | 73% | 0.380 |
| 4,500 | 5/5 | RM47,100 | 4,503 | 86% | 69% | 0.319 |
| 4,750 | 5/5 | RM59,100 | 4,753 | 91% | 73% | 0.211 |
| 5,000 | 5/5 | RM78,850 | 5,003 | 96% | 77% | 0.000 |

### Figures
![Knee of the cost-supply sweep (n = 5 runs per target)](fig/kn_knee.png)

### Findings
- GATE 4a: knee target = 3,750 m3/yr = 72% of the annual demand of 5,220 m3/yr; cheapest cost found there RM30,100, reliability 72%, overflow 61% of inflow.
- 20 of 20 targets had at least one feasible run.
- Cheapest cost rises monotonically with the target (from RM4,000 at 250 to RM78,850 at 5,000 m3/yr).
- The knee depends on the target grid and on an untuned GA (best of a few runs), so it is a data-driven choice, not an optimum.

### Problems and deviations
- None.

### Regression comparison (old run `20261130-044954-jps2024`)
| Quantity | New | Old | Same? |
|---|---|---|---|
| Knee target (m3/yr) | 3,750 | 3,500 | DIFFERENT |
| Cheapest cost at knee | RM30,100 | RM26,250 | DIFFERENT |
| Share of demand | 72% | 67% | DIFFERENT |

- Knee differs from the old run by 1 grid step(s) of 250 m3/yr.

## e2: parameter tuning (O2)

### What was tested
Six one-factor-at-a-time experiments in a fixed order; each step's winner is carried forward. All runs at the knee target 3,750 m3/yr.

### Settings
- Start: SM = Rank, CM = One-point, MM = Random reset, PC = 0.6, PM = 0.02, PS = 20; 250 generations; seeds [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]; winner rule: most feasible runs, then lowest median cost, then lowest SD, then fewest evaluations.
- Population size step: equal budget of 5,000 evaluations (generations = 5,000 // PS).

### Results
| Step | Parameter | Chosen | Best | Median | SD | H | df | p | epsilon^2 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Selection method (SM) | Rank | RM30,250 | RM30,500 | 728 | 2.52 | 2 | 0.284 | 0.087 |
| 2 | Crossover method (CM) | Block uniform | RM30,250 | RM30,250 | 1,158 | 2.26 | 2 | 0.323 | 0.078 |
| 3 | Mutation method (MM) | Random reset | RM30,250 | RM30,250 | 1,158 | 7.79 | 2 | 0.020 | 0.269 |
| 4 | Probability of crossover (PC) | 0.6 | RM30,250 | RM30,250 | 1,158 | 1.58 | 3 | 0.664 | 0.040 |
| 5 | Probability of mutation (PM) | 0.02 | RM30,250 | RM30,250 | 1,158 | 0.61 | 3 | 0.893 | 0.016 |
| 6 | Population size (PS) | 80 | RM30,250 | RM30,250 | 242 | 3.59 | 3 | 0.310 | 0.092 |

**Tuned configuration:** SM = Rank, CM = Block uniform, MM = Random reset, PC = 0.6, PM = 0.02, PS = 80, 62 generations.

### Statistics and per-step tables

#### Step 1: Selection method (SM) (fixed: CM = One-point, MM = Random reset, PC = 0.6, PM = 0.02, PS = 20)

| Setting | Gens | Evals/run | Opt. gen. | Best | Median | Worst | SD | IQR | Feasible | Reliability (median) | Overflow (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Rank** | 250 | 5,020 | 62 | RM30,250 | RM30,500 | RM32,350 | 728 | 750 | 10/10 | 72% | 62% |
| Roulette wheel | 250 | 5,020 | 141 | RM30,250 | RM31,375 | RM32,600 | 959 | 1,788 | 10/10 | 72% | 63% |
| Tournament | 250 | 5,020 | 48 | RM30,250 | RM30,875 | RM34,600 | 1,483 | 2,125 | 10/10 | 72% | 61% |

Kruskal-Wallis H = 2.52, df = 2, p = 0.284, epsilon^2 = 0.087 (medium). Winner carried forward: **Rank**.

![Step 1 convergence, n = 10 runs per setting](fig/e2_selection_convergence.png)

#### Step 2: Crossover method (CM) (fixed: SM = Rank, MM = Random reset, PC = 0.6, PM = 0.02, PS = 20)

| Setting | Gens | Evals/run | Opt. gen. | Best | Median | Worst | SD | IQR | Feasible | Reliability (median) | Overflow (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| One-point | 250 | 5,020 | 62 | RM30,250 | RM30,500 | RM32,350 | 728 | 750 | 10/10 | 72% | 62% |
| Two-point | 250 | 5,020 | 110 | RM30,250 | RM31,100 | RM34,350 | 1,306 | 1,800 | 10/10 | 72% | 64% |
| **Block uniform** | 250 | 5,020 | 140 | RM30,250 | RM30,250 | RM33,500 | 1,158 | 1,375 | 10/10 | 72% | 62% |

Kruskal-Wallis H = 2.26, df = 2, p = 0.323, epsilon^2 = 0.078 (small). Winner carried forward: **Block uniform**.

![Step 2 convergence, n = 10 runs per setting](fig/e2_crossover_convergence.png)

#### Step 3: Mutation method (MM) (fixed: SM = Rank, CM = Block uniform, PC = 0.6, PM = 0.02, PS = 20)

| Setting | Gens | Evals/run | Opt. gen. | Best | Median | Worst | SD | IQR | Feasible | Reliability (median) | Overflow (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Random reset** | 250 | 5,020 | 140 | RM30,250 | RM30,250 | RM33,500 | 1,158 | 1,375 | 10/10 | 72% | 62% |
| Creep | 250 | 5,020 | 44 | RM30,250 | RM30,750 | RM32,350 | 831 | 1,400 | 10/10 | 72% | 63% |
| Block swap | 250 | 5,020 | 36 | RM30,250 | RM32,300 | RM34,250 | 1,148 | 1,225 | 10/10 | 73% | 65% |

Kruskal-Wallis H = 7.79, df = 2, p = 0.020, epsilon^2 = 0.269 (large). Winner carried forward: **Random reset**.

Dunn post-hoc (Holm):

| Pair | z | p | p (Holm) | r |
|---|---|---|---|---|
| Random reset vs Creep | -1.20 | 0.231 | 0.231 | 0.22 |
| Random reset vs Block swap | -2.78 | 0.005 | 0.016 | 0.51 |
| Creep vs Block swap | -1.58 | 0.113 | 0.226 | 0.29 |

![Step 3 convergence, n = 10 runs per setting](fig/e2_mutation_convergence.png)

#### Step 4: Probability of crossover (PC) (fixed: SM = Rank, CM = Block uniform, MM = Random reset, PM = 0.02, PS = 20)

| Setting | Gens | Evals/run | Opt. gen. | Best | Median | Worst | SD | IQR | Feasible | Reliability (median) | Overflow (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **0.6** | 250 | 5,020 | 140 | RM30,250 | RM30,250 | RM33,500 | 1,158 | 1,375 | 10/10 | 72% | 62% |
| 0.7 | 250 | 5,020 | 86 | RM30,100 | RM30,375 | RM34,500 | 1,645 | 575 | 10/10 | 72% | 63% |
| 0.8 | 250 | 5,020 | 148 | RM30,250 | RM30,800 | RM32,350 | 827 | 1,462 | 10/10 | 72% | 64% |
| 0.9 | 250 | 5,020 | 60 | RM30,250 | RM30,500 | RM33,600 | 1,153 | 575 | 10/10 | 72% | 63% |

Kruskal-Wallis H = 1.58, df = 3, p = 0.664, epsilon^2 = 0.040 (small). Winner carried forward: **0.6**.

![Step 4 convergence, n = 10 runs per setting](fig/e2_pc_convergence.png)

#### Step 5: Probability of mutation (PM) (fixed: SM = Rank, CM = Block uniform, MM = Random reset, PC = 0.6, PS = 20)

| Setting | Gens | Evals/run | Opt. gen. | Best | Median | Worst | SD | IQR | Feasible | Reliability (median) | Overflow (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **0.02** | 250 | 5,020 | 140 | RM30,250 | RM30,250 | RM33,500 | 1,158 | 1,375 | 10/10 | 72% | 62% |
| 0.04 | 250 | 5,020 | 31 | RM30,250 | RM30,550 | RM33,350 | 983 | 500 | 10/10 | 72% | 63% |
| 0.06 | 250 | 5,020 | 106 | RM30,250 | RM30,375 | RM32,000 | 537 | 250 | 10/10 | 72% | 62% |
| 0.08 | 250 | 5,020 | 108 | RM30,250 | RM30,425 | RM31,350 | 390 | 500 | 10/10 | 72% | 63% |

Kruskal-Wallis H = 0.61, df = 3, p = 0.893, epsilon^2 = 0.016 (small). Winner carried forward: **0.02**.

![Step 5 convergence, n = 10 runs per setting](fig/e2_pm_convergence.png)

#### Step 6: Population size (PS) (fixed: SM = Rank, CM = Block uniform, MM = Random reset, PC = 0.6, PM = 0.02)

| Setting | Gens | Evals/run | Opt. gen. | Best | Median | Worst | SD | IQR | Feasible | Reliability (median) | Overflow (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 20 | 250 | 5,020 | 140 | RM30,250 | RM30,250 | RM33,500 | 1,158 | 1,375 | 10/10 | 72% | 62% |
| 40 | 125 | 5,040 | 46 | RM30,100 | RM30,550 | RM32,000 | 744 | 1,312 | 10/10 | 72% | 62% |
| 60 | 83 | 5,040 | 59 | RM30,100 | RM30,250 | RM31,350 | 358 | 0 | 10/10 | 72% | 63% |
| **80** | 62 | 5,040 | 38 | RM30,250 | RM30,250 | RM31,000 | 242 | 250 | 10/10 | 73% | 62% |

Kruskal-Wallis H = 3.59, df = 3, p = 0.310, epsilon^2 = 0.092 (medium). Winner carried forward: **80**.

![Step 6 convergence, n = 10 runs per setting](fig/e2_ps_convergence.png)

### Figures
![Final cost per setting, n = 10 runs per setting](fig/e2_boxplots.png)

### Findings
- Tuned configuration: SM = Rank, CM = Block uniform, MM = Random reset, PC = 0.6, PM = 0.02, PS = 80, 62 generations.
- 1 of 6 steps had p < 0.05: Mutation method (MM) (H = 7.79, p = 0.020).
- Post-hoc (Dunn + Holm): Random reset vs Block swap (Holm p = 0.016).
- Cheapest design seen in any tuning run: RM30,100 (best known in e2, not proven optimal).
- Low power: 10 seeds per setting; one-factor tuning ignores interactions between parameters, so the tuned configuration is a good setting for this case, not a proven best.

### Problems and deviations
- None (all runs feasible).
- Winner rule copies OLD-RESEARCH: 'most feasible runs' is checked before the median (docs/DECISIONS.md).

### Regression comparison (old run `20261130-044954-jps2024`)
| Quantity | New | Old | Same? |
|---|---|---|---|
| Selection method (SM) | Rank | Rank | same |
| Crossover method (CM) | Block uniform | One-point | DIFFERENT |
| Mutation method (MM) | Random reset | Creep | DIFFERENT |
| Probability of crossover (PC) | 0.6 | 0.6 | same |
| Probability of mutation (PM) | 0.02 | 0.02 | same |
| Population size (PS) | 80 | 60 | DIFFERENT |
| Final generations | 62 | 83 | DIFFERENT |

- **DIFFERENT TUNING WINNER(S): Crossover method (CM), Mutation method (MM), Population size (PS), Final generations. Recorded prominently (BLUEPRINT P4); the new results are used.** RNG streams and code are new, and most steps are not significant, so a different winner among statistically indistinguishable settings is expected.

## e3: final runs with the tuned configuration (O1)

### What was tested
The tuned configuration on 10 fresh seeds (never the tuning seeds) at the knee target.

### Settings
- SM = Rank, CM = Block uniform, MM = Random reset, PC = 0.6, PM = 0.02, PS = 80, 62 generations (e2 winner (this run)); seeds 100-109; target 3,750 m3/yr; evaluations per run 5,040; runtime 0.6 s per run (6 s for the experiment).

### Results
| Seed | Cost | Supply (m3/yr) | Reliability | Overflow (share) | Overflow (m3/yr) | Opt. gen. | Evaluations |
|---|---|---|---|---|---|---|---|
| 100 | RM30,250 | 3,769 | 72% | 63% | 6,375 | 39 | 5,040 |
| 101 | RM30,250 | 3,769 | 72% | 63% | 6,375 | 52 | 5,040 |
| 102 | RM30,500 | 3,777 | 72% | 62% | 6,105 | 43 | 5,040 |
| 103 | RM30,750 | 3,759 | 72% | 61% | 5,863 | 56 | 5,040 |
| 104 | RM30,250 | 3,769 | 72% | 63% | 6,375 | 30 | 5,040 |
| 105 | RM31,350 | 3,766 | 72% | 68% | 8,078 | 16 | 5,040 |
| 106 | RM30,250 | 3,769 | 72% | 63% | 6,375 | 28 | 5,040 |
| 107 | RM30,750 | 3,759 | 72% | 61% | 5,863 | 28 | 5,040 |
| 108 | RM30,250 | 3,758 | 72% | 63% | 6,385 | 28 | 5,040 |
| 109 | RM30,250 | 3,795 | 73% | 62% | 6,348 | 37 | 5,040 |

| Best | Median | Worst | SD | IQR | Feasible | Median reliability | Median overflow |
|---|---|---|---|---|---|---|---|
| RM30,250 | RM30,250 | RM31,350 | 368 | 438 | 10/10 | 72% | 63% |

#### Cheapest design (best of the e3 runs)

Seed 100: tanks RM24,000 + pipes RM1,750 (35 m) + connections RM4,500 = **RM30,250**; supply 3,769 m3/yr (target 3,750), reliability 72%, overflow 6,375 m3/yr (63% of inflow). Not connected: R1, R2, R4, R5, R7.

| Tank site | Volume (m3) | Roofs | Roof area (m2) | Supply (m3/yr) | Overflow (m3/yr) |
|---|---|---|---|---|---|
| T1 | -- | not built | 0 | 0 | 0 |
| T2 | 35 | R3, R6 | 2,600 | 2,407 | 4,360 |
| T3 | 25 | R8 | 1,300 | 1,362 | 2,014 |

![Layout of the cheapest design](fig/e3_layout.png)

### Figures
![Convergence of the 10 final runs](fig/e3_convergence.png)

### Findings
- Cheapest cost RM30,250, median RM30,250, worst RM31,350 over 10 runs (10 feasible); 6 of 10 runs reached the best e3 cost.
- Best known cost at this target over e2, e3 and ec: RM30,100; the best e3 run is 0.50% above it and 0 of 10 e3 runs reached it (best known, not proven optimal).
- The cheapest design meets the target with reliability 72% and spills 63% of its inflow (6,375 m3/yr).
- Spread between best and worst run: RM1,100; the GA does not find the same design on every seed.

### Problems and deviations
- None.

### Regression comparison (old run `20261130-044954-jps2024`)
| Quantity | New | Old | Same? |
|---|---|---|---|
| e3 median cost | RM30,250 | RM26,750 | DIFFERENT |
| e3 best cost | RM30,250 | RM26,100 | DIFFERENT |
| e3 worst cost | RM31,350 | RM28,000 | DIFFERENT |
| Best known cost | RM30,100 | RM26,100 | DIFFERENT |
| Reliability of cheapest design | 72% | 67% | DIFFERENT |

Old and new runs use different RNG streams and code (and possibly a different target or tuned configuration, see kn and e2), so cost differences are expected.

## ec: convergence check (D4, reported apart from tuning)

### What was tested
Whether the tuned generation limit (62) stops runs that are still improving: the tuned configuration was run for 500 generations on its own seeds. The tuned settings are NOT changed by this check.

### Settings
- SM = Rank, CM = Block uniform, MM = Random reset, PC = 0.6, PM = 0.02, PS = 80, 500 generations; seeds [400, 401, 402, 403, 404, 405, 406, 407, 408, 409]; target 3,750 m3/yr; evaluations per run 40,080.

### Results
| Seed | Best at gen. 62 | Best at gen. 500 | Gain | Last improvement | Reliability (end) | Overflow (end) |
|---|---|---|---|---|---|---|
| 400 | RM30,250 | RM30,250 | RM0 | 21 | 72% | 63% |
| 401 | RM31,000 | RM30,750 | RM250 | 157 | 72% | 61% |
| 402 | RM30,250 | RM30,250 | RM0 | 29 | 72% | 63% |
| 403 | RM30,500 | RM30,500 | RM0 | 40 | 72% | 62% |
| 404 | RM30,250 | RM30,250 | RM0 | 46 | 73% | 62% |
| 405 | RM30,600 | RM30,500 | RM100 | 396 | 72% | 62% |
| 406 | RM30,100 | RM30,100 | RM0 | 58 | 72% | 61% |
| 407 | RM30,100 | RM30,100 | RM0 | 33 | 72% | 61% |
| 408 | RM30,250 | RM30,250 | RM0 | 23 | 72% | 63% |
| 409 | RM30,250 | RM30,100 | RM150 | 180 | 72% | 61% |

### Figures
![Convergence over 500 generations, n = 10](fig/ec_convergence.png)

### Findings
- 3 of 10 runs improved after the tuned limit of 62 generations; median gain RM0, largest RM250.
- Median best cost at generation 62: RM30,250; at generation 500: RM30,250.
- Median last improving generation: 43.
- Longer runs still found cheaper designs on some seeds, so the tuned limit is a cost/quality trade-off; reported as a limitation (the tuned settings are unchanged, D4).

### Problems and deviations
- None.

### Regression comparison (old run `20261130-044954-jps2024`)
| Quantity | New | Old | Same? |
|---|---|---|---|
| Tuned generations | 62 | 83 | DIFFERENT |
| Runs improved after tuned limit | 3/10 | 6/10 | DIFFERENT |
| Median best at end | RM30,250 | RM26,250 | DIFFERENT |

## e1: validation against exhaustive search (D5)

### What was tested
On a 3-roof x 2-tank-site subset of the case study (1,897 distinct designs, full case-study demand), the tuned GA is compared with the exact cheapest design found by enumerating every design.

### Settings
- SM = Rank, CM = Block uniform, MM = Random reset, PC = 0.6, PM = 0.02, PS = 80, 62 generations (e2 winner (this run)); seeds [500, 501, 502, 503, 504, 505, 506, 507, 508, 509]; 8 targets from 0.1 to 0.95 of the maximum supply (4,448 m3/yr), rounded to 10 m3/yr.

### Results
| Site | Target | Exact min | GA best | GA median | GA worst | Hits | Mean gap | Max gap | Reliability | Overflow |
|---|---|---|---|---|---|---|---|---|---|---|
| 3x2 | 440 | RM4,000 | RM4,000 | RM4,000 | RM4,000 | 10/10 | 0.00% | 0.00% | 10% | 86% |
| 3x2 | 980 | RM6,000 | RM6,000 | RM6,000 | RM6,000 | 10/10 | 0.00% | 0.00% | 19% | 74% |
| 3x2 | 1,530 | RM10,000 | RM10,000 | RM10,000 | RM10,000 | 10/10 | 0.00% | 0.00% | 33% | 56% |
| 3x2 | 2,070 | RM14,000 | RM14,000 | RM14,000 | RM14,000 | 10/10 | 0.00% | 0.00% | 42% | 44% |
| 3x2 | 2,610 | RM18,250 | RM18,250 | RM18,250 | RM18,250 | 10/10 | 0.00% | 0.00% | 52% | 61% |
| 3x2 | 3,150 | RM22,250 | RM22,250 | RM22,250 | RM22,250 | 10/10 | 0.00% | 0.00% | 61% | 55% |
| 3x2 | 3,690 | RM31,000 | RM31,000 | RM31,000 | RM31,000 | 10/10 | 0.00% | 0.00% | 71% | 59% |
| 3x2 | 4,230 | RM45,000 | RM45,000 | RM45,000 | RM45,250 | 8/10 | 0.11% | 0.56% | 82% | 53% |

Evaluations: the enumeration evaluates 1,897 designs once; each GA run made a median of 5,040 evaluation requests (716 distinct designs); all GA runs together made 403,200 requests.

### Figures
![Hit rate per target, n = 10 runs per target](fig/e1_hit_rate.png)

### Findings
- The GA found the exact optimum in 78 of 80 runs (98%); mean gap 0.01%, largest gap 0.56%.
- Hardest target: 4,230 m3/yr (8/10 hits).
- On this small site enumeration (1,897 designs) needs fewer evaluations than one GA run (5,040); the result shows the GA CAN find the optimum, not that it is faster.
- This is a small site; it does not prove the GA finds the optimum on the 8 x 3 case study.

### Problems and deviations
- None.

### Regression comparison (old run `20261130-044954-jps2024`)
| Quantity | New | Old | Same? |
|---|---|---|---|
| Distinct designs | 1,897 | 1,897 | same |
| Hit rate | 98% | 95% | DIFFERENT |
| Hits | 78 | 76 | DIFFERENT |
| Max gap | 0.56% | 5.62% | DIFFERENT |

## e4: cost-supply curve (epsilon-constraint sweep, tuned GA)

### What was tested
The tuned single-objective GA was run for every target on a grid; the cheapest feasible design per target traces the cost-supply curve. This is an epsilon-constraint sweep, not a multi-objective GA.

### Settings
- SM = Rank, CM = Block uniform, MM = Random reset, PC = 0.6, PM = 0.02, PS = 80, 62 generations; seeds [200, 201, 202, 203, 204]; targets 250 to 5,000 m3/yr (20 targets).

### Results
| Target | Feasible | Best | Median | Worst | Supply (m3/yr) | Reliability | Overflow (share) | Overflow (m3/yr) |
|---|---|---|---|---|---|---|---|---|
| 250 | 5/5 | RM4,000 | RM4,000 | RM4,000 | 534 | 10% | 84% | 2,857 |
| 500 | 5/5 | RM4,000 | RM4,000 | RM4,000 | 540 | 10% | 86% | 3,373 |
| 750 | 5/5 | RM6,000 | RM6,000 | RM6,000 | 1,003 | 19% | 74% | 2,910 |
| 1,000 | 5/5 | RM6,000 | RM6,000 | RM6,000 | 1,003 | 19% | 74% | 2,910 |
| 1,250 | 5/5 | RM8,000 | RM8,000 | RM8,000 | 1,345 | 26% | 60% | 2,046 |
| 1,500 | 5/5 | RM10,000 | RM10,000 | RM10,000 | 1,698 | 33% | 56% | 2,210 |
| 1,750 | 5/5 | RM12,000 | RM12,000 | RM12,000 | 1,865 | 36% | 45% | 1,516 |
| 2,000 | 5/5 | RM14,000 | RM14,000 | RM14,000 | 2,170 | 42% | 44% | 1,729 |
| 2,250 | 5/5 | RM14,000 | RM15,500 | RM16,100 | 2,261 | 43% | 69% | 5,033 |
| 2,500 | 5/5 | RM16,000 | RM16,000 | RM18,350 | 2,548 | 49% | 65% | 4,742 |
| 2,750 | 5/5 | RM18,000 | RM18,000 | RM19,500 | 2,781 | 53% | 62% | 4,510 |
| 3,000 | 5/5 | RM21,750 | RM22,000 | RM22,250 | 3,002 | 58% | 59% | 4,288 |
| 3,250 | 5/5 | RM24,000 | RM24,250 | RM25,100 | 3,313 | 63% | 54% | 3,971 |
| 3,500 | 5/5 | RM26,250 | RM26,750 | RM28,000 | 3,521 | 67% | 65% | 6,632 |
| 3,750 **(knee)** | 5/5 | RM30,250 | RM30,250 | RM32,350 | 3,795 | 73% | 62% | 6,348 |
| 4,000 | 5/5 | RM34,250 | RM34,750 | RM35,000 | 4,001 | 77% | 61% | 6,393 |
| 4,250 | 5/5 | RM40,600 | RM40,850 | RM41,100 | 4,292 | 82% | 65% | 8,049 |
| 4,500 | 5/5 | RM46,600 | RM48,250 | RM51,000 | 4,519 | 87% | 71% | 11,204 |
| 4,750 | 5/5 | RM59,100 | RM59,600 | RM61,350 | 4,753 | 91% | 73% | 13,293 |
| 5,000 | 5/5 | RM79,350 | RM79,850 | RM80,850 | 5,002 | 96% | 72% | 12,993 |

### Figures
![Cost-supply curve, n = 5 runs per target](fig/e4_front.png)

### Findings
- 20 of 20 targets were met by at least one run.
- Cheapest cost rises from RM4,000 at 250 m3/yr to RM79,350 at 5,000 m3/yr; monotonic: yes.
- Highest reliability reached: 96% of the 5,220 m3/yr demand (supply can never exceed demand).
- At the knee (3,750 m3/yr) the tuned GA's cheapest design costs RM30,250 with reliability 73%.

### Problems and deviations
- None.

### Regression comparison (old run `20261130-044954-jps2024`)
| Quantity | New | Old | Same? |
|---|---|---|---|
| Feasible targets | 20 | 20 | same |
| Lowest cost | RM4,000 | RM4,000 | same |
| Highest cost | RM79,350 | RM78,600 | DIFFERENT |
| Cost at knee | RM30,250 | RM26,250 | DIFFERENT |
| Max reliability | 96% | 96% | same |
| Best cost at the OLD knee target (3,500 m3/yr) | RM26,250 | RM26,250 | same |

The knee moved from 3,500 (old) to 3,750 m3/yr (new), so e3 and knee costs are at different targets; the last row compares the two runs at the same target (RM26,250 new vs RM26,250 old).
