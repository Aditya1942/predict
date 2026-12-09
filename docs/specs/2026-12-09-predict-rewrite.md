# predict v2: rewrite spec

Status: locked 2026-12-09. Every decision below was made with the user on the wayfinder map `.scratch/predict-rewrite/map.md`. Each section links the ticket that holds the reasoning. Terms follow `GLOSSARY.md`. Architecture rule: [ADR 0001](../adr/0001-stats-model-sets-probabilities-ai-only-adjusts.md).

## 1. What it does

`uv run predict "Arsenal v Chelsea"` gives one Prediction for one Match in the Premier League, La Liga, Bundesliga, Serie A, Ligue 1 or Champions League:

- **Three Markets**: Match Result (H/D/A), Total Goals 1.5, Total Goals 2.5 (both teams combined), each with a % and a Pick.
- **Stats model sets every %.** One time-decayed Dixon-Coles score grid feeds all three Markets.
- **Team News** comes from Claude web research. Local Kev (kev-4b, zero-shot) scores it into a capped Projected Goals nudge.
- **Second Opinion**: API-Football `/predictions`, shown beside our %, never blended in.
- **Conclusion**: Claude-written text. Never a %.
- Every Prediction is saved to the **Prediction History**.

The model is parametric. Nothing is trained on our side.

### Out of scope

- Bookmaker odds, Hot Takes, `--share`, FPL.
- Scoring Predictions, backtests, RPS/Brier.
- Training or fine-tuning any model; pre-trained GBDTs ([research](../../.scratch/predict-rewrite/issues/13-pretrained-gbdt.md)).
- Markets beyond the three: BTTS, Team Goals, other Lines, correct score.
- Competitions beyond the six listed above.

## 2. Rewrite form

- Same repo, Python ≥3.12, uv.
- Before the build starts, push branch `archive/v1` from current `main`. Then wipe `src/` and `tests/` and start a fresh `src/predict/` package.
- The CLI entry point stays `predict = "predict.cli:main"`.
- Dependencies:
  - Keep: httpx, pydantic, pydantic-settings, rich, rapidfuzz, numpy, claude-agent-sdk.
  - Add: scipy.
  - Drop: typesafe-sdk.
  - No pandas: use stdlib `csv` + numpy.
- The v1 `~/.predict/predict.db` is left alone. Nothing is migrated.

## 3. CLI ([CLI flags](../../.scratch/predict-rewrite/issues/16-cli-flags.md))

```
predict "<match>" [--date YYYY-MM-DD] [--fresh] [--no-news] [--json]
predict history [--team <name>] [--limit N]   # default 20, newest first
predict history <id> [--json]
```

- `<match>` takes two forms:
  - `"A v B"` (also `vs`, `-`, `–`, `—`): the next Match between A and B in the six Competitions.
  - A single team: that team's next Match.
  - Both look 14 days ahead.
- `--date`: the Match on that date, inside the 14-day window. No Match that day → error, nothing saved.
- `--fresh`: bypasses the live caches only (fixtures, dossier, Kev scores, Second Opinion). Never touches the CSVs or fits. For a full reset, delete `~/.predict/cache/`.
- `--no-news`: skips the Claude dossier and Kev. No nudge; a warning goes into the Prediction. The Conclusion is still written.
- `--json`: prints the raw Prediction document instead of the rendered view.
- `history --team`: the team name is resolved the same way as in `predict`.
- There is no `--verbose`, `--version`, `--leg`, `--kev-url` or `--no-history`. There is no flag to skip the Second Opinion. Every run is saved.

### Config

pydantic-settings over `~/.predict/.env`, then `./.env` (later wins). No flags.

| Env | Meaning | Default |
|---|---|---|
| `FOOTBALL_DATA_ORG_TOKEN` | fixtures, required | none |
| `API_FOOTBALL_KEY` | Second Opinion; missing → skipped with a warning | empty |
| `PREDICT_CLAUDE_MODEL` | model for the Team News, Conclusion and fixture fallback runs | Sonnet |
| `KEV_URL` | local Kev server (`scripts/kev-serve.sh`) | `http://127.0.0.1:8009` |
| `OBSCURA_PATH` | Obscura binary when it is not on PATH | empty |

