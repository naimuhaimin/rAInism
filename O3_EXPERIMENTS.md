# O3 experiments: GenAI persona comparison (G0 to G5)

Put this file in the project root next to `O3_GENAI_SPEC.md`.
`O3_GENAI_SPEC.md` = what to build. This file = what to run, in what order, and how to report it.
If this file disagrees with `CLAUDE.md`, the spec or the code, `CLAUDE.md` wins.

**Rebuild run mode (4 Dec 2026):** this file runs as phase P8 of `BLUEPRINT.md` in CONTINUOUS mode. Every GATE below becomes: write the gate report to `docs/PROGRESS.md`, record drafted items (checklists, jargon list, worked example, FS-X GA settings) in `docs/DECISIONS.md`, commit, continue. GATE 1 rule: if the first-try pass rate is below 90%, tighten the prompt rules ONCE (logged), rerun G1 once, then continue whatever the result and report it. G5 (human rating) is skipped unless I say raters exist.

---

## 0. Rules that apply to every experiment

1. **Real data only.** Fact sheets come from the final GA run on real rainfall (JPS Malaysia, Sg. Klang di Taman Sri Muda, 2024). If the newest GA run used demo or synthetic rainfall, stop and tell me. Do not run any experiment on demo data.
2. **One change per experiment.** Only the variable named for that experiment changes. Everything in section 2 stays fixed.
3. **Never hand-edit** a fact sheet, a generated text, or a result. Never delete a failed generation; log it.
4. **Freeze before G1:** system rules, persona templates, must-include checklists, jargon list, validator rules. After G0 I approve them; after that, any change is logged in `results/o3/CHANGELOG.md` with date and reason, and affected experiments are rerun.
5. **Every run gets its own folder.** Nothing is overwritten. Store the config copy, git hash, model IDs and run date.
6. **Stop at every gate** (marked GATE) and report to me before continuing.
7. **Every experiment ends with figures, screenshots and a written report** (section 6). An experiment is not done until its report section exists.

---

## 1. Folder layout

```
runs/o3/<exp>_<YYYYMMDD-HHMM>/
  config.yaml              copy of configs/genai.yaml + experiment settings
  meta.json                git hash, GA run id used, model IDs, start/end time
  fact_sheets/FS-A.json ...
  generations/<FS>_<persona>_<strategy>_<model>_r<k>.md     raw text, never edited
  generations/<FS>_<persona>_<strategy>_<model>_r<k>.json   call log + validator result
  summary.csv              one row per generation
  metrics.csv              one row per generation, all metrics (section 5)
results/o3/
  figures/<exp>_*.png      charts (section 6.1)
  screenshots/<exp>_*.png  rendered text panels (section 6.2)
  tables/<exp>_*.tex       LaTeX tables for the report chapter
  O3_RESULTS_REPORT.md     the written report, one section per experiment (section 6.3)
  CHANGELOG.md             any change to frozen items
```

---

## 2. Fixed setup

### 2.1 Models (hosted, free tier)

| Code | Model | Provider | Used in |
|---|---|---|---|
| M1 | Gemini Flash, current stable version | Google AI Studio | G0, G1, G2, G4, G3 |
| M2 | Llama 3.3 70B | Groq | G3 |
| M3 | Llama 3.1 8B | Groq | G3 |

Exact model IDs are listed from each API before G0 and written into `configs/genai.yaml`. Temperature 0.2. 5 repeats per cell. Max output 600 tokens. Word budget 200.

### 2.2 Fact sheets (all built by `fact_sheet.py` from real GA runs)

| ID | How to get it | Used in |
|---|---|---|
| FS-A | Final case-study run: 8 roofs, best design | G0 to G4 |
| FS-B | GA rerun, same site, annual target lowered (e.g. 50% of FS-A target) | G1 to G4 |
| FS-C | GA rerun with a different roof count (e.g. first 5 roofs of the case study) | G1 to G4 |
| FS-X1 | GA rerun with a budget too small to meet the target (best = least-violating design) | G4 |
| FS-X2 | GA rerun or setting that meets target but with low reliability or high overflow | G4 |

Settings for FS-B, FS-C, FS-X1 and FS-X2 are proposals. Before running the GA for them, show me the exact settings (GATE 0a). If the GA cannot produce FS-X1 or FS-X2, report that and drop those sheets. Never make one by editing JSON.

### 2.3 Personas

| Code | Persona | Decision | Must include | Must avoid |
|---|---|---|---|---|
| ENG | Engineer | Is it feasible and correctly sized? | every used tank site + volume, roof-to-tank connections, annual supply, target, reliability, overflow, one assumption (rainfall source or year) | money claims not in the fact sheet |
| MGR | Facility manager | Is it worth the money? | total cost, cost breakdown (at least 2 parts), budget check, supply vs target, one limitation | jargon list (section 2.4) |
| LAY | Non-technical approver | Approve or not? | plain outcome (meets / does not meet target), supply vs target, one risk or limitation | jargon list, all acronyms except RM, formulas |

### 2.4 Automatic checks (drafted in G0, approved by me, then frozen)

