"""e4: cost-supply curve by an epsilon-constraint sweep of the TUNED single-objective GA (not a
multi-objective GA): one run per (target, seed), cheapest feasible design per target, with reliability."""
from __future__ import annotations

import csv

import numpy as np

from . import config as C
from . import settings as S
from .core import costs, fnum, run_jobs
from .figures import LIGHT, ORANGE, PURPLE, plt, save_fig, tidy
from .kn_target import grid
from .latex import esc, md_table, mpct, mrm, n0, pct, rm, table, thousands
from .regression import compare_rows, old_numbers, old_run_id
from .stats import spread

TITLE = "Cost-supply curve (epsilon-constraint sweep, tuned GA)"
RAW = "e4"
KEYS = ["target", "seed"]


def run(ctx) -> None:
    s = S.write(ctx, "e4")
    run_jobs(ctx, RAW, KEYS, [dict(key=dict(target=fnum(T), seed=x), target=T, seed=x, ga=s)
                              for T in grid(ctx.cfg["e4"]["targets"]) for x in ctx.cfg["e4"]["seeds"]])


def front(rows):
    out = []
    for T in dict.fromkeys(r["target"] for r in rows):
        rs = [r for r in rows if r["target"] == T]
        sp = spread(costs(rs))
        b = rs[int(np.nanargmin(costs(rs)))] if sp["feasible"] else None
        sp.update(target=float(T), rows=rs, b=b,
                  supply=float(b["supply"]) if b else np.nan, rel=float(b["reliability"]) if b else np.nan,
                  ovf=float(b["overflow_share"]) if b else np.nan, ovf_m3=float(b["overflow_m3yr"]) if b else np.nan)
        out.append(sp)
    return out


