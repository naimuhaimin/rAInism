"""e3: the tuned configuration on fresh seeds (never the e2 seeds) at the kn target. Spread over runs with
reliability and overflow beside every cost; cheapest design (layout figure); best known design over
e2/e3/ec at this target (best known, NOT proven optimal). Never retuned after e3 is seen."""
from __future__ import annotations

import numpy as np

from rwh_proto.chromosome import describe
from rwh_proto.fitness import evaluate

from . import config as C
from . import settings as S
from .core import chromosome, costs, history, median_of, run_jobs, target
from .figures import SERIES, draw_layout, plt, save_fig, tidy
from .latex import esc, md_table, mpct, mrm, n0, pct, rm, table, thousands
from .regression import compare_rows, old_numbers, old_run_id
from .stats import spread

TITLE = "Final configuration on fresh seeds"
RAW = "e3"
KEYS = ["seed"]
BEST_FIELDS = ["source", "key", "cost", "supply", "chromosome"]


def run(ctx) -> None:
    s = S.write(ctx, "e3")
    T = target(ctx)
    rows = run_jobs(ctx, RAW, KEYS, [dict(key=dict(seed=x), target=T, seed=x, ga=s) for x in ctx.cfg["e3"]["seeds"]])
    sp = spread(costs(rows))
    ctx.log(f"  e3: best RM{sp['best']:,.0f}, median RM{sp['median']:,.0f}, worst RM{sp['worst']:,.0f}, "
            f"feasible {sp['feasible']}/{sp['runs']}")
    save_best_known(ctx)


def save_best_known(ctx) -> None:
    cands = []
    for name in ("e2", "e3", "ec"):
        for r in ctx.rf.read_raw(name):
            if r["feasible"] == "True":
                key = "/".join(r[k] for k in ("step", "value", "seed") if k in r)
                cands.append((float(r["cost"]), name, key, r))
    if cands:
        c, name, key, r = min(cands, key=lambda t: t[0])
        ctx.rf.write_raw("best_known", BEST_FIELDS, [dict(source=name, key=key, cost=r["cost"], supply=r["supply"],
                                                         chromosome=r["chromosome"])])


def seed_text(seeds) -> str:
    s = sorted(seeds)
    return f"{s[0]}-{s[-1]}" if len(s) > 1 and s == list(range(s[0], s[-1] + 1)) else ", ".join(map(str, s))


def best_design(cfg, rf):
    """(row, chromosome, evaluate dict, site, cat) of the cheapest e3 run, or None."""
    rows = rf.read_raw(RAW)
    c = costs(rows)
    if not np.isfinite(c).any():
        return None
    row = rows[int(np.nanargmin(c))]
    site, cat, rain = C.build_site(cfg), C.build_catalogue(cfg), C.build_rain(cfg)
    x = chromosome(row)
    return row, x, evaluate(x, site, cat, rain), site, cat


def _run_md_row(r):
    return [r["seed"], mrm(float(r["cost"]) if r["feasible"] == "True" else float("nan")), n0(float(r["supply"])),
            mpct(float(r["reliability"])), mpct(float(r["overflow_share"])), n0(float(r["overflow_m3yr"])),
            r["optimal_generation"], n0(int(r["evaluations"]))]


