# rAInism FYP: Gantt chart (approved by the student, 8 Dec 2026)

Layout follows the proposal Gantt chart: same 15 phases, same order, 2 semesters x 14 weeks.
Semester 2 is updated to the current project plan. Status as of Semester 2 Week 11.
Semester 2 W1 = 28 Sep 2026; S2 W14 = 28 Dec 2026 to 3 Jan 2027.

**For Claude Code:**
- This is the approved schedule. Do not change the phases or their order.
- The report is NOT written in LaTeX. Do not add LaTeX tasks or assume a LaTeX report.
- When a remaining phase finishes, change its status to `done` and add a line to `docs/PROGRESS.md`.
- Semester 1 is copied from the proposal. Remaining weeks assume the project ends by S2 W14; the real deadline is not confirmed yet.

Legend: `#` = done, `o` = remaining, `.` = not scheduled. `|` separates Semester 1 and Semester 2. The current week is S2 W11.

```
                                          Semester 1 (W1-W14)         | Semester 2 (W1-W14)
Phase                                     1 2 3 4 5 6 7 8 9 0 1 2 3 4 | 1 2 3 4 5 6 7 8 9 0 1 2 3 4
 1 Preliminary Study                      # # # # . . . . . . . . . . | . . . . . . . . . . . . . .
 2 Knowledge Acquisition                  . . . # # # . . . . . . . . | . . . . . . . . . . . . . .
 3 Data Collection                        . . . . . # # # . . . . . . | . . . . . . . . . . . . . .
 4 Data Preprocessing                     . . . . . . . # # # . . . . | . . . . . . . . # # . . . .
 5 Rainwater Estimation Model Development . . . . . . . . # # # # . . | . . . . . . . . . . . . . .
 6 Performance Evaluation (RWH)           . . . . . . . . . # # # # . | . . . . . . . . . . . . . .
 7 Optimization Design                    . . . . . . . . . . # # # # | # # # # # # # . . . . . . .
 8 Optimization Development               . . . . . . . . . . . . . . | . . . . . . # # # # . . . .
 9 Optimization Execution                 . . . . . . . . . . . . . . | . . . . . . . . # # . . . .
10 Performance Evaluation (Optimization)  . . . . . . . . . . . . . . | . . . . . . . . . # . . . .
11 Generative AI Requirement Analysis     . . . . . . . . . . . . . . | . . . . . . . . . # . . . .
12 Prompt Design & Explanation Development. . . . . . . . . . . . . . | . . . . . . . . . # o . . .
13 System Integration                     . . . . . . . . . . . . . . | . . . . . . . . . # # . . .
14 System Testing & Evaluation            . . . . . . . . . . . . . . | . . . . . . . . . . o o o .
15 Documentation & Report Writing         # # # # # # # # # # # # # # | # # # # # # # # # # o o o o
```
(Week numbers 10 to 14 are printed as 0 to 4 to keep the columns aligned.)

## Phase details

| # | Phase | Semester 1 | Semester 2 | Status | What it covers now / evidence |
|---|---|---|---|---|---|
| 1 | Preliminary Study | W1-W4 | - | done | as proposal |
| 2 | Knowledge Acquisition | W4-W6 | - | done | as proposal |
| 3 | Data Collection | W6-W8 | - | done | JPS Malaysia rainfall, Sg. Klang di Taman Sri Muda, 2024 |
| 4 | Data Preprocessing | W8-W10 | W9-W10 | done | real JPS 2024 rainfall cleaned (`data/clean/`, PROGRESS GATE 1) |
| 5 | Rainwater Estimation Model Development | W9-W12 | - | done | as proposal (daily water balance) |
| 6 | Performance Evaluation (RWH) | W10-W13 | - | done | as proposal |
| 7 | Optimization Design | W11-W14 | W1-W7 | done | multi-roof chromosome redesign, agreed with the SV on 13 Nov |
| 8 | Optimization Development | - | W7-W10 | done | old engine W7-W9; rebuild P0-P3 on 4 Dec (PROGRESS GATE 0-3) |
| 9 | Optimization Execution | - | W9-W10 | done | knee, GA tuning, final runs (`runs/20261204-0303-jps2024`) |
| 10 | Performance Evaluation (Optimization) | - | W10 | done | validation vs exhaustive search, scaling test (`runs/20261204-0319-scaling`) |
| 11 | Generative AI Requirement Analysis | - | W10 | done | `O3_GENAI_SPEC.md`, `O3_EXPERIMENTS.md`, models chosen |
| 12 | Prompt Design & Explanation Development | - | W10 done, W11 remaining | in progress | G0-G4 done (`results/o3/`); W11: fix overflow wording and failure disclosure (G4) |
| 13 | System Integration | - | W10-W11 | done | browser app (GATE 6), web server (GATE 7) |
| 14 | System Testing & Evaluation | - | W11-W13 | remaining | user acceptance test of the web system; G5 human rating if raters are found |
| 15 | Documentation & Report Writing | W1-W14 | W1-W14 | in progress | final report (not LaTeX); finish and submit by W14 |

## Open items (student to confirm)
1. Real submission and presentation dates (the chart assumes S2 W14).
2. Project title says "multiobjective", but the GA is single-objective with a cost-supply sweep; to settle with the SV.
3. G5 human rating: run it or report it as future work.
