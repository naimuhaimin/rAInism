"""Build the single offline page rwh_ui/index.html = template.html + engine.js + embedded data.

    python rwh_ui/build.py [--run runs/<id>]

Embedded data (never typed by hand): the cleaned JPS 2024 daily rainfall (data/clean), case-study defaults from
configs/case_study.yaml, and the tuned GA settings, knee target and e3 best design of the named P4 run (default:
the run in results/case_study/SOURCE_RUN.txt)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from experiments import config as C  # noqa: E402
from experiments.core import costs  # noqa: E402
from experiments.runfolder import RunFolder  # noqa: E402
from experiments.settings import read as read_settings  # noqa: E402


def page_data(run_dir: Path) -> dict:
    cfg = C.load(ROOT / "configs" / "case_study.yaml")
    site, cat, rain = C.build_site(cfg), C.build_catalogue(cfg), C.build_rain(cfg)
    rf = RunFolder.open(run_dir)
    tuned, _ = read_settings(rf, "e3")
    knee = rf.read_raw("kn_knee")[0]
    e3 = rf.read_raw("e3")
    c = costs(e3)
    best = e3[int(min(range(len(c)), key=lambda i: c[i]))]
    d = cfg["data"]["demand"]
    return {
        "honesty": "All results: " + C.HONESTY + ". Rainfall: JPS station Sg. Klang di Taman Sri Muda (3015084), 2024.",
        "rain": {"label": "JPS 2024, Sg. Klang di Taman Sri Muda (real, cleaned)", "values": [round(float(v), 1) for v in rain]},
        "defaults": {
            "site": {"area": site.roof_area.tolist(), "dist": site.dist.tolist(), "roofIds": site.roof_ids,
                     "tankIds": site.tank_ids},
            "runoff": site.runoff, "firstFlushMm": site.first_flush_mm,
            "demand": {"workers": d["workers"], "flushesPerWorkerDay": d["flushes_per_worker_day"],
                       "litresPerFlush": d["litres_per_flush"], "gardenMinutesPerDay": d["garden_minutes_per_day"],
                       "gardenLitresPerMinute": d["garden_litres_per_minute"]},
            "prices": {"volumes": cat.vol_table_m3.tolist(), "pricePerM3": cat.price_per_m3, "cPipe": cat.c_pipe,
                       "cConn": cat.c_conn},
            "target": round(float(knee["target"])), "budget": site.budget_rm, "runs": 10,
            "targetNote": f"knee from run {rf.path.name}",
            "ga": {"selection": tuned["selection"], "crossover": tuned["crossover"], "mutation": tuned["mutation"],
                   "pCrossover": tuned["p_crossover"], "pMutation": tuned["p_mutation"], "popSize": tuned["pop_size"],
                   "generations": tuned["generations"]},
            "gaNote": (f"Defaults = tuned configuration from run {rf.path.name} ({C.config_text(tuned)}). "
                       "The browser engine uses its own random generator, so individual runs differ from the Python "
                       "runs; cost and supply of any design are identical (parity check)."),
        },
        "best": {"x": [int(g) for g in best["chromosome"].split()], "run": rf.path.name, "seed": best["seed"]},
        "explanations": explanations(rf.path),
        "cases": cases(rf.path),
    }


def cases(main_run: Path) -> list[dict]:
    """Saved designs the page can show with their explanations: the case-study best design first, then every
    scenario GA run in runs/scenarios/ that has saved explanations. Same site; target/budget from each run."""
    from rwh_proto.genai.fact_sheet import build_fact_sheet, pick_row
    from rwh_proto.genai.run_genai import raw_name
    out = []
    runs = [(main_run, "Case study: knee target")]
    sdir = ROOT / "runs" / "scenarios"
    if sdir.exists():
        for d in sorted(p for p in sdir.iterdir() if p.is_dir()):
            note = (RunFolder.open(d).config().get("o3_sheet") or {}).get("note", d.name)
            runs.append((d, note[0].upper() + note[1:]))
    for d, name in runs:
        x = explanations(d)
        if x is None:
            continue
        rf = RunFolder.open(d)
        row = pick_row(rf.read_raw(raw_name(d)))
        fs = build_fact_sheet(d, raw_name(d), "FS")
        out.append({"name": name, "run": d.name, "x": [int(g) for g in row["chromosome"].split()],
                    "target": fs["performance"]["target_m3"]["raw"], "budget": fs["cost"]["budget_rm"]["raw"],
                    "explanations": x})
    return out


MODEL_LABELS = {"M1": "recommended: best in the O3 tests", "M2": "large open model", "M3": "small open model"}


def explanations(run_dir: Path) -> dict | None:
    """Saved O3 explanations of this run's best design (latest runs/<run>/genai/<stamp>/); None if there are none.
    Only saved, validated texts are embedded: the page never calls an LLM, so no API key reaches the browser."""
    from rwh_proto.genai.run_genai import latest
    folder = latest(run_dir)
    if folder is None:
        return None
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    texts = {}
    for jf in sorted(folder.glob("*_M*.json")):
        rec = json.loads(jf.read_text(encoding="utf-8"))
        passed = [a for a in rec["attempts"] if a["validator"]["passed"]]
        v = passed[0]["validator"] if passed else rec.get("fallback_validator", {"matched": [], "passed": True})
        texts.setdefault(rec["model"], {})[rec["persona"]] = {
            "text": rec["final_text"], "source": rec["final_source"], "fallback": rec["fallback"],
            "attempts": len(rec["attempts"]), "api_failed": rec["api_failed"], "matched": sorted(set(v["matched"]), key=len, reverse=True),
            "numbers": len(v["matched"])}
    return {"folder": str(folder.relative_to(ROOT)).replace("\\", "/"), "created": meta["created"],
            "strategy": meta["strategy"], "label": meta["label"],
            "models": {m: {"id": d["id"], "note": MODEL_LABELS.get(m, "")} for m, d in meta["models"].items()},
            "texts": texts}


def build(run_dir: Path, out: Path = HERE / "index.html") -> Path:
    html = (HERE / "template.html").read_text(encoding="utf-8")
    html = html.replace("/*__ENGINE__*/", (HERE / "engine.js").read_text(encoding="utf-8"))
    html = html.replace("/*__DATA__*/", json.dumps(page_data(run_dir), separators=(",", ":")))
    out.write_text(html, encoding="utf-8")
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--run", default=None)
    a = p.parse_args(argv)
    run = Path(a.run) if a.run else ROOT / "runs" / (ROOT / "results" / "case_study" / "SOURCE_RUN.txt").read_text().strip()
    out = build(run if run.is_absolute() else ROOT / run)
    print(f"wrote {out} ({out.stat().st_size:,} bytes) from run {run.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
