import copy
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from predict.claude import ClaudeFailed, ClaudeResult, FakeClaude
from predict.find import Match, Team
from predict.goals import Nudge
from predict.schema import TeamNews
from predict.team_news import FakeKev, HttpKev, KevFailed, NoulQuestion, ScoreQuestion, team_news

FIXTURES = Path(__file__).parent / "fixtures"
RESEARCH = json.loads((FIXTURES / "team_news" / "research-arsenal-chelsea.json").read_text())
KEV_REQUEST = json.loads((FIXTURES / "kev" / "systemone-request.json").read_text())
KEV_RESPONSE = json.loads((FIXTURES / "kev" / "systemone-response.json").read_text())

KICKOFF = datetime(2026, 12, 13, 17, 30, tzinfo=UTC)
NOW = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)  # the capture's dossier was made at this time
MATCH = Match(
    competition="PL",
    home=Team(57, "Arsenal FC", "Arsenal", "ARS"),
    away=Team(61, "Chelsea FC", "Chelsea", "CHE"),
    kickoff=KICKOFF,
    status="scheduled",
)
OBSCURA_TOOLS = {
    f"mcp__obscura__browser_{n}"
    for n in ("navigate", "markdown", "extract", "links", "scroll", "wait_for_text", "click", "back")
}


def research(home=(), away=(), home_confirmed=False, away_confirmed=False) -> ClaudeResult:
    return ClaudeResult(
        text="",
        structured={
            "home": {"lineup_confirmed": home_confirmed, "factors": list(home)},
            "away": {"lineup_confirmed": away_confirmed, "factors": list(away)},
        },
    )


def factor(kind="absence", player="Bukayo Saka", misses="yes", summary="Saka is out.", **changes) -> dict:
    base = {
        "kind": kind,
        "player": player,
        "summary": summary,
        "misses_match": misses,
        "matches_missed_of_last_6": 0,
        "in_starting_xi": None,
        "sources": ["https://www.bbc.co.uk/sport/football/arsenal"],
    }
    return base | changes


@pytest.fixture
def no_obscura(monkeypatch):
    monkeypatch.setenv("PATH", "")


@pytest.fixture
def obscura_bin(tmp_path) -> str:
    path = tmp_path / "bin" / "obscura"
    path.parent.mkdir()
    path.write_text("#!/bin/sh\n")
    path.chmod(0o755)
    return str(path)


def run(claude, kev, cache_dir, *, now=NOW, fresh=False, obscura_path="", match=MATCH):
    return team_news(match, now, claude=claude, kev=kev, cache_dir=cache_dir, fresh=fresh, obscura_path=obscura_path)


# --- Kev wire format, against the captured kev-serve.sh exchange -----------------------------------------------------


def kev_transport(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_one_kev_request_scores_every_factor_in_the_captured_wire_format(tmp_path, no_obscura):
    """The captured request was built by this module from the research fixture, so the exact body is the contract."""
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=KEV_RESPONSE)

    kev = HttpKev("http://127.0.0.1:8009/", kev_transport(handler))
    result = run(FakeClaude([ClaudeResult("", structured=copy.deepcopy(RESEARCH))]), kev, tmp_path)

    assert len(requests) == 1
    assert str(requests[0].url) == "http://127.0.0.1:8009/v1/systemone"
    assert json.loads(requests[0].content) == KEV_REQUEST
    assert result.kev_model == "kev-latest"

    saka = result.news.factors[0]
    probabilities = KEV_RESPONSE["answers"]["home0_attack"]["probabilities"]
    assert saka.kev.attack.model_dump() == pytest.approx(
        {name: probabilities[str(i)] for i, name in enumerate(("no", "small", "clear", "major"))}, abs=1e-3
    )
    saliba = result.news.factors[1]
    assert saliba.p_start == pytest.approx(KEV_RESPONSE["answers"]["home1_starts"]["noul"])


def test_kev_answer_probabilities_are_renormalised_and_missing_levels_are_zero():
    response = {"model": "kev-latest", "answers": {"q": {"type": "score", "probabilities": {"0": 0.2, "2": 0.2}}}}
    kev = HttpKev("http://kev", kev_transport(lambda r: httpx.Response(200, json=response)))
    answers = kev.ask({}, {"q": ScoreQuestion("How much?", ("a", "b", "c", "d"))})
    assert answers.scores["q"] == pytest.approx((0.5, 0.0, 0.5, 0.0))


