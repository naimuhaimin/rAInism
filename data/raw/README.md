# Raw data (never edit these files)

| File | Content | Source |
| --- | --- | --- |
| `Sg. Klang at Tmn Sri Muda (Rainfall Data).xlsx` | Hourly rainfall (and water level) 2020-2024, station **Sg. Klang di Taman Sri Muda**, station ID **3015084** | JPS (Department of Irrigation and Drainage) Malaysia, as supplied to the student. Copied byte-for-byte from OLD-RESEARCH `data/raw/`; sha256 in `SHA256SUMS` (matches the old cleaning report). |

Only the column `Rainfall (mm) Clean` for 2024 is used. Rebuild the clean series with
`python -m experiments clean-rain`; rules and results in `data/clean/rain_2024_cleaning_report.md`.
