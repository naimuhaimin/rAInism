"""TEST FIXTURES ONLY: the demo site/catalogue of the worked example and synthetic rainfall.
Never used for reported results (real runs use the JPS 2024 series)."""
from __future__ import annotations

import numpy as np

from .inputs import Catalogue, Site

DEMO_AREA = [1200, 800, 1500, 950, 700, 1100, 900, 1300]
DEMO_DIST = [[15, 40, 85], [30, 25, 60], [50, 10, 45], [12, 55, 90],
             [65, 35, 20], [70, 15, 30], [80, 20, 25], [95, 50, 10]]


def demo_site() -> Site:
    """OLD-RESEARCH rwh_proto/inputs.py demo_site(): runoff 0.85, first flush 1 mm,
    demand 300 occupants x 20 L + 2000 m2 garden x 5 L/m2 = 6 + 10 = 16 m3/day."""
    demand = 300 * 20.0 / 1000.0 + 2000.0 * 5.0 / 1000.0
    return Site(roof_area=np.array(DEMO_AREA, dtype=float), dist=np.array(DEMO_DIST, dtype=float),
                demand_m3d=demand, runoff=0.85, first_flush_mm=1.0, budget_rm=150_000.0)


def demo_catalogue() -> Catalogue:
    """5, 10, ..., 60 m3; RM400/m3; RM50/m pipe; RM1,500 per connection (illustrative)."""
    return Catalogue(vol_table_m3=5.0 * (np.arange(12) + 1), price_per_m3=400.0, c_pipe=50.0, c_conn=1500.0)


def synthetic_rainfall(days: int = 365, annual_mm: float = 2500.0, p_wet_after_dry: float = 0.45,
                       p_wet_after_wet: float = 0.65, seed: int = 0) -> np.ndarray:
    """SYNTHETIC daily rain (two-state Markov wet/dry, gamma depths, rescaled to annual_mm).
    Test fixture only."""
    rng = np.random.default_rng(seed)
    wet = np.zeros(days, dtype=bool)
    for d in range(1, days):
        wet[d] = rng.uniform() < (p_wet_after_wet if wet[d - 1] else p_wet_after_dry)
    depth = np.where(wet, rng.gamma(shape=0.7, scale=15.0, size=days), 0.0)
    depth *= (annual_mm * days / 365.0) / max(depth.sum(), 1e-9)
    return depth
