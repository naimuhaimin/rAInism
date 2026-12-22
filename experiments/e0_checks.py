"""e0: engine tests (pytest), data sanity, and JS vs Python parity (when rwh_ui and Node.js exist)."""
from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sys

import numpy as np

from . import ROOT
from . import config as C
from .latex import esc, md_table, table

TITLE = "Engine checks (tests, data sanity, JS parity)"
RAW = "e0"
FIELDS = ["check", "status", "detail"]


def _pytest() -> dict:
    p = subprocess.run([sys.executable, "-m", "pytest", "tests/test_engine.py", "tests/test_rainfall.py", "-q",
                        "-p", "no:cacheprovider"], cwd=ROOT, capture_output=True, text=True, timeout=900)
    tail = (p.stdout.strip().splitlines() or [""])[-1]
    passed = int(m.group(1)) if (m := re.search(r"(\d+) passed", tail)) else 0
    failed = sum(int(x) for x in re.findall(r"(\d+) (?:failed|error)", tail))
    ok = p.returncode == 0 and failed == 0
    return {"check": "pytest engine + rainfall", "status": "pass" if ok else "FAIL",
            "detail": f"{passed} passed, {failed} failed"}


def _data(cfg) -> list[dict]:
    out = []
    rain = C.build_rain(cfg)
    ok = len(rain) == 366 and np.isfinite(rain).all() and (rain >= 0).all()
    out.append({"check": "rainfall series", "status": "pass" if ok else "FAIL",
                "detail": f"{len(rain)} days, {rain.sum():.1f} mm, no missing or negative values" if ok
                else f"{len(rain)} days; missing/negative values present"})
    sums = ROOT / "data" / "raw" / "SHA256SUMS"
    if sums.exists():
        want, name = sums.read_text(encoding="utf-8").split(maxsplit=1)
        f = ROOT / "data" / "raw" / name.strip().lstrip("*")
        got = hashlib.sha256(f.read_bytes()).hexdigest() if f.exists() else ""
        out.append({"check": "raw workbook sha256", "status": "pass" if got == want else "FAIL",
                    "detail": f"{got[:16]}... {'matches' if got == want else 'does NOT match'} SHA256SUMS"})
    site = C.build_site(cfg)
    out.append({"check": "site file", "status": "pass",
                "detail": f"{site.n_roofs} roofs x {site.n_tanks} tank sites, {site.roof_area.sum():,.0f} m2 roof "
                          f"(ASSUMED layout); demand {site.demand_m3d:.1f} m3/day"})
    return out


def _parity() -> dict:
    script = ROOT / "rwh_ui" / "parity_check.py"
    if not script.exists():
        return {"check": "JS vs Python parity", "status": "skipped", "detail": "rwh_ui/parity_check.py not built yet"}
    if shutil.which("node") is None:
        return {"check": "JS vs Python parity", "status": "skipped", "detail": "Node.js not installed"}
    p = subprocess.run([sys.executable, str(script)], cwd=ROOT, capture_output=True, text=True, timeout=900)
    last = (p.stdout.strip().splitlines() or [""])[-1][:200]
    return {"check": "JS vs Python parity", "status": "pass" if p.returncode == 0 else "FAIL", "detail": last}


def run(ctx) -> None:
    rows = [_pytest()] + _data(ctx.cfg)
    if ctx.cfg.get("e0", {}).get("parity", True):
        rows.append(_parity())
    for r in rows:
        ctx.log(f"  {r['check']}: {r['status']} ({r['detail']})")
    ctx.rf.write_raw(RAW, FIELDS, rows)
    if any(r["status"] == "FAIL" for r in rows):
        ctx.log("  WARNING: a check failed; later results are not trustworthy until it is fixed")


def report(ctx):
    rows = ctx.rf.read_raw(RAW)
    table(ctx.rf.tex / "e0_checks.tex", ["Check", "Status", "Detail"],
          [[esc(r["check"]), esc(r["status"]), esc(r["detail"])] for r in rows],
          caption="Engine and data checks run before the experiments.", label="tab:e0-checks", align="lll")
    py = next(r for r in rows if r["check"].startswith("pytest"))
    par = next((r for r in rows if r["check"] == "JS vs Python parity"), None)
    fails = [r for r in rows if r["status"] == "FAIL"]
    md = ["## e0: engine and data checks", "", "### What was tested",
          "Engine unit tests, rainfall-cleaning tests, data sanity and (when available) JS/Python parity, "
          "before any experiment.", "", "### Results", md_table(["Check", "Status", "Detail"],
                                                               [[r["check"], r["status"], r["detail"]] for r in rows]),
          "", "### Findings",
          f"- {sum(r['status'] == 'pass' for r in rows)} of {len(rows)} checks passed"
          + (f"; FAILED: {', '.join(r['check'] for r in fails)}." if fails else "."),
          "", "### Problems and deviations",
          ("- JS parity: " + par["detail"] + "." if par and par["status"] != "pass" else "- None.")]
    return ({"EZeroTests": esc(py["detail"]),
             "EZeroParity": esc("not run" if par is None else par["status"] if par["status"] != "skipped"
                                else f"skipped ({par['detail']})")}, "\n".join(md))
