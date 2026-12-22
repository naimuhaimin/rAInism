# rAInism rebuild blueprint (from zero, one clean project)

Start date: 4 Dec 2026. Owner: Naim Muhaimin bin Rosham Kadiman (2025179917). Supervisor: Dr. Ezzatul Akmal Kamaru Zaman.

This file tells Claude Code how to rebuild the whole FYP system and every experiment in ONE new folder, phase by phase. `CLAUDE.md` holds the decisions (the "what"); this file holds the order and the checks (the "how").

---

## 0. Ground rules (read before every phase)

1. **One project, one folder:** `C:\Users\Naim\Documents\Naim\UITM\DEGREE\FYP\rAInism`. At the start of every session, print the current working directory and confirm it is exactly this folder. If it isn't, stop.
2. **Old folders are read-only references**, never edited, never copied wholesale:
   - `C:\Users\Naim\Documents\rwh-ga-fyp` ("OLD-RESEARCH": real-rain pipeline, 19 genes, run `runs/20261130-044954-jps2024`, scaling run `runs/20261203-202812-scaling`)
   - `C:\Users\Naim\Documents\Naim\UITM\DEGREE\FYP\rwh-ga-fyp\rwh-ga-fyp` ("OLD-SERVER": Flask web system on the old 22-gene engine; I may rename its outer folder to `rwh-ga-fyp_OLD_server_backup`)
   - `MERGE_PLAN.md`, `START_MERGE.md` and `START_O3.md` in OLD-RESEARCH are OBSOLETE (the merge was cancelled in favour of this rebuild). Ignore them.
   You may READ them to check a number or a behaviour. Write new code here; do not paste old modules in. Exception: the raw rainfall workbook (copied unchanged, see P1).
3. **Never open, print or copy `.env`, `instance/secret_key` or any password hash.**
4. **Every phase ends at a GATE**: tests green, a commit, a gate report in `docs/PROGRESS.md`. Then CONTINUE to the next phase (see 0a).
5. **No number is typed by hand** into a report, test expectation or table. Numbers come from running code.
6. **Same top-level names as before** (`rwh_proto`, `rwh_ui`, `rwh_server`, `experiments`) so the existing specs (`O3_GENAI_SPEC.md`, `O3_EXPERIMENTS.md`, `docs/USER_SYSTEM.md`) still fit.
7. If something here conflicts with `CLAUDE.md`, or needs a decision not written down, STOP and ask.

---

## 0a. Run mode: CONTINUOUS (one run, P0 to P9)

Do not stop at gates and do not ask questions that `CLAUDE.md` ("Resolved questions") or the old code can answer. At each gate: write the gate report in `docs/PROGRESS.md` (what was built, tests, key numbers, regression comparison, figures and screenshots produced), commit, and go on. This also applies to the gates inside `O3_EXPERIMENTS.md`: use its proposed settings, write the drafted checklists, jargon list and example to `docs/DECISIONS.md`, and continue.

**Hard stops (the only reasons to stop and ask):**
- An EXACT regression check fails after 3 honest fix attempts: rainfall cleaning numbers (P1) or the worked example (P2).
- Tests you cannot get green after 3 attempts.
- A file or data source this blueprint names is missing or unreadable.
- Anything that would delete or overwrite files outside `rAInism`, or rewrite git history.
- A package not on the approved list in `CLAUDE.md`.
- P8 only: `.env` missing or a key rejected. Then skip P8, finish P9 without O3 results, and report.

Not a stop: tuning winners, knee or scaling numbers differing from the old runs. Record the difference in `REPORT.md` and continue with the NEW results.

Final message when everything is done: a summary table of all phases (status, tests, commit, key results, differences vs old runs) and the paths of every report, figure and screenshot.

---

## 1. Target layout

