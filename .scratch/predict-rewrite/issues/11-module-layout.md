# Module layout and what to carry from v1

Type: grilling
Status: resolved
Assignee: Aditya Parmar
Blocked by: 05, 06, 07, 08, 09, 10

## Question

Using `codebase-design`: the fresh package's deep modules and seams (sources, goals model, Team News, Second Opinion, Conclusion, history, CLI), dependencies (drop typesafe-sdk etc.), test strategy, and which v1 pieces (CachedHttp, aliases.toml, Dixon-Coles grid, kev-serve.sh) are carried over vs rewritten. Seam from [Output prototype](09-output-prototype.md): pipeline emits the Prediction JSON (schema v1); a separate terminal renderer consumes only that JSON (future API serves it as is). From [Fixture source and team lookup](10-fixture-source.md): team resolver + per-source name mapping, Claude fixture fallback, live score/minute input for In-play Predictions.

## Answer

User, 2026-12-09 (grilling, `codebase-design`).

1. **Deep modules:**
   - `find`: `find_match(text, now) -> Match`. Covers football-data.org, resolver + aliases, Claude fallback, live score/minute, refusing finished Matches.
   - `stats`: `team_strengths(match, as_of) -> Strengths`. Covers football-data.co.uk + UEFA loaders, per-source name maps, per-league DC fits, League Strength and caching, all hidden from the caller.
   - `goals`: `price(strengths, nudge, in_play) -> Markets + Projected Goals`. Pure: λ/μ, τ grid, in-play conditioning, three Markets.
   - `team_news`: `team_news(match) -> TeamNews` (dossier + multipliers + warnings). Claude research, Kev and nudge tables stay inside.
   - `second_opinion`: `second_opinion(match) -> SecondOpinion` (ok/skipped + warning).
   - `conclusion`: `conclusion(prediction_doc) -> str`.
   - `prediction`: orchestrator that emits the schema-v1 document.
   - `history`: `save / list / get`.
   - `render`: document → rich.
   - `cli`.
   - Shared infra: `http` (CachedHttp) and `claude` (one Agent SDK runner used by the find fallback, team_news and conclusion).
2. **Schema as code:** pydantic models in one `schema` module. The pipeline builds them, history stores `model_dump_json()`, and render parses back through the same models.
3. **Seams (2 adapters each):** Claude runner (SDK / fake), Kev client (HTTP / fake), HTTP transport (httpx / `MockTransport` + recorded responses), clock (`now` injected). Nothing else gets a Protocol. Sources take CachedHttp, and tests swap the transport.
4. **Deps:** keep httpx, pydantic, pydantic-settings, rich, rapidfuzz, numpy, claude-agent-sdk. Add scipy (DC MLE, L-BFGS-B). Drop typesafe-sdk: Kev's System One endpoint gets one httpx POST. No pandas: stdlib csv + numpy.
5. **v1 carry-over:**
   - Port (copy → edit to the new interface, new tests): CachedHttp + store (cache-only DB under `~/.predict/cache/`), `scoreline_matrix`, resolver (`normalize`, `parse_query`, fuzzy + thresholds), football-data.org + .co.uk clients, Kev level wording + nudge tables + `score_dossier` math, Claude research prompt + parsing.
   - Keep as-is: `scripts/kev-serve.sh`.
   - Rebuild: `aliases.toml`.
   - Drop: ClubElo, Understat, league_xg, FPL, odds_api, backtest, log, ratings, strength, params (→ named constants in their module), and all v1 tests.
6. **Tests:**
   - TDD at module interfaces.
   - `goals` property tests: the grid sums to 1; in-play with 2 goals scored → Over 1.5 = 1.
   - `stats`: recover known α/β from synthetic leagues.
   - Sources tested against recorded real responses.
   - pytest never touches the network; opt-in `pytest -m live` smoke test of one real Prediction.
7. **Sync:** `asyncio.run` only inside the Claude runner. Threading Second Opinion/fits beside Claude is left to the build, and only if a run is too slow.
8. **Config:** pydantic-settings over `~/.predict/.env` (football-data.org token, API-Football key, Claude model, Kev URL, Obscura path). One `build(settings, now)` composition root; tests call module interfaces with fakes.
9. **Warnings vs errors:**
   - Modules return `Warning{source, message}` values, collected into `warnings[]`.
   - Exceptions only for stop conditions: Match not found, ambiguous team under `--json`, unmappable stats-source name, finished Match, Claude fixture fallback failed. `cli` prints one line and saves nothing.
10. **Name tables:** one checked-in `aliases.toml` with `[user]`, `[football_data_couk]` and `[uefa]` sections (`[api_football]` only if fuzzy needs help), all → canonical football-data.org name, read by one `names` helper.
11. **Kev wire contract:** first `team_news` build step: capture one real request/response from `kev-serve.sh` into test assets; the client is tested against it.
12. **Fit cache:** JSON per league (α/β/γ/ρ) + League Strength shifts in `~/.predict/cache/fits/`, keyed by league + latest result date; that as-of date goes in the Prediction `versions`. Lifetimes stay in Cache lifetimes fog.
