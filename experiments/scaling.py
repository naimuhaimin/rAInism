"""Scaling test (P5): the GA with the settings tuned on the 8-roof case study, run UNCHANGED on sites with other
numbers of roofs. No retuning, no engine changes.

    python -m experiments scaling [--quick] [--workers N] [--resume runs/<id>] [--config configs/scaling.yaml]

Part A (exact): N = 2..6 roofs, M = 2 tank sites, true optimum by exhaustive search; targets at fractions of the
maximum achievable supply. Part B (larger): N = 4, 8 (case study, unchanged), 12, 16, M = 3; target = the case
study's knee share of demand x the site's demand; arm B1 = tuned generations, arm B2 = b2_generations; gaps are to
the BEST KNOWN cost (lowest feasible over B1 and B2), never called an optimum.

Generated sites (all but the 8-roof case study) are ASSUMED TEST SITES: roof areas and distances drawn uniformly
from the case study's min-max ranges with seed = site_seed + 1000N + 10M + replicate; runoff, first flush, prices,
catalogue and JPS 2024 rainfall identical to the case study; demand per roof area (CLAUDE.md Resolved question 7).
Behaviour copied from OLD-RESEARCH experiments/scaling.py."""
from __future__ import annotations

import argparse
import copy
import math
import multiprocessing as mp
import shutil
import time
from pathlib import Path

import numpy as np
import yaml

from rwh_proto.exhaustive import count_designs, enumerate_all, exact_min_cost
from rwh_proto.ga import Evaluator, run_ga
from rwh_proto.inputs import load_site_csv

from . import ROOT
from . import config as C
from .core import fnum
from .figures import ORANGE, PURPLE, plt, save_fig, tidy
from .latex import esc, md_table, mpct, mrm, n0, table
from .runfolder import RunFolder, git_state, now
from .stats import kruskal

FOOTNOTE = "Assumed test sites (except the 8-roof case study); illustrative prices; real JPS 2024 rainfall (one year)."
KEYS = ["part", "arm", "n", "m", "rep", "target", "seed"]
FIELDS = KEYS + ["feasible", "cost", "supply", "generations", "generations_run", "evaluations", "distinct_designs",
                 "last_improvement", "improving_at_end", "runtime_s", "chromosome"]
SITE_FIELDS = ["part", "n", "m", "rep", "kind", "site_seed", "csv", "total_area_m2", "demand_m3d", "designs", "status"]
TARGET_FIELDS = ["part", "n", "m", "rep", "fraction", "target", "max_supply", "exact_cost", "status"]


# ---------------- config ----------------

def load(path, quick: bool = False) -> dict:
    path = Path(path) if Path(path).is_absolute() else ROOT / path
    sc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if quick:
        sc = C.deep_merge(sc, sc.get("quick") or {})
    sc["_quick"] = bool(quick)
    base = C.load(ROOT / sc["base_config"])
    tuned_dir = ROOT / sc["tuned_run"]
    rf = RunFolder.open(tuned_dir)
    rows = rf.read_raw("e3_settings")
    if not rows:
        raise C.ConfigError(f"tuned run {tuned_dir} has no raw/e3_settings.csv")
    conv = {"pop_size": int, "generations": int, "p_crossover": float, "p_mutation": float}
    tuned = {r["param"]: conv.get(r["param"], str)(r["value"]) for r in rows}
    if quick:
        tuned["generations"] = int(sc["generations"])
    knee = rf.read_raw("kn_knee")[0]
    if sc["demand_rule"] not in ("per_roof_area", "fixed"):
        raise C.ConfigError("demand_rule must be per_roof_area or fixed")
    sc.update(_base=base, _tuned=tuned, _share_of_demand=float(knee["share_of_demand"]))
    return sc


# ---------------- sites ----------------

def demand_factor(sc, area_total: float) -> float:
    if sc["demand_rule"] == "fixed":
        return 1.0
    return float(area_total / C.build_site(sc["_base"]).roof_area.sum())


