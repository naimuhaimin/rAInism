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
