# API-Football v3 as Second Opinion (and Match source?)

Researched 2026-12-09. No API key used; nothing below was called live by us.

## Answer

- **Second Opinion fits only Match Result.** `GET /predictions?fixture={id}` returns `predictions.percent.{home,draw,away}` as strings like `"45%"` [S1]. That is a real H/D/A probability we can show beside ours.
- **There is no O/U 1.5 or O/U 2.5 probability.** `predictions.under_over` is a single string pick from `-1.5/-2.5/-3.5/-4.5/+1.5/+2.5/+3.5/+4.5` (e.g. `"-3.5"` = at most 3 goals), or nothing [S1]. `goals.home` and `goals.away` are the same kind of per-team ceiling (`"-2.5"`). So for Total Goals we can only show a direction ("Under 2.5"), and only when it happens to name our Line. No percentage.
- **The free plan can still serve the Second Opinion for 2026/27.** Free = 100 requests/day, 10/min [S2][S3]. Any `season=` outside 2022–2024 is refused ("Free plans do not have access to this season, try from 2022 to 2024.") [C1]. But `/predictions?fixture=` (it takes no season) was reported to work with a free key for a 2026/27 PL Match (Brentford–Chelsea, 2026-09-18) [C2]. That is 1 call per Match. One other report disagrees [C5]; verify this first.
- **Finding the fixture id on free:** `GET /fixtures?date=YYYY-MM-DD` (no `league`/`season`) works, but only for yesterday, today or tomorrow. Other dates get "Free plans do not have access to this date, try from …" [C2][C3]. Filter the response by `teams.home.id`/`teams.away.id`. On free, `league+season`, `next` and `last` are all blocked [C1][C4].
- **It cannot replace football-data.org on free.** We can't list a season, can't look more than one day ahead, and free `/injuries` is reported to work only in the 2022–2024 window [C2]. On Pro ($16/mo, 7,500/day, 300/min [S2][S3]) it could replace it. Fixtures update every 15 s, injuries every 4 h, lineups 20–40 min before kickoff [S1]. Then it could feed Team News.
- **League ids:** PL 39, Ligue 1 61, UCL 2 (from the official spec examples) [S1]. La Liga 140, Bundesliga 78, Serie A 135 (from community use only; check with `/leagues?id=` once we have a key). 2026/27 = `season=2026` [S4].

## Access