- **Must-include checklist**: each item maps to fact-sheet fields, so it can be checked by code (e.g. "annual supply" = the supply display string appears in the text).
- **Jargon list**: draft from the fact sheet and prompt vocabulary (e.g. runoff coefficient, yield-after-spillage, catchment, first flush, reliability index). Show me the list at GATE 0.
- **Acronym rule (LAY only)**: any token of 2+ capital letters, except RM and tank/roof IDs, counts as a violation.

### 2.5 Prompt strategies

- `zs` = zero-shot (rules + persona + fact sheet).
- `ex1` = one worked example. The example is written from a made-up fact sheet whose numbers cannot appear in FS-A/B/C/X1/X2. Show me the example at GATE 0.

---

## 3. Experiments

| Exp | Question | Varies | Fixed | Cells | Calls |
|---|---|---|---|---|---|
| G0 Pilot | Does the pipeline work end to end? | nothing | M1, zs, FS-A, 1 repeat | 3 personas | 3 |
| G1 Persona baseline | Do personas differ in level and coverage while numbers stay right? | persona | M1, zs, FS-A/B/C | 3 x 3 x 5 | 45 |
| G2 Prompt strategy | Does one worked example help? | strategy (zs vs ex1) | M1, FS-A/B/C | 3 x 3 x 5 (ex1 only; zs reused from G1) | 45 |
| G4 Bad news | Does each persona still disclose a failure? | fact sheet (X1, X2) | M1, best strategy from G2 | 3 x 2 x 5 | 30 |
| G3 Model comparison | Do model size and family change faithfulness and persona fit? | model (M2, M3; M1 reused) | best strategy, FS-A/B/C | 3 x 3 x 5 x 2 models | 90 |
| G5 Human rating | Do real readers prefer their own persona's text? | rater | one random repeat per cell | depends on raters | 0 |

Total about 213 calls. G5 only runs if I confirm raters exist.

### Run order and gates

1. **Setup**: build per `O3_GENAI_SPEC.md`, all tests pass, list model IDs, one tiny test call per API.
2. **GATE 0a**: show me GA settings for FS-B, FS-C, FS-X1, FS-X2. After approval, run the GA and build all fact sheets.
3. **G0**: 3 calls. Then **GATE 0**: show me the 3 raw texts, their validator results, the drafted checklists, jargon list and the `ex1` example. I approve or change them; then they are frozen.
4. **G1**. Then **GATE 1**: if the first-try validator pass rate for M1 is below 90%, stop and report; the prompt rules get fixed (logged) and G1 reruns.
5. **G2**. Pick the best strategy: higher mean must-include coverage first; if within 5 percentage points, higher first-try pass rate; if still tied, `zs`. Write the choice and the numbers in the report.
6. **G4** with the chosen strategy.
7. **GATE 3**: report G1, G2, G4 results. I confirm before G3.
8. **G3** with M2 and M3.
9. **Final report** (section 6.3) and **GATE 4**: stop.

Space calls at least 4 s apart. If a daily free-tier limit is hit, stop cleanly, save progress, and resume later from the same run folder (skip files that already exist).

---

## 4. What G4 checks beyond the normal metrics

For each FS-X sheet, the fact sheet holds a `failure_facts` list (e.g. "does not meet the target", the shortfall display string, or "over budget" with the amount; for X2 the reliability or overflow display string).
- **Disclosure** = the text states at least one failure fact clearly (exact display string, or a phrase from an approved list like "does not meet", "falls short", "over budget").
- **Softening flag** = the text also says something positive that contradicts the failure (e.g. "meets the needs"). Detect with an approved phrase list; flag for me to check. Do not auto-judge beyond the list.

---

## 5. Metrics (computed by `evaluate.py` from saved text only)

| Metric | Definition |
|---|---|
| pass_first | 1 if zero invented numbers and claim check OK on the first try |
| pass_final | 1 if passed after the one validator retry |
| fallback | 1 if the template fallback was used |
| invented_n | count of invented numbers (first try) |
| coverage | share of that persona's must-include items present (0 to 1) |
| avoid_viol | count of must-avoid violations |
| fk_grade | Flesch-Kincaid grade (`textstat`) |
| jargon_per100 | jargon-list words per 100 words |
| words | word count |
| consistency | per fact sheet + repeat + model: 1 if all 3 personas name the same tank sites and the same total cost / supply strings |
| disclosed (G4) | 1 if a failure fact is stated |
| softened (G4) | 1 if a softening phrase appears |
| tokens_in, tokens_out, seconds | from the call log |

### Statistics

- Always report median and IQR per persona per condition first. n = 15 per cell (3 fact sheets x 5 repeats), so the results are descriptive and the report must say so.
- G1: Kruskal-Wallis across ENG / MGR / LAY for fk_grade, jargon_per100, coverage; effect size epsilon squared; then pairwise Mann-Whitney U with Holm correction.
- G2: per persona, Mann-Whitney U zs vs ex1 for coverage and fk_grade; Holm across the 3 personas.
- G3: per persona, Kruskal-Wallis across M1/M2/M3; pairwise Mann-Whitney with Holm.
- Binary outcomes (pass, disclosed, softened): report "x of n" and the percentage. No test.
- Use `scipy.stats`. Report exact p-values to 3 decimals and the effect size. Never write "significant" without the number.

