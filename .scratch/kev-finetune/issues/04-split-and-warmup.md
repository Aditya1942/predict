# Seasons, leagues and chronological split

Type: grilling
Status: resolved
Assignee: aditya
Blocked by: 02, 03

## Question

Which leagues and seasons enter the dataset, which seasons are train / val (temperature fit + ensemble fit) / test, and what warm-up policy applies (e.g. 2014/15 used only to seed ratings; how early-season Matches with short rolling windows are handled; promoted teams with no top-flight history)?

## Context from resolved research

Kev wants three files: `train`, `calibration` (global temperature fit), `development`; test is scored separately. Decide which seasons map to train / calibration / development / test and where the Kev+LightGBM ensemble and LightGBM tuning are fit without reusing the calibration season unfairly. Serie A 2014 and Ligue 1 2014–16 Understat coverage is unconfirmed (site down); Ligue 1 2019/20 abandoned at 279/380.

## Answer

Resolved with user, 2026-12-08 (grilling).

- **Leagues**: top-5 (EPL, La Liga, Bundesliga, Serie A, Ligue 1) pooled in one model; league is a state field. No UCL/cup records (no Understat xG).
- **Splits** (season label from the football-data season file, not date cutoff):
  - warm-up 2014/15: no records; seeds ratings and rolling windows
  - **train** 2015/16–2022/23 (8 seasons, ~14.5k records)
  - **calibration** 2023/24: Kev global temperature; LightGBM calibrated here too (same treatment)
  - **development** 2024/25: LightGBM tuning/early stopping, Kev+LightGBM ensemble weights, ablation choices, Kev `development.jsonl`
  - **test** 2025/26 (~1,826 Matches). 2026/27 (in progress) excluded from the frozen dataset.
- **No refit**: Kev and LightGBM train once on train seasons, score test frozen. DC / Pi-ratings still update walk-forward per match date (they are features).
- **Understat gaps**: a league-season without Understat data yields no records, but its football-data results still feed DC/Pi warm-up (e.g. Ligue 1 2015/16 may drop out of train).
- **Early-season Matches**: all kept in every split; short windows handled by features (carry-over + window count, in Feature definitions).
- **Promoted teams**: kept; missing history as explicit nulls/flag; rating init left to Feature definitions.
- **Ligue 1 2019/20**: 279 played Matches kept in train. No `no_crowd` flag (could be raised in Feature definitions).
