# Odds join + bcompany reuse audit

Type: research
Status: resolved
Blocked by: none

## Question

(a) For top-5 leagues 2014/15+, which football-data.co.uk columns give pre-match/closing 1X2 and O/U 2.5 odds per season (coverage gaps), and what share of Understat Matches can be joined by date + team-name mapping (using this repo's `aliases.toml` and bcompany `ml/predictor/teams.py`)? (b) Which bcompany `ml/predictor/` modules (`football_data.py`, `dixon_coles.py`, `dc_walk.py`, `elo.py`, `odds.py`, `features.py`) are point-in-time correct and reusable as-is for the feature pipeline and the Dixon-Coles baseline, and what would need changing?

## Answer

football-data.co.uk reachable, all 60 CSVs OK ([findings](https://github.com/Aditya1942/predict/blob/research/odds-join-and-reuse/research/findings.md)). Pre-match 1X2/O-U 2.5 every season (`BbAv*` to 2018/19, `Avg*` after); closing O/U only 2019/20+, closing 1X2 pre-2019 Pinnacle only. Our client needs column fallbacks. Join on (league, season, home, away) → ~100% with our aliases + QPR fix; take kickoff from football-data. bcompany: **no LICENSE → rewrite, don't copy**; its DC/Elo/form are leak-free but refit weekly (stale) → refit per match date. Recommend pre-match odds as features, closing odds as benchmark only.
