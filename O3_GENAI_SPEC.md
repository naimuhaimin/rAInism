# O3 spec: GenAI explanation layer for rAInism

Put this file in the project root (`rAInism`). Read `CLAUDE.md` first. In the rebuild this is phase P8 of `BLUEPRINT.md`; do not start it before P4 is approved.
This file says what to BUILD. `O3_EXPERIMENTS.md` says what to RUN and how to REPORT it.
If anything here disagrees with `CLAUDE.md` or the code, stop and ask me. Do not guess.

## 0. Scope (read this first)

- O1 = single-objective GA: lowest-cost design (roof-to-tank connections, tank sites, tank sizes) for a multi-roof site that meets the required annual supply.
- O2 = parameter tuning: find the best GA configuration.
- **O3 = this spec:** use Generative AI to explain the optimised design in plain language, with every number checked against the GA output.

Hard rules:
1. **The LLM never computes anything.** Python computes and rounds every number. The LLM only rewrites the fact sheet into prose.
2. **No Pareto front or neighbours.** The project is single-objective now. Ignore any old notes about NSGA-II, single-roof designs, 1,000/5,000/25,000 m² roofs or "two nearest Pareto neighbours". Those come from the old plan.
3. The number of roofs is an input. Do not hard-code 8; that is only the case study.
4. All RM figures are illustrative (prices are assumed). Rainfall is real: JPS Malaysia, station Sg. Klang di Taman Sri Muda, 2024. Site layout is assumed.
5. Never edit a generated explanation by hand. Never drop a failed generation silently; log it.

## 1. Pipeline

```
GA run folder (O1 best design, O2 config)
   -> [1] fact_sheet.py   builds fact_sheet.json (deterministic)
   -> [2] prompts.py      system rules + persona template + fact sheet
   -> [3] llm.py          one call per persona (the only non-deterministic step)
   -> [4] validator.py    checks every number and the design claim
          pass -> save
          fail -> retry once with the validator errors fed back
          fail again -> fallback.py (template text filled from the fact sheet), log it
   -> [5] save (see section 7)
   -> [6] evaluate.py     pass rate, readability, (optional) human ratings
```

## 2. Module layout

```
rwh_proto/genai/
  __init__.py
  fact_sheet.py    build_fact_sheet(run_dir) -> dict ; also writes fact_sheet.json
  prompts.py       SYSTEM_RULES, PERSONAS, build_prompt(fact_sheet, persona, strategy)
  llm.py           call_llm(prompt, model_cfg) -> {text, model_id, tokens_in, tokens_out, seconds, cost}
  validator.py     validate(text, fact_sheet) -> {passed, numbers_found, matched, invented, claim_ok, errors}
  fallback.py      fallback_text(fact_sheet, persona) -> str   (no LLM)
  run_genai.py     CLI: python -m rwh_proto.genai.run_genai --run runs/<run_id> [--persona all] [--model ...]
  evaluate.py      computes every metric from saved outputs -> metrics.csv
  report.py        figures (PNG), screenshots (PNG), LaTeX tables, results report (Markdown)
  experiments.py   CLI: python -m rwh_proto.genai.experiments --exp G1 (runs one experiment from O3_EXPERIMENTS.md)
configs/genai.yaml
.env               (git-ignored; copy from .env.example)
tests/test_genai_*.py
```

API keys come from environment variables (`.env`, git-ignored). Never put a key in code, config files committed to git, or the browser UI.

## 3. Step 1: fact sheet (`fact_sheet.json`)

Built only from files in the run folder. Every value has a raw value and a display string. The LLM sees only the display strings, so it never has to round or convert anything.

```json
{
  "meta": {"run_id": "...", "git_hash": "...", "seed": 0, "ga_config": "...", "created": "ISO date"},
  "site": {"n_roofs": 8, "n_tank_sites": 3, "total_roof_area_m2": {"raw": 0, "display": "..."}},
  "design": {
    "tanks": [{"site": "T1", "volume_m3": {"raw": 0, "display": "..."}, "roofs": ["R1", "R3"]}],
    "unused_tank_sites": ["T3"],
    "pipes": [{"roof": "R1", "tank": "T1", "length_m": {"raw": 0, "display": "..."}}]
  },
  "cost": {
    "tanks_rm": {...}, "pipes_rm": {...}, "other_rm": {...}, "total_rm": {...},
    "budget_rm": {...}, "within_budget": true, "label": "illustrative"
  },
  "performance": {
    "annual_supply_m3": {...}, "target_m3": {...}, "meets_target": true,
    "reliability_pct": {...}, "overflow_m3": {...}
  },
  "assumptions": {
    "rainfall": "JPS Malaysia, Sg. Klang di Taman Sri Muda, 2024 (real)",
    "prices": "assumed, illustrative",
    "layout": "assumed case study",
    "demand": "...", "runoff_coefficient": {...}, "water_balance": "yield-after-spillage"
  },
  "limitations": ["one year of rainfall only", "prices not supplier quotes", "..."],
  "allowed_numbers": ["every display string above, plus IDs like R1, T2 and the year 2024"]
}
```

Rules:
- Reliability is stored as a percentage display string ("93%"), not 0.93, so the LLM never converts.
- If a quantity is needed in two units (m³ and litres), the fact sheet carries both. The LLM must not convert.
- `allowed_numbers` is generated automatically from the display strings. Do not edit it by hand.
- Before writing any field, check that the GA output actually contains it (reliability, overflow, cost breakdown). If something is missing, report it and stop. Do not invent a field.

## 4. Step 2: prompts

