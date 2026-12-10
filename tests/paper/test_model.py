from datetime import UTC, date, datetime
from pathlib import Path

from predict.find import Match, Team
from predict.paper.model import ModelDeps, from_prediction, in_play, pre_match
from predict.paper.select import InPlayState
from predict.schema import Prediction
from predict.stats import Strengths, TeamStrength

SAMPLE = Path(__file__).parent.parent / "fixtures" / "prediction-v1.json"
NOW = datetime(2026, 12, 12, 13, 0, tzinfo=UTC)
KICKOFF = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)


def _team(attack, defence):
    return TeamStrength(attack=attack, defence=defence, xg_for_last6=None, xg_against_last6=None, league_strength=None)


STRENGTHS = Strengths(
    home=_team(1.4, 0.9), away=_team(1.1, 1.0), home_advantage=1.1, rho=-0.08, data_as_of={"PL": date(2026, 12, 1)}
)


def _deps(calls):
    def find_match(text, now, day):
        calls.append((text, day))
        return Match(
            competition="PL",
            home=Team(1, "Arsenal FC", "Arsenal"),
            away=Team(2, "Chelsea FC", "Chelsea"),
            kickoff=KICKOFF,
            status="scheduled",
        )

    return ModelDeps(find_match=find_match, team_strengths=lambda match, now: STRENGTHS, full_prediction=None)


def test_from_prediction_takes_markets_nudge_and_second_opinion_picks():
    doc = Prediction.model_validate_json(SAMPLE.read_text())
    result = from_prediction(doc)
    assert result.probs[("match_result", "home")] == 0.47
    assert result.probs[("total_goals_2_5", "under")] == 0.48
    assert result.nudge == (0.95, 0.975)
    # Second Opinion Match Result is a 0.45/0.45 tie: no pick; 1.5 says over; 2.5 names nothing
    assert result.second_opinion == {"total_goals_1_5": "over"}
    assert result.prediction_id == 42


def test_pre_match_is_stats_only_for_the_named_match():
    calls = []
    result = pre_match(_deps(calls), "Arsenal FC", "Chelsea FC", KICKOFF, NOW)
    assert calls == [("Arsenal FC v Chelsea FC", date(2026, 12, 12))]
    assert result.nudge == (1.0, 1.0) and result.prediction_id is None
    assert len(result.probs) == 7
    mr = sum(result.probs[("match_result", a)] for a in ("home", "draw", "away"))
    assert abs(mr - 1) < 0.01


def test_in_play_counts_the_score_and_time_left():
    result = in_play(_deps([]), "Arsenal FC", "Chelsea FC", KICKOFF, NOW, InPlayState(90, 2, 1), nudge=(0.9, 1.1))
    assert result.probs[("match_result", "home")] == 1.0
    assert result.probs[("total_goals_2_5", "over")] == 1.0
    assert result.nudge == (0.9, 1.1)
