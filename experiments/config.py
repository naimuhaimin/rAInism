"""Load and validate the experiment config and build engine inputs from it."""
from __future__ import annotations

import copy
from pathlib import Path

import numpy as np
import yaml

from rwh_proto.ga import CROSSOVERS, MUTATIONS, SELECTIONS, Evaluator, GAConfig
from rwh_proto.inputs import Catalogue, load_rainfall, load_site_csv, msma_demand_m3d

from . import ROOT

ALL_EXPERIMENTS = ("e0", "kn", "e2", "e3", "ec", "e1", "e4", "e5")
GA_PARAMS = ("selection", "crossover", "mutation", "p_crossover", "p_mutation", "pop_size")
FROM_E2 = ("e3", "ec", "e1", "e4")
LABELS = {"rank": "Rank", "roulette": "Roulette wheel", "tournament": "Tournament",
          "one_point": "One-point", "two_point": "Two-point", "block_uniform": "Block uniform",
          "random_reset": "Random reset", "creep": "Creep", "block_swap": "Block swap"}
HONESTY = "assumed site layout, illustrative prices, real JPS 2024 rainfall (one year)"


class ConfigError(ValueError):
    pass


def label(v) -> str:
    return LABELS.get(v, str(v))


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def load(path, quick: bool = False) -> dict:
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"config file not found: {path}")
    cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if quick:
        cfg = deep_merge(cfg, cfg.get("quick") or {})
    cfg["_quick"] = bool(quick)
    validate(cfg)
    return cfg


def _need(d, key, where):
    if not isinstance(d, dict) or d.get(key) is None:
        raise ConfigError(f"missing value: {where}.{key}")
    return d[key]


def _ga_values(g: dict, where: str):
    for k, v in g.items():
        if k == "selection" and v not in SELECTIONS:
            raise ConfigError(f"{where}.selection must be one of {SELECTIONS}")
        if k == "crossover" and v not in CROSSOVERS:
            raise ConfigError(f"{where}.crossover must be one of {CROSSOVERS}")
        if k == "mutation" and v not in MUTATIONS:
            raise ConfigError(f"{where}.mutation must be one of {MUTATIONS}")
        if k in ("p_crossover", "p_mutation") and not (isinstance(v, (int, float)) and 0 <= v <= 1):
            raise ConfigError(f"{where}.{k} must be in [0, 1]")
        if k in ("pop_size", "generations") and not (isinstance(v, int) and v >= 2):
            raise ConfigError(f"{where}.{k} must be an integer >= 2")


def _seeds(lst, where):
    if not (isinstance(lst, list) and lst and all(isinstance(s, int) and s >= 0 for s in lst)):
        raise ConfigError(f"{where} must be a non-empty list of non-negative integers")
    if len(set(lst)) != len(lst):
        raise ConfigError(f"{where} has repeated seeds")


