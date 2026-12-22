# Progress (gate reports)

| Phase | Date | Commit | Tests | Notes |
|---|---|---|---|---|
| P0 | 2026-12-04 | 6c6e6c3 | n/a | repo, env, gitignore, requirements |
| P1 | 2026-12-04 | see git log | 7 passed | rainfall cleaning exact match with old report |
| P2 | 2026-12-04 | see git log | 64 passed | engine; worked example exact (RM36,350; 20.0 / 139.8 m3) |
| P3 | 2026-12-04 | see git log | 76 passed | pipeline; quick run ~30 s; workers/resume byte-identical |
| P4 | 2026-12-04 | see git log | 76 passed | full run 20261204-0303-jps2024; knee 3,750; 3 tuning winners differ from old |
| P5 | 2026-12-04 | see git log | 79 passed | scaling run 20261204-0319-scaling; Part A 100/100/100/97/87% |
| P6 | 2026-12-04 | see git log | 81 passed | offline designer; JS/Python parity on 200 designs; 3 screenshots |
| P7 | 2026-12-07 | see git log | 120 passed | web system built from scratch (old server deleted); design in docs/USER_SYSTEM.md |
| P8 | 2026-12-04 | see git log | see below | O3 done after .env: G0-G4 and G3 run (models changed by the student); G5 skipped |
| P9 | 2026-12-04 | see git log | 85 passed | chapter4.tex, Figures 3.2/3.3; LaTeX not installed, static checks only |

## GATE 0 (P0 setup)
- Working directory: `C:\Users\Naim\Documents\Naim\UITM\DEGREE\FYP\rAInism`; `git rev-parse --show-toplevel` prints this folder (own repo, branch `main`).
- Parent repo `FYP` (read-only `git -C .. status --short`): tracks only `Naim.txt` (1 commit, "Initial commit"). Untracked there: `Chapter 6 - Rainwater Harvesting.pdf`, `ERC/`, `PROPOSAL SUBMISSION/`, `RWH_Blueprint.pdf`, `WEEK 6.pdf`, `rAInism/`, `rwh-ga-fyp.zip`. Left untouched, for the student to decide.
- Python: conda env `rainism`, Python 3.12.16, `C:\Users\Naim\anaconda3\envs\rainism\python.exe`. Installed numpy, pandas, openpyxl, matplotlib, scipy, pyyaml, pytest.
- `.env`: not present in the project folder (P8 needs it; see BLUEPRINT 0a hard stop).
- Planning files committed unchanged: `O3_GENAI_SPEC.md`, `O3_EXPERIMENTS.md`, `configs/genai.yaml`, `.env.example`.

## GATE 1 (P1 data)
- Raw workbook copied byte-for-byte; sha256 `9688b0d362c2d2f681bbff76d799042b9acb9aa07f478978f9cd9248badd1891` (matches old prefix `9688b0d362c2d2f6`), in `data/raw/SHA256SUMS`.
- `python -m experiments clean-rain` -> `data/clean/rain_daily_2024.csv` (date, rain_mm, valid_hours, flagged) + `rain_2024_cleaning_report.md/.json`.
- Regression vs old report: EXACT match on all checked values (records, -9999 count, duplicate stamps, absent hours, valid hours and %, flagged days and dates, annual and flagged-day rain, file-column mismatch). The daily rain column is identical to the old CSV. Test `tests/test_rainfall.py::test_regression_matches_old_report` reads the old JSON (no typed numbers).
- `data/sites/case_study_8x3.csv`: same values as old `site_demo.csv`, ASSUMED layout header comment.
- Tests: 7 passed.