Claude uses the Agent SDK with the subscription login. It never uses `ANTHROPIC_API_KEY`.

## 4. Flow of one Prediction

```
find_match ─► Match (canonical names, kickoff, Competition, live score/minute)
   ├─ stats.team_strengths ─► Strengths (α, β, γ, ρ, League Strength)
   ├─ team_news ─► TeamNews (dossier, Kev scores, multipliers, warnings)   [skipped by --no-news]
   ├─ goals.price(strengths, nudge, in_play) ─► Markets + Projected Goals
   ├─ second_opinion ─► SecondOpinion (ok | skipped + warning)
   ├─ build schema-v1 document
   ├─ conclusion(doc) ─► text
   ├─ history.save(doc)
   └─ render(doc) | print JSON
```

**Stop conditions** are exceptions. On any of them the CLI prints one line and saves nothing:

- Match not found.
- Ambiguous team under `--json`.
- No Match on `--date`.
- Finished Match.
- A stats-source team name that cannot be mapped.
- Cold stats cache while the source is down.
- Fixture source down and the Claude fallback failed too.

**Everything else** is a `Warning{source, message}` value. Warnings are collected into `warnings[]` and the run carries on.

## 5. Modules ([Module layout](../../.scratch/predict-rewrite/issues/11-module-layout.md))

These are deep modules: small interfaces with the sources, fits and prompts hidden inside.

| Module | Interface | Hides |
|---|---|---|
| `find` | `find_match(text, now, date=None) -> Match` | football-data.org, resolver + aliases, Claude fixture fallback, live score/minute, refusing finished Matches |
| `stats` | `team_strengths(match, as_of) -> Strengths` | co.uk + UEFA loaders, per-source name maps, per-league DC fits, League Strength fit, fit cache |
| `goals` | `price(strengths, nudge, in_play) -> Markets, ProjectedGoals` | pure: λ/μ, τ grid, in-play conditioning, Market sums |
| `team_news` | `team_news(match) -> TeamNews` | Claude research prompt, Kev client + questions, nudge tables |
| `second_opinion` | `second_opinion(match) -> SecondOpinion` | API-Football id match, `/predictions`, mapping to our Markets |
| `conclusion` | `conclusion(doc) -> str` | prompt |
| `prediction` | orchestrator → schema-v1 document | |
| `history` | `save / list / get` | SQLite |
| `render` | document → rich | |
| `cli` | argument parsing, stop-line printing | |
| `schema` | pydantic models for the document | |
| `names` | one helper reading `aliases.toml` | |
| `http` | CachedHttp (cache DB under `~/.predict/cache/`) | |
| `claude` | one Agent SDK runner (the only `asyncio.run`) | |

- **Seams.** Only four, with two adapters each:
  - Claude runner: SDK / fake.
  - Kev client: httpx / fake.
  - HTTP transport: httpx / `MockTransport` + recorded responses.
  - Clock: `now` is injected.

  Nothing else gets a Protocol. Sources take CachedHttp.
- **Composition root.** One `build(settings, now)`.
- **Constants.** Model constants are named constants in their own module. There is no shared `params` module.
- **Sync.** Everything is sync. Running the Second Opinion or fits in threads beside Claude happens only if a real run proves too slow.

### Carry-over from v1 (`archive/v1`)

- **Port** (copy, edit to the new interface, write new tests):
  - CachedHttp + store.
  - `scoreline_matrix`.
  - The resolver: `normalize`, `parse_query`, fuzzy matching with v1 thresholds. Query accept 85 / lead 5 / ambiguous 70 / band 10; source accept 90 / lead 5.
  - The football-data.org and football-data.co.uk clients.
  - Kev level wording, nudge tables and the `score_dossier` math.
  - The Claude research prompt and its parsing.