def test_kev_noul_wire_format():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"model": "kev-latest", "answers": {"s": {"type": "noul", "noul": 0.3}}})

    answers = HttpKev("http://kev", kev_transport(handler)).ask({"x": 1}, {"s": NoulQuestion("Will X start?")})
    assert seen["body"] == {
        "state": {"x": 1},
        "model": "kev-latest",
        "questions": {"s": {"type": "noul", "instructions": "Will X start?"}},
    }
    assert answers.nouls == {"s": 0.3}


@pytest.mark.parametrize(
    ("handler", "message"),
    [
        (lambda r: (_ for _ in ()).throw(httpx.ConnectError("refused")), "start it with scripts/kev-serve.sh"),
        (lambda r: (_ for _ in ()).throw(httpx.ReadTimeout("slow")), "Kev request failed"),
        (lambda r: httpx.Response(422, json={"detail": []}), "HTTP 422"),
        (lambda r: httpx.Response(200, json={"model": "kev-latest", "answers": {}}), "no score answer for q"),
        (lambda r: httpx.Response(200, text="not json"), "could not be read"),
    ],
)
def test_kev_failures_raise_kev_failed(handler, message):
    kev = HttpKev("http://kev", kev_transport(handler))
    with pytest.raises(KevFailed, match=message):
        kev.ask({}, {"q": ScoreQuestion("How much?", ("a", "b", "c", "d"))})


# --- research prompt, tools and Obscura ------------------------------------------------------------------------------


def test_prompt_names_the_match_rules_and_sources(tmp_path, no_obscura):
    claude = FakeClaude([research()])
    run(claude, FakeKev(), tmp_path)
    prompt = claude.calls[0]["prompt"]
    for text in ("Arsenal FC (home) v Chelsea FC (away)", "Premier League", "2026-12-13 at 17:30 UTC"):
        assert text in prompt
    assert "at most 4 web searches per team" in prompt
    assert "at most 6 News Factors per team" in prompt
    assert "Never use FotMob (fotmob.com) or SofaScore (sofascore.com)" in prompt
    for source in ("club sites", "BBC Sport", "ESPN", "Sky Sports", "press conferences"):
        assert source in prompt
    assert "FPL" not in prompt and "Fantasy" not in prompt
    assert claude.calls[0]["output_schema"] is not None


def test_without_obscura_research_uses_websearch_and_webfetch_with_a_one_line_note(tmp_path, no_obscura):
    claude = FakeClaude([research()])
    result = run(claude, FakeKev(), tmp_path)
    assert claude.calls[0]["tools"] == ["WebSearch", "WebFetch"]
    assert not claude.calls[0]["mcp_servers"]
    assert "Obscura" not in claude.calls[0]["prompt"]
    [note] = result.warnings
    assert "obscura is not on PATH" in note.message and "\n" not in note.message


def test_obscura_on_path_runs_as_a_read_only_stdio_mcp_server(tmp_path, obscura_bin, monkeypatch):
    monkeypatch.setenv("PATH", os.path.dirname(obscura_bin))
    claude = FakeClaude([research()])
    result = run(claude, FakeKev(), tmp_path)
    call = claude.calls[0]
    assert call["mcp_servers"] == {"obscura": {"type": "stdio", "command": obscura_bin, "args": ["mcp"]}}
    assert set(call["tools"]) == {"WebSearch", "WebFetch"} | OBSCURA_TOOLS
    assert "Obscura" in call["prompt"]
    assert result.warnings == ()


def test_obscura_path_setting_wins_over_path(tmp_path, obscura_bin, no_obscura):
    claude = FakeClaude([research()])
    run(claude, FakeKev(), tmp_path, obscura_path=obscura_bin)
    assert claude.calls[0]["mcp_servers"]["obscura"]["command"] == obscura_bin


def test_obscura_path_that_is_not_executable_falls_back_with_a_note(tmp_path, no_obscura):
    claude = FakeClaude([research()])
    result = run(claude, FakeKev(), tmp_path, obscura_path=str(tmp_path / "missing"))
    assert claude.calls[0]["tools"] == ["WebSearch", "WebFetch"]
    assert "is not executable" in result.warnings[0].message


# --- dossier cleaning ------------------------------------------------------------------------------------------------


