# Stats data sources for top-5 + Champions League

Type: research
Status: resolved
Blocked by:

## Question

As of Dec 2026, which free sources give point-in-time match history the goals model needs: per-match xG/npxG for the top-5 leagues (Understat status, football-data.co.uk xG columns, FBref/Opta status) and for Champions League matches; results history for time-decayed Dixon-Coles and π-ratings; cross-league strength for Champions League (ClubElo, Opta Power Rankings, alternatives). For each: coverage, history depth, access method, reliability. v1 clients in `src/predict/sources/` (git history) show what worked before.

## Answer

Full notes: `docs/research/stats-data-sources.md` on branch `research/stats-data-sources` (pushed, never merged). Probed 2026-12-08.

- **Top-5 xG:** Understat down since ~19 Nov (maintenance page, HTTP 200). football-data.co.uk 2026/27 files have `HxG`/`AxG` for all 5 leagues, every played match; no xG before 2026/27, no npxG, provider undocumented. Plan: football-data.co.uk for current season; Understat npxG history (2014/15+) when back, archived permanently. FBref lost Opta xG Jan 2026 + Cloudflare → drop.
- **UCL:** UEFA API `match.uefa.com/v5/matches` keyless, back to 2004/05, incl. qualifiers + Europa League. **No free UCL xG** anywhere (FotMob/Sofascore/Opta blocked; UEFA stats have shots/big chances only).
- **Results depth:** football-data.co.uk CSVs to 1993/94, all top-5 + second tiers (promoted teams). Team-name mapping across sources is the real work.
- **Cross-league strength:** `api.clubelo.com` times out (stale DNS); clubelo.com HTML date pages work as fallback (incl. league averages). UEFA coefficients API works (slow prior only). Opta Power Rankings unusable. Recommendation: fit league offsets inside the model from UEFA club-competition results pooled with domestic results.
- Unconfirmed: football-data.co.uk xG provider vs Understat; Understat return; football-data.org free past seasons; rate limits (UEFA, ClubElo, football-data.co.uk); api.clubelo.com retired or broken.
