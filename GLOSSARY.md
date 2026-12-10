# Predict

A tool that estimates the probabilities of three Markets for one football Match from Team Strength, League Strength and the latest Team News.

## Language

**Match**:
A single scheduled football game between a home team and an away team.
_Avoid_: Event, fixture, game

**Market**:
A question about a Match's outcome that has a fixed set of answers, each given a probability. The tool covers exactly three: Match Result, Total Goals 1.5 and Total Goals 2.5.
_Avoid_: Stat, bet type

**Match Result**:
The Market with answers Home win / Draw / Away win, whose probabilities add up to 100%.
_Avoid_: Winning ratio, winner, 1X2

**Total Goals**:
The Market asking whether the Match's combined goals (both teams) go over or under a Line; covered at Lines 1.5 and 2.5.
_Avoid_: Goal target, goals ratio

**Line**:
The half-goal threshold an over/under Market is measured against, e.g. 2.5.
_Avoid_: Target, threshold

**Projected Goals**:
The number of goals one team is predicted to score, on average, in an upcoming Match.
_Avoid_: Expected goals, xG

**xG**:
A measure of chance quality, counted from shots in Matches already played.
_Avoid_: Expected goals (ambiguous with Projected Goals)

**Competition**:
A league or cup the tool covers: Champions League, Premier League, La Liga, Bundesliga, Ligue 1, Serie A.
_Avoid_: League (when the cup is included), tournament

## Team Strength

**Team Strength**:
A team's attacking and defensive level, judged from its past Matches with recent ones counting most.
_Avoid_: Season Strength, Form, rating

**League Strength**:
How strong a league's teams are compared with other leagues' teams, judged from Matches between their clubs.
_Avoid_: Coefficient, Elo, league offset

**Team News**:
Absences, suspensions, expected rotation and player hot or cold streaks that change a team's level for one Match.
_Avoid_: Injuries (too narrow), player form

**News Factor**:
One item of Team News, such as a player's absence, a return from injury or a scoring streak.
_Avoid_: Reason, news item

**News Dossier**:
The written summary of one team's Team News for one Match, with sources, that the AI scores.
_Avoid_: Report, research, context

**News Scorer**:
The AI that rates how much each News Factor changes a team's attack and defence for one Match, as a probability for each level from no change to major change. Kev is the preferred News Scorer; Claude scores when Kev can't be reached.
_Avoid_: Kev (that is one News Scorer), rater

## Predictions

**Prediction**:
The probabilities for the three Markets of one Match, made at a specific time before or during the Match.
_Avoid_: Forecast, tip

**In-play Prediction**:
A Prediction made while the Match is being played, which counts the goals already scored and the time left.
_Avoid_: Live prediction, live bet

**Pick**:
The answer with the highest probability in a Market.
_Avoid_: Tip, call, favourite

**Prediction History**:
The permanent record of every Prediction made, kept for looking back; it is never scored against what happened.
_Avoid_: Prediction Log, track record, cache

**Team History**:
The part of the Prediction History whose Matches involve one team, home or away.
_Avoid_: Team log, team record

**Scoreline Probabilities**:
The probability of each exact final score of a Match (e.g. 1–0, 2–2), from the same goals model that sets the Market probabilities.
_Avoid_: Correct score, score matrix

**Second Opinion**:
API-Football's own prediction for a Match, shown next to the Prediction and never mixed into its probabilities.
_Avoid_: External prediction, consensus

**Conclusion**:
The written summary that closes a Prediction: the three Markets, the Second Opinion, Team News and key stats, where they agree or disagree, and a Pick per Market. It never changes a probability.
_Avoid_: Verdict, summary, analysis

## Paper Betting

**Paper Bet**:
A pretend bet with no real money: one answer in one Market of one Match, at one Bookmaker Price, for one Stake. It is settled won, lost or void once the Match ends, unlike a Prediction, which is never scored.
_Avoid_: Bet (alone), wager, tip

**Strategy**:
The fixed rules that decide when a Paper Bet is placed and how big it is: which Markets, the Selection Rule, the Time Point, the Odds Band, the Bet Limit, the Stake Rule and the Bust Rule.
_Avoid_: System, rule set, account

**Paper Account**:
A pretend bankroll that follows exactly one Strategy, starting at ₹10,000. Two Paper Accounts may share a Strategy's selection and differ only in their Stake Rule.
_Avoid_: Dummy account, user, wallet

**Bankroll**:
The money a Paper Account holds right now: its starting amount plus everything won, minus everything lost.
_Avoid_: Balance, funds

**Selection Rule**:
The part of a Strategy that says which answer qualifies: a Threshold (the Prediction's probability is at least a set level) or an Edge minimum.
_Avoid_: Filter, condition

**Edge**:
How much better a Paper Bet's odds are than its probability deserves: Prediction probability × Price − 1. Positive Edge means the price is too generous.
_Avoid_: Value (alone), advantage

**Time Point**:
The moment a Strategy looks at a Match: 24 hours, 3 hours or 60 minutes before kick-off, or half-time, 60 or 75 minutes into play.
_Avoid_: Slot, trigger time

**Odds Band**:
The range of Prices a Strategy will accept, e.g. 1.50–2.00.
_Avoid_: Odds range, price filter

**Bet Limit**:
How many answers in one Market of one Match a Strategy may back: only the best one, or every answer that qualifies.
_Avoid_: Max bets, exposure cap

**Accumulator**:
One Paper Bet made of several answers from different Matches, which wins only if every one of them wins; its Price is their Prices multiplied.
_Avoid_: Acca, parlay, combo

**Missed**:
A Time Point at which a Strategy could not look (no Price, no Prediction, machine off), recorded instead of a Paper Bet and never filled in later.
_Avoid_: Skipped, failed

**Replay**:
Running a Strategy over Prices and Predictions stored earlier, as if it had been live then. Replayed Paper Bets are never Headline evidence.
_Avoid_: Backtest (that uses past seasons), simulation

**Stake Rule**:
How a Strategy sizes each Paper Bet: a flat amount, a share of the Bankroll, or a fraction of Kelly.
_Avoid_: Bet size, money management

**Bust Rule**:
What a Paper Account does when its Bankroll can't cover the next Stake: stop for good, or keep betting with the Bankroll allowed to go negative.
_Avoid_: Stop loss, ruin

**Bookmaker**:
A company that offers odds on a Match. A Paper Bet takes the price of one chosen Bookmaker, never the best across several.
_Avoid_: Book, site, bookie

**Price**:
A Bookmaker's decimal odds for one answer at one moment; a winning Stake returns Stake × Price.
_Avoid_: Odds (alone), rate

**Price Age**:
How old a Price was when a Paper Bet took it: the time since the Bookmaker's Price was last refreshed, not since it was fetched.
_Avoid_: Staleness, lag

**Closing Price**:
Pinnacle's last Price for an answer before kick-off, used as the yardstick of a fair Price.
_Avoid_: Closing line, final odds

**CLV**:
Closing Line Value: how much better a Paper Bet's Price was than the Closing Price. Steady positive CLV is the surest sign of a real Edge.
_Avoid_: Beat the close

**Headline Strategy**:
One of the few Strategies named before the experiment starts whose results count as evidence; every other Strategy's results are only leads.
_Avoid_: Main strategy, favourite
