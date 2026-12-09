# 02 — Model math, ratings and backtest

Quick refresher on how `predict` turns data into probabilities.

## TL;DR

- Each team gets two numbers: **attack** (how much it scores vs league average) and **concede** (how much it lets in vs league average). 1.0 = average.
- Expected goals for a side = league base goals x own attack x opponent concede. (Champions League only: nudge by Elo gap.)
- Two expected-goal numbers go into a **Dixon-Coles** scoreline grid (Poisson + a small fix for low scores).
- Every market (1X2, BTTS, totals, team totals) = sum of the right cells in that grid. So all markets agree with each other.
- AI (Claude + Kev) only nudges expected goals by up to ±25%. It never sets a probability (ADR 0001).
- Backtest code exists but the comparison against bookmakers **was never run** (site timed out).

---

## Pipeline at a glance

1. `RatingsService.rate_match` (`src/predict/ratings.py:91`) builds both teams' ratings + league base.
2. `projected_goals` (`src/predict/model/goals.py:11`) -> expected goals home/away.
3. News adjustments applied (`src/predict/news/adjust.py:11`, capped by `NEWS_CAP`).
4. `scoreline_matrix` (`src/predict/model/scoreline.py:14`) -> 11x11 grid of score probabilities.
5. `market_probabilities` (`src/predict/model/markets.py:13`) -> all markets.
   - Wired together in `src/predict/pipeline.py:119-121`.

---

## Per file

### `src/predict/model/__init__.py`
- Empty. Just makes `model` a package.

### `src/predict/model/strength.py` — team strength
- Purpose: turn past match records into attack/concede ratings.
- `performance(goals, xg)` (:19) — one number per side per match.
  - = 0.7 x xG + 0.3 x actual goals. Goals only if no xG.
  - xG = "expected goals": how many goals the chances were worth on average.
- `season_weight(matches)` (:26) — trust in this season. Linear 0 -> 1, hits 1 at 18 matches.
- `league_base(current, last)` (:47) — average home goals and away goals per match.
  - Blends this season and last by `season_weight(matches per team)`.
  - Uses **actual goals only**, not xG.
  - Raises if both seasons empty.
- `_season_ratio(team, records)` (:69) — team's avg performance for / against, divided by league avg performance. Returns None if team absent.
- `season_rating(team, current, last)` (:85) — blends this season's ratio with last season's.
  - No last-season data (promoted team) -> uses defaults attack 0.85, concede 1.15.
  - No current data -> last season only.
- `form_rating(team, recent, comp_avg)` (:106) — recent form.
  - Last 6 matches, newest weighted 6, then 5, 4, 3, 2, 1.
  - Each match: performance / that competition's average goals.
  - Floored at 0.25 so a run of blanks can't make goals ~0.
  - Returns None if no recent matches.
- `combine(season, form)` (:132) — **geometric** blend: `season^0.7 x form^0.3`. Keeps season's Elo.
  - Geometric = multiply-and-root instead of add. Keeps things positive and treats ratios fairly.
- In: `MatchRecord`s (kickoff, comp, names, goals, xG). Out: `TeamRating(attack, concede, elo)`, `LeagueBase(home_goals, away_goals)`.

### `src/predict/model/goals.py` — expected goals
- `projected_goals(home, away, base, neutral, kappa)` (:11).
  - `home_goals = base.home x home.attack x away.concede` (:28).
  - `away_goals = base.away x away.attack x home.concede` (:29).
  - Neutral venue: both bases = mean of home and away base (:24-25).
  - If **both** teams have Elo: `factor = exp(kappa x (eloH - eloA) / 2)`; home x factor, away / factor (:30-33).
- `CL_BASE` (:8) — fixed Champions League base: 1.60 home, 1.30 away.
- Out: `ProjectedGoals(home, away)`.

### `src/predict/model/scoreline.py` — score grid
- `_poisson(lam, max_goals)` (:10) — P(0..10 goals) for a given average.
  - Poisson = standard "random events at a fixed average rate" model. Good fit for goals.
- `scoreline_matrix(home, away, rho, max_goals)` (:14).
  - Grid `[i, j]` = P(home scores i, away scores j) = Poisson(home)[i] x Poisson(away)[j] (:16).
  - Dixon-Coles tweak on 4 low scores (:17-20):
    - 0-0 x (1 - λH·λA·ρ)
    - 0-1 x (1 + λH·ρ)
    - 1-0 x (1 + λA·ρ)
    - 1-1 x (1 - ρ)
  - With ρ = -0.05: 0-0 and 1-1 go **up**, 1-0 and 0-1 go **down**. Fixes plain Poisson under-predicting draws.
  - Grid capped at 10 goals each, then rescaled to sum to 1 (:21).

