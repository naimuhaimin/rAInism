"""Site, catalogue, demand and rainfall inputs.

The case-study site layout is ASSUMED and all prices are ILLUSTRATIVE. Rainfall for real runs is
the cleaned JPS 2024 daily series (data/clean). Synthetic rainfall lives in `fixtures.py` and is
a test fixture only.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


@dataclass
class Site:
    """N roofs x M candidate tank sites."""
    roof_area: np.ndarray            # (N,) m2
    dist: np.ndarray                 # (N, M) m, pipe length roof i -> tank site j
    demand_m3d: float                # daily site demand placed on rainwater (fixed input)
    runoff: float = 1.0              # runoff coefficient
    first_flush_mm: float = 1.0      # depth deducted from every day's rain (first flush + losses)
    budget_rm: float = 150_000.0
    roof_ids: list = field(default_factory=list)
    tank_ids: list = field(default_factory=list)

    def __post_init__(self):
        self.roof_area = np.asarray(self.roof_area, dtype=float)
        self.dist = np.asarray(self.dist, dtype=float)
        if self.dist.ndim != 2 or self.dist.shape[0] != len(self.roof_area):
            raise ValueError("dist must be an N x M table with one row per roof")
        if not self.roof_ids:
            self.roof_ids = [f"R{i + 1}" for i in range(self.n_roofs)]
        if not self.tank_ids:
            self.tank_ids = [f"T{j + 1}" for j in range(self.n_tanks)]

    @property
    def n_roofs(self) -> int:
        return self.dist.shape[0]

    @property
    def n_tanks(self) -> int:
        return self.dist.shape[1]

    def subset(self, n_roofs: int, n_tanks: int) -> "Site":
        """The first n_roofs roofs and first n_tanks tank sites (small validation sites)."""
        return Site(self.roof_area[:n_roofs].copy(), self.dist[:n_roofs, :n_tanks].copy(),
                    demand_m3d=self.demand_m3d, runoff=self.runoff, first_flush_mm=self.first_flush_mm,
                    budget_rm=self.budget_rm, roof_ids=self.roof_ids[:n_roofs], tank_ids=self.tank_ids[:n_tanks])


@dataclass
class Catalogue:
    vol_table_m3: np.ndarray         # volume level index -> m3
    price_per_m3: float              # RM per m3 of tank volume (one tank type, decision D1)
    c_pipe: float                    # RM per metre of pipe
    c_conn: float                    # RM per connected roof

    def __post_init__(self):
        self.vol_table_m3 = np.asarray(self.vol_table_m3, dtype=float)

    @property
    def n_levels(self) -> int:
        return len(self.vol_table_m3)


def msma_demand_m3d(workers: float, flushes_per_worker_day: float, litres_per_flush: float,
                    garden_minutes_per_day: float, garden_litres_per_minute: float,
                    serve_toilet: bool = True, serve_garden: bool = True) -> float:
    """MSMA 2nd ed. (DID, 2012) Table 6.1 / Example 6.B2 industrial archetype, m3/day."""
    toilet = workers * flushes_per_worker_day * litres_per_flush / 1000.0
    garden = garden_minutes_per_day * garden_litres_per_minute / 1000.0
    return toilet * bool(serve_toilet) + garden * bool(serve_garden)


def load_site_csv(path, **params) -> Site:
    """Site file: roof_id, area_m2, d_T1_m, d_T2_m, ... (one row per roof; '#' lines are comments).
    `params` are the other Site fields (demand_m3d is required)."""
    import pandas as pd
    df = pd.read_csv(path, comment="#", skipinitialspace=True)
    dcols = [c for c in df.columns if c.startswith("d_")]
    if not dcols:
        raise ValueError("no distance columns (d_T1_m, d_T2_m, ...) found")
    dist = df[dcols].to_numpy(dtype=float)
    area = df["area_m2"].to_numpy(dtype=float)
    if np.isnan(dist).any():
        raise ValueError("distance table has blanks")
    if (dist <= 0).any():
        raise ValueError("all distances must be > 0 m")
    if (area <= 0).any():
        raise ValueError("all roof areas must be > 0 m2")
    roof_ids = [str(r) for r in df["roof_id"]] if "roof_id" in df.columns else []
    tank_ids = [c[2:].rsplit("_", 1)[0] for c in dcols]
    return Site(roof_area=area, dist=dist, roof_ids=roof_ids, tank_ids=tank_ids, **params)


def load_rainfall(path, column: str = "rain_mm") -> np.ndarray:
    """Daily rainfall (mm) from a cleaned CSV. Refuses missing or negative values (never interpolated)."""
    import pandas as pd
    df = pd.read_csv(Path(path))
    if column not in df.columns:
        raise ValueError(f"rainfall CSV has no column {column!r}")
    rain = df[column].to_numpy(dtype=float)
    if np.isnan(rain).any() or (rain < 0).any():
        raise ValueError("rainfall CSV has missing or negative values; clean it first (no interpolation)")
    return rain
