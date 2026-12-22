"""Between the web system and the engine: defaults (configs/case_study.yaml + the named P4 run), input validation,
engine inputs from a stored snapshot, the background GA job runner and on-demand O3 explanations."""
from __future__ import annotations

import json
import math
import threading
import traceback
from pathlib import Path

import numpy as np
import yaml

from experiments import ROOT
from experiments import config as C
from experiments.runfolder import RunFolder
from experiments.settings import read as read_settings
from rwh_proto.fitness import evaluate
from rwh_proto.ga import CROSSOVERS, MUTATIONS, SELECTIONS, Evaluator, GAConfig, run_ga
from rwh_proto.inputs import Catalogue, Site, load_rainfall, msma_demand_m3d

from .db import connect, now

LIMITS = {"roofs": (1, 30), "tanks": (1, 6), "pop_size": (4, 200), "generations": (1, 1000), "seeds": (1, 10)}
SEED_BASE = 100                      # run seeds 100, 101, ... (same convention as the final runs e3)
MAX_PARALLEL = 2
_SLOTS = threading.Semaphore(MAX_PARALLEL)
_CANCEL: dict[int, threading.Event] = {}


class InputError(ValueError):
    pass


# ---------------- defaults ----------------

def source_run() -> RunFolder:
    return RunFolder.open(ROOT / "runs" / (ROOT / "results" / "case_study" / "SOURCE_RUN.txt").read_text().strip())


def default_site() -> tuple[str, dict, dict]:
    cfg = C.load(ROOT / "configs" / "case_study.yaml")
    s = C.build_site(cfg)
    d = cfg["data"]
    roofs = {"roof_ids": s.roof_ids, "tank_ids": s.tank_ids, "area": s.roof_area.tolist(), "dist": s.dist.tolist()}
    params = {"demand": {k: d["demand"][k] for k in ("workers", "flushes_per_worker_day", "litres_per_flush",
                                                     "garden_minutes_per_day", "garden_litres_per_minute")},
              "runoff": float(d["runoff"]), "first_flush_mm": float(d["first_flush_mm"]),
              "budget_rm": float(d["budget_rm"]), "prices": {k: d["prices"][k] for k in
                                                              ("vol_table_m3", "price_per_m3", "c_pipe", "c_conn")}}
    return "Case study 8 roofs x 3 tank sites (assumed layout)", roofs, params


def default_run_settings() -> dict:
    rf = source_run()
    tuned, _ = read_settings(rf, "e3")
    knee = float(rf.read_raw("kn_knee")[0]["target"])
    return {"target_m3yr": knee, "ga": {k: tuned[k] for k in C.GA_PARAMS + ("generations",)}, "seeds": 10,
            "rainfall": {"source": "jps2024"},
            "_notes": {"target": f"knee of run {rf.path.name}", "ga": f"tuned configuration of run {rf.path.name}"}}


# ---------------- validation ----------------

def _num(x, name, lo=None, hi=None, integer=False):
    try:
        v = int(x) if integer else float(x)
    except (TypeError, ValueError):
        raise InputError(f"{name} must be a number") from None
    if isinstance(v, float) and not math.isfinite(v):
        raise InputError(f"{name} must be finite")
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        raise InputError(f"{name} must be between {lo} and {hi}")
    return v


