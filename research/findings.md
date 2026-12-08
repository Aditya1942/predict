# Understat coverage for the point-in-time feature pipeline

Research ticket, 2026-12-08. Probes in `research/probe_*.py` (throwaway).

## TL;DR

- **One request per league-season** (`getLeagueData/<league>/<season>`) gives everything needed per team per Match
  except shots: xG, xGA, npxG, npxGA, PPDA components, deep / deep_allowed, goals, xpts, `h_a`, date.
- `teams[*].history[*]` joins 1:1 to `dates[*]` on `(team_id, datetime)`. Verified: 0 misses on 10 league-seasons.
- Schema identical (19 keys) in every season 2014..2025 inspected.
- **Live site is down** (2026-12-08): every URL, incl. `robots.txt`, returns HTTP 200 + an HTML "We will come back
  soon" page. Wayback shows the switch around 2026-11-19. Data below comes from (a) our own SQLite HTTP cache
  (`~/.predict/predict.db`, all 5 leagues × 2024, 2025, fetched 2026-10-22) and (b) Wayback snapshots of the
  league pages (older embedded-JSON format, same payload).
- Shots and penalties: not in `history`. Penalties are derivable (xG − npxG); shot counts need match pages
  (~1 request per Match).
- Field Tilt: **not computable** (no pass-by-zone counts). Only proxies.
- Kickoff `datetime`: UTC from 2020/21 on; **inconsistent offsets before that** (see below).
- League games only. No cups or European games.

## Endpoints

| Endpoint | Granularity | Fields of interest | Cost for 2014–2025 × 5 |
|---|---|---|---|
| `GET /getLeagueData/<league>/<season>` + `X-Requested-With: XMLHttpRequest` → `{teams, players, dates}` | per team per Match (`teams`), per Match (`dates`), per player-season (`players`) | everything except shots | 60 requests |
| Legacy `/league/<league>/<season>` HTML (`var teamsData/datesData/playersData = JSON.parse('\x..')`) | same payload | same | used via Wayback only |
| `/match/<id>` HTML (`shotsData`, `rostersData`, `match_info`) | per shot, per player-match, per Match | `h_shot`, `a_shot`, `h_shotOnTarget`, `h_deep`, `h_ppda` (ratio only), shot `situation` incl. `Penalty` | ~21k requests |
| `/team/<team>/<season>` | team-season aggregates (situation, formation, game state…) | not per Match, not point-in-time | skip |

`<league>` ids: `EPL`, `La_liga`, `Bundesliga`, `Serie_A`, `Ligue_1`. `<season>` = start year (2014 = 2014/15).

### `teams[*].history[*]` (real, EPL 2025, Aston Villa id 71)

```json
{
  "h_a": "h",
  "xG": 0.318601, "xGA": 1.40098,
  "npxG": 0.318601, "npxGA": 1.40098, "npxGD": -1.082379,
  "ppda": {"att": 227, "def": 12},
  "ppda_allowed": {"att": 146, "def": 24},
  "deep": 2, "deep_allowed": 6,
  "scored": 0, "missed": 0,
  "xpts": 0.4258, "result": "d",
  "date": "2025-08-16 11:30:00",
  "wins": 0, "draws": 1, "loses": 0, "pts": 1
}
```

Team wrapper: `{"id": "71", "title": "Aston Villa", "history": [...]}`; `teams` is a dict keyed by team id.
Numbers are JSON numbers here (unlike `dates`, where they are strings). History rows are sorted by date and cover
only played Matches.

EPL 2014 (Wayback, 2025-05 snapshot) has the same 19 keys:

```json
{"h_a": "a", "xG": 0.909774, "xGA": 0.423368, "npxG": 0.909774, "npxGA": 0.423368,
 "ppda": {"att": 323, "def": 23}, "ppda_allowed": {"att": 132, "def": 32},
 "deep": 4, "deep_allowed": 3, "scored": 1, "missed": 0, "xpts": 1.8322, "result": "w",
 "date": "2014-08-16 15:00:00", "wins": 1, "draws": 0, "loses": 0, "pts": 3, "npxGD": 0.486406}
```

Field semantics:
- `ppda.att` = passes the **opponent** made in its own defensive ~60%; `ppda.def` = this team's defensive actions
  there. PPDA = att/def (lower = more pressing). `ppda_allowed` is the mirror (opponent pressing this team).
  Verified: `ppda.att == opponent.ppda_allowed.att` and `ppda.def == opponent.ppda_allowed.def` on all 6,872 cached
  rows. Sum att and def separately over a window, then divide; do not average per-match ratios.
- `deep` = completed passes within ~20 yards of the opponent goal, crosses excluded.
  `deep == opponent.deep_allowed` always.
- `npxG == opponent.npxGA` always.

### `dates[*]` (what the current client reads)