## GATE 2 (P2 engine)
- `rwh_proto/`: `inputs.py` (Site, Catalogue, MSMA demand, CSV loaders), `fixtures.py` (demo site + synthetic rain, TEST ONLY), `chromosome.py` (2N+M genes, decode, repair, phenotype key, distinct random population), `fitness.py` (cost breakdown, daily YAS balance vectorised over tanks, fast scalar supply, `evaluate` with volumetric reliability, overflow m3/yr and share, per-tank results), `ga.py` (3 selections, 3 crossovers, 3 mutations by name, elitism, duplicate removal, Deb feasibility-first, fixed generations, `on_generation` progress/cancel callback, per-run evaluation counter, single seeded RNG), `exhaustive.py` (enumeration + `count_designs`).
- Regression check (EXACT): the worked example was computed by the new engine first, then written into the test: cost RM36,350 (tanks 60 m3 x RM400, pipe 97 m = RM4,850, 5 connections = RM7,500); rain [0,12,30,0,2]: tank 2 supplies 20.0 m3, overflows 139.8 m3 (end storage 3.995 m3).
- Tests: 64 passed (`tests/test_engine.py` 57 + rainfall 7).
- Speed: one case-study GA run (pop 20, 250 generations, JPS 2024 rain) about 0.85 s on this PC.
- One test fix (not an engine change): the tiny-site exact-optimum test first used the untuned start settings (random_reset, pm 0.02) and missed the optimum on seed 0; the OLD test used the old GAConfig defaults (tournament, block_uniform, creep, pc 0.9, pm 1/L). The test now uses those, over 5 seeds.

## GATE 3 (P3 pipeline skeleton)
- `python -m experiments run [--quick] [--workers N] [--resume runs/<id>] [--only ...]`, `python -m experiments report --run runs/<id>`, `python -m experiments clean-rain`.
- Run folder `runs/<YYYYMMDD-HHMM>-<label>/`: `config.yaml`, `meta.json` (git hash, dirty flag, Python + package versions, start/end, seconds per experiment), `raw/*.csv`, `fig/*.png` (200 dpi) + `.pdf`, `tex/*.tex` (booktabs), `tex/numbers.tex`, `tex/compile_check.tex`, `REPORT.md` (what was tested, settings, results with reliability and overflow beside every cost, statistics, figures, findings, problems, regression comparison with the old run), `log.txt`. `runs/latest` names the newest run.
- A full run is refused on a dirty git tree (runs/ excluded from the check); quick runs allowed.
- Modules: e0 (pytest engine + rainfall, data sanity, JS parity when built), kn, e2, e3, ec, e1, e4; e5 stub (optional, not run).
- Quick run end to end: about 30 s with 4 workers (smoke settings as in the old config).
- Tests: 76 passed (`tests/test_pipeline.py` 12 new: workers 1 vs 3 and resume give byte-identical raw CSVs, report rebuild is stable, dirty-tree refusal, knee rule, winner rule, statistics, macro names).

## GATE 4a (kn) and GATE 4b (P4 full run)
Run `runs/20261204-0303-jps2024` (commit 73310b0, clean tree; 202 s with 7 workers). Full write-up: `runs/20261204-0303-jps2024/REPORT.md` (copied to `results/case_study/`). Report rebuilt after the run with two presentation-only fixes (10-colour palette in e3 convergence; extra regression row in e4); raw CSVs unchanged.
- **GATE 4a, knee:** 3,750 m3/yr = 72% of the 5,220 m3/yr demand; cheapest cost there RM30,100 (untuned GA, best of 5). Old run: 3,500 m3/yr. **Difference = 1 grid step (250 m3/yr), within the BLUEPRINT tolerance.** Figure `fig/kn_knee.png`.
- **e2 tuned configuration:** SM = Rank, CM = Block uniform, MM = Random reset, PC = 0.6, PM = 0.02, PS = 80 (62 generations at the 5,000-evaluation budget). Only the mutation step was significant (H = 7.79, df = 2, p = 0.020, epsilon^2 = 0.269); Dunn + Holm: Random reset vs Block swap p(Holm) = 0.016.
- **DIFFERENT TUNING WINNERS vs old run (recorded prominently, new results used):** crossover Block uniform (old One-point), mutation Random reset (old Creep), population 80 (old 60) -> 62 generations (old 83). Selection, PC and PM are the same. The crossover and PS steps were not significant (p = 0.323 and 0.310), so these winners are not statistically distinguishable from the old ones.
- **e3:** best RM30,250, median RM30,250, worst RM31,350 (10/10 feasible), reliability 72%, overflow 63% of inflow; best known RM30,100 (from tuning). Old e3 median RM26,750 at the old target 3,500; at that same target the new e4 sweep gives RM26,250 = old knee cost.
- **ec:** 3/10 runs improved after generation 62 (largest gain RM250); median at 62 and at 500 both RM30,250.
- **e1:** exact optimum in 78/80 runs (98%; old 95%), max gap 0.56% (old 5.62%), 1,897 designs vs 5,040 requests per GA run.
- **e4:** 20/20 targets feasible, cost RM4,000 to RM79,350, monotonic, max reliability 96%.
- e0 parity was "skipped" in this run because `rwh_ui/parity_check.py` was built later (P6); parity now passes separately (see GATE 6).
- Figures checked by eye: kn_knee, e2_boxplots, e3_layout, e3_convergence, ec_convergence, e1_hit_rate, e4_front (readable, nothing cut off).

