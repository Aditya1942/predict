# Paper Betting Implementation Plan

> **For agentic workers:** build test-first (`tdd` skill), one task at a time, `uv run pytest` and `uv run ruff check`
> green after each. Steps use checkbox (`- [ ]`) syntax.

**Goal:** a local daemon that places, settles and reports Paper Bets for hundreds of Paper Accounts across the 6
Competitions for one month, using API-Football's free plan for Prices.

**Spec:** [docs/specs/2026-12-10-paper-betting.md](../../specs/2026-12-10-paper-betting.md). Vocabulary:
[GLOSSARY.md](../../../GLOSSARY.md) (Paper Betting section). ADR 0001 still holds: the stats model sets every
probability.

**Architecture:** new package `src/predict/paper/`. There's a pure core (strategy, select, stake, settle) with no
I/O. One store (`paper.db`) and one API-Football client sit behind small interfaces. An engine composes them per
Time Point, and a daemon only decides *when* to call the engine. The engine never knows whether it is live or
replaying, so Replay is the engine run over stored snapshots.

```
daemon ──due jobs──▶ engine.run_time_point(match, tp, now)
                       ├─ odds   (API-Football; budget-gated)  ─┐
                       ├─ model  (stats/goals, or full Prediction at T-60m)
                       ├─ for each Paper Account: select → stake → place | Missed
                       └─ store  (paper.db)                    ◀┘
daemon ──after FT──▶ engine.settle(now) ── results ──▶ settle (pure) ──▶ store
```

## Global constraints

- Unit tests never touch the network. HTTP goes through `httpx.MockTransport`, with real response bodies saved
  under `tests/fixtures/api_football/` (the fixture ids and shapes observed 2026-12-10). Claude goes through
  fakes.
- Money is held as integer rupees. Stakes round to the nearest ₹10, minimum ₹10.
- All datetimes are aware UTC.
- Answers are addressed as `(market, line, answer)`, e.g. `("total_goals", 2.5, "over")` or
  `("match_result", None, "draw")`, the same ids as `schema.py`.
- API-Football bookmaker ids: 1xBet = 11, Pinnacle = 4. Live feed bookmaker label: `"API-Football live"`.
- Pre-match markets: `Match Winner` (Home/Draw/Away) and `Goals Over/Under` ("Over 1.5", ...). Live markets:
  `Fulltime Result` and `Match Goals` (handicap "1.5"/"2.5").
- No new runtime dependencies.

## Review focus

1. **Hindsight leaks.** No Price, score or Prediction from after a Time Point may reach that Time Point's bets,
   live or in Replay. Tests: Tasks 6, 8.
2. **Money correctness**: Stake leaves the Bankroll at placement, void refunds, the Bust Rule, Kelly ≤ 0, ₹10
   rounding, Accumulators with void legs. Tests: Tasks 3, 4.
3. **Quota**: the daemon must never spend past 100/day, and lower-priority Time Points are Missed first.
   Tests: Task 5.
4. **Fixture mapping**: an unmapped or ambiguous API-Football fixture is Missed, never guessed. Test: Task 5.

---

### Task 1: Strategy model and grid (`paper/strategy.py`)

- [ ] `Strategy` (frozen dataclass): `id` (stable slug built from its dimensions), `markets`, `selection`
      (`Threshold(min_prob)` | `EdgeMin(min_edge)` | family rules: `Agreement(min_edge)`, `NewsDriven(min_nudge, min_edge)`,
      `DrawSpecialist(min_gap)`, `LateUnder(max_goals, min_edge)`, `LateOver15(scores)`, `Steam(min_drop)`,
      `Accumulator(legs, min_prob)`), `time_point` (`T24H|T3H|T60M|HT|M60|M75`), `odds_band` (lo, hi | None),
      `bet_limit` (`best|all`), `stake_rule` (`FlatPct(p)` of start | `BankrollPct(p)` | `Kelly(frac)` |
      `FlatInr(n)`), `bust_rule` (`stop|negative`), `headline: str | None` (H1..H10).
- [ ] `grid() -> list[Strategy]`: the Cartesian product of the spec's dimensions, minus invalid combinations:
      Kelly with Threshold; in-play families at pre-match Time Points; Steam in play. Ids are unique and
      deterministic.
- [ ] `HEADLINE: list[Strategy]`: H1–H10 exactly as in the spec table (bet_limit best, bust stop).
- Tests: id stability; no duplicate ids; invalid combos absent; H1–H10 field-by-field; grid size printed and
  asserted within an expected range.

### Task 2: Selection (`paper/select.py`), pure

