from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from predict.find import Match, Team
from predict.http import SourceError
from predict.paper.engine import Engine
from predict.paper.model import ModelDeps
from predict.paper.odds import FinalScore, LiveState, Snapshot
from predict.paper.schedule import Job, ScheduledMatch
from predict.paper.store import PaperStore, match_key
from predict.paper.strategy import (
    HEADLINE,
    MARKETS,
    TOTAL_2_5,
    EdgeMin,
    FlatPct,
    LateUnder,
    Strategy,
    TimePoint,
)
from predict.schema import (
    MatchResultMarket,
    OverUnderProbabilities,
    Prediction,
    ResultProbabilities,
    TotalGoalsMarket,
)
from predict.stats import Strengths, TeamStrength

SAMPLE = Path(__file__).parent.parent / "fixtures" / "prediction-v1.json"
KO = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
H2 = HEADLINE[1]  # Edge ≥ 10%, all Markets, T-60m, flat 2%
H3 = HEADLINE[2]  # Threshold 80%, Match Result, T-60m
H10 = HEADLINE[9]  # Accumulator 3 × 80%, T-60m, flat 1%
LATE_UNDER = Strategy((TOTAL_2_5,), LateUnder(1, 0.05), TimePoint.M75, None, "best", FlatPct(0.02), "stop")
EDGE_T3 = Strategy(MARKETS, EdgeMin(0.0), TimePoint.T3H, None, "best", FlatPct(0.02), "stop")

MR_H, MR_D, MR_A = ("match_result", "home"), ("match_result", "draw"), ("match_result", "away")
O15, U15 = ("total_goals_1_5", "over"), ("total_goals_1_5", "under")
O25, U25 = ("total_goals_2_5", "over"), ("total_goals_2_5", "under")
# 1xBet: only Home has an Edge ≥ 10% against the sample Prediction (0.47 × 2.40 − 1 = 0.128)
XBET = {MR_H: 2.40, MR_D: 3.50, MR_A: 3.00, O15: 1.25, U15: 4.00, O25: 1.85, U25: 2.00}
PINNACLE = {MR_H: 2.20, MR_D: 3.60, MR_A: 3.20, O15: 1.27, U15: 3.90, O25: 1.90, U25: 1.95}


def _team(attack, defence):
    return TeamStrength(attack=attack, defence=defence, xg_for_last6=None, xg_against_last6=None, league_strength=None)


STRENGTHS = Strengths(
    home=_team(1.4, 0.9), away=_team(1.1, 1.0), home_advantage=1.1, rho=-0.08, data_as_of={"PL": date(2026, 12, 1)}
)


def _doc(home=0.47, draw=0.26, away=0.27, o15=0.76, o25=0.52, pid=42) -> Prediction:
    doc = Prediction.model_validate_json(SAMPLE.read_text())
    markets = [
        MatchResultMarket(
            market="match_result", probabilities=ResultProbabilities(home=home, draw=draw, away=away), pick="home"
        ),
        TotalGoalsMarket(
            market="total_goals", line=1.5, probabilities=OverUnderProbabilities(over=o15, under=1 - o15), pick="over"
        ),
        TotalGoalsMarket(
            market="total_goals", line=2.5, probabilities=OverUnderProbabilities(over=o25, under=1 - o25), pick="over"
        ),
    ]
    return doc.model_copy(update={"markets": markets, "id": pid})


class FakeOdds:
    def __init__(self, now):
        self.now = now
        self.ids: dict[tuple[str, str, datetime], int] = {}
        self.xbet = dict(XBET)
        self.pinnacle = dict(PINNACLE)
        self.refuse = False
        self.live_states: dict[int, LiveState] = {}
        self.finals: dict[int, FinalScore] = {}
        self.results_asked: list[date] = []
        self.failing_days: set[date] = set()

    def fixture_ids(self, day, matches, priority):
        return {m: self.ids[m] for m in matches if m in self.ids}

    def prematch(self, fixture_id, priority):
        if self.refuse:
            return None
        now = self.now()
        return Snapshot(fixture_id, now, now - timedelta(minutes=30), {11: dict(self.xbet), 4: dict(self.pinnacle)})

    def live(self):
        return None if self.refuse else dict(self.live_states)

    def results(self, day):
        self.results_asked.append(day)
        if day in self.failing_days:
            raise SourceError("api-football", "API error")
        return dict(self.finals)


