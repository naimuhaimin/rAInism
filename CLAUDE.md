# rAInism: rainwater harvesting system design with a genetic algorithm and Generative AI (FYP)

Student: Naim Muhaimin bin Rosham Kadiman (2025179917). Supervisor: Dr. Ezzatul Akmal Kamaru Zaman.
This project was rebuilt from zero on 4 Dec 2026 in ONE folder. `BLUEPRINT.md` gives the build order and gates; this file gives the decisions. If they conflict, stop and ask the student.

## Session start rule
Print the current working directory first. It must be this project's root (the folder containing this file). If not, stop. Old copies of the project exist elsewhere and are READ-ONLY references (listed in `BLUEPRINT.md` section 0).

## Objectives
- **O1** Single-objective GA that finds the lowest-cost rainwater harvesting design (roof connections, tank sites, tank sizes) for a multi-roof industrial site that meets a required annual supply.
- **O2** Best GA configuration (selection, crossover, mutation, crossover and mutation probabilities, population size) by parameter-tuning experiments.
- **O3** Generative AI that explains the optimised design for different readers, with every number checked against the GA output (`O3_GENAI_SPEC.md`, `O3_EXPERIMENTS.md`).

## Model decisions (final; do not change without the student)
- **Site:** N roofs x M candidate tank sites, roof areas + full N x M roof-to-tank pipe distance table. N and M are inputs (case study 8 x 3, ASSUMED layout).
- **Chromosome:** 2N + M integers `[c1,t1,...,cN,tN | V1..VM]`; ci in {0,1} roof connected; ti in {1..M} its tank (dormant if ci = 0); Vj index into the volume table. A tank with no connected roof is not built. 19 genes for 8 x 3. No tank-type gene (decision D1), no end-use genes.
- **Cost:** sum over built tanks of volume x RM400/m3 + sum over connected roofs of (c_pipe x distance + c_conn); c_pipe RM50/m, c_conn RM1,500. All prices ILLUSTRATIVE.
- **Constraints:** annual supply >= target T; cost <= budget RM150,000. Feasibility-first comparison (Deb, 2000).
- **Target (D2):** the knee of the cost-supply front from experiment `kn` with untuned start settings. Value lives in the run folder only.
- **Water balance:** daily yield-after-spillage (Fewkes & Butler, 2000), conservative vs MSMA's YBS: `Y = min(D, S_prev); S = min(S_prev + Q, V) - Y`. Inflow Q = connected area x max(0, rain - 1 mm) (MSMA 2012 6.4.2: 0.5 mm first flush + 0.5 mm losses), runoff coefficient 1.0. Demand split across built tanks in proportion to connected roof area (stated assumption).
- **Reliability:** volumetric reliability for the whole site = total rainwater supplied / total demand over the year (as in the old engine's `evaluate`). **Overflow** is reported as m3/yr and as overflow share = total overflow / total inflow.
- **Demand:** MSMA 2nd ed. (DID, 2012) Table 6.1 / Example 6.B2 industrial archetype: 300 workers (assumed) x 5 flushes/day x 9 L + garden 40 min x 20 L/min = 14.3 m3/day.
- **Rainfall:** real JPS Malaysia hourly data, station Sg. Klang di Taman Sri Muda (3015084), year 2024, column `Rainfall (mm) Clean`. -9999, blanks and negatives are missing; never interpolated; a day is valid with >= 22 of 24 valid hours; a flagged day keeps the sum of its valid hours. One year only (limitation). Synthetic rainfall is a test fixture only.
- **GA:** operators selectable by name; elitism 2; duplicate phenotypes removed every generation; fixed generations (D4), 250 at population 20; equal evaluation budget 5,000 when population size varies (D3); separate convergence check (500 generations) never changes tuned settings; validation vs exhaustive search uses tuned settings only (D5).
- **Statistics:** median over 10 seeds; Kruskal-Wallis (H, df, p, tie-corrected); Dunn + Holm for significant factors; effect sizes; state low power and that one-factor tuning ignores interactions.
- **GenAI (D6):** hosted models only: Gemini Flash (Google AI Studio, main), Llama 3.3 70B and Llama 3.1 8B (Groq). **Updated by the student 4 Dec 2026:** M1 = gemini-3.5-flash-lite (gemini-3.8-flash free tier 20 requests/day; gemini-2.5-flash not available to new users), M2 = openai/gpt-oss-120b, M3 = openai/gpt-oss-20b on Groq (Llama models no longer offered). Keys in `.env` (git-ignored). The LLM never computes; it rewrites a fact sheet and a validator checks every number.

## Honesty rules
- Label every result: assumed site layout, illustrative prices, real 2024 JPS rainfall (one year).
- Never type a result into a report, test or table by hand: numbers come from run folders (`tex/numbers.tex`).
- Report spread (best, median, worst), evaluations per run, and reliability and overflow beside every cost.
- On small validation sites, exhaustive search may need fewer evaluations than the GA: success shows the GA *can* find the optimum, not that it is faster.
- "Best known" is not "proven optimal". Do not claim the GA reliably finds the best design.
- The cost-supply curve is an epsilon-constraint sweep of a single-objective GA, not a multi-objective GA.
- Negative or surprising results are reported as they are.

## Security
- Never open, print, copy or commit `.env`, `instance/secret_key`, or password hashes.
- API keys only via environment variables loaded from `.env`.

## Resolved questions (4 Dec 2026, from the old code; do not ask again)
1. **Parent FYP repo:** leave it untouched. `rAInism` gets its own repo; it's fine that the parent sees it as untracked.
2. **`.claude/`:** add `.claude/worktrees/` and `.claude/settings.local.json` to `.gitignore`; other `.claude/` files may be committed.
3. **Regression fixture:** the old demo fixture already deducts the first flush. It is `demo_site()` / `demo_catalogue()` in OLD-RESEARCH `rwh_proto/inputs.py`: runoff 0.85, first_flush_mm 1.0, demand 16 m3/day (6 toilet + 10 garden). Read those two functions and `rwh_proto/test_proto.py` for the exact fixture; `first_flush_mm` and `runoff` are Site parameters, not constants.
4. **Reliability:** volumetric, whole site (see Model decisions). Not per tank, not share of days.
5. **Knee (kn):** per target take the BEST (lowest) cost over the 5 kn seeds among feasible runs; the knee is one of the grid points (step 250), no interpolation; normalise target to [0,1] using first and last grid points and cost to [0,1] using min and max; knee = largest distance below the chord; if no point lies below the chord, stop (error). Same as OLD-RESEARCH `experiments/kn_target.py`.
6. **Python:** Anaconda at `C:\Users\Naim\anaconda3`. Create `conda create -n rainism python=3.12 -y` and use that env's python by full path. Approved installs: numpy, pandas, openpyxl, matplotlib, scipy, pyyaml, pytest, flask, google-genai, groq, openai, textstat, python-dotenv, playwright (+ its chromium). Anything else: ask.
7. **Scaling open decisions:** use what the 3 Dec run used: 1 site per N, demand per roof area, target fractions 0.25/0.50/0.75.
8. **Web server (P7):** build it.
9. **Any other detail not written here:** copy OLD-RESEARCH behaviour exactly (read its code), and log it in `docs/DECISIONS.md` with the file you copied the behaviour from. Do not ask.

## Rules for changes
- Change the Python engine first, then mirror it in `rwh_ui/engine.js`, rebuild, run `parity_check.py`.
- Keep all test suites green; add a test for every new operator or model change.
- Commit before any full run so the run folder records a clean commit hash.
- Run mode is CONTINUOUS (see `BLUEPRINT.md` section 0a): log each gate and keep going; stop only for the listed hard stops.
