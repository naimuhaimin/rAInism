"""P6 browser app: build embeds engine + real rainfall + tuned defaults; JS/Python parity (needs Node.js)."""
import json
import re
import shutil
import subprocess
import sys

import pytest

from experiments import ROOT

RUN = ROOT / "runs" / "20261204-0303-jps2024"


@pytest.mark.skipif(not RUN.exists(), reason="P4 run not present")
def test_build_embeds_engine_and_real_rain(tmp_path):
    sys.path.insert(0, str(ROOT / "rwh_ui"))
    import build
    out = build.build(RUN, tmp_path / "index.html")
    html = out.read_text(encoding="utf-8")
    assert "/*__ENGINE__*/" not in html and "/*__DATA__*/" not in html
    data = json.loads(re.search(r"const DATA = (\{.*?\});\n", html, re.S).group(1))
    assert len(data["rain"]["values"]) == 366
    assert "JPS 2024" in data["rain"]["label"]
    assert data["defaults"]["ga"]["popSize"] > 0 and len(data["best"]["x"]) == 19
    assert "illustrative prices" in data["honesty"]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")
def test_js_python_parity():
    p = subprocess.run([sys.executable, str(ROOT / "rwh_ui" / "parity_check.py")], cwd=ROOT, capture_output=True,
                       text=True, timeout=600)
    assert p.returncode == 0, p.stdout[-2000:]
    assert "ALL PASSED" in p.stdout


@pytest.mark.skipif(not RUN.exists(), reason="P4 run not present")
def test_build_embeds_saved_cases(tmp_path):
    sys.path.insert(0, str(ROOT / "rwh_ui"))
    import build
    cs = build.cases(RUN)
    if not cs:
        pytest.skip("no saved explanations")
    assert cs[0]["run"] == RUN.name and len(cs[0]["x"]) == 19
    assert all(c["explanations"]["texts"] and c["target"] > 0 for c in cs)