class World:
    def __init__(self, db, strategies):
        self.clock = [KO - timedelta(minutes=60)]
        self.store = PaperStore(db)
        self.store.seed(strategies, now=self.clock[0] - timedelta(days=1))
        self.odds = FakeOdds(lambda: self.clock[0])
        self.docs: dict[str, Prediction] = {}
        self.engine = Engine(
            store=self.store,
            odds=self.odds,
            model=ModelDeps(
                find_match=self._find,
                team_strengths=lambda match, now: STRENGTHS,
                full_prediction=lambda text, now, day: self.docs.get(text, _doc()),
            ),
            strategies={s.id: s for s in strategies},
            now=lambda: self.clock[0],
        )

    def _find(self, text, now, day):
        home, away = text.split(" v ")
        return Match(
            competition="PL", home=Team(1, home, home), away=Team(2, away, away), kickoff=KO, status="scheduled"
        )

    def match(self, home="Arsenal FC", away="Chelsea FC", fid=100, kickoff=KO) -> ScheduledMatch:
        self.odds.ids[(home, away, kickoff)] = fid
        return ScheduledMatch(match_key("PL", home, away, kickoff), "PL", home, away, kickoff)

    def at(self, t: datetime) -> None:
        self.clock[0] = t

    def account(self, strategy: Strategy):
        return next(a for a in self.store.accounts() if a.strategy_id == strategy.id)


def test_t60_bets_the_edge_then_settles_with_closing_price(tmp_path, db):
    w = World(db, [H2, H3])
    m = w.match()
    w.engine.run_pre_match(m, TimePoint.T60M)
    [bet] = w.store.bets()
    assert (bet.account_id, bet.market, bet.answer) == (w.account(H2).id, "match_result", "home")
    assert (bet.price, bet.stake, bet.bookmaker, bet.price_age_s) == (2.40, 200, "1xBet", 1800)
    assert round(bet.edge, 3) == 0.128
    assert (m.key, TimePoint.T60M) in w.store.done()

    w.odds.finals = {100: FinalScore(100, "FT", 2, 1)}
    w.at(KO + timedelta(hours=1))
    assert w.engine.settle() == 0  # too early: not yet kick-off + 2h30
    w.at(KO + timedelta(hours=3))
    assert w.engine.settle() == 1
    [bet] = w.store.bets()
    assert (bet.status, bet.payout, bet.closing_price) == ("won", 480, 2.20)
    assert w.store.bankroll(w.account(H2).id) == 10_280


def _two_days_of_bets(db, gap: timedelta) -> World:
    """One open bet on a Match at KO (fixture 100), one `gap` later (200); the clock is 3h after the second."""
    w = World(db, [H2])
    w.engine.run_pre_match(w.match(), TimePoint.T60M)
    w.at(KO + gap - timedelta(minutes=60))
    w.engine.run_pre_match(w.match("Everton FC", "Fulham FC", 200, KO + gap), TimePoint.T60M)
    w.odds.finals = {200: FinalScore(200, "FT", 2, 1)}
    w.at(KO + gap + timedelta(hours=3))
    return w


def test_settle_never_asks_for_days_the_plan_no_longer_serves(db):
    w = _two_days_of_bets(db, timedelta(days=2))
    assert w.engine.settle() == 1
    assert w.odds.results_asked == [(KO + timedelta(days=2)).date()]
    assert {b.fixture_id: b.status for b in w.store.bets()} == {100: "open", 200: "won"}


def test_settle_goes_on_when_one_day_fails(db):
    w = _two_days_of_bets(db, timedelta(days=1))
    w.odds.failing_days = {KO.date()}
    assert w.engine.settle() == 1
    assert w.odds.results_asked == [KO.date(), (KO + timedelta(days=1)).date()]
    assert {b.fixture_id: b.status for b in w.store.bets()} == {100: "open", 200: "won"}


def test_rerunning_a_time_point_places_nothing_twice(tmp_path, db):
    w = World(db, [H2])
    m = w.match()
    w.engine.run_pre_match(m, TimePoint.T60M)
    w.engine.run_pre_match(m, TimePoint.T60M)
    assert len(w.store.bets()) == 1


def test_unmapped_fixture_and_quota_are_missed(tmp_path, db):
    w = World(db, [H2])
    unmapped = ScheduledMatch("PL|X|Y|z", "PL", "X", "Y", KO)
    w.engine.run_pre_match(unmapped, TimePoint.T60M)
    w.odds.refuse = True
    m = w.match()
    w.engine.run_pre_match(m, TimePoint.T60M)
    assert [(r.match_key, r.reason) for r in w.store.missed_rows()] == [("PL|X|Y|z", "no_fixture"), (m.key, "quota")]
    assert {("PL|X|Y|z", TimePoint.T60M), (m.key, TimePoint.T60M)} <= w.store.done()
    assert w.store.bets() == []


