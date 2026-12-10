from datetime import UTC, date, datetime

import pytest

from predict.claude import ClaudeFailed
from predict.errors import Stop
from predict.find import Match, MatchNotFound, Team
from predict.goals import Nudge
from predict.prediction import Steps, run_prediction
from predict.schema import (
    Factor,
    Lineups,
    Prediction,
    ResultProbabilities,
    SecondOpinion,
    SecondOpinionMatchResult,
    TeamNews,
    Warning,
)
from predict.second_opinion import SecondOpinionResult
from predict.stats import Strengths, TeamStrength
from predict.team_news import TeamNewsResult

NOW = datetime(2026, 12, 9, 14, 0, tzinfo=UTC)
KICKOFF = datetime(2026, 12, 10, 20, 0, tzinfo=UTC)

MATCH = Match(
    competition="PL",
    home=Team(57, "Arsenal FC", "Arsenal", "ARS"),
    away=Team(61, "Chelsea FC", "Chelsea", "CHE"),
    kickoff=KICKOFF,
    status="scheduled",
    football_data_org_id=551234,
)
STRENGTHS = Strengths(
    home=TeamStrength(1.4, 0.8, 1.9, 0.8, None),
    away=TeamStrength(1.2, 0.9, 1.5, 1.1, None),
    home_advantage=1.2,
    rho=-0.05,
    data_as_of={"PL": date(2026, 12, 8)},
    warnings=(Warning(source="stats", message="stale fit"),),
)
FACTOR = Factor(
    team="home",
    kind="absence",
    player="Bukayo Saka",
    summary="Saka is out.",
    misses_match="yes",
    matches_missed_of_last_6=1,
    sources=["https://bbc.co.uk/x"],
    scores=None,
    p_start=None,
    affects="attack",
    direction="down",
    level="clear",
)
NEWS = TeamNewsResult(
    news=TeamNews(lineups=Lineups(status="not_out", expected_at=None), factors=[FACTOR]),
    nudge=Nudge(home=0.9, away=1.0),
    scorer_model="kev-4b",
)
OPINION = SecondOpinionResult(
    opinion=SecondOpinion(
        source="api_football",
        status="ok",
        markets=[
            SecondOpinionMatchResult(
                market="match_result", probabilities=ResultProbabilities(home=0.45, draw=0.45, away=0.1)
            )
        ],
        advice="Arsenal or draw",
        raw={"advice": "Arsenal or draw"},
    ),
    api_football_id=1635610,
)


class Recorder:
    def __init__(self, **overrides):
        self.calls: list[str] = []
        self.saved: list[Prediction] = []
        self.conclusion_doc: Prediction | None = None
        self.overrides = overrides

    def _get(self, name, default):
        value = self.overrides.get(name, default)
        if isinstance(value, Exception):
            raise value
        return value

    def steps(self) -> Steps:
        def find_match(text, now, date, choose):
            self.calls.append("find")
            return self._get("find", MATCH)

        def team_strengths(match, as_of):
            self.calls.append("stats")
            return self._get("stats", STRENGTHS)

        def team_news(match, now):
            self.calls.append("news")
            return self._get("news", NEWS)

        def second_opinion(match, now):
            self.calls.append("second_opinion")
            return self._get("second_opinion", OPINION)

        def conclusion(doc):
            self.calls.append("conclusion")
            self.conclusion_doc = doc
            return self._get("conclusion", "Arsenal edge it.")

        def save(doc):
            self.calls.append("save")
            saved = doc.model_copy(update={"id": 7})
            self.saved.append(saved)
            return saved

        return Steps(
            find_match=find_match,
            team_strengths=team_strengths,
            team_news=team_news,
            second_opinion=second_opinion,
            conclusion=conclusion,
            save=save,
            claude_model="sonnet",
        )


