import json
from pathlib import Path

import pytest
from rich.console import Console

from predict.render import render, render_history
from predict.schema import Prediction

SAMPLE = Path(__file__).parent / "fixtures" / "prediction-v1.json"


@pytest.fixture
def data() -> dict:
    return json.loads(SAMPLE.read_text())


def draw(data: dict) -> str:
    # height too: Rich 15 ignores an explicit width on a dumb terminal unless both are set.
    console = Console(record=True, width=120, height=40)
    render(Prediction.model_validate(data), console)
    return console.export_text()


def draw_history(docs: list[dict]) -> str:
    console = Console(record=True, width=120, height=40)
    render_history([Prediction.model_validate(d) for d in docs], console)
    return console.export_text()


def lines_with(text: str, needle: str) -> list[str]:
    return [line for line in text.splitlines() if needle in line]


def row(text: str, label: str) -> str:
    """The Markets table row for `label`."""
    (line,) = [line for line in text.splitlines() if line.startswith(f"│ {label} ")]
    return line.rstrip(" │")


def test_header(data):
    out = draw(data)
    (header,) = lines_with(out, "Arsenal FC v Real Madrid CF")
    assert "Champions League" in header
    assert "2026-12-10 20:00" in header
    assert "#42" in header
    assert "2026-12-09 14:12" in header
    assert "LIVE" not in out


def test_markets_table(data):
    out = draw(data)
    assert "Market" in out and "Ours" in out and "Pick" in out and "Second Opinion" in out
    mr = row(out, "Match Result")
    assert "47% / 26% / 27%" in mr and "Arsenal FC" in mr and mr.endswith("45% / 45% / 10%")
    ou15 = row(out, "Total Goals 1.5")
    assert "O 76% / U 24%" in ou15 and "Over 1.5" in ou15 and ou15.endswith("Over")
    ou25 = row(out, "Total Goals 2.5")
    assert "O 52% / U 48%" in ou25 and "Over 2.5" in ou25 and ou25.endswith("—")


def test_projected_goals_line(data):
    (line,) = lines_with(draw(data), "Projected Goals")
    assert "1.44–1.18" in line
    assert "stats 1.52–1.21" in line
    assert "×0.95" in line and "×0.975" in line


def test_team_news_panel(data):
    out = draw(data)
    assert "Team News" in out
    (saka,) = lines_with(out, "Saka is out")
    assert "attack ↓ clear" in saka
    assert "https://www.bbc.co.uk/sport/football/..." in out
    (courtois,) = lines_with(out, "Courtois was rested")
    assert "defence ↑ small" in courtois
    assert "no effect" in lines_with(out, "Mbappé is fit")[0]
    assert "Lineups not out (expected 19:00 UTC)" in out
    assert "https://www.fotmob.com/search?q=Arsenal%20FC%20Real%20Madrid%20CF" in out


def test_key_stats_panel(data):
    out = draw(data)
    assert "Key stats" in out
    (strength,) = lines_with(out, "Team Strength")
    assert "1.38 / 0.74" in strength and "1.41 / 0.81" in strength
    (xg,) = lines_with(out, "xG for/against")
    assert "1.90 / 0.80" in xg and "2.00 / 1.10" in xg
    (league,) = lines_with(out, "League Strength")
    assert "+0.04" in league and "+0.03" in league


def test_key_stats_missing_values(data):
    for side in ("home", "away"):
        data["key_stats"][side] |= {"xg_for_last6": None, "xg_against_last6": None, "league_strength": None}
    out = draw(data)
    (xg,) = lines_with(out, "xG for/against")
    assert xg.count("— / —") == 2
    assert not lines_with(out, "League Strength")


def test_conclusion_and_warnings(data):
    out = draw(data)
    assert "Conclusion" in out
    assert "Arsenal are slight favourites at home" in out
    assert "second_opinion: Total Goals 2.5 not given by API-Football" in out


def test_null_conclusion(data):
    data["conclusion"] = None
    out = draw(data)
    assert "Arsenal are slight favourites" not in out


def test_skipped_second_opinion(data):
    data["second_opinion"] = {
        "source": "api_football",
        "status": "skipped",
        "markets": [],
        "advice": None,
        "raw": None,
    }
    out = draw(data)
    for label in ("Match Result", "Total Goals 1.5", "Total Goals 2.5"):
        assert row(out, label).endswith("—")


def test_empty_factors(data):
    data["team_news"]["factors"] = []
    data["team_news"]["lineups"] = {"status": "confirmed", "expected_at": None}
    out = draw(data)
    assert "No News Factors" in out
    assert "Lineups confirmed" in out
    assert "fotmob.com" in out


def test_in_play(data):
    data["match"] |= {"status": "in_play", "score": {"home": 2, "away": 0}, "minute": 61}
    (header,) = lines_with(draw(data), "Arsenal FC v Real Madrid CF")
    assert "LIVE 2–0 61'" in header


def test_unsaved_doc_has_no_id(data):
    data["id"] = None
    out = draw(data)
    assert "#" not in lines_with(out, "Arsenal FC v Real Madrid CF")[0]


def test_render_history_one_line_per_prediction(data):
    other = json.loads(json.dumps(data))
    other |= {"id": 43, "made_at": "2026-12-09T15:00:00Z"}
    other["match"] |= {"home": "Chelsea FC", "away": "Liverpool FC"}
    other["markets"][0]["pick"] = "draw"
    other["markets"][2] |= {"pick": "under"}
    out = draw_history([other, data])
    (a,) = lines_with(out, "#42")
    assert "2026-12-09 14:12" in a and "Arsenal FC v Real Madrid CF" in a and "2026-12-10 20:00" in a
    assert "Arsenal FC · Over 1.5 · Over 2.5" in a
    (b,) = lines_with(out, "#43")
    assert "Chelsea FC v Liverpool FC" in b and "Draw · Over 1.5 · Under 2.5" in b
    assert out.index("#43") < out.index("#42")


def test_render_history_empty():
    assert "No Predictions" in draw_history([])


def test_long_source_urls_are_never_cut(data):
    url = "https://www.bbc.co.uk/sport/football/articles/" + "x" * 90
    data["team_news"]["factors"][0]["sources"] = [url]
    out = draw(data)
    joined = "".join(line.strip("│ ") for line in out.splitlines())
    assert url in joined
    assert "…" not in out