def report(ctx):
    cfg, rf = ctx.cfg, ctx.rf
    s, _ = S.read(rf, "e4")
    pts = front(rf.read_raw(RAW))
    feas = [p for p in pts if p["b"] is not None]
    infeas = [p for p in pts if p["b"] is None]
    cap = C.demand_m3d(cfg) * 365
    n = len(cfg["e4"]["seeds"])
    flags = [(a["target"], b["target"]) for a, b in zip(feas, feas[1:]) if b["best"] < a["best"]]
    mono = "yes" if not flags else "no: " + ", ".join(f"{b:,.0f} cheaper than {a:,.0f}" for a, b in flags)
    kn = rf.read_raw("kn_knee")
    kt = float(kn[0]["target"]) if kn else None
    with open(rf.path / "e4_front.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["target_m3yr", "feasible_runs", "best_cost_rm", "median_cost_rm", "worst_cost_rm", "supply_m3yr",
                    "reliability", "overflow_share", "overflow_m3yr", "seed", "chromosome"])
        for p in pts:
            b = p["b"]
            w.writerow([f"{p['target']:.0f}", f"{p['feasible']}/{p['runs']}", fnum(p["best"]), fnum(p["median"]),
                        fnum(p["worst"]), fnum(p["supply"]), fnum(p["rel"]), fnum(p["ovf"]), fnum(p["ovf_m3"]),
                        b["seed"] if b else "", b["chromosome"] if b else ""])

    def is_knee(p):
        return kt is not None and abs(p["target"] - kt) < 1e-9

    bold = next((i for i, p in enumerate(pts) if is_knee(p)), None)
    table(rf.tex / "e4_front.tex",
          [r"Target (m\textsuperscript{3}/yr)", "Feasible", "Best cost", "Median", "Worst",
           r"Supply (m\textsuperscript{3}/yr)", "Reliability", "Overflow"],
          [[thousands(p["target"]), f"{p['feasible']}/{p['runs']}", rm(p["best"]), rm(p["median"]), rm(p["worst"]),
            thousands(p["supply"]), pct(p["rel"]), pct(p["ovf"])] for p in pts],
          caption=(f"Cost--supply curve from an $\\varepsilon$-constraint sweep of the tuned single-objective GA "
                   f"({esc(C.config_text(s))}), {n} runs per target; supply, reliability and overflow are for the "
                   f"cheapest design per target. Demand caps supply at {thousands(cap)} m\\textsuperscript{{3}}/yr. "
                   f"Cost rises with target: {esc(mono)}." + (" Knee target in bold." if bold is not None else "")
                   + f" Data: {esc(cfg['data']['description'])}."), label="tab:e4-front", bold_row=bold)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6))
    ax = axes[0]
    for p in pts:
        for r in p["rows"]:
            if r["feasible"] == "True":
                ax.scatter(float(r["supply"]), float(r["cost"]) / 1000, s=10, color=LIGHT, zorder=1)
    ax.plot([p["supply"] for p in feas], [p["best"] / 1000 for p in feas], "-o", ms=4, color=PURPLE, zorder=2,
            label=f"Cheapest design per target (best of {n} runs)")
    k = next((p for p in feas if is_knee(p)), None)
    if k:
        ax.scatter([k["supply"]], [k["best"] / 1000], s=90, facecolor="none", edgecolor=ORANGE, lw=2, zorder=3,
                   label=f"Knee target {kt:,.0f} m³/yr")
    ax.axvline(cap, color=ORANGE, lw=1, ls="--", label=f"Annual demand {cap:,.0f} m³/yr")
    ax.set_xlabel("Rainwater supplied (m³/yr)")
    ax.set_ylabel("Total cost (RM thousand)")
    ax.set_title("Cost against supply (grey: every feasible run)", fontsize=9)
    ax.legend(loc="upper left", fontsize=8, frameon=False)
    tidy(ax)
    ax = axes[1]
    ax.plot([100 * p["rel"] for p in feas], [p["best"] / 1000 for p in feas], "-o", ms=4, color=PURPLE)
    ax.set_xlabel("Volumetric reliability (% of annual demand supplied)")
    ax.set_ylabel("Total cost (RM thousand)")
    ax.set_title("Cost against reliability (cheapest design per target)", fontsize=9)
    tidy(ax)
    fig.suptitle(f"Cost-supply curve: ε-constraint sweep of the tuned single-objective GA, n = {n} runs per target "
                 f"({C.short_label(cfg)})", fontsize=9)
    fig.tight_layout()
    save_fig(fig, rf.fig, "e4_front")
    max_rel = max(p["rel"] for p in feas) if feas else float("nan")
    nums = {"EFourTargets": str(len(pts)), "EFourFeasibleTargets": str(len(feas)),
            "EFourMinTarget": thousands(pts[0]["target"]), "EFourMaxTarget": thousands(pts[-1]["target"]),
            "EFourLowCost": rm(feas[0]["best"]) if feas else "--", "EFourHighCost": rm(feas[-1]["best"]) if feas else "--",
            "EFourMonotonic": esc(mono), "EFourDemandCap": thousands(cap), "EFourSeeds": str(n),
            "EFourConfig": esc(C.config_text(s)), "EFourKneeCost": rm(k["best"]) if k else "--",
            "EFourKneeReliability": pct(k["rel"]) if k else "--", "EFourMaxReliability": pct(max_rel)}
    findings = [f"- {len(feas)} of {len(pts)} targets were met by at least one run"
                + (f"; none at {', '.join(n0(p['target']) for p in infeas)} m3/yr." if infeas else ".")]
    if feas:
        findings.append(f"- Cheapest cost rises from {mrm(feas[0]['best'])} at {n0(feas[0]['target'])} m3/yr to "
                        f"{mrm(feas[-1]['best'])} at {n0(feas[-1]['target'])} m3/yr; monotonic: {mono}.")
        findings.append(f"- Highest reliability reached: {mpct(max_rel)} of the {n0(cap)} m3/yr demand (supply can "
                        "never exceed demand).")
    findings.append(f"- At the knee ({n0(kt)} m3/yr) the tuned GA's cheapest design costs {mrm(k['best'])} with "
                    f"reliability {mpct(k['rel'])}." if k else "- The knee target is not on this grid or was not met.")
    problems = []
    if flags:
        problems.append(f"- Non-monotonic points (a higher target met more cheaply than a lower one): {mono}. With {n} "
                        "seeds the GA did not reach the cheapest design at every target.")
    if infeas:
        problems.append(f"- {len(infeas)} target(s) with no feasible run.")
    old = old_numbers(cfg)
    old_knee = old.get("KnTarget", "").replace(",", "")
    at_old = next((p for p in feas if old_knee and abs(p["target"] - float(old_knee)) < 1e-9), None)
    extra = [(f"Best cost at the OLD knee target ({old.get('KnTarget')} m3/yr)", mrm(at_old["best"]),
              old.get("KnCost", ""))] if at_old else []
    md = ["## e4: cost-supply curve (epsilon-constraint sweep, tuned GA)", "", "### What was tested",
          "The tuned single-objective GA was run for every target on a grid; the cheapest feasible design per target "
          "traces the cost-supply curve. This is an epsilon-constraint sweep, not a multi-objective GA.", "",
          "### Settings", f"- {C.config_text(s)}; seeds {cfg['e4']['seeds']}; targets {n0(pts[0]['target'])} to "
          f"{n0(pts[-1]['target'])} m3/yr ({len(pts)} targets).", "",
          "### Results",
          md_table(["Target", "Feasible", "Best", "Median", "Worst", "Supply (m3/yr)", "Reliability", "Overflow (share)",
                    "Overflow (m3/yr)"],
                   [[n0(p["target"]) + (" **(knee)**" if is_knee(p) else ""), f"{p['feasible']}/{p['runs']}",
                     mrm(p["best"]), mrm(p["median"]), mrm(p["worst"]), n0(p["supply"]), mpct(p["rel"]), mpct(p["ovf"]),
                     n0(p["ovf_m3"])] for p in pts]), "",
          "### Figures", f"![Cost-supply curve, n = {n} runs per target](fig/e4_front.png)", "",
          "### Findings"] + findings + ["", "### Problems and deviations"] + (problems or ["- None."]) + [
          "", f"### Regression comparison (old run `{old_run_id(cfg)}`)",
          md_table(["Quantity", "New", "Old", "Same?"],
                   compare_rows([("Feasible targets", str(len(feas)), old.get("EFourFeasibleTargets", "")),
                                 ("Lowest cost", mrm(feas[0]["best"]) if feas else "--", old.get("EFourLowCost", "")),
                                 ("Highest cost", mrm(feas[-1]["best"]) if feas else "--", old.get("EFourHighCost", "")),
                                 ("Cost at knee", mrm(k["best"]) if k else "--", old.get("EFourKneeCost", "")),
                                 ("Max reliability", mpct(max_rel), old.get("EFourMaxReliability", ""))] + extra))]
    if at_old and kt is not None and abs(kt - float(old_knee)) > 1e-9:
        md += ["", f"The knee moved from {old.get('KnTarget')} (old) to {n0(kt)} m3/yr (new), so e3 and knee costs are "
                   "at different targets; the last row compares the two runs at the same target "
                   f"({mrm(at_old['best'])} new vs {old.get('KnCost')} old)."]
    return nums, "\n".join(md)