## GATE 5 (P5 scaling test)
Run `runs/20261204-0319-scaling` (commit 277f86e, clean; 198 s, 7 workers); outputs copied to `results/scaling/`. Tuned settings from `runs/20261204-0303-jps2024`, no retuning. 1 site per N, demand per roof area, fractions 0.25/0.50/0.75 (Resolved question 7).
- Part A exact-hit rate N = 2..6: 100 / 100 / 100 / 97 / 87% (old: 100 / 100 / 100 / 93 / 83%); worst gaps 0 / 0 / 0 / 3.20 / 5.05% (old N = 6: 9.03%). Kruskal-Wallis across N: H = 12.24, df = 4, p = 0.016.
- Part B median gap to best known, B1 (62 gens) / B2 (500 gens): N = 4: 0.00 / 0.00%; N = 8: 0.50 / 0.50%; N = 12: 2.90 / 1.99%; N = 16: 2.09 / 0.28% (old B1: 0.00 / 4.41 / 2.65 / 2.63%). B1 across N: H = 13.32, df = 3, p = 0.004.
- Same pattern as the old run (hit rate falls with N; longer runs close most of the gap); exact values differ (new RNG, new tuned settings). Differences listed in `runs/20261204-0319-scaling/REPORT.md`.
- Figures checked: scaling_hit_rate, scaling_gap.

## GATE 6 (P6 browser app)
- `rwh_ui/engine.js`: JavaScript port of the 19-gene engine (same chromosome, cost, YAS balance, operators, feasibility-first GA, per-run evaluation count; own seeded RNG). `template.html` + `build.py` -> single offline `rwh_ui/index.html` (about 41 kB) with the real JPS 2024 daily rainfall, case-study defaults, the tuned GA settings and knee target, and the e3 best design embedded from run 20261204-0303-jps2024. The page has a "server mode" hook (`window.RWH_SERVER`) for P7.
- Parity (`python rwh_ui/parity_check.py`, Node 20.18.0): 200 random case-study designs on JPS 2024 rain: cost difference 0, supply/overflow/inflow differences below 3e-11 m3; worked example and all 27 operator combinations pass. Also in `tests/test_ui.py` and in e0 for future runs.
- Screenshots (Playwright 1.65.3 driving the installed Chrome; the bundled-Chromium download stalled and was stopped): `docs/screens/ui_01_inputs.png`, `ui_02_best_design.png` (case-study best design recomputed in the browser: RM30,250, 3,769 m3/yr, 72%, overflow 63%, identical to Python e3), `ui_03_ga_run.png` (3 browser GA runs). No page errors.
- Tests: 81 passed.

## P7 web server: HARD STOP (BLUEPRINT 0a: a named file or data source is missing)
- P7 says: rebuild `rwh_server` per `docs/USER_SYSTEM.md`, copied from OLD-SERVER first.
- OLD-SERVER `C:\Users\Naim\Documents\Naim\UITM\DEGREE\FYP\rwh-ga-fyp\rwh-ga-fyp` does not exist, and no `rwh-ga-fyp_OLD_server_backup` or `USER_SYSTEM.md` was found under Documents, Desktop or Downloads (depth 6). `FYP\rwh-ga-fyp.zip` holds only the old research engine (no `rwh_server`, no `USER_SYSTEM.md`).
- Waiting for the student: the location of the old server folder / `USER_SYSTEM.md`.
- Also noted for P8: there is no `.env` in the project folder (P8 hard stop: P8 would be skipped and P9 finished without O3 results).

