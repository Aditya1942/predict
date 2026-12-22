"""engine: runs one Time Point of one Match for every Paper Account, settles bets and Replays (spec decisions 7–13).

The engine never decides *when*: the daemon asks `schedule.due_jobs` and calls in. Every Time Point either ends in
a `tp_runs` row (bets placed or not) or a Match-level Missed row, so the daemon can tell it is done. Snapshots and
Model Snapshots are stored first and bets are placed from them, which is also exactly what Replay reads back.
"""

import logging
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Literal, Protocol

from predict.http import SourceError
from predict.paper import model as model_mod
from predict.paper import settle as settle_mod
from predict.paper.odds import FinalScore, LiveState, Snapshot
from predict.paper.params import RESULTS_DAYS_BACK
from predict.paper.schedule import Job, ScheduledMatch
from predict.paper.select import Choice, InPlayState, Quote, select
from predict.paper.stake import is_bust, stake
from predict.paper.store import Account, Bet, Leg, ModelSnapshotRow, OddsSnapshotRow, PaperStore
from predict.paper.strategy import Accumulator, Answer, Strategy, TimePoint

log = logging.getLogger(__name__)

XBET = 11  # API-Football bookmaker id of 1xBet: the Price every pre-match Paper Bet takes
PINNACLE = 4  # Closing Price and Steam
LIVE_BOOKMAKER = "API-Football live"
PRIORITY = {TimePoint.T24H: "t24", TimePoint.T3H: "t3", TimePoint.T60M: "t60"}
SETTLE_AFTER = timedelta(hours=2, minutes=30)

type InPlayOutcome = Literal["done", "retry"]


class OddsSource(Protocol):
    def fixture_ids(
        self, day: date, matches: Sequence[tuple[str, str, datetime]], priority: str
    ) -> dict[tuple[str, str, datetime], int]: ...
    def prematch(self, fixture_id: int, priority: str) -> Snapshot | None: ...
    def live(self) -> dict[int, LiveState] | None: ...
    def results(self, day: date) -> dict[int, FinalScore] | None: ...