def validate_site(name, roofs: dict, params: dict) -> tuple[str, dict, dict]:
    name = str(name or "").strip()[:80]
    if not name:
        raise InputError("site name is required")
    area = roofs.get("area") or []
    dist = roofs.get("dist") or []
    n, m = len(area), len(dist[0]) if dist else 0
    if not (LIMITS["roofs"][0] <= n <= LIMITS["roofs"][1]):
        raise InputError(f"number of roofs must be between {LIMITS['roofs'][0]} and {LIMITS['roofs'][1]}")
    if not (LIMITS["tanks"][0] <= m <= LIMITS["tanks"][1]) or len(dist) != n or any(len(r) != m for r in dist):
        raise InputError(f"distance table must be N roofs x M tank sites with M between 1 and {LIMITS['tanks'][1]}")
    area = [_num(a, f"area of roof {i + 1}", 1, 1e6) for i, a in enumerate(area)]
    dist = [[_num(v, f"distance roof {i + 1} to tank {j + 1}", 0.1, 1e4) for j, v in enumerate(r)] for i, r in enumerate(dist)]
    rid = [str(x)[:12] for x in (roofs.get("roof_ids") or [f"R{i + 1}" for i in range(n)])][:n]
    tid = [str(x)[:12] for x in (roofs.get("tank_ids") or [f"T{j + 1}" for j in range(m)])][:m]
    if len(rid) != n or len(tid) != m:
        raise InputError("roof or tank ids do not match the table")
    d = params.get("demand") or {}
    demand = {k: _num(d.get(k), k.replace("_", " "), 0, 1e5) for k in
              ("workers", "flushes_per_worker_day", "litres_per_flush", "garden_minutes_per_day", "garden_litres_per_minute")}
    pr = params.get("prices") or {}
    vt = [_num(v, "tank volume", 0.1, 1e4) for v in (pr.get("vol_table_m3") or [])]
    if not vt or vt != sorted(vt) or len(set(vt)) != len(vt) or len(vt) > 40:
        raise InputError("tank volumes must be 1-40 increasing positive numbers")
    out = {"demand": demand, "runoff": _num(params.get("runoff"), "runoff coefficient", 0.01, 1),
           "first_flush_mm": _num(params.get("first_flush_mm"), "first flush", 0, 50),
           "budget_rm": _num(params.get("budget_rm"), "budget", 1, 1e9),
           "prices": {"vol_table_m3": vt, "price_per_m3": _num(pr.get("price_per_m3"), "price per m3", 0, 1e6),
                      "c_pipe": _num(pr.get("c_pipe"), "pipe price", 0, 1e6),
                      "c_conn": _num(pr.get("c_conn"), "connection price", 0, 1e7)}}
    return name, {"roof_ids": rid, "tank_ids": tid, "area": area, "dist": dist}, out


def validate_settings(s: dict) -> dict:
    ga = s.get("ga") or {}
    if ga.get("selection") not in SELECTIONS or ga.get("crossover") not in CROSSOVERS or ga.get("mutation") not in MUTATIONS:
        raise InputError("unknown GA operator")
    out = {"target_m3yr": _num(s.get("target_m3yr"), "supply target", 1, 1e8),
           "ga": {"selection": ga["selection"], "crossover": ga["crossover"], "mutation": ga["mutation"],
                  "p_crossover": _num(ga.get("p_crossover"), "crossover probability", 0, 1),
                  "p_mutation": _num(ga.get("p_mutation"), "mutation probability", 0, 1),
                  "pop_size": _num(ga.get("pop_size"), "population size", *LIMITS["pop_size"], integer=True),
                  "generations": _num(ga.get("generations"), "generations", *LIMITS["generations"], integer=True)},
           "seeds": _num(s.get("seeds"), "number of runs (seeds)", *LIMITS["seeds"], integer=True)}
    r = s.get("rainfall") or {"source": "jps2024"}
    if r.get("source") == "synthetic":
        out["rainfall"] = {"source": "synthetic", "annual_mm": _num(r.get("annual_mm"), "synthetic annual rainfall", 100, 10000),
                           "seed": _num(r.get("seed", 0), "synthetic rain seed", 0, 10 ** 6, integer=True)}
    elif r.get("source") in (None, "jps2024"):
        out["rainfall"] = {"source": "jps2024"}
    else:
        raise InputError("rainfall source must be jps2024 or synthetic")
    return out


# ---------------- engine inputs ----------------

def engine_inputs(snapshot: dict, settings: dict):
    roofs, p = snapshot["roofs"], snapshot["params"]
    site = Site(roof_area=np.array(roofs["area"], float), dist=np.array(roofs["dist"], float),
                demand_m3d=msma_demand_m3d(**p["demand"]), runoff=p["runoff"], first_flush_mm=p["first_flush_mm"],
                budget_rm=p["budget_rm"], roof_ids=list(roofs["roof_ids"]), tank_ids=list(roofs["tank_ids"]))
    pr = p["prices"]
    cat = Catalogue(vol_table_m3=np.array(pr["vol_table_m3"], float), price_per_m3=pr["price_per_m3"],
                    c_pipe=pr["c_pipe"], c_conn=pr["c_conn"])
    r = settings["rainfall"]
    if r["source"] == "synthetic":
        from rwh_proto.fixtures import synthetic_rainfall
        rain, label = synthetic_rainfall(days=366, annual_mm=r["annual_mm"], seed=r["seed"]), \
            f"SYNTHETIC test series ({r['annual_mm']:.0f} mm, seed {r['seed']}), not real data"
    else:
        rain, label = load_rainfall(ROOT / "data" / "clean" / "rain_daily_2024.csv"), \
            "JPS Malaysia, Sg. Klang di Taman Sri Muda, 2024 (real)"
    return site, cat, rain, label