```
rAInism/                         (project root = git root, no nested copy)
  CLAUDE.md  BLUEPRINT.md  README.md
  requirements.txt  .gitignore  .env.example
  configs/
    case_study.yaml              data, demand, prices, GA defaults, experiment settings
    scaling.yaml                 scaling test settings
    genai.yaml                   O3 models (from O3_GENAI_SPEC.md)
  data/
    raw/                         JPS workbook (unchanged) + README.md + SHA256SUMS
    clean/                       rain_daily_2024.csv + cleaning report (.md + .json)
    sites/case_study_8x3.csv     assumed 8-roof x 3-tank site
  rwh_proto/                     engine (O1)
    inputs.py  chromosome.py  fitness.py  ga.py  exhaustive.py
  experiments/                   pipeline (O1 runs, O2 tuning, validation, front, scaling)
    __main__.py  cli.py  runfolder.py  rainfall.py  stats.py  latex.py  figures.py
    e0_checks.py  kn_target.py  e2_tuning.py  e3_final.py  ec_convergence.py
    e1_validation.py  e4_front.py  e5_sensitivity.py  scaling.py
  rwh_ui/                        browser app (engine.js port + template.html + build.py + parity_check.py)
  rwh_server/                    Flask + SQLite multi-user system (phase P7, only if I confirm)
  rwh_proto/genai/               O3 layer (phase P8, per O3_GENAI_SPEC.md)
  tests/                         all pytest suites (engine, pipeline, server, genai)
  runs/                          one folder per run, never overwritten (git-ignored except summaries, see P4)
  results/                       report-ready tables/figures copied from a named run
  report/                        chapter4.tex (+ chapter3 figures)
  docs/                          PROGRESS.md, USER_SYSTEM.md, figures sources
```

---

## 2. Phases

### P0 Setup → GATE 0
1. **Parent repo check:** the parent folder `C:\Users\Naim\Documents\Naim\UITM\DEGREE\FYP` contains its own `.git`. Do NOT run any git command in the parent and do not change it. Run `git -C .. status --short` read-only and note in `docs/PROGRESS.md` what that parent repo tracks (for me to decide later). Then `git init` INSIDE `rAInism` (its own repo), branch `main`, and confirm `git rev-parse --show-toplevel` prints the `rAInism` path, not the parent.
2. Python: create the `rainism` conda env as in `CLAUDE.md` Resolved questions 6.
3. `.gitignore`: `__pycache__/`, `.pytest_cache/`, `*.pyc`, `.venv/`, `.env`, `instance/`, `.claude/worktrees/`, `.claude/settings.local.json`, LaTeX temp files. (Raw run CSVs ARE committed, so results can be regenerated.)
4. `requirements.txt`: numpy, pandas, openpyxl, matplotlib, scipy, pyyaml, pytest (flask, google-genai, groq, textstat, python-dotenv added in their phases). Install only the approved list in `CLAUDE.md`.
5. My planning files are already in the folder: `O3_GENAI_SPEC.md`, `O3_EXPERIMENTS.md`, `configs/genai.yaml`, `.env.example`. Commit them unchanged.
6. `docs/PROGRESS.md` with a table: phase, date, commit, tests, notes.
**Done when:** `git status` clean after the first commit; `.env` shows as ignored if present.

### P1 Data → GATE 1
1. Copy `data/raw/Sg. Klang at Tmn Sri Muda (Rainfall Data).xlsx` from OLD-RESEARCH byte-for-byte. Record its sha256 in `data/raw/SHA256SUMS` and check it matches the sha256 prefix `9688b0d362c2d2f6` in the old cleaning report.
2. `experiments/rainfall.py` (`python -m experiments clean-rain`), rules in `CLAUDE.md` section "Rainfall".
3. Output `data/clean/rain_daily_2024.csv` (columns `date, rain_mm, valid_hours, flagged`) + `rain_2024_cleaning_report.md/.json`.
4. Tests: -9999/blank/negative = missing; never interpolated; day valid with >= 22 valid hours; flagged day keeps the sum of its valid hours; 366 rows.
**Regression check (must match the old report exactly):** 8,773 hourly records, 146 x -9999, 2 duplicate stamps, 13 absent hours, 8,627 valid hours (98.21%), 16 flagged days, annual 2,826.5 mm. Any difference: stop and show me.
5. `data/sites/case_study_8x3.csv`: same values as OLD-RESEARCH `rwh_proto/site_demo.csv` (assumed site; say so in a header comment).

