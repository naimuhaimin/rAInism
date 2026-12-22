"""e1 (D5): tuned GA vs exhaustive search on a site small enough to enumerate every design (first n roofs and
m tank sites of the case study, full case-study demand). Targets = fractions of the maximum achievable supply,
rounded to 10 m3/yr (OLD-RESEARCH). Reports exact hits, gaps and the evaluations each GA run used next to the
enumeration size: success shows the GA CAN find the optimum, not that it is faster."""
from __future__ import annotations

import numpy as np

from rwh_proto.exhaustive import count_designs, enumerate_all, exact_min_cost

from . import config as C
from . import settings as S
from .core import costs, fnum, median_of, run_jobs
from .figures import PURPLE, plt, save_fig, tidy
from .latex import esc, md_table, mpct, mrm, n0, pct, rm, table, thousands
from .regression import compare_rows, old_numbers, old_run_id

TITLE = "Validation vs exhaustive search (tuned configuration)"
RAW = "e1"
KEYS = ["site", "target", "seed"]
EXACT_FIELDS = ["site", "target", "exact_cost", "n_designs", "formula_count", "max_supply"]


def targets(e1, smax):
    tf = e1["target_fractions"]
    return [float(t) for t in np.round(np.linspace(tf["start"], tf["stop"], tf["num"]) * smax, -1)]


def run(ctx) -> None:
    cfg, e1 = ctx.cfg, ctx.cfg["e1"]
    s = S.write(ctx, "e1")
    exact, jobs = [], []
    for n, m in e1["sites"]:
        ev = C.build_evaluator(cfg, (n, m))
        all_cs = enumerate_all(ev)
        formula = count_designs(n, m, ev.cat.n_levels)
        if formula != len(all_cs):
            raise RuntimeError(f"design count formula {formula} != enumeration {len(all_cs)}")
        smax = float(all_cs[:, 1].max())
        ctx.log(f"  site {n}x{m}: {len(all_cs):,} distinct designs (formula agrees), max supply {smax:,.0f} m3/yr")
        for T in targets(e1, smax):
            exact.append(dict(site=f"{n}x{m}", target=fnum(T),
                              exact_cost=fnum(exact_min_cost(all_cs, T, ev.site.budget_rm)),
                              n_designs=len(all_cs), formula_count=formula, max_supply=fnum(smax)))
            for sd in e1["seeds"]:
                jobs.append(dict(key=dict(site=f"{n}x{m}", target=fnum(T), seed=sd), site=[n, m], target=T,
                                 seed=sd, ga=s))
    ctx.rf.write_raw("e1_exact", EXACT_FIELDS, exact)
    run_jobs(ctx, RAW, KEYS, jobs)


def gather(rf):
    rows = rf.read_raw(RAW)
    out = []
    for ex in rf.read_raw("e1_exact"):
        rs = [r for r in rows if r["site"] == ex["site"] and r["target"] == ex["target"]]
        c = costs(rs)
        e = float(ex["exact_cost"])
        out.append(dict(site=ex["site"], target=float(ex["target"]), exact=e, c=c, rows=rs, runs=len(rs),
                        hits=int(np.sum(np.abs(c - e) < 1e-6)) if np.isfinite(e) else 0,
                        gaps=(c - e) / e if np.isfinite(e) else np.full(len(c), np.nan),
                        n_designs=int(ex["n_designs"]), smax=float(ex["max_supply"]),
                        feasible=int(np.isfinite(c).sum()),
                        rel=float(np.median([float(r["reliability"]) for r in rs])),
                        ovf=float(np.median([float(r["overflow_share"]) for r in rs]))))
    return out, rows


def _stats(r):
    f = r["c"][np.isfinite(r["c"])]
    fg = r["gaps"][np.isfinite(r["gaps"])]
    return (f.min() if len(f) else np.nan, np.median(f) if len(f) else np.nan, f.max() if len(f) else np.nan,
            fg.mean() if len(fg) else np.nan, fg.max() if len(fg) else np.nan)


