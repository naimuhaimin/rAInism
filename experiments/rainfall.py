"""Clean the raw JPS hourly rainfall workbook into a daily series for one year.

    python -m experiments clean-rain [--file PATH] [--year 2024]

Rules (CLAUDE.md "Rainfall"; behaviour matches OLD-RESEARCH experiments/rainfall.py):
  * Source column "Rainfall (mm) Clean" (hourly).
  * An hourly value is MISSING if it is blank, non-numeric, -9999 or any other negative.
  * Duplicate stamps (same date and hour): the single valid value is kept; identical valid
    values count once; two different valid values -> missing (conflict).
  * Hours absent from the file are missing.
  * Nothing is ever interpolated or filled.
  * Daily rain = sum of that date's valid hours.
  * A day is valid with >= 22 of 24 valid hours; other days keep the sum of their valid
    hours and are flagged.
The raw file is never modified.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import ROOT

RAW = ROOT / "data" / "raw" / "Sg. Klang at Tmn Sri Muda (Rainfall Data).xlsx"
CLEAN_DIR = ROOT / "data" / "clean"
RAIN_COL = "Rainfall (mm) Clean"
CUM_COL = "Cumulative Daily Rainfall(mm)"
MIN_VALID_HOURS = 22
MISSING_CODE = -9999


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_workbook(path: Path) -> pd.DataFrame:
    """Read the workbook as text, normalise column names."""
    df = pd.read_excel(path, dtype=str).dropna(how="all")
    df.columns = [str(c).replace("\n", " ").strip() for c in df.columns]
    return df


def hourly_series(df: pd.DataFrame, year: int) -> tuple[pd.DataFrame, dict]:
    """Return one row per (date, hour) of the whole year with column `value` (NaN = missing)
    and the counts for the cleaning report. `df` needs columns Date (dd/mm/yyyy), Time (HH:MM)
    and RAIN_COL."""
    d = df.copy()
    d["date"] = pd.to_datetime(d["Date"].astype(str).str.strip(), format="%d/%m/%Y")
    d = d[d["date"].dt.year == year].copy()
    d["hour"] = d["Time"].astype(str).str.strip().str.split(":").str[0].astype(int)
    raw = d[RAIN_COL]
    num = pd.to_numeric(raw, errors="coerce")
    d["value"] = num.where(num >= 0)
    counts = {
        "records": int(len(d)),
        "blank": int(raw.isna().sum()),
        "non_numeric": int((num.isna() & raw.notna()).sum()),
        "minus_9999": int((num == MISSING_CODE).sum()),
        "other_negative": int(((num < 0) & (num != MISSING_CODE)).sum()),
        "valid_records": int(d["value"].notna().sum()),
    }
    stamp_sizes = d.groupby(["date", "hour"]).size()
    conflicts = 0
    rows = []
    for (day, hour), grp in d.groupby(["date", "hour"])["value"]:
        vals = grp.dropna().unique()
        if len(vals) > 1:
            conflicts += 1
        rows.append((day, hour, float(vals[0]) if len(vals) == 1 else np.nan))
    per_stamp = pd.DataFrame(rows, columns=["date", "hour", "value"]).set_index(["date", "hour"])
    days = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="D")
    full = pd.MultiIndex.from_product([days, range(24)], names=["date", "hour"])
    hourly = per_stamp.reindex(full).reset_index()
    counts["duplicate_stamps"] = int((stamp_sizes > 1).sum())
    counts["duplicate_conflicts"] = conflicts
    counts["expected_hours"] = int(len(full))
    counts["absent_hours"] = int(len(full) - len(stamp_sizes))
    counts["valid_hours"] = int(hourly["value"].notna().sum())
    counts["valid_hours_pct"] = round(100.0 * counts["valid_hours"] / counts["expected_hours"], 2)
    return hourly, counts


def daily_series(hourly: pd.DataFrame) -> pd.DataFrame:
    """Columns: date (YYYY-MM-DD), rain_mm, valid_hours, flagged (0/1)."""
    g = hourly.groupby("date")["value"]
    out = pd.DataFrame({"rain_mm": g.apply(lambda s: float(s.sum(skipna=True))),
                        "valid_hours": g.apply(lambda s: int(s.notna().sum()))})
    out["flagged"] = (out["valid_hours"] < MIN_VALID_HOURS).astype(int)
    out = out.reset_index()
    out["date"] = out["date"].dt.strftime("%Y-%m-%d")
    return out[["date", "rain_mm", "valid_hours", "flagged"]]


def clean(path: Path = RAW, year: int = 2024, out_dir: Path = CLEAN_DIR) -> dict:
    df = read_workbook(path)
    hourly, counts = hourly_series(df, year)
    daily = daily_series(hourly)

    # data-quality note: the file's own daily cumulative column vs the hourly sum (complete days)
    d = df.copy()
    d["date"] = pd.to_datetime(d["Date"].astype(str).str.strip(), format="%d/%m/%Y")
    d = d[d["date"].dt.year == year]
    cum = pd.to_numeric(d[CUM_COL], errors="coerce")
    file_daily = cum.where(cum >= 0).groupby(d["date"].dt.strftime("%Y-%m-%d")).max()
    complete = daily[daily["valid_hours"] == 24].set_index("date")["rain_mm"]
    diff = (file_daily.reindex(complete.index) - complete).dropna()
    diff = diff[diff.abs() > 0.01]

    flagged = daily[daily["flagged"] == 1]
    total = float(daily["rain_mm"].sum())
    out_dir.mkdir(parents=True, exist_ok=True)
    csv = out_dir / f"rain_daily_{year}.csv"
    daily.to_csv(csv, index=False, float_format="%.1f", lineterminator="\n")

    def rel(p: Path) -> str:
        try:
            return str(Path(p).resolve().relative_to(ROOT)).replace("\\", "/")
        except ValueError:
            return str(p)

    report = {
        "source_file": rel(path),
        "source_sha256": sha256_of(path),
        "station": "Sg. Klang di Taman Sri Muda", "station_id": "3015084",
        "provider": "JPS (Department of Irrigation and Drainage) Malaysia",
        "column_used": RAIN_COL, "year": year,
        "rules": {"missing": "blank, non-numeric, -9999 or any negative",
                  "interpolation": "none",
                  "duplicates": "keep the single valid value; conflicting valid values -> missing",
                  "day_valid": f">= {MIN_VALID_HOURS} of 24 hours valid",
                  "flagged_day_value": "sum of its valid hours (not filled)"},
        "hourly": counts,
        "days": int(len(daily)),
        "flagged_days": int(len(flagged)),
        "flagged_dates": flagged["date"].tolist(),
        "flagged_rain_mm": round(float(flagged["rain_mm"].sum()), 1),
        "annual_rain_mm": round(total, 1),
        "flagged_share_of_annual_pct": round(100.0 * float(flagged["rain_mm"].sum()) / total, 2) if total else None,
        "file_daily_column_mismatch": {
            "complete_days_checked": int(len(complete)),
            "days_differing": int(len(diff)),
            "mm_higher_in_file_column": round(float(diff[diff > 0].sum()), 1),
            "note": "the file's own Cumulative Daily Rainfall column is higher than the hourly Clean sum "
                    "on these complete days; the hourly Clean column is used"},
        "output": rel(csv),
    }
    (out_dir / f"rain_{year}_cleaning_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    c = counts
    md = [f"# Rainfall cleaning report, {year}", "",
          f"Source: `{report['source_file']}` (sha256 `{report['source_sha256'][:16]}...`), {report['provider']}, "
          f"station {report['station']} ({report['station_id']}), column `{RAIN_COL}`.", "",
          f"- Hourly records in {year}: {c['records']:,} ({c['minus_9999']} x -9999, {c['blank']} blank, "
          f"{c['other_negative']} other negative, {c['duplicate_stamps']} duplicate stamps "
          f"({c['duplicate_conflicts']} conflicting), {c['absent_hours']} hours absent).",
          f"- Valid hours: {c['valid_hours']:,} of {c['expected_hours']:,} ({c['valid_hours_pct']}%).",
          f"- Days: {len(daily)}; flagged (< {MIN_VALID_HOURS} valid hours): {len(flagged)} "
          f"({', '.join(report['flagged_dates'])}).",
          f"- Annual rainfall (sum of valid hours): {total:,.1f} mm; on flagged days {report['flagged_rain_mm']} mm "
          f"({report['flagged_share_of_annual_pct']}%).",
          f"- The file's own daily cumulative column is higher than the hourly sum on {len(diff)} of "
          f"{len(complete)} complete days (by {report['file_daily_column_mismatch']['mm_higher_in_file_column']:,.1f} mm "
          "in total). The hourly Clean column is used; this is a known data-quality limitation.",
          "- Nothing was interpolated or filled.",
          "", "Real JPS 2024 rainfall, one year only (limitation)."]
    (out_dir / f"rain_{year}_cleaning_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return report


def main(argv=None) -> int:
    import argparse
    p = argparse.ArgumentParser(prog="python -m experiments clean-rain")
    p.add_argument("--file", default=str(RAW))
    p.add_argument("--year", type=int, default=2024)
    a = p.parse_args(argv)
    clean(Path(a.file), a.year)
    print((CLEAN_DIR / f"rain_{a.year}_cleaning_report.md").read_text(encoding="utf-8"))
    return 0
