"""kn: choose the supply target from data (decision D2), BEFORE any tuning.

The epsilon-constraint sweep is run with the UNTUNED start settings; per target the BEST (lowest) cost over
the kn seeds among feasible runs is kept. Target is normalised to [0, 1] with the first and last points and
cost with min and max; the knee is the grid point furthest BELOW the chord joining the first and last points
(maximum-distance idea of Kneedle, Satopaa et al., 2011). No interpolation. No point below the chord -> error.
Same as OLD-RESEARCH experiments/kn_target.py."""
from __future__ import annotations

import numpy as np

from . import config as C
from .core import costs, fnum, run_jobs
from .figures import GREY, LIGHT, ORANGE, PURPLE, plt, save_fig, tidy
from .latex import esc, md_table, mpct, mrm, n0, pct, rm, table, thousands
from .regression import compare_rows, old_numbers, old_run_id

TITLE = "Target selection (knee of the cost-supply sweep, untuned GA)"
RAW = "kn"
KEYS = ["target", "seed"]
KNEE_FIELDS = ["method", "target", "cost", "supply", "reliability", "overflow_share", "distance", "demand_m3yr",
               "share_of_demand"]


def grid(t: dict) -> list[float]:
    return [float(x) for x in np.arange(t["start"], t["stop"] + t["step"] / 2, t["step"])]


def best_per_target(rows) -> list[dict]:
    out = []
    for T in dict.fromkeys(r["target"] for r in rows):
        rs = [r for r in rows if r["target"] == T]
        c = costs(rs)
        if np.isfinite(c).any():
            b = rs[int(np.nanargmin(c))]
            out.append({"target": float(T), "cost": float(b["cost"]), "supply": float(b["supply"]), "row": b,
                        "reliability": float(b["reliability"]), "overflow": float(b["overflow_share"]),
                        "feasible": int(np.isfinite(c).sum()), "runs": len(rs)})
        else:
            out.append({"target": float(T), "cost": np.nan, "supply": np.nan, "row": None, "reliability": np.nan,
                        "overflow": np.nan, "feasible": 0, "runs": len(rs)})
    return out


def knee(points: list[dict]) -> tuple[dict, np.ndarray]:
    f = [p for p in points if np.isfinite(p["cost"])]
    if len(f) < 3:
        raise C.ConfigError("kn: fewer than 3 feasible targets; widen kn.targets")
    x = np.array([p["target"] for p in f])
    y = np.array([p["cost"] for p in f])
    xn = (x - x[0]) / (x[-1] - x[0])
    yn = (y - y.min()) / max(y.max() - y.min(), 1e-12)
    chord = yn[0] + (yn[-1] - yn[0]) * xn
    d = chord - yn
    i = int(np.argmax(d))
    if d[i] <= 0:
        raise C.ConfigError("kn: no point lies below the chord (no knee); stop and set target_m3yr by hand")
    return dict(f[i], distance=float(d[i])), d


def run(ctx) -> None:
    kn = ctx.cfg["kn"]
    ga = {k: kn["ga"][k] for k in C.GA_PARAMS}
    jobs = [dict(key=dict(target=fnum(T), seed=s), target=T, seed=s, ga=ga)
            for T in grid(kn["targets"]) for s in kn["seeds"]]
    rows = run_jobs(ctx, RAW, KEYS, jobs)
    k, _ = knee(best_per_target(rows))
    dem = C.demand_m3d(ctx.cfg) * 365
    ctx.rf.write_raw("kn_knee", KNEE_FIELDS, [dict(
        method="max distance below chord of normalised (target, best cost) curve",
        target=fnum(k["target"]), cost=fnum(k["cost"]), supply=fnum(k["supply"]),
        reliability=fnum(k["reliability"]), overflow_share=fnum(k["overflow"]), distance=fnum(k["distance"]),
        demand_m3yr=fnum(dem), share_of_demand=fnum(k["target"] / dem))])
    ctx.log(f"  GATE 4a: knee target {k['target']:,.0f} m3/yr ({k['target'] / dem:.0%} of demand {dem:,.0f}), "
            f"cheapest RM{k['cost']:,.0f}")


