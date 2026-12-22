"""Chromosome of length 2N + M:  [c1, t1, ..., cN, tN | V1, ..., VM]

  ci in {0, 1}      roof i connected?
  ti in {1..M}      tank site roof i drains into (dormant when ci = 0)
  Vj in {0..L-1}    index into the volume table (0-based)
A tank site with no connected roof is not built (its V gene is dormant).
No tank-type gene (decision D1) and no end-use genes.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def length(n_roofs: int, n_tanks: int) -> int:
    return 2 * n_roofs + n_tanks


@dataclass
class Design:
    c: np.ndarray          # (N,) 0/1
    t: np.ndarray          # (N,) 0-based tank index
    v: np.ndarray          # (M,) volume level index
    built: np.ndarray      # (M,) bool: tank site has at least one connected roof


def decode(x, n_roofs: int, n_tanks: int) -> Design:
    N, M = n_roofs, n_tanks
    x = np.asarray(x)
    if len(x) != length(N, M):
        raise ValueError(f"chromosome length {len(x)} != 2N + M = {length(N, M)}")
    c = np.rint(x[0:2 * N:2]).astype(int)
    t = np.rint(x[1:2 * N:2]).astype(int) - 1
    v = np.rint(x[2 * N:]).astype(int)
    built = np.zeros(M, dtype=bool)
    built[t[c == 1]] = True
    return Design(c=c, t=t, v=v, built=built)


def repair(x, n_roofs: int, n_tanks: int, n_levels: int) -> np.ndarray:
    """Round and clip every gene into its domain. Dormant genes are left as they are."""
    y = np.rint(np.asarray(x, dtype=float))
    N, M = n_roofs, n_tanks
    y[0:2 * N:2] = np.clip(y[0:2 * N:2], 0, 1)
    y[1:2 * N:2] = np.clip(y[1:2 * N:2], 1, M)
    y[2 * N:] = np.clip(y[2 * N:], 0, n_levels - 1)
    return y


def phenotype_key(x, n_roofs: int, n_tanks: int) -> tuple:
    """The physical design, dormant genes ignored: (tank of each roof or -1, volume of each built tank or -1)."""
    d = decode(x, n_roofs, n_tanks)
    return tuple(np.where(d.c == 1, d.t, -1).tolist()) + tuple(np.where(d.built, d.v, -1).tolist())


def random_individual(rng, n_roofs: int, n_tanks: int, n_levels: int) -> np.ndarray:
    """Connect bits use a per-individual rate p ~ U(0,1) so a population spans small to large
    designs (OLD-RESEARCH behaviour)."""
    N, M = n_roofs, n_tanks
    p = rng.uniform(0, 1)
    c = (rng.uniform(size=N) < p).astype(float)
    t = rng.integers(1, M + 1, size=N).astype(float)
    v = rng.integers(0, n_levels, size=M).astype(float)
    return np.concatenate([np.column_stack([c, t]).ravel(), v])


def init_population(n_pop: int, n_roofs: int, n_tanks: int, n_levels: int, rng,
                    max_tries_per_member: int = 1000) -> np.ndarray:
    """Random population with no two members building the same physical design."""
    pop, seen = [], set()
    tries = 0
    while len(pop) < n_pop:
        x = random_individual(rng, n_roofs, n_tanks, n_levels)
        tries += 1
        k = phenotype_key(x, n_roofs, n_tanks)
        if k in seen:
            if tries > max_tries_per_member * n_pop:
                raise RuntimeError("could not build enough distinct designs")
            continue
        seen.add(k)
        pop.append(x)
    return np.array(pop)


def describe(x, site, cat=None) -> list[dict]:
    """Per tank site: id, built, volume, connected roof ids."""
    d = decode(x, site.n_roofs, site.n_tanks)
    out = []
    for j in range(site.n_tanks):
        roofs = [site.roof_ids[i] for i in range(site.n_roofs) if d.c[i] == 1 and d.t[i] == j]
        vol = float(cat.vol_table_m3[d.v[j]]) if (cat is not None and d.built[j]) else 0.0
        out.append({"tank": site.tank_ids[j], "built": bool(d.built[j]), "volume_m3": vol, "roofs": roofs})
    return out