- **Keep as-is**: `scripts/kev-serve.sh`.
- **Rebuild**: `aliases.toml`.
- **Drop**: ClubElo, Understat, league_xg, FPL, odds_api, backtest, log, ratings, strength, params, and every v1 test.

## 6. Finding the Match ([Fixture source and team lookup](../../.scratch/predict-rewrite/issues/10-fixture-source.md))

1. **Fixture source.** football-data.org v4, free token. It covers all six Competitions with future fixtures.
2. **Canonical name.** The football-data.org full name (e.g. "Arsenal FC"), with its team id kept alongside. The short name is for display only.
3. **User text.** Lookup order:
   1. `[user]` alias table.
   2. Fuzzy match on name / short name.
   3. TLA, exact match only.

   If the result is ambiguous: the terminal asks; under `--json` it is an error listing the candidates.
4. **Model-source names** (co.uk CSVs including non-top-5 leagues, UEFA API): fuzzy match plus the per-source override tables. A name that cannot be mapped **stops** the run, naming the source and the name. The fix is to add an override.
5. **`aliases.toml`.** One checked-in file, never auto-written. Its sections all map to the canonical name:
   - `[user]`, carried over from v1.
   - `[football_data_couk]`.
   - `[uefa]`.
   - `[api_football]`, only if fuzzy matching needs help.

   Canonical names are verified against a live dump of all six Competitions' teams.
6. **Fixture fallback.** Used when football-data.org is unreachable or errors (not on a clean "not found"):
   - Claude web search returns the same Match shape (Competition, home, away, kickoff UTC, status, score/minute if live) with ≥1 URL.
   - Names map through the last cached football-data.org team lists (stale use allowed) + `aliases.toml`, with the same stop-on-unmapped rule.
   - Warning: "Match found via web, not football-data.org".
   - Never cached.
   - If Claude fails too → stop.
7. **In-play Predictions are allowed.** Score and minute come from football-data.org, fresh every time. If it lacks the minute, Claude web is the fallback. A finished Match is refused.

## 7. Goals model ([Goals model](../../.scratch/predict-rewrite/issues/05-goals-model.md), [Champions League cross-league strength](../../.scratch/predict-rewrite/issues/06-champions-league-strength.md))

### League Match

1. **Data.** The league's Matches from the last 3 seasons, from football-data.co.uk.
2. **Fit target per Match.** `0.7·xG + 0.3·goals` where xG exists (2026/27 `HxG`/`AxG`), otherwise goals. Targets can be fractional; the likelihood is a weighted Poisson.
3. **Fit.** Time-decayed Dixon-Coles MLE per league (scipy L-BFGS-B):
   - Parameters: attack αᵢ, defence βᵢ, home advantage γ.
   - Match weight `exp(−ξ·age_days)`, with `XI = 0.0019` (a named constant, untuned).
   - Ridge shrinkage toward a prior. Established teams shrink toward the league average. Promoted teams shrink toward the mean first-season params of past promoted teams in the window. This one mechanism covers both promoted teams and the early season.
4. **ρ.** Fitted per league on real goals only.
5. **Projected Goals.** `λ = αₕ·βₐ·γ`, `μ = αₐ·βₕ`. Then the Team News nudge is applied: `λ·mₕ`, `μ·mₐ`.
6. **Grid.** Independent Poisson(λ) × Poisson(μ), corrected by Dixon-Coles τ(ρ).
7. **Markets.**
   - Match Result = grid sums over home win / draw / away win.
   - Total Goals 1.5 and 2.5 = grid sums over total goals compared with the Line.
   - Pick = the answer with the highest probability.

### Champions League Match (two-stage)

