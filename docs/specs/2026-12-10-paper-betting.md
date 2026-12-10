# Paper betting spec (2026-12-10)

A one-month experiment that places Paper Bets for many Paper Accounts, each following one Strategy, to find out
whether any Strategy has a real Edge before real money is ever considered. No real money, no bookmaker accounts and
no browser automation of bookmakers. Terms follow [GLOSSARY.md](../../GLOSSARY.md) (section Paper Betting).

## Goal and pass mark

- The question is "does any Strategy have a real Edge?", not "can ₹10,000 become ₹1 crore?".
- A Headline Strategy **passes month 1** when it has ≥100 settled Paper Bets, ROI > 0 and mean CLV > 0.
- Strategies that pass run a second month, paper and forward only. If none pass, the model needs work before any
  more betting.
- Real money is out of scope. It is only discussed after month 2 passes, and only once the user has checked the
  legal position in India (Online Gaming Act 2025).

## Decisions (settled)

1. **Paper Account**: starts at ₹10,000 and follows exactly one Strategy. Several Paper Accounts may share a
   Strategy's selection and differ only in Stake Rule.
2. **Strategy dimensions**:
   - Markets: Match Result, Total Goals 1.5, Total Goals 2.5, or any combination. Any answer is allowed
     (Home/Draw/Away, Over/Under).
   - Selection Rule: Threshold (Prediction probability ≥ 80% or ≥ 90%) or Edge (≥ 3%, 5%, 10%), where
     Edge = probability × Price − 1.
   - Time Point: T-24h, T-3h, T-60m, HT, 60', 75'. One per Strategy, so a Strategy looks at each Match once.
   - Odds Band: 1.20–1.50, 1.50–2.00, 2.00–3.50, or any.
   - Bet Limit: the best qualifying answer per Market per Match (highest Edge, or highest probability for
     Threshold), or every qualifying answer.
   - Stake Rule: flat 2% of the starting Bankroll, 2% of the current Bankroll, ¼-Kelly; also flat ₹ variants
     (e.g. ₹100, ₹500).
   - Bust Rule: stop for good when the Bankroll can't cover the Stake, or keep betting with the Bankroll allowed
     to go negative.
3. **Extra Strategy families**:
   - Agreement: our Pick = Second Opinion Pick.
   - News-driven: bet only when the Team News nudge is ≥ 10% on either side.
   - Draw specialist: model Draw% − implied Draw% ≥ 5%.
   - Late Under 2.5: at 60'/75' with ≤ 1 goal, Edge required.
   - Late Over 1.5: at 60' with the score 1–0 or 0–1.
   - Steam follower: Pinnacle's Price for the answer dropped ≥ 8% since T-24h; no model needed.
   - Accumulator: see 12.
4. **Grid**: the full grid of dimensions is generated automatically into Paper Accounts. It costs nothing extra,
   because every account reads the same stored Predictions and Prices.
5. **Headline Strategies**: fixed before day 1. Only these count as evidence. The rest are leads.

   | # | Strategy |
   |---|---|
   | H1 | Edge ≥ 5%, all Markets, T-60m, any band, ¼-Kelly |
   | H2 | Edge ≥ 10%, all Markets, T-60m, flat 2% |
   | H3 | Threshold 80%, Match Result, T-60m, flat 2% |
   | H4 | Threshold 90%, Total Goals 1.5 Over, T-60m, flat 2% |
   | H5 | Edge ≥ 5%, Total Goals 2.5 only, T-3h, flat 2% |
   | H6 | Draw specialist, T-60m, flat 1% |
   | H7 | Agreement + Edge ≥ 3%, T-60m, flat 2% |
   | H8 | Late Under 2.5 at 75', Edge ≥ 5%, flat 2% |
   | H9 | Steam follower, T-60m, flat 2% |
   | H10 | Accumulator of the day's three highest 80%+ Picks, flat 1% |

   Headline accounts use Bet Limit "best only" and Bust Rule "stop".
6. **Odds source**: API-Football free plan only. Checked 2026-12-10 with the project key:
   - `/odds?fixture=<id>` returns 9 Bookmakers (incl. 1xBet, Pinnacle, Bet365) with Match Winner and Goals
     Over/Under 1.5 and 2.5.
   - `/odds/live` (no params) returns every live Match with minute and score in one call.
   - The free date window is yesterday to tomorrow, so T-24h is reachable. The quota is 100 req/day, 10/min.

   No scraping: Betfair's API isn't open to Indian accounts, The Odds API's free tier is too small, and odds sites
   ban automated access in their terms.
