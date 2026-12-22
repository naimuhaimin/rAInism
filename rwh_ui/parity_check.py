"""JS vs Python parity (needs Node.js): cost, supply, overflow and inflow of 200 random case-study designs on the
real JPS 2024 series, plus the worked example on the demo fixture.   python rwh_ui/parity_check.py"""
import json
import pathlib
import subprocess
import sys
import tempfile

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments import config as C  # noqa: E402
from rwh_proto.chromosome import init_population  # noqa: E402
from rwh_proto.fitness import cost_breakdown, simulate  # noqa: E402


def main(n: int = 200) -> int:
    cfg = C.load(ROOT / "configs" / "case_study.yaml")
    site, cat, rain = C.build_site(cfg), C.build_catalogue(cfg), C.build_rain(cfg)
    cases = []
    for x in init_population(n, site.n_roofs, site.n_tanks, cat.n_levels, np.random.default_rng(11)):
        s = simulate(x, site, cat, rain)
        cases.append({"x": [int(g) for g in x], "cost": cost_breakdown(x, site, cat)["total"],
                      "supply": float(s.supply.sum()), "overflow": float(s.overflow.sum()),
                      "inflow": float(s.inflow.sum())})
    data = {"site": {"area": site.roof_area.tolist(), "dist": site.dist.tolist(), "runoff": site.runoff,
                     "firstFlushMm": site.first_flush_mm, "demand": site.demand_m3d, "budget": site.budget_rm},
            "cat": {"volumes": cat.vol_table_m3.tolist(), "pricePerM3": cat.price_per_m3, "cPipe": cat.c_pipe,
                    "cConn": cat.c_conn},
            "rain": rain.tolist(), "cases": cases}
    f = pathlib.Path(tempfile.gettempdir()) / "rainism_parity.json"
    f.write_text(json.dumps(data), encoding="utf-8")
    return subprocess.call(["node", str(pathlib.Path(__file__).with_name("test_engine.js")), str(f)])


if __name__ == "__main__":
    sys.exit(main())