# ---------------- background runs ----------------

def start_run(db_path, run_id: int) -> None:
    _CANCEL[run_id] = threading.Event()
    threading.Thread(target=_work, args=(db_path, run_id), daemon=True, name=f"run-{run_id}").start()


def cancel_run(run_id: int) -> None:
    ev = _CANCEL.get(run_id)
    if ev is not None:
        ev.set()


def _work(db_path, run_id: int) -> None:
    db = connect(db_path)
    try:
        with _SLOTS:
            row = db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            if row is None or row["status"] != "queued" or _CANCEL[run_id].is_set():
                _finish(db, run_id, "cancelled", None, "cancelled before it started")
                return
            db.execute("UPDATE runs SET status = 'running', message = 'starting' WHERE id = ?", (run_id,))
            db.commit()
            snap, settings = json.loads(row["site_snapshot"]), json.loads(row["settings"])
            results = execute(snap, settings, lambda frac, msg: _progress(db, run_id, frac, msg), _CANCEL[run_id])
            if results is None:
                _finish(db, run_id, "cancelled", None, "cancelled by the user")
            else:
                _finish(db, run_id, "done", results, "finished")
    except Exception as e:  # noqa: BLE001
        _finish(db, run_id, "failed", None, f"{type(e).__name__}: {e}"[:300])
        traceback.print_exc()
    finally:
        _CANCEL.pop(run_id, None)
        db.close()


def _progress(db, run_id, frac, msg):
    db.execute("UPDATE runs SET progress = ?, message = ? WHERE id = ?", (round(frac, 4), msg, run_id))
    db.commit()


def _finish(db, run_id, status, results, msg):
    db.execute("UPDATE runs SET status = ?, results = ?, message = ?, progress = ?, finished = ? WHERE id = ?",
               (status, json.dumps(results) if results is not None else None, msg, 1.0 if status == "done" else 0,
                now(), run_id))
    uid = db.execute("SELECT user_id FROM runs WHERE id = ?", (run_id,)).fetchone()
    db.execute("INSERT INTO audit (user_id, action, detail, ip, at) VALUES (?, ?, ?, ?, ?)",
               (uid[0] if uid else None, f"run_{status}", f"run {run_id}: {msg}", "server", now()))
    db.commit()


def execute(snapshot: dict, settings: dict, on_progress=None, cancel: threading.Event | None = None) -> dict | None:
    """Run the GA for every seed; None if cancelled. Same engine and evaluation as the experiments."""
    site, cat, rain, rain_label = engine_inputs(snapshot, settings)
    ev = Evaluator(site, cat, rain)
    gcfg = GAConfig(**settings["ga"])
    T = settings["target_m3yr"]
    n = settings["seeds"]
    out = []
    for k in range(n):
        seed = SEED_BASE + k

        def cb(info, k=k):
            if cancel is not None and cancel.is_set():
                return False
            if on_progress and info["generation"] % 10 == 0:
                on_progress((k + info["generation"] / max(1, info["generations"])) / n,
                            f"run {k + 1} of {n}, generation {info['generation']} of {info['generations']}")
            return True
        r = run_ga(T, ev, gcfg, seed=seed, on_generation=cb)
        if r.cancelled:
            return None
        out.append({"seed": seed, "feasible": bool(r.feasible), "cost": float(r.cost), "supply": float(r.supply),
                    "violation": float(r.violation), "evaluations": r.evaluations,
                    "optimal_generation": r.optimal_generation, "chromosome": [int(g) for g in r.best],
                    "history": [float(c) if v == 0 else None for v, c in r.history]})
    feas = [r for r in out if r["feasible"]]
    best = min(feas, key=lambda r: r["cost"]) if feas else min(out, key=lambda r: (r["violation"], -r["supply"]))
    e = evaluate(np.array(best["chromosome"], float), site, cat, rain)
    costs = sorted(r["cost"] for r in feas)
    spread = ({"best": costs[0], "median": float(np.median(costs)), "worst": costs[-1],
               "sd": float(np.std(costs, ddof=1)) if len(costs) > 1 else None} if costs else None)
    return {"runs": out, "best_seed": best["seed"], "best": {k: best[k] for k in ("seed", "feasible", "chromosome", "cost")},
            "evaluation": {k: e[k] for k in ("cost", "cost_breakdown", "supply_m3yr", "demand_m3yr", "reliability",
                                             "overflow_m3yr", "overflow_share", "inflow_m3yr", "tanks", "budget_rm")},
            "spread": spread, "feasible": len(feas), "target_m3yr": T, "rainfall": rain_label,
            "label": "assumed site layout, illustrative prices, " + ("real JPS 2024 rainfall (one year)"
                                                                     if settings["rainfall"]["source"] == "jps2024"
                                                                     else "SYNTHETIC test rainfall")}