1. **Team Strength.** Each club's α/β come from its own domestic league fit.
2. **Leagues outside the top 5.** PT, NL, BE, SC, TR, GR, plus the co.uk "extra" leagues (AT, CH, DK, …) get the same per-league fit on goals only.
3. **Club whose league has no data.** Rated from its UEFA results alone, shrunk toward the weakest league's prior. The Prediction carries a warning.
4. **League Strength.** One attack shift and one defence shift per league, fitted on all UEFA club-competition results from the last 3 seasons:
   - Data: UCL, UEL, UECL and qualifiers, from the UEFA API `match.uefa.com/v5/matches`.
   - Same ξ decay, goals only.
   - Domestic α/β are held fixed in this fit.
5. **Home advantage and ρ.** One UEFA γ and one UEFA ρ, fitted on UEFA matches. The final is played at a neutral venue: γ = 1.
6. **Same-league UCL Matches** take the same path; the shifts cancel out.
7. **Tie context.** First-leg score, aggregate and dead rubbers never change a %. Claude may mention them in Team News or the Conclusion.

ClubElo, π-ratings, v1 ratio ratings, the Elo nudge and fixed promoted multipliers are all dropped.

### In play

- Remaining goals are `λ·(minutes_left/90)` and `μ·(minutes_left/90)` on the same τ grid, shifted by the current score. All three Markets follow (2 goals scored → Over 1.5 = 1.0).
- The Team News nudge is unchanged. Red cards are ignored.

### Fit cache

- One JSON file per league (α/β/γ/ρ), plus the League Strength shifts, in `~/.predict/cache/fits/`.
- Keyed by league + latest result date.
- A league is refit only when its latest result date changes.
- The fit's as-of date goes into `versions`.

## 8. Team News ([Team News pipeline](../../.scratch/predict-rewrite/issues/07-team-news-pipeline.md))

Flow: Claude researches one News Dossier per team → one Kev request scores every factor → multipliers → capped nudge.

- **Dossier (v1 shape).** Per team:
  - `lineup_confirmed`.
  - Up to 6 News Factors, ranked by importance. Each factor has: `kind`, `player`, `summary` (1–2 sentences of fact), `misses_match` (yes / likely / no / n/a, resolved against kickoff), matches missed of the last 6 (absences only), and source URLs.
  - At most 4 searches per team.
  - No probabilities. The list is empty when there is no news.
- **Sources.**
  - Open web search. The prompt names preferred sources: club sites, league sites, BBC, ESPN, Sky, press conferences.
  - Every factor needs ≥1 URL, or it is dropped.
  - FotMob and SofaScore are forbidden in the prompt. Factors sourced only from those domains are dropped. FotMob appears only as a link in the output.
- **Obscura** (optional).
  - Available when `obscura` is on PATH or `OBSCURA_PATH` is set. It runs as an `obscura mcp` stdio server.
  - WebSearch finds pages; Obscura reads them, including JS-rendered ones; WebFetch is the fallback.
  - Read-only allowlist: navigate, markdown, extract, links, scroll, wait_for_text, click (consent banners only), back.
  - Missing → WebSearch + WebFetch only, with a one-line note.
- **Kev** (zero-shot kev-4b over httpx, one POST to its System One endpoint).
  - Per factor, two Score questions: attack "chances created" and defence "chances conceded". Levels: No / Small / Clear / Major. The level wording gets tightened with concrete examples (backup keeper → No real change).
  - A Noul question, "will X start?", for doubtful or likely-out players.
  - Absence and doubtful factors with `misses_match=no` are skipped.
  - **First build step:** capture one real request/response from `kev-serve.sh` into test assets.
- **Nudge** (v1 tables, unchanged).
  - multiplier = Σ P(level) × table value.
  - Weakening attack: 1, .97, .92, .85. Concede: 1, 1.03, 1.08, 1.15. Boosts mirror these.
  - Softened by P(start).
  - Per side: own attack × opponent's concede, clamped to 0.75–1.25.
- **Confirmed lineups.** No start Noul; P(start) is 1 or 0 from the XI.
- **Failure.** Never stops the Prediction.
  - Claude fails → stats-only, with a warning.
  - Kev down → the dossier is shown, no nudge, warning "start it with scripts/kev-serve.sh".

