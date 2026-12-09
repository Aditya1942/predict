# Fixture source and team lookup

Type: grilling
Status: resolved
Assignee: Aditya Parmar
Blocked by: 01, 03, 14

## Question

Which source finds the Match (teams, kickoff, Competition) from user text like "Arsenal v Chelsea" or "arsenal": keep football-data.org, switch to API-Football (already needed for the Second Opinion), or another; how team names map across sources (fixtures, xG source, live news, API-Football ids); keep or rebuild v1's fuzzy aliases. Note: name mapping must also cover non-top-5 UCL clubs (domestic CSVs + UEFA API), per [Champions League cross-league strength](06-champions-league-strength.md). Prediction History keys Matches by Competition + home + away + kickoff date on canonical team names ([Prediction History: what and where](08-prediction-history.md)), so lookup must yield canonical names.

## Answer

User, 2026-12-09 (grilling). Checked same day: football-data.org free token (`FOOTBALL_DATA_ORG_TOKEN` in `~/.predict/.env`) returns future fixtures for all 6 Competitions (e.g. `CL 2026-12-09 Arsenal FC v Real Madrid CF TIMED`).

1. **Fixture source:** football-data.org free (v4), as v1. UEFA API (UCL only) and football-data.co.uk `fixtures.csv` (next week only, no UCL) rejected.
2. **Canonical team name:** football-data.org full name ("Arsenal FC"), its team id kept alongside; short name for display only.
3. **Query forms:** "A v B" (v / vs / - / dashes) → next Match between them in the 6 Competitions; single team → its next Match; 14-day look-ahead. Not found → error, nothing saved. Picking a leg/date → CLI flags fog.
4. **User text:** `[user]` alias table → fuzzy on name/short name (TLA exact only), v1 thresholds. Ambiguous → terminal asks; `--json` → error listing candidates.
5. **Model sources** (football-data.co.uk CSVs incl. non-top-5, UEFA API): fuzzy + per-source override tables; unmappable name → **stop** naming source + name (fix = add override).
6. **API-Football id:** on the day only, one `/fixtures?date=<kickoff date>` call, fuzzy-match both teams, cache id. No confident match → skip Second Opinion with warning.
7. **aliases.toml:** rebuilt, canonical names verified against a live dump of all 6 Competitions' teams; v1 `[user]` aliases carried; checked-in, never auto-written.
8. **In-play allowed:** a Prediction may be made during the Match. It conditions on current score + minute: remaining goals λ·(minutes left/90) on the same grid, added to the score so far → all three Markets (2 goals in → Over 1.5 = 100%). Team News nudge unchanged; red cards ignored. Score/minute from football-data.org, Claude web as fallback (minute on free tier unverified). Finished Match → refuse.
9. **Fixture fallback:** football-data.org unreachable/error (not a clean "not found") → Claude (Agent SDK, web search) returns the same Match shape (Competition, home, away, kickoff UTC, status, score/minute if live) with ≥1 URL. Names map via last cached football-data.org team lists (long-lived, stale use allowed) + aliases.toml, same stop-on-unmapped rule. Warning "Match found via web, not football-data.org". Claude fails too → stop, nothing saved.

Glossary: **Prediction** now "before or during the Match"; added **In-play Prediction**.
