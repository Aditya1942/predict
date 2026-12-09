# API-Football predictions and fixtures

Type: research
Status: resolved
Blocked by:

## Question

What does API-Football v3 give us for a Second Opinion and possibly as the fixture source? Cover: `GET /predictions` response fields (percent home/draw/away, under_over, goals, advice, comparison), how they map to Match Result / Total Goals 1.5 / 2.5, coverage of top-5 leagues + Champions League for the 2026/27 season, free-tier limits (requests/day, seasons allowed), auth header, how to find a fixture id from two team names + date, and whether `/fixtures` (+ `/injuries`, `/fixtures/lineups`) could replace football-data.org and feed Team News. Source: https://www.api-football.com/documentation-v3

## Answer

Full notes: `docs/research/api-football.md` on branch `research/api-football` (pushed, never merged).

- Match Result: `/predictions?fixture=` → `predictions.percent` home/draw/away as strings ("45%"), likely multiples of 5. Usable Second Opinion.
- Total Goals 1.5/2.5: **no probability**. `under_over` is a single pick string (`-1.5`…`+4.5`, sometimes null; one guide shows "Over 2.5" format, parse both). Show direction only when it names or implies our Line (`-1.5` ⇒ Under 2.5).
- Access: `https://v3.football.api-sports.io/`, header `x-apisports-key`. Free = 100 req/day, 10/min; Pro $16/mo = 7,500/day.
- **Free plan blocks `season=` outside 2022–2024.** Only `/fixtures?date=` (no league/season) works, for today ±1 day; `next`/`last`/`ids` blocked. ⇒ on free, the Second Opinion is only reachable within ~1 day of kickoff.
- Fixture id: `/teams?search=` once per team (ids stable, cacheable) + `/fixtures?date=` and match both ids ≈ 2 calls/Match.
- League ids: PL 39, Ligue 1 61, UCL 2 (spec); La Liga 140, Bundesliga 78, Serie A 135 (community). 2026/27 = `season=2026`.
- Replace football-data.org / feed Team News: not on free. On Pro: fixtures 15 s fresh, `/injuries?fixture=` (Missing/Questionable + reason, 4 h), lineups 20–40 min pre-kickoff.
- Unconfirmed: live docs 403 (Wayback used); whether free `/predictions` works for 2026/27 fixtures (conflicting reports) — check first with a key.
