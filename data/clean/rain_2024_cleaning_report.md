# Rainfall cleaning report, 2024

Source: `data/raw/Sg. Klang at Tmn Sri Muda (Rainfall Data).xlsx` (sha256 `9688b0d362c2d2f6...`), JPS (Department of Irrigation and Drainage) Malaysia, station Sg. Klang di Taman Sri Muda (3015084), column `Rainfall (mm) Clean`.

- Hourly records in 2024: 8,773 (146 x -9999, 0 blank, 0 other negative, 2 duplicate stamps (0 conflicting), 13 hours absent).
- Valid hours: 8,627 of 8,784 (98.21%).
- Days: 366; flagged (< 22 valid hours): 16 (2024-01-06, 2024-01-07, 2024-02-15, 2024-02-20, 2024-03-02, 2024-03-11, 2024-03-12, 2024-04-05, 2024-07-01, 2024-07-02, 2024-07-03, 2024-07-15, 2024-10-26, 2024-10-27, 2024-11-18, 2024-12-31).
- Annual rainfall (sum of valid hours): 2,826.5 mm; on flagged days 55.5 mm (1.96%).
- The file's own daily cumulative column is higher than the hourly sum on 55 of 339 complete days (by 470.0 mm in total). The hourly Clean column is used; this is a known data-quality limitation.
- Nothing was interpolated or filled.

Real JPS 2024 rainfall, one year only (limitation).