7. **Price and CLV**:
   - A pre-match Paper Bet takes **1xBet's** Price at its Time Point (bookmaker id 11), never the best across
     Bookmakers.
   - CLV compares that Price with Pinnacle's (id 4) Closing Price, taken from the last pre-match snapshot.
   - `/odds/live` names no Bookmaker, so an in-play Paper Bet takes the live feed's Price, labelled Bookmaker
     "API-Football live". Totals come from its "Match Goals" market, at lines 1.5 and 2.5. A `suspended` answer
     is Missed. In-play CLV is empty.
   - **Price Age**: the free feed refreshes pre-match odds every 3–4 h (seen 12:10 then 16:07 for a 17:45
     kick-off). Each snapshot stores the feed's `update` time, and each Paper Bet records its Price Age. Bets are
     placed whatever the age. The report splits ROI by Price Age (< 60 m / 60–180 m / > 180 m), so profit that
     comes only from old Prices shows up.
8. **Predictions per Match**:
   - T-60m runs one full Prediction (Team News, Second Opinion, Conclusion), saved to Prediction History.
   - T-24h and T-3h run stats-only, and in-play Time Points use the score and minute plus the T-60m Team News
     nudge. Neither needs Claude.
   - These go to `paper.db` as **Model Snapshots** (the three Markets' probabilities, Projected Goals, nudge), not
     to Prediction History.
   - Every Paper Bet links to the Prediction or Model Snapshot it used. Predictions stay unscored; only Paper
     Bets are settled.
9. **Red cards**: in-play Time Points skip any Match with a red card so far (from the live events). This is a
   known model gap, to fix later.
10. **Missed**: if a Time Point can't run (machine asleep, API error, no 1xBet Price, no Prediction), record a
    Missed row with the reason. Never fill it in later with a Price taken after the Time Point.
11. **Settlement**:
    - Settle on the 90-minute score; extra time doesn't count.
    - Postponed or abandoned Matches are void and the Stake comes back.
    - The Stake leaves the Bankroll when the bet is placed, and the Stake plus winnings come back at settlement.
    - Stakes round to the nearest ₹10, minimum ₹10; below that, no bet.
    - A Kelly Stake Rule never bets when Edge ≤ 0. Threshold Strategies get flat and %-of-Bankroll variants only.
12. **Accumulator**:
    - 3 legs from different Matches on the same day, all at the same Time Point.
    - Price = product of the leg Prices.
    - A void leg drops out and the remaining legs stand.
    - Placed once the last leg's Time Point has passed, using each leg's Price from its own Time Point.
13. **Replay**: every odds snapshot (all Bookmakers, all answers) and every Prediction is stored. A Strategy added
    mid-month can be Replayed over stored data at no API cost. Replayed Paper Bets are flagged and never count as
    Headline evidence.
14. **Competitions**: only the 6 the model covers (PL, La Liga, Bundesliga, Serie A, Ligue 1, Champions League).
15. **Scheduler**:
    - A local daemon, `uv run predict paper run`, kept alive by launchd.
    - It reads Upcoming Matches (and runs the upcoming sync daily) and schedules each Match's Time Points.
    - At each Time Point it takes a snapshot, makes the Prediction, and places Paper Bets for every Paper Account.
    - In play, it polls `/odds/live` around HT, 60' and 75'.
    - A settle pass after full time settles the bets.
    - Times are stored in UTC.
16. **API budget** (100 calls/day; odds can't be bulk-fetched by league on the free plan, so it's 1 call per
    Match per snapshot): a busy Saturday (~22 Matches) needs ~120 calls. Calls are spent in priority order:
    - live polls (`/odds/live` + `fixtures?live=all`, each one call for all live Matches)
    - T-60m odds + Second Opinion
    - results and fixture lookups (one `fixtures?date=` per day)
    - T-3h, then T-24h

    Whatever doesn't fit is Missed (reason `quota`), and the report shows daily Missed counts. If T-24h Strategies
    get too few bets, upgrade to API-Football Pro ($16/mo, 7,500/day). Never more free accounts.
17. **Storage**: SQLite at `~/.predict/paper.db`, separate from `history.db` and `upcoming.db`. Tables (names
    provisional): `strategies`, `paper_accounts`, `odds_snapshots`, `paper_bets` (incl. accumulator legs),
    `model_snapshots`, `missed`, `api_calls`. Paper Bets refer to the Prediction id they used.
18. **Results**:
    - A new **Paper** page in the web app: a leaderboard of Paper Accounts (bets, ROI, Bankroll, mean CLV, max
      drawdown, hit rate, Headline badge) that filters by Strategy dimension.
    - Per account: a Bankroll curve and a bet list.
    - CLI: `predict paper report [--headline] [--account ID]`.

## Out of scope

Real money, placing bets at any Bookmaker, browser automation of Bookmakers, scraping odds sites, Competitions
beyond the 6, red-card-aware in-play pricing, cash-out, live bets between Time Points.

## Open for the plan (implementation, not decisions)

- Mapping football-data.org Matches to API-Football fixture ids: reuse `second_opinion._find_fixture`.
- The exact launchd plist, plus wake-from-sleep (`pmset`) so evening Matches aren't Missed.