- [ ] `Quote` inputs: `probs` (answer → model probability), `prices` (answer → Price, the Bet's Bookmaker),
      `pinnacle_now`, `pinnacle_t24`, `second_opinion_picks`, `nudge` (home, away), `in_play` (minute, score,
      red_card) | None.
- [ ] `select(strategy, quote) -> list[Selection]` where `Selection = (answer, price, prob, edge)`.
      Edge = prob × price − 1. Apply market filter → rule → odds band → bet limit (best = highest Edge, or highest
      prob for Threshold; one per Market).
- [ ] Every family rule as in the spec. Red card in play → `[]`. Missing price for an answer → that answer is
      skipped. Suspended → treated as missing.
- Tests: one per rule; tie-breaks; band edges inclusive at lo and exclusive at hi; `all` vs `best`; Draw specialist
  uses the implied Draw% from the same Bookmaker's three prices (normalised).

### Task 3: Staking and Bankroll (`paper/stake.py`), pure

- [ ] `stake(rule, bankroll_free, start, price, prob) -> int | None`, with `bankroll_free` = Bankroll minus open
      Stakes. FlatPct of start; BankrollPct of free bankroll; Kelly = frac × (prob·price − 1)/(price − 1) ×
      free bankroll, None when ≤ 0; FlatInr. Round to the nearest ₹10; < ₹10 → None.
- [ ] Bust: `stop` → None when the Stake > free bankroll (and the account is marked bust when free bankroll < ₹10
      with nothing open); `negative` → always place the rule's Stake, with % rules computed from max(start × 1%,
      free bankroll) so a negative Bankroll still bets.
- Tests: each rule; rounding (₹14 → ₹10, ₹15 → ₹20); Kelly negative; stop vs negative at ₹0 and below.

### Task 4: Settlement (`paper/settle.py`), pure

- [ ] `outcome(answer, home90, away90) -> won|lost`; `status in {PST, CANC, ABD, AWD?}` → void. AET/PEN settle
      on `score.fulltime` (90 min).
- [ ] `payout(stake, price, outcome)`.
- [ ] Accumulator: lost if any leg lost; void legs drop out, and the Price is the product of the remaining legs;
      all void → void; pending until every leg is settled.
- Tests: every answer × score type; ET Match settled on 90'; void; Accumulator with one void leg and with all void.

### Task 5: API-Football client + budget (`paper/odds.py`, `paper/budget.py`)

- [ ] Make `second_opinion._find_fixture` public as `find_fixture` (no behaviour change; existing tests stay
      green).
- [ ] `fixture_ids(day) -> {(home, away, kickoff): id}`: one `fixtures?date=` per day (cached FOREVER), mapped
      with `find_fixture`. Unmapped → absent.
- [ ] `prematch(fixture_id) -> Snapshot(fixture_id, fetched_at, updated_at, prices{bookmaker_id: {answer:
      price}})`, from `/odds?fixture=`.
- [ ] `live() -> {fixture_id: LiveState(minute, status, score, red_card, prices{answer: price|SUSPENDED})}`,
      from `/odds/live` + `/fixtures?live=all` (red card = any event `type=Card, detail=Red Card`).
- [ ] `results(day) -> {fixture_id: (status, home90, away90)}` from `fixtures?date=`. This shares the day's
      fixtures call (the same response with a live TTL after kick-off).
