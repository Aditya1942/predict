# Free match-history sources for the parametric goals model

Research ticket, 2026-12-09. Live probes made 2026-12-08 ~18:45–19:30 UTC with plain unauthenticated `curl` GETs.
The model is a time-decayed Dixon-Coles fit (maybe π-ratings too) on goals and/or xG for PL, La Liga, Bundesliga,
Serie A, Ligue 1 and the Champions League. It needs point-in-time match history.

## Answer

| Need | Recommended source | Fallback | Status 2026-12-08 |
|---|---|---|---|
| Top-5 per-match xG / npxG | **Understat** `getLeagueData` (xG + npxG, 2014/15 on) once it's back. Archive every season locally, permanently. | **football-data.co.uk** `HxG`/`AxG` (xG only, **2026/27 only**) | Understat **down** (maintenance page). couk up, xG on 100% of played 2026/27 matches |
| Champions League results | **UEFA match API** `match.uefa.com/v5/matches` (unauthenticated JSON, back to 2004/05, includes qualifiers, EL and UECL) | football-data.org v4 (token, free tier includes CL) | Both up |
| Champions League xG | **None free and reliable.** Fit UCL on goals, or carry each team's domestic xG ratings into UCL through a league-strength offset. | UEFA per-match stats (shots, shots on target, `big_chance`; no xG) as a shot-based proxy | — |
| Results depth for decay / π-ratings | **football-data.co.uk CSVs**: all 5 top flights + second tiers from 1993/94 | Understat (2014/15 on, top flights only) | Up |
| Cross-league strength | **Fit it ourselves**: league offsets from UEFA club-competition results (UEFA match API) fitted jointly with domestic results | ClubElo **HTML** date pages (`clubelo.com/YYYY-MM-DD`). UEFA coefficients API as a coarse prior | `api.clubelo.com` **down** (connection timeout). clubelo.com HTML up |

Key changes since v1:

- Understat is down.
- `api.clubelo.com` is unreachable, though the ClubElo website works.
- FBref lost all Opta xG in Jan 2026 and now sits behind a Cloudflare challenge.
- football-data.co.uk added xG this season (verified).

## 1. Per-match xG for the top 5 leagues

### Understat

- **Status: down.** On 2026-12-08, `GET https://understat.com/getLeagueData/EPL/2026` (with `X-Requested-With`)
  and `/league/EPL/2026` both return `200 text/html` (26,719 B), a page titled "Understat.com" with the text
  "We will come back soon". `robots.txt` also returns 200 from nginx. The previous ticket dated the switch to about
  2026-11-19 from Wayback ([02-understat-coverage findings][us-findings]). I found no public announcement or ETA.
- **Coverage when up:** top-5 leagues only, league matches only (no UCL or cups). xG, npxG, PPDA and deep per
  team-match from `teams[*].history`. 2014/15–2025/26 verified except Serie A 2014 and Ligue 1 2014–16, which are
  probably present but unconfirmed. Ligue 1 2019/20 stops at 279/380 matches (`isResult` false for the rest).
  One placeholder match: Kiel–Bochum, 2025-02-09. Kickoff times are UTC only from 2020/21. Source:
  [`.scratch/kev-finetune/issues/02-understat-coverage.md`][us-ticket] and its findings.
- **Access:** one JSON GET per league-season, and the `X-Requested-With: XMLHttpRequest` header is required
  (`src/predict/sources/understat.py`). Unofficial and undocumented, with no stated rate limit.
- **What we hold locally:** `~/.predict/predict.db` `http_cache` has all 5 leagues × 2024 and 2025 (fetched
  2026-10-22). It has no 2026 rows. Wayback (`web.archive.org`) has older league pages with embedded JSON, but it
  was itself "Temporarily Offline" for CDX queries during this probe.
- **Reliability:** single-maintainer hobby site and now in an open-ended outage. Treat it as a source to backfill
  from whenever it is up, not as a live dependency.

### football-data.co.uk

- **Verified: xG is in the 2026/27 files and missing from earlier ones.** The `mmz4281/2627/{E0,SP1,D1,I1,F1}.csv`
  headers include `HxG,AxG` between `Referee` and `HS`. Every played match has both values: E0 140/140,
  SP1 151/151, D1 108/108, I1 140/140, F1 117/117, up to 6–7 Dec 2026. `mmz4281/2526/E0.csv` has no xG column.
  `notes.txt` defines "HxG = Home Team expected goals, AxG = Away Team expected goals" but **does not name the xG
  provider**. Its acknowledgements list only XScores (results), "BBC, Flashscore, ESPN Soccer, Bundesliga.de,
  Gazzetta.it and Football.fr" (stats), and odds sites ([notes.txt][couk-notes]).
