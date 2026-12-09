# Team News pipeline: live info, Claude, Kev, nudge

Type: grilling
Status: resolved
Assignee: Aditya Parmar
Blocked by: 02

## Question

How does Team News flow into a Prediction, given Claude (Agent SDK) web research is the only source of injuries, lineups and other Team News (API-Football is Second Opinion only, see [API-Football plan: Free or Pro](14-api-football-plan.md)): which sites Claude searches, how it cites them, the News Dossier shape, what questions zero-shot kev-4b answers per News Factor (zoom old map tickets 14/15 for its label schema and measured behaviour), how scores become a Projected Goals nudge, the cap, and what happens when lineups are confirmed.

## Answer

User, 2026-12-09 (grilling). Keeps v1's shape (`src/predict/news/` on `archive/v1`):

- **Flow:** Claude (Agent SDK, subscription login) researches → one News Dossier per team → one Kev request scores every factor → multipliers → capped Projected Goals nudge.
- **Dossier shape (v1):** per team: News Factors {kind, player, summary (1–2 sentences of fact), misses_match yes/likely/no/n/a resolved vs kickoff, matches missed of last 6 (absences), source URLs} + `lineup_confirmed`. Max 4 searches, 6 factors per team, ranked by importance; no probabilities; empty list if no news.
- **Where Claude looks:** open web search; prompt names preferred sources (club sites, league sites, BBC/ESPN/Sky, pressers). Every factor needs ≥1 URL, else dropped. FPL hints dropped.
- **Obscura:** WebSearch finds pages; Obscura MCP (`obscura mcp`, stdio) reads them, incl. JS-rendered pages; WebFetch fallback. Available = `obscura` on PATH or `OBSCURA_PATH`; missing → WebSearch+WebFetch only, one-line note. Read-only allowlist: navigate, markdown, extract, links, scroll, wait_for_text, click (consent banners), back. No fill/type/forms/cookies/storage/screenshot/pdf.
- **FotMob + SofaScore stay off-limits** despite Obscura stealth (ToS / protection): prompt forbids them; factors sourced only from those domains dropped. FotMob link in output only.
- **Kev questions (v1):** per factor 2 Scores (attack "chances created", defence "chances conceded"; levels No/Small/Clear/Major) + Noul "will X start?" for doubtful / likely-out. Tighten level wording with concrete examples (backup keeper → No real change). Skip factors with misses_match=no for absence/doubtful. No new questions.
- **Nudge math (v1, unchanged):** multiplier = Σ P(level)×table; weakening attack (1, .97, .92, .85), concede (1, 1.03, 1.08, 1.15), boosts mirror; softened by P(start); per side own attack × opponent concede, clamped 0.75–1.25.
- **Confirmed lineups:** no start Noul; P(start)=1/0 from the XI. Whether a re-run fetches fresh news → Re-run rules fog.
- **Failure:** Claude fails → stats-only + warning; Kev down → dossier shown, no nudge, warning ("start it with scripts/kev-serve.sh"). Never stops the Prediction.
- **Model:** Sonnet default, override via env/config; flag form → CLI flags fog.
