# Core: CLI, pipeline, wiring, config, store

Covers `src/predict/{__init__,cli,pipeline,wiring,config,errors,log,http,store}.py`, `.env.example`, `pyproject.toml`.

## TL;DR

- `predict "Arsenal v Chelsea"` → finds next match → rates it → (optional) Claude researches team news, local Kev scores it → Poisson-style market probabilities → compares to bookmakers → saves to SQLite → prints.
- `predict log` → shows hit rates of past predictions.
- Everything lives in one SQLite file: `~/.predict/predict.db`.
- Only required secret: `FOOTBALL_DATA_ORG_TOKEN`.

---

## Files

### `__init__.py`
- Empty. Nothing here.

### `cli.py` — entry point
- Purpose: parse args, build services, run predict or log, print, map errors to exit codes.
- `main(argv=None, services=None) -> int` (cli.py:75). Installed as `predict` (pyproject.toml:18).
  - `services` param is a test seam. If given, no `.env` read, no progress lines, not closed at end.
- `choose_team(candidates)` (cli.py:39): interactive picker when team name is ambiguous.
  - 1 candidate → "Did you mean X? [y/N]". Anything but y/yes → `Declined`.
  - Many → numbered list, loops on bad input, blank = cancel → `Declined`.
- `_parser()` (cli.py:56): argparse definition.
- `_status()` / `_ask()` (cli.py:27,32): write to **stderr** so stdout is only the prediction (pipe-safe).
- `_settle()` (cli.py:129): calls `log.settle_pending`; a `SourceError` becomes a one-line warning, command continues.
- `_missing_token()` (cli.py:69): friendly message if token missing.
- Calls: `config.Settings`, `wiring.build`, `Predictor.find_match/predict`, `log.settle_pending/summarize`, `render.full_view/share_text/log_view/copy_to_clipboard`, `news.research.api_key_warning`.

### `pipeline.py` — the brain of a run
- `Predictor` class (pipeline.py:50). Built by wiring. Takes sources via Protocols (`UpcomingSource`, `Rater`, `OddsSource`, `DossierSource`) so tests can fake them.
- `find_match(query, choose) -> Match` (pipeline.py:81)
  - `teams.parse_query` splits "A v B" / "vs" / "-" into 1 or 2 team texts.
  - `_resolve` → `TeamResolver.resolve_query`; on `AmbiguousTeam` calls `choose` (the CLI picker).
  - Fetches first team's upcoming matches for today → +60 days (`SEARCH_WINDOW_DAYS`, params.py:47).
  - Drops matches already kicked off (list may be cached).
  - 2 teams → keep fixtures with both teams, either home/away order.
  - Returns earliest. None → `MatchNotFound`.
- `predict(match, fresh, model, share) -> Prediction` (pipeline.py:108)
  1. Lock check: now ≥ kickoff → `PredictionLocked`.
  2. `ratings.rate_match(match)` → base projected goals + `ratings_note`.
  3. `_news(...)` → adjusted projected goals + news fields.
  4. `scoreline_matrix` → `market_probabilities`.
  5. `_bookmaker_fields` → odds, hot takes, credits left.
  6. Lock check **again** (research can take minutes) (pipeline.py:123-126). Timestamp = this moment.
  7. Build `Prediction`, `store.save_prediction`, return with id.
- `_news` (pipeline.py:140): soft-fails.
  - Kev off (`kev is None`) → base goals, note "Kev turned off (KEV_URL is empty)". Claude not run.
  - `ResearchFailed` / `KevFailed` → base goals + reason. Usage-limit reason gets "rerun with --model claude-sonnet-5-5" (pipeline.py:182).
  - `SourceError` → base goals + error text.
  - Success → `apply_impacts`, records `impacts`, `news_applied`, `claude_model`, `kev_model`.
  - Kev told **today's** date, not the dossier's date.
- `_bookmaker_fields` (pipeline.py:161): soft-fails.
  - No odds key → note "no ODDS_API_KEY set".
  - `OddsUnavailable` → note with reason.
  - Only `OddsUnavailable` caught; `OddsApi` converts its own HTTP/source errors to that (odds_api.py:99-116).

### `wiring.py` — builds real objects
- `Services` dataclass (wiring.py:33): store, fdo, resolver, ratings, predictor, now, close, odds, kev.
- `build(settings, now, progress)` (wiring.py:46), in order:
  1. `Store(PREDICT_HOME/predict.db)`.
  2. One `httpx.Client`, 30s timeout, follows redirects.
  3. `CachedHttp` over store + client.
  4. `FootballDataOrg` (token). **Downloads team list for every Competition** (cached a day) — slow first run (~1 min).
  5. `Aliases.load()` + `TeamResolver`.
  6. League xG: `UnderstatWithBackup(Understat, FootballDataCoUk)`.
  7. `RatingsService(fdo, league_xg, ClubElo, resolver)`.
  8. `OddsApi` only if `ODDS_API_KEY` set. Uses raw client, not `CachedHttp`.
  9. `DossierService(ClaudeResearcher(progress), Fpl, resolver, store)`.
  10. `LocalKev(kev_url, kev_model)` only if `KEV_URL` non-empty.
  11. `Predictor(...)`.