def validate(cfg: dict) -> None:
    d = _need(cfg, "data", "config")
    if not (ROOT / _need(d, "site_csv", "data")).exists():
        raise ConfigError(f"data.site_csv not found: {d['site_csv']}")
    rp = ROOT / _need(_need(d, "rainfall", "data"), "path", "data.rainfall")
    if not rp.exists():
        raise ConfigError(f"rainfall file not found: {rp} (build it with python -m experiments clean-rain)")
    dem = _need(d, "demand", "data")
    for k in ("workers", "flushes_per_worker_day", "litres_per_flush", "garden_minutes_per_day",
              "garden_litres_per_minute"):
        if not isinstance(_need(dem, k, "data.demand"), (int, float)) or dem[k] < 0:
            raise ConfigError(f"data.demand.{k} must be >= 0")
    pr = _need(d, "prices", "data")
    vt = _need(pr, "vol_table_m3", "data.prices")
    if not vt or any(v <= 0 for v in vt) or list(vt) != sorted(vt):
        raise ConfigError("data.prices.vol_table_m3 must be increasing positive volumes")
    for k in ("price_per_m3", "c_pipe", "c_conn"):
        _need(pr, k, "data.prices")
    if not (0 < _need(d, "runoff", "data") <= 1):
        raise ConfigError("data.runoff must be in (0, 1]")
    _need(d, "first_flush_mm", "data")
    _need(d, "budget_rm", "data")
    t = _need(cfg, "target_m3yr", "config")
    if t != "knee" and not (isinstance(t, (int, float)) and t > 0):
        raise ConfigError("target_m3yr must be 'knee' or a positive number")
    _ga_values({"generations": _need(_need(cfg, "ga_defaults", "config"), "generations", "ga_defaults")},
               "ga_defaults")
    bad = [e for e in _need(cfg, "experiments", "config") if e not in ALL_EXPERIMENTS]
    if bad:
        raise ConfigError(f"unknown experiments {bad}")
    kn = _need(cfg, "kn", "config")
    _seeds(_need(kn, "seeds", "kn"), "kn.seeds")
    _ga_values(_need(kn, "ga", "kn"), "kn.ga")
    e2 = _need(cfg, "e2", "config")
    _ga_values(_need(e2, "start", "e2"), "e2.start")
    for k in GA_PARAMS:
        _need(e2["start"], k, "e2.start")
    params = []
    for i, st in enumerate(_need(e2, "order", "e2")):
        p = _need(st, "param", f"e2.order[{i}]")
        if p not in GA_PARAMS:
            raise ConfigError(f"e2.order[{i}].param must be one of {GA_PARAMS}")
        for v in _need(st, "values", f"e2.order[{i}]"):
            _ga_values({p: v}, f"e2.order[{i}]")
        params.append(p)
    if len(set(params)) != len(params):
        raise ConfigError("e2.order tunes a parameter twice")
    _seeds(_need(e2, "seeds", "e2"), "e2.seeds")
    if _need(e2, "winner_rule", "e2") != "median_sd_evals":
        raise ConfigError("e2.winner_rule must be median_sd_evals")
    for blk in FROM_E2:
        b = _need(cfg, blk, "config")
        _seeds(_need(b, "seeds", blk), f"{blk}.seeds")
        g = _need(b, "ga", blk)
        if g != "from_e2":
            for k in GA_PARAMS:
                _need(g, k, f"{blk}.ga")
            _ga_values(g, f"{blk}.ga")
    if set(cfg["e3"]["seeds"]) & set(e2["seeds"]):
        raise ConfigError("e3.seeds must not reuse the tuning (e2) seeds")


# ---------------- engine inputs ----------------

def demand_m3d(cfg: dict) -> float:
    dm = cfg["data"]["demand"]
    base = msma_demand_m3d(dm["workers"], dm["flushes_per_worker_day"], dm["litres_per_flush"],
                           dm["garden_minutes_per_day"], dm["garden_litres_per_minute"],
                           dm.get("serve_toilet", True), dm.get("serve_garden", True))
    return base * float(cfg["data"].get("demand_scale", 1.0))      # optional (O3 FS-C: demand per roof area)


def build_site(cfg: dict, subset=None):
    d = cfg["data"]
    if subset is None and d.get("site_subset"):                     # optional (O3 FS-C: first n roofs)
        subset = tuple(d["site_subset"])
    site = load_site_csv(ROOT / d["site_csv"], demand_m3d=demand_m3d(cfg), runoff=float(d["runoff"]),
                         first_flush_mm=float(d["first_flush_mm"]), budget_rm=float(d["budget_rm"]))
    if subset is not None:
        n, m = subset
        if n > site.n_roofs or m > site.n_tanks:
            raise ConfigError(f"site subset {n}x{m} is larger than the site ({site.n_roofs}x{site.n_tanks})")
        site = site.subset(n, m)
    return site


def build_catalogue(cfg: dict) -> Catalogue:
    p = cfg["data"]["prices"]
    return Catalogue(vol_table_m3=np.array(p["vol_table_m3"], dtype=float), price_per_m3=float(p["price_per_m3"]),
                     c_pipe=float(p["c_pipe"]), c_conn=float(p["c_conn"]))


def build_rain(cfg: dict) -> np.ndarray:
    r = cfg["data"]["rainfall"]
    return load_rainfall(ROOT / r["path"], r.get("column", "rain_mm"))


def build_evaluator(cfg: dict, subset=None) -> Evaluator:
    return Evaluator(build_site(cfg, subset), build_catalogue(cfg), build_rain(cfg))


def ga_config(cfg: dict, settings: dict) -> GAConfig:
    gd = cfg["ga_defaults"]
    base = {"generations": gd["generations"], "n_elite": gd.get("n_elite", 2),
            "eliminate_duplicates": gd.get("eliminate_duplicates", True)}
    base.update({k: v for k, v in settings.items() if k in GA_PARAMS or k == "generations"})
    return GAConfig(**base)


def config_text(s: dict) -> str:
    t = (f"SM = {label(s['selection'])}, CM = {label(s['crossover'])}, MM = {label(s['mutation'])}, "
         f"PC = {s['p_crossover']}, PM = {s['p_mutation']}, PS = {s['pop_size']}")
    return t + (f", {s['generations']} generations" if "generations" in s else "")


def short_label(cfg) -> str:
    return cfg["data"].get("short_label") or HONESTY