### P2 Engine (O1 core) → GATE 2
Build `rwh_proto` from the model in `CLAUDE.md`:
1. `inputs.py`: Site (N roofs, M tank sites, areas, N x M distance table, any N and M), Catalogue (volume table, price per m3, c_pipe, c_conn), demand from MSMA archetype, rainfall loader, synthetic rainfall ONLY as a test fixture.
2. `chromosome.py`: 2N + M genes `[c1,t1,...,cN,tN | V1..VM]`; decode, repair, phenotype key (dormant genes ignored), random initial population.
3. `fitness.py`: cost; daily YAS water balance per tank with 1 mm first-flush/loss deduction per rain day; demand split by connected area; outputs annual supply, reliability (share of days demand fully met), overflow, per-tank results. Vectorised where practical.
4. `ga.py`: operators selectable by name: selection {rank, roulette, tournament}, crossover {one_point, two_point, block_uniform}, mutation {random_reset, creep, block_swap}; elitism (2); duplicate removal each generation; feasibility-first comparison (Deb 2000) with constraints supply >= target and cost <= budget; fixed generations; `on_generation` callback (progress + cancel) built in from the start (needed by the server); evaluation counter; full reproducibility from a seed.
5. `exhaustive.py`: enumerate all distinct phenotypes of small sites; `count_designs(N, M, L)` formula.
6. Tests (`tests/test_engine.py`): mass balance every day; V = 0 gives zero supply; huge V gives zero overflow; zero rain gives zero supply; constant rain + demand matches a hand calculation; repair keeps genes in range; dormant genes don't change cost or key; each operator keeps validity; feasibility-first ordering; same seed = same result; callback can cancel.
**Regression check:** the worked example `[1,2,0,3,1,2,1,1,0,1,1,2,1,2,0,2, 7,3,5]` on the demo fixture (runoff 0.85, demand 16 m3/day, volume table and prices as in OLD-RESEARCH tests) costs RM36,350 (tanks (40+20) m3 x RM400 + pipe RM4,850 + connections RM7,500); over rain `[0,12,30,0,2]` tank 2 supplies 20.0 m3 and overflows 139.8 m3. Read the old test file to get the exact fixture, then compute; do not type the answer into the test until the new engine produces it independently.

### P3 Experiment pipeline skeleton → GATE 3
1. `python -m experiments run [--quick] [--workers N] [--resume runs/<id>] [--only e2,e3]` and `python -m experiments report --run runs/<id>`.
2. Run folder `runs/<YYYYMMDD-HHMM>-<label>/`: `config.yaml` copy, `meta.json` (git hash, dirty flag, python + package versions, start/end), `raw/*.csv`, `fig/*.png` + `.pdf`, `tex/*.tex`, `tex/numbers.tex` (every number the report uses as a LaTeX macro), `REPORT.md` (written results, see section 3), `log.txt`. `runs/latest` points to the newest.
3. Refuse a full run with a dirty git tree (quick runs allowed).
4. Parallel workers and resume must give byte-identical raw CSVs (test it).
5. `e0_checks.py`: engine tests + data sanity + (from P6 on) JS/Python parity.
**Done when:** `--quick` runs end to end in about a minute and the pipeline tests pass.

### P4 Experiments (O1 + O2), full run → GATE 4a (after kn) and GATE 4b (after all)
Settings come from `configs/case_study.yaml` (section 4 below). Run order: e0 → kn → e2 → e3 → ec → e1 → e4 (→ e5 only if I say so).
- **kn (target, decision D2):** cost-supply sweep with the UNTUNED start settings; target = knee (max distance below the chord of the normalised (target, cheapest cost) curve). Saved to `raw/kn_knee.csv`. **GATE 4a:** log the knee value and the curve figure, then continue to tuning.
- **e2 (O2 tuning):** six one-factor experiments in the fixed order; each factor's winner carries forward; 10 seeds; equal evaluation budget 5,000 for population size (generations = 5000 // PS); winner rule: lowest median cost, ties by SD then evaluations; Kruskal-Wallis (H, df, p, tie-corrected), Dunn + Holm only for significant factors; effect sizes.
- **e3 (final):** tuned settings, 10 fresh seeds: best/median/worst cost, reliability, overflow, evaluations, runtime; layout figure of the best design.
- **ec (convergence):** tuned settings, 500 generations, 10 seeds; reported separately; never changes the tuned settings.
- **e1 (validation):** GA vs exhaustive on a 3-roof x 2-tank site, 8 targets (10% to 95% of max supply), 10 seeds, tuned settings; hit rate, gap, and evaluations vs enumeration size printed honestly.
- **e4 (front):** epsilon-constraint sweep 250 to 5,000 m3/yr step 250, 5 seeds, tuned settings; cost-supply curve with reliability.
**Regression comparison (not a pass/fail on exact numbers):** compare with OLD-RESEARCH run `20261130-044954-jps2024`: knee, winning setting per factor, e3 median cost. RNG and code are new, so small differences are expected; list every difference in `REPORT.md`. A different tuning winner or a knee more than one step (250 m3/yr) away: record it prominently in `REPORT.md` and `docs/PROGRESS.md`, then continue with the new results.

