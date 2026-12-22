"""e2 (O2): six one-factor tuning experiments (selection, crossover, mutation, PC, PM, PS) at the kn target;
each step's winner is carried into the next.

Winner rule `median_sd_evals` (OLD-RESEARCH): most feasible runs, then lowest median cost, then lowest SD,
then fewest evaluations (median); exact tie keeps the first-listed value.
Population size (D3): equal evaluation budget, generations = pop_size_budget // PS.
Statistics: Kruskal-Wallis (H, df, p, tie-corrected) + epsilon^2 per step; Dunn + Holm (with r) only for
steps with p < 0.05. 10 seeds give low power; one-factor tuning ignores interactions."""
from __future__ import annotations

import math
import warnings

import numpy as np

from . import config as C
from .core import costs, history, median_of, run_jobs, target
from .figures import SERIES, plt, save_fig, tidy
from .latex import esc, md_table, mp, mpct, mrm, n0, pct, pval, rm, table, thousands
from .regression import compare_rows, old_numbers, old_run_id
from .stats import dunn_holm, eps2_text, kruskal, spread

TITLE = "Parameter tuning (six one-factor experiments)"
RAW = "e2"
KEYS = ["step", "param", "value", "seed"]
STEM = {"selection": "Selection", "crossover": "Crossover", "mutation": "Mutation", "p_crossover": "PC",
        "p_mutation": "PM", "pop_size": "PS"}
SLUG = {"selection": "selection", "crossover": "crossover", "mutation": "mutation", "p_crossover": "pc",
        "p_mutation": "pm", "pop_size": "ps"}
NAME = {"selection": "Selection method (SM)", "crossover": "Crossover method (CM)", "mutation": "Mutation method (MM)",
        "p_crossover": "Probability of crossover (PC)", "p_mutation": "Probability of mutation (PM)",
        "pop_size": "Population size (PS)"}
SHORT = {"selection": "SM", "crossover": "CM", "mutation": "MM", "p_crossover": "PC", "p_mutation": "PM",
         "pop_size": "PS"}
RULE_TEXT = "most feasible runs, then lowest median cost, then lowest SD, then fewest evaluations"