# ---------------- O3 explanations (on demand) ----------------

def fact_sheet_for_run(run: dict) -> dict:
    from rwh_proto.genai.fact_sheet import fact_sheet_from_design
    snap, settings, res = run["site_snapshot"], run["settings"], run["results"]
    site, cat, rain, rain_label = engine_inputs(snap, settings)
    meta = {"run_id": f"web run {run['id']}", "raw": "web", "git_hash": None, "seed": res["best_seed"],
            "ga_config": json.dumps(settings["ga"]), "created": run["finished"]}
    return fact_sheet_from_design(site, cat, rain, np.array(res["best"]["chromosome"], float), settings["target_m3yr"],
                                  meta, "FS", rainfall=rain_label, layout=f"site '{snap['name']}' (assumed)")


def explain(run: dict, models: list[str], personas: list[str]) -> list[dict]:
    from rwh_proto.genai.experiments import generate
    from rwh_proto.genai.fallback import fallback_text
    from rwh_proto.genai.run_genai import strategy
    gcfg = yaml.safe_load((ROOT / "configs" / "genai.yaml").read_text(encoding="utf-8"))
    fs = fact_sheet_for_run(run)
    gen = dict(temperature=gcfg["temperature"], max_output_tokens=gcfg["max_output_tokens"],
               seconds_between_calls=gcfg["seconds_between_calls"],
               rate_limit_backoff_seconds=gcfg["rate_limit_backoff_seconds"])
    strat = strategy()
    out = []
    for m in models:
        for p in personas:
            try:
                rec = generate(fs, p, strat, gcfg["models"][m], gen, gcfg["word_budget"])
            except Exception as e:  # noqa: BLE001  (daily limit etc.: logged, template shown, never dropped)
                rec = {"attempts": [], "fallback": True, "api_failed": True,
                       "api_errors": [f"{type(e).__name__}: {str(e)[:300]}"],
                       "final_text": fallback_text(fs, p), "final_source": "template fallback"}
            passed = [a for a in rec["attempts"] if a["validator"]["passed"]]
            from rwh_proto.genai.validator import validate
            v = passed[0]["validator"] if passed else validate(rec["final_text"], fs)
            out.append({"model": m, "model_id": gcfg["models"][m]["id"], "persona": p, "text": rec["final_text"],
                        "source": rec["final_source"], "fallback": int(rec["fallback"]), "api_failed": int(rec["api_failed"]),
                        "matched": sorted(set(v["matched"]), key=len, reverse=True),
                        "record": dict(rec, strategy=strat, fact_sheet=fs)})
    return out


def chat_settings() -> dict:
    gcfg = yaml.safe_load((ROOT / "configs" / "genai.yaml").read_text(encoding="utf-8"))
    return gcfg["chat"]


def chat_answer(run: dict, history: list[dict], question: str, model: str) -> dict:
    """One checked chat answer about a finished run (rwh_proto.genai.chat); the record keeps every attempt."""
    from rwh_proto.genai.chat import answer
    gcfg = yaml.safe_load((ROOT / "configs" / "genai.yaml").read_text(encoding="utf-8"))
    fs = fact_sheet_for_run(run)
    gen = dict(temperature=gcfg["temperature"], max_output_tokens=gcfg["max_output_tokens"],
               seconds_between_calls=gcfg["seconds_between_calls"],
               rate_limit_backoff_seconds=gcfg["rate_limit_backoff_seconds"][:1])     # keep the page responsive
    rec = answer(fs, history[-2 * gcfg["chat"]["history_turns"]:], question, gcfg["models"][model], gen,
                 gcfg["chat"]["word_budget"])
    rec["fact_sheet_allowed_numbers"] = fs["allowed_numbers"]
    return {"model": model, "model_id": gcfg["models"][model]["id"], "text": rec["final_text"], "source": rec["final_source"],
            "fallback": int(rec["fallback"]), "api_failed": int(rec["api_failed"]), "matched": rec["matched"], "record": rec}


