# Map: Rewrite predict for three Markets

Label: wayfinder:map

## Destination

A locked rewrite spec (`docs/specs/<date>-predict-rewrite.md`) for a fresh `predict` CLI that gives Match Result, Total Goals 1.5 and Total Goals 2.5 for one Match in the top-5 leagues or Champions League: stats model sets the %, local Kev nudges from Team News, API-Football shown as Second Opinion, Claude writes the Conclusion. Every decision made, ready to slice into build tickets. The build itself is out of this map.

## Notes

- Domain: football forecasting; terms per `GLOSSARY.md` (Market, Match Result, Total Goals, Line, Projected Goals, xG, Team News, News Dossier, Prediction History, Second Opinion, Conclusion). Keep it in sync while grilling.
- Algorithm source: `docs/football_match_expected_goals_prediction_research.md`. Old fine-tune map (`.scratch/kev-finetune/`) holds measured Kev facts (kev-4b on MLX, ~2 s/request warm, label schema) worth zooming into.
- Standing decisions from charting (user, 2026-12-09):
  - Exactly three Markets: Match Result (H/D/A), Total Goals O/U 1.5, Total Goals O/U 2.5 (both teams combined).
  - Stats model sets every %; one score grid feeds all three Markets (ADR 0001 stays). Parametric core, no training on our side: no calibrator, no Kev fine-tune. No pre-trained GBDT either (research found none worth using).
  - Kev = locally hosted kev-4b (`scripts/kev-serve.sh`), zero-shot, scores Team News into a capped Projected Goals nudge.
  - Claude Agent SDK (subscription login, never `ANTHROPIC_API_KEY`) researches Team News and writes the Conclusion; text only, never a %.
  - Live info (FotMob or similar; FotMob automation ruled out by research, source chosen in Team News pipeline) feeds Team News; API-Football `/predictions` is the Second Opinion, shown beside our %, never blended.
  - Competitions: Premier League, La Liga, Bundesliga, Serie A, Ligue 1, Champions League.
  - Keep a Prediction History of every Prediction (unscored); caches stored separately.
  - Rewrite form: same repo, Python + uv; v1 archived on branch `archive/v1`, `src/` + `tests/` wiped, fresh package; CLI stays `uv run predict "Arsenal v Chelsea"`.
- Tracker: local markdown (`.scratch/predict-rewrite/`).
- Skills: grilling tickets also call `domain-modeling`; the module-layout ticket uses `codebase-design`.

## Decisions so far

<!-- one line per resolved ticket -->

