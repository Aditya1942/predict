# Live Team News source: research

Question: which site can `predict` read pre-match Team News (injuries, suspensions, lineups, form) from
programmatically, for the Premier League, La Liga, Bundesliga, Serie A, Ligue 1 and Champions League?

Researched 2026-12-08/09. "Probed" means one or two plain unauthenticated GETs from this machine on
2026-12-08 (no cookies, no signing, no challenge solving).

## Answer

- **Primary: API-Football (api-sports.io).** It is the only option that is both machine-readable for all
  six competitions and *permitted*: a keyed commercial API. `/injuries?fixture=` gives who misses the match
  with `type` ("Missing Fixture" / "Questionable") and `reason` ("Knee Injury", "Suspended", ...);
  `/fixtures/lineups` gives the confirmed XI once team sheets are out. Free tier: 100 requests/day, which
  covers personal use (about 3 calls per Prediction). **Unconfirmed:** whether the free plan serves the
  current season (see Open questions); if not, the cheapest paid plan is needed.
- **Fallback: ESPN hidden API for confirmed lineups (all six comps) + FPL `bootstrap-static` for Premier
  League injuries.** Both respond to plain GETs today with no key. ESPN has no soccer injury data; FPL covers
  only the Premier League but its injury text and expected-return dates are excellent. Both are against
  their owners' terms for automated access, so treat them as best-effort.
- **FotMob: best data, do not automate.** Its match pages carry, pre-match, each side's unavailable players
  (injury / suspension, expected return) and last starting XI, and the HTML is fetchable without the signed
  header. But FotMob's ToS forbid automated retrieval, its `/api/data/*` endpoints have required a signed
  `x-mas` header since 2026-12-02 (signing it = evading a protection), and FotMob sent a takedown request to
  `soccerdata` in January 2026, which then removed its FotMob scraper. Link to the FotMob match page in the
  output instead.
- **SofaScore: not viable.** Every probed URL, even `robots.txt`, returned 403; libraries now need a real
  browser to pass a challenge.
- **Official league sites:** only the Premier League (via FPL) has usable structured data. No public
  structured injury feed was found for the other four leagues or UEFA.

## Comparison

| Source | Injuries (reason / return) | Suspensions | Lineups | Form | Access today | Rate limits | ToS for personal scripts | Python libs |
|---|---|---|---|---|---|---|---|---|
| API-Football | Yes: `type` + `reason`; no return date on `/injuries` | Yes (in `/injuries`) | Confirmed only (no predicted) | Via `/predictions`, `/teams/statistics` | Keyed; stable, versioned | 100/day free | Allowed (paid/keyed API) | none needed; thin `httpx` client |
| FotMob | Yes: `type`, `expectedReturn` text, numeric `injuryId` (no reason text) | Yes (`type: "suspension"`) | Last XI pre-match, confirmed when out | Yes (`teamForm`) | HTML OK; JSON API 401 without `x-mas` | None published | Forbidden | `soccerdata` dropped it; `mobfot` stale (2024) |
| SofaScore | Yes (per community docs) | Yes | Confirmed + some predicted | Yes | 403 / browser challenge | n/a | Not retrieved | `soccerdata`, `ScraperFC` (browser-based workarounds) |
| ESPN | No (empty for soccer) | No | Confirmed only | Yes (`lastFiveGames`) | Plain GET OK | Undocumented | Forbidden | `soccerdata` ESPN reader |
| FPL (PL only) | Yes: news text + expected back + `chance_of_playing_next_round` | Yes (`status: "s"`) | No | Partly (`form`) | Plain GET OK | Undocumented | Not confirmed | `fpl` libs; plain JSON is easier |

## FotMob