`SYSTEM_RULES` (same for every persona):
- Use only facts in the fact sheet. Copy numbers exactly as written in `display`.
- Do not calculate, estimate, round, convert units or add any number that is not in the fact sheet (no "about 3 years", no "roughly half").
- Say that RM figures are illustrative.
- Name the recommended design exactly as given (which tank sites, which roofs).
- Stay within the word budget.

Three personas, **same word budget for all** (default 200 words) so length does not bias the comparison:

| Persona | Decision they make | Must include | Must avoid |
|---|---|---|---|
| Engineer | Is the design feasible and correctly sized? | tank sites and volumes, roof-to-tank connections, supply vs target, reliability (with its definition), overflow, key assumptions | financial claims not in the fact sheet |
| Facility / plant manager (business) | Is it worth the money? | total cost and breakdown, budget check, supply vs target, one limitation | hydrology jargon |
| Non-technical decision maker | Approve or not? | plain outcome, one comparison (supply vs target), one risk | formulas, acronyms, jargon |

Two strategies: `zero_shot` and `one_example` (one worked example written from a *different, made-up* fact sheet, so the model cannot copy its numbers).

## 5. Step 3: LLM call (hosted models only, no local models)

- Model, temperature and max tokens come from `configs/genai.yaml`. Keys come from `.env` (`GEMINI_API_KEY`, `GROQ_API_KEY`).
- Two adapters behind one function `call_llm(prompt, model_cfg)`:
  - `gemini`: Google `google-genai` SDK.
  - `groq`: OpenAI-compatible chat completions (`groq` SDK, or `openai` SDK with base URL `https://api.groq.com/openai/v1`).
- Model line-up:
  - M1 (main): current stable Gemini Flash model on the free tier.
  - M2: Llama 3.3 70B on Groq (large open-weight).
  - M3: Llama 3.1 8B on Groq (small open-weight).
- Before the first run, list the models each API actually offers and write the exact IDs into `genai.yaml`. Do not trust model names from this file or from memory.
- If a Gemini model uses "thinking" tokens, set the thinking budget to the lowest allowed value and record the setting.
- Fixed temperature 0.2. If a model ignores or rejects it, record what was used.
- Free-tier hygiene: wait at least 4 seconds between calls; on HTTP 429, back off (10 s, 30 s, 60 s) then retry. A retry for rate limits is NOT the validator retry and is logged separately.
- Log for every call: exact model ID, date and time, temperature, prompt hash, tokens in/out, seconds, cost (0 on free tier, but log the token counts anyway).

## 6. Step 4: number validator (rules fixed before any run)

1. Extract every number from the text: integers, decimals, numbers with commas (12,500), percentages, "RM 12,500", IDs (R3, T1), and number words (one to twenty, "a dozen", "half"). Number words count as numbers.
2. A number passes only if it matches an entry in `allowed_numbers` after normalising formatting (commas, "RM" prefix, spacing). No other unit conversions are allowed.
3. Any other number is **invented**. One invented number fails the whole text.
4. Claim check: the text must name the same tank sites and the same roof-to-tank connections as the fact sheet. It must not mention a tank site the design leaves unused as if it were used.
5. On failure, retry once and feed the validator errors back into the prompt. If it fails again, use `fallback_text()` and log `"fallback": true`.

Target: zero invented numbers in any text shown to a user or rater.

Tests (`tests/test_genai_validator.py`) must include:
- a correct text passes;
- an invented number fails ("about 3 years");
- a rounded number that is not in the fact sheet fails (fact sheet says "12,480", text says "12,500");
- a number word that is not allowed fails ("eight tanks" when there are 2);
- a wrong design claim fails (wrong tank site);
- the fallback text always passes its own validator.

## 7. Step 5: storage

Two places, so ordinary use and experiments don't mix:

- **Ordinary use** (explaining one GA run): `runs/<ga_run_id>/genai/` with `fact_sheet.json`, one `.md` (raw text) and one `.json` (validator result + call log) per persona, and `summary.csv`.
- **Experiments** (G0 to G5): `runs/o3/<exp>_<YYYYMMDD-HHMM>/`, layout defined in `O3_EXPERIMENTS.md` section 1.

A rerun always makes a new timestamped folder. Nothing is overwritten. Raw text is never edited.

## 8. Step 6: evaluation

The full experiment plan (G0 to G5), metrics, statistics, figures, screenshots and the results report are defined in `O3_EXPERIMENTS.md`. Follow that file for anything run or reported.

Tables go to `results/o3/` as LaTeX, generated from `runs/`. Never type a result by hand.

## 9. UI (later, after the Python side passes its tests)

The browser UI only reads saved outputs (`genai/*.md` plus validator results) and shows a persona switcher and a "numbers verified" badge. It does not call the LLM directly, because that would expose the API key.

## 10. Order of work for Claude Code

1. Read only: list which fields the current GA run folder actually contains (cost breakdown, reliability, overflow, pipe lengths). Report the gaps. Change nothing.
2. Build `fact_sheet.py` and its tests.
3. Build `validator.py` and `fallback.py` with tests, BEFORE any LLM call.
4. Build `prompts.py` and `llm.py` (both adapters); check both API keys with one tiny test call each.
5. Build `evaluate.py` and `report.py` (figures, screenshots, LaTeX, results report) and test them on fake saved outputs.
6. Then switch to `O3_EXPERIMENTS.md` and run G0.

## 11. Decisions

Settled:
- Hosted models only: M1 Gemini Flash (main), M2 Llama 3.3 70B on Groq, M3 Llama 3.1 8B on Groq. Free tiers.
- Word budget: 200 words per persona.

Still open (ask me, do not assume):
- D-O3-3: Are human raters available? How many per persona? (G5 is skipped until I answer.)
- D-O3-4: Should the GenAI step run automatically after every GA run, or only on demand?