- Any exception during build → closes client + DB, re-raises (wiring.py:74).

### `config.py` — settings
- `Settings` (pydantic-settings) (config.py:12). Env vars are case-insensitive field names.
- Reads `~/.predict/.env` then `./.env`; working-dir one wins per key (config.py:9).
- `predict_home` gets `~` expanded.
- Built only when needed, never at import → `predict --help` works with no token.

### `errors.py` — exception types
- `SourceError(source, detail)` — a data source failed. Message "host: detail".
- `TeamNotFound(text, suggestions)` — message includes "(try: …)".
- `AmbiguousTeam(text, candidates)` — caught in pipeline, never reaches user.
- `MatchNotFound(detail)`.
- `PredictionLocked(match)` — "Kickoff has passed — Predictions are locked."
- `OddsUnavailable(reason)`, `ResearchFailed(reason)`, `KevFailed(reason)` — soft failures, turned into notes on the prediction.

### `log.py` — settling + scoring past predictions
- `settle_pending(store, fdo, now)` (log.py:22)
  - Finds predicted matches with no result whose kickoff was ≥150 min ago (`SETTLE_AFTER`, params.py:46).
  - Asks football-data.org in batches of 20.
  - Void if status POSTPONED/CANCELLED/SUSPENDED/AWARDED, or kickoff moved >48h (`VOID_KICKOFF_SHIFT`) — even if since played.
  - FINISHED + result → saved as finished (90-min score).
  - Anything else (in play, missing) → skipped, retried next run.
- `counted_prediction(preds)` (log.py:55): one prediction per match is scored.
  - Must be created before kickoff.
  - Latest **shared** one wins; else latest created.
- `outcome(market_id, result)` (log.py:67): what happened for a market id. Market ids: `result`, `btts`, `total:<line>`, `team:home|away:<line>`. Unknown → `ValueError`.
- `summarize(store) -> LogSummary` (log.py:108)
  - Hit rates per group: Match Result, BTTS, Total Goals X, Team Goals X (home+away merged).
  - A "hit" = model's top pick (`pick`) equals outcome.
  - Hot takes hit = model higher than bookies and it happened, or lower and it didn't (log.py:94).
  - `recent` = last 10 counted, newest first.
  - Void/unsettled matches never count.

### `http.py` — cached HTTP
- `CachedHttp.get_text / get_json(url, ttl, params, headers, min_interval)` (http.py:33,44).
- Flow (`_get`, http.py:56):
  1. Key = url + sorted params, **minus `apiKey`** (secret never stored) (http.py:15,98). Headers not in key.
  2. Cache hit younger than `ttl` → return it, no request.
  3. Else throttle per host (`min_interval` seconds since last real request to that host).
  4. GET. Transport error or non-2xx → `SourceError`, nothing cached.
  5. Parse first (invalid JSON → `SourceError`, not cached), then cache.
- `ttl=0` always refetches but still stores latest (used as fallback by ClubElo via `cache_latest`).

### `store.py` — SQLite
- `Store(path)` (store.py:58). Creates parent dir. `":memory:"` for tests.
- Tables (store.py:10):
  - `http_cache(key, body, fetched_at)` — one row per key, overwritten.
  - `predictions(id, match_id, kickoff, created_at, shared_at, body)` — body = full Prediction JSON. Every run adds a row.
  - `dossiers(id, match_id, created_at, claude_model, body)` — Claude news dossiers; latest wins.
  - `results(match_id PK, status, home_goals, away_goals, settled_at)` — finished/void.
- Methods: `cache_get/put/latest`, `save_prediction`, `update_prediction`, `predictions_for_match`, `all_predictions`, `save_dossier`, `latest_dossier`, `save_result`, `results`, `unsettled_match_ids`.
- All datetimes stored as UTC ISO strings.

### `.env.example`
- `FOOTBALL_DATA_ORG_TOKEN=` (required), `ODDS_API_KEY=`, optional `CLAUDE_MODEL`, `KEV_URL`, `KEV_MODEL`, `PREDICT_HOME`.

### `pyproject.toml`
- Python ≥3.12. Deps: httpx, pydantic, pydantic-settings, rich, rapidfuzz, numpy, claude-agent-sdk, typesafe-sdk.
- `typesafe-sdk` is used by `news/scoring.py` (Kev client).
- Dev: pytest, ruff (line 120). Build: hatchling.

---

## CLI commands