@dataclass
class Engine:
    store: PaperStore
    odds: OddsSource
    model: model_mod.ModelDeps
    strategies: Mapping[str, Strategy]  # by id
    now: Callable[[], datetime]

    # --- pre-match ---

    def run_pre_match(self, match: ScheduledMatch, tp: TimePoint) -> None:
        now = self.now()
        fid = self._fixture_id(match, PRIORITY[tp])
        if fid is None:
            return self._missed(match, tp, "no_fixture")
        snap = self.odds.prematch(fid, PRIORITY[tp])
        if snap is None:
            return self._missed(match, tp, "quota")
        odds_id = self.store.save_odds(
            fixture_id=fid, time_point=tp, fetched_at=snap.fetched_at, updated_at=snap.updated_at, body=_snap_body(snap)
        )
        result = self._pre_match_model(match, tp, now)
        model_id = None
        if result is not None:
            model_id = self.store.save_model(
                match_key=match.key,
                time_point=tp,
                made_at=now,
                probs=result.probs,
                nudge=result.nudge,
                second_opinion=result.second_opinion,
                prediction_id=result.prediction_id,
            )
        self.store.record_run(
            match.key, tp, fixture_id=fid, odds_snapshot_id=odds_id, model_snapshot_id=model_id, at=now
        )
        if XBET not in snap.prices:
            return self._missed(match, tp, "no_price", record_only=True)
        self._place_from(match.key, tp, fid, odds_id, model_id, replay=False)

    def _pre_match_model(self, match: ScheduledMatch, tp: TimePoint, now: datetime) -> model_mod.ModelResult | None:
        try:
            if tp is TimePoint.T60M:
                return model_mod.full(self.model, match.home, match.away, match.kickoff, now)
            return model_mod.pre_match(self.model, match.home, match.away, match.kickoff, now)
        except Exception as exc:  # noqa: BLE001 - a failing model must not stop odds-only Strategies (Steam)
            log.warning("model failed for %s at %s: %s", match.key, tp, exc)
            self._missed(match, tp, "model_error", record_only=True, detail=str(exc)[:300])
            return None

    # --- in play ---

    def run_in_play(self, jobs: Sequence[Job]) -> dict[tuple[str, TimePoint], InPlayOutcome]:
        """One live poll serves every in-play Job due now. "retry": the Match hasn't reached the Time Point yet."""
        out: dict[tuple[str, TimePoint], InPlayOutcome] = {}
        if not jobs:
            return out
        live = self.odds.live()
        for job in jobs:
            key = (job.match.key, job.time_point)
            if live is None:
                self._missed(job.match, job.time_point, "quota")
                out[key] = "done"
                continue
            out[key] = self._in_play_one(job, live)
        return out

    def _in_play_one(self, job: Job, live: Mapping[int, LiveState]) -> InPlayOutcome:
        match, tp, now = job.match, job.time_point, self.now()
        fid = self._fixture_id(match, "live")
        if fid is None:
            self._missed(match, tp, "no_fixture")
            return "done"
        state = live.get(fid)
        if state is None or not _reached(tp, state):
            if state is not None and state.status in settle_mod.FINISHED | settle_mod.VOID:
                self._missed(match, tp, "finished")
                return "done"
            return "retry"
        if state.red_card:
            self._missed(match, tp, "red_card")
            return "done"
        t60 = self.store.model(match.key, TimePoint.T60M)
        nudge = t60.nudge if t60 is not None else (1.0, 1.0)
        in_play = InPlayState(state.minute or 0, state.home_goals, state.away_goals, state.red_card)
        odds_id = self.store.save_odds(
            fixture_id=fid, time_point=tp, fetched_at=now, updated_at=now, body=_live_body(state)
        )
        model_id = None
        try:
            result = model_mod.in_play(self.model, match.home, match.away, match.kickoff, now, in_play, nudge)
            model_id = self.store.save_model(
                match_key=match.key, time_point=tp, made_at=now, probs=result.probs, nudge=nudge
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("in-play model failed for %s: %s", match.key, exc)
            self._missed(match, tp, "model_error", record_only=True, detail=str(exc)[:300])
        self.store.record_run(
            match.key, tp, fixture_id=fid, odds_snapshot_id=odds_id, model_snapshot_id=model_id, at=now
        )
        self._place_from(match.key, tp, fid, odds_id, model_id, replay=False)
        return "done"

    def late(self, job: Job) -> None:
        self._missed(job.match, job.time_point, "late")

    # --- placing (live and Replay share this) ---

    def _place_from(
        self,
        match_key: str,
        tp: TimePoint,
        fid: int,
        odds_id: int,
        model_id: int | None,
        *,
        replay: bool,
        only: set[str] | None = None,
    ) -> int:
        snap = self.store.odds_snapshot(odds_id)
        assert snap is not None
        model = self.store.model_snapshot(model_id) if model_id is not None else None
        quote, bookmaker, updated_at = self._quote(match_key, fid, snap, model)
        placed = 0
        for account, strategy in self._accounts(tp, only, replay=replay):
            if isinstance(strategy.selection, Accumulator):
                continue
            for choice in select(strategy, quote):
                if self._place(
                    account,
                    strategy,
                    choice,
                    match_key=match_key,
                    fid=fid,
                    tp=tp,
                    bookmaker=bookmaker,
                    price_age_s=_age(snap.fetched_at, updated_at),
                    model_id=model_id,
                    odds_id=odds_id,
                    placed_at=snap.fetched_at,
                    replay=replay,
                ):
                    placed += 1
        return placed

    def _quote(
        self, match_key: str, fid: int, snap: OddsSnapshotRow, model: ModelSnapshotRow | None
    ) -> tuple[Quote, str, datetime | None]:
        body = snap.body
        probs = model.probs if model is not None else {}
        nudge = model.nudge if model is not None else (1.0, 1.0)
        second = model.second_opinion if model is not None else {}
        if "live" in body:
            st = body["live"]
            return (
                Quote(
                    probs=probs,
                    prices=_answers(st["prices"]),
                    nudge=nudge,
                    in_play=InPlayState(st["minute"] or 0, st["home_goals"], st["away_goals"], st["red_card"]),
                ),
                LIVE_BOOKMAKER,
                None,
            )
        prices = body["prices"]
        t24 = self._pinnacle_t24(fid, snap)
        quote = Quote(
            probs=probs,
            prices=_answers(prices.get(str(XBET), [])),
            pinnacle_now=_answers(prices.get(str(PINNACLE), [])),
            pinnacle_t24=t24,
            second_opinion_picks=second,
            nudge=nudge,
        )
        return quote, "1xBet", snap.updated_at

    def _pinnacle_t24(self, fid: int, snap: OddsSnapshotRow) -> dict[Answer, float]:
        """Pinnacle at T-24h: only ever a snapshot fetched before this one (no hindsight)."""
        earlier = [s for s in self.store.odds_snapshots(fid, until=snap.fetched_at) if s.time_point is TimePoint.T24H]
        if not earlier:
            return {}
        return _answers(earlier[-1].body["prices"].get(str(PINNACLE), []))

    def _accounts(self, tp: TimePoint, only: set[str] | None, *, replay: bool) -> list[tuple[Account, Strategy]]:
        out = []
        for account in self.store.accounts():
            if account.bust_at is not None and not replay:
                continue
            if only is not None and account.strategy_id not in only:
                continue
            strategy = self.strategies.get(account.strategy_id)
            if strategy is not None and strategy.time_point is tp:
                out.append((account, strategy))
        return out

    def _place(
        self,
        account: Account,
        strategy: Strategy,
        choice: Choice,
        *,
        match_key: str,
        fid: int | None,
        tp: TimePoint,
        bookmaker: str,
        price_age_s: int | None,
        model_id: int | None,
        odds_id: int | None,
        placed_at: datetime,
        replay: bool,
        legs: tuple[Leg, ...] = (),
    ) -> bool:
        free = self.store.free_bankroll(account.id, replay=replay)
        amount = stake(
            strategy.stake_rule,
            free_bankroll=free,
            start=account.start,
            price=choice.price,
            prob=choice.prob if choice.prob is not None else 0.0,
            bust_rule=strategy.bust_rule,
        )
        if amount is None:
            if strategy.bust_rule == "stop" and not replay and is_bust(free, self.store.open_count(account.id)):
                self.store.mark_bust(account.id, at=placed_at)
            return False
        market, answer = choice.answer
        bet_id = self.store.place(
            Bet(
                account_id=account.id,
                match_key=match_key,
                fixture_id=fid,
                time_point=tp,
                market=market,
                answer=answer,
                price=choice.price,
                bookmaker=bookmaker,
                price_age_s=price_age_s,
                prob=choice.prob,
                edge=choice.edge,
                stake=amount,
                placed_at=placed_at,
                model_snapshot_id=model_id,
                odds_snapshot_id=odds_id,
                replay=replay,
                legs=legs,
            )
        )
        return bet_id is not None

    # --- Accumulators ---

    def place_accumulators(self, day: date, tp: TimePoint, *, replay: bool = False) -> int:
        """Once every Match of `day` has passed `tp`: each Accumulator account backs the day's `legs`
        highest-probability qualifying answers from different Matches, at each leg's own Time Point Price."""
        runs = [r for r in self.store.runs() if r.time_point is tp and _kickoff_day(r.match_key) == day]
        candidates: list[tuple[float, Leg, str]] = []
        for run in runs:
            if run.odds_snapshot_id is None or run.model_snapshot_id is None or run.fixture_id is None:
                continue
            snap = self.store.odds_snapshot(run.odds_snapshot_id)
            model = self.store.model_snapshot(run.model_snapshot_id)
            if snap is None or model is None or "prices" not in snap.body:
                continue
            prices = _answers(snap.body["prices"].get(str(XBET), []))
            for answer, prob in model.probs.items():
                price = prices.get(answer)
                if price is not None:
                    leg = Leg(run.match_key, run.fixture_id, answer[0], answer[1], price)
                    candidates.append((prob, leg, run.match_key))
        placed = 0
        for account, strategy in self._accounts(tp, None, replay=replay):
            rule = strategy.selection
            if not isinstance(rule, Accumulator):
                continue
            legs = _best_legs(candidates, rule)
            if legs is None:
                continue
            price = 1.0
            for leg in legs:
                price *= leg.price
            prob = 1.0
            for p, leg, _ in candidates:
                if leg in legs:
                    prob *= p
            choice = Choice(("accumulator", str(rule.legs)), round(price, 3), prob, prob * price - 1)
            if self._place(
                account,
                strategy,
                choice,
                match_key=f"acca|{day.isoformat()}",
                fid=None,
                tp=tp,
                bookmaker="1xBet",
                price_age_s=None,
                model_id=None,
                odds_id=None,
                placed_at=self.now(),
                replay=replay,
                legs=legs,
            ):
                placed += 1
        return placed

    # --- settlement ---

    def settle(self) -> int:
        """Settle every open bet whose Matches have finished; returns how many were settled.

        Days the API plan no longer serves are not asked for, and a day that fails doesn't hold up the others: those
        bets stay open."""
        now = self.now()
        open_bets = self.store.bets(status="open")
        days: set[date] = set()
        for bet in open_bets:
            for key in [leg.match_key for leg in bet.legs] or [bet.match_key]:
                kickoff = _kickoff(key)
                if kickoff is not None and kickoff + SETTLE_AFTER <= now:
                    days.add(kickoff.date())
        oldest = now.date() - timedelta(days=RESULTS_DAYS_BACK)
        if expired := sorted(day for day in days if day < oldest):
            log.warning("open bets too old to settle (results no longer served): %s", ", ".join(map(str, expired)))
        scores: dict[int, FinalScore] = {}
        for day in sorted(day for day in days if day >= oldest):
            try:
                got = self.odds.results(day)
            except SourceError as exc:
                log.warning("no results for %s: %s", day, exc)
                continue
            if got:
                scores.update(got)
        settled = 0
        for bet in open_bets:
            if bet.legs:
                settled += self._settle_accumulator(bet, scores, now)
            else:
                settled += self._settle_single(bet, scores, now)
        return settled

    def _settle_single(self, bet: Bet, scores: Mapping[int, FinalScore], now: datetime) -> int:
        final = scores.get(bet.fixture_id) if bet.fixture_id is not None else None
        if final is None:
            return 0
        outcome = settle_mod.outcome((bet.market, bet.answer), final.status, final.home90, final.away90)
        if outcome is None:
            return 0
        closing = self._closing_price(bet) if not bet.time_point.in_play else None
        self.store.settle(
            bet.id,  # type: ignore[arg-type]
            outcome,
            payout=settle_mod.payout(bet.stake, bet.price, outcome),
            settled_at=now,
            closing_price=closing,
        )
        return 1

    def _settle_accumulator(self, bet: Bet, scores: Mapping[int, FinalScore], now: datetime) -> int:
        legs: list[tuple[float, settle_mod.Outcome | None]] = []
        statuses: dict[int, str] = {}
        for i, leg in enumerate(bet.legs):
            final = scores.get(leg.fixture_id) if leg.fixture_id is not None else None
            outcome = (
                None
                if final is None
                else settle_mod.outcome((leg.market, leg.answer), final.status, final.home90, final.away90)
            )
            legs.append((leg.price, outcome))
            if outcome is not None:
                statuses[i] = outcome
        outcome, price = settle_mod.accumulator(legs)
        if outcome is None:
            return 0
        payout = settle_mod.payout(bet.stake, price, outcome)
        self.store.settle(
            bet.id,  # type: ignore[arg-type]
            outcome,
            payout=payout,
            settled_at=now,
            closing_price=None,
            leg_statuses=statuses,
        )
        return 1

    def _closing_price(self, bet: Bet) -> float | None:
        kickoff = _kickoff(bet.match_key)
        if bet.fixture_id is None or kickoff is None:
            return None
        snap = self.store.snapshot_at(bet.fixture_id, kickoff)
        if snap is None or "prices" not in snap.body:
            return None
        return _answers(snap.body["prices"].get(str(PINNACLE), [])).get((bet.market, bet.answer))

    # --- Replay ---

    def replay(self, strategy_ids: set[str], *, since: datetime | None = None) -> int:
        """Run the named Strategies over stored snapshots, in time order, as Replay bets."""
        placed = 0
        days: set[tuple[date, TimePoint]] = set()
        for run in self.store.runs(since=since):
            if run.odds_snapshot_id is None or run.fixture_id is None:
                continue
            placed += self._place_from(
                run.match_key,
                run.time_point,
                run.fixture_id,
                run.odds_snapshot_id,
                run.model_snapshot_id,
                replay=True,
                only=strategy_ids,
            )
            day = _kickoff_day(run.match_key)
            if day is not None and not run.time_point.in_play:
                days.add((day, run.time_point))
        return placed

    # --- helpers ---

    def _fixture_id(self, match: ScheduledMatch, priority: str) -> int | None:
        triple = (match.home, match.away, match.kickoff)
        return self.odds.fixture_ids(match.kickoff.date(), [triple], priority).get(triple)

    def _missed(
        self,
        match: ScheduledMatch,
        tp: TimePoint,
        reason: str,
        *,
        record_only: bool = False,
        detail: str | None = None,
    ) -> None:
        """A Match-level Missed row ends the Time Point; `record_only` notes a problem after the run was recorded."""
        del record_only  # both kinds are Match-level rows; tp_runs already marks a recorded run done
        self.store.missed(match.key, tp, reason, at=self.now(), detail=detail)


def _reached(tp: TimePoint, state: LiveState) -> bool:
    minute = state.minute or 0
    if tp is TimePoint.HT:
        return state.status == "HT"
    if tp is TimePoint.M60:
        return state.status == "2H" and minute >= 60
    return state.status == "2H" and minute >= 75


def _best_legs(candidates: list[tuple[float, Leg, str]], rule: Accumulator) -> tuple[Leg, ...] | None:
    chosen: list[Leg] = []
    used: set[str] = set()
    for prob, leg, key in sorted(candidates, key=lambda c: -c[0]):
        if prob < rule.min_prob or key in used:
            continue
        chosen.append(leg)
        used.add(key)
        if len(chosen) == rule.legs:
            return tuple(chosen)
    return None


def _snap_body(snap: Snapshot) -> dict[str, Any]:
    return {"prices": {str(b): [[m, a, p] for (m, a), p in prices.items()] for b, prices in snap.prices.items()}}


def _live_body(state: LiveState) -> dict[str, Any]:
    return {
        "live": {
            "status": state.status,
            "minute": state.minute,
            "home_goals": state.home_goals,
            "away_goals": state.away_goals,
            "red_card": state.red_card,
            "prices": [[m, a, p] for (m, a), p in state.prices.items()],
        }
    }


def _answers(rows: list) -> dict[Answer, float | None]:
    return {(m, a): p for m, a, p in rows}


def _age(fetched_at: datetime, updated_at: datetime | None) -> int | None:
    return None if updated_at is None else max(0, int((fetched_at - updated_at).total_seconds()))


def _kickoff(match_key: str) -> datetime | None:
    try:
        return datetime.fromisoformat(match_key.rsplit("|", 1)[1])
    except (IndexError, ValueError):
        return None


def _kickoff_day(match_key: str) -> date | None:
    kickoff = _kickoff(match_key)
    return None if kickoff is None else kickoff.date()


def group_by_day(matches: Sequence[ScheduledMatch]) -> dict[date, list[ScheduledMatch]]:
    out: dict[date, list[ScheduledMatch]] = defaultdict(list)
    for m in matches:
        out[m.kickoff.date()].append(m)
    return out
