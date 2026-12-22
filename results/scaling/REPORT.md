# Scaling test: summary

Run `20261204-0319-scaling`; tuned settings from `runs/20261204-0303-jps2024` (SM = Rank, CM = Block uniform, MM = Random reset, PC = 0.6, PM = 0.02, PS = 80, 62 generations). Assumed test sites (except the 8-roof case study); illustrative prices; real JPS 2024 rainfall (one year).

- Part A, N = 2: exact optimum found in 30/30 runs (100%); worst gap 0.00%.
- Part A, N = 3: exact optimum found in 30/30 runs (100%); worst gap 0.00%.
- Part A, N = 4: exact optimum found in 30/30 runs (100%); worst gap 0.00%.
- Part A, N = 5: exact optimum found in 29/30 runs (97%); worst gap 3.20%.
- Part A, N = 6: exact optimum found in 26/30 runs (87%); worst gap 5.05%.
- Part B, N = 4, B1 (62 generations): median gap to best known 0.00%, worst 2.60%; median runtime 1.9 s per run.
- Part B, N = 4, B2 (500 generations): median gap to best known 0.00%, worst 0.00%; median runtime 13.4 s per run.
- Part B, N = 8, B1 (62 generations): median gap to best known 0.50%, worst 2.99%; median runtime 2.5 s per run.
- Part B, N = 8, B2 (500 generations): median gap to best known 0.50%, worst 2.16%; median runtime 17.0 s per run.
- Part B, N = 12, B1 (62 generations): median gap to best known 2.90%, worst 6.67%; median runtime 3.0 s per run.
- Part B, N = 12, B2 (500 generations): median gap to best known 1.99%, worst 3.23%; median runtime 22.5 s per run.
- Part B, N = 16, B1 (62 generations): median gap to best known 2.09%, worst 4.11%; median runtime 3.6 s per run.
- Part B, N = 16, B2 (500 generations): median gap to best known 0.28%, worst 0.85%; median runtime 26.9 s per run.
- Kruskal-Wallis on Part A gaps across N: H = 12.24, df = 4, p = 0.016, epsilon^2 = 0.082.
- Kruskal-Wallis on Part B arm B1 gaps across N: H = 13.32, df = 3, p = 0.004, epsilon^2 = 0.342.
- Only 1 generated site per N, so the results may not generalise to other layouts of the same size. Settings tuned on the 8-roof case study were used unchanged (no retuning).


## Part A

Scaling Part A: tuned GA against the true optimum (exhaustive search), M = 2 tank sites.

| N | Designs | Target m3/yr (share of max) | Exact optimum | Exact hits | Median gap % | Worst gap % | Feasible | Evals/run |
|---|---|---|---|---|---|---|---|---|
| 2 | 361 | 326 (25%) | RM4,600 | 10/10 | 0.00 | 0.00 | 10/10 | 5,040 |
| 2 | 361 | 652 (50%) | RM6,600 | 10/10 | 0.00 | 0.00 | 10/10 | 5,040 |
| 2 | 361 | 978 (75%) | RM10,600 | 10/10 | 0.00 | 0.00 | 10/10 | 5,040 |
| 3 | 1,897 | 429 (25%) | RM4,400 | 10/10 | 0.00 | 0.00 | 10/10 | 5,040 |
| 3 | 1,897 | 858 (50%) | RM6,400 | 10/10 | 0.00 | 0.00 | 10/10 | 5,040 |
| 3 | 1,897 | 1,287 (75%) | RM12,400 | 10/10 | 0.00 | 0.00 | 10/10 | 5,040 |
| 4 | 7,561 | 820 (25%) | RM6,100 | 10/10 | 0.00 | 0.00 | 10/10 | 5,040 |
| 4 | 7,561 | 1,639 (50%) | RM12,100 | 10/10 | 0.00 | 0.00 | 10/10 | 5,040 |
| 4 | 7,561 | 2,458 (75%) | RM20,250 | 10/10 | 0.00 | 0.00 | 10/10 | 5,040 |
| 5 | 26,665 | 856 (25%) | RM6,500 | 10/10 | 0.00 | 0.00 | 10/10 | 5,040 |
| 5 | 26,665 | 1,713 (50%) | RM12,500 | 9/10 | 0.00 | 3.20 | 10/10 | 5,040 |
| 5 | 26,665 | 2,569 (75%) | RM24,150 | 10/10 | 0.00 | 0.00 | 10/10 | 5,040 |
| 6 | 88,201 | 838 (25%) | RM6,500 | 10/10 | 0.00 | 0.00 | 10/10 | 5,040 |
| 6 | 88,201 | 1,676 (50%) | RM13,850 | 9/10 | 0.00 | 5.05 | 10/10 | 5,040 |
| 6 | 88,201 | 2,513 (75%) | RM25,150 | 7/10 | 0.00 | 2.98 | 10/10 | 5,040 |