```json
{"id": "28778", "isResult": true,
 "h": {"id": "87", "title": "Liverpool", "short_title": "LIV"},
 "a": {"id": "73", "title": "Bournemouth", "short_title": "BOU"},
 "goals": {"h": "4", "a": "2"}, "xG": {"h": "2.33007", "a": "1.57303"},
 "datetime": "2025-08-15 19:00:00",
 "forecast": {"w": "0.5498", "d": "0.2276", "l": "0.2226"}}
```

`dates` holds the whole fixture list; unplayed Matches have `isResult: false`, null goals and xG, and no `forecast`.
`id` is the Understat match id (for `/match/<id>`).

### Match page `match_info` (Wayback, La Liga 2024, Villarreal 4–3 Celta)

```json
{"id": "27002", "fid": "1821453", "h": "154", "a": "152", "date": "2024-08-26 19:30:00",
 "league_id": "4", "season": "2024", "h_goals": "4", "a_goals": "3",
 "team_h": "Villarreal", "team_a": "Celta Vigo", "h_xg": "4.3817", "a_xg": "3.79183",
 "h_w": "0.5121", "h_d": "0.1988", "h_l": "0.2891", "league": "La liga",
 "h_shot": "24", "a_shot": "20", "h_shotOnTarget": "9", "a_shotOnTarget": "9",
 "h_deep": "7", "a_deep": "10", "a_ppda": "20.1667", "h_ppda": "17.4211"}
```

`shotsData` row keys: `id, minute, result, X, Y, xG, player, h_a, player_id, situation, season, shotType, match_id,
h_team, a_team, h_goals, a_goals, date, player_assisted, lastAction`.
`situation` ∈ `OpenPlay, FromCorner, SetPiece, DirectFreekick, Penalty`.

## Joining `history` to `dates`

Key: `(team_id, history.date) == (dates.h.id | dates.a.id, dates.datetime)`; `h_a` gives the side.
On 10 cached league-seasons: 0 misses, 0 xG/xGA mismatches, 0 goal mismatches, 0 `h_a` mismatches,
`sum(len(history)) == 2 × played`. Team ids are stable across seasons (e.g. Aston Villa = 71 in 2014 and 2025).

## Season availability (2014..2025 × 5)

| League | Verified | Source | Notes |
|---|---|---|---|
| EPL | 2014–2025 all 12 | Wayback + cache | 380/380 each |
| La_liga | 2014–2025 all 12 | Wayback + cache | 380/380 |
| Bundesliga | 2014–2025 all 12 | Wayback + cache | 306/306 |
| Serie_A | 2015–2025 (11) | Wayback + cache | 2014: no Wayback snapshot; **unverified** |
| Ligue_1 | 2017–2025 (9) | Wayback + cache | 2014–2016: no Wayback snapshot; **unverified** |