### P5 Scaling test → GATE 5
Per `configs/scaling.yaml` (section 4). Part A: exact optimum by enumeration for N = 2..6 roofs, 2 tanks, targets 25/50/75% of max achievable, 10 seeds. Part B: N = 4, 8, 12, 16 with 3 tanks, best-known gap, arm B1 (tuned generations) vs B2 (500 generations), 10 seeds. Tuned settings from the P4 run, no retuning. Kruskal-Wallis across N.
**Regression comparison** with OLD-RESEARCH `results/scaling/summary.md` (e.g. Part A hit rates 100/100/100/93/83%); list differences.
Settings fixed in `CLAUDE.md` Resolved questions 7 (1 site per N, demand per roof area, fractions 0.25/0.50/0.75).

### P6 Browser app → GATE 6
`rwh_ui/engine.js` = JavaScript port of the 19-gene engine; `template.html` + `build.py` → single offline `index.html`; real 2024 rainfall embedded from `data/clean`; `parity_check.py` (Node.js) must agree with Python on cost and supply for 200 random chromosomes. Screenshots of the designer with the case-study best design (`docs/screens/ui_*.png`, via Playwright). If Node.js is not installed, skip `parity_check.py`, log it in `docs/PROGRESS.md` as not run, and continue (not a stop)..

### P7 Web server → GATE 7
Rebuild `rwh_server` per `docs/USER_SYSTEM.md` (copy that design doc from OLD-SERVER first), with these changes: 19-gene engine, real JPS 2024 rainfall as the default series (synthetic only as an explicit option), demand/runoff/prices defaults from `configs/case_study.yaml`, page served in "server mode". Security rules from the design doc unchanged (scrypt hashes, CSRF, throttling, per-user filtering, audit log). Fresh database. Tests for every API route. Screenshots of login, sites, runs, result pages.

### P8 O3 GenAI layer
Follow `O3_GENAI_SPEC.md` (build) then `O3_EXPERIMENTS.md` (G0 to G5, gates, figures, screenshots, report). Fact sheets come from the P4 e3 best design and GA reruns approved there.

### P9 Report assets → GATE 9
`report/chapter4.tex` reads `numbers.tex`, tables and figures from the named run folders (P4, P5, P8). Redraw Figure 3.2 (system architecture incl. GenAI layer and, if built, server) and Figure 3.3 (19-gene chromosome) from source files in `docs/figures/`. Compile check with `latexmk` if available.

---

## 3. Reporting rules (every experiment phase: P4, P5, P8)

For each experiment, generated automatically from raw CSVs:
- **Figures** (PNG 200 dpi + PDF): labelled axes with units, n in the caption, consistent colours, no 3D/pies.
- **LaTeX tables** (booktabs) + `numbers.tex` macros.
- **`REPORT.md` section** per experiment: what was tested; settings; results table (best/median/worst, spread, evaluations, reliability and overflow beside every cost); statistics with exact p and effect size; embedded figures; findings (3-5 bullets tied to numbers, including negative results); problems/deviations; regression comparison with the old run.
- **Screenshots**: after generating, open at least two figures per experiment and check them yourself (readable, nothing cut off); for UI/server phases, browser screenshots.
- Labels everywhere: "assumed site layout, illustrative prices, real JPS 2024 rainfall (one year)".