- [ ] `Budget`: counts calls per UTC day in `paper.db.api_calls` (including Second Opinion's: wrap its HTTP).
      `try_spend(priority) -> bool` keeps headroom per priority: live 30, T-60m 40, results 6, T-3h, T-24h get the
      rest. Exact reserves go in `paper/params.py`. Also respects `errors.requests` from the API.
- Tests: MockTransport over saved bodies; unmapped fixture; suspended answer; red card; plan error → SourceError;
  budget refuses T-24h when only reserved headroom is left.

### Task 6: Store (`paper/store.py`, `~/.predict/paper.db`)

- [ ] Tables:
  - `strategies(id, json, headline)`
  - `paper_accounts(id, strategy_id, start_inr, created_at, bust_at)`
  - `odds_snapshots(id, fixture_id, time_point, fetched_at, updated_at, body)`
  - `model_snapshots(id, match_key, time_point, made_at, probs_json, nudge_json, prediction_id NULL)`
  - `paper_bets(id, account_id, match_key, fixture_id, time_point, answer, price, bookmaker, price_age_s,
    prob, edge, stake, model_snapshot_id, odds_snapshot_id, placed_at, replay, status
    open|won|lost|void, payout, closing_price, settled_at)`
  - `bet_legs(bet_id, …same answer fields…, status)`
  - `missed(account_id NULL, match_key, time_point, reason, at)`
  - `api_calls(day, endpoint, priority, at)`
- [ ] `seed(strategies)`: idempotent; adding Strategies later never touches existing accounts.
- [ ] `bankroll(account)` and `free_bankroll(account)` are computed from bets, never stored.
- [ ] Idempotency: UNIQUE (account_id, match_key, time_point, answer). Re-running a Time Point places nothing
      twice.
- [ ] Hindsight guard: `snapshot_at(fixture_id, time_point)` returns only snapshots with `fetched_at ≤` the Time
      Point's deadline (Time Point + 10 min grace).
- Tests: round trip; bankroll with open, won, lost and void bets; idempotent re-run; the hindsight guard.

### Task 7: Model at a Time Point (`paper/model.py`)

- [ ] `pre_match(match, now) -> ModelSnapshot`: `stats.team_strengths` + `goals.price(…, Nudge(), None)`. No
      Claude.
- [ ] `full(match, now) -> (Prediction, ModelSnapshot)`: `run_prediction(steps, "<home> v <away>", now, date)`,
      saved to Prediction History. The snapshot copies the probabilities and `team_news_multiplier`.
- [ ] `in_play(match, live, t60_snapshot) -> ModelSnapshot`: `goals.price(strengths, t60 nudge or Nudge(),
      InPlay(minute, score))`.
- Tests: fakes for `Steps`/strengths; the in-play snapshot uses the T-60m nudge, and falls back to 1.0 with a
  warning when T-60m was Missed.

### Task 8: Engine (`paper/engine.py`)

- [ ] `run_time_point(match, tp, now, *, source=Live|Replay)`:
  - spend budget → snapshot → model → for each account with that Time Point: `select` → `stake` → place.
  - Any failure → `missed` row(s) with a reason (`quota`, `no_fixture`, `no_price`, `api_error`, `model_error`,
    `red_card`, `suspended`, `late`).
  - `late`: the daemon woke after the deadline (Time Point + 10 min pre-match, ±3 min in play).
- [ ] `place_accumulators(day, tp)`: for Accumulator accounts, once the day's last Match has passed that Time
      Point, take the 3 highest-probability qualifying Picks from that day's snapshots (different Matches).
- [ ] `settle(now)`: settle open bets whose Matches are finished; fill `closing_price` (Pinnacle, from the last
      pre-match snapshot) for pre-match bets.
- [ ] `replay(strategy_ids, since)`: walk stored snapshots in time order through the same code path, with
      `replay=1`.
- Tests: an end-to-end day with fakes (two Matches, three accounts) covering placed bets, a Missed, settlement and
  Bankrolls; replay gives the same bets as live for the same snapshots; re-running is idempotent.

### Task 9: Daemon + CLI (`paper/daemon.py`, `paper/cli.py`, `scripts/paper-launchd.sh`)

- [ ] `due_jobs(matches, now, done) -> list[Job]`, pure.
  - Pre-match Time Points: kickoff − 24h/3h/60m.
  - In play: a poll at kickoff + 50m (HT, accepted when status HT); 60' and 75' are the first poll with `elapsed`
    ≥ 60/75, polled from kickoff + 62m / + 80m every 3 min.
  - Settle: at kickoff + 2h30, then hourly up to + 6h.
  - A daily upcoming sync at 05:00 UTC.
- [ ] `run_forever(tick=60s)`: one live poll per tick serves every Match due in play (shared calls). Logs go to
      `~/.predict/paper.log`.
- [ ] CLI:
  - `predict paper seed`
  - `predict paper run`
  - `predict paper tick` (one pass, for testing)
  - `predict paper settle`
  - `predict paper replay --strategy ID --since DATE`
  - `predict paper report [--headline] [--account ID] [--json]`
- [ ] `scripts/paper-launchd.sh install|uninstall`: writes `~/Library/LaunchAgents/…predict.paper.plist`
      (KeepAlive) and prints the `pmset repeat wake` advice. It does not run sudo itself.
- Tests: `due_jobs` across a Saturday with several kickoff slots; the HT/60/75 polling windows; a wake after the
  deadline → `late`.

### Task 10: Report (`paper/report.py`) + web Paper page

- [ ] Per account: bets, settled, hit rate, staked, profit, ROI, Bankroll, max drawdown, mean CLV (pre-match
      only), ROI by Price Age (< 60 m / 60–180 m / > 180 m), Missed count by reason. Headline rows are flagged,
      and Replay is excluded unless `--include-replay`.
- [ ] The month-1 pass mark (≥ 100 settled, ROI > 0, mean CLV > 0) is shown per Headline.
- [ ] Daily Missed counts by reason (quota visibility).
- [ ] API endpoints:
  - `GET /api/paper/accounts?headline=&time_point=&market=&sort=`
  - `GET /api/paper/accounts/{id}` (Bankroll curve + bets)
  - `GET /api/paper/missed?days=`
- [ ] Web: a `/paper` leaderboard page and an account page (Bankroll curve, bet list). Follow the existing web
      app's design skills list (web-app spec §12).
- Tests: report maths on a fixed store; API shape tests in `tests/test_web.py`.

### Task 11 (live, manual): dry run before day 1

- [ ] `predict paper seed`, then `predict paper tick` against real APIs on a match day. Check one bet per Headline
      by hand against the raw snapshot.
- [ ] Install launchd; leave it running 48 h; check the quota log and Missed reasons; then start the month.