def test_factors_need_a_url_that_is_not_fotmob_or_sofascore(tmp_path, no_obscura):
    home = [
        factor(player="No Source", sources=[]),
        factor(player="Only FotMob", sources=["https://www.fotmob.com/players/1/x"]),
        factor(player="Only SofaScore", sources=["https://sofascore.com/player/x/1"]),
        factor(player="Not a URL", sources=["BBC Sport"]),
        factor(player="Mixed", sources=["https://www.fotmob.com/x", "https://www.arsenal.com/news/x"]),
    ]
    result = run(FakeClaude([research(home=home)]), FakeKev(), tmp_path)
    assert [(f.player, f.sources) for f in result.news.factors] == [("Mixed", ["https://www.arsenal.com/news/x"])]


def test_at_most_six_factors_per_team_in_ranked_order(tmp_path, no_obscura):
    home = [factor(player=f"P{i}") for i in range(8)]
    result = run(FakeClaude([research(home=home)]), FakeKev(), tmp_path)
    assert [f.player for f in result.news.factors] == [f"P{i}" for i in range(6)]


def test_no_news_gives_empty_factors_and_no_kev_request(tmp_path, no_obscura):
    kev = FakeKev()
    result = run(FakeClaude([research()]), kev, tmp_path)
    assert result.news == TeamNews(
        lineups={"status": "not_out", "expected_at": KICKOFF - timedelta(hours=1)}, factors=[]
    )
    assert result.nudge == Nudge(1.0, 1.0)
    assert result.kev_model is None
    assert kev.calls == []


# --- Kev questions ---------------------------------------------------------------------------------------------------


def test_each_factor_gets_attack_and_defence_score_questions_with_tightened_levels(tmp_path, no_obscura):
    kev = FakeKev()
    run(
        FakeClaude([research(home=[factor()], away=[factor(kind="hot_streak", player="Cole Palmer", misses="n/a")])]),
        kev,
        tmp_path,
    )
    [call] = kev.calls
    questions = call["questions"]
    assert set(questions) == {"home0_attack", "home0_defence", "away0_attack", "away0_defence"}
    attack = questions["home0_attack"]
    assert "chances Arsenal FC creates" in attack.instructions and "Saka is out." in attack.instructions
    assert "chances Chelsea FC concedes" in questions["away0_defence"].instructions
    assert len(attack.levels) == 4
    assert attack.levels[0].startswith("No real change") and "backup goalkeeper" in attack.levels[0]
    assert [level.split(":")[0] for level in attack.levels] == [
        "No real change",
        "Small change",
        "Clear change",
        "Major change",
    ]
    assert call["state"]["match"]["today"] == "2026-12-09"


def test_absence_or_doubt_for_a_player_who_plays_is_not_asked_about(tmp_path, no_obscura):
    home = [
        factor(misses="no"),
        factor(kind="doubtful", player="Saliba", misses="no"),
        factor(kind="return", misses="no"),
    ]
    kev = FakeKev(score=(0, 0, 0, 1))
    result = run(FakeClaude([research(home=home)]), kev, tmp_path)
    assert set(kev.calls[0]["questions"]) == {"home2_attack", "home2_defence"}
    skipped = result.news.factors[0]
    assert (skipped.kev, skipped.p_start, skipped.affects, skipped.direction, skipped.level) == (
        None,
        None,
        None,
        "none",
        None,
    )


def test_doubtful_or_likely_out_players_get_a_start_question(tmp_path, no_obscura):
    home = [factor(kind="doubtful", player="Saliba", misses="likely"), factor(misses="likely"), factor(misses="yes")]
    kev = FakeKev()
    run(FakeClaude([research(home=home)]), kev, tmp_path)
    starts = {name: q for name, q in kev.calls[0]["questions"].items() if isinstance(q, NoulQuestion)}
    assert set(starts) == {"home0_starts", "home1_starts"}
    assert starts["home0_starts"].instructions == "Will Saliba start this Match for Arsenal FC?"


def test_confirmed_lineup_sets_p_start_from_the_xi_without_a_start_question(tmp_path, no_obscura):
    home = [
        factor(kind="doubtful", player="Saliba", misses="no", in_starting_xi=True),
        factor(kind="hot_streak", player="Gyokeres", misses="n/a", in_starting_xi=False),
    ]
    kev = FakeKev(score=(0, 0, 0, 1))
    result = run(FakeClaude([research(home=home, home_confirmed=True, away_confirmed=True)]), kev, tmp_path)
    assert not any(isinstance(q, NoulQuestion) for q in kev.calls[0]["questions"].values())
    [streak] = result.news.factors[1:]
    assert streak.p_start == 0.0
    assert result.nudge == Nudge(1.0, 1.0)  # the benched hot-streak player changes nothing
    assert result.news.lineups.status == "confirmed" and result.news.lineups.expected_at is None