def start_explain(db_path, job_id: int, background: bool = True) -> None:
    if background:
        threading.Thread(target=_explain_work, args=(db_path, job_id), daemon=True, name=f"explain-{job_id}").start()
    else:
        _explain_work(db_path, job_id)


def _explain_work(db_path, job_id: int) -> None:
    """One text per model and persona, saved as soon as it is ready, so a slow or rate-limited model never blocks
    the page; a failed call falls back to the template inside explain() and is logged, never dropped."""
    db = connect(db_path)
    try:
        job = db.execute("SELECT * FROM explain_jobs WHERE id = ?", (job_id,)).fetchone()
        row = db.execute("SELECT * FROM runs WHERE id = ?", (job["run_id"],)).fetchone()
        run = {k: (json.loads(row[k]) if k in ("site_snapshot", "settings", "results") else row[k]) for k in row.keys()}
        models, personas = json.loads(job["models"]), json.loads(job["personas"])
        cells = [(m, p) for m in models for p in personas]
        db.execute("UPDATE explain_jobs SET status = 'running' WHERE id = ?", (job_id,))
        db.commit()
        fallbacks = 0
        for k, (m, p) in enumerate(cells):
            db.execute("UPDATE explain_jobs SET progress = ?, message = ? WHERE id = ?",
                       (k / len(cells), f"writing text {k + 1} of {len(cells)} ({m}, {p})", job_id))
            db.commit()
            r = explain(run, [m], [p])[0]
            fallbacks += r["fallback"]
            db.execute("INSERT INTO explanations (run_id, user_id, batch, model, model_id, persona, text, source, fallback, "
                       "api_failed, matched, record, created) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (run["id"], job["user_id"], job["created"], r["model"], r["model_id"], r["persona"], r["text"],
                        r["source"], r["fallback"], r["api_failed"], json.dumps(r["matched"]), json.dumps(r["record"]), now()))
            db.commit()
        msg = (f"{len(cells)} texts written; {fallbacks} used the template because the model's text failed the number "
               "check twice or the model could not be reached" if fallbacks else
               f"{len(cells)} texts written; all passed the number check")
        db.execute("UPDATE explain_jobs SET status = 'done', progress = 1, message = ?, finished = ? WHERE id = ?",
                   (msg, now(), job_id))
        db.execute("INSERT INTO audit (user_id, action, detail, ip, at) VALUES (?, 'explain', ?, 'server', ?)",
                   (job["user_id"], f"run {run['id']}: models {','.join(models)}; {msg}", now()))
        db.commit()
    except Exception as e:  # noqa: BLE001
        db.execute("UPDATE explain_jobs SET status = 'failed', message = ?, finished = ? WHERE id = ?",
                   (f"{type(e).__name__}: {e}"[:300], now(), job_id))
        db.commit()
        traceback.print_exc()
    finally:
        db.close()


def model_choices() -> dict:
    gcfg = yaml.safe_load((ROOT / "configs" / "genai.yaml").read_text(encoding="utf-8"))
    note = {"M1": "recommended: best in the O3 tests", "M2": "large open model", "M3": "small open model"}
    return {m: {"id": d["id"], "note": note.get(m, "")} for m, d in gcfg["models"].items()}