*Assumed test sites (except the 8-roof case study); illustrative prices; real JPS 2024 rainfall (one year).*


![Part A hit rate, n = 30 runs per N](fig/scaling_hit_rate.png)

## Part B

Scaling Part B: tuned GA on larger sites, M = 3 tank sites; gap to the best known cost (lowest feasible over arms B1 and B2), not a proven optimum.

| N | Genes | Arm | Median cost | Worst cost | Best cost | IQR | Feasible | Median gap % to best known | Still improving at end | Median s/run |
|---|---|---|---|---|---|---|---|---|---|---|
| 4 | 11 | B1 (62 gens) | RM21,150 | RM21,700 | RM21,150 | RM550 | 10/10 | 0.00 | 0/10 | 1.9 |
| 4 | 11 | B2 (500 gens) | RM21,150 | RM21,150 | RM21,150 | RM0 | 10/10 | 0.00 | 0/10 | 13.4 |
| 8 | 19 | B1 (62 gens) | RM30,250 | RM31,000 | RM30,100 | RM188 | 10/10 | 0.50 | 1/10 | 2.5 |
| 8 | 19 | B2 (500 gens) | RM30,250 | RM30,750 | RM30,100 | RM300 | 10/10 | 0.50 | 0/10 | 17.0 |
| 12 | 27 | B1 (62 gens) | RM47,850 | RM49,600 | RM46,800 | RM625 | 10/10 | 2.90 | 2/10 | 3.0 |
| 12 | 27 | B2 (500 gens) | RM47,425 | RM48,000 | RM46,500 | RM800 | 10/10 | 1.99 | 2/10 | 22.5 |
| 16 | 35 | B1 (62 gens) | RM72,025 | RM73,450 | RM70,850 | RM1,100 | 10/10 | 2.09 | 2/10 | 3.6 |
| 16 | 35 | B2 (500 gens) | RM70,750 | RM71,150 | RM70,550 | RM112 | 10/10 | 0.28 | 1/10 | 26.9 |

*Assumed test sites (except the 8-roof case study); illustrative prices; real JPS 2024 rainfall (one year).*


![Part B gap, n = 10 runs per arm](fig/scaling_gap.png)

![Part B last improvement](fig/scaling_last_improvement.png)

## Findings

- Part A, N = 2: exact optimum found in 30/30 runs (100%); worst gap 0.00%.

- Part A, N = 3: exact optimum found in 30/30 runs (100%); worst gap 0.00%.

- Part A, N = 4: exact optimum found in 30/30 runs (100%); worst gap 0.00%.

## Regression comparison with OLD-RESEARCH `results/scaling/summary.md`

Old run, as written in its summary (read-only, compared line by line with the new summary above; RNG, code and tuned settings differ):

- OLD: Part A, N = 2: exact optimum found in 30/30 runs (100%); worst gap 0.00%.
- OLD: Part A, N = 3: exact optimum found in 30/30 runs (100%); worst gap 0.00%.
- OLD: Part A, N = 4: exact optimum found in 30/30 runs (100%); worst gap 0.00%.
- OLD: Part A, N = 5: exact optimum found in 28/30 runs (93%); worst gap 3.20%.
- OLD: Part A, N = 6: exact optimum found in 25/30 runs (83%); worst gap 9.03%.
- OLD: Part B, N = 4, B1 (83 generations): median gap to best known 0.00%, worst 0.00%; median runtime 2.1 s per run.
- OLD: Part B, N = 4, B2 (500 generations): median gap to best known 0.00%, worst 0.00%; median runtime 11.4 s per run.
- OLD: Part B, N = 8, B1 (83 generations): median gap to best known 4.41%, worst 7.28%; median runtime 2.5 s per run.
- OLD: Part B, N = 8, B2 (500 generations): median gap to best known 0.57%, worst 6.32%; median runtime 13.3 s per run.
- OLD: Part B, N = 12, B1 (83 generations): median gap to best known 2.65%, worst 4.34%; median runtime 2.7 s per run.
- OLD: Part B, N = 12, B2 (500 generations): median gap to best known 1.09%, worst 1.93%; median runtime 17.7 s per run.
- OLD: Part B, N = 16, B1 (83 generations): median gap to best known 2.63%, worst 8.40%; median runtime 3.0 s per run.
- OLD: Part B, N = 16, B2 (500 generations): median gap to best known 0.57%, worst 2.10%; median runtime 16.9 s per run.