def site_from_csv(base: dict, csv_path, factor: float):
    d = base["data"]
    return load_site_csv(csv_path, demand_m3d=C.demand_m3d(base) * factor, runoff=float(d["runoff"]),
                         first_flush_mm=float(d["first_flush_mm"]), budget_rm=float(d["budget_rm"]))


def write_site_csv(path: Path, areas, dist, note: str) -> None:
    m = dist.shape[1]
    lines = [f"# {note}", "roof_id,area_m2," + ",".join(f"d_T{j + 1}_m" for j in range(m))]
    lines += [f"R{i + 1},{a:.0f}," + ",".join(f"{v:.0f}" for v in dist[i]) for i, a in enumerate(areas)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def make_site(sc, rf, part, n, m, rep) -> dict:
    base = sc["_base"]
    case = C.build_site(base)
    sdir = rf.path / "sites"
    sdir.mkdir(exist_ok=True)
    if n == sc["case_study_roofs"] and m == case.n_tanks and rep == 0:
        dst = sdir / f"case_study_{n}x{m}.csv"
        shutil.copyfile(ROOT / base["data"]["site_csv"], dst)
        kind, seed = "case study (unchanged)", ""
    else:
        seed = int(sc["site_seed"] + 1000 * n + 10 * m + rep)
        rng = np.random.default_rng(seed)
        areas = np.rint(rng.uniform(case.roof_area.min(), case.roof_area.max(), size=n))
        dist = np.rint(rng.uniform(case.dist.min(), case.dist.max(), size=(n, m)))
        dst = sdir / f"{part}_N{n}_M{m}_rep{rep}.csv"
        write_site_csv(dst, areas, dist, f"ASSUMED TEST SITE, generated with seed {seed} (scaling test)")
        kind = "assumed test site"
    tmp = load_site_csv(dst, demand_m3d=1.0)
    factor = demand_factor(sc, float(tmp.roof_area.sum()))
    site = site_from_csv(base, dst, factor)
    return dict(part=part, n=n, m=m, rep=rep, kind=kind, site_seed=seed, path=dst, factor=factor, site=site,
                csv=str(dst.relative_to(rf.path)).replace("\\", "/"))


# ---------------- jobs ----------------
_W: dict = {}


def _init_worker(base: dict) -> None:
    _W.clear()
    _W.update(base=base, cat=C.build_catalogue(base), rain=C.build_rain(base))


def run_job(job: dict) -> dict:
    site = site_from_csv(_W["base"], job["csv"], job["factor"])
    ev = Evaluator(site, _W["cat"], _W["rain"])          # fresh cache per run, so runtime is honest
    gcfg = C.ga_config(_W["base"], job["ga"])
    t0 = time.perf_counter()
    r = run_ga(float(job["target"]), ev, gcfg, seed=int(job["seed"]))
    dt = time.perf_counter() - t0
    best = np.array([c if v == 0 else np.inf for v, c in r.history])
    imp = [g for g in range(1, len(best)) if best[g] < best[g - 1] - 1e-9]
    last, G = (imp[-1] if imp else 0), r.generations_run
    out = dict(job["key"])
    out.update(feasible=str(bool(r.feasible)), cost=fnum(r.cost) if r.feasible else "nan", supply=fnum(r.supply),
               generations=str(gcfg.generations), generations_run=str(G), evaluations=str(r.evaluations),
               distinct_designs=str(r.distinct_designs), last_improvement=str(last),
               improving_at_end=str(last > G - math.ceil(0.1 * G)), runtime_s=f"{dt:.3f}",
               chromosome=" ".join(str(int(g)) for g in r.best))
    return out


def run_jobs(rf, sc, jobs, workers) -> list[dict]:
    def key(d):
        return tuple(str(d[k]) for k in KEYS)
    done = {key(r): r for r in rf.read_raw("scaling")}
    todo = [j for j in jobs if key(j["key"]) not in done]
    if done:
        rf.log(f"  {len(jobs) - len(todo)} of {len(jobs)} runs already in raw/, skipped")
    if todo:
        if workers <= 1:
            _init_worker(sc["_base"])
            it, pool = (run_job(j) for j in todo), None
        else:
            pool = mp.get_context("spawn").Pool(workers, initializer=_init_worker, initargs=(sc["_base"],))
            it = pool.imap(run_job, todo, chunksize=1)
        try:
            for i, row in enumerate(it, 1):
                rf.append_raw("scaling", FIELDS, row)
                done[key(row)] = row
                if i % max(1, len(todo) // 10) == 0 or i == len(todo):
                    rf.log(f"  {i}/{len(todo)} runs")
        finally:
            if pool is not None:
                pool.close()
                pool.join()
    rows = [done[key(j["key"])] for j in jobs]
    rf.write_raw("scaling", FIELDS, rows)
    return rows


def _job(part, arm, s, target, seed, ga):
    k = dict(part=part, arm=arm, n=s["n"], m=s["m"], rep=s["rep"], target=fnum(target), seed=seed)
    return dict(key={kk: str(v) for kk, v in k.items()}, csv=str(s["path"]), factor=s["factor"], target=target,
                seed=seed, ga=ga)


def run(sc, rf, workers: int = 1) -> None:
    tuned = sc["_tuned"]
    ga_b1, ga_b2 = dict(tuned), dict(tuned, generations=int(sc["part_b"]["b2_generations"]))
    rf.log(f"tuned settings from {sc['tuned_run']}: {C.config_text(tuned)}")
    cat, rain = C.build_catalogue(sc["_base"]), C.build_rain(sc["_base"])
    sites, targets, jobs = [], [], []
    pa = sc["part_a"]
    for n in pa["roofs"]:
        for rep in range(sc["sites_per_n"]):
            s = make_site(sc, rf, "A", n, pa["tanks"], rep)
            designs = count_designs(n, pa["tanks"], cat.n_levels)
            row = {k: s[k] for k in ("part", "n", "m", "rep", "kind", "site_seed", "csv")}
            row.update(total_area_m2=fnum(s["site"].roof_area.sum()), demand_m3d=fnum(s["site"].demand_m3d),
                       designs=designs)
            rf.log(f"  Part A N={n} M={pa['tanks']} rep {rep}: {designs:,} designs")
            if designs > pa["max_designs"]:
                sites.append(dict(row, status="skipped: too many designs"))
                continue
            t0 = time.perf_counter()
            all_cs = enumerate_all(Evaluator(s["site"], cat, rain))
            dt = time.perf_counter() - t0
            rf.log(f"    enumerated in {dt:.1f} s")
            sites.append(dict(row, status=f"enumerated in {dt:.1f} s"))
            smax = float(all_cs[:, 1].max())
            for fr in pa["target_fractions"]:
                T = float(np.round(fr * smax, 1))
                targets.append(dict(part="A", n=n, m=pa["tanks"], rep=rep, fraction=fnum(fr), target=fnum(T),
                                    max_supply=fnum(smax), exact_cost=fnum(exact_min_cost(all_cs, T, s["site"].budget_rm)),
                                    status="ok"))
                jobs += [_job("A", "tuned", s, T, seed, ga_b1) for seed in pa["seeds"]]
    pb = sc["part_b"]
    for n in pb["roofs"]:
        for rep in range(sc["sites_per_n"]):
            s = make_site(sc, rf, "B", n, pb["tanks"], rep)
            site = s["site"]
            T = float(np.round(sc["_share_of_demand"] * site.demand_m3d * 365, 1))
            x = np.concatenate([np.column_stack([np.ones(n), np.argmin(site.dist, axis=1) + 1]).ravel(),
                                np.full(pb["tanks"], cat.n_levels - 1)])
            _, smax = Evaluator(site, cat, rain)(x)
            ok = smax >= T
            row = {k: s[k] for k in ("part", "n", "m", "rep", "kind", "site_seed", "csv")}
            row.update(total_area_m2=fnum(site.roof_area.sum()), demand_m3d=fnum(site.demand_m3d), designs="",
                       status="ok" if ok else "skipped: target not reachable")
            sites.append(row)
            rf.log(f"  Part B N={n} M={pb['tanks']} rep {rep} ({s['kind']}): target {T:,.0f} m3/yr; all roofs + "
                   f"largest tanks supply {smax:,.0f} -> {'feasible' if ok else 'INFEASIBLE, skipped'}")
            targets.append(dict(part="B", n=n, m=pb["tanks"], rep=rep, fraction=fnum(sc["_share_of_demand"]),
                                target=fnum(T), max_supply=fnum(smax), exact_cost="", status="ok" if ok else "infeasible"))
            if ok:
                for arm, ga in (("B1", ga_b1), ("B2", ga_b2)):
                    jobs += [_job("B", arm, s, T, seed, ga) for seed in pb["seeds"]]
    rf.write_raw("sites", SITE_FIELDS, sites)
    rf.write_raw("targets", TARGET_FIELDS, targets)
    rf.log(f"{len(jobs)} GA runs to do")
    run_jobs(rf, sc, jobs, workers)


# ---------------- report ----------------

def _f(x):
    return float(x) if x not in ("", "nan", None) else float("nan")


def _gap(c, ref):
    return 100 * (c - ref) / ref if np.isfinite(c) and np.isfinite(ref) else float("nan")


def report(sc, rf) -> str:
    rows, targets, sites = rf.read_raw("scaling"), rf.read_raw("targets"), rf.read_raw("sites")
    a_rows, a_gaps, a_hits = [], {}, {}
    for t in [t for t in targets if t["part"] == "A"]:
        rs = [r for r in rows if r["part"] == "A" and r["n"] == t["n"] and r["rep"] == t["rep"] and r["target"] == t["target"]]
        if not rs:
            continue
        ex = _f(t["exact_cost"])
        c = np.array([_f(r["cost"]) if r["feasible"] == "True" else np.nan for r in rs])
        hits = int(np.sum(np.abs(c - ex) < 1e-6))
        g = np.array([_gap(v, ex) for v in c])
        fin = g[np.isfinite(g)]
        n = int(t["n"])
        a_gaps.setdefault(n, []).extend(fin.tolist())
        h = a_hits.setdefault(n, [0, 0])
        h[0] += hits
        h[1] += len(rs)
        designs = next(s["designs"] for s in sites if s["part"] == "A" and s["n"] == t["n"] and s["rep"] == t["rep"])
        a_rows.append([str(n), f"{int(designs):,}", f"{_f(t['target']):,.0f} ({100 * _f(t['fraction']):.0f}%)",
                       mrm(ex), f"{hits}/{len(rs)}", f"{np.median(fin):.2f}" if len(fin) else "--",
                       f"{fin.max():.2f}" if len(fin) else "--", f"{int(np.sum(np.isfinite(c)))}/{len(rs)}",
                       n0(float(np.median([int(r['evaluations']) for r in rs])))])
    a_head = ["N", "Designs", "Target m3/yr (share of max)", "Exact optimum", "Exact hits", "Median gap %",
              "Worst gap %", "Feasible", "Evals/run"]
    b_rows, b_stats = [], {}
    b_targets = [t for t in targets if t["part"] == "B"]
    for t in b_targets:
        n, m = int(t["n"]), int(t["m"])
        if t["status"] != "ok":
            b_rows.append([str(n), str(2 * n + m), "--", "target not reachable", "", "", "", "", "", "", ""])
            continue
        rs_all = [r for r in rows if r["part"] == "B" and r["n"] == t["n"] and r["rep"] == t["rep"]]
        feas = [_f(r["cost"]) for r in rs_all if r["feasible"] == "True"]
        bk = min(feas) if feas else float("nan")
        for arm in ("B1", "B2"):
            rs = [r for r in rs_all if r["arm"] == arm]
            c = np.array([_f(r["cost"]) if r["feasible"] == "True" else np.nan for r in rs])
            f = c[np.isfinite(c)]
            g = np.array([_gap(v, bk) for v in f])
            still = sum(r["improving_at_end"] == "True" for r in rs)
            b_stats[(n, int(t["rep"]), arm)] = dict(gaps=g, last=[int(r["last_improvement"]) for r in rs],
                                                    gens=int(rs[0]["generations"]) if rs else 0,
                                                    runtime=[_f(r["runtime_s"]) for r in rs], bk=bk)
            b_rows.append([str(n), str(2 * n + m), f"{arm} ({rs[0]['generations'] if rs else '?'} gens)",
                           mrm(np.median(f)) if len(f) else "--", mrm(f.max()) if len(f) else "--",
                           mrm(f.min()) if len(f) else "--",
                           mrm(np.percentile(f, 75) - np.percentile(f, 25)) if len(f) else "--", f"{len(f)}/{len(rs)}",
                           f"{np.median(g):.2f}" if len(g) else "--", f"{still}/{len(rs)}",
                           f"{np.median([_f(r['runtime_s']) for r in rs]):.1f}"])
    b_head = ["N", "Genes", "Arm", "Median cost", "Worst cost", "Best cost", "IQR", "Feasible",
              "Median gap % to best known", "Still improving at end", "Median s/run"]
    tdir = rf.path / "tables"
    tdir.mkdir(exist_ok=True)
    for name, head, body, cap in (
            ("part_a", a_head, a_rows, "Scaling Part A: tuned GA against the true optimum (exhaustive search), M = 2 tank sites."),
            ("part_b", b_head, b_rows, "Scaling Part B: tuned GA on larger sites, M = 3 tank sites; gap to the best known "
                                       "cost (lowest feasible over arms B1 and B2), not a proven optimum.")):
        (tdir / f"{name}.md").write_text(f"{cap}\n\n{md_table(head, body)}\n\n*{FOOTNOTE}*\n", encoding="utf-8")
        table(rf.tex / f"scaling_{name}.tex", [esc(h) for h in head],
              [[esc(c).replace("RM", "RM") for c in r] for r in body], caption=esc(cap) + " " + esc(FOOTNOTE),
              label=f"tab:scaling-{name.replace('_', '-')}")
    kw_a = kruskal([a_gaps[n] for n in sorted(a_gaps)]) if len(a_gaps) > 1 else None
    b1 = {}
    for (n, rep, arm), st in b_stats.items():
        if arm == "B1":
            b1.setdefault(n, []).extend(st["gaps"].tolist())
    kw_b = kruskal([b1[n] for n in sorted(b1)]) if len(b1) > 1 else None
    short = "assumed test sites (except the 8-roof case study); JPS 2024 rainfall"
    nseeds_a, nseeds_b = len(sc["part_a"]["seeds"]), len(sc["part_b"]["seeds"])
    if a_hits:
        fig, ax = plt.subplots(figsize=(6.5, 3.8))
        ns = sorted(a_hits)
        ax.plot(ns, [100 * a_hits[n][0] / a_hits[n][1] for n in ns], "-o", color=PURPLE)
        ax.set_ylim(0, 105)
        ax.set_xticks(ns)
        ax.set_xlabel("Number of roofs N (M = 2 tank sites)")
        ax.set_ylabel("Runs reaching the exact optimum (%)")
        ax.set_title(f"Part A: exact-hit rate vs N, n = {a_hits[ns[0]][1]} runs per N\n({short})", fontsize=8)
        tidy(ax)
        fig.tight_layout()
        save_fig(fig, rf.fig, "scaling_hit_rate")
    if b_stats:
        fig, ax = plt.subplots(figsize=(6.5, 3.8))
        for arm, col, off in (("B1", PURPLE, -0.15), ("B2", ORANGE, 0.15)):
            ns = sorted({k[0] for k in b_stats if k[2] == arm})
            gs = [np.concatenate([b_stats[k]["gaps"] for k in b_stats if k[0] == n and k[2] == arm]) for n in ns]
            med = [np.median(g) for g in gs]
            gen = next(b_stats[k]["gens"] for k in b_stats if k[2] == arm)
            ax.errorbar(np.array(ns) + off, med, yerr=[np.subtract(med, [g.min() for g in gs]),
                                                       np.subtract([g.max() for g in gs], med)],
                        fmt="o-", color=col, capsize=3, label=f"{arm} ({gen} generations)")
        ax.set_xlabel("Number of roofs N (M = 3 tank sites)")
        ax.set_ylabel("Gap to best known cost (%)")
        ax.set_title(f"Part B: median gap (bars = min-max), n = {nseeds_b} runs per arm\n({short})", fontsize=8)
        ax.legend(frameon=False, fontsize=8)
        tidy(ax)
        fig.tight_layout()
        save_fig(fig, rf.fig, "scaling_gap")
        fig, ax = plt.subplots(figsize=(6.5, 3.8))
        for arm, col, off in (("B1", PURPLE, -0.15), ("B2", ORANGE, 0.15)):
            ns = sorted({k[0] for k in b_stats if k[2] == arm})
            vals = [sum((b_stats[k]["last"] for k in b_stats if k[0] == n and k[2] == arm), []) for n in ns]
            med = [np.median(v) for v in vals]
            ax.errorbar(np.array(ns) + off, med, yerr=[np.subtract(med, [min(v) for v in vals]),
                                                       np.subtract([max(v) for v in vals], med)],
                        fmt="o-", color=col, capsize=3, label=arm)
            ax.axhline(next(b_stats[k]["gens"] for k in b_stats if k[2] == arm), color=col, ls=":", lw=1)
        ax.set_xlabel("Number of roofs N (M = 3 tank sites)")
        ax.set_ylabel("Generation of last improvement")
        ax.set_title(f"Part B: last improving generation (dotted = limit), n = {nseeds_b} runs per arm\n({short})",
                     fontsize=8)
        ax.legend(frameon=False, fontsize=8)
        tidy(ax)
        fig.tight_layout()
        save_fig(fig, rf.fig, "scaling_last_improvement")
    pts = []
    for n in sorted(a_hits):
        h, tot = a_hits[n]
        g = np.array(a_gaps[n])
        pts.append(f"Part A, N = {n}: exact optimum found in {h}/{tot} runs ({100 * h / tot:.0f}%); worst gap "
                   f"{g.max():.2f}%." if len(g) else f"Part A, N = {n}: no feasible run.")
    for k, st in sorted(b_stats.items()):
        n, rep, arm = k
        g = st["gaps"]
        pts.append(f"Part B, N = {n}, {arm} ({st['gens']} generations): median gap to best known {np.median(g):.2f}%, "
                   f"worst {g.max():.2f}%; median runtime {np.median(st['runtime']):.1f} s per run." if len(g)
                   else f"Part B, N = {n}, {arm}: no feasible run.")
    for t in b_targets:
        if t["status"] != "ok":
            pts.append(f"Part B, N = {t['n']}: target {_f(t['target']):,.0f} m3/yr NOT reachable even with every roof "
                       f"connected to the largest tanks ({_f(t['max_supply']):,.0f} m3/yr); site skipped.")
    for name, kw in (("Part A gaps across N", kw_a), ("Part B arm B1 gaps across N", kw_b)):
        pts.append(f"Kruskal-Wallis on {name}: " + (f"H = {kw['H']:.2f}, df = {kw['df']}, p = {kw['p']:.3f}, "
                                                     f"epsilon^2 = {kw['eps2']:.3f}." if kw else "not enough groups."))
    pts.append(f"Only {sc['sites_per_n']} generated site per N, so the results may not generalise to other layouts of "
               "the same size. Settings tuned on the 8-roof case study were used unchanged (no retuning).")
    old = _old_summary(sc)
    head = "QUICK SMOKE TEST: not a result.\n\n" if sc["_quick"] else ""
    md = (f"# Scaling test: summary\n\n{head}Run `{rf.path.name}`; tuned settings from `{sc['tuned_run']}` "
          f"({C.config_text(sc['_tuned'])}). {FOOTNOTE}\n\n" + "\n".join(f"- {p}" for p in pts) + "\n")
    (rf.path / "summary.md").write_text(md, encoding="utf-8")
    report_md = [md, "## Part A", (tdir / "part_a.md").read_text(encoding="utf-8"),
                 f"![Part A hit rate, n = {nseeds_a * len(sc['part_a']['target_fractions'])} runs per N](fig/scaling_hit_rate.png)",
                 "## Part B", (tdir / "part_b.md").read_text(encoding="utf-8"),
                 f"![Part B gap, n = {nseeds_b} runs per arm](fig/scaling_gap.png)",
                 "![Part B last improvement](fig/scaling_last_improvement.png)",
                 "## Findings"] + [f"- {p}" for p in pts[:3]] + [
                 "## Regression comparison with OLD-RESEARCH `results/scaling/summary.md`",
                 old or "Old summary not available."]
    (rf.path / "REPORT.md").write_text("\n\n".join(report_md) + "\n", encoding="utf-8")
    return md


def _old_summary(sc) -> str:
    p = Path(sc.get("regression", {}).get("old_summary", ""))
    if not p.exists():
        return ""
    old_lines = [ln[2:] for ln in p.read_text(encoding="utf-8").splitlines() if ln.startswith("- Part")]
    return ("Old run, as written in its summary (read-only, compared line by line with the new summary above; RNG, "
            "code and tuned settings differ):\n\n" + "\n".join(f"- OLD: {ln}" for ln in old_lines))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m experiments scaling")
    p.add_argument("--config", default=str(ROOT / "configs" / "scaling.yaml"))
    p.add_argument("--quick", action="store_true")
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--resume", metavar="RUN_DIR")
    p.add_argument("--runs-dir", default=str(ROOT / "runs"))
    a = p.parse_args(argv)
    try:
        if a.resume:
            rf = RunFolder.open(a.resume)
            saved = yaml.safe_load((rf.path / "scaling.yaml").read_text(encoding="utf-8"))
            sc = load(a.config, quick=saved.get("_quick", False))
            rf.log(f"resuming {rf.path.name}")
        else:
            sc = load(a.config, quick=a.quick)
            commit, dirty = git_state()
            if not a.quick and dirty:
                print("error: refusing a full scaling run with a dirty git tree", flush=True)
                return 2
            cfg = copy.deepcopy(sc["_base"])
            cfg["_quick"] = a.quick
            rf = RunFolder.create(Path(a.runs_dir), cfg, label="scaling", latest_name="latest_scaling")
            rf.update_meta(experiments=["scaling"])
            keep = {k: v for k, v in sc.items() if not k.startswith("_") or k in ("_quick", "_tuned", "_share_of_demand")}
            (rf.path / "scaling.yaml").write_text(yaml.safe_dump(keep, sort_keys=False), encoding="utf-8")
            rf.log(f"new scaling run {rf.path.name}; commit {commit}{' (dirty)' if dirty else ''}")
    except (C.ConfigError, FileNotFoundError) as e:
        print(f"error: {e}")
        return 2
    t0 = time.time()
    run(sc, rf, max(1, a.workers))
    md = report(sc, rf)
    rf.update_meta(end_time=now())
    rf.log(f"finished in {time.time() - t0:.1f}s -> {rf.path}")
    print("\n" + md)
    if not sc["_quick"]:
        out = ROOT / "results" / "scaling"
        out.mkdir(parents=True, exist_ok=True)
        for src in [*(rf.path / "tables").glob("*"), *rf.tex.glob("scaling_*.tex"), *rf.fig.glob("*"),
                    rf.path / "summary.md", rf.path / "REPORT.md"]:
            shutil.copyfile(src, out / src.name)
        (out / "SOURCE_RUN.txt").write_text(rf.path.name + "\n", encoding="utf-8")
    return 0
