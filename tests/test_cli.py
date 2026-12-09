import json
from datetime import date
from pathlib import Path

import pytest

from predict import cli
from predict.errors import Stop
from predict.find import Team
from predict.schema import Prediction

SAMPLE = Prediction.model_validate_json((Path(__file__).parent / "fixtures" / "prediction-v1.json").read_text())


class FakeHistory:
    def __init__(self, docs):
        self.docs = docs
        self.list_calls = []

    def list(self, team=None, limit=20):
        self.list_calls.append((team, limit))
        return self.docs[:limit]

    def get(self, id):
        return next((d for d in self.docs if d.id == id), None)


class FakeApp:
    def __init__(self, result=SAMPLE):
        self.result = result
        self.history = FakeHistory([SAMPLE])
        self.calls = []
        self.steps = object()

    def resolve_team(self, text, choose):
        return Team(57, "Arsenal FC", "Arsenal", "ARS")


@pytest.fixture
def app(monkeypatch):
    fake = FakeApp()
    built = {}

    def fake_build(*, fresh):
        built["fresh"] = fresh
        return fake

    def fake_run(steps, text, now, date=None, *, no_news=False, choose=None):
        fake.calls.append({"text": text, "date": date, "no_news": no_news, "choose": choose})
        if isinstance(fake.result, Exception):
            raise fake.result
        return fake.result

    monkeypatch.setattr(cli, "_build", fake_build)
    monkeypatch.setattr(cli, "run_prediction", fake_run)
    fake.built = built
    return fake


def test_predict_renders_by_default(app, capsys):
    assert cli.main(["Arsenal v Real Madrid"]) == 0
    out = capsys.readouterr().out
    assert "Arsenal FC" in out
    assert app.calls[0]["text"] == "Arsenal v Real Madrid"
    assert app.calls[0]["choose"] is not None
    assert app.built["fresh"] is False


def test_predict_json_prints_the_document_and_never_asks(app, capsys):
    assert cli.main(["Arsenal", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == json.loads(SAMPLE.model_dump_json())
    assert app.calls[0]["choose"] is None


def test_flags(app):
    cli.main(["Arsenal", "--date", "2026-12-10", "--fresh", "--no-news", "--json"])
    assert app.calls[0]["date"] == date(2026, 12, 10)
    assert app.calls[0]["no_news"] is True
    assert app.built["fresh"] is True


def test_stop_prints_one_line_and_fails(app, capsys):
    app.result = Stop("no Match for 'Nowhere'")
    assert cli.main(["Nowhere"]) == 1
    captured = capsys.readouterr()
    assert captured.err.strip() == "no Match for 'Nowhere'"
    assert captured.out == ""


def test_history_list(app, capsys):
    assert cli.main(["history", "--team", "gunners", "--limit", "5"]) == 0
    assert app.history.list_calls == [("Arsenal FC", 5)]
    assert "#42" in capsys.readouterr().out


def test_history_list_defaults(app):
    cli.main(["history"])
    assert app.history.list_calls == [(None, 20)]


def test_history_get_json(app, capsys):
    assert cli.main(["history", "42", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["id"] == 42


def test_history_get_missing(app, capsys):
    assert cli.main(["history", "999"]) == 1
    assert "999" in capsys.readouterr().err


def test_bad_date_is_a_usage_error(app):
    with pytest.raises(SystemExit) as e:
        cli.main(["Arsenal", "--date", "tomorrow"])
    assert e.value.code == 2
