"""ec (D4): convergence check, reported APART from tuning. The tuned configuration runs for ec.generations
(500) on its own seeds. Per run: best cost at the tuned generation limit and at the end, and the last
generation that improved. The tuned settings are NOT changed because of this check."""
from __future__ import annotations

import warnings

import numpy as np

from . import config as C
from . import settings as S
from .core import history, run_jobs, target
from .figures import LIGHT, ORANGE, PURPLE, plt, save_fig, tidy
from .latex import esc, md_table, mrm, n0, rm, table, thousands
from .regression import compare_rows, old_numbers, old_run_id

TITLE = "Convergence check (longer runs, reported apart from tuning)"
RAW = "ec"
KEYS = ["seed"]


def run(ctx) -> None:
    tuned, _ = S.resolve(ctx, "ec")
    ctx.rf.write_raw("ec_tuned", ["tuned_generations"], [dict(tuned_generations=str(tuned["generations"]))])
    s = S.write(ctx, "ec", generations=ctx.cfg["ec"]["generations"])
    T = target(ctx)
    run_jobs(ctx, RAW, KEYS, [dict(key=dict(seed=x), target=T, seed=x, ga=s) for x in ctx.cfg["ec"]["seeds"]])


def analyse(rows, g_tuned):
    out = []
    for r in rows:
        h = history(r)
        at = h[min(g_tuned, len(h) - 1)]
        end = h[-1]
        f = np.where(np.isfinite(h), h, np.inf)
        imp = [g for g in range(1, len(f)) if f[g] < f[g - 1] - 1e-9]
        out.append(dict(seed=r["seed"], at=at, end=end, last=imp[-1] if imp else 0, h=h,
                        gain=(at - end) if np.isfinite(at) and np.isfinite(end) else np.nan,
                        rel=float(r["reliability"]), ovf=float(r["overflow_share"]), evals=int(r["evaluations"])))
    return out


def report(ctx):
    cfg, rf = ctx.cfg, ctx.rf
    rows = rf.read_raw(RAW)
    s, _ = S.read(rf, "ec")
    g_tuned = int(rf.read_raw("ec_tuned")[0]["tuned_generations"])
    G = s["generations"]
    a = analyse(rows, g_tuned)
    T = target(ctx)
    table(rf.tex / "ec_convergence.tex",
          ["Seed", f"Best at gen. {g_tuned}", f"Best at gen. {G}", "Gain", "Last improvement (gen.)"],
          [[x["seed"], rm(x["at"]), rm(x["end"]), rm(x["gain"]), str(x["last"])] for x in a],
          caption=(f"Convergence check, reported apart from tuning: the tuned configuration "
                   f"({esc(C.config_text(dict(s, generations=g_tuned)))}) run for {G} generations on its own seeds, "
                   f"target {thousands(T)} m\\textsuperscript{{3}}/yr. Gain = cost saved after generation {g_tuned}. "
                   f"The tuned settings were not changed. Data: {esc(cfg['data']['description'])}."),
          label="tab:ec-convergence")
    fig, ax = plt.subplots(figsize=(7.5, 4))
    for x in a:
        ax.plot(x["h"] / 1000, lw=0.8, color=LIGHT)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        ax.plot(np.nanmedian(np.array([x["h"] for x in a]), axis=0) / 1000, lw=2, color=PURPLE,
                label=f"Median of n = {len(a)} runs")
    ax.axvline(g_tuned, color=ORANGE, ls="--", lw=1, label=f"Tuned limit ({g_tuned} generations)")
    ax.set_xlabel("Generation")
    ax.set_ylabel("Best feasible cost (RM thousand)")
    ax.set_title(f"Convergence check: tuned configuration run for {G} generations\n({C.short_label(cfg)})",
                 fontsize=8)
    ax.legend(frameon=False, fontsize=8)
    tidy(ax)
    fig.tight_layout()
    save_fig(fig, rf.fig, "ec_convergence")
    gains = np.array([x["gain"] for x in a], dtype=float)
    improved = int(np.sum(gains > 1e-9))
    med_at = float(np.nanmedian([x["at"] for x in a]))
    med_end = float(np.nanmedian([x["end"] for x in a]))
    med_gain = float(np.nanmedian(gains)) if np.isfinite(gains).any() else float("nan")
    max_gain = float(np.nanmax(gains)) if np.isfinite(gains).any() else float("nan")
    nums = {"ECGenerations": str(G), "ECTunedGenerations": str(g_tuned), "ECRuns": str(len(a)),
            "ECImprovedAfter": f"{improved}/{len(a)}", "ECMedianGain": rm(med_gain), "ECMaxGain": rm(max_gain),
            "ECMedianLastImprovement": thousands(float(np.median([x["last"] for x in a]))),
            "ECMedianAtTuned": rm(med_at), "ECMedianAtEnd": rm(med_end)}
    if improved:
        verdict = ("- Longer runs still found cheaper designs on some seeds, so the tuned limit is a cost/quality "
                   "trade-off; reported as a limitation (the tuned settings are unchanged, D4).")
    else:
        verdict = "- No run improved after the tuned limit."
    old = old_numbers(cfg)
    md = ["## ec: convergence check (D4, reported apart from tuning)", "", "### What was tested",
          f"Whether the tuned generation limit ({g_tuned}) stops runs that are still improving: the tuned "
          f"configuration was run for {G} generations on its own seeds. The tuned settings are NOT changed by this check.",
          "", "### Settings",
          f"- {C.config_text(s)}; seeds {cfg['ec']['seeds']}; target {n0(T)} m3/yr; evaluations per run "
          f"{n0(a[0]['evals']) if a else '--'}.", "",
          "### Results",
          md_table(["Seed", f"Best at gen. {g_tuned}", f"Best at gen. {G}", "Gain", "Last improvement",
                    "Reliability (end)", "Overflow (end)"],
                   [[x["seed"], mrm(x["at"]), mrm(x["end"]), mrm(x["gain"]), str(x["last"]),
                     f"{100 * x['rel']:.0f}%", f"{100 * x['ovf']:.0f}%"] for x in a]), "",
          "### Figures", f"![Convergence over {G} generations, n = {len(a)}](fig/ec_convergence.png)", "",
          "### Findings",
          f"- {improved} of {len(a)} runs improved after the tuned limit of {g_tuned} generations; median gain "
          f"{mrm(med_gain)}, largest {mrm(max_gain)}.",
          f"- Median best cost at generation {g_tuned}: {mrm(med_at)}; at generation {G}: {mrm(med_end)}.",
          f"- Median last improving generation: {n0(float(np.median([x['last'] for x in a])))}.",
          verdict, "",
          "### Problems and deviations", "- None.", "",
          f"### Regression comparison (old run `{old_run_id(cfg)}`)",
          md_table(["Quantity", "New", "Old", "Same?"],
                   compare_rows([("Tuned generations", str(g_tuned), old.get("ECTunedGenerations", "")),
                                 ("Runs improved after tuned limit", nums["ECImprovedAfter"],
                                  old.get("ECImprovedAfter", "")),
                                 ("Median best at end", mrm(med_end), old.get("ECMedianAtEnd", ""))]))]
    return nums, "\n".join(md)