def report(ctx):
    cfg, rf = ctx.cfg, ctx.rf
    pts = best_per_target(rf.read_raw(RAW))
    kr = rf.read_raw("kn_knee")[0]
    kt, dem, kc = float(kr["target"]), float(kr["demand_m3yr"]), float(kr["cost"])
    nseeds = len(cfg["kn"]["seeds"])
    cfg_text = C.config_text(cfg["kn"]["ga"]) + f", {cfg['ga_defaults']['generations']} generations"
    _, dist = knee(pts)
    f = [p for p in pts if np.isfinite(p["cost"])]

    fig, ax = plt.subplots(figsize=(8, 4.6))
    ax.plot([p["target"] for p in f], [p["cost"] / 1000 for p in f], "-o", color=GREY, ms=4,
            label=f"Best cost per target (best of {nseeds} runs)")
    ax.plot([f[0]["target"], f[-1]["target"]], [f[0]["cost"] / 1000, f[-1]["cost"] / 1000], ":", color=LIGHT,
            label="Chord (first to last point)")
    ax.scatter([kt], [kc / 1000], s=80, color=PURPLE, zorder=3, label=f"Knee: {kt:,.0f} m³/yr ({kt / dem:.0%} of demand)")
    ax.axvline(dem, color=ORANGE, ls="--", lw=1, label=f"Annual demand {dem:,.0f} m³/yr")
    ax.set_xlabel("Annual supply target (m³/yr)")
    ax.set_ylabel("Cheapest cost found (RM thousand)")
    ax.set_title(f"Target selection: knee of the cost-supply sweep, untuned GA, n = {nseeds} runs per target\n"
                 f"({C.short_label(cfg)})", fontsize=9)
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    tidy(ax)
    fig.tight_layout()
    save_fig(fig, rf.fig, "kn_knee")

    bold = next(i for i, p in enumerate(pts) if abs(p["target"] - kt) < 1e-9)
    table(rf.tex / "kn_front.tex",
          [r"Target (m\textsuperscript{3}/yr)", "Feasible", "Best cost", r"Supply (m\textsuperscript{3}/yr)",
           "Reliability", "Overflow"],
          [[thousands(p["target"]), f"{p['feasible']}/{p['runs']}", rm(p["cost"]), thousands(p["supply"]),
            pct(p["reliability"]), pct(p["overflow"])] for p in pts],
          caption=(f"Target selection: cheapest cost per supply target with the untuned start settings "
                   f"({esc(cfg_text)}), best of {nseeds} runs. Reliability = share of annual demand supplied; "
                   f"overflow = share of inflow spilled. The knee (bold) is {thousands(kt)} "
                   f"m\\textsuperscript{{3}}/yr, {pct(kt / dem)} of the annual demand. Data: {esc(cfg['data']['description'])}."),
          label="tab:kn-front", bold_row=bold)

    mono = all(b["cost"] >= a["cost"] for a, b in zip(f, f[1:]))
    infeas = [p for p in pts if p["feasible"] == 0]
    old = old_numbers(cfg)
    old_t = old.get("KnTarget")
    steps_off = abs(kt - float(old_t.replace(",", ""))) / cfg["kn"]["targets"]["step"] if old_t else None
    md = ["## kn: target selection (knee, decision D2)", "",
          "### What was tested",
          "An epsilon-constraint sweep of the single-objective GA with the UNTUNED start settings; per target the "
          "cheapest feasible cost over the kn seeds. The knee (furthest below the chord of the normalised curve) "
          "becomes the supply target for tuning and the final runs.", "",
          "### Settings", f"- GA: {cfg_text}; seeds {cfg['kn']['seeds']}; targets "
          f"{n0(pts[0]['target'])} to {n0(pts[-1]['target'])} m3/yr ({len(pts)} targets); evaluations per run "
          f"{int(f[0]['row']['evaluations']):,}.", "",
          "### Results",
          md_table(["Target (m3/yr)", "Feasible runs", "Best cost", "Supply (m3/yr)", "Reliability", "Overflow",
                    "Distance below chord"],
                   [[n0(p["target"]) + (" **(knee)**" if abs(p["target"] - kt) < 1e-9 else ""),
                     f"{p['feasible']}/{p['runs']}", mrm(p["cost"]), n0(p["supply"]), mpct(p["reliability"]),
                     mpct(p["overflow"]),
                     n0(dist[[q['target'] for q in f].index(p['target'])], 3) if np.isfinite(p["cost"]) else "--"]
                    for p in pts]), "",
          "### Figures", f"![Knee of the cost-supply sweep (n = {nseeds} runs per target)](fig/kn_knee.png)", "",
          "### Findings",
          f"- GATE 4a: knee target = {n0(kt)} m3/yr = {mpct(kt / dem)} of the annual demand of {n0(dem)} m3/yr; "
          f"cheapest cost found there {mrm(kc)}, reliability {mpct(float(kr['reliability']))}, overflow "
          f"{mpct(float(kr['overflow_share']))} of inflow.",
          f"- {len(f)} of {len(pts)} targets had at least one feasible run"
          + (f"; no feasible run at {', '.join(n0(p['target']) for p in infeas)} m3/yr." if infeas else "."),
          f"- Cheapest cost rises {'monotonically' if mono else 'NOT monotonically'} with the target "
          f"(from {mrm(f[0]['cost'])} at {n0(f[0]['target'])} to {mrm(f[-1]['cost'])} at {n0(f[-1]['target'])} m3/yr).",
          "- The knee depends on the target grid and on an untuned GA (best of a few runs), so it is a "
          "data-driven choice, not an optimum.", "",
          "### Problems and deviations", "- None." if not infeas else
          f"- Infeasible targets are left out of the knee calculation ({len(infeas)}).", "",
          f"### Regression comparison (old run `{old_run_id(cfg)}`)",
          md_table(["Quantity", "New", "Old", "Same?"],
                   compare_rows([("Knee target (m3/yr)", n0(kt), old_t or ""),
                                 ("Cheapest cost at knee", mrm(kc), old.get("KnCost", "")),
                                 ("Share of demand", mpct(kt / dem), old.get("KnShare", ""))]))]
    if steps_off is not None:
        md.append("")
        md.append(f"- Knee differs from the old run by {steps_off:.0f} grid step(s) of {cfg['kn']['targets']['step']} m3/yr"
                  + (" -- **MORE THAN ONE STEP: recorded prominently (BLUEPRINT P4); new result used.**"
                     if steps_off > 1 else "."))
    nums = {"KnTarget": thousands(kt), "KnCost": rm(kc), "KnShare": pct(kt / dem), "KnTargets": str(len(pts)),
            "KnSeeds": str(nseeds), "KnDemand": thousands(dem), "KnConfig": esc(cfg_text),
            "KnReliability": pct(float(kr["reliability"])), "KnOverflow": pct(float(kr["overflow_share"]))}
    return nums, "\n".join(md)
