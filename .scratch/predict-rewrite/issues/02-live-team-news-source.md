# Live team news source: FotMob or similar

Type: research
Status: resolved
Blocked by:

## Question

Which site can we read pre-match Team News from, programmatically, for top-5 leagues + Champions League: FotMob (unofficial JSON endpoints like matchDetails, header/token requirements, anti-bot, ToS) vs alternatives (SofaScore, ESPN, API-Football /injuries + /lineups, Premier League/league sites)? For each: what pre-match fields exist (injuries with reason/expected return, suspensions, predicted/confirmed lineups, recent form), how stable access is, rate limits, legal/ToS posture for personal use. Recommend a primary + fallback.

## Answer

Full notes: `docs/research/live-team-news.md` on branch `research/live-team-news` (pushed, never merged).

- **Primary: API-Football** (keyed, ToS allows scripted use, all six Competitions). `/injuries?fixture=` → player, type (Missing Fixture / Questionable), reason (Knee Injury, Suspended); no expected-return date. `/fixtures/lineups` → confirmed XI only, no predicted XI. ~3 req/Prediction on free 100/day — but free may not cover season 2026 (check: `/injuries?league=39&season=2026`).
- **Fallback: ESPN + FPL** (unkeyed GETs, best-effort). ESPN: all six comps, confirmed lineups + last-5 form, no injuries; ToS forbids scripts. FPL `bootstrap-static`: Premier League only, best injury data (status, "Expected back 20 Dec", chance of playing).
- **FotMob: don't automate.** Richest data, but ToS bans automated retrieval; since 2026-12-02 `/api/data/*` needs a signed `x-mas` header (getting it = defeating protection); old `/api/` paths 404; FotMob had `soccerdata` drop its scraper (Jan 2026). Show a FotMob link in the output instead.
- **SofaScore: not viable** (403 everywhere, needs real browser). Other league sites/UEFA: no usable structured data.
- Unconfirmed: API-Football free season coverage, `/sidelined` fields, lineup timing; SofaScore/FPL ToS; UEFA Fantasy feed.