### `src/predict/model/markets.py` — markets
- `market_probabilities(matrix)` (:13). Keys and how:
  - `result` — home = below diagonal (home > away), draw = diagonal, away = above (:18-22).
  - `btts` — "both teams to score". yes = cells where both ≥1; no = rest (:23-26).
  - `total:1.5|2.5|3.5` — over = cells where home + away > line (:28-29).
  - `team:home:0.5|1.5|2.5`, `team:away:...` — one team's goals > line (:30-33).
- `pick(answers)` (:37) — highest-prob answer; ties -> first (home / over / yes).
- Not offered: double chance, handicaps, correct score, half-time.

### `src/predict/params.py` — all constants
- See "Tunable parameters" below. Functions take them as keyword defaults, so tests/backtest can override.

### `src/predict/ratings.py` — wiring data sources into ratings
- Sources: football-data.org (teams, recent results), Understat (league xG), ClubElo (Elo). football-data.co.uk is backup when Understat is down.
- `RatingsService.rate_match(match)` (:91) -> `RatedMatch(home, away, base, projected, ratings_note)`.
- **League match** (:95-100):
  - `_league` (:126) loads Understat this + last season, only matches **before kickoff**. Maps names to ids. Builds xG lookup.
  - `_league_team` (:143): `season_rating` + `form_rating` -> `combine`. No Elo.
  - Errors if team has no Understat matches once season started -> "add an alias in aliases.toml".
- **Champions League match** (:101-113):
  - Gets ClubElo ratings for min(kickoff, today) (no future ratings exist).
  - `_leagues_of` (:175) finds which top-5 league each team is in.
  - Top-5 team (:162-168): normal league rating + Elo = **mean Elo of its league's top-flight clubs** (not its own Elo).
  - Other team (:169-173): neutral attack/concede 1.0, combined with CL-only form, + **its own club Elo**.
  - Base = `CL_BASE`.
  - ClubElo down -> no Elo, note added ("teams not compared across leagues").
- `_form` (:190): football-data.org results in the 120 days before kickoff. Fills in Understat xG when same date + teams match (:214). Drops competitions with no known average (e.g. domestic cups).
- `ratings_note` is set when ratings are weaker than usual (ClubElo down, backup data).