# --- nudge -----------------------------------------------------------------------------------------------------------


def test_nudge_is_expected_multiplier_own_attack_times_opponent_concede(tmp_path, no_obscura):
    home = [factor()]  # weakening
    away = [factor(kind="return", player="Reece James", misses="n/a")]  # boost
    kev = FakeKev(
        overrides={
            "home0_attack": (0.0, 0.0, 1.0, 0.0),  # 0.92
            "home0_defence": (0.5, 0.5, 0.0, 0.0),  # 1.015
            "away0_attack": (0.0, 0.0, 0.0, 1.0),  # 1.10
            "away0_defence": (0.0, 1.0, 0.0, 0.0),  # 0.97
        }
    )
    result = run(FakeClaude([research(home=home, away=away)]), kev, tmp_path)
    assert result.nudge.home == pytest.approx(0.92 * 0.97)
    assert result.nudge.away == pytest.approx(1.10 * 1.015)
    assert result.kev_model == "fake-kev"
    saka, james = result.news.factors
    assert (saka.team, saka.affects, saka.direction, saka.level) == ("home", "attack", "down", "clear")
    assert (james.team, james.affects, james.direction, james.level) == ("away", "attack", "up", "major")


def test_start_probability_softens_weakening_news(tmp_path, no_obscura):
    home = [factor(kind="doubtful", player="Saliba", misses="likely")]
    kev = FakeKev(score=(0, 0, 0, 1), noul=0.25)
    result = run(FakeClaude([research(home=home)]), kev, tmp_path)
    assert result.nudge.home == pytest.approx(1 - (1 - 0.85) * 0.75)
    assert result.nudge.away == pytest.approx(1 - (1 - 1.15) * 0.75)
    assert result.news.factors[0].p_start == 0.25


def test_nudge_is_clamped(tmp_path, no_obscura):
    home = [factor(player=f"P{i}") for i in range(6)]
    result = run(FakeClaude([research(home=home)]), FakeKev(score=(0, 0, 0, 1)), tmp_path)
    assert result.nudge == Nudge(home=0.75, away=1.25)


def test_level_zero_changes_nothing_and_has_no_display_effect(tmp_path, no_obscura):
    result = run(FakeClaude([research(home=[factor()])]), FakeKev(score=(1, 0, 0, 0)), tmp_path)
    [f] = result.news.factors
    assert result.nudge == Nudge(1.0, 1.0)
    assert (f.affects, f.direction, f.level) == (None, "none", "no")
    assert f.kev.attack.no == 1.0


# --- failures --------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "response",
    [ClaudeFailed("Claude run failed: error_max_turns"), ClaudeResult("", structured={"home": "nope"})],
)
def test_claude_failure_gives_empty_news_no_nudge_and_a_warning(tmp_path, no_obscura, response):
    kev = FakeKev()
    result = run(FakeClaude([response]), kev, tmp_path)
    assert result.news.factors == []
    assert result.nudge == Nudge(1.0, 1.0)
    assert result.kev_model is None
    assert kev.calls == []
    assert any(w.source == "team_news" and "stats-only" in w.message for w in result.warnings)


def test_kev_down_shows_the_dossier_without_a_nudge(tmp_path, no_obscura):
    def refused(request):
        raise httpx.ConnectError("refused")

    kev = HttpKev("http://127.0.0.1:8009", kev_transport(refused))
    result = run(FakeClaude([research(home=[factor()])]), kev, tmp_path)
    assert [f.player for f in result.news.factors] == ["Bukayo Saka"]
    assert result.news.factors[0].kev is None
    assert result.nudge == Nudge(1.0, 1.0)
    assert result.kev_model is None
    [kev_warning] = [w for w in result.warnings if w.source == "kev"]
    assert "start it with scripts/kev-serve.sh" in kev_warning.message


# --- caches ----------------------------------------------------------------------------------------------------------