## 9. Second Opinion ([API-Football predictions](../../.scratch/predict-rewrite/issues/01-api-football-second-opinion.md), [key](../../.scratch/predict-rewrite/issues/04-api-football-key.md), [plan](../../.scratch/predict-rewrite/issues/14-api-football-plan.md))

- **Plan.** API-Football Free only; never Pro. Used only for `/predictions`. Base URL `https://v3.football.api-sports.io/`, header `x-apisports-key`.
- **Fixture id.** Matched on matchday only: one `/fixtures?date=<kickoff date>` call, fuzzy-match both teams, cache the id. Free plans only see dates from today −2 to today. Before matchday, or with no confident match → skipped with a warning.
- **Match Result.** Mapped from `percent` home/draw/away ("45%" → 0.45).
- **Total Goals.** `probabilities: null`. A pick is given only where `under_over` names or implies our Line:
  - `+1.5` → Over 1.5; says nothing about 2.5.
  - `-1.5` → Under 1.5 and Under 2.5.
  - Parse both the `±N.5` and the `Over N.5` formats.
  - Where it does not map → pick `null`, shown as "—".
- **Failure.** Out of credits (100/day), error, or missing key → skipped with a warning. Never blended into our %.

## 10. Conclusion

- Claude (same runner and model) reads the finished document and writes short text covering:
  - The three Markets.
  - Where we agree or disagree with the Second Opinion.
  - Team News, key stats and tie context.
  - A Pick per Market.
- It never states a different % from ours.
- Failure → `conclusion: null`, with a warning.
- Always rewritten on re-runs, including In-play Predictions.

## 11. Prediction document, schema v1 ([Output prototype](../../.scratch/predict-rewrite/issues/09-output-prototype.md))

- The Prediction is one JSON document. It is the CLI's `--json` output, the Prediction History body, and the future API response. Pydantic models in `schema` build it; `render` parses it back through the same models.
- Sample: `.scratch/predict-rewrite/prototype/prediction-sample.json` (also on branch `prototype/output-json`).

```
schema_version: 1
id, made_at (ISO UTC)
match: {competition, competition_name, home, away, kickoff, status, score?, minute?, source_ids{football_data_org, api_football?}}
markets[]: {market: match_result|total_goals, line?, probabilities{home,draw,away | over,under} (0–1), pick}
projected_goals: {stats{home,away}, final{home,away}, team_news_multiplier{home,away}}
second_opinion: {source, status: ok|skipped, markets[] (our shape; O/U probabilities null + pick|null), advice, raw}
team_news: {lineups{status, expected_at}, factors[]}
key_stats: {home, away}: {attack, defence, xg_for_last6, xg_against_last6, league_strength}
conclusion: str | null
warnings[]: {source, message}
versions: {app, claude_model, kev_model, fit params (ξ, window), data_as_of per league / UEFA}
```

- `markets` is a list, so adding a Line later does not change the schema.
- `team_news.factors[]` holds each dossier factor: `team`, `kind`, `player`, `summary`, `misses_match`, `sources[]`. It adds Kev's result: per-question level probabilities, P(start), and the display fields `affects` (attack/defence/null), `direction` (up/down/none) and `level` (the most likely Kev level). This keeps the full dossier and the Kev scores in the body, so the stored Prediction can be redrawn.
- `match.status`, `score` and `minute` are new compared with the sample; they come from In-play Predictions.

### Terminal view (variant A)

1. Header: Match, Competition, kickoff, `#id`, made_at, plus score/minute when in play.
2. Markets table: Market | Ours | Pick | Second Opinion.
3. Projected Goals line: final, stats, multipliers.
4. Team News panel, with source URLs inline and a FotMob link.
5. Key stats panel.
6. Conclusion panel.
7. Warnings.

## 12. Prediction History ([Prediction History](../../.scratch/predict-rewrite/issues/08-prediction-history.md))

