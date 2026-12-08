# Research: Odds join + bcompany reuse audit (ticket 03)

Reachability: football-data.co.uk OK (www. 302 -> https://football-data.co.uk/...); all 60 CSVs (5 leagues x 2014/15-2025/26) HTTP 200. Understat down for maintenance at time of probe; join test used cached 2024/2025 + 2020-23 Wayback snapshots (none for Serie A 2014, Ligue 1 2014).

## (a) Odds columns
| Seasons | Pre 1X2 | Closing 1X2 | Pre O/U 2.5 | Closing O/U 2.5 |
|---|---|---|---|---|
| 2014/15-2018/19 | BbAv* | Pinnacle PSC* only | BbAv>2.5 | none |
| 2019/20-2024/25 | Avg* | AvgC*, PSC*, B365C*, MaxC* | Avg>2.5 | AvgC>2.5, PC>2.5 |
| 2025/26 | Avg* | AvgC*; Pinnacle ~50% of matches | Avg>2.5 | AvgC>2.5 |

- Closing O/U 2.5 starts 2019/20. Our FootballDataCoUk requires AvgC* -> fails for every season before 2019/20; needs column fallbacks.
- Kickoff `Time` only from 2019/20; older files use 2-digit years.

## (a) Understat join (23 league-seasons, every era)
- Our aliases.toml + fuzzy matcher: same-day match 97.4-100%. Only miss: QPR vs Queens Park Rangers (EPL 2014/15, 10% of season).
- bcompany teams.py also misses Wolverhampton Wanderers, RasenBallsport Leipzig (~89-90% in those leagues).
- Understat dates sometimes +-1 day; postponements/placeholder slots. Join on (league, season, home, away) -> 100% once names map; take kickoff from football-data.

## (b) bcompany reuse
- No LICENSE anywhere; package.json private -> rewrite, don't copy (confirm with owner).
- dc_walk.py: no leakage (trains on matches before the Monday of each week) but stale: weekend match ignores midweek results. Refit per match date instead.
- elo.py, features.py (rolling shifted by one match): pre-match only. dixon_coles.py solid but no P(over 2.5).
- backtest.py `model_mkt` uses closing odds as feature: not strictly pre-kickoff.
- Our src/predict/model/ = hand-tuned rating model, weaker than fitted DC. Our backtest.py uses earlier-day data only, one season at a time, 2019/20+.

Recommendation: rewrite DC, Elo, form features from bcompany's ideas; refit per match date. Keep our name matcher, add QPR. Closing odds benchmark only, never feature. Rerun join on all 60 league-seasons once Understat is back.