### `predict <query...> [--share] [--fresh] [--model ID]`
- `query`: one team (`predict arsenal`) or two (`"Arsenal v Chelsea"`, also `vs`, `-`). Can be one quoted arg or several words.
- Flags can go anywhere (`parse_intermixed_args`, cli.py:84).
- `--share`: also prints a short group-chat text (with your Match Result record), copies it via `pbcopy` (macOS only), marks prediction shared (affects which prediction is scored).
- `--fresh`: ignore cached News Dossier, re-run Claude research.
- `--model ID`: Claude model for this run (default `CLAUDE_MODEL` = `claude-opus-5-5`).
- `--help`: works without a token.

### `predict log`
- Takes no args. Extra args → usage message, exit 2 (cli.py:78).
- Settles finished matches, then prints hit rates, hot takes, recent results.

### Exit codes
- 0 ok / help.
- 1 missing token, team not found, no match, locked, source error, user declined picker.
- 2 bad usage.

---

## Prediction run, step by step

1. `cli.main` checks if first arg is `log`. Not → argparse.
2. Warns on stderr if `ANTHROPIC_API_KEY` is set (Claude would bill API key, not subscription) (cli.py:87).
3. `Settings()` loads env/.env. Missing token → message, exit 1.
4. Prints "Working… (first run downloads team lists, about 1 minute)" to stderr.
5. `wiring.build` creates store, HTTP, sources, resolver (fetches all competitions' teams), predictor.
6. `_settle` → `log.settle_pending` fills results of old matches (network call to football-data.org every run).
7. `Predictor.find_match` → parse query → resolve teams (maybe interactive prompt) → upcoming fixtures → earliest.
8. `Predictor.predict` → lock check → ratings → news (Claude research + Kev scoring, or skip) → market probabilities → bookmaker odds + hot takes → lock check again → save to DB.
9. `render.full_view` printed to stdout (kickoff shown in system timezone).
10. If `--share`: `summarize` for record → `share_text` printed + copied.
11. `finally`: close HTTP client + DB.

---

## Config / keys / storage

| Env var | Needed? | Default | Effect |
|---|---|---|---|
| `FOOTBALL_DATA_ORG_TOKEN` | yes | — | fixtures, teams, results |
| `ODDS_API_KEY` | no | "" | bookmaker odds + hot takes; empty = skipped |
| `CLAUDE_MODEL` | no | `claude-opus-5-5` | news research model |
| `KEV_URL` | no | `http://127.0.0.1:8009` | local Kev server; empty = no news at all |
| `KEV_MODEL` | no | `kev-4b` | label saved on predictions |
| `PREDICT_HOME` | no | `~/.predict` | where `predict.db` lives |
| `ANTHROPIC_API_KEY` | avoid | — | if set, Claude bills it; CLI warns |

- `.env` locations: `~/.predict/.env`, then `./.env` (wins).
- Data: `~/.predict/predict.db` (SQLite) — HTTP cache, predictions, dossiers, results.
- Kev server started by `scripts/kev-serve.sh` (separate process, must be running or news fails soft).
- Claude research uses the Claude login/subscription via `claude-agent-sdk`.

---

## Errors & logging

- No logging framework. Just `print` to stderr for status/warnings, stdout for the prediction.
- Hard failures (exit 1, one-line message): `TeamNotFound`, `MatchNotFound`, `PredictionLocked`, `SourceError`, `Declined` (cli.py:118-123).
- Soft failures (prediction still saved, reason in a note shown in footer): no odds key, odds unavailable, Kev off, research failed, Kev failed, source error during news.
- Settle failure = warning only.
- Anything else (e.g. `ValueError`, Ctrl-C) → raw Python traceback.
- "log.py" is the **Prediction Log** (scoring), not logging.

---

## Weird / unfinished / risky

- `store.update_prediction` is unused in `src/` (only tests). Sharing is set at creation, not updated later.
- Stale docstrings: `pipeline.py:1` says "stats-only Prediction" (now includes news + odds); `store.py:1` says "more tables from later tasks".
- `config.py:9` always reads `~/.predict/.env`, even if `PREDICT_HOME` points elsewhere.
- You can't predict a team literally called "log" — first arg `log` is always the log command.
- `predict log --help` → usage error (exit 2), not help.
- Every run (predict and log) makes a network call to settle old matches, plus team-list fetches (daily cache).
- `_bookmaker_fields` only catches `OddsUnavailable`. Fine today (OddsApi wraps everything), but fragile if that changes.
- `http_cache` never purged; DB grows forever. Predictions also pile up (one row per run).
- Clipboard is macOS-only (`pbcopy`).
- Prompts read stdin: non-interactive use with ambiguous team → "No team chosen", exit 1.
- Kev on by default pointing at localhost. If server not running, every run quietly falls back to stats-only (note in footer).
- Default Claude model is Opus (expensive / usage-limited); usage-limit failures suggest Sonnet.
- Throttle (`http.py:82`) is per process only; resets each run.
