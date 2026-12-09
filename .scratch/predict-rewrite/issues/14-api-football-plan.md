# API-Football plan: Free or Pro

Type: grilling
Status: resolved
Assignee: Aditya Parmar
Blocked by:

## Question

Free plan (verified in [Get an API-Football key](04-api-football-key.md)) only reaches fixtures from today −2 to today, and blocks `season=2026` queries; by-fixture-id calls (predictions, injuries, lineups) work. So on Free a Prediction can only be made on matchday, and fixture lookup must come from another source ahead of time. Pay Pro ($16/mo, 7,500/day, all seasons/dates) or design around Free (matchday-only, or another fixture source mapped to API-Football ids on the day)? Decides whether API-Football can be the fixture source and the Team News primary.

## Answer

User, 2026-12-09: **stay on Free; API-Football is optional.** If the daily credits are used up (or the call fails), skip it and go on: no Second Opinion / no API-Football Team News for that Prediction, with a warning. Never pay for Pro.

Consequences:
- API-Football can't be the fixture source (no future dates on Free) → [Fixture source and team lookup](10-fixture-source.md) picks another source; API-Football fixture id is matched on the day only, when it is reachable.
- User, follow-up: **API-Football used for `/predictions` only** (the Second Opinion). Injuries, lineups and other Team News come live from the web via Claude (Agent SDK web research), not `/injuries` or `/fixtures/lineups`. Supersedes the API-Football-primary pick in [Live team news source](02-live-team-news-source.md). → [Team News pipeline](07-team-news-pipeline.md).
- Calls per Prediction ≈ fixture id lookup on the day + 1 `/predictions`.