def report(ctx):
    cfg, rf = ctx.cfg, ctx.rf
    save_best_known(ctx)
    rows = rf.read_raw(RAW)
    s, source = S.read(rf, "e3")
    T = target(ctx)
    c = costs(rows)
    sp = spread(c)
    desc = esc(cfg["data"]["description"])
    secs = rf.meta().get("seconds_e3")
    bd = best_design(cfg, rf)
    best = bd[0] if bd else None
    body = [[r["seed"], rm(float(r["cost"]) if r["feasible"] == "True" else float("nan")),
             thousands(float(r["supply"])), pct(float(r["reliability"])), pct(float(r["overflow_share"])),
             thousands(float(r["overflow_m3yr"])), r["optimal_generation"], thousands(int(r["evaluations"]))]
            for r in rows]
    table(rf.tex / "e3_runs.tex",
          ["Seed", "Cost", r"Supply (m\textsuperscript{3}/yr)", "Reliability", "Overflow",
           r"Overflow (m\textsuperscript{3}/yr)", "Opt. gen.", "Evaluations"], body,
          caption=(f"Each run of the tuned configuration ({esc(C.config_text(s))}; {esc(source)}) on fresh seeds "
                   f"{seed_text(int(r['seed']) for r in rows)}, target {thousands(T)} m\\textsuperscript{{3}}/yr. "
                   f"Reliability = share of annual demand supplied; overflow = share of inflow spilled. Best run in "
                   f"bold. Data: {desc}."), label="tab:e3-runs", bold_row=rows.index(best) if best else None)
    hits_best = int(np.sum(np.abs(c - sp["best"]) < 1e-6)) if sp["feasible"] else 0
    nums = {"EThreeBestCost": rm(sp["best"]), "EThreeMedianCost": rm(sp["median"]), "EThreeWorstCost": rm(sp["worst"]),
            "EThreeSD": rm(sp["sd"]), "EThreeFeasible": f"{sp['feasible']}/{sp['runs']}", "EThreeRuns": str(sp["runs"]),
            "EThreeConfig": esc(C.config_text(s)), "EThreeSeeds": seed_text(int(r["seed"]) for r in rows),
            "EThreeTarget": thousands(T), "EThreeEvals": thousands(median_of(rows, "evaluations")),
            "EThreeMedianReliability": pct(median_of(rows, "reliability")),
            "EThreeMedianOverflow": pct(median_of(rows, "overflow_share")),
            "EThreeBestHits": f"{hits_best}/{len(rows)}",
            "EThreeSecondsPerRun": f"{secs / len(rows):.1f}" if secs else "--"}
    bk = rf.read_raw("best_known")
    known = float(bk[0]["cost"]) if bk else float("nan")
    hits_known = int(np.sum(np.abs(c - known) < 1e-6)) if bk else 0
    if bk:
        nums.update({"BestKnownCost": rm(known),
                     "BestKnownSource": esc({"e2": "tuning", "e3": "the final runs",
                                             "ec": "the convergence check"}[bk[0]["source"]]),
                     "EThreeGapToBestKnown": pct((sp["best"] - known) / known, 2),
                     "EThreeHitsBestKnown": f"{hits_known}/{len(rows)}"})
    md_design = []
    if bd:
        row, x, e, site, cat = bd
        cb = e["cost_breakdown"]
        des = describe(x, site, cat)
        off = [site.roof_ids[i] for i in range(site.n_roofs) if x[2 * i] == 0]
        tank_rows = [[d["tank"], n0(d["volume_m3"]) if d["built"] else "--",
                      ", ".join(d["roofs"]) if d["roofs"] else "not built", n0(t["area_m2"]),
                      n0(t["supply_m3yr"]), n0(t["overflow_m3yr"])] for d, t in zip(des, e["tanks"])]
        table(rf.tex / "e3_design.tex",
              ["Tank site", r"Volume (m\textsuperscript{3})", "Roofs connected", r"Roof area (m\textsuperscript{2})",
               r"Supply (m\textsuperscript{3}/yr)", r"Overflow (m\textsuperscript{3}/yr)"],
              [[esc(v) for v in r] for r in tank_rows],
              caption=(f"Cheapest design found by the tuned configuration (seed {row['seed']}): tanks {rm(cb['tank'])} + "
                       f"pipes {rm(cb['pipe'])} ({thousands(cb['pipe_length_m'])} m) + connections {rm(cb['connection'])} "
                       f"= {rm(cb['total'])}; supply {thousands(e['supply_m3yr'])} m\\textsuperscript{{3}}/yr, "
                       f"reliability {pct(e['reliability'])}, overflow {thousands(e['overflow_m3yr'])} "
                       f"m\\textsuperscript{{3}}/yr ({pct(e['overflow_share'])} of inflow). Not connected: "
                       f"{', '.join(off) if off else 'none'}. Data: {desc}."), label="tab:e3-design", align="lrlrrr")
        draw_layout(x, site, cat, f"Cheapest design found for >= {T:,.0f} m³/yr: RM{cb['total']:,.0f}, supplies "
                    f"{e['supply_m3yr']:,.0f} m³/yr (reliability {e['reliability']:.0%})", rf.fig, "e3_layout",
                    footer=C.HONESTY)
        nums.update({"EThreeBestSupply": thousands(e["supply_m3yr"]), "EThreeBestSeed": row["seed"],
                     "EThreeReliability": pct(e["reliability"]), "EThreeOverflow": pct(e["overflow_share"]),
                     "EThreeOverflowMThree": thousands(e["overflow_m3yr"]),
                     "EThreeTankCost": rm(cb["tank"]), "EThreePipeCost": rm(cb["pipe"]),
                     "EThreePipeLength": thousands(cb["pipe_length_m"]), "EThreeConnCost": rm(cb["connection"]),
                     "EThreeOptimalGen": row["optimal_generation"], "EThreeRoofs": str(cb["n_connected"]),
                     "EThreeTanks": str(sum(1 for d in des if d["built"]))})
        md_design = ["#### Cheapest design (best of the e3 runs)", "",
                     f"Seed {row['seed']}: tanks {mrm(cb['tank'])} + pipes {mrm(cb['pipe'])} ({n0(cb['pipe_length_m'])} m)"
                     f" + connections {mrm(cb['connection'])} = **{mrm(cb['total'])}**; supply {n0(e['supply_m3yr'])} "
                     f"m3/yr (target {n0(T)}), reliability {mpct(e['reliability'])}, overflow {n0(e['overflow_m3yr'])} "
                     f"m3/yr ({mpct(e['overflow_share'])} of inflow). Not connected: {', '.join(off) if off else 'none'}.",
                     "", md_table(["Tank site", "Volume (m3)", "Roofs", "Roof area (m2)", "Supply (m3/yr)",
                                   "Overflow (m3/yr)"], tank_rows),
                     "", "![Layout of the cheapest design](fig/e3_layout.png)", ""]
    fig, ax = plt.subplots(figsize=(7.5, 4))
    for i, r in enumerate(rows):
        ax.plot(history(r) / 1000, lw=1, alpha=0.85, color=plt.cm.tab10(i % 10), label=f"seed {r['seed']}")
    ax.set_xlabel("Generation")
    ax.set_ylabel("Best feasible cost (RM thousand)")
    ax.set_title(f"Tuned configuration, n = {len(rows)} runs, target {T:,.0f} m³/yr\n({C.short_label(cfg)})",
                 fontsize=8)
    ax.legend(fontsize=7, frameon=False, ncol=5)
    tidy(ax)
    fig.tight_layout()
    save_fig(fig, rf.fig, "e3_convergence")

    if bd:
        f_design = (f"- The cheapest design meets the target with reliability {mpct(bd[2]['reliability'])} and spills "
                    f"{mpct(bd[2]['overflow_share'])} of its inflow ({n0(bd[2]['overflow_m3yr'])} m3/yr).")
    else:
        f_design = "- No feasible design."
    if sp["feasible"] > 1 and sp["worst"] > sp["best"]:
        f_spread = (f"- Spread between best and worst run: {mrm(sp['worst'] - sp['best'])}; the GA does not find the "
                    "same design on every seed.")
    else:
        f_spread = "- Every feasible run found the same cost."
    old = old_numbers(cfg)
    md = ["## e3: final runs with the tuned configuration (O1)", "", "### What was tested",
          f"The tuned configuration on {len(rows)} fresh seeds (never the tuning seeds) at the knee target.", "",
          "### Settings",
          f"- {C.config_text(s)} ({source}); seeds {seed_text(int(r['seed']) for r in rows)}; target {n0(T)} m3/yr; "
          f"evaluations per run {n0(median_of(rows, 'evaluations'))}"
          + (f"; runtime {secs / len(rows):.1f} s per run ({secs:.0f} s for the experiment)." if secs else "."), "",
          "### Results",
          md_table(["Seed", "Cost", "Supply (m3/yr)", "Reliability", "Overflow (share)", "Overflow (m3/yr)",
                    "Opt. gen.", "Evaluations"], [_run_md_row(r) for r in rows]), "",
          md_table(["Best", "Median", "Worst", "SD", "IQR", "Feasible", "Median reliability", "Median overflow"],
                   [[mrm(sp["best"]), mrm(sp["median"]), mrm(sp["worst"]), n0(sp["sd"]), n0(sp["iqr"]),
                     f"{sp['feasible']}/{sp['runs']}", mpct(median_of(rows, "reliability")),
                     mpct(median_of(rows, "overflow_share"))]]), ""] + md_design + [
          "### Figures", f"![Convergence of the {len(rows)} final runs](fig/e3_convergence.png)", "",
          "### Findings",
          f"- Cheapest cost {mrm(sp['best'])}, median {mrm(sp['median'])}, worst {mrm(sp['worst'])} over "
          f"{sp['runs']} runs ({sp['feasible']} feasible); {hits_best} of {len(rows)} runs reached the best e3 cost.",
          f"- Best known cost at this target over e2, e3 and ec: {mrm(known)}; the best e3 run is "
          f"{mpct((sp['best'] - known) / known, 2)} above it and {hits_known} of {len(rows)} e3 runs reached it "
          "(best known, not proven optimal).",
          f_design, f_spread, "",
          "### Problems and deviations",
          "- None." if sp["feasible"] == sp["runs"] else f"- {sp['runs'] - sp['feasible']} infeasible run(s).", "",
          f"### Regression comparison (old run `{old_run_id(cfg)}`)",
          md_table(["Quantity", "New", "Old", "Same?"],
                   compare_rows([("e3 median cost", mrm(sp["median"]), old.get("EThreeMedianCost", "")),
                                 ("e3 best cost", mrm(sp["best"]), old.get("EThreeBestCost", "")),
                                 ("e3 worst cost", mrm(sp["worst"]), old.get("EThreeWorstCost", "")),
                                 ("Best known cost", mrm(known), old.get("BestKnownCost", "")),
                                 ("Reliability of cheapest design", mpct(bd[2]["reliability"]) if bd else "--",
                                  old.get("EThreeReliability", ""))])),
          "", "Old and new runs use different RNG streams and code (and possibly a different target or tuned "
              "configuration, see kn and e2), so cost differences are expected."]
    return nums, "\n".join(md)