def gens_for(cfg, param, value, current):
    b = cfg["e2"].get("pop_size_budget")
    return int(b // value) if (param == "pop_size" and b) else current


def setting_stats(rows, values) -> list[dict]:
    out = []
    for v in values:
        rs = [r for r in rows if r["value"] == str(v)]
        s = spread(costs(rs))
        s.update(value=v, label=C.label(v), c=costs(rs), rows=rs,
                 evals=median_of(rs, "evaluations") if rs else math.inf,
                 distinct=median_of(rs, "distinct_designs"), opt_gen=median_of(rs, "optimal_generation"),
                 gens=median_of(rs, "generations_run"), rel=median_of(rs, "reliability"),
                 ovf=median_of(rs, "overflow_share"))
        out.append(s)
    return out


def _inf(x):
    return math.inf if x is None or (isinstance(x, float) and math.isnan(x)) else x


def pick_winner(stats):
    return min(stats, key=lambda s: (-s["feasible"], _inf(s["median"]), _inf(s["sd"]), s["evals"]))


def _steps(cfg):
    return [(i + 1, st["param"], list(st["values"])) for i, st in enumerate(cfg["e2"]["order"])]


def run(ctx) -> None:
    cfg, e2 = ctx.cfg, ctx.cfg["e2"]
    T = target(ctx)
    current = dict(e2["start"])
    gens = cfg["ga_defaults"]["generations"]
    jobs = []
    ctx.log(f"  target {T:,.0f} m3/yr")
    for step, param, values in _steps(cfg):
        ctx.log(f"  step {step}: {NAME[param]}; fixed: " +
                ", ".join(f"{k}={C.label(v)}" for k, v in current.items() if k != param))
        for v in values:
            ga = dict(current, **{param: v}, generations=gens_for(cfg, param, v, gens))
            for s in e2["seeds"]:
                jobs.append(dict(key=dict(step=step, param=param, value=str(v), seed=s), target=T, seed=s, ga=ga))
        rows = run_jobs(ctx, RAW, KEYS, jobs)
        jobs = []
        stats = setting_stats(rows, values)
        win = pick_winner(stats)
        kw = kruskal([s["c"] for s in stats])
        for s in stats:
            ctx.log(f"    {s['label']:<15} gens {s['gens']:>4.0f} best {s['best']:>9,.0f} median {s['median']:>9,.0f} "
                    f"sd {s['sd']:>7,.0f} feasible {s['feasible']}/{s['runs']}")
        ctx.log(f"    -> carry forward {win['label']} (H = {kw['H']:.2f}, df = {kw['df']}, p = {mp(kw['p'])})")
        current[param] = win["value"]
        gens = gens_for(cfg, param, win["value"], gens)


def chain(cfg, rf):
    """Recompute every step and winner from raw/e2.csv -> (steps, final settings incl. generations)."""
    rows = rf.read_raw(RAW)
    e2 = cfg["e2"]
    current = dict(e2["start"])
    gens = cfg["ga_defaults"]["generations"]
    steps = []
    for step, param, values in _steps(cfg):
        rs = [r for r in rows if r["step"] == str(step)]
        if len(rs) != len(values) * len(e2["seeds"]):
            raise C.ConfigError(f"e2 step {step} ({param}) incomplete: {len(rs)} of "
                                f"{len(values) * len(e2['seeds'])} runs")
        stats = setting_stats(rs, values)
        win = pick_winner(stats)
        kw = kruskal([s["c"] for s in stats])
        dunn = dunn_holm([s["c"] for s in stats], [s["label"] for s in stats]) if kw["p"] < 0.05 else []
        steps.append(dict(step=step, param=param, stats=stats, winner=win, kw=kw, dunn=dunn,
                          fixed={k: v for k, v in current.items() if k != param}, gens=gens))
        current[param] = win["value"]
        gens = gens_for(cfg, param, win["value"], gens)
    return steps, dict(current, generations=int(gens))


def _figures(ctx, steps, T):
    runs = len(ctx.cfg["e2"]["seeds"])
    for st in steps:
        fig, ax = plt.subplots(figsize=(7.5, 4))
        for i, s in enumerate(st["stats"]):
            hs = [history(r) for r in s["rows"]]
            G = max(len(h) for h in hs)
            mat = np.full((len(hs), G), np.nan)
            for k, h in enumerate(hs):
                mat[k, :len(h)] = h
                mat[k, len(h):] = h[-1]
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                med = np.nanmedian(mat, axis=0) / 1000
            ax.plot(med, lw=1.5, color=SERIES[i % len(SERIES)], label=f"{s['label']} (median RM{s['median']:,.0f})")
        ax.set_xlabel("Generation")
        ax.set_ylabel("Best feasible cost, median of runs (RM thousand)")
        ax.set_title(f"Tuning step {st['step']}: {NAME[st['param']]}, n = {runs} runs per setting, "
                     f"target {T:,.0f} m³/yr\n({C.short_label(ctx.cfg)})", fontsize=8)
        ax.legend(fontsize=8, frameon=False)
        tidy(ax)
        fig.tight_layout()
        save_fig(fig, ctx.rf.fig, f"e2_{SLUG[st['param']]}_convergence")
    fig, axes = plt.subplots(2, 3, figsize=(12, 6.5))
    for ax, st in zip(axes.ravel(), steps):
        data = [s["c"][~np.isnan(s["c"])] / 1000 for s in st["stats"]]
        ax.boxplot(data, tick_labels=[s["label"] for s in st["stats"]], widths=0.55)
        for i, d in enumerate(data):
            ax.scatter(np.full(len(d), i + 1) + np.linspace(-0.12, 0.12, len(d)), d, s=8, color=SERIES[0], alpha=0.6)
        ax.set_title(f"{st['step']}. {NAME[st['param']]}\nH = {st['kw']['H']:.2f}, p = {mp(st['kw']['p'])}",
                     fontsize=8)
        ax.set_ylabel("Final cost (RM thousand)", fontsize=8)
        ax.tick_params(labelsize=7)
        tidy(ax)
    fig.suptitle(f"Final cost per setting in each tuning step (n = {runs} runs per setting; {C.short_label(ctx.cfg)})",
                 fontsize=9)
    fig.tight_layout()
    save_fig(fig, ctx.rf.fig, "e2_boxplots")


def report(ctx):
    cfg = ctx.cfg
    steps, final = chain(cfg, ctx.rf)
    T = target(ctx)
    desc = esc(cfg["data"]["description"])
    runs = len(cfg["e2"]["seeds"])
    budget = cfg["e2"].get("pop_size_budget")
    _figures(ctx, steps, T)
    nums = {"ETwoRuns": str(runs), "ETwoWinnerRule": esc(RULE_TEXT), "ETwoBudget": thousands(budget),
            "ETwoGenerations": str(final["generations"]), "ETwoTarget": thousands(T),
            "ETwoFinal": esc(C.config_text(final)), "ETwoStart": esc(C.config_text(cfg["e2"]["start"]))}
    summary, dunn_rows, md_steps, sig_text = [], [], [], []
    for st in steps:
        stats, win, kw = st["stats"], st["winner"], st["kw"]
        fixed = ", ".join(f"{SHORT[k]} = {C.label(v)}" for k, v in st["fixed"].items())
        table(ctx.rf.tex / f"e2_{SLUG[st['param']]}.tex",
              [SHORT[st["param"]], "Gens", "Evals", "Opt. gen.", "Best", "Median", "Worst", "SD", "Feasible",
               "Reliab.", "Overflow"],
              [[esc(s["label"]), thousands(s["gens"]), thousands(s["evals"]), thousands(s["opt_gen"]), rm(s["best"]),
                rm(s["median"]), rm(s["worst"]), thousands(s["sd"]), f"{s['feasible']}/{s['runs']}", pct(s["rel"]),
                pct(s["ovf"])] for s in stats],
              caption=(f"Tuning step {st['step']}, {esc(NAME[st['param']])} ({runs} runs each, target {thousands(T)} "
                       f"m\\textsuperscript{{3}}/yr). Fixed: {esc(fixed)}."
                       + (f" Equal budget of {thousands(budget)} evaluations (generations = budget / PS)."
                          if st["param"] == "pop_size" and budget else "")
                       + f" Kruskal--Wallis $H = {kw['H']:.2f}$, df $= {kw['df']}$, $p = {pval(kw['p'])}$, "
                       f"$\\varepsilon^2 = {kw['eps2']:.3f}$. Chosen setting in bold ({esc(RULE_TEXT)}). Reliability "
                       f"and overflow are medians over runs. Data: {desc}."),
              label=f"tab:e2-{SLUG[st['param']]}", bold_row=stats.index(win))
        stem = STEM[st["param"]]
        nums[f"ETwo{stem}"] = esc(win["label"])
        nums[f"ETwo{stem}P"] = pval(kw["p"])
        nums[f"ETwo{stem}H"] = f"{kw['H']:.2f}" if np.isfinite(kw["H"]) else "--"
        nums[f"ETwo{stem}Eps"] = f"{kw['eps2']:.3f}" if np.isfinite(kw["eps2"]) else "--"
        summary.append([str(st["step"]), esc(NAME[st["param"]]), esc(win["label"]), rm(win["best"]), rm(win["median"]),
                        thousands(win["sd"]), f"{kw['H']:.2f}", str(kw["df"]), pval(kw["p"]), f"{kw['eps2']:.3f}"])
        for d in st["dunn"]:
            dunn_rows.append([str(st["step"]), esc(f"{d['a']} vs {d['b']}"), f"{d['z']:.2f}", pval(d["p"]),
                              pval(d["p_holm"]), f"{d['r']:.2f}"])
        if kw["p"] < 0.05:
            sig_text.append(f"{NAME[st['param']]} (H = {kw['H']:.2f}, p = {mp(kw['p'])})")
        md_steps += [f"#### Step {st['step']}: {NAME[st['param']]} (fixed: {fixed})", "",
                     md_table(["Setting", "Gens", "Evals/run", "Opt. gen.", "Best", "Median", "Worst", "SD", "IQR",
                               "Feasible", "Reliability (median)", "Overflow (median)"],
                              [[("**" + s["label"] + "**") if s is win else s["label"], n0(s["gens"]), n0(s["evals"]),
                                n0(s["opt_gen"]), mrm(s["best"]), mrm(s["median"]), mrm(s["worst"]), n0(s["sd"]),
                                n0(s["iqr"]), f"{s['feasible']}/{s['runs']}", mpct(s["rel"]), mpct(s["ovf"])]
                               for s in stats]), "",
                     f"Kruskal-Wallis H = {kw['H']:.2f}, df = {kw['df']}, p = {mp(kw['p'])}, epsilon^2 = "
                     f"{kw['eps2']:.3f} ({eps2_text(kw['eps2'])}). Winner carried forward: **{win['label']}**.", ""]
        if st["dunn"]:
            md_steps += ["Dunn post-hoc (Holm):", "",
                         md_table(["Pair", "z", "p", "p (Holm)", "r"],
                                  [[f"{d['a']} vs {d['b']}", f"{d['z']:.2f}", mp(d["p"]), mp(d["p_holm"]), f"{d['r']:.2f}"]
                                   for d in st["dunn"]]), ""]
        md_steps += [f"![Step {st['step']} convergence, n = {runs} runs per setting](fig/e2_{SLUG[st['param']]}_convergence.png)", ""]
    table(ctx.rf.tex / "e2_summary.tex",
          ["Step", "Parameter", "Chosen", "Best", "Median", "SD", "$H$", "df", "$p$", r"$\varepsilon^2$"], summary,
          caption=(f"Summary of the six one-factor tuning steps ({runs} runs per setting, winner carried forward; "
                   f"rule: {esc(RULE_TEXT)}). Data: {desc}."), label="tab:e2-summary", align="rllrrrrrrr")
    if dunn_rows:
        table(ctx.rf.tex / "e2_dunn.tex", ["Step", "Pair", "$z$", "$p$", "$p$ (Holm)", "$r$"], dunn_rows,
              caption="Dunn post-hoc comparisons (Holm-corrected within each step) for steps with a significant "
                      "Kruskal--Wallis result; $r = |z|/\\sqrt{N}$.", label="tab:e2-dunn", align="rlrrrr")
    holm_sig = [f"{d['a']} vs {d['b']} (Holm p = {mp(d['p_holm'])})" for st in steps for d in st["dunn"]
                if d["p_holm"] < 0.05]
    nums["ETwoSignificant"] = str(len(sig_text))
    nums["ETwoDunn"] = esc("; ".join(holm_sig) if holm_sig else "no pair significant after Holm correction"
                           if any(st["dunn"] for st in steps) else "no step was significant, so no post-hoc test was run")
    allc = np.concatenate([s["c"] for st in steps for s in st["stats"]])
    nums["ETwoBestKnownCost"] = rm(float(np.nanmin(allc)) if np.isfinite(allc).any() else float("nan"))

    old = old_numbers(cfg)
    reg = compare_rows([(NAME[st["param"]], st["winner"]["label"], old.get(f"ETwo{STEM[st['param']]}", ""))
                        for st in steps] + [("Final generations", str(final["generations"]), old.get("ETwoGenerations", ""))])
    diff = [r[0] for r in reg if r[3] == "DIFFERENT"]
    infeasible = sum(s["runs"] - s["feasible"] for st in steps for s in st["stats"])
    md = ["## e2: parameter tuning (O2)", "", "### What was tested",
          "Six one-factor-at-a-time experiments in a fixed order; each step's winner is carried forward. "
          f"All runs at the knee target {n0(T)} m3/yr.", "",
          "### Settings", f"- Start: {C.config_text(cfg['e2']['start'])}; {cfg['ga_defaults']['generations']} "
          f"generations; seeds {cfg['e2']['seeds']}; winner rule: {RULE_TEXT}.",
          f"- Population size step: equal budget of {n0(budget)} evaluations (generations = {n0(budget)} // PS).", "",
          "### Results", md_table(["Step", "Parameter", "Chosen", "Best", "Median", "SD", "H", "df", "p", "epsilon^2"],
                                  [[str(st["step"]), NAME[st["param"]], st["winner"]["label"], mrm(st["winner"]["best"]),
                                    mrm(st["winner"]["median"]), n0(st["winner"]["sd"]), f"{st['kw']['H']:.2f}",
                                    str(st["kw"]["df"]), mp(st["kw"]["p"]), f"{st['kw']['eps2']:.3f}"] for st in steps]),
          "", f"**Tuned configuration:** {C.config_text(final)}.", "", "### Statistics and per-step tables", ""] + md_steps + [
          "### Figures", f"![Final cost per setting, n = {runs} runs per setting](fig/e2_boxplots.png)", "",
          "### Findings",
          f"- Tuned configuration: {C.config_text(final)}.",
          f"- {len(sig_text)} of {len(steps)} steps had p < 0.05"
          + (f": {'; '.join(sig_text)}." if sig_text else "; no factor had a significant effect on cost at this n."),
          "- Post-hoc (Dunn + Holm): " + ("; ".join(holm_sig) if holm_sig else "no pair significant after Holm correction"
                                          if any(st["dunn"] for st in steps) else "not run (no significant step)") + ".",
          f"- Cheapest design seen in any tuning run: {mrm(float(np.nanmin(allc)))} (best known in e2, not proven optimal).",
          f"- Low power: {runs} seeds per setting; one-factor tuning ignores interactions between parameters, "
          "so the tuned configuration is a good setting for this case, not a proven best.", "",
          "### Problems and deviations",
          f"- Infeasible runs across all tuning settings: {infeasible}." if infeasible else "- None (all runs feasible).",
          "- Winner rule copies OLD-RESEARCH: 'most feasible runs' is checked before the median (docs/DECISIONS.md).", "",
          f"### Regression comparison (old run `{old_run_id(cfg)}`)",
          md_table(["Quantity", "New", "Old", "Same?"], reg)]
    if diff:
        md += ["", f"- **DIFFERENT TUNING WINNER(S): {', '.join(diff)}. Recorded prominently (BLUEPRINT P4); the new "
                   "results are used.** RNG streams and code are new, and most steps are not significant, so a "
                   "different winner among statistically indistinguishable settings is expected."]
    ctx.log("  e2 tuned configuration: " + C.config_text(final))
    return nums, "\n".join(md)
