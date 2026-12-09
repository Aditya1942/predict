import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from predict.schema import MatchResultMarket, Prediction, TotalGoalsMarket

SAMPLE = Path(__file__).parent / "fixtures" / "prediction-v1.json"


@pytest.fixture
def sample() -> dict:
    return json.loads(SAMPLE.read_text())


def test_sample_round_trips_unchanged(sample):
    doc = Prediction.model_validate(sample)
    assert json.loads(doc.model_dump_json()) == sample


def test_markets_parse_by_kind(sample):
    doc = Prediction.model_validate(sample)
    assert isinstance(doc.markets[0], MatchResultMarket)
    assert [type(m) for m in doc.markets[1:]] == [TotalGoalsMarket, TotalGoalsMarket]
    assert [m.line for m in doc.markets[1:]] == [1.5, 2.5]


def test_in_play_match_carries_score_and_minute(sample):
    sample["match"] |= {"status": "in_play", "score": {"home": 2, "away": 0}, "minute": 61}
    doc = Prediction.model_validate(sample)
    assert doc.match.score.home == 2 and doc.match.minute == 61
    assert json.loads(doc.model_dump_json()) == sample


def test_skipped_second_opinion(sample):
    sample["second_opinion"] = {
        "source": "api_football",
        "status": "skipped",
        "markets": [],
        "advice": None,
        "raw": None,
    }
    doc = Prediction.model_validate(sample)
    assert json.loads(doc.model_dump_json()) == sample


def test_null_conclusion_and_no_news(sample):
    sample["conclusion"] = None
    sample["team_news"] = {"lineups": {"status": "not_out", "expected_at": None}, "factors": []}
    sample["key_stats"]["home"] |= {"xg_for_last6": None, "xg_against_last6": None, "league_strength": None}
    doc = Prediction.model_validate(sample)
    assert json.loads(doc.model_dump_json()) == sample


@pytest.mark.parametrize(
    "path, value",
    [
        (("schema_version",), 2),
        (("markets", 0, "probabilities", "home"), 1.2),
        (("markets", 0, "pick"), "over"),
        (("markets", 1, "pick"), "home"),
        (("match", "status"), "finished"),
        (("team_news", "factors", 0, "misses_match"), "maybe"),
        (("team_news", "factors", 0, "level"), "high"),
    ],
)
def test_rejects_invalid_values(sample, path, value):
    target = sample
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(ValidationError):
        Prediction.model_validate(sample)


def test_rejects_unknown_fields(sample):
    sample["match"]["venue"] = "Emirates"
    with pytest.raises(ValidationError):
        Prediction.model_validate(sample)