def test_full_run_builds_saves_and_returns_the_document():
    r = Recorder()
    doc = run_prediction(r.steps(), "Arsenal v Chelsea", NOW)
    assert r.calls == ["find", "stats", "news", "second_opinion", "conclusion", "save"]
    assert doc.id == 7 and r.saved == [doc]
    assert doc.made_at == NOW
    assert doc.match.competition == "premier_league" and doc.match.competition_name == "Premier League"
    assert doc.match.home == "Arsenal FC" and doc.match.source_ids.api_football == 1635610
    assert doc.match.source_ids.football_data_org == 551234
    assert [m.market for m in doc.markets] == ["match_result", "total_goals", "total_goals"]
    assert doc.projected_goals.team_news_multiplier.home == 0.9
    assert doc.projected_goals.final.home == pytest.approx(doc.projected_goals.stats.home * 0.9)
    assert doc.team_news.factors == [FACTOR]
    assert doc.second_opinion.status == "ok"
    assert doc.key_stats.home.attack == 1.4
    assert doc.conclusion == "Arsenal edge it."
    assert r.conclusion_doc.conclusion is None and r.conclusion_doc.markets == doc.markets
    assert Warning(source="stats", message="stale fit") in doc.warnings
    assert doc.versions.claude_model == "sonnet" and doc.versions.scorer_model == "kev-4b"
    assert doc.versions.data_as_of == {"PL": date(2026, 12, 8)}
    Prediction.model_validate_json(doc.model_dump_json())


def test_stop_saves_nothing():
    r = Recorder(find=MatchNotFound("no Match for 'x'"))
    with pytest.raises(Stop):
        run_prediction(r.steps(), "x", NOW)
    assert r.saved == []


def test_stats_stop_saves_nothing():
    class Cold(Stop): ...

    r = Recorder(stats=Cold("cold cache"))
    with pytest.raises(Cold):
        run_prediction(r.steps(), "Arsenal", NOW)
    assert "save" not in r.calls


def test_no_news_skips_team_news_with_a_warning():
    r = Recorder()
    doc = run_prediction(r.steps(), "Arsenal", NOW, no_news=True)
    assert "news" not in r.calls
    assert doc.team_news.factors == []
    assert doc.projected_goals.team_news_multiplier.home == 1.0
    assert doc.versions.scorer_model is None
    assert any(w.source == "team_news" for w in doc.warnings)
    assert doc.conclusion is not None


def test_conclusion_failure_is_null_plus_warning_and_still_saved():
    r = Recorder(conclusion=ClaudeFailed("Claude run failed: boom"))
    doc = run_prediction(r.steps(), "Arsenal", NOW)
    assert doc.conclusion is None
    assert Warning(source="conclusion", message="Claude run failed: boom") in doc.warnings
    assert r.saved


def test_in_play_conditions_on_score():
    live = Match(**{**MATCH.__dict__, "status": "in_play", "score": (2, 0), "minute": 60})
    doc = run_prediction(Recorder(find=live).steps(), "Arsenal", NOW)
    assert doc.match.status == "in_play" and doc.match.score.home == 2 and doc.match.minute == 60
    over_15 = doc.markets[1]
    assert over_15.probabilities.over == pytest.approx(1.0)


def test_match_and_module_warnings_are_collected_in_order():
    fallback = Match(**{**MATCH.__dict__, "warnings": (Warning(source="find", message="via web"),)})
    news = TeamNewsResult(
        news=NEWS.news, nudge=Nudge(), scorer_model=None, warnings=(Warning(source="team_news", message="Kev down"),)
    )
    doc = run_prediction(Recorder(find=fallback, news=news).steps(), "Arsenal", NOW)
    assert [w.source for w in doc.warnings] == ["find", "stats", "team_news"]


def test_on_step_reports_each_step_in_order_and_doc_has_scorelines():
    seen: list[str] = []
    doc = run_prediction(Recorder().steps(), "Arsenal v Chelsea", NOW, on_step=seen.append)
    assert seen == ["find", "team_strength", "team_news", "second_opinion", "conclusion", "saved"]
    assert doc.schema_version == 2
    assert doc.scorelines is not None and doc.scorelines.rho == STRENGTHS.rho
    assert sum(map(sum, doc.scorelines.grid)) == pytest.approx(1.0)


def test_on_step_still_reports_skipped_team_news_and_stops_at_a_stop():
    seen: list[str] = []
    run_prediction(Recorder().steps(), "Arsenal v Chelsea", NOW, no_news=True, on_step=seen.append)
    assert "team_news" in seen
    seen.clear()
    with pytest.raises(Stop):
        run_prediction(Recorder(stats=Stop("down")).steps(), "x", NOW, on_step=seen.append)
    assert seen == ["find"]
