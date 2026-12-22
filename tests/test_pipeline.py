"""P3 pipeline tests: determinism across workers and resume, dirty-tree refusal, knee, winner rule, stats."""
import math
from pathlib import Path

import numpy as np
import pytest

from experiments import ROOT, cli
from experiments import config as C
from experiments.e2_tuning import pick_winner
from experiments.kn_target import knee
from experiments.latex import write_numbers
from experiments.stats import dunn_holm, kruskal, spread

CFG = str(ROOT / "configs" / "case_study.yaml")
ONLY = "kn,e2,e3"


def _run(runs_dir, *extra):
    return cli.main(["run", "--quick", "--config", CFG, "--runs-dir", str(runs_dir), "--only", ONLY, *extra])


def _raw_bytes(run_dir: Path) -> dict:
    return {p.name: p.read_bytes() for p in sorted((run_dir / "raw").glob("*.csv"))}


def _only_run(runs_dir: Path) -> Path:
    dirs = [p for p in runs_dir.iterdir() if p.is_dir()]
    assert len(dirs) == 1
    return dirs[0]


@pytest.fixture(scope="module")
def reference_run(tmp_path_factory):
    d = tmp_path_factory.mktemp("ref")
    assert _run(d, "--workers", "1") == 0
    return _only_run(d)


def test_run_folder_contents(reference_run):
    r = reference_run
    for f in ("config.yaml", "meta.json", "log.txt", "REPORT.md", "tex/numbers.tex"):
        assert (r / f).exists(), f
    assert (r / "fig" / "kn_knee.png").exists() and (r / "fig" / "kn_knee.pdf").exists()
    assert (r.parent / "latest").read_text().strip() == r.name
    meta = __import__("json").loads((r / "meta.json").read_text())
    assert {"git_commit", "git_dirty", "python", "packages", "start_time", "end_time"} <= set(meta)


def test_workers_give_byte_identical_raw(reference_run, tmp_path):
    assert _run(tmp_path, "--workers", "3") == 0
    assert _raw_bytes(_only_run(tmp_path)) == _raw_bytes(reference_run)


def test_resume_gives_byte_identical_raw(reference_run, tmp_path):
    assert _run(tmp_path, "--workers", "2") == 0
    run = _only_run(tmp_path)
    # simulate a crash: drop e3 entirely and the last rows of e2
    (run / "raw" / "e3.csv").unlink()
    lines = (run / "raw" / "e2.csv").read_bytes().splitlines(keepends=True)
    (run / "raw" / "e2.csv").write_bytes(b"".join(lines[:-5]))
    assert cli.main(["run", "--resume", str(run), "--only", ONLY, "--workers", "1"]) == 0
    assert _raw_bytes(run) == _raw_bytes(reference_run)


def test_report_rebuilds_from_raw(reference_run):
    before = (reference_run / "tex" / "numbers.tex").read_text()
    assert cli.main(["report", "--run", str(reference_run)]) == 0
    assert (reference_run / "tex" / "numbers.tex").read_text() == before


def test_full_run_refused_on_dirty_tree(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "git_state", lambda: ("abc", True))
    rc = cli.main(["run", "--config", CFG, "--runs-dir", str(tmp_path), "--only", "e0"])
    assert rc == 2 and "dirty" in capsys.readouterr().err
    assert not any(tmp_path.iterdir())


def test_quick_run_allowed_on_dirty_tree(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "git_state", lambda: ("abc", True))
    assert cli.main(["run", "--quick", "--config", CFG, "--runs-dir", str(tmp_path), "--only", "kn"]) == 0


def test_config_quick_merge_and_validation():
    cfg = C.load(CFG, quick=True)
    assert cfg["ga_defaults"]["generations"] == 15 and cfg["_quick"]
    full = C.load(CFG)
    assert full["ga_defaults"]["generations"] == 250
    assert C.demand_m3d(full) == pytest.approx((300 * 5 * 9 + 40 * 20) / 1000)
    bad = C.deep_merge(full, {"e3": {"seeds": [0, 1]}})
    with pytest.raises(C.ConfigError):
        C.validate(bad)


def _pts(costs_):
    return [{"target": 250.0 * (i + 1), "cost": float(c)} for i, c in enumerate(costs_)]


def test_knee_picks_point_furthest_below_chord():
    k, d = knee(_pts([10, 11, 12, 13, 30, 60]))
    assert k["target"] == 4 * 250.0
    assert d[0] == pytest.approx(0) and d[-1] == pytest.approx(0)


def test_knee_skips_infeasible_and_errors_without_knee():
    k, _ = knee(_pts([10, 11, math.nan, 13, 30, 60]))
    assert k["target"] == 4 * 250.0
    with pytest.raises(C.ConfigError):
        knee(_pts([10, 40, 60, 70]))          # concave: every point above the chord


def test_winner_rule_order():
    def s(feas, med, sd, ev):
        return {"feasible": feas, "median": med, "sd": sd, "evals": ev}
    a, b, c = s(10, 100, 5, 50), s(10, 100, 3, 60), s(9, 90, 1, 10)
    assert pick_winner([a, b, c]) is b                     # feasible count first, then median tie -> SD
    assert pick_winner([s(10, 100, 3, 60), s(10, 100, 3, 40)])["evals"] == 40
    first = s(10, 100, 3, 60)
    assert pick_winner([first, s(10, 100, 3, 60)]) is first     # exact tie keeps first listed


def test_kruskal_and_dunn():
    g = [np.array([1, 2, 3, 4.]), np.array([5, 6, 7, 8.]), np.array([9, 10, 11, 12.])]
    kw = kruskal(g)
    assert kw["df"] == 2 and kw["p"] < 0.05 and 0 < kw["eps2"] <= 1
    same = kruskal([np.ones(4), np.ones(4)])
    assert same["H"] == 0 and same["p"] == 1
    pairs = dunn_holm(g, ["a", "b", "c"])
    assert len(pairs) == 3 and all(p["p_holm"] >= p["p"] for p in pairs)
    assert spread([1.0, np.nan, 3.0])["feasible"] == 2


def test_numbers_macro_names(tmp_path):
    write_numbers(tmp_path / "n.tex", {"GoodName": "1"})
    with pytest.raises(ValueError):
        write_numbers(tmp_path / "n.tex", {"Bad1": "1"})