- 2026-12-04: the student chose to skip P7 and continue.

## P8 O3 GenAI: SKIPPED
- No `.env` in the project folder (checked again before P8). BLUEPRINT 0a: skip P8, finish P9 without O3 results. Nothing of the O3 layer was built or run; chapter 4 states that O3 results are not reported yet.

## GATE 9 (P9 report assets)
- `report/chapter4.tex` (+ `report/preview_ch4.tex`): inputs `numbers.tex`, every table and figure from `runs/20261204-0303-jps2024` and `runs/20261204-0319-scaling`; no number typed by hand (scaling prose refers to its tables). Sections: verification, knee, tuning (six steps), final runs, recommended design, convergence, validation, cost-supply curve, scaling, O3 (not run), limitations, summary.
- `docs/figures/make_figures.py` redraws Figure 3.2 (architecture incl. GenAI layer; no server, P7 not built) and Figure 3.3 (19-gene chromosome, example = cheapest e3 design), operators read from the run. PNG (200 dpi) + PDF; both checked by eye.
- Compile check: `latexmk`/`pdflatex` are NOT installed, so the chapter was not compiled. Replaced by `tests/test_report.py` (every \input and figure path exists, every macro defined, every 
ef has a label, braces balance, no typed RM figure). Compile on Overleaf or after installing MiKTeX: `latexmk -pdf preview_ch4.tex` in `report/`.
- Tests: 85 passed.

## P8 O3 GenAI (after .env was created)
- Setup: google-genai 3.7.0, groq 1.7.0, openai, textstat 0.7.13, python-dotenv installed (approved list). Both keys accepted (model listing + tiny calls). `.env` never opened or printed.
- **M1 = gemini-3.8-flash** (listed and test-called 2026-12-04). **M2/M3: Llama 3.3 70B and Llama 3.1 8B are not offered by Groq -> G3 waits for the student** (DECISIONS 23).
- GATE 0a (continuous): fact-sheet GA reruns in `runs/o3/*-ga-FS-*` (settings DECISIONS 24). FS-B 1,955 vs target 1,875 m3/yr, RM12,000, reliability 37%; FS-C (5 roofs) 2,324 vs 2,286 m3/yr, RM18,250; FS-X1 no feasible run: least-violating design RM16,000 vs budget RM15,125 and 2,548 vs 3,750 m3/yr (over budget and short); FS-X2 981 vs 750 m3/yr, reliability 19% (qualifies).
- G0 (`runs/o3/G0_20261204-1251`): 3 calls, pass_first 3/3, invented 0, no fallback. GATE 0 drafted items frozen (DECISIONS 28).
- **G1 STOPPED (free-tier daily limit):** `runs/o3/G1_20261204-1258` has 5 of 45 cells (all 5 passed the validator first try); then HTTP 429 "Generate content requests per day limit exceeded on Free Tier", quota 20 requests/day per model for gemini-3.8-flash (retry after about 2h51m, i.e. the next daily reset). Saved progress; resume with `python -m rwh_proto.genai.experiments --exp G1 --resume runs/o3/G1_20261204-1258`. At 20 calls/day the remaining G1+G2+G4 (about 175 calls incl. retries) would take about 9 days; today's 20 calls also covered the model test calls and G0. Waiting for the student's decision (model / quota) and the G3 model decision.
- Student decisions (2026-12-04): M1 = gemini-3.5-flash-lite (thinking_level minimal), M2 = openai/gpt-oss-120b, M3 = openai/gpt-oss-20b (Groq, reasoning effort low). Logged in results/o3/CHANGELOG.md and DECISIONS 29. G0 rerun on the new M1: `runs/o3/G0_20261204-1315`, pass_first 3/3. Earlier G0/G1 folders on gemini-3.8-flash and a truncated G0 (thinking budget ignored) are kept but not reported.

