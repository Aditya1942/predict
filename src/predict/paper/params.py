"""Tunable reserves for the API-Football free-plan day (100 calls, reset 00:00 UTC).

A lower priority may spend only while the calls left afterwards still cover every higher
priority's reserve for the rest of that UTC day. The reserves are not scaled by the hour:
they stay held until the day rolls over. T-3h and T-24h have no reserve of their own; they
use whatever is left after live, T-60m and results. Live polls are the dearest (two calls,
every in-play tick), then T-60m (odds plus Second Opinion, where the Headline Strategies
look), then one results pass per day.
"""

DAILY_LIMIT = 100

# The free plan serves `fixtures?date=` only from yesterday to tomorrow (UTC); older dates are refused, at a call each.
RESULTS_DAYS_BACK = 1

RESERVE_LIVE = 30
RESERVE_T60 = 40
RESERVE_RESULTS = 6

# Highest priority first. t3 and t24 are absent from RESERVES: nothing is held back for them.
PRIORITIES = ("live", "t60", "results", "t3", "t24")
RESERVES = {
    "live": RESERVE_LIVE,
    "t60": RESERVE_T60,
    "results": RESERVE_RESULTS,
}