- **Storage.** SQLite at `~/.predict/history.db`, kept apart from `~/.predict/cache/`.
- **Columns.** `id`, competition, home, away, kickoff, made_at (indexed), plus the JSON body (`model_dump_json()`).
- **Writes.** Append-only. Every run adds a row, re-predicts included. No delete or edit.
- **Partial runs.** Saved with their warnings. A run that hits a stop condition saves nothing.
- **Match identity.** Competition + home + away + kickoff date, on canonical names. Source ids are stored but not relied on.
- **`history`.** Lists made_at, Match, kickoff and Picks.
- **`history <id>`.** Redraws the stored document with the normal renderer. No re-fetch, no recompute.

## 13. Caches and source failures ([Source failures, cache lifetimes and re-runs](../../.scratch/predict-rewrite/issues/15-failures-caches-reruns.md))

All caches live under `~/.predict/cache/`. Nothing is evicted; the user wipes it manually.

| Item | Lifetime | `--fresh` bypasses |
|---|---|---|
| Past-season co.uk CSVs, past UEFA results | forever | no |
| Current-season co.uk CSV | 6 h | no |
| Current-season UEFA results | 24 h | no |
| Fits | until the latest result date changes | no |
| football-data.org fixture list | 1 h | yes |
| football-data.org team lists | 7 d; any age as stale fallback | no |
| Live score / minute | never cached | n/a |
| News Dossier | 6 h; ignored once kickoff is ≤75 min away without `lineup_confirmed` | yes |
| Kev scores | keyed by dossier hash | yes |
| API-Football fixture id | forever | no |
| Second Opinion | 6 h | yes |
| Claude fixture-fallback result | never cached | n/a |

- **Stats source down** (co.uk or UEFA API): use the last cached fit, with no age cap. A warning names the source and the fit's as-of date and age. Stop only on a cold cache: no fit for that league, ever.
- **In-play re-run:** score/minute fresh; the cached dossier and Second Opinion are reused; the Conclusion is rewritten.

| Failure | Effect |
|---|---|
| football-data.org down | Claude fixture fallback, warning; if that fails too → stop |
| co.uk / UEFA down | stale fit + warning; cold cache → stop |
| Claude (Team News) | stats-only + warning |
| Kev down | dossier shown, no nudge, warning |
| API-Football (credits, error, no key, not matchday, no id match) | Second Opinion skipped + warning |
| Claude (Conclusion) | `conclusion: null` + warning |
| Obscura missing | WebSearch + WebFetch, note |

## 14. Tests

- **Method.** TDD at module interfaces. pytest never touches the network.
- **`goals`.** Property tests: the grid sums to 1; Market sums are consistent; in play with 2 goals scored → Over 1.5 = 1.
- **`stats`.** Recovers known α/β from synthetic leagues. Fit-cache keying is tested.
- **Sources.** Tested against recorded real responses through `MockTransport` (API-Football responses are already in `.scratch/predict-rewrite/assets/api-football/`).
- **Kev client.** Tested against the captured `kev-serve.sh` exchange.
- **Claude.** Through the fake runner.
- **Live smoke test.** Opt-in `pytest -m live`: one real Prediction.

## 15. Left to the build

These are not decisions; they are things the build finds out:

- Whether the football-data.org free tier gives the live minute. If not, use Claude web, as decided.
- Whether a real run is slow enough to need threading.
- `[api_football]` alias section: only if fuzzy matching misses.
- If Understat returns, its npxG history is a possible later xG source. Not in v1 of the rewrite.

## Suggested build slices

Each slice ends in something runnable:

1. Archive v1, wipe, scaffold the package with `schema` and `http`.
2. `find` + `aliases.toml` + `history` + `render`, running on a stats stub.
3. `stats` + `goals` for league Matches.
4. UEFA + League Strength for UCL Matches.
5. In play.
6. `team_news` (Kev capture first).
7. `second_opinion`.
8. `conclusion`.
9. Live smoke test.
