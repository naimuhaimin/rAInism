"""Exhaustive search on small sites: every distinct physical design, and the exact optimum."""
from __future__ import annotations

import itertools
from math import comb

import numpy as np


def count_designs(n_roofs: int, n_tanks: int, n_levels: int) -> int:
    """Distinct physical designs = sum over s = 0..M of C(M, s) L^s * surj(N -> s tanks or off), where
    every one of the s used tanks gets at least one roof:
        sum_s C(M,s) L^s sum_{j=0..s} (-1)^j C(s,j) (s-j+1)^N."""
    N, M, L = n_roofs, n_tanks, n_levels
    return sum(comb(M, s) * L ** s * sum((-1) ** j * comb(s, j) * (s - j + 1) ** N for j in range(s + 1))
               for s in range(M + 1))


def iter_designs(n_roofs: int, n_tanks: int, n_levels: int):
    """Yield one chromosome per distinct design (dormant genes fixed: t = 1, V = 0)."""
    N, M, L = n_roofs, n_tanks, n_levels
    roof_states = [(0, 1)] + [(1, j) for j in range(1, M + 1)]
    for roofs in itertools.product(roof_states, repeat=N):
        used = {t for c, t in roofs if c == 1}
        opts = [range(L) if j in used else (0,) for j in range(1, M + 1)]
        for vols in itertools.product(*opts):
            yield np.array([g for pair in roofs for g in pair] + list(vols), dtype=float)


def enumerate_all(ev) -> np.ndarray:
    """(cost, annual supply) of every distinct design, rows in `iter_designs` order."""
    s = ev.site
    return np.array([ev(x) for x in iter_designs(s.n_roofs, s.n_tanks, ev.cat.n_levels)])


def exact_min_cost(all_cs: np.ndarray, target: float, budget: float) -> float:
    ok = (all_cs[:, 1] >= target) & (all_cs[:, 0] <= budget)
    return float(all_cs[ok, 0].min()) if ok.any() else float("nan")