- [API-Football predictions and fixtures](issues/01-api-football-second-opinion.md): real H/D/A % but O/U is only a pick string, no probability; free plan blocks season 2026 queries, only date ±1 day ⇒ Second Opinion near kickoff only; Pro ($16/mo) unlocks fixtures + injuries + lineups.
- [Live team news source](issues/02-live-team-news-source.md): API-Football `/injuries` + `/fixtures/lineups` primary; ESPN (lineups, form) + FPL (PL injuries) fallback; FotMob not automatable (ToS ban, signed header since 2026-12-02) → link only; SofaScore blocked.
- [Pre-trained GBDT football models](issues/13-pretrained-gbdt.md): none maintained + licensed + better than base rates; stay parametric (time-decayed DC grid gives O/U free and stays current).
- [Stats data sources](issues/03-stats-data-sources.md): football-data.co.uk = results to 1993 + xG for 2026/27 only (Understat down, FBref dropped); UEFA API = UCL results, no free UCL xG; ClubElo API dead (HTML fallback) → fit league offsets from pooled UEFA + domestic results.
- [Get an API-Football key](issues/04-api-football-key.md): key in `~/.predict/.env`; Free = fixtures by date only today−2…today (no future), season 2026 blocked; by-fixture-id predictions/injuries/lineups work; real responses in `assets/api-football/`.
- [API-Football plan: Free or Pro](issues/14-api-football-plan.md): Free only; API-Football used for `/predictions` (Second Opinion) only, skipped with a warning when credits run out or it fails; not the fixture source; injuries/lineups come from Claude web research (supersedes Live team news source pick).
- [Goals model: which parametric pieces](issues/05-goals-model.md): time-decayed Dixon-Coles MLE per league (ξ 0.0019/day, 3 seasons) on 0.7·xG + 0.3·goals, ridge prior for promoted/early season, ρ on real goals, DC τ grid → all 3 Markets; π-ratings + v1 ratios dropped; glossary Team Strength.
- [Champions League cross-league strength](issues/06-champions-league-strength.md): two-stage: domestic DC fits (non-top-5 leagues too, goals only) + per-league attack/defence League Strength shift fitted on UEFA club-comp results; UEFA γ and ρ, neutral final; ClubElo dropped; tie context text-only.
- [Team News pipeline: live info, Claude, Kev, nudge](issues/07-team-news-pipeline.md): v1 shape kept (Claude dossier → one Kev request → capped 0.75–1.25 nudge, v1 tables); open web search + Obscura MCP reader (read-only, optional), FotMob/SofaScore still banned; ≥1 URL per factor; confirmed XI → P(start) 1/0; Claude/Kev failure → warn, carry on; Sonnet default.
- [Prediction History: what and where](issues/08-prediction-history.md): SQLite `~/.predict/history.db` apart from caches; indexed columns + full JSON snapshot (redrawable); append-only, re-predict adds; partial runs saved with warnings; `predict history [<id>]`.
- [Output prototype: Markets, Second Opinion, Conclusion](issues/09-output-prototype.md): Prediction = one JSON doc (schema v1, `markets[]` list, 0–1 floats), also the API response and history body; terminal renders that JSON (variant A: Markets table, Team News + URLs, Key stats, Conclusion); `--json` prints raw.
- [Fixture source and team lookup](issues/10-fixture-source.md): football-data.org free finds the Match (14-day look-ahead), its full names are canonical; Claude web fallback when it's down; rebuilt aliases.toml + fuzzy, unmappable stats-source name → stop; API-Football id matched on the day; In-play Predictions allowed (score + minute condition the grid), finished Match refused.
- [Module layout and what to carry from v1](issues/11-module-layout.md): deep modules find/stats/goals(pure)/team_news/second_opinion/conclusion/prediction/history/render/cli + http/claude infra; pydantic schema module; seams only Claude, Kev, HTTP transport, clock; +scipy, −typesafe-sdk (raw httpx to Kev); port CachedHttp, DC grid, resolver, fd clients, Kev tables/prompt; drop the rest + v1 tests; warnings as values, exceptions only to stop; fit cache JSON.
- [Source failures, cache lifetimes and re-runs](issues/15-failures-caches-reruns.md): stats source down → last cached fit + warning, no age cap, stop only on cold cache; TTLs: current-season co.uk 6 h, UEFA 24 h, fixtures 1 h, dossier 6 h (ignored ≤75 min to kickoff without confirmed XI), Second Opinion 6 h, past data forever; `--fresh` = live caches only; in play reuses dossier + Second Opinion, rewrites Conclusion.
- [CLI flags](issues/16-cli-flags.md): `predict "<match>" [--date] [--fresh] [--no-news] [--json]`, `predict history [--team] [--limit 20]`, `history <id> [--json]`; Claude model/Kev URL/Obscura env-only; no verbose/version/no-history.
- [Write the rewrite spec](issues/12-write-spec.md): spec locked at `docs/specs/2026-12-09-predict-rewrite.md`; ADR 0001 amended; glossary synced. Destination reached.

## Not yet specified


<!-- all fog graduated 2026-12-09: Source failures, cache lifetimes and re-runs; CLI flags -->

## Out of scope

- Bookmaker odds and Hot Takes, `--share`, FPL source (user, 2026-12-09).
- Scoring Predictions against results, backtest, any evaluation (RPS/Brier/Log-Loss): old one never ran (user, 2026-12-09).
- Training any model ourselves (GBDT/LightGBM, calibrators); Kev fine-tuning; third-party pre-trained GBDTs ([research](issues/13-pretrained-gbdt.md)).
- Markets beyond the three: BTTS, Team Goals, other Lines, correct score.
- Competitions beyond top-5 + Champions League.
- Building the rewrite (follows the spec).