## P8 O3 experiments (GATE 1, GATE 3, GATE 4; continuous mode) - all on 2026-12-04
Report: `results/o3/O3_RESULTS_REPORT.md` (rebuilt from the registered runs in `results/o3/runs.json`); figures `results/o3/figures/`, screenshots `results/o3/screenshots/`, LaTeX tables + macros `results/o3/tables/`. Changes to frozen items: `results/o3/CHANGELOG.md`.
- G0 `runs/o3/G0_20261204-1315` (gemini-3.5-flash-lite): pass_first 3/3.
- G1 `runs/o3/G1_20261204-1316`: pass_first 45/45 (GATE 1 >= 90%: continue), invented 0. FK grade ENG 6.7 / MGR 4.7 / LAY 5.7 (H = 17.66, p < 0.001, eps2 = 0.401) - LAY is NOT the easiest. Coverage 1.00 everywhere (ceiling). 13/45 texts copy field names such as tanks_rm.
- G2 `runs/o3/G2_20261204-1320` (ex1): pass_first 45/45; coverage tie -> rule keeps zs. ex1 makes LAY easiest (4.9; Holm p = 0.006) and stops field-name leaks (0/45).
- G4 `runs/o3/G4_20261204-1324` (zs): pass_first 30/30 but only 16/30 disclose a failure; all 14 non-disclosing texts show supply and target numbers without saying the design fails. FS-X1 ENG 1/5, FS-X2 MGR 0/5. 4 softening flags.
- G3 `runs/o3/G3_20261204-1340` (rerun after the validator fix): gpt-oss-120b pass_first 42/45 (3 invented), gpt-oss-20b 37/45 (9 invented, 5 fallbacks, 1 API connection error logged). 10 of 12 invented numbers are number words the model derived (e.g. 'five' unconnected roofs). No invented number reached a shown text.
- Validator fix (CHANGELOG): U+202F narrow no-break thousands separators written by gpt-oss were split and flagged; re-validation showed 0 changes for G0/G1/G2/G4 and 3/90 for the first G3 run, so G3 was rerun. Superseded folders kept, not reported: G0_20261204-1251, G1_20261204-1258 (gemini-3.8-flash), G0_20261204-1314 (thinking budget ignored), G3_20261204-1327 (old validator).
- G5 (human rating) skipped: no raters confirmed. Chapter 4 now has an O3 section from `results/o3/tables/o3_numbers.tex`.

## O3 models in the system (2026-12-04)
- `python -m rwh_proto.genai.run_genai --run runs/<run> [--model all|M1|M2|M3] [--persona all|ENG|MGR|LAY]` explains a GA run's best design and saves it in a new folder `runs/<run>/genai/<stamp>/` (fact sheet, one validated text + call log per persona and model, summary.csv). Case study: `runs/20261204-0303-jps2024/genai/20261204-1431` - 9 texts, all passed the validator (gpt-oss-120b MGR after its one retry), no fallback.
- Browser designer (`rwh_ui/index.html`): new "Explanation for different readers" card - model switcher (gemini-3.5-flash-lite = default, labelled recommended; gpt-oss-120b; gpt-oss-20b), reader buttons (Engineer / Facility manager / Non-technical approver), "numbers verified" badge (or a template warning), validated numbers highlighted. The page embeds saved texts only and never calls an LLM, so no key reaches the browser (O3_GENAI_SPEC 9). Screenshots `docs/screens/ui_04_explanation_gemini_ENG.png`, `ui_05_explanation_gpt-oss-20b_LAY.png`.
- Known limitation seen in the saved texts: the gpt-oss-20b lay text calls the overflow '63% of the annual demand' (the fact sheet says 63% of the inflow). The number is right, its meaning is not; the validator checks numbers by value only (DECISIONS 26).
- Tests: 103 passed.