def test_dossier_and_kev_scores_are_reused_within_six_hours(tmp_path, no_obscura):
    claude = FakeClaude([research(home=[factor()])])
    kev = FakeKev(score=(0, 0, 1, 0))
    first = run(claude, kev, tmp_path)
    second = run(claude, kev, tmp_path, now=NOW + timedelta(hours=5, minutes=59))
    assert len(claude.calls) == 1 and len(kev.calls) == 1
    assert second.news == first.news and second.nudge == first.nudge and second.kev_model == "fake-kev"
    assert second.warnings == ()  # no Obscura note: nothing was researched


def test_dossier_expires_after_six_hours_and_kev_rescores_a_changed_dossier(tmp_path, no_obscura):
    claude = FakeClaude([research(home=[factor()]), research(home=[factor(summary="Saka is out for a month.")])])
    kev = FakeKev()
    run(claude, kev, tmp_path)
    result = run(claude, kev, tmp_path, now=NOW + timedelta(hours=6))
    assert len(claude.calls) == 2 and len(kev.calls) == 2
    assert result.news.factors[0].summary == "Saka is out for a month."


def test_same_dossier_reuses_kev_scores_even_when_researched_again(tmp_path, no_obscura):
    claude = FakeClaude([research(home=[factor()]), research(home=[factor()])])
    kev = FakeKev()
    run(claude, kev, tmp_path)
    run(claude, kev, tmp_path, now=NOW + timedelta(hours=7))
    assert len(claude.calls) == 2 and len(kev.calls) == 1


def test_fresh_bypasses_both_caches_and_still_writes(tmp_path, no_obscura):
    claude = FakeClaude([research(home=[factor()]), research(home=[factor(summary="Saka trained today.")])])
    kev = FakeKev()
    run(claude, kev, tmp_path)
    run(claude, kev, tmp_path, fresh=True)
    assert len(claude.calls) == 2 and len(kev.calls) == 2
    third = run(claude, kev, tmp_path)
    assert len(claude.calls) == 2 and len(kev.calls) == 2
    assert third.news.factors[0].summary == "Saka trained today."


def test_fresh_rescores_the_same_dossier(tmp_path, no_obscura):
    claude = FakeClaude([research(home=[factor()]), research(home=[factor()])])
    kev = FakeKev()
    run(claude, kev, tmp_path)
    run(claude, kev, tmp_path, fresh=True)
    assert len(kev.calls) == 2


def test_dossier_without_lineups_is_not_reused_within_75_minutes_of_kickoff(tmp_path, no_obscura):
    claude = FakeClaude(
        [research(home=[factor()]), research(home=[factor()], home_confirmed=True, away_confirmed=True)]
    )
    before = KICKOFF - timedelta(hours=2)
    run(claude, FakeKev(), tmp_path, now=before)
    run(claude, FakeKev(), tmp_path, now=KICKOFF - timedelta(minutes=76))
    assert len(claude.calls) == 1
    result = run(claude, FakeKev(), tmp_path, now=KICKOFF - timedelta(minutes=75))
    assert len(claude.calls) == 2 and result.news.lineups.status == "confirmed"
    run(claude, FakeKev(), tmp_path, now=KICKOFF - timedelta(minutes=30))  # confirmed lineups: reused
    assert len(claude.calls) == 2


def test_dossier_cache_is_per_match(tmp_path, no_obscura):
    claude = FakeClaude([research(home=[factor()]), research()])
    run(claude, FakeKev(), tmp_path)
    other = Match("PL", MATCH.away, MATCH.home, KICKOFF + timedelta(days=60), "scheduled")
    run(claude, FakeKev(), tmp_path, match=other)
    assert len(claude.calls) == 2


def test_a_failed_kev_run_is_not_cached(tmp_path, no_obscura):
    claude = FakeClaude([research(home=[factor()])])
    run(claude, FakeKev(error=KevFailed("Kev is not running")), tmp_path)
    kev = FakeKev()
    result = run(claude, kev, tmp_path)
    assert len(kev.calls) == 1 and result.kev_model == "fake-kev"


def test_a_corrupt_cache_entry_counts_as_missing(tmp_path, no_obscura):
    claude = FakeClaude([research(home=[factor()]), research(home=[factor()])])
    run(claude, FakeKev(), tmp_path)
    for path in (tmp_path / "team_news").glob("*.json"):
        path.write_text("{not json")
    run(claude, FakeKev(), tmp_path)
    assert len(claude.calls) == 2
