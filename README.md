# rAInism

Rainwater harvesting system design for a multi-roof industrial site with a genetic algorithm (O1, O2)
and a Generative AI explanation layer (O3). FYP of Naim Muhaimin bin Rosham Kadiman (2025179917),
supervisor Dr. Ezzatul Akmal Kamaru Zaman.

All results: assumed site layout, illustrative prices, real JPS 2024 rainfall (one year).

See `CLAUDE.md` (decisions), `BLUEPRINT.md` (build order), `docs/PROGRESS.md` (gate reports),
`docs/DECISIONS.md` (details copied from the old research code).

## Environment

```
C:\Users\Naim\anaconda3\envs\rainism\python.exe -m pytest
C:\Users\Naim\anaconda3\envs\rainism\python.exe -m experiments run --quick
```

## Explanations (O3)

```
C:\Users\Naim\anaconda3\envs\rainism\python.exe -m rwh_proto.genai.run_genai --run runs/20261204-0303-jps2024
C:\Users\Naim\anaconda3\envs\rainism\python.exe rwh_ui/build.py
```
Models are set in `configs/genai.yaml` (M1 gemini-3.5-flash-lite, M2 openai/gpt-oss-120b, M3 openai/gpt-oss-20b); keys come from `.env`.

## Web system (P7)

```
C:\Users\Naim\anaconda3\envs\rainism\python.exe -m rwh_server        # http://127.0.0.1:5000
```
Design and security rules: `docs/USER_SYSTEM.md`. Database and secret key live in `instance/` (git-ignored).
