"""Ordinary use of the O3 layer (O3_GENAI_SPEC sections 1 and 7): explain one GA run's best design.

    python -m rwh_proto.genai.run_genai --run runs/<run_id> [--persona all|ENG|MGR|LAY] [--model all|M1|M2|M3]

Writes a NEW folder runs/<run_id>/genai/<YYYYMMDD-HHMM>/ (nothing is overwritten):
  fact_sheet.json, <persona>_<model>.md (the text shown to a user: LLM text that passed the validator, or the
  template fallback), <persona>_<model>.json (call logs, validator results, fallback flag), summary.csv, meta.json.
Models come from configs/genai.yaml (M1 Gemini = default/main, M2 and M3 = Groq); keys only from .env. Strategy: the
one chosen in G2 (results/o3/strategy_choice.json), zero-shot if none. The browser designer reads these folders
(rwh_ui/build.py); it never calls an LLM itself, so no key reaches the browser."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from pathlib import Path

import yaml

from experiments import ROOT
from experiments.runfolder import git_state

from .experiments import generate
from .fact_sheet import build_fact_sheet

PERSONAS = ["ENG", "MGR", "LAY"]
FIELDS = ["persona", "model", "model_id", "source", "passed", "fallback", "api_failed", "attempts", "words"]


def raw_name(run_dir: Path) -> str:
    for name in ("e3", "runs"):
        if (run_dir / "raw" / f"{name}.csv").exists():
            return name
    raise FileNotFoundError(f"{run_dir} has no raw/e3.csv or raw/runs.csv (not a GA run folder)")


def strategy() -> str:
    f = ROOT / "results" / "o3" / "strategy_choice.json"
    return json.loads(f.read_text())["strategy"] if f.exists() else "zs"


def explain(run_dir, personas=None, models=None, out_root: Path | None = None) -> Path:
    run_dir = Path(run_dir)
    run_dir = run_dir if run_dir.is_absolute() else ROOT / run_dir
    gcfg = yaml.safe_load((ROOT / "configs" / "genai.yaml").read_text(encoding="utf-8"))
    personas = personas or PERSONAS
    models = models or list(gcfg["models"])
    base = Path(out_root) if out_root else run_dir / "genai"
    out = base / f"{dt.datetime.now():%Y%m%d-%H%M}"
    n = 2
    while out.exists():
        out = base / f"{dt.datetime.now():%Y%m%d-%H%M}-{n}"
        n += 1
    out.mkdir(parents=True)
    fs = build_fact_sheet(run_dir, raw_name(run_dir), "FS", out=out / "fact_sheet.json")
    strat = strategy()
    commit, dirty = git_state()
    meta = {"ga_run": run_dir.name, "created": dt.datetime.now().isoformat(timespec="seconds"), "strategy": strat,
            "git_commit": commit, "git_dirty": dirty,
            "models": {m: {"id": gcfg["models"][m]["id"], "provider": gcfg["models"][m]["provider"]} for m in models},
            "label": "assumed site layout, illustrative prices, real JPS 2024 rainfall (one year)"}
    (out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    gen = dict(temperature=gcfg["temperature"], max_output_tokens=gcfg["max_output_tokens"],
               seconds_between_calls=gcfg["seconds_between_calls"],
               rate_limit_backoff_seconds=gcfg["rate_limit_backoff_seconds"])
    rows = []
    for m in models:
        for p in personas:
            try:
                rec = generate(fs, p, strat, gcfg["models"][m], gen, gcfg["word_budget"])
            except Exception as e:  # noqa: BLE001  daily limit etc.: logged, template shown, never dropped
                from .fallback import fallback_text
                rec = {"attempts": [], "fallback": True, "api_failed": True, "api_errors": [f"{type(e).__name__}: {str(e)[:300]}"],
                       "final_text": fallback_text(fs, p), "final_source": "template fallback"}
            rec.update(persona=p, model=m, model_id=gcfg["models"][m]["id"], strategy=strat)
            stem = f"{p}_{m}"
            (out / f"{stem}.md").write_text(rec["final_text"], encoding="utf-8")
            (out / f"{stem}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            rows.append({"persona": p, "model": m, "model_id": rec["model_id"], "source": rec["final_source"],
                         "passed": int(not rec["fallback"]), "fallback": int(rec["fallback"]),
                         "api_failed": int(rec["api_failed"]), "attempts": len(rec["attempts"]),
                         "words": len(rec["final_text"].split())})
            print(f"  {stem}: {rec['final_source']}", flush=True)
    with open(out / "summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return out


def latest(run_dir: Path) -> Path | None:
    d = Path(run_dir) / "genai"
    outs = sorted(p for p in d.glob("*") if (p / "summary.csv").exists()) if d.exists() else []
    return outs[-1] if outs else None


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m rwh_proto.genai.run_genai")
    p.add_argument("--run", required=True)
    p.add_argument("--persona", default="all", choices=["all"] + PERSONAS)
    p.add_argument("--model", default="all", choices=["all", "M1", "M2", "M3"])
    a = p.parse_args(argv)
    out = explain(a.run, None if a.persona == "all" else [a.persona], None if a.model == "all" else [a.model])
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
