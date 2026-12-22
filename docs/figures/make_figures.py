"""Source of Figure 3.2 (system architecture) and Figure 3.3 (19-gene chromosome).

    python docs/figures/make_figures.py [--run runs/<id>]

Operator settings and the example chromosome are READ from the named P4 run (default: results/case_study/
SOURCE_RUN.txt), never typed by hand. Figure 3.2 includes the web system (P7, docs/USER_SYSTEM.md)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon  # noqa: E402

from experiments import config as C  # noqa: E402
from experiments.core import costs  # noqa: E402
from experiments.runfolder import RunFolder  # noqa: E402
from experiments.settings import read as read_settings  # noqa: E402

INK, MUTED, LINE, BLUE, BLUE_SOFT, GREEN_SOFT = "#26215C", "#5F5E5A", "#B4B2A9", "#185FA5", "#E6F1FB", "#E1F5EE"


def box(ax, x, y, w, h, title, body="", fc="white", ec=LINE, lw=1.2):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.12", fc=fc, ec=ec, lw=lw))
    ax.text(x + w / 2, y + h - 0.32, title, ha="center", va="top", fontsize=10.5, weight="bold", color=INK)
    if body:
        ax.text(x + w / 2, y + h - 0.72, body, ha="center", va="top", fontsize=8.8, color=MUTED, linespacing=1.35)


def arrow(ax, p, q):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=11, color=LINE, lw=1.2))


def figure_3_2(tuned: dict, out: Path):
    fig, ax = plt.subplots(figsize=(13.5, 13.4))
    ax.set_xlim(0, 13.5)
    ax.set_ylim(0, 13.4)
    ax.axis("off")
    # web system layer (P7): users reach the GA and the GenAI layer only through the server
    ax.add_patch(FancyBboxPatch((0.2, 10.75), 13.1, 1.95, boxstyle="round,pad=0,rounding_size=0.15", fc="none",
                                ec=LINE, ls="--", lw=1.2))
    ax.text(0.45, 12.55, "Web system (Flask + SQLite): users reach the GA and Generative AI through it", fontsize=11.5,
            weight="bold", color=INK, va="top")
    box(ax, 0.45, 10.95, 3.0, 1.25, "Browser", "designer page (server mode),\nrun and result pages")
    box(ax, 3.85, 10.95, 5.2, 1.25, "Server", "accounts, sites, runs, explanations, activity log;\nscrypt, CSRF, login throttling, per-user data")
    box(ax, 9.45, 10.95, 3.45, 1.25, "API keys", "only on the server (.env);\nnever sent to the browser")
    arrow(ax, (3.45, 11.57), (3.85, 11.57))
    arrow(ax, (9.05, 11.57), (9.45, 11.57))
    arrow(ax, (6.45, 10.95), (6.45, 10.5))
    ax.text(0.3, 13.1, "The GA finds the cheapest design meeting the target; Generative AI explains it",
            fontsize=13, weight="bold", color=INK, va="top")
    inputs = [("Site data", "N roof areas,\nN x M pipe distances\n(assumed case study 8 x 3)"),
              ("Rainfall", "JPS 2024 daily series,\nSg. Klang di Taman Sri Muda\n(cleaned, not interpolated)"),
              ("Demand", "MSMA 2012 archetype:\ntoilet flushing\n+ garden"),
              ("Prices", "tank RM/m3, pipe RM/m,\nconnection RM/roof\n(illustrative)"),
              ("Constraints", "supply >= target T\n(knee, D2)\ncost <= budget")]
    for k, (t, b) in enumerate(inputs):
        x = 0.3 + k * 2.62
        box(ax, x, 9.0, 2.4, 1.45, t, b)
        arrow(ax, (x + 1.2, 9.0), (x + 1.2, 8.45))
    ax.add_patch(FancyBboxPatch((0.2, 3.5), 13.1, 4.9, boxstyle="round,pad=0,rounding_size=0.15", fc="none",
                                ec=LINE, ls="--", lw=1.2))
    ax.text(0.45, 8.2, "O1 + O2: single-objective genetic algorithm (operators tuned in O2)", fontsize=11.5,
            weight="bold", color=INK, va="top")
    lab = C.label
    row1 = [("Population", f"{tuned['pop_size']} random 19-gene\nchromosomes,\nno duplicate designs"),
            ("Evaluate", "cost(x); supply(x) from a\ndaily yield-after-spillage\nbalance per tank"),
            ("Selection", f"{lab(tuned['selection'])}\nfeasible beats infeasible\n(Deb, 2000)"),
            ("Crossover", f"{lab(tuned['crossover'])}\nprobability PC = {tuned['p_crossover']}")]
    xs = [0.45, 3.65, 6.85, 10.05]
    for x, (t, b) in zip(xs, row1):
        box(ax, x, 5.95, 2.85, 1.65, t, b)
    for a, b_ in zip(xs, xs[1:]):
        arrow(ax, (a + 2.85, 6.78), (b_, 6.78))
    box(ax, 10.05, 4.15, 2.85, 1.35, "Mutation", f"{lab(tuned['mutation'])}\nprobability PM = {tuned['p_mutation']}")
    arrow(ax, (11.47, 5.95), (11.47, 5.5))
    box(ax, 6.85, 4.15, 2.85, 1.35, "Elitism", "keep best 2,\nremove duplicate designs")
    arrow(ax, (10.05, 4.82), (9.7, 4.82))
    ax.add_patch(Polygon([[5.05, 5.5], [6.25, 4.82], [5.05, 4.14], [3.85, 4.82]], closed=True, fc="white", ec=LINE, lw=1.2))
    ax.text(5.05, 4.82, "Stop?", ha="center", va="center", fontsize=10.5, weight="bold", color=INK)
    ax.text(5.05, 3.98, f"fixed {tuned['generations']} generations (D4)", ha="center", va="top", fontsize=8.8, color=MUTED)
    arrow(ax, (6.85, 4.82), (6.25, 4.82))
    arrow(ax, (5.05, 5.5), (5.05, 5.95))
    ax.text(5.15, 5.7, "no", fontsize=9, color=MUTED)
    box(ax, 0.45, 4.15, 2.85, 1.35, "Best design", "roofs -> tank sites,\ntank sizes, cost", fc=BLUE_SOFT, ec=BLUE, lw=1.8)
    arrow(ax, (3.85, 4.82), (3.3, 4.82))
    ax.text(3.45, 5.0, "yes", fontsize=9, color=MUTED)
    ax.add_patch(FancyBboxPatch((0.2, 0.3), 13.1, 2.95, boxstyle="round,pad=0,rounding_size=0.15", fc="none",
                                ec=LINE, ls="--", lw=1.2))
    ax.text(13.05, 3.05, "O3: Generative AI explanation (hosted LLMs)", fontsize=11.5, weight="bold", color=INK,
            va="top", ha="right")
    row3 = [("Fact sheet", "every number computed\nand rounded by Python"),
            ("LLM rewrite", "persona prompt:\nengineer, manager,\nnon-technical approver"),
            ("Number validator", "every number and the\ndesign claim checked;\nretry once, else template"),
            ("Explanation", "layout drawing +\nverified plain-language\ntext per reader")]
    for x, (t, b) in zip(xs, row3):
        box(ax, x, 0.55, 2.85, 1.85, t, b, fc=GREEN_SOFT if t == "Number validator" else "white")
    for a, b_ in zip(xs, xs[1:]):
        arrow(ax, (a + 2.85, 1.47), (b_, 1.47))
    arrow(ax, (1.87, 4.15), (1.87, 2.4))
    ax.text(6.75, 0.08, f"Tuned operators read from run {tuned['_run']}. {C.HONESTY}.", ha="center", fontsize=8,
            color=MUTED)
    fig.savefig(out / "Figure_3.2_System_architecture.png", dpi=200, bbox_inches="tight")
    fig.savefig(out / "Figure_3.2_System_architecture.pdf", bbox_inches="tight")
    plt.close(fig)


def figure_3_3(x: list[int], site, cat, run: str, out: Path):
    N, M = site.n_roofs, site.n_tanks
    fig, ax = plt.subplots(figsize=(14, 5.0))
    L = 2 * N + M
    ax.set_xlim(-0.5, L + 2.6)
    ax.set_ylim(-2.1, 2.4)
    ax.axis("off")
    ax.set_title(f"Chromosome of {L} integer genes (2N + M, N = {N} roofs, M = {M} tank sites): the cheapest design "
                 f"of the final runs", fontsize=11.5, color=INK, loc="left")
    for g in range(L):
        roof = g < 2 * N
        pos = g + (0.6 if not roof else 0)
        fc = ("#EEEDFE" if g % 2 == 0 else "#F6F5FE") if roof else "#E1F5EE"
        ax.add_patch(FancyBboxPatch((pos, 0), 0.92, 0.95, boxstyle="round,pad=0,rounding_size=0.06", fc=fc, ec=LINE))
        ax.text(pos + 0.46, 0.47, str(x[g]), ha="center", va="center", fontsize=12, weight="bold", color=INK)
        name = (f"c{g // 2 + 1}" if g % 2 == 0 else f"t{g // 2 + 1}") if roof else f"V{g - 2 * N + 1}"
        ax.text(pos + 0.46, 1.12, name, ha="center", fontsize=9, color=MUTED)
    ax.plot([2 * N + 0.3, 2 * N + 0.3], [-0.1, 1.05], color=INK, lw=1.5)
    for i in range(N):
        c, t = x[2 * i], x[2 * i + 1]
        txt = f"{site.roof_ids[i]} -> {site.tank_ids[t - 1]}" if c == 1 else f"{site.roof_ids[i]} off"
        ax.text(2 * i + 0.96, -0.35, txt, ha="center", fontsize=8.5, color=INK if c == 1 else MUTED,
                style="normal" if c == 1 else "italic")
    used = {x[2 * i + 1] - 1 for i in range(N) if x[2 * i] == 1}
    for j in range(M):
        pos = 2 * N + j + 0.6
        txt = f"{cat.vol_table_m3[x[2 * N + j]]:.0f} m3" if j in used else "not built"
        ax.text(pos + 0.46, -0.35, txt, ha="center", fontsize=8.5, color=INK if j in used else MUTED)
    ax.text(0, 1.75, "Roof genes: ci in {0, 1} = roof i connected; ti in {1..M} = its tank site (dormant if ci = 0)",
            fontsize=9.5, color=INK)
    ax.text(2 * N + 0.6, 1.75, f"Volume genes: index into\n{len(cat.vol_table_m3)} sizes "
            f"({cat.vol_table_m3[0]:.0f}-{cat.vol_table_m3[-1]:.0f} m3)", fontsize=9.5, color=INK, va="bottom")
    ax.text(0, -1.2, "A tank site with no connected roof is not built, so its volume gene is dormant. No tank-type gene "
            "(D1) and no end-use genes.", fontsize=9.5, color=MUTED)
    ax.text(0, -1.75, f"Example read from run {run} (cheapest e3 run). {C.HONESTY}.", fontsize=8.5, color=MUTED)
    fig.savefig(out / "Figure_3.3_Chromosome_representation.png", dpi=200, bbox_inches="tight")
    fig.savefig(out / "Figure_3.3_Chromosome_representation.pdf", bbox_inches="tight")
    plt.close(fig)


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--run", default=None)
    a = p.parse_args(argv)
    name = Path(a.run).name if a.run else (ROOT / "results" / "case_study" / "SOURCE_RUN.txt").read_text().strip()
    rf = RunFolder.open(ROOT / "runs" / name)
    tuned, _ = read_settings(rf, "e3")
    tuned["_run"] = name
    cfg = C.load(ROOT / "configs" / "case_study.yaml")
    e3 = rf.read_raw("e3")
    c = costs(e3)
    best = e3[int(min(range(len(c)), key=lambda i: c[i]))]
    x = [int(g) for g in best["chromosome"].split()]
    figure_3_2(tuned, HERE)
    figure_3_3(x, C.build_site(cfg), C.build_catalogue(cfg), name, HERE)
    print("wrote Figure 3.2 and 3.3 (PNG + PDF) to", HERE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
