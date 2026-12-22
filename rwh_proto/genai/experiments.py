"""Run one O3 experiment (O3_EXPERIMENTS.md section 3).

    python -m rwh_proto.genai.experiments --exp G0|G1|G2|G4|G3 [--resume runs/o3/<folder>] [--strategy zs|ex1]

Folder runs/o3/<exp>_<YYYYMMDD-HHMM>/: config.yaml, meta.json, fact_sheets/, generations/, summary.csv, metrics.csv.
Per cell (fact sheet, persona, strategy, model, repeat):
  <stem>.md        first-try raw LLM text (never edited)
  <stem>.retry.md  raw text of the one validator retry (if any)
  <stem>.final.md  the text that would be shown (LLM text that passed, or the template fallback)
  <stem>.json      call logs, validator results, fallback flag, API errors
Resuming skips cells whose .json exists. If the API keeps failing (daily limit), the run stops cleanly."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
import traceback
from pathlib import Path

import yaml

from experiments import ROOT
from experiments.runfolder import git_state, package_versions

from .fact_sheet import build_fact_sheet
from .fallback import fallback_text
from .llm import call_llm
from .prompts import build_prompt
from .validator import validate

PERSONAS = ["ENG", "MGR", "LAY"]
EXP = {"G0": dict(sheets=["FS-A"], strategies=["zs"], models=["M1"], repeats=1),
       "G1": dict(sheets=["FS-A", "FS-B", "FS-C"], strategies=["zs"], models=["M1"], repeats=5),
       "G2": dict(sheets=["FS-A", "FS-B", "FS-C"], strategies=["ex1"], models=["M1"], repeats=5),
       "G4": dict(sheets=["FS-X1", "FS-X2"], strategies=["best"], models=["M1"], repeats=5),
       "G3": dict(sheets=["FS-A", "FS-B", "FS-C"], strategies=["best"], models=["M2", "M3"], repeats=5)}
SUMMARY_FIELDS = ["stem", "fs", "persona", "strategy", "model", "model_id", "repeat", "pass_first", "pass_final",
                  "fallback", "api_failed", "invented_first", "tokens_in", "tokens_out", "seconds", "rate_limit_retries"]


def sheet_sources() -> dict:
    src = {"FS-A": (ROOT / "runs" / (ROOT / "results" / "case_study" / "SOURCE_RUN.txt").read_text().strip(), "e3")}
    for line in (ROOT / "runs" / "o3" / "fs_runs.txt").read_text().splitlines()[1:]:
        if line.strip():
            k, v = line.split()
            src[k] = (ROOT / "runs" / "o3" / v, "runs")
    return src


def best_strategy() -> str:
    f = ROOT / "results" / "o3" / "strategy_choice.json"
    if not f.exists():
        raise RuntimeError("no G2 strategy choice yet (results/o3/strategy_choice.json); run G2 and its report first")
    return json.loads(f.read_text())["strategy"]


def generate(fs, persona, strategy, mcfg, gen, word_budget) -> dict:
    rec = {"attempts": [], "fallback": False, "api_failed": False, "api_errors": []}
    feedback = None
    for attempt in (1, 2):
        system, user = build_prompt(fs, persona, strategy, word_budget, feedback)
        try:
            out = call_llm(system, user, mcfg, gen)
        except Exception as e:  # noqa: BLE001  (logged, never dropped)
            rec["api_failed"] = True
            rec["api_errors"].append(f"{type(e).__name__}: {str(e)[:300]}")
            if _daily_limit(e):
                raise
            break
        v = validate(out["text"], fs)
        rec["attempts"].append({"attempt": attempt, "call": {k: out[k] for k in out if k != "text"}, "text": out["text"],
                                "validator": v})
        if v["passed"]:
            break
        feedback = v["errors"]
    passed = [a for a in rec["attempts"] if a["validator"]["passed"]]
    if passed:
        rec["final_text"], rec["final_source"] = passed[0]["text"], f"llm attempt {passed[0]['attempt']}"
    else:
        rec["fallback"] = True
        rec["final_text"], rec["final_source"] = fallback_text(fs, persona), "template fallback"
        rec["fallback_validator"] = validate(rec["final_text"], fs)
    return rec


def _daily_limit(e) -> bool:
    s = str(e).lower()
    return ("429" in s or "resource_exhausted" in s or "quota" in s or "503" in s) and ("per day" in s or "daily" in s
                                                                                        or "quota" in s)


def run(exp: str, resume: str | None = None, strategy: str | None = None, runs_dir: Path | None = None) -> Path:
    gcfg = yaml.safe_load((ROOT / "configs" / "genai.yaml").read_text(encoding="utf-8"))
    spec = dict(EXP[exp])
    strategies = [strategy or best_strategy() if s == "best" else s for s in spec["strategies"]]
    for m in spec["models"]:
        if gcfg["models"][m]["id"] in ("UNAVAILABLE", "") or "REPLACE" in gcfg["models"][m]["id"]:
            raise RuntimeError(f"model {m} has no usable id in configs/genai.yaml ({gcfg['models'][m]['id']}); "
                               "decision needed from the student")
    if resume:
        folder = Path(resume)
    else:
        folder = Path(runs_dir or ROOT / "runs" / "o3") / f"{exp}_{dt.datetime.now():%Y%m%d-%H%M}"
        n = 2
        while folder.exists():
            folder = folder.with_name(f"{exp}_{dt.datetime.now():%Y%m%d-%H%M}-{n}")
            n += 1
        (folder / "fact_sheets").mkdir(parents=True)
        (folder / "generations").mkdir()
        commit, dirty = git_state()
        cfg_copy = dict(gcfg, experiment=dict(exp=exp, **spec, strategies_resolved=strategies))
        (folder / "config.yaml").write_text(yaml.safe_dump(cfg_copy, sort_keys=False), encoding="utf-8")
        src = sheet_sources()
        (folder / "meta.json").write_text(json.dumps({
            "exp": exp, "git_commit": commit, "git_dirty": dirty, "start_time": dt.datetime.now().isoformat(timespec="seconds"),
            "end_time": None, "model_ids": {m: gcfg["models"][m]["id"] for m in spec["models"]},
            "ga_runs": {k: str(v[0].relative_to(ROOT)).replace("\\", "/") for k, v in src.items() if k in spec["sheets"]},
            "packages": package_versions()}, indent=2) + "\n", encoding="utf-8")
        for k in spec["sheets"]:
            d, raw = src[k]
            build_fact_sheet(d, raw, k, out=folder / "fact_sheets" / f"{k}.json")
    gen = dict(temperature=gcfg["temperature"], max_output_tokens=gcfg["max_output_tokens"],
               seconds_between_calls=gcfg["seconds_between_calls"],
               rate_limit_backoff_seconds=gcfg["rate_limit_backoff_seconds"])
    cells = [(k, p, s, m, r) for k in spec["sheets"] for m in spec["models"] for s in strategies
             for r in range(1, spec["repeats"] + 1) for p in PERSONAS]
    print(f"{exp}: {len(cells)} cells -> {folder}", flush=True)
    for i, (k, p, s, m, r) in enumerate(cells, 1):
        stem = f"{k}_{p}_{s}_{m}_r{r}"
        jf = folder / "generations" / f"{stem}.json"
        if jf.exists():
            continue
        fs = json.loads((folder / "fact_sheets" / f"{k}.json").read_text(encoding="utf-8"))
        mcfg = gcfg["models"][m]
        try:
            rec = generate(fs, p, s, mcfg, gen, gcfg["word_budget"])
        except Exception:
            print(f"STOPPED at {stem} (API limit?). Resume with --resume {folder}", flush=True)
            traceback.print_exc()
            return folder
        g = folder / "generations"
        if rec["attempts"]:
            (g / f"{stem}.md").write_text(rec["attempts"][0]["text"], encoding="utf-8")
        if len(rec["attempts"]) > 1:
            (g / f"{stem}.retry.md").write_text(rec["attempts"][1]["text"], encoding="utf-8")
        (g / f"{stem}.final.md").write_text(rec["final_text"], encoding="utf-8")
        rec.update(stem=stem, fs=k, persona=p, strategy=s, model=m, model_id=mcfg["id"], repeat=r)
        jf.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        a1 = rec["attempts"][0]["validator"]["passed"] if rec["attempts"] else False
        print(f"  [{i}/{len(cells)}] {stem}: first {'pass' if a1 else 'FAIL'}"
              f"{', fallback' if rec['fallback'] else ''}{', API FAILED' if rec['api_failed'] else ''}", flush=True)
    write_summary(folder)
    m = json.loads((folder / "meta.json").read_text())
    m["end_time"] = dt.datetime.now().isoformat(timespec="seconds")
    (folder / "meta.json").write_text(json.dumps(m, indent=2) + "\n", encoding="utf-8")
    return folder


def write_summary(folder: Path) -> None:
    rows = []
    for jf in sorted((folder / "generations").glob("*.json")):
        rec = json.loads(jf.read_text(encoding="utf-8"))
        at = rec["attempts"]
        rows.append({"stem": rec["stem"], "fs": rec["fs"], "persona": rec["persona"], "strategy": rec["strategy"],
                     "model": rec["model"], "model_id": rec["model_id"], "repeat": rec["repeat"],
                     "pass_first": int(bool(at) and at[0]["validator"]["passed"]),
                     "pass_final": int(any(a["validator"]["passed"] for a in at)), "fallback": int(rec["fallback"]),
                     "api_failed": int(rec["api_failed"]), "invented_first": len(at[0]["validator"]["invented"]) if at else "",
                     "tokens_in": sum(a["call"]["tokens_in"] or 0 for a in at),
                     "tokens_out": sum(a["call"]["tokens_out"] or 0 for a in at),
                     "seconds": round(sum(a["call"]["seconds"] for a in at), 3),
                     "rate_limit_retries": sum(len(a["call"]["rate_limit_retries"]) for a in at)})
    with open(folder / "summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--exp", required=True, choices=list(EXP))
    p.add_argument("--resume")
    p.add_argument("--strategy", choices=["zs", "ex1"])
    a = p.parse_args(argv)
    folder = run(a.exp, a.resume, a.strategy)
    print(folder)
    return 0


if __name__ == "__main__":
    sys.exit(main())