## GATE 7 (P7 web system, built from scratch on 2026-12-07)
- The old server and its design document were deleted (student, 2026-12-07); a new design was written first: `docs/USER_SYSTEM.md`.
- `rwh_server/` (Flask 3.1.3 + SQLite, fresh database in `instance/rwh.db`, git-ignored): accounts, sites, runs, explanations, activity log; JSON API; the rwh_ui designer served in server mode (`/designer?site=<id>`: "Run" posts the inputs to `/api/runs`).
- Engine: runs execute the Python engine in background threads (2 at a time, 1 active per user, progress + cancel through the GA callback). Real JPS 2024 rainfall by default; synthetic only as an explicit option, labelled SYNTHETIC in results and fact sheets. Defaults from `configs/case_study.yaml` and run 20261204-0303-jps2024 (knee 3,750 m3/yr, tuned GA, seeds 100-109).
- Check: a default server run reproduces the P4 final runs exactly (best and median RM30,250, worst RM31,350, 10/10 feasible), since it uses the same engine and seeds.
- Security (docs/USER_SYSTEM.md 4): scrypt hashes (test checks the stored hash starts with 'scrypt:' and never contains the password), CSRF on every POST/PUT/DELETE, new session + fresh CSRF token at sign-in, login throttling (5 failures / 15 min -> 429), per-user filtering (another user's ids -> 404), audit log of every account/site/run/explain event (no passwords), security headers (CSP, X-Frame-Options DENY, nosniff), safe `next` redirects, input limits.
- GenAI (D-O3-4: on demand): "Explain this design" on a finished run; models M1/M2/M3 selectable (M1 default); fact sheet built from the run's stored design (`fact_sheet_from_design`, refactored out of `build_fact_sheet`; FS-A output unchanged byte for byte); validator + fallback as in O3; keys stay on the server.
- Tests: `tests/test_server.py` 16 tests covering every page and API route (fake LLM; real engine with small GA settings); all suites 120 passed.
- Bug found by the browser check and fixed: number fields with `step` values (e.g. target step 10 from min 1, budget step 1000 from min 1) made the browser silently refuse the knee value 3,750 and the budget 150,000; all decimal fields now use step="any".
- Screenshots (Playwright, throwaway database and one-off account, real M1 explanation): `docs/screens/server_01_login.png` ... `server_10_activity_log.png`. The server-mode designer "Run" was also checked end to end in a browser.

## GATE 9 update (2026-12-08): report assets after P7
- Figure 3.2 redrawn with the web-system layer (browser -> server -> GA / GenAI; keys only on the server), from `docs/figures/make_figures.py`.
- `report/chapter4.tex`: new section "Implemented system" (offline designer + parity, web system, security, the server run reproducing the e3 results via the \EThree macros, screenshots server_05 and server_07); single-machine limitation added. Static checks pass (LaTeX still not compiled on this PC).
- Chapter 4 doc (https://claude.ai/artifact/CKPufL1snQqo9b6furUG95): same section, new Figure 3.2 and the two screenshots.

## P7 update (2026-12-11): web system improvements
- Explanations now run as background jobs (`explain_jobs` table; one text per model and persona saved as soon as it is ready; live progress on the run page; one active job per run, otherwise 409). The page no longer waits 5-45 s on the AI calls.
- Run export: `/runs/<id>/export.csv` (per-seed results with settings, rainfall and the honesty label as comment lines) and `/runs/<id>/export.json` (settings, site snapshot, results, latest explanations); both per-user (404 for others) and logged in the activity log.
- Run form target presets: case-study knee, 50% and 75% of the site's own MSMA demand (computed from the site).
- `docs/USER_SYSTEM.md` updated (data model, pages, API, section 10 Changes). Tests: `tests/test_server.py` 18 passed; screenshots retaken (`docs/screens/server_*.png`).
- 2026-12-11: design visualisation on the run page. Roofs, pipes and tanks of the best design; Play replays the daily balance (pipe flow on wet days, tank levels, spills, daily use) with a rainfall and %-full timeline. Numbers recomputed by `rwh_proto.fitness.simulate`; test checks yearly supply and overflow match the run's evaluation. Labelled schematic, not to scale (assumed layout, distance table only).