def test_stats_only_time_point_saves_a_model_snapshot_not_a_prediction(tmp_path, db):
    w = World(db, [EDGE_T3])
    w.at(KO - timedelta(hours=3))
    m = w.match()
    w.engine.run_pre_match(m, TimePoint.T3H)
    snapshot = w.store.model(m.key, TimePoint.T3H)
    assert snapshot.prediction_id is None and snapshot.nudge == (1.0, 1.0)
    assert len(snapshot.probs) == 7


def _job(m, tp):
    return Job(m, tp, m.kickoff, late=False)


def test_in_play_waits_for_the_minute_then_bets_late_under(tmp_path, db):
    w = World(db, [LATE_UNDER])
    m = w.match()
    live_prices = {U25: 1.30, O25: 3.40}
    w.at(KO + timedelta(minutes=93))
    w.odds.live_states = {100: LiveState(100, "2H", 70, 0, 1, False, live_prices)}
    assert w.engine.run_in_play([_job(m, TimePoint.M75)]) == {(m.key, TimePoint.M75): "retry"}
    assert w.store.bets() == []
    w.odds.live_states = {100: LiveState(100, "2H", 76, 0, 1, False, live_prices)}
    assert w.engine.run_in_play([_job(m, TimePoint.M75)]) == {(m.key, TimePoint.M75): "done"}
    [bet] = w.store.bets()
    assert (bet.market, bet.answer, bet.price, bet.bookmaker) == ("total_goals_2_5", "under", 1.30, "API-Football live")
    assert bet.prob > 0.85


def test_red_card_and_suspended_price_place_nothing(tmp_path, db):
    w = World(db, [LATE_UNDER])
    m, other = w.match(), w.match("Spurs", "Fulham", fid=101)
    w.at(KO + timedelta(minutes=93))
    w.odds.live_states = {
        100: LiveState(100, "2H", 76, 0, 0, True, {U25: 1.30}),
        101: LiveState(101, "2H", 76, 0, 0, False, {U25: None}),
    }
    w.engine.run_in_play([_job(m, TimePoint.M75), _job(other, TimePoint.M75)])
    assert w.store.bets() == []
    assert [(r.match_key, r.reason) for r in w.store.missed_rows()] == [(m.key, "red_card")]


def test_replay_of_a_new_strategy_matches_live_and_keeps_bankrolls_apart(tmp_path, db):
    w = World(db, [H2])
    m = w.match()
    w.engine.run_pre_match(m, TimePoint.T60M)
    newcomer = Strategy(MARKETS, EdgeMin(0.05), TimePoint.T60M, None, "all", FlatPct(0.01), "stop")
    w.store.seed([newcomer], now=KO)
    w.engine.strategies[newcomer.id] = newcomer
    assert w.engine.replay({newcomer.id}) == 1
    [bet] = [b for b in w.store.bets() if b.replay]
    assert (bet.answer, bet.stake, bet.price) == ("home", 100, 2.40)
    assert w.store.free_bankroll(w.account(newcomer).id) == 10_000
    assert w.store.free_bankroll(w.account(newcomer).id, replay=True) == 9_900


def test_accumulator_backs_three_matches_and_settles_with_a_void_leg(tmp_path, db):
    w = World(db, [H10])
    teams = [("A", "B", 1), ("C", "D", 2), ("E", "F", 3), ("G", "H", 4)]
    for (home, away, fid), p in zip(teams, (0.85, 0.90, 0.82, 0.70), strict=True):
        w.docs[f"{home} v {away}"] = _doc(home=p, draw=(1 - p) / 2, away=(1 - p) / 2, o15=0.5, o25=0.3)
        w.engine.run_pre_match(w.match(home, away, fid), TimePoint.T60M)
    assert w.engine.place_accumulators(KO.date(), TimePoint.T60M) == 1
    [acca] = w.store.bets()
    assert [leg.fixture_id for leg in acca.legs] == [2, 1, 3]  # highest probability first; 0.70 left out
    assert acca.price == round(2.40**3, 3) and acca.stake == 100
    w.odds.finals = {1: FinalScore(1, "FT", 1, 0), 2: FinalScore(2, "PST", None, None), 3: FinalScore(3, "AET", 2, 1)}
    w.at(KO + timedelta(hours=3))
    assert w.engine.settle() == 1
    [acca] = w.store.bets()
    assert (acca.status, acca.payout) == ("won", 576)  # void leg drops out: 100 × 2.40 × 2.40
    assert [leg.status for leg in acca.legs] == ["void", "won", "won"]
