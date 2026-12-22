"""GA jobs. One job = one GA run seeded only by its own seed, so results never depend on worker count,
process order or resuming. Raw rows hold text exactly as written to CSV, so a resumed run is byte-identical.

Evaluations per run = every chromosome the GA asked to be scored = pop_size x (generations + 1);
distinct_designs = different physical designs among them."""
from __future__ import annotations

import math
import multiprocessing as mp

import numpy as np

from rwh_proto.fitness import evaluate
from rwh_proto.ga import run_ga

from . import config as C

GA_FIELDS = ["feasible", "cost", "supply", "violation", "reliability", "overflow_m3yr", "overflow_share",
             "optimal_generation", "generations_run", "evaluations", "distinct_designs", "chromosome", "history"]


def fnum(x) -> str:
    """Exact, platform-independent float text."""
    x = float(x)
    return "nan" if math.isnan(x) else repr(x)


# ---------- worker side ----------
_W: dict = {}


def _init_worker(cfg: dict) -> None:
    _W.clear()
    _W["cfg"] = cfg
    _W["ev"] = {}


def _evaluator(subset):
    key = None if subset is None else tuple(subset)
    ev = _W["ev"].get(key)
    if ev is None:
        ev = C.build_evaluator(_W["cfg"], subset)
        _W["ev"][key] = ev
    return ev


def run_job(job: dict) -> dict:
    ev = _evaluator(job.get("site"))
    gcfg = C.ga_config(_W["cfg"], job["ga"])
    r = run_ga(float(job["target"]), ev, gcfg, seed=int(job["seed"]))
    e = evaluate(r.best, ev.site, ev.cat, ev.rain)
    out = dict(job["key"])
    out.update(
        feasible=str(bool(r.feasible)),
        cost=fnum(r.cost) if r.feasible else "nan",
        supply=fnum(r.supply), violation=fnum(r.violation),
        reliability=fnum(e["reliability"]), overflow_m3yr=fnum(e["overflow_m3yr"]),
        overflow_share=fnum(e["overflow_share"]),
        optimal_generation=str(r.optimal_generation), generations_run=str(r.generations_run),
        evaluations=str(r.evaluations), distinct_designs=str(r.distinct_designs),
        chromosome=" ".join(str(int(g)) for g in r.best),
        history=";".join(fnum(c) if v == 0 else "nan" for v, c in r.history))
    return out


# ---------- main side ----------
def _key(row, fields):
    return tuple(str(row[k]) for k in fields)


def run_jobs(ctx, name: str, key_fields: list[str], jobs: list[dict]) -> list[dict]:
    """Run every job not yet in raw/<name>.csv, then rewrite the file in job order."""
    rf = ctx.rf
    fields = key_fields + GA_FIELDS
    for j in jobs:
        j["key"] = {k: str(j["key"][k]) for k in key_fields}
    done = {_key(r, key_fields): r for r in rf.read_raw(name)}
    todo = [j for j in jobs if _key(j["key"], key_fields) not in done]
    if len(todo) < len(jobs):
        ctx.log(f"  {name}: {len(jobs) - len(todo)} of {len(jobs)} runs already in raw/, skipped")
    for i, row in enumerate(_map(ctx, todo), 1):
        rf.append_raw(name, fields, row)
        done[_key(row, key_fields)] = row
        if i % max(1, len(todo) // 5) == 0 or i == len(todo):
            ctx.log(f"  {name}: {i}/{len(todo)} runs")
    rows = [done[_key(j["key"], key_fields)] for j in jobs]
    keep = {_key(j["key"], key_fields) for j in jobs}
    extra = [r for k, r in done.items() if k not in keep]
    rf.write_raw(name, fields, extra + rows if extra else rows)
    return rows


def _map(ctx, jobs):
    if not jobs:
        return
    if ctx.workers <= 1:
        _init_worker(ctx.cfg)
        for j in jobs:
            yield run_job(j)
        return
    with mp.get_context("spawn").Pool(ctx.workers, initializer=_init_worker, initargs=(ctx.cfg,)) as pool:
        yield from pool.imap(run_job, jobs, chunksize=1)


# ---------- reading rows ----------
def costs(rows) -> np.ndarray:
    return np.array([float(r["cost"]) if r["feasible"] == "True" else np.nan for r in rows])


def col(rows, field) -> np.ndarray:
    return np.array([float(r[field]) for r in rows])


def history(row) -> np.ndarray:
    return np.array([float(x) for x in row["history"].split(";")])


def chromosome(row) -> np.ndarray:
    return np.array([int(g) for g in row["chromosome"].split()], dtype=float)


def median_of(rows, field) -> float:
    return float(np.median([float(r[field]) for r in rows])) if rows else math.nan


def target(ctx) -> float:
    t = ctx.cfg["target_m3yr"]
    if t != "knee":
        return float(t)
    rows = ctx.rf.read_raw("kn_knee")
    if not rows:
        raise C.ConfigError("target_m3yr is 'knee' but this run folder has no kn result; run kn first")
    return float(rows[0]["target"])