- **No npxG and no penalty count**, so penalty xG can't be stripped out.
- **Access:** static CSV. `www.football-data.co.uk` now 302-redirects to the apex `football-data.co.uk`, so clients
  must follow redirects. Responses carry `X-WS-RateLimit-Limit: 1000` (window unstated), and WebFetch got a 429
  from `www.` once. v1 uses a 7-day TTL for odds and 6 h for results (`football_data_couk.py`). Kickoff `Time` is
  UK local time. The site home page says "Updated: 08/12/26", so files update within a day or two of matches.
- **Reliability:** long-running (files since 1993/94). The backtest doc records a timeout on 22 Oct 2026
  ([backtest-2025.md](../backtest-2025.md)).

### FBref

- **Opta advanced data, including xG, was removed in January 2026, not 2025.** Sports Reference said its provider
  terminated the feed and required immediate deletion. Basic results, tables and scoring remain
  ([Awful Announcing, 2026-01-23][aa]). The primary Sports Reference blog post returned 403 to our fetcher.
- **Access now:** `fbref.com/en/comps/9/schedule/...` and `/comps/8/...` both return 403 "Just a moment..."
  (Cloudflare challenge) to curl. Not scrapable without a browser. **Drop it.**

### Others checked (not usable)

- **FotMob** (`/api/data/leagues?id=42`): 401. It needs a signed request header, so it is unofficial and fragile.
- **Sofascore** (`api.sofascore.com/api/v1/...`): 403.
- **Opta Analyst** (theanalyst.com): Cloudflare 403.
- **Paid xG APIs** (e.g. Sportmonks): out of scope.

## 2. Champions League results and xG

- **UEFA match API (recommended for results).** `GET https://match.uefa.com/v5/matches?competitionId=1&seasonYear=2027&status=FINISHED&limit=…&offset=…&order=ASC`
  returns 200 JSON with no auth.
  - **Fields:** `id`, `kickOffTime.dateTime` (UTC), `homeTeam`/`awayTeam` (with `id`, `internationalName`,
    `countryCode`), `score.regular` / `score.total` / `score.aggregate`, `round.phase`, `status`.
  - **Season key:** `seasonYear` is the **end** year, so 2027 = 2026/27. `seasonYear=2015` starts with qualifiers
    on 2014-07-01, and `seasonYear=2005` returns data.
  - **Other competitions:** `competitionId=14` (Europa League) works. UECL probably works too but is untested.
  - **Paging:** one `limit=500` call returned 281 matches (≈10 MB) for 2025/26, so page with a smaller `limit`.
  - **Reliability:** undocumented internal API with no stated rate limit.
  - **Model input:** use `score.regular` (90 min plus stoppage) for the goals model, as v1 does with
    football-data.org.
- **UEFA per-match stats:** `GET https://matchstats.uefa.com/v1/team-statistics/{matchId}` returns ~450 stats per
  team: `attempts`, `attempts_on_target`, `big_chance`, `shot_in_penalty_area`, etc. **No xG field.** It could feed
  a shots/big-chances xG proxy. That is untested.