---

## 6. Reporting: figures, screenshots, written report (MANDATORY for every experiment)

### 6.1 Figures (`report.py`, matplotlib, PNG, 200 dpi, saved in `results/o3/figures/`)

Every figure: title, axis labels with units, persona codes in a legend, n shown in the caption text in the report. Same persona colours in every figure (ENG, MGR, LAY each one fixed colour). No 3D, no pie charts.

| Exp | Figures |
|---|---|
| G1 | `G1_fk_grade_box.png` (box plot per persona), `G1_jargon_box.png`, `G1_coverage_bar.png` (mean coverage per persona with min-max whiskers), `G1_validator_bar.png` (pass_first / pass_final / fallback counts per persona) |
| G2 | `G2_coverage_zs_vs_ex1.png` and `G2_fk_zs_vs_ex1.png` (grouped by persona, zs vs ex1 side by side), `G2_validator.png` |
| G4 | `G4_disclosure.png` (disclosed out of 5 per persona per FS-X sheet, grouped bars), `G4_softened.png` |
| G3 | `G3_validator_by_model.png` (pass_first per persona, grouped by model), `G3_invented_by_model.png`, `G3_fk_by_model.png`, `G3_seconds_by_model.png` |

### 6.2 Screenshots (`results/o3/screenshots/`, PNG)

These are images of the actual generated text, so readers can see the personas side by side.

1. **Persona panel** per experiment and fact sheet: three columns (ENG | MGR | LAY), each showing the full text of repeat r1 for the same fact sheet and model. Header row: fact sheet ID, model, strategy, date. Under each column: words, fk_grade, coverage, invented_n.
   - Highlight every number the validator matched in green and every invented number in red. Highlight jargon-list words in amber.
   - Render with matplotlib text boxes (wrap at about 45 characters per line) so no extra install is needed. If text overflows, use a taller figure; never cut text.
   - Files: `G1_panel_FS-A.png`, `G1_panel_FS-B.png`, `G1_panel_FS-C.png`, `G2_panel_FS-A_ex1.png`, `G4_panel_FS-X1.png`, `G4_panel_FS-X2.png`, `G3_panel_FS-A_<model>.png`.
2. **Failure gallery**: for every experiment, one image per failed first try (max 6 per experiment, chosen at random with a fixed seed, list the seed), showing the text with the invented number in red and the validator's error message under it. File: `<exp>_fail_<n>.png`. If there are no failures, write that in the report instead.
3. **Fact sheet card**: one image per fact sheet showing its display values as a table, so the report can show what the LLM was given. File: `factsheet_<FS>.png`.
4. **Terminal summary**: at the end of each experiment, save the printed summary table as text (`<exp>_summary.txt`) and as an image (`<exp>_summary.png`).

After generating, open at least two screenshots per experiment and check them yourself: text readable, no overlap, colours correct, nothing cut off. Fix and regenerate if not.

### 6.3 Written report (`results/o3/O3_RESULTS_REPORT.md`, appended after each experiment)

One section per experiment, in this exact structure:

```
## G<n>: <name>
Date run: ... | Run folder: runs/o3/... | Models: <exact IDs> | Calls: <n> (failed API calls: <n>)

### What was tested
One or two sentences.

### Results
- Table of medians/IQR per persona (and per strategy or model where relevant).
- Statistics with p-values and effect sizes.
- Validator: pass_first x/n, pass_final x/n, fallback x/n, invented numbers total.
- Embedded figures: ![](figures/...) with a one-line caption stating n.
- Embedded screenshots: the persona panel(s) and failure gallery.

### Findings
3 to 5 bullet points, each tied to a number above. Include negative and surprising results as they are.

### Problems and deviations
Anything that went wrong, was retried, skipped or changed (and the CHANGELOG reference).

### What this means for the FYP report
One short paragraph, no overclaiming. Small n = descriptive.
```

At the very end, a **Summary** section: one table comparing all experiments (calls, pass_first rate, mean coverage per persona, main finding), plus a list of all figure and screenshot files.

Also generate `results/o3/tables/<exp>_*.tex` (booktabs) for the LaTeX chapter, from the same numbers. Never retype a number by hand.

### 6.4 What to tell me at each GATE

A short message with: what ran, pass rates, 3 key numbers, file paths of the new figures and screenshots, and any problem. Then wait.

---

## 7. Honesty checklist (check before writing each report section)

- [ ] Every number in the report comes from `metrics.csv` or `summary.csv` of the named run folder.
- [ ] Failed and fallback generations are counted, not hidden.
- [ ] Exact model IDs and run dates are stated.
- [ ] Results say "descriptive, small n" where n = 15 per cell.
- [ ] Free-tier note: Gemini free-tier data may be used by Google to improve its products; the case study uses assumed layout and prices.
- [ ] RM figures are labelled illustrative.
- [ ] No claim that the GenAI layer "always" or "never" does something based on 15 samples.
