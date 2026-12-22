"""P5 scaling helpers: reproducible generated sites, demand rule, case-study file used unchanged."""
import numpy as np
import pytest

from experiments import ROOT
from experiments import config as C
from experiments import scaling as SC
from experiments.runfolder import RunFolder


@pytest.fixture(scope="module")
def sc():
    if not (ROOT / "runs" / "20261204-0303-jps2024" / "raw" / "e3_settings.csv").exists():
        pytest.skip("tuned run not present")
    return SC.load(ROOT / "configs" / "scaling.yaml", quick=True)


def test_generated_site_is_reproducible_and_in_range(sc, tmp_path):
    rf1 = RunFolder.create(tmp_path / "a", dict(sc["_base"], _quick=True), label="t")
    rf2 = RunFolder.create(tmp_path / "b", dict(sc["_base"], _quick=True), label="t")
    s1, s2 = SC.make_site(sc, rf1, "B", 12, 3, 0), SC.make_site(sc, rf2, "B", 12, 3, 0)
    assert np.array_equal(s1["site"].roof_area, s2["site"].roof_area)
    assert np.array_equal(s1["site"].dist, s2["site"].dist)
    case = C.build_site(sc["_base"])
    assert s1["site"].roof_area.min() >= case.roof_area.min() and s1["site"].roof_area.max() <= case.roof_area.max()
    assert s1["site_seed"] == sc["site_seed"] + 1000 * 12 + 10 * 3


def test_case_study_unchanged_for_n8(sc, tmp_path):
    rf = RunFolder.create(tmp_path, dict(sc["_base"], _quick=True), label="t")
    s = SC.make_site(sc, rf, "B", 8, 3, 0)
    case = C.build_site(sc["_base"])
    assert s["kind"].startswith("case study")
    assert np.array_equal(s["site"].dist, case.dist)
    assert s["site"].demand_m3d == pytest.approx(case.demand_m3d)      # factor 1 for the case study


def test_demand_per_roof_area(sc):
    case = C.build_site(sc["_base"])
    assert SC.demand_factor(sc, case.roof_area.sum() / 2) == pytest.approx(0.5)
    assert SC.demand_factor(dict(sc, demand_rule="fixed"), 123.0) == 1.0