### `src/predict/backtest.py` — backtest
- `brier(probs, outcome)` (:70) — Brier score. Sum of (prob - 1 if happened else 0)². Lower = better. 0 = perfect, 2 = worst for 1X2.
- `walk_forward(...)` (:77) — predicts every match in a football-data.co.uk season file, using only Understat records from **earlier dates** (same-day results don't leak).
- `run_backtest(...)` (:126) — averages Brier for model vs bookmaker, for 1X2 and Over/Under 2.5. Counts how often the top pick was right.
- `format_reports` (:166) — table + PASS/FAIL.
- `main` (:189) — CLI `uv run python -m predict.backtest --season 2025`. Exit 0 PASS, 1 FAIL, 2 source error.

---

## The math, simply

### 1. Team strength
- Per match, a side's "performance" = `0.7 x xG + 0.3 x goals`.
- Season attack = team's avg performance for / league avg performance.
- Season concede = team's avg performance against / league avg performance.
  - Attack 1.2 = makes 20% more than average. Concede 0.8 = lets in 20% less (good defence). **Higher concede = worse.**
- Blend with last season: `w x this + (1-w) x last`, `w = min(1, games played / 18)`.
  - After 9 games: half this season, half last.
- Form: last 6 matches, weights 6..1, each vs its competition average, floored at 0.25.
- Final: `season^0.7 x form^0.3` (for attack and concede separately).

### 2. Expected goals
- `home xG = league home base x home attack x away concede`
- `away xG = league away base x away attack x home concede`
- CL only: Elo shift. `factor = exp(0.0025 x EloGap / 2)`.
  - 150 Elo gap -> factor 1.206 -> stronger side +21%, weaker side / 1.21.
- Then news multipliers (attack/concede by Kev's impact level), product capped at 0.75–1.25 per side (`news/adjust.py:11-23`).

### 3. Scoreline probabilities
- Poisson for each side, multiply -> grid (assumes goals are independent...).
- ...then Dixon-Coles nudges 0-0, 1-0, 0-1, 1-1 (because real low scores are correlated).

### 4. Markets
- Just add grid cells. Example: Over 2.5 = all cells where total goals ≥ 3.

### Worked example (from `tests/model/test_goals.py:7`)
- League base: home 1.5, away 1.2.
- Home: attack 1.2, concede 0.8. Away: attack 0.9, concede 1.1.
- Home xG = 1.5 x 1.2 x 1.1 = **1.98**. Away xG = 1.2 x 0.9 x 0.8 = **0.864**.
- Grid (ρ = -0.05): P(0-0) 6.3%, P(1-0) 11.0%, P(1-1) 10.5%, P(2-1) 9.9%.
- Markets (computed with the real code):
  - 1X2: home 62.9%, draw 21.9%, away 15.1%
  - BTTS yes 50.4%
  - Over 1.5 78.1%, Over 2.5 54.1%, Over 3.5 31.8%
  - Home over 0.5 86.2%, away over 0.5 57.9%

---

## Tunable parameters (`src/predict/params.py`)

### Strength
- `XG_WEIGHT = 0.7` (:6) — xG share in performance; rest is actual goals.
- `SEASON_FULL_WEIGHT_MATCHES = 18` (:7) — games until this season fully replaces last.
- `PROMOTED_ATTACK = 0.85`, `PROMOTED_CONCEDE = 1.15` (:8-9) — default for teams with no last-season data (assume weaker).

### Form
- `FORM_MATCHES = 6` (:12) — how many recent games.
- `FORM_WEIGHTS = (6,5,4,3,2,1)` (:13) — newest first.
- `FORM_WEIGHT = 0.3` (:14) — form's share in geometric blend.
- `FORM_FLOOR = 0.25` (:15) — min form attack/concede.
- `FORM_WINDOW_DAYS = 120` (:16) — how far back to look for form games.

### Expected goals
- `CL_HOME_GOALS = 1.60`, `CL_AWAY_GOALS = 1.30` (:19-20) — hard-coded CL base.
- `ELO_KAPPA = 0.0025` (:21) — how hard Elo gap pushes goals (CL only).

### Scoreline / markets
- `RHO = -0.05` (:24) — Dixon-Coles low-score fix. Negative = more 0-0/1-1.
- `MAX_GOALS = 10` (:25) — grid size per side.
- `TOTAL_LINES = (1.5, 2.5, 3.5)` (:26), `TEAM_LINES = (0.5, 1.5, 2.5)` (:27).

### News (used outside model/)
- `NEWS_CAP = (0.75, 1.25)` (:30) — max total news effect per side.
- `ATTACK_WEAKEN/BOOST`, `CONCEDE_WEAKEN/BOOST` (:34-37) — multipliers for Kev's 4 levels (none, small, clear, major). E.g. major absence: attack x0.85.
- `MAX_FACTORS_PER_TEAM = 6`, `MAX_SEARCHES_PER_TEAM = 5` (:38-39) — Claude research limits.
- `DOSSIER_TTL = 6h`, `ODDS_TTL = 60min` (:40-41) — cache lifetimes.

### Hot takes / settlement
- `HOT_TAKE_THRESHOLD = 0.10` (:44) — flag when model vs bookmaker differ ≥10 points.
- `VOID_KICKOFF_SHIFT = 48h` (:45) — kickoff moved this much -> prediction void.
- `SETTLE_AFTER = 150min` (:46) — settle result this long after kickoff.
- `SEARCH_WINDOW_DAYS = 60` (:47) — how far ahead to look for a team's next match.

### Backtest
- `PASS_THRESHOLD = 0.02` (`backtest.py:34`) — model may trail bookies' 1X2 Brier by ≤0.02 on average.

---

## How ratings (Elo etc.) feed in

- **League matches: no Elo at all.** Ratings are league-relative, so no cross-league comparison needed.
- **CL matches only:** Elo used to compare teams from different leagues.
  - Top-5 team: league-relative rating (vs its league) + league's mean Elo. So Elo says "how strong is the league", attack/concede says "how strong vs that league".
  - Non-top-5 team: no league data -> attack/concede 1.0 + CL form; Elo is its own.
  - Elo factor only applied when **both** have Elo (`goals.py:30`).
- Elo source = ClubElo. Uses today's ratings for future matches (`ratings.py:105`).

---

## Backtest

### How it works
- One league season at a time, all 5 leagues.
- For each match in the football-data.co.uk file (has closing odds):
  - Take only Understat matches strictly before that date (this + last season) (`backtest.py:102-103`).
  - Build league base, season ratings, form (same-league only), combine -> expected goals -> grid -> 1X2 + O/U 2.5.
- Bookmaker side: closing odds -> probabilities via `devig` (1/odds, rescaled to sum 1; strips bookie margin) (`odds.py:9`).
  - Closing odds = last odds before kickoff. Considered the sharpest public benchmark.
- Scores: mean Brier model vs book, for 1X2 and O/U 2.5. Plus hit counts.
- PASS if mean (model − book) 1X2 Brier gap across leagues ≤ 0.02.

### What 2025 results said (`docs/backtest-2025.md`)
- **Bookmaker comparison not run.** football-data.co.uk timed out (22 Oct 2026). Table blank, verdict pending.
- Model-only 1X2 Brier on 2025/26 (Understat matches):
  - PL 0.6223, La Liga 0.5896, Bundesliga 0.5806, Serie A 0.6038, Ligue 1 0.5937. **Mean 0.5980.**
- Baseline (always predict league's own H/D/A frequencies, cheating in-sample): 0.6534 / 0.6299 / 0.6477 / 0.6579 / 0.6411.
  - So model beats naive baseline by ~0.05. Good sign, but bookies are the real bar.
- No accuracy % (hit rate) recorded yet.
- Parameter grid (48 combos of rho, form_weight, full):
  - Best: rho -0.08, form_weight **0.1**, full **26** -> 0.5927.
  - Current defaults rank **31 of 48** (0.5980). Worst 0.6041.
  - rho barely matters for 1X2.
  - Best values sit at grid edge -> grid should be extended.
  - Tuned + scored on same season -> optimistic.
  - Defaults left unchanged; plan was to change only if live run says FAIL.

---

## ADR 0001 in plain words

- Decision: **the stats model makes every probability. AI only nudges.**
- Claude researches team news -> News Dossier. Kev (now local kev-4b, not fine-tuned) scores impact level. Code maps levels to capped multipliers on expected goals.
- Why:
  - AI-guessed % aren't calibrated (calibrated = when it says 70%, it happens ~70% of the time).
  - Asking AI per market contradicts itself (e.g. 75% Over 2.5 but 30% BTTS).
  - One scoreline grid keeps all markets consistent and testable.
- Rejected: AI only; Jev per market; stats only (blind to injuries/rotation).

---

## Weird, unfinished or risky

- **Backtest vs bookmakers never run.** Model has no proof it's near market quality. Top priority.
- **Defaults look sub-optimal.** Grid says form_weight 0.1 / full 26 beat current 0.3 / 18. Not applied.
- **Backtest ≠ live model.**
  - No Elo, no news, no CL in backtest.
  - Backtest form uses same-league Understat only; live form uses football-data.org results incl. CL (goal-only when xG can't be matched).
  - So a PASS wouldn't cover the CL path or the news layer.
- **CL path is mostly untested against data.**
  - `CL_BASE` 1.60/1.30 and `ELO_KAPPA` 0.0025 are hand-picked, not fitted.
  - Non-top-5 teams: attack/concede fixed at 1.0, form from CL games only (their domestic league ignored). Thin signal; Elo does most work.
  - Top-5 team gets league-mean Elo, other team gets own club Elo. Mixed meanings in one formula.
  - ClubElo missing a non-top-5 club -> hard error (`ratings.py:172`, test `test_cl_club_missing_from_clubelo_raises_naming_the_club`).
- **Inconsistent averages.**
  - `league_base` uses actual goals; `_season_ratio` divides by xG-blended performance; form divides by league base (goals). Small mismatch in what "1.0" means.
- **Form window crosses summer.** 120 days early in season reaches back into last season's end. Probably fine, but "form" then means April games.
- **Domestic cups dropped from form** (no competition average) (`ratings.py:205`).
- **Team concede direction is easy to misread**: high concede = bad defence.
- **Grid truncated at 10 goals** and renormalised. Harmless at real-world xG.
- **Dixon-Coles could go negative** only if ρ or xG huge (e.g. ρ = -0.05 needs xG > 20). Not a real risk; no guard though.
- **News cap is per side product**, so many small factors saturate at ±25%. Kev is untuned (not fine-tuned) per ADR.
- **Aliases for football-data.co.uk written from memory** — first live run may stop on unmapped names (`backtest.py:242`).
- `pick` tie-break favours first key (home/over/yes) — slight bias in hit counts on exact ties (rare).