The unverified seasons are almost certainly present (Understat's season selector starts at 2014 for every league),
but must be checked once the site is back. Schema: 19 history keys and one key set in every season inspected.

Anomalies:
- **Ligue_1 2019/20 abandoned (COVID)**: 279 of 380 played; the other 101 stay in `dates` with `isResult: false`
  forever. Filter on `isResult`, never on date.
- **Placeholder Match**: Bundesliga 2024, Holstein Kiel 2–2 Bochum, 2025-02-09 (id 27930). xG is set to the goals
  (`2`, `2`), forecast is `0/1/0`, and PPDA att/def and deep are all `0`. The current client would read xG = 2.0
  as real. Detect with `ppda.att == 0 and ppda.def == 0` (or `deep + deep_allowed == 0`) and treat xG/PPDA/deep
  as missing for that Match. It was the only such row in the 2024 and 2025 caches. The Wayback seasons showed
  none with `ppda.att == 0`, but a few Wayback snapshots were mid-season (EPL/La_liga/Bundesliga 2025,
  Serie_A 2022, Ligue_1 2019 and 2024).
- Ligue 1 has 380 games/season up to 2022/23 and 306 from 2023/24 (18 teams).
- ppda.def == 0 only occurs on the placeholder row (no division by zero otherwise in the cache).

## Penalties and shots

- Not in `history`. **Penalties** are derivable: `xG − npxG` is a whole number of penalty shots × a constant
  penalty xG, which differs by league-season (seen: 0.7433, 0.7578, 0.7601, 0.7612, 0.7613). So
  `pens = round((xG − npxG) / 0.76)`. This counts penalties taken (scored or missed).
- **Shots / shots on target**: only on match pages (`match_info.h_shot`, or count `shotsData`).
  ~1 request per Match ≈ 21k for the full backfill. Not worth it for v1; npxG already carries the shot signal.

## Kickoff `datetime`

From 2020/21 on, `datetime` is UTC (checked: EPL 2025 Liverpool–Bournemouth 20:00 BST → `19:00`;
La Liga 2024 Villarreal–Celta 21:30 CEST → `19:30`; Bundesliga 2020 Bayern–Schalke 20:30 CEST → `18:30`).

Before that, the offset varies by season. EPL openers:

| Season | Real kickoff | Understat | Offset vs UTC |
|---|---|---|---|
| 2014 | Man Utd–Swansea 12:45 BST | 12:45 | +1 (UK local) |
| 2015 | Man Utd–Spurs 12:45 BST | 15:45 | +4 |
| 2016 | Hull–Leicester 12:30 BST | 15:30 | +4 |
| 2017 | Arsenal–Leicester 19:45 BST | 19:45 | +1 |
| 2018 | Man Utd–Leicester 20:00 BST | 22:00 | +3 |
| 2019 | Liverpool–Norwich 20:00 BST | 20:00 | +1 |
| 2020+ | | | 0 (UTC) |

Bundesliga 2015 opener (Bayern–HSV 20:30 CEST) is shown as `22:30` (+4); Bundesliga 2014 opener (20:30 CEST) as
`19:30` (+1). The real kickoffs are from memory; the inconsistency is clear even if one row is off. The existing
client tags every `datetime` as UTC, which is wrong before 2020/21.

Impact: rest days are in whole days, so a +3/+4 h shift only matters when a late kickoff moves past midnight
(e.g. 21:00 UTC +4 h → next day). For as-of ordering against odds or line-ups, it can matter more.
Fix: take kickoff dates from football-data.co.uk (already a source in this repo; it has Date for all seasons and
Time from 2019/20), or treat Understat kickoffs before 2020 as date-only.

## League-only coverage (rest days)

Confirmed. Understat covers 6 domestic leagues only (the 5 above + RFPL). `history` has exactly 38 rows per team
(34 for 18-team leagues), one per league Match, with no cup or European games. Rest days computed from Understat
alone miss midweek UCL/UEL/UECL/domestic-cup fixtures, which matter most for exactly the teams where fatigue
matters. A complete rest-day feature needs another fixtures source (e.g. football-data.org team matches with
all competitions, which the repo already calls; its free tier limits history). Otherwise label the feature
"days since last league Match".

## Field Tilt

Field Tilt = a team's share of passes in the attacking third. Understat exposes no pass counts by zone, so
**it cannot be computed**. Inputs available:

- `deep / (deep + deep_allowed)`: share of completed passes near the opponent box. Cached 2024+2025 data:
  mean 6.4 deep per team per Match, so ~13 combined per Match, which is very noisy per Match. Per-match
  correlation with npxG share = **0.585** (n = 7,006), so it carries some signal that xG does not.
- `ppda.att` / `ppda_allowed.att` count passes in the **defensive** 60%, not the attacking third, so they cannot
  be used to compute territory either.

Recommendation: **use the proxy, but name it for what it is** (`deep_share`), not "Field Tilt", and only as a
rolling sum (`Σdeep / Σ(deep + deep_allowed)` over the last N Matches). It costs nothing (same payload), is
point-in-time safe, and is only moderately correlated with npxG share. Drop the "Field Tilt" name, and only add
real Field Tilt if a source with zone-tagged passes is added later.

## Rate limits and politeness

- No published API, rate limits, or ToS terms for these endpoints. `robots.txt` is unreachable right now (it
  returns the maintenance page). The site used to embed this JSON in the HTML; the XHR endpoint appeared around
  Dec 2025, so it is undocumented and may move again.
- The full backfill is only 60 `getLeagueData` requests. Use `min_interval` ≈ 2–3 s (`CachedHttp` already
  supports it), and cache completed seasons **permanently**; only the current season needs a TTL.
- Maintenance mode returns **HTTP 200 with HTML**. `CachedHttp.get_json` already rejects non-JSON without caching
  it, so this surfaces as a `SourceError`, which is correct.
- Fallback while the site is down: Wayback has end-of-season snapshots of `/league/<league>/<season>` for most
  league-seasons (gaps listed above), parseable with the same JSON.

## Does the existing client cover it?

No. `src/predict/sources/understat.py` reads only `dates` (goals and xG, with team names). Changes needed:

1. Parse `teams[*].history[*]` and join it to `dates` on `(team_id, datetime)` to get per-team npxG, npxGA,
   PPDA att/def (both directions), deep/deep_allowed, xpts, and the Understat match id and team ids.
2. Flag placeholder Matches (`ppda.att == ppda.def == 0`) and treat xG/PPDA/deep as missing for them.
3. Fix kickoff timezones: don't treat pre-2020/21 `datetime` as UTC (or take kickoffs from football-data.co.uk).
4. Caching: TTL is 6 h for every season. Completed seasons should be cached forever; add `min_interval`.
5. Keep the `isResult` filter (handles Ligue 1 2019/20).
6. Derive penalties from `xG − npxG` if needed; skip match pages (shots) for v1.
7. Optional: fall back to Wayback league pages while Understat is in maintenance.
