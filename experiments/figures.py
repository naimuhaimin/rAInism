"""Figure helpers: PNG 200 dpi + PDF, fixed colours, site layout drawing."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from rwh_proto.chromosome import decode  # noqa: E402

PURPLE, GREY, LIGHT, ORANGE, GREEN, BLUE = "#534AB7", "#888780", "#B4B2A9", "#D85A30", "#0F6E56", "#185FA5"
SERIES = [PURPLE, ORANGE, GREEN, BLUE, "#A32D2D", "#BA7517"]


def save_fig(fig, fig_dir, name: str) -> None:
    fig.savefig(Path(fig_dir) / f"{name}.pdf")
    fig.savefig(Path(fig_dir) / f"{name}.png", dpi=200)
    plt.close(fig)


def tidy(ax) -> None:
    ax.spines[["top", "right"]].set_visible(False)


def draw_layout(x, site, cat, title: str, fig_dir, name: str, footer: str = "") -> None:
    """Roofs on top, tank sites below; a line (with pipe length) for every connected roof."""
    d = decode(x, site.n_roofs, site.n_tanks)
    N, M = site.n_roofs, site.n_tanks
    fig, ax = plt.subplots(figsize=(max(9, 1.1 * N), 4.6))
    rx, tx = np.linspace(0.06, 0.94, N), np.linspace(0.18, 0.82, M)
    for i in range(N):
        on = d.c[i] == 1
        if on:
            j = d.t[i]
            ax.plot([rx[i], tx[j]], [0.78, 0.30], color=PURPLE, lw=1.5, zorder=1)
            ax.text((rx[i] + tx[j]) / 2, 0.54, f"{site.dist[i, j]:.0f} m", fontsize=7, color="#3C3489",
                    ha="center", bbox=dict(fc="white", ec="none", pad=0.5))
        ax.add_patch(plt.Rectangle((rx[i] - 0.045, 0.78), 0.09, 0.14, fc="#EEEDFE" if on else "#F1EFE8",
                                   ec=PURPLE if on else GREY, ls="-" if on else "--", lw=0.8, zorder=2))
        ax.text(rx[i], 0.865, site.roof_ids[i], ha="center", fontsize=9, zorder=3)
        ax.text(rx[i], 0.81, f"{site.roof_area[i]:.0f} m²", ha="center", fontsize=7, zorder=3)
    for j in range(M):
        b = bool(d.built[j])
        ax.add_patch(plt.Rectangle((tx[j] - 0.09, 0.10), 0.18, 0.20, fc="#E1F5EE" if b else "#F1EFE8",
                                   ec=GREEN if b else GREY, ls="-" if b else "--", lw=0.8, zorder=2))
        ax.text(tx[j], 0.235, site.tank_ids[j], ha="center", fontsize=10, zorder=3)
        ax.text(tx[j], 0.15, f"{cat.vol_table_m3[d.v[j]]:.0f} m³" if b else "not built", ha="center",
                fontsize=8, zorder=3)
    ax.set_xlim(0, 1)
    ax.set_ylim(0.0, 1.0)
    ax.axis("off")
    ax.set_title(title, fontsize=10)
    if footer:
        ax.text(0.5, 0.02, footer, ha="center", fontsize=7, color=GREY)
    fig.tight_layout()
    save_fig(fig, fig_dir, name)
