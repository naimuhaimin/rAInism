"""GA reruns for the O3 fact sheets FS-B, FS-C, FS-X1, FS-X2 (O3_EXPERIMENTS 2.2, GATE 0a proposals).

    python -m rwh_proto.genai.fs_runs [--source runs/<P4 run>] [--workers N]

Each sheet gets its own run folder runs/o3/ga_<FS>_<stamp>/ (config.yaml, meta.json, raw/runs.csv, raw/ga_settings.csv)
with the tuned settings and e3 seeds of the source run; only the named setting changes:
  FS-B : same site, target = 50% of the FS-A target
  FS-C : first 5 roofs (all tank sites), demand per roof area, target = knee share of that site's demand
  FS-X1: same site and target, budget = 50% of the FS-A best cost  -> best = least-violating design
  FS-X2: same site, target = 20% of the FS-A target (meets target; qualifies only if reliability < 50%)
Never make a sheet by editing JSON."""
from __future__ import annotations

import argparse
import copy
import sys
from pathlib import Path

from experiments import ROOT
from experiments import config as C
from experiments.cli import Context
from experiments.core import GA_FIELDS, costs, fnum, run_jobs
from experiments.runfolder import RunFolder
from experiments.settings import read as read_settings

FS_C_ROOFS = 5


def specs(src: RunFolder) -> dict:
    cfg = src.config()
    tuned, _ = read_settings(src, "e3")
    knee = src.read_raw("kn_knee")[0]
    T, share = float(knee["target"]), float(knee["share_of_demand"])
    best_cost = float(min(c for c in costs(src.read_raw("e3")) if c == c))
    site = C.build_site(cfg)
    area5 = float(site.roof_area[:FS_C_ROOFS].sum())
    scale = area5 / float(site.roof_area.sum())
    dem5 = C.demand_m3d(cfg) * scale * 365
    return {
        "FS-B": {"target_m3yr": round(0.5 * T, 1), "note": "target = 50% of the FS-A target"},
        "FS-C": {"target_m3yr": round(share * dem5, 1), "site_subset": [FS_C_ROOFS, site.n_tanks],
                 "demand_scale": scale,
                 "note": f"first {FS_C_ROOFS} roofs, demand per roof area, target = knee share of demand"},
        "FS-X1": {"target_m3yr": T, "budget_rm": round(0.5 * best_cost, 0),
                  "note": "budget = 50% of the FS-A best cost (target unreachable within budget)"},
        "FS-X2": {"target_m3yr": round(0.2 * T, 1), "note": "target = 20% of the FS-A target (low reliability)"},
        "_tuned": tuned, "_seeds": cfg["e3"]["seeds"], "_source": src.path.name,
    }


def run_sheet(fs_id: str, sp: dict, base_cfg: dict, tuned: dict, seeds, workers: int, runs_dir: Path) -> Path:
    cfg = copy.deepcopy(base_cfg)
    cfg["target_m3yr"] = sp["target_m3yr"]
    if "budget_rm" in sp:
        cfg["data"]["budget_rm"] = float(sp["budget_rm"])
    if "site_subset" in sp:
        cfg["data"]["site_subset"] = sp["site_subset"]
        cfg["data"]["demand_scale"] = sp["demand_scale"]
    cfg["o3_sheet"] = {"id": fs_id, "note": sp["note"]}
    cfg["_quick"] = False
    rf = RunFolder.create(runs_dir, cfg, label=f"ga-{fs_id}", latest_name="latest_o3_ga")
    rf.write_raw("ga_settings", ["param", "value", "source"],
                 [dict(param=k, value=str(tuned[k]), source="tuned (e3 settings of the source run)")
                  for k in C.GA_PARAMS + ("generations",)])
    ctx = Context(cfg=cfg, rf=rf, workers=workers)
    jobs = [dict(key=dict(seed=s), target=float(sp["target_m3yr"]), seed=s, ga=tuned) for s in seeds]
    rows = run_jobs(ctx, "runs", ["seed"], jobs)
    c = costs(rows)
    rf.log(f"{fs_id}: {sp['note']}; target {sp['target_m3yr']:,} m3/yr; feasible {int((c == c).sum())}/{len(rows)}")
    rf.update_meta(end_time=__import__("experiments.runfolder", fromlist=["now"]).now(), experiments=[fs_id])
    return rf.path


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--source", default=None)
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args(argv)
    name = Path(a.source).name if a.source else (ROOT / "results" / "case_study" / "SOURCE_RUN.txt").read_text().strip()
    src = RunFolder.open(ROOT / "runs" / name)
    sp = specs(src)
    out = {}
    for fs_id in ("FS-B", "FS-C", "FS-X1", "FS-X2"):
        out[fs_id] = run_sheet(fs_id, sp[fs_id], src.config(), sp["_tuned"], sp["_seeds"], a.workers, ROOT / "runs" / "o3")
    (ROOT / "runs" / "o3" / "fs_runs.txt").write_text(
        f"source {name}\n" + "\n".join(f"{k} {v.name}" for k, v in out.items()) + "\n", encoding="utf-8")
    print("\n".join(f"{k}: {v}" for k, v in out.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
