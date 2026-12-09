# Upcoming fixtures: scrapeable sources (probed 2026-12-09 with Obscura)

Scope: PL, La Liga, Bundesliga, Serie A, Ligue 1, UCL; fixtures from 2026-12-10.

**Chosen: fixturedownload.com** — `https://fixturedownload.com/feed/json/{epl,la-liga,bundesliga,serie-a,ligue-1,champions-league}-2026`.
robots.txt allows `/feed/` (only `/download/` disallowed). One request per comp, plain `obscura fetch --dump original`.
Fields: MatchNumber, RoundNumber, DateUtc (UTC), Location (venue), HomeTeam, AwayTeam, Group, scores.
Gaps: unscheduled rounds carry a placeholder time (00:00Z La Liga/Serie A, 22:00/23:00Z Ligue 1, 15:00 PL) → `kickoff_provisional`;
UCL has league phase only (to 2027-01-27) until knockout draw → re-sync after.

| Source | Loads via Obscura | Notes |
|---|---|---|
| ESPN `site.api.espn.com/apis/site/v2/sports/soccer/{eng.1,esp.1,ger.1,ita.1,fra.1,uefa.champions}/scoreboard?dates=YYYYMM` | yes | venue, ids, `timeValid` flag; no round. espn.com robots blocks anthropic-ai; Disney ToS anti-automation |
| BBC `web-cdn.api.bbci.co.uk/wc-poll-data/container/sport-data-scores-fixtures?...&urn=...` | yes | `timeCertainty` flag; robots blocks ClaudeBot/anthropic-ai |
| PL `sdp-prem-prod.premier-league-prod.pulselive.com/api/v2/matches?competition=8&season=2026` | yes | ToS bars building a database |
| LaLiga `laliga.com/laliga-easports/resultados/2026-27/jornada-N` (`__NEXT_DATA__`) | yes | Crawl-delay 30; missing `time` = TBC |
| Bundesliga `bundesliga.com/en/bundesliga/matchday/2026-2027/N` (`ng-state`) | yes | `matchDateFixed`; TDM reservation in robots |
| Serie A `api-sdp.legaseriea.it/v1/serie-a/football/seasons/.../matches` | yes | `isUnknownKickOffTime` |
| Ligue 1 `ma-api.ligue1.fr/championship-matches/championship/1/game-week/N` | yes | `dateTimeUnknown` |
| UEFA `match.uefa.com/v5/matches?competitionId=1&seasonYear=2027&fromDate=...` | yes | best fallback for UCL knockouts |
| fbref, worldfootball.net, Sofascore | no (Cloudflare / captcha) | — |
| Transfermarkt | yes | ToS bans scraping |
