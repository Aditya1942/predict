# predict: docs, history, status

## What it is

- Personal Python CLI. Gives probabilities for one upcoming football Match.
- Goal: impress the group chat, backed by a real track record. No betting money.
- Covers 6 Competitions only: Champions League, Premier League, La Liga, Bundesliga, Ligue 1, Serie A.
- One Match at a time. Before kickoff only. No live, no batch.
- Markets: Match Result, BTTS, Total Goals (1.5/2.5/3.5), Team Goals per team (0.5/1.5/2.5).

## How it works (one pass)

- Stats model sets the numbers. AI only nudges them (ADR 0001).
- Team rating = Season Strength^0.7 x Form^0.3.
  - Season Strength: xG + goals vs league average. Blended with last season early on.
  - Form: last 6 Matches, recent ones weigh more.
- Ratings -> Projected Goals per team.
- Projected Goals -> Dixon-Coles scoreline grid (0-10 each side) -> every Market.
- Team News: Claude researches injuries/suspensions/streaks on the web -> News Dossier.
- Kev (local model on the Mac) scores each News Factor -> adjusts Projected Goals, max +/-25%.
- Odds from The Odds API -> Bookmaker Probability -> Hot Takes (10+ point gap).
- Each run saved. Scored after the Match in the Prediction Log.

## Install and run

