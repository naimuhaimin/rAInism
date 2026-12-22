"""P1 rainfall cleaning tests (rules on small synthetic frames + regression vs the old report)."""
import json
import math

import pandas as pd
import pytest

from experiments import ROOT
from experiments.rainfall import MIN_VALID_HOURS, RAIN_COL, daily_series, hourly_series

from conftest import OLD_RESEARCH


def frame(rows):
    """rows: (dd/mm/yyyy, hour, value-as-text-or-None)."""
    return pd.DataFrame([{"Date": d, "Time": f"{h:02d}:00", RAIN_COL: v} for d, h, v in rows])


def full_day(date, values):
    return [(date, h, v) for h, v in enumerate(values)]


def test_missing_codes_are_missing():
    rows = full_day("01/01/2024", ["1.0"] * 24)
    rows[0] = ("01/01/2024", 0, "-9999")
    rows[1] = ("01/01/2024", 1, None)
    rows[2] = ("01/01/2024", 2, "-3.5")
    rows[3] = ("01/01/2024", 3, "abc")
    hourly, c = hourly_series(frame(rows), 2024)
    day = hourly[hourly["date"] == "2024-01-01"]
    assert day["value"].isna().sum() == 4
    assert c["minus_9999"] == 1 and c["blank"] == 1 and c["other_negative"] == 1 and c["non_numeric"] == 1


def test_never_interpolated_and_flagged_day_keeps_valid_sum():
    vals = ["2.0"] * 24
    for h in (5, 6, 7):                      # 3 missing -> 21 valid -> flagged
        vals[h] = "-9999"
    hourly, _ = hourly_series(frame(full_day("02/01/2024", vals)), 2024)
    daily = daily_series(hourly).set_index("date")
    row = daily.loc["2024-01-02"]
    assert row["valid_hours"] == 21
    assert row["flagged"] == 1
    assert math.isclose(row["rain_mm"], 21 * 2.0)   # sum of valid hours only, nothing filled
    # the missing hours stay missing in the hourly series
    assert hourly.loc[hourly["date"] == "2024-01-02", "value"].isna().sum() == 3


def test_day_valid_threshold():
    vals = ["0.5"] * 24
    vals[0] = vals[1] = "-9999"                # 22 valid -> valid
    hourly, _ = hourly_series(frame(full_day("03/01/2024", vals)), 2024)
    row = daily_series(hourly).set_index("date").loc["2024-01-03"]
    assert row["valid_hours"] == MIN_VALID_HOURS and row["flagged"] == 0


def test_absent_hours_and_duplicates():
    rows = full_day("04/01/2024", ["1.0"] * 24)
    rows = [r for r in rows if r[1] != 10]                 # hour 10 absent
    rows.append(("04/01/2024", 3, "1.0"))                  # identical duplicate -> counts once
    rows.append(("04/01/2024", 4, "9.0"))                  # conflicting duplicate -> missing
    hourly, c = hourly_series(frame(rows), 2024)
    row = daily_series(hourly).set_index("date").loc["2024-01-04"]
    assert c["duplicate_stamps"] == 2 and c["duplicate_conflicts"] == 1
    assert row["valid_hours"] == 22
    assert math.isclose(row["rain_mm"], 22 * 1.0)


def test_whole_year_rows():
    hourly, c = hourly_series(frame(full_day("01/01/2024", ["0"] * 24)), 2024)
    daily = daily_series(hourly)
    assert len(daily) == 366 and c["expected_hours"] == 366 * 24


def test_clean_csv_shape():
    df = pd.read_csv(ROOT / "data" / "clean" / "rain_daily_2024.csv")
    assert list(df.columns) == ["date", "rain_mm", "valid_hours", "flagged"]
    assert len(df) == 366
    assert (df["rain_mm"] >= 0).all()


OLD_REPORT = OLD_RESEARCH / "data" / "clean" / "rain_2024_cleaning_report.json"


@pytest.mark.skipif(not OLD_REPORT.exists(), reason="OLD-RESEARCH report not available")
def test_regression_matches_old_report():
    new = json.loads((ROOT / "data" / "clean" / "rain_2024_cleaning_report.json").read_text())
    old = json.loads(OLD_REPORT.read_text())
    for k in ("records", "minus_9999", "duplicate_stamps", "absent_hours", "valid_hours", "valid_hours_pct",
              "blank", "other_negative"):
        assert new["hourly"][k] == old["hourly"][k], k
    for k in ("days", "flagged_days", "flagged_dates", "annual_rain_mm", "flagged_rain_mm", "source_sha256"):
        assert new[k] == old[k], k
    assert new["file_daily_column_mismatch"]["days_differing"] == old["file_daily_column_mismatch"]["days_differing"]