def tank_layout_svg(chromosome: list[int], roofs: dict, vol_table: list[float]) -> str:
    """Server-drawn layout of a design (roofs above, tank sites below, pipe lengths on the lines)."""
    from html import escape
    N, M = len(roofs["area"]), len(roofs["dist"][0])
    c = [chromosome[2 * i] for i in range(N)]
    t = [chromosome[2 * i + 1] - 1 for i in range(N)]
    v = chromosome[2 * N:]
    built = [any(c[i] == 1 and t[i] == j for i in range(N)) for j in range(M)]
    W = max(760, 90 * N)
    rx = [50 + i * (W - 100) / max(1, N - 1) for i in range(N)]
    tx = [W * (0.2 + 0.6 * (0.5 if M == 1 else j / (M - 1))) for j in range(M)]
    s = [f'<svg viewBox="0 0 {W} 300" width="100%" role="img" aria-label="Site layout of the design">']
    for i in range(N):
        if c[i] == 1:
            j = t[i]
            s.append(f'<line x1="{rx[i]}" y1="70" x2="{tx[j]}" y2="215" stroke="#534AB7" stroke-width="2"/>')
            s.append(f'<text x="{(rx[i] + tx[j]) / 2}" y="145" font-size="11" text-anchor="middle" fill="#3C3489" '
                     f'paint-order="stroke" stroke="#fff" stroke-width="3">{roofs["dist"][i][j]:g} m</text>')
    for i in range(N):
        on = c[i] == 1
        s.append(f'<rect x="{rx[i] - 36}" y="20" width="72" height="50" rx="5" fill="{"#EEEDFE" if on else "#F1EFE8"}" '
                 f'stroke="{"#534AB7" if on else "#888780"}" {"" if on else "stroke-dasharray=\"4 3\""}/>')
        s.append(f'<text x="{rx[i]}" y="42" font-size="13" text-anchor="middle">{escape(roofs["roof_ids"][i])}</text>'
                 f'<text x="{rx[i]}" y="60" font-size="11" text-anchor="middle" fill="#5F5E5A">{roofs["area"][i]:,.0f} m²</text>')
    for j in range(M):
        b = built[j]
        s.append(f'<rect x="{tx[j] - 60}" y="215" width="120" height="60" rx="6" fill="{"#E1F5EE" if b else "#F1EFE8"}" '
                 f'stroke="{"#0F6E56" if b else "#888780"}" {"" if b else "stroke-dasharray=\"4 3\""}/>')
        s.append(f'<text x="{tx[j]}" y="240" font-size="14" text-anchor="middle">{escape(roofs["tank_ids"][j])}</text>'
                 f'<text x="{tx[j]}" y="262" font-size="12" text-anchor="middle" fill="#5F5E5A">'
                 f'{f"{vol_table[v[j]]:g} m³" if b else "not built"}</text>')
    s.append("</svg>")
    return "".join(s)


# ---------------- design visualisation (after optimisation) ----------------

def design_visual(run: dict) -> dict:
    """Day-by-day water balance of a finished run's best design, for the interactive site picture.

    Every number is recomputed by the engine (`rwh_proto.fitness.simulate`) from the run's own site
    snapshot, settings and rainfall; the page only draws and sums them. The picture is a schematic:
    the site has no coordinates, only the roof-to-tank distance table (assumed layout).
    """
    import datetime as dt
    from rwh_proto.chromosome import decode
    from rwh_proto.fitness import simulate
    snap, settings = run["site_snapshot"], run["settings"]
    site, cat, rain, label = engine_inputs(snap, settings)
    x = np.array(run["results"]["best"]["chromosome"], float)
    d = decode(x, site.n_roofs, site.n_tanks)
    r = simulate(x, site, cat, rain)
    N, M, T = site.n_roofs, site.n_tanks, len(rain)
    if settings["rainfall"]["source"] == "jps2024":
        import pandas as pd
        dates = pd.read_csv(ROOT / "data" / "clean" / "rain_daily_2024.csv")["date"].astype(str).tolist()
    else:
        dates = [(dt.date(2024, 1, 1) + dt.timedelta(days=k)).isoformat() for k in range(T)]
    rnd = lambda a: [round(float(v), 3) for v in a]
    roofs = []
    for i in range(N):
        on = bool(d.c[i] == 1)
        j = int(d.t[i]) if on else int(np.argmin(site.dist[i]))          # unconnected roofs sit near their closest site
        roofs.append({"id": site.roof_ids[i], "area": float(site.roof_area[i]), "connected": on, "tank": j,
                      "dist_m": float(site.dist[i, j])})
    tanks = []
    for j in range(M):
        tanks.append({"id": site.tank_ids[j], "built": bool(r.area[j] > 0), "volume": float(r.volume[j]),
                      "area": float(r.area[j]), "demand_m3d": round(float(r.demand[0, j]), 3) if T else 0.0,
                      "inflow": rnd(r.inflow[:, j]), "supply": rnd(r.supply[:, j]),
                      "overflow": rnd(r.overflow[:, j]), "storage": rnd(r.storage[:, j])})
    return {"dates": dates[:T], "rain": rnd(rain), "rain_label": label, "first_flush_mm": site.first_flush_mm,
            "demand_m3d": site.demand_m3d, "roofs": roofs, "tanks": tanks, "dist_table": site.dist.tolist(),
            "balance_error": r.max_balance_error,
            "note": "Schematic, not to scale: the site has no coordinates, only the roof-to-tank distance table "
                    "(assumed layout). Prices illustrative."}