- Needs Python 3.12+ and uv.
- `cd ~/Documents/personal/predict && uv sync`
- Check: `uv run predict --help`
- Keys in `~/.predict/.env` (a `.env` in current folder overrides it):
  - `FOOTBALL_DATA_ORG_TOKEN` : required. Free at football-data.org.
  - `ODDS_API_KEY` : optional. Free at the-odds-api.com, 500 credits/month. Without it: no odds, no Hot Takes.
  - Optional: `CLAUDE_MODEL` (default claude-opus-5-5), `KEV_URL` (default http://127.0.0.1:8009, empty = off), `KEV_MODEL` (kev-4b), `PREDICT_HOME` (~/.predict).
- Log in to Claude once: run `claude`. Research uses your subscription.
- Do NOT set `ANTHROPIC_API_KEY`. It would bill the API. CLI warns.
- Start Kev in its own terminal (external SSD plugged in, weights at /Volumes/KINGSTON/kev/hf):
  - `scripts/kev-serve.sh` -> wait for port 8009. Setup notes at top of script.
  - Not running = no news adjustment (prediction still made).

### Commands

- `uv run predict "Arsenal v Chelsea"` : next meeting. `v`, `vs`, `-` all work.
- `uv run predict arsenal` : team's next Match.
- `--share` : WhatsApp text, copied to clipboard, marks this one as the Counted Prediction.
- `--fresh` : ignore cached news (cache lasts 6h).
- `--model claude-sonnet-5-5` : cheaper / when usage limit hit.
- `uv run predict log` : Hit Rates, Hot Take record, last 10 scored Matches.
- `uv run python -m predict.backtest --season 2025` : check model vs bookmaker closing odds. No keys.
- Best routine: run day before; ~1h before kickoff run `--fresh --share`.

### Where things live

- `~/.predict/predict.db` : SQLite. Cache, dossiers, odds, Predictions, Results. Deleting it erases your record.
- `src/predict/params.py` : all model constants.
- `src/predict/data/aliases.toml` : team nicknames and per-source name fixes.

## Glossary (one line each)

- **Match**: one scheduled game, home vs away.
- **Market**: a question about a Match with fixed answers, each with a probability.
- **Match Result**: home / draw / away.
- **BTTS**: do both teams score? yes/no.
- **Total Goals**: combined goals over/under a Line.
- **Team Goals**: one team's goals over/under a Line.
- **Line**: the half-goal cutoff, e.g. 2.5.
- **Projected Goals**: goals a team is predicted to score in the upcoming Match.
- **xG**: chance quality from shots in past Matches.
- **Competition**: one of the 6 covered leagues/cups.
- **Season Strength**: team level this season, blended with last season early.
- **Form**: team level over last 6 Matches, recent weighted more.
- **Team News**: absences, rotation, streaks that change a team for one Match.
- **News Factor**: one item of Team News.
- **News Dossier**: written summary of one team's news, with sources, that the AI scores.
- **Prediction**: all Market probabilities for one Match at one time.
- **Counted Prediction**: the one per Match that gets scored (latest shared, else last before kickoff).
- **Bookmaker Probability**: odds turned into %, margin removed.
- **Hot Take**: your % differs from bookies by 10+ points.
- **Prediction Log**: permanent record, locked at kickoff, scored vs Result.
- **Result**: score after 90 min + stoppage. Extra time/pens ignored.
- **Void**: Match postponed/cancelled/abandoned/awarded/moved 48h+. Never scored.
- **Pick**: answer with highest probability in a Market.
- **Hit**: Pick matched the Result.
- **Hit Rate**: Hits / scored Markets, per Market.

## Timeline (git log)

### 23 Oct 2026: whole v1 built in one day (24 commits)

- Docs first: glossary, ADR, spec, plan.
- Core math: domain types, Dixon-Coles grid, Markets, Projected Goals, Season Strength, Form.
- Plumbing: SQLite store, cached HTTP client.
- Data sources: football-data.org (Matches, Results), fuzzy team-name matching, Understat (xG), ClubElo (cross-league strength, with saved fallback).
- `predict` command (stats only), saving Predictions.
- Backtest vs closing odds.
- Bookmaker odds + Hot Takes.
- Team News: Claude research with dossier reuse; Jev scoring with capped adjustment.
- Share view, CLI flags, settlement, Prediction Log.
- Several fix commits (timezones, team matching, locking after kickoff), ruff format, README, HOW-TO-RUN.

### 8 Dec 2026: resilience + local model (3 commits)

- Team News scoring moved from hosted Jev to local Kev (kev-4b on MLX).
- Champions League Matches now run without ClubElo (with a warning).
- football-data.co.uk used as backup for league xG when Understat is down.

## Planned vs done vs open

### Done (all 16 plan tasks)

- Every task in `docs/superpowers/plans/2026-10-22-predict-cli.md` has a matching commit.

### Not done / open

- Backtest never actually run vs bookmakers. football-data.co.uk timed out at build time. `docs/backtest-2025.md` result = pending. Params unchanged.
- First-run live checklist (HOW-TO-RUN section 6) not confirmed. Many parts were built from API docs, not tested live.
- TODO.md: add API-Football `/predictions` endpoint as an extra prediction source.
- Untracked files not committed: `TODO.md`, research doc on fine-tuning Kev/Jev in `docs/`, `.scratch/`, `.claude/`.

## Test status (run 8 Dec 2026)

- `uv run pytest -q`: **573 passed, 1 failed**, ~51s.
- Failing: `tests/test_cli.py::test_missing_token_is_a_clear_error`.
  - Cause: test deletes the env var but the app still reads your real `~/.predict/.env`. So the token is found.
  - Worse: the test then ran a real prediction. Output showed "Odds credits remaining: 496", so it hit live APIs and spent odds credits (maybe Claude too).
  - Fix idea: point the settings at a temp home / no env file in that test.
- HOW-TO-RUN says "561 tests". Now 574. Number is stale.

## Gaps: design spec vs what exists

- **Jev -> Kev.** Spec says hosted Jev scores news. Code now uses local Kev via `scripts/kev-serve.sh`. Spec not updated.
- **Env vars.** Spec lists `TYPESAFE_API_KEY`, `JEV_MODEL`. Code uses `KEV_URL`, `KEV_MODEL`; no TypeSafe key (Kev runs keyless; typesafe-sdk still a dependency as the client).
- **ClubElo down.** Spec: cross-league CL Match fails if no saved ratings. Now: it goes ahead with a warning, teams not compared across leagues.
- **Understat down.** Spec has no fallback. Now football-data.co.uk is a backup (goals only where no xG).
- **CLI library.** Plan lists typer. Code uses argparse; typer not a dependency.
- **Backtest gate.** Spec says model is checked before trusted. Check never ran.
- Otherwise spec matches: 6 Competitions, Markets/Lines, +/-25% cap, 10-point Hot Takes, Void/Result rules, 6h dossier reuse, FPL injury hints (`sources/fpl.py` exists).
