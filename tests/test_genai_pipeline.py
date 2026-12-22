"""O3 pipeline on FAKE LLM outputs (no API calls): runner, retry/fallback logic, metrics, report files."""
import json

import pytest

from experiments import ROOT
from rwh_proto.genai import experiments as X
from rwh_proto.genai import report as R
from rwh_proto.genai.fallback import fallback_text

if not (ROOT / "runs" / "o3" / "fs_runs.txt").exists():
    pytest.skip("O3 GA reruns not present", allow_module_level=True)


def fake_llm_factory():
    calls = {"n": 0}

    def fake(system, user, mcfg, gen):
        calls["n"] += 1
        fs = json.loads(user.split("FACT SHEET:\n", 2)[-1].split("\n\nYour previous", 1)[0].split("\n\nNow write")[0])
        persona = "ENG" if "an engineer" in user else "MGR" if "facility manager" in user else "LAY"
        full = {"design": fs["design"], "cost": {k: ({"display": v} if isinstance(v, str) else v) for k, v in fs["cost"].items()},
                "performance": {k: ({"display": v} if isinstance(v, str) else v) for k, v in fs["performance"].items()}}
        full["performance"]["reliability_definition"] = fs["performance"]["reliability_definition"]
        full["design"]["tanks"] = [dict(t, volume_m3={"display": t["volume_m3"]}) for t in fs["design"]["tanks"]]
        text = fallback_text(full, persona)
        if persona == "ENG" and "previous text failed" not in user:
            text += " It pays back in 4 years."          # invented -> first try fails, retry passes
        if persona == "LAY":
            text += " It saves 4 years of water bills."  # invented twice -> fallback
        return {"text": text, "tokens_in": 100, "tokens_out": 50, "tokens_thinking": 0, "finish_reason": "STOP",
                "model_id": mcfg["id"], "provider": "fake", "temperature": 0.2, "thinking_budget": 0, "seconds": 0.01,
                "cost": 0.0, "prompt_hash": "x", "called_at": "now", "rate_limit_retries": []}
    return fake, calls


def test_runner_metrics_and_report(tmp_path, monkeypatch):
    fake, calls = fake_llm_factory()
    monkeypatch.setattr(X, "call_llm", fake)
    folder = X.run("G1", runs_dir=tmp_path)
    assert calls["n"] == 45 + 15 + 15                   # ENG and LAY retry once each
    rows = R.evaluate_run(folder)
    by = {p: [r for r in rows if r["persona"] == p] for p in ("ENG", "MGR", "LAY")}
    assert all(r["pass_first"] == 0 and r["pass_final"] == 1 and r["fallback"] == 0 for r in by["ENG"])
    assert all(r["pass_first"] == 1 for r in by["MGR"])
    assert all(r["fallback"] == 1 and r["invented_n"] == 1 for r in by["LAY"])
    assert (folder / "generations" / "FS-A_ENG_zs_M1_r1.retry.md").exists()
    for d in ("OUT", "FIG", "SHOT", "TAB"):
        monkeypatch.setattr(R, d, tmp_path / "res" / d.lower())
    monkeypatch.setattr(R, "OUT", tmp_path / "res")
    R.FIG, R.SHOT, R.TAB = R.OUT / "figures", R.OUT / "screenshots", R.OUT / "tables"
    monkeypatch.setattr(R, "ROOT", tmp_path)
    R.build({"G1": folder.relative_to(tmp_path).as_posix()})
    rep = (R.OUT / "O3_RESULTS_REPORT.md").read_text(encoding="utf-8")
    assert "## G1: Persona baseline" in rep and "pass_first 15/45" in rep
    for f in ("G1_fk_grade_box.png", "G1_coverage_bar.png", "G1_validator_bar.png"):
        assert (R.FIG / f).exists()
    for f in ("G1_panel_FS-A.png", "factsheet_FS-A.png", "G1_summary.png", "G1_summary.txt", "G1_fail_1.png"):
        assert (R.SHOT / f).exists()
    assert (R.TAB / "G1_stats.tex").exists()


def test_run_genai_explains_a_run_with_all_models(tmp_path, monkeypatch):
    from rwh_proto.genai import run_genai as RG
    fake, calls = fake_llm_factory()
    monkeypatch.setattr(X, "call_llm", fake)
    run = ROOT / "runs" / "20261204-0303-jps2024"
    a = RG.explain(run, out_root=tmp_path)
    b = RG.explain(run, out_root=tmp_path)
    assert a != b                                            # never overwritten: a new folder each time
    rows = list(__import__("csv").DictReader(open(a / "summary.csv", encoding="utf-8")))
    assert {(r["persona"], r["model"]) for r in rows} == {(p, m) for p in ("ENG", "MGR", "LAY") for m in ("M1", "M2", "M3")}
    assert all(r["fallback"] == "1" for r in rows if r["persona"] == "LAY")      # fake LAY always invents -> template
    assert all(r["passed"] == "1" for r in rows if r["persona"] == "MGR")
    assert (a / "fact_sheet.json").exists() and (a / "ENG_M1.md").exists()


def test_build_embeds_saved_explanations():
    import sys
    sys.path.insert(0, str(ROOT / "rwh_ui"))
    import build
    x = build.explanations(ROOT / "runs" / "20261204-0303-jps2024")
    if x is None:
        pytest.skip("no saved explanations for the case-study run")
    assert set(x["models"]) == {"M1", "M2", "M3"}
    for m, per in x["texts"].items():
        assert set(per) == {"ENG", "MGR", "LAY"}
        for t in per.values():
            assert t["text"] and (t["fallback"] or t["numbers"] > 0)
