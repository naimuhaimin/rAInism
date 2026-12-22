"""Step 1: fact sheet (deterministic). build_fact_sheet(run_dir, ...) -> dict, also written as fact_sheet.json.

Built only from the run folder: config.yaml (site, prices, rainfall, target) and the raw CSV row of the chosen
run (cost, supply, reliability, overflow, chromosome). The cost breakdown, pipe lengths and per-tank figures are
recomputed from the stored chromosome with the engine, and the recomputed totals must equal the stored raw values
exactly, otherwise building stops (nothing is invented). Every value has a raw value and a display string; the
LLM sees only display strings. allowed_numbers is generated from the display strings and the text fields."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

from experiments import config as C
from experiments.core import chromosome
from experiments.runfolder import RunFolder
from rwh_proto.chromosome import describe
from rwh_proto.fitness import evaluate

X2_RELIABILITY_BELOW = 0.5          # FS-X2 qualifies as 'bad news' if it meets the target with reliability < 50%


def _v(raw, display):
    return {"raw": raw, "display": display}


def rm(x):
    return f"RM{x:,.0f}"


def m3yr(x):
    return f"{x:,.0f} m³/yr"


def pct(x):
    return f"{100 * x:.0f}%"


def pick_row(rows):
    """Cheapest feasible run; if none is feasible, the least-violating run (then cheapest)."""
    feas = [r for r in rows if r["feasible"] == "True"]
    if feas:
        return min(feas, key=lambda r: float(r["cost"]))
    return min(rows, key=lambda r: (float(r["violation"]), -float(r["supply"])))


def target_of(rf: RunFolder, cfg: dict) -> float:
    t = cfg["target_m3yr"]
    if t == "knee":
        return float(rf.read_raw("kn_knee")[0]["target"])
    return float(t)


def build_fact_sheet(run_dir, raw_name: str = "e3", fs_id: str = "FS-A", out: Path | None = None) -> dict:
    rf = RunFolder.open(run_dir)
    cfg = rf.config()
    meta = rf.meta()
    rows = rf.read_raw(raw_name)
    if not rows:
        raise ValueError(f"{rf.path} has no raw/{raw_name}.csv")
    for field in ("cost", "supply", "reliability", "overflow_share", "overflow_m3yr", "chromosome", "feasible"):
        if field not in rows[0]:
            raise ValueError(f"GA output lacks field {field!r}; refusing to invent it")
    row = pick_row(rows)
    site, cat, rain = C.build_site(cfg), C.build_catalogue(cfg), C.build_rain(cfg)
    x = chromosome(row)
    e = evaluate(x, site, cat, rain)
    feasible = row["feasible"] == "True"
    stored = {"supply": float(row["supply"]), "reliability": float(row["reliability"]),
              "overflow_share": float(row["overflow_share"]), "overflow_m3yr": float(row["overflow_m3yr"])}
    recomputed = {"supply": e["supply_m3yr"], "reliability": e["reliability"],
                  "overflow_share": e["overflow_share"], "overflow_m3yr": e["overflow_m3yr"]}
    if feasible:
        stored["cost"], recomputed["cost"] = float(row["cost"]), e["cost"]
    for k in stored:
        if not math.isclose(stored[k], recomputed[k], rel_tol=1e-9, abs_tol=1e-9):
            raise ValueError(f"recomputed {k} {recomputed[k]} != stored {stored[k]}; stop")
    meta_d = {"run_id": rf.path.name, "raw": raw_name, "git_hash": meta.get("git_commit"), "seed": int(row["seed"]),
              "ga_config": _ga_text(rf), "created": meta.get("start_time")}
    return fact_sheet_from_design(site, cat, rain, x, target_of(rf, cfg), meta_d, fs_id, out=out)


RAIN_JPS = "JPS Malaysia, Sg. Klang di Taman Sri Muda, 2024 (real)"


def fact_sheet_from_design(site, cat, rain, x, target: float, meta: dict, fs_id: str = "FS", out: Path | None = None,
                           rainfall: str = RAIN_JPS, layout: str = "assumed case study") -> dict:
    """The fact sheet of any design (also used by the web server, whose runs have no run folder).
    `rainfall` / `layout` name the inputs honestly (e.g. a synthetic test series)."""
    e = evaluate(x, site, cat, rain)
    T = float(target)
    cb = e["cost_breakdown"]
    budget = site.budget_rm
    des = describe(x, site, cat)
    tanks, unused, pipes = [], [], []
    for d, t in zip(des, e["tanks"]):
        if d["built"]:
            tanks.append({"site": d["tank"], "volume_m3": _v(d["volume_m3"], f"{d['volume_m3']:.0f} m³"),
                          "roofs": d["roofs"], "supply_m3yr": _v(t["supply_m3yr"], m3yr(t["supply_m3yr"]))})
        else:
            unused.append(d["tank"])
    for i in range(site.n_roofs):
        if x[2 * i] == 1:
            j = int(x[2 * i + 1]) - 1
            L = float(site.dist[i, j])
            pipes.append({"roof": site.roof_ids[i], "tank": site.tank_ids[j], "length_m": _v(L, f"{L:.0f} m")})
    unconnected = [site.roof_ids[i] for i in range(site.n_roofs) if x[2 * i] == 0]
    supply = e["supply_m3yr"]
    meets = supply >= T
    within = cb["total"] <= budget
    demand = site.demand_m3d
    fs = {
        "id": fs_id,
        "meta": meta,
        "site": {"n_roofs": _v(site.n_roofs, str(site.n_roofs)), "n_tank_sites": _v(site.n_tanks, str(site.n_tanks)),
                 "total_roof_area_m2": _v(float(site.roof_area.sum()), f"{site.roof_area.sum():,.0f} m²")},
        "design": {"tanks": tanks, "unused_tank_sites": unused, "pipes": pipes, "unconnected_roofs": unconnected,
                   "n_roofs_connected": _v(cb["n_connected"], str(cb["n_connected"])),
                   "n_tanks_built": _v(len(tanks), str(len(tanks))),
                   "total_pipe_m": _v(cb["pipe_length_m"], f"{cb['pipe_length_m']:.0f} m")},
        "cost": {"tanks_rm": _v(cb["tank"], rm(cb["tank"])), "pipes_rm": _v(cb["pipe"], rm(cb["pipe"])),
                 "other_rm": _v(cb["connection"], rm(cb["connection"])), "total_rm": _v(cb["total"], rm(cb["total"])),
                 "budget_rm": _v(budget, rm(budget)), "within_budget": within, "label": "illustrative"},
        "performance": {"annual_supply_m3": _v(supply, m3yr(supply)), "target_m3": _v(T, m3yr(T)),
                        "meets_target": meets, "reliability_pct": _v(e["reliability"], pct(e["reliability"])),
                        "reliability_definition": "share of the annual demand that rainwater supplies",
                        "overflow_m3": _v(e["overflow_m3yr"], m3yr(e["overflow_m3yr"])),
                        "overflow_share_pct": _v(e["overflow_share"], pct(e["overflow_share"])),
                        "annual_demand_m3": _v(demand * 365, m3yr(demand * 365))},
        "assumptions": {"rainfall": rainfall,
                        "prices": "assumed, illustrative", "layout": layout,
                        "demand": f"toilet flushing and garden watering, {demand:.1f} m³/day",
                        "runoff_coefficient": _v(site.runoff, f"{site.runoff:.1f}"),
                        "first_flush": _v(site.first_flush_mm, f"{site.first_flush_mm:.0f} mm per rain day"),
                        "water_balance": "yield-after-spillage"},
        "limitations": ["one year of rainfall only (2024)", "prices are illustrative, not supplier quotes",
                        "the site layout is assumed", "demand is shared between tanks by connected roof area"],
    }
    if not meets:
        short = T - supply
        fs["performance"]["shortfall_m3"] = _v(short, m3yr(short))
    if not within:
        over = cb["total"] - budget
        fs["cost"]["over_budget_rm"] = _v(over, rm(over))
    fs["failure_facts"] = failure_facts(fs)
    fs["allowed_numbers"] = allowed_numbers(fs)
    if out is not None:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(fs, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return fs


def failure_facts(fs) -> list[str]:
    f = []
    p, c = fs["performance"], fs["cost"]
    if not p["meets_target"]:
        f += ["does not meet the target", p["shortfall_m3"]["display"]]
    if not c["within_budget"]:
        f += ["over budget", c["over_budget_rm"]["display"]]
    if p["meets_target"] and p["reliability_pct"]["raw"] < X2_RELIABILITY_BELOW:
        f += ["low reliability", p["reliability_pct"]["display"]]
    return f


def _ga_text(rf) -> str:
    rows = rf.read_raw("e3_settings") or rf.read_raw("ga_settings")
    return "; ".join(f"{r['param']}={r['value']}" for r in rows)


def _walk(o, skip=("meta", "allowed_numbers", "raw")):
    if isinstance(o, dict):
        for k, v in o.items():
            if k in skip:
                continue
            yield from _walk(v, skip)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v, skip)
    elif isinstance(o, str):
        yield o


def display_view(fs) -> dict:
    """What the LLM sees: every {raw, display} replaced by its display string; meta and allowed_numbers dropped."""
    def conv(o):
        if isinstance(o, dict):
            if set(o) == {"raw", "display"}:
                return o["display"]
            return {k: conv(v) for k, v in o.items() if k not in ("meta", "allowed_numbers", "failure_facts", "id")}
        if isinstance(o, list):
            return [conv(v) for v in o]
        return o
    return conv(fs)


def allowed_numbers(fs) -> list[str]:
    from .validator import extract
    vals = set()
    for s in _walk(fs):
        for item in extract(s):
            vals.add(item["norm"])
    return sorted(vals, key=lambda v: (not v[0].isdigit(), v))


ID_RE = re.compile(r"\b[RT]\d+\b")