def report(ctx):
    cfg, rf = ctx.cfg, ctx.rf
    g, rows = gather(rf)
    s, source = S.read(rf, "e1")
    hits, runs = sum(r["hits"] for r in g), sum(r["runs"] for r in g)
    gaps = np.concatenate([r["gaps"] for r in g])
    fin = gaps[np.isfinite(gaps)]
    mean_gap = fin.mean() if len(fin) else np.nan
    max_gap = fin.max() if len(fin) else np.nan
    evals, distinct = median_of(rows, "evaluations"), median_of(rows, "distinct_designs")
    nd = g[0]["n_designs"]
    feasible = sum(r["feasible"] for r in g)
    body, mdrows = [], []
    for r in g:
        b, med, w, mg, xg = _stats(r)
        body.append([r["site"].replace("x", r" $\times$ "), thousands(r["target"]), rm(r["exact"]), rm(b), rm(med),
                     rm(w), f"{r['hits']}/{r['runs']}", pct(mg, 2), pct(xg, 2), pct(r["rel"]), pct(r["ovf"])])
        mdrows.append([r["site"], n0(r["target"]), mrm(r["exact"]), mrm(b), mrm(med), mrm(w), f"{r['hits']}/{r['runs']}",
                       mpct(mg, 2), mpct(xg, 2), mpct(r["rel"]), mpct(r["ovf"])])
    table(rf.tex / "e1_validation.tex",
          ["Site", r"Target (m\textsuperscript{3}/yr)", "Exact min", "GA best", "GA median", "GA worst", "Hits",
           "Mean gap", "Max gap", "Reliab.", "Overflow"], body,
          caption=(f"Tuned GA ({esc(C.config_text(s))}) vs exhaustive search: exact optimum found in {hits} of {runs} "
                   f"runs ({pct(hits / runs if runs else np.nan)}). The site has {thousands(nd)} distinct designs; each "
                   f"GA run made a median of {thousands(evals)} evaluation requests ({thousands(distinct)} distinct "
                   f"designs), so on this small site enumeration needs fewer evaluations than one GA run. Reliability "
                   f"and overflow are medians of the GA designs. Data: {esc(cfg['data']['description'])}."),
          label="tab:e1-validation")
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    ax.bar(np.arange(len(g)), [100 * r["hits"] / max(1, r["runs"]) for r in g], color=PURPLE, width=0.6)
    ax.set_xticks(np.arange(len(g)), [f"{r['target']:,.0f}" for r in g], fontsize=8)
    ax.set_xlabel("Supply target (m³/yr)")
    ax.set_ylabel("Runs reaching the exact optimum (%)")
    ax.set_ylim(0, 105)
    n_, m_ = g[0]["site"].split("x")
    ax.set_title(f"Validation: tuned GA vs exhaustive search, {n_} roofs x {m_} tank sites, n = {g[0]['runs']} runs "
                 f"per target\n({C.short_label(cfg)})", fontsize=8)
    tidy(ax)
    fig.tight_layout()
    save_fig(fig, rf.fig, "e1_hit_rate")
    worst = min(g, key=lambda r: r["hits"] / max(1, r["runs"]))
    nums = {"EOneHitRate": pct(hits / runs), "EOneHits": str(hits), "EOneRuns": str(runs),
            "EOneMeanGap": pct(mean_gap, 2), "EOneMaxGap": pct(max_gap, 2), "EOneDesigns": thousands(nd),
            "EOneTargets": str(len(g)), "EOneSeeds": str(len(cfg["e1"]["seeds"])), "EOneConfig": esc(C.config_text(s)),
            "EOneWorstTarget": thousands(worst["target"]), "EOneWorstTargetHits": f"{worst['hits']}/{worst['runs']}",
            "EOneEvalsPerRun": thousands(evals), "EOneDistinctPerRun": thousands(distinct),
            "EOneMaxSupply": thousands(g[0]["smax"]), "EOneFeasibleRuns": f"{feasible}/{runs}",
            "EOneSites": esc(", ".join(dict.fromkeys(r["site"] for r in g)))}
    tf = cfg["e1"]["target_fractions"]
    old = old_numbers(cfg)
    md = ["## e1: validation against exhaustive search (D5)", "", "### What was tested",
          f"On a {n_}-roof x {m_}-tank-site subset of the case study ({n0(nd)} distinct designs, full case-study demand), "
          "the tuned GA is compared with the exact cheapest design found by enumerating every design.", "",
          "### Settings",
          f"- {C.config_text(s)} ({source}); seeds {cfg['e1']['seeds']}; {len(g)} targets from {tf['start']} to "
          f"{tf['stop']} of the maximum supply ({n0(g[0]['smax'])} m3/yr), rounded to 10 m3/yr.", "",
          "### Results",
          md_table(["Site", "Target", "Exact min", "GA best", "GA median", "GA worst", "Hits", "Mean gap", "Max gap",
                    "Reliability", "Overflow"], mdrows), "",
          f"Evaluations: the enumeration evaluates {n0(nd)} designs once; each GA run made a median of {n0(evals)} "
          f"evaluation requests ({n0(distinct)} distinct designs); all GA runs together made "
          f"{n0(sum(int(r['evaluations']) for r in rows))} requests.", "",
          "### Figures", f"![Hit rate per target, n = {g[0]['runs']} runs per target](fig/e1_hit_rate.png)", "",
          "### Findings",
          f"- The GA found the exact optimum in {hits} of {runs} runs ({mpct(hits / runs)}); mean gap "
          f"{mpct(mean_gap, 2)}, largest gap {mpct(max_gap, 2)}.",
          f"- Hardest target: {n0(worst['target'])} m3/yr ({worst['hits']}/{worst['runs']} hits).",
          f"- On this small site enumeration ({n0(nd)} designs) needs fewer evaluations than one GA run ({n0(evals)}); "
          "the result shows the GA CAN find the optimum, not that it is faster.",
          "- This is a small site; it does not prove the GA finds the optimum on the 8 x 3 case study.", "",
          "### Problems and deviations",
          "- None." if feasible == runs else f"- {runs - feasible} infeasible GA runs.", "",
          f"### Regression comparison (old run `{old_run_id(cfg)}`)",
          md_table(["Quantity", "New", "Old", "Same?"],
                   compare_rows([("Distinct designs", n0(nd), old.get("EOneDesigns", "")),
                                 ("Hit rate", mpct(hits / runs), old.get("EOneHitRate", "")),
                                 ("Hits", str(hits), old.get("EOneHits", "")),
                                 ("Max gap", mpct(max_gap, 2), old.get("EOneMaxGap", ""))]))]
    return nums, "\n".join(md)
