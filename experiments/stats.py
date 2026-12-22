"""Statistics for the experiments: spread, Kruskal-Wallis (tie-corrected) with epsilon-squared,
Dunn post-hoc with Holm correction and rank-biserial-style effect size r = |z| / sqrt(N)."""
from __future__ import annotations

import math

import numpy as np


def spread(c) -> dict:
    """best / median / worst / SD over feasible values (NaN = infeasible)."""
    c = np.asarray(c, dtype=float)
    f = c[~np.isnan(c)]
    return {"best": float(f.min()) if len(f) else math.nan,
            "median": float(np.median(f)) if len(f) else math.nan,
            "worst": float(f.max()) if len(f) else math.nan,
            "sd": float(np.std(f, ddof=1)) if len(f) > 1 else math.nan,
            "iqr": float(np.subtract(*np.percentile(f, [75, 25]))) if len(f) else math.nan,
            "feasible": int(len(f)), "runs": int(len(c))}


def kruskal(groups) -> dict:
    """H (tie-corrected, scipy), df, p, epsilon^2 = H / (n - 1). Identical values everywhere -> H = 0, p = 1."""
    gs = [np.asarray(g, dtype=float) for g in groups]
    gs = [g[~np.isnan(g)] for g in gs]
    df = len(gs) - 1
    n = sum(len(g) for g in gs)
    if df < 1 or any(len(g) == 0 for g in gs):
        return {"H": math.nan, "df": df, "p": math.nan, "eps2": math.nan, "n": n}
    if len({float(x) for g in gs for x in g}) == 1:
        return {"H": 0.0, "df": df, "p": 1.0, "eps2": 0.0, "n": n}
    from scipy.stats import kruskal as kw
    r = kw(*gs)
    H = float(r.statistic)
    return {"H": H, "df": df, "p": float(r.pvalue), "eps2": H / (n - 1) if n > 1 else math.nan, "n": n}


def eps2_text(e: float) -> str:
    """Conventional labels for epsilon-squared (Tomczak & Tomczak, 2014)."""
    if isinstance(e, float) and math.isnan(e):
        return "n/a"
    return "negligible" if e < 0.01 else "small" if e < 0.08 else "medium" if e < 0.26 else "large"


def dunn_holm(groups, names) -> list[dict]:
    """Dunn's z on pooled ranks (tie-corrected variance), two-sided p, Holm-adjusted p, effect r."""
    from scipy.stats import norm, rankdata
    gs = [np.asarray(g, dtype=float) for g in groups]
    gs = [g[~np.isnan(g)] for g in gs]
    allv = np.concatenate(gs)
    n = len(allv)
    ranks = rankdata(allv)
    _, t = np.unique(allv, return_counts=True)
    var = n * (n + 1) / 12.0 - float(np.sum(t ** 3 - t)) / (12.0 * (n - 1))
    means, i0 = [], 0
    for g in gs:
        means.append(float(ranks[i0:i0 + len(g)].mean()))
        i0 += len(g)
    pairs = []
    for a in range(len(gs)):
        for b in range(a + 1, len(gs)):
            se = math.sqrt(max(var, 0.0) * (1 / len(gs[a]) + 1 / len(gs[b])))
            z = (means[a] - means[b]) / se if se > 0 else 0.0
            pairs.append({"a": names[a], "b": names[b], "z": z, "p": float(2 * norm.sf(abs(z))),
                          "r": abs(z) / math.sqrt(n)})
    order = sorted(range(len(pairs)), key=lambda i: pairs[i]["p"])
    m, running = len(pairs), 0.0
    for k, i in enumerate(order):
        running = max(running, min(1.0, (m - k) * pairs[i]["p"]))
        pairs[i]["p_holm"] = running
    return pairs