| Item | Value | Source |
|---|---|---|
| Base URL (direct) | `https://v3.football.api-sports.io/` | [S1] |
| Base URL (RapidAPI, separate account+key) | `https://api-football-v1.p.rapidapi.com/v3/` | [S1] |
| Auth header | `x-apisports-key: <key>` (direct); `x-rapidapi-key` + `x-rapidapi-host` (RapidAPI). Only GET; extra headers get rejected | [S1][S4] |
| Quota headers | `x-ratelimit-requests-limit`/`-remaining` (daily), `X-RateLimit-Limit`/`-Remaining` (per minute) | [S1] |
| Free quota check | `GET /status` (doesn't count against the quota) | [S1] |

### Plans (pricing page snapshot 2026-12-07)

| Plan | $/mo | Req/day | Req/min |
|---|---|---|---|
| Free | 0 | 100 | 10 |
| Pro | 16 | 7,500 | 300 |
| Ultra | 26 | 75,000 | 450 |
| Mega | 36 | 150,000 | 900 |

Day caps and prices come from [S2]. Per-minute caps come from [S3]. All plans list every endpoint, Predictions, Injuries, Sidelined and LineUps included. The pricing page says "Free plans are limited in terms of available seasons" [S2]. Hitting the quota returns an error, never a bill [S2].

### Free-plan restrictions (seen in the API's own error messages, not in the docs)

| Request | Free result | Source |
|---|---|---|
| any `season=2025`/`2026` (fixtures, standings, injuries, leagues…) | `errors.plan: "Free plans do not have access to this season, try from 2022 to 2024."` | [C1][C2] (many independent repos, Aug–Nov 2026) |
| `/fixtures?date=` outside today±1 | `"Free plans do not have access to this date, try from <today-1> to <today+1>"` | [C3] |
| `/fixtures?next=` / `last=` / `ids=` | `"Free plans do not have access to the Next/Last/Ids parameter"` | [C4] |
| `/fixtures?date=2026-09-17` (no league/season) | 182 Matches returned | [C2] |
| `/fixtures?league=39&date=…` | needs `season`, so it's blocked for the current season | [C2] |
| `/predictions?fixture=<2026/27 id>` | works | [C2] (one report). One other repo says predictions are "removed from v3", but the error it quotes is for the wrong path `/fixtures/predictions` [C5] |
| `/injuries?team=33&season=2023` | works; current season blocked | [C2] |

The season window moves. Earlier errors said "try from 2021 to 2023" [C1].

## `GET /predictions`

Param: `fixture` (required, only param). Updated hourly; the docs recommend 1 call/day before kickoff. "Made using several algorithms including the poisson distribution, comparison of team statistics, last matches, players etc… Bookmakers odds are not used." [S1]

| Field | Type / example | Use for us |
|---|---|---|
| `predictions.percent.home/draw/away` | `"45%"`,`"45%"`,`"10%"` (strings) | **Match Result Second Opinion.** Parse `int(s.rstrip('%'))`. Coarse: the doc example uses multiples of 5. That rounding comes from the example only; we have no guarantee of it. |
| `predictions.winner` | `{id, name, comment}` e.g. comment `"Win or draw"` | display only |
| `predictions.win_or_draw` | bool | display only |
| `predictions.under_over` | `"-3.5"` string; set: ±1.5/±2.5/±3.5/±4.5; `-x.5` = under, `+x.5` = over. Can be missing/`null` | **Total Goals: direction only**, when the Line is 1.5 or 2.5. No % |
| `predictions.goals.home/away` | `"-2.5"`, `"-1.5"` (max goals per team) | not one of our Markets (Team Goals is a different Market) |
| `predictions.advice` | `"Combo Double chance : Deportivo Santani or draw and -3.5 goals"` | display only |
| `comparison.{form,att,def,poisson_distribution,h2h,goals,total}.{home,away}` | `"%"` share strings, e.g. `poisson_distribution: 75%/25%` | home-vs-away strength split, **not** goal probabilities |
| `teams.{home,away}.last_5.{form,att,def}` + `goals.for/against.{total,average}` | `"60%"`, avg `0.6` | context only |
| `teams.{home,away}.league` | season W/D/L, goals for/against totals+averages, clean_sheet, failed_to_score, biggest | context only |
| `h2h[]` | full fixture objects of past meetings | context only |

`under_over` and `goals` are verbatim from the spec example and its "Available Predictions" list [S1]. A blog guide shows `"Over 2.5"` as the format [S4]. That contradicts the spec, so parse both shapes defensively.

**Mapping to our 3 Markets**

| Our Market | API-Football gives | Second Opinion shown |
|---|---|---|
| Match Result H/D/A % | `percent.home/draw/away` | yes, as % |
| Total Goals O/U 1.5 | `under_over` only if it is `±1.5` | the pick only ("Under"/"Over"), no % |
| Total Goals O/U 2.5 | `under_over` only if it is `±2.5` | the pick only, no % |

One `under_over` value per Match, so at most one of our two Lines gets a pick. A `"-3.5"` doesn't imply anything for 2.5. A `"-1.5"` does imply Under 2.5 too, and a `"+2.5"` implies Over 1.5. We could infer the pick for the other Line in those cases, but only as a pick. Making a % from the `goals` averages would be our own model, not a Second Opinion.

## Coverage, 2026/27

All competitions are in all plans [S2]. Season key = start year, so 2026/27 is `season=2026` [S4]. Before using a competition, check `/leagues` → `seasons[].coverage.{predictions,injuries,fixtures.lineups}`. Flags are false until a season starts, and true means "aims to collect", not 100 % coverage [S4].

| Competition | id | Source |
|---|---|---|
| Premier League | 39 | spec examples [S1], guide [S4] |
| Ligue 1 | 61 | spec examples [S1] |
| UEFA Champions League | 2 | spec `/injuries` example [S1] |
| La Liga | 140 | community clients only (unconfirmed first-party) |
| Bundesliga | 78 | community only (unconfirmed) |
| Serie A | 135 | community only (unconfirmed) |

We couldn't check the 2026/27 `coverage` flags for these leagues: the dashboard ids page needs a login.

## Finding a fixture id from two team names + date

1. Team ids are stable across all competitions and seasons. Resolve each name once and cache it: `GET /teams?search=Arsenal` (min 3 chars; it matches team name or country) [S1][S4]. `GET /teams?name=` also exists [S1]. Our assumption: it is an exact name match.
2. `GET /fixtures?date=YYYY-MM-DD&timezone=Europe/London` [S1]. Then pick the entry where `teams.home.id`/`teams.away.id` match.
   - Pro: add `team=<homeId>&season=2026`, or `league=&season=&date=`, or `team=&next=5`. This narrows the result to 1 Match.
   - Free: only `date=` alone, and only for today±1 [C2][C3]. That returns every Match worldwide in one call. Still 1 request.
3. `GET /predictions?fixture=<id>`.

Free-plan cost per Match: up to 2 `/teams` calls (cached forever), 1 `/fixtures?date` (shared by all Matches that day), 1 `/predictions`. That fits easily in 100/day.

## Could it replace football-data.org and feed Team News?

| Endpoint | Gives | Freshness [S1] | Free plan |
|---|---|---|---|
| `/fixtures` | id, kickoff, venue, referee, status (NS/PST/CANC/TBD…), score; params `id, ids, live, date, league, season, team, last, next, from, to, round, status, venue, timezone` | every 15 s; ids never change; TBD/PST/CANC rechecked daily | today±1 by `date` only [C2][C3] |
| `/injuries` | per player: `type` = `Missing Fixture` (won't play) or `Questionable`, plus `reason` (e.g. "Broken ankle", "Suspended", "Illness"). Filter by `fixture`, `ids` (≤20), `team+season`, `league+season`, `player+season`, `date` | every 4 h; data from Apr 2021 on | reported only 2022–2024 by season [C2]; `?fixture=<current id>` untested |
| `/fixtures/lineups` | formation, coach, Start XI, subs (grid pos) | updated every 15 min; out 20–40 min before kickoff where covered, else after the match | not tested on free |
| `/sidelined` | full injury/suspension history for a player or coach (`type`, `start`, `end`) | several times a week | player id only; no season param |

A blog guide describes the injuries `type` as "Injury or Suspension" [S4]. The spec says `Missing Fixture`/`Questionable` [S1]. Trust the spec, and treat the suspension-vs-injury reason as free text in `reason`.

Verdict:
- **Free:** no. It can't list a season or look ahead more than 1 day, and current-season injuries appear blocked. Keep football-data.org for Matches.
- **Pro ($16/mo):** yes. It could replace football-data.org (more leagues, 300/min). `/injuries?fixture=` gives a pre-match absent/doubtful list, ~4 h stale, which fits Team News. Lineups come too late to help a Prediction made hours before kickoff, but could drive a last-minute refresh.

## Couldn't confirm

- The live docs and pricing pages sit behind a Cloudflare challenge (403). We used Wayback snapshots instead: the spec `openapi.yaml` v3.9.3 from 2025-11-02, and pricing from 2026-12-07.
- The free-plan season/date/parameter rules don't appear in the docs. They come from error strings that many projects quoted from live calls.
- The claim that free `/predictions` works for the current season rests on one report [C2]. [C5] claims otherwise, with weak evidence. **First thing to verify with a real key.**
- Free `/injuries?fixture=<2026 id>` and free `/fixtures/lineups` for 2026 Matches are untested.
- La Liga/Bundesliga/Serie A ids are unconfirmed first-party. The 2026/27 `coverage.predictions`/`coverage.injuries` flags are unknown.
- We don't know how often `under_over` comes back null, or what granularity `percent` really has.

## Sources

- [S1] API-Football v3 OpenAPI spec (backs https://www.api-football.com/documentation-v3), v3.9.3, Wayback snapshot 2025-11-02: https://web.archive.org/web/20251102131202/https://www.api-football.com/public/doc/openapi.yaml. Sections used: Authentication, `/predictions`, `/fixtures`, `/teams`, `/injuries`, `/fixtures/lineups`, `/sidelined`.
- [S2] Pricing page, Wayback 2026-12-07: https://web.archive.org/web/20261207022840/https://www.api-football.com/pricing
- [S3] "How ratelimit works" (api-football.com), Wayback 2026-03-15: https://web.archive.org/web/20260315113030/https://www.api-football.com/news/post/how-ratelimit-works
- [S4] "How to get started with API-Football: the complete beginner's guide" (api-football.com), Wayback 2026-04-10: https://web.archive.org/web/20260410173802/https://www.api-football.com/news/post/how-to-get-started-with-api-football-the-complete-beginners-guide
- [C1] Observed free-plan season error, quoted from live calls in many repos, e.g. https://github.com/EnzoZacharias/wm-tipp-mcp/blob/HEAD/API_CAPABILITIES.md, https://github.com/shanej808/premier-league-analytics/blob/HEAD/DECISIONS.md. Older window: https://github.com/yorobot/sport.db.more/blob/HEAD/api-football/sandbox/quickstart.rb
- [C2] Live free-key probe, 2026-09-17/18: https://github.com/Juarpla/goatlab-scor-win/blob/HEAD/API-RESEARCH.md
- [C3] Free date-window error: https://github.com/Juaniimedina7/betia/blob/HEAD/CLAUDE.md, https://github.com/Gwiazdka09/Footstats/blob/HEAD/CHANGELOG.md
- [C5] Conflicting claim ("endpoint removed", 2026-10-20; quoted error is for `/fixtures/predictions`): https://github.com/na4oman/bssb/blob/HEAD/PLAN.md
- [C4] Next/Last/Ids blocked on free: https://github.com/na4oman/bssb/blob/HEAD/PLAN.md, https://github.com/T-Bone47/Football_OS/blob/HEAD/docs/DEVELOPMENT_STATUS.md