**Endpoints (probed).** The old paths `/api/matchDetails`, `/api/leagues`, `/api/teams` return **404**. The
current paths `/api/data/matchDetails`, `/api/data/leagues`, `/api/data/teams` return **401** with no body.
The site's `robots.txt` has `User-agent: * Disallow: /api/*` and allows `/api/*` only to named search bots
([robots.txt](https://www.fotmob.com/robots.txt)).

**Signed header history.**
- Oct-Nov 2024: FotMob started checking an `x-fm-req` header on `/api/leagues`; `soccerdata` patched it as
  "patch for new anti-scraping header" ([soccerdata #742](https://github.com/probberechts/soccerdata/issues/742)).
- Jan 2026: `soccerdata` was fetching an `x-mas` token from a third-party token server; when it went down,
  the scraper broke ([soccerdata #917](https://github.com/probberechts/soccerdata/issues/917)).
- 2026-01-22: FotMob opened [soccerdata #918](https://github.com/probberechts/soccerdata/issues/918), "Scraping
  of FotMob is against the ToS": "scraping or programmatically accessing FotMob data without prior approval
  is not permitted ... This includes automated scraping of web pages or API endpoints." The maintainer
  removed FotMob support (comment on #917); the current `soccerdata` README no longer lists FotMob
  ([repo](https://github.com/probberechts/soccerdata)).
- 2026-12-02 00:00 UTC: `/api/data/*` switched to mandatory `x-mas` checking; responses are `401` with
  `x-mas-rejected: missing`. The header is `base64(JSON{body, signature})`, `body = {url, code, foo,
  buildTime}`, `signature = MD5(JSON(body) + SECRET)`, with constants read from the site's `_app` JS chunk
  ([data-platform-football #2514](https://github.com/sergeykuznetsov1995/data-platform-football/issues/2514)).
  Reproducing this is evading an access control; out of scope for this project.

**What the HTML carries (probed).** A match page (`/matches/{slug}/{code}`) embeds the full page state in
`<script id="__NEXT_DATA__">`, under `props.pageProps.content`:
- `lineup.lineupType`: `"lastStarting11"` (source `lastStartingLineups`) before team sheets;
  `"standard"` once confirmed (seen on a Champions League match after kickoff). No predicted XI seen.
- `lineup.{homeTeam,awayTeam}.unavailable[]`: per player `unavailability = {type: "injury" | "suspension",
  injuryId, expectedReturn: "Doubtful" | "Mid December 2026" | ..., expectedReturnDate?}`. Seen on PL
  (Man City v Chelsea, 2026-12-12) and UCL pages. Injury reason is a numeric `injuryId` only; no text map was
  found in the page.
- `matchFacts.teamForm` (last 5 results), `matchFacts.insights`, `matchFacts.infoBox` (referee, venue).
- League pages (`/leagues/{id}/overview/{slug}`, PL=47, UCL=42) carry `fixtures.allMatches` with match ids
  and page URLs.

**ToS** ([tos.txt](https://www.fotmob.com/tos.txt), dated 2026-10-22): "Use of the data ... for any purpose,
including but not limited to scraping ... without the express written consent of FotMob is strictly
prohibited" and "The use of automatic services (robots, spiders, etc.), as well as other methods for
systematic, regular, or bulk retrieval of data, is forbidden." The licence covers the software "for your own
personal, non-commercial use", not data extraction. [llms.txt](https://www.fotmob.com/llms.txt) asks agents
to avoid `/api/*` and refresh bulk data at most once per 24h. Personal, low-volume use is still not
carved out, and FotMob enforces (see #918).

**Libraries.** `mobfot` last release 1.4.0, 2024-05-25 (PyPI); predates both header changes.
`soccerdata` removed FotMob. Third-party "bridges" drive headless Chromium to get around `x-mas`.

## SofaScore

- **Probed:** `api.sofascore.com/api/v1/...`, `www.sofascore.com/api/v1/...` and even
  `www.sofascore.com/robots.txt` all returned `403 {"error":{"code":403,"reason":"Forbidden"}}`
  (server: Varnish), with a browser User-Agent.
- Library maintainers report `{'error': {'code': 403, 'reason': 'challenge'}}` since mid-2026; the proposed
  fix loads the site in a real browser to obtain session cookies, then calls the API via in-page XHR
  ([ScraperFC #93](https://github.com/oseymour/ScraperFC/issues/93),
  [ScraperFC #94](https://github.com/oseymour/ScraperFC/pull/94)). That is challenge evasion.
- ToS: the Terms page did not render to our fetcher; not confirmed.
- Libs: `soccerdata` (has a Sofascore reader, active 2026), `ScraperFC` 4.5.0 (2026-04-08).
- Verdict: no stable unauthenticated access; skip.

## ESPN hidden API

- **Probed, works with a plain GET, no key:** `site.api.espn.com/apis/site/v2/sports/soccer/{league}/scoreboard`
  for `eng.1`, `esp.1`, `ger.1`, `ita.1`, `fra.1`, `uefa.champions` (all 200), and
  `.../summary?event={id}`.
- Pre-match `summary` (Man City v Chelsea, 2026-12-12): `rosters` holds only team info (no players);
  `lastFiveGames` (form), `odds`, `standings`, `news` present; no `injuries` key.
- Injuries: `sports.core.api.espn.com/v2/sports/soccer/leagues/eng.1/teams/382/injuries` returns
  `count: 0`; the team `roster` endpoint's per-player `injuries` arrays were all empty. ESPN's injury articles
  are Rotowire-sourced editorial pages, not API data.
- Lineups: filled in `rosters` once announced (community knowledge; not re-probed this time).
- Rate limits: undocumented. `site.api.espn.com/robots.txt` returned Akamai "Access Denied".
- ToS ([Disney Terms of Use](https://disneytermsofuse.com/english/), updated 2024-05-24) forbid accessing
  "the Disney Products using a robot, spider, script, or other automated means", except public search engines.
- Libs: `soccerdata` ESPN reader (active, 2026.43.0, 2026-10-19).

## API-Football (api-sports.io)

- **Probed:** `v3.football.api-sports.io/status` without a key returns 403 "Missing application key"; the
  API is up. `api-football.com` docs and pricing pages sit behind a Cloudflare JS challenge for non-browser
  fetches, so the details below come from search excerpts of the official docs and a third-party guide.
- `/injuries`: filter by `fixture`, `league`+`season`, `team`, `player`, `date`. Each record: player, team,
  fixture, `type` ("Missing Fixture" or "Questionable"), `reason` (e.g. "Knee Injury", "Illness")
  ([API-Football docs](https://www.api-football.com/documentation-v3), via search excerpts;
  [third-party endpoint guide](https://github.com/marc4data/world-cup-2026/blob/main/docs/API_Football_Endpoint_Guide.md)).
  Covers suspensions as well as injuries. No expected-return date in this endpoint.
- `/sidelined?player=`: a player's injury/suspension history with start and end dates (from memory of the
  docs; not re-confirmed).
- `/fixtures/lineups?fixture=`: formation, XI, subs, coach, grid. Confirmed lineups only; typically
  20-40 min before kickoff (third-party claim, not confirmed). No predicted lineups.
- `/predictions?fixture=` includes recent form and H2H.
- Free plan: 100 requests/day, reset 00:00 UTC ([api-sports.io](https://api-sports.io/sports/football),
  via search excerpt). Per-minute cap and season access on the free plan not confirmed.
- ToS: commercial keyed API; personal use under your own key is the intended use.
- Libs: no well-maintained official Python SDK; a thin `httpx` client is simpler (the repo already has
  `predict/http.py`).

## Official league sites

- **Premier League via FPL, probed:** `fantasy.premierleague.com/api/bootstrap-static/` returned 200,
  1.8 MB JSON, 679 players. Per player: `status` (`a` available, `d` doubtful, `i` injured, `s` suspended,
  `u` unavailable), `news` ("Thigh injury - Expected back 20 Dec"), `news_added`,
  `chance_of_playing_next_round` (0/25/50/75/100). Updated by the FPL team; strong for PL injuries and
  suspensions, no lineups. ToS on automated access not found
  ([FPL terms](https://fantasy.premierleague.com/help/terms) not quoted).
- **UEFA Champions League:** the UCL Fantasy feed host (`gaming.uefa.com`) did not connect from here;
  not confirmed.
- **La Liga, Bundesliga, Serie A, Ligue 1:** no public structured injury feed found. Their sites publish
  injuries as editorial articles only.

## Recommendation for `predict`

1. `TeamNewsSource` backed by **API-Football**: for a fixture, `GET /fixtures?...` (map to its fixture id),
   `GET /injuries?fixture=`, and within about 1 h of kickoff `GET /fixtures/lineups?fixture=`. Cache per
   fixture; stays far under 100/day.
2. **Fallback** when no key or over quota: FPL `bootstrap-static` for PL injuries/suspensions (one cached
   call per day); ESPN `summary` for confirmed XIs in all six comps. Label the output best-effort.
3. Keep the existing Claude web research as the narrative layer (it reads articles; it does not need a feed).
4. Show a FotMob match link for the human to check; do not fetch FotMob programmatically.

## Open questions

- API-Football free plan: does it serve the **current** season (2026) for these six comps, and what is
  the per-minute cap? Check with a free key: `GET /injuries?league=39&season=2026`. If blocked, price the
  cheapest paid plan.
- API-Football `/sidelined` fields and lineup lead time were not confirmed against primary docs
  (Cloudflare challenge blocked our fetcher).
- SofaScore and FPL terms text not retrieved.
- FotMob: whether it ever shows a predicted XI (`lineupType` other than `lastStarting11` / `standard`), and
  how `injuryId` maps to a reason string.
- UCL Fantasy feed availability.