- **football-data.org v4:** the free tier includes the Champions League ("Access to data of these leagues & cups is
  free. Forever.") at 10 calls/min with a token ([coverage][fdo-cov], [pricing][fdo-price], [policies][fdo-pol]).
  Without a token it allows only area and competition lists (100 req/day). Every `/competitions/CL/matches?season=`
  call returned 403 anonymously. **Unconfirmed:** whether the free tier serves past seasons. Pricing lists
  "10 seasons of history" only under a paid ML pack. v1 used it only for current-season fixtures and results.
- **openfootball** (`github.com/openfootball/champions-league`, public domain): has `2025-26/cl.txt` but no 2026-27
  folder (last push 2026-07-02). Too stale for live use. It could serve as an independent check on history.
- **xG for UCL:** none free. Understat has no UCL. FBref xG is gone. FotMob, Sofascore and Opta are blocked. The
  practical route is to rate UCL teams from their domestic xG/goals and adjust with league-strength offsets (§4).

## 3. Results depth for time-decayed Dixon-Coles and π-ratings

- **football-data.co.uk** covers 1993/94 → now for `E0, SP1, D1, I1, F1`. All five `mmz4281/9394/*.csv` return
  200, and `englandm.php` lists seasons 1993/1994 → 2026/2027.
  - **Second tiers:** `E1, SP2, D2, I2, F2` are also published. These give promoted teams a prior, which is a
    Dixon-Coles cold-start problem.
  - **Columns:** `Date, HomeTeam, AwayTeam, FTHG, FTAG` in every season. Older files use `dd/mm/yy` (already
    handled in `football_data_couk._date`).
- **How much is needed:** with a decay of about a 1-year half-life (Dixon & Coles' ξ≈0.0065 per half-week ≈
  ln2/0.0065 ≈ 107 half-weeks), three seasons hold ~87% of the total weight. Five or more seasons are plenty for
  burn-in. Depth is not a constraint. Team-name consistency across seasons is the real work: couk names differ from
  Understat and UEFA, and v1 already keeps a `[source.football_data_couk]` alias table.
- **Understat** offers 2014/15 on, top flights only. Useful when it's back, but couk is deeper and up.

## 4. Cross-league strength for the Champions League

- **ClubElo API: down.** On 2026-12-08, `http(s)://api.clubelo.com/<date>`, `/Fixtures` and `/ManCity` all **time
  out**. DNS: `api.clubelo.com` → `37.128.134.74`, but `clubelo.com` → `flerosport-83869.ondigitalocean.app`
  (moved hosting). The API host looks orphaned. **No announcement found.**
  - **HTML fallback:** `https://clubelo.com/2026-12-08` returns 200 HTML (≈770 KB) with every club's Elo by
    country and level, including the league mean (e.g. "England … Level 1 (20 teams) ⌀1839"). `/ManCity` shows
    Elo 1996. Scraping it is a fallback for v1's `league_elo`. `clubelo.com/API` and `.csv` paths just redirect
    home.
  - **History:** v1's client already saves the last good CSV (`clubelo.py`), which helped when "ClubElo … was
    flaky during the build" ([HOW-TO-RUN.md](../HOW-TO-RUN.md)).
- **UEFA coefficients API:** `GET https://comp.uefa.com/v2/coefficients?coefficientRange=OVERALL&coefficientType=MEN_CLUB&language=EN&page=1&pagesize=…&seasonYear=2027`
  returns 200 JSON, unauthenticated (`lastUpdateDate` 2026-11-26). It holds 5-season club points
  (`overallRanking.totalPoints`), per-season rows and `nationalAssociationPoints`. Points are cumulative and
  results-based, and they move slowly, so they suit a weak prior, not a match-level strength.
- **Opta Power Rankings:** no public API, and theanalyst.com is behind a Cloudflare challenge. The only scraper
  archive (`tonyelhabr/club-rankings`) last updated its release assets on 2026-01-14. **Not usable.**
- **Recommended: fit it in the model.** Pool UCL, UEL and UECL results (UEFA match API, back to 2004/05) with
  domestic results (couk) in one decayed Dixon-Coles or π-ratings fit, with a per-league attack/defence offset.
  This removes the dependence on a third-party rating that has already broken once. Use the ClubElo HTML or UEFA
  coefficients only as a sanity check or prior.

## Unconfirmed

- Who provides couk's `HxG/AxG` and how it compares with Understat's. No overlap was available to compare: there
  is no cached Understat 2026, and Wayback was offline.
- Whether Understat returns, and whether `getLeagueData` keeps its shape. Serie A 2014 and Ligue 1 2014–16 are
  still unverified.
- Whether the football-data.org free tier serves past seasons. This needs one authenticated test.
- Rate limits for UEFA, ClubElo HTML and couk (the `1000` header has no window).
- Whether `api.clubelo.com` is retired or just broken.

[us-ticket]: https://github.com/Aditya1942/predict/tree/research/understat-coverage "local copy: .scratch/kev-finetune/issues/02-understat-coverage.md (untracked)"
[us-findings]: https://github.com/Aditya1942/predict/blob/research/understat-coverage/research/findings.md
[couk-notes]: https://football-data.co.uk/notes.txt
[aa]: https://awfulannouncing.com/soccer/sports-reference-pulls-advanced-data-agreement-violation-dispute.html
[fdo-cov]: https://www.football-data.org/coverage
[fdo-price]: https://www.football-data.org/pricing
[fdo-pol]: https://docs.football-data.org/general/v4/policies.html