---

## 4. Settings to carry over (from OLD-RESEARCH `experiments/config.yaml` and `scaling.yaml`, 30 Nov / 3 Dec 2026)

`configs/case_study.yaml` must contain:
```yaml
data:
  label: jps2024
  site_csv: data/sites/case_study_8x3.csv          # ASSUMED 8 roofs x 3 tank sites
  rainfall: {path: data/clean/rain_daily_2024.csv, column: rain_mm}
  demand: {workers: 300, flushes_per_worker_day: 5, litres_per_flush: 9,
           garden_minutes_per_day: 40, garden_litres_per_minute: 20,
           serve_toilet: true, serve_garden: true}   # MSMA 2012 Table 6.1 / Ex. 6.B2 -> 14.3 m3/day
  prices: {vol_table_m3: [5,10,15,20,25,30,35,40,45,50,55,60],
           price_per_m3: 400.0, c_pipe: 50.0, c_conn: 1500.0}   # ILLUSTRATIVE
  runoff: 1.0
  first_flush_mm: 1.0                                # MSMA 2012 6.4.2 (0.5 first flush + 0.5 losses)
  budget_rm: 150000.0
target_m3yr: knee
ga_defaults: {generations: 250, n_elite: 2, eliminate_duplicates: true}
experiments: [e0, kn, e2, e3, ec, e1, e4]
kn:  {targets: {start: 250, stop: 5000, step: 250}, seeds: [300,301,302,303,304],
      ga: {selection: rank, crossover: one_point, mutation: random_reset,
           p_crossover: 0.6, p_mutation: 0.02, pop_size: 20}}
e2:
  start: {selection: rank, crossover: one_point, mutation: random_reset,
          p_crossover: 0.6, p_mutation: 0.02, pop_size: 20}
  order:
    - {param: selection,   values: [rank, roulette, tournament]}
    - {param: crossover,   values: [one_point, two_point, block_uniform]}
    - {param: mutation,    values: [random_reset, creep, block_swap]}
    - {param: p_crossover, values: [0.6, 0.7, 0.8, 0.9]}
    - {param: p_mutation,  values: [0.02, 0.04, 0.06, 0.08]}
    - {param: pop_size,    values: [20, 40, 60, 80]}
  pop_size_budget: 5000
  seeds: [0,1,2,3,4,5,6,7,8,9]
  winner_rule: median_sd_evals
e3: {seeds: [100,...,109], ga: from_e2}
ec: {seeds: [400,...,409], generations: 500, ga: from_e2}
e1: {sites: [[3,2]], target_fractions: {start: 0.1, stop: 0.95, num: 8}, seeds: [500,...,509], ga: from_e2}
e4: {targets: {start: 250, stop: 5000, step: 250}, seeds: [200,...,204], ga: from_e2}
e5: {demand_factors: [0.7,1.0,1.3], price_factors: [0.8,1.0,1.2]}   # optional
quick: {ga_defaults: {generations: 15}, ...}         # smoke settings as in the old file
```
`configs/scaling.yaml`: site_seed 2026 (seed = site_seed + 1000N + 10M + replicate); sites_per_n 1 (OPEN); demand_rule per_roof_area (OPEN); part_a roofs [2..6], tanks 2, target_fractions [0.25,0.5,0.75] (OPEN), seeds 300-309, max_designs 2,000,000; part_b roofs [4,8,12,16], tanks 3, seeds 400-409, b2_generations 500; case study file used unchanged for N = 8.

Read both old files to fill in the `...` exactly; don't guess.

---

## 5. Order and rough effort

| Phase | What | Gate |
|---|---|---|
| P0 | setup | 0 |
| P1 | rainfall data | 1 |
| P2 | engine + tests | 2 |
| P3 | pipeline skeleton | 3 |
| P4 | kn → tuning → final → convergence → validation → front | 4a, 4b |
| P5 | scaling test | 5 |
| P6 | browser app | 6 |
| P7 | web server (if confirmed) | 7 |
| P8 | O3 GenAI | O3 gates |
| P9 | report assets | 9 |

Commit at the end of every phase with message `P<n>: <summary>`. Phases run back to back in continuous mode (section 0a).
