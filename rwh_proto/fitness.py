"""Cost and daily yield-after-spillage (YAS) water balance (Fewkes & Butler, 2000).

Per built tank j and day t:
    Q[t] = runoff x A_j x max(0, rain[t] - first_flush_mm) / 1000      inflow (m3)
    Y[t] = min(D_j, S[t-1])                                            supply from yesterday's storage
    S[t] = min(S[t-1] + Q[t], V_j) - Y[t]                              spill first, then take supply
    O[t] = max(0, S[t-1] + Q[t] - V_j)                                 overflow
D_j = site demand x A_j / sum(A): demand split by connected roof area (stated assumption).
Tanks start empty. Annual figures divide totals by (days / 365) (OLD-RESEARCH convention).
Reliability is volumetric for the whole site: total supplied / total demand.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .chromosome import decode
from .inputs import Catalogue, Site


def cost_breakdown(x, site: Site, cat: Catalogue) -> dict:
    d = decode(x, site.n_roofs, site.n_tanks)
    volumes = np.where(d.built, cat.vol_table_m3[d.v], 0.0)
    tank = float(volumes.sum()) * cat.price_per_m3
    pipe_len = float(np.sum(d.c * site.dist[np.arange(site.n_roofs), d.t]))
    pipe = cat.c_pipe * pipe_len
    conn = cat.c_conn * float(d.c.sum())
    return {"tank": tank, "tank_volume_m3": float(volumes.sum()), "pipe": pipe, "pipe_length_m": pipe_len,
            "connection": conn, "n_connected": int(d.c.sum()), "total": tank + pipe + conn}


def cost(x, site: Site, cat: Catalogue) -> float:
    return cost_breakdown(x, site, cat)["total"]


def connected_area(x, site: Site) -> np.ndarray:
    d = decode(x, site.n_roofs, site.n_tanks)
    A = np.zeros(site.n_tanks)
    np.add.at(A, d.t[d.c == 1], site.roof_area[d.c == 1])
    return A


@dataclass
class SimResult:
    inflow: np.ndarray       # (T, M) m3/day
    supply: np.ndarray       # (T, M)
    overflow: np.ndarray     # (T, M)
    storage: np.ndarray      # (T, M) end of day
    demand: np.ndarray       # (T, M)
    volume: np.ndarray       # (M,) m3 (0 if not built)
    area: np.ndarray         # (M,) connected roof area
    max_balance_error: float


def simulate(x, site: Site, cat: Catalogue, rain_mm, s0=None) -> SimResult:
    """Full daily balance, vectorised over tanks."""
    rain = np.asarray(rain_mm, dtype=float)
    d = decode(x, site.n_roofs, site.n_tanks)
    A = connected_area(x, site)
    V = np.where(d.built, cat.vol_table_m3[d.v], 0.0)
    T, M = len(rain), site.n_tanks
    share = A / A.sum() if A.sum() > 0 else np.zeros(M)
    Dj = site.demand_m3d * share
    Q = site.runoff * np.outer(np.maximum(0.0, rain - site.first_flush_mm), A) / 1000.0
    S_prev = np.zeros(M) if s0 is None else np.asarray(s0, dtype=float).copy()
    Y = np.zeros((T, M)); O = np.zeros((T, M)); S = np.zeros((T, M))
    err = 0.0
    for t in range(T):
        y = np.minimum(Dj, S_prev)
        filled = S_prev + Q[t]
        kept = np.minimum(filled, V)
        o = filled - kept
        s = kept - y
        err = max(err, float(np.max(np.abs(Q[t] - y - o - (s - S_prev)))) if M else 0.0)
        Y[t], O[t], S[t] = y, o, s
        S_prev = s
    return SimResult(inflow=Q, supply=Y, overflow=O, storage=S, demand=np.tile(Dj, (T, 1)),
                     volume=V, area=A, max_balance_error=err)


def supply_total(x, site: Site, cat: Catalogue, rain_mm) -> float:
    """Total supply over the series (m3), same balance as `simulate`, plain floats for GA speed."""
    d = decode(x, site.n_roofs, site.n_tanks)
    A = connected_area(x, site).tolist()
    A_tot = sum(A)
    if A_tot <= 0:
        return 0.0
    ff, phi, dem = site.first_flush_mm, site.runoff, site.demand_m3d
    net = [r - ff if r > ff else 0.0 for r in np.asarray(rain_mm, dtype=float).tolist()]
    total = 0.0
    for j in range(site.n_tanks):
        if A[j] <= 0:
            continue
        V = float(cat.vol_table_m3[d.v[j]])
        D = dem * A[j] / A_tot
        k = phi * A[j] / 1000.0
        S = 0.0
        for r in net:
            y = D if D < S else S
            f = S + k * r
            S = (f if f < V else V) - y
            total += y
    return total


def evaluate(x, site: Site, cat: Catalogue, rain_mm) -> dict:
    """Everything a report needs about one design."""
    rain = np.asarray(rain_mm, dtype=float)
    years = len(rain) / 365.0
    r = simulate(x, site, cat, rain)
    cb = cost_breakdown(x, site, cat)
    supplied, demanded = float(r.supply.sum()), site.demand_m3d * len(rain)
    inflow, overflow = float(r.inflow.sum()), float(r.overflow.sum())
    tanks = []
    for j in range(site.n_tanks):
        tanks.append({"tank": site.tank_ids[j], "built": bool(r.volume[j] > 0 or r.area[j] > 0),
                      "volume_m3": float(r.volume[j]), "area_m2": float(r.area[j]),
                      "supply_m3yr": float(r.supply[:, j].sum()) / years,
                      "overflow_m3yr": float(r.overflow[:, j].sum()) / years,
                      "inflow_m3yr": float(r.inflow[:, j].sum()) / years})
    return {"cost": cb["total"], "cost_breakdown": cb,
            "supply_m3yr": supplied / years,
            "demand_m3yr": demanded / years,
            "reliability": supplied / demanded if demanded > 0 else float("nan"),
            "inflow_m3yr": inflow / years,
            "overflow_m3yr": overflow / years,
            "overflow_share": overflow / inflow if inflow > 0 else float("nan"),
            "budget_rm": site.budget_rm,
            "tanks": tanks,
            "max_balance_error": r.max_balance_error}
