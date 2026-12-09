"""The web app's API (docs/specs/2026-12-09-web-app.md) over fake Steps and temp stores; no network."""

import json
import threading
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from predict.errors import Stop
from predict.find import AmbiguousTeam, Team
from predict.history import History
from predict.prediction import Steps
from predict.schema import Prediction
from predict.upcoming import SyncFailed, SyncReport, UpcomingMatch, UpcomingStore
from predict.web import Services, create_app
from tests.test_prediction import MATCH, NEWS, NOW, OPINION, STRENGTHS

SAMPLE = Path(__file__).parent / "fixtures" / "prediction-v1.json"  # Arsenal FC v Real Madrid CF, CL, 2026-12-10


class Fake:
    def __init__(self, tmp_path: Path) -> None:
        self.history = History(tmp_path / "history.db")
        self.upcoming = UpcomingStore(tmp_path / "upcoming.db")
        self.find_error: Exception | None = None
        self.gate: threading.Event | None = None
        self.choose_seen: list = []
        self.texts: list[tuple[str, date | None]] = []
        self.fresh_seen: list[bool] = []
        self.sync_result: list[SyncReport] | Exception = [SyncReport("PL", 10, 2, ("Spurs",))]

    def steps(self, fresh: bool) -> Steps:
        self.fresh_seen.append(fresh)

        def find_match(text, now, day, choose):
            self.choose_seen.append(choose)
            self.texts.append((text, day))
            if self.gate is not None:
                assert self.gate.wait(5)
            if self.find_error is not None:
                raise self.find_error
            return MATCH

        return Steps(
            find_match=find_match,
            team_strengths=lambda match, now: STRENGTHS,
            team_news=lambda match, now: NEWS,
            second_opinion=lambda match, now: OPINION,
            conclusion=lambda doc: "Arsenal edge it.",
            save=self.history.save,
            claude_model="sonnet",
        )

    def sync(self) -> list[SyncReport]:
        if isinstance(self.sync_result, Exception):
            raise self.sync_result
        return self.sync_result

    def services(self) -> Services:
        return Services(
            history=self.history,
            upcoming=self.upcoming,
            steps=self.steps,
            sync=self.sync,
            rho=lambda code: -0.06 if code == "CL" else None,
            now=lambda: NOW,
        )


@pytest.fixture
def fake(tmp_path) -> Fake:
    return Fake(tmp_path)


@pytest.fixture
def client(fake):
    with TestClient(create_app(fake.services(), dist=None)) as c:
        yield c


def events(client: TestClient, job_id: str) -> list[dict]:
    out = []
    with client.stream("GET", f"/api/jobs/{job_id}/events") as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        for line in r.iter_lines():
            if line.startswith("data: "):
                out.append(json.loads(line[6:]))
    return out


def sample(home="Arsenal FC", away="Real Madrid CF", **match) -> Prediction:
    data = json.loads(SAMPLE.read_text())
    data["match"] |= {"home": home, "away": away, **match}
    return Prediction.model_validate(data)


def upcoming(n: str, home: str | None, away: str | None, kickoff: str, competition="CL") -> UpcomingMatch:
    return UpcomingMatch(
        source_match_id=n,
        competition=competition,
        season="2026-27",
        round=6,
        stage=None,
        kickoff=datetime.fromisoformat(kickoff),
        kickoff_provisional=False,
        home=home,
        away=away,
        home_source=home or "Winner QF1",
        away_source=away or "Winner QF2",
        venue="Emirates Stadium",
    )


# --- jobs + SSE ---


def test_prediction_job_streams_steps_then_saved(client, fake):
    r = client.post(
        "/api/predictions", json={"home": "Arsenal", "away": "Chelsea", "date": "2026-12-10", "fresh": True}
    )
    assert r.status_code == 200
    got = events(client, r.json()["job_id"])
    saved = fake.history.list()
    assert len(saved) == 1
    assert got == [
        {"step": "find"},
        {"step": "team_strength"},
        {"step": "team_news"},
        {"step": "second_opinion"},
        {"step": "conclusion"},
        {"step": "saved", "prediction_id": saved[0].id},
    ]
    assert fake.texts == [("Arsenal v Chelsea", date(2026, 12, 10))]
    assert fake.fresh_seen == [True] and fake.choose_seen == [None]  # the API never prompts


def test_events_arrive_live_while_the_job_runs(client, fake):
    fake.gate = threading.Event()
    job_id = client.post("/api/predictions", json={"home": "Arsenal", "away": "Chelsea"}).json()["job_id"]
    threading.Timer(0.2, fake.gate.set).start()
    got = events(client, job_id)
    assert [e["step"] for e in got][-1] == "saved" and len(got) == 6
    assert events(client, job_id) == got  # a second stream replays the finished job


def test_ambiguous_team_is_an_error_event_with_candidates(client, fake):
    candidates = [Team(1, "Manchester United FC", "Man United"), Team(2, "Manchester City FC", "Man City")]
    fake.find_error = AmbiguousTeam("Manchester", candidates)
    job_id = client.post("/api/predictions", json={"home": "Manchester", "away": "Chelsea"}).json()["job_id"]
    [event] = events(client, job_id)
    assert event["step"] == "error"
    assert event["candidates"] == ["Manchester United FC", "Manchester City FC"]
    assert "Manchester" in event["message"]
    assert fake.history.count() == 0


def test_stop_and_unexpected_errors_are_error_events(client, fake):
    fake.find_error = Stop("no Match for Arsenal v Chelsea on 2026-12-10")
    job_id = client.post("/api/predictions", json={"home": "Arsenal", "away": "Chelsea"}).json()["job_id"]
    assert events(client, job_id) == [{"step": "error", "message": "no Match for Arsenal v Chelsea on 2026-12-10"}]
    fake.find_error = RuntimeError("boom")
    job_id = client.post("/api/predictions", json={"home": "Arsenal", "away": "Chelsea"}).json()["job_id"]
    [event] = events(client, job_id)
    assert event["step"] == "error" and "boom" in event["message"] and "candidates" not in event


def test_unknown_job_and_bad_body(client):
    assert client.get("/api/jobs/nope/events").status_code == 404
    assert client.post("/api/predictions", json={"home": "", "away": "Chelsea"}).status_code == 422


# --- history ---


def test_prediction_document_has_scorelines(client, fake):
    job_id = client.post("/api/predictions", json={"home": "Arsenal", "away": "Chelsea"}).json()["job_id"]
    pid = events(client, job_id)[-1]["prediction_id"]
    doc = client.get(f"/api/predictions/{pid}").json()
    assert doc["schema_version"] == 2 and doc["match"]["home"] == "Arsenal FC"
    assert doc["scorelines"]["rho"] == STRENGTHS.rho
    assert sum(map(sum, doc["scorelines"]["grid"])) == pytest.approx(1.0)


def test_v1_document_gets_scorelines_on_read(client, fake):
    old = fake.history.save(sample())
    assert old.scorelines is None
    doc = client.get(f"/api/predictions/{old.id}").json()
    assert doc["schema_version"] == 1
    assert doc["scorelines"]["rho"] == -0.06  # the cached CL fit's ρ
    grid = doc["scorelines"]["grid"]
    assert len(grid) == 7 and sum(map(sum, grid)) == pytest.approx(1.0)
    assert fake.history.get(old.id).scorelines is None  # history stays append-only
    assert client.get("/api/predictions/999").status_code == 404


def test_prediction_list_filters_pages_and_summarises(client, fake):
    for day in range(1, 6):
        fake.history.save(sample().model_copy(update={"made_at": datetime(2026, 12, day, tzinfo=UTC)}))
    fake.history.save(sample(home="Chelsea FC", away="Arsenal FC", competition="premier_league",
                             competition_name="Premier League"))  # fmt: skip

    body = client.get("/api/predictions", params={"limit": 2, "offset": 1}).json()
    assert body["total"] == 6 and len(body["items"]) == 2
    assert client.get("/api/predictions", params={"team": "Chelsea FC"}).json()["total"] == 1
    assert client.get("/api/predictions", params={"competition": "CL"}).json()["total"] == 5
    assert client.get("/api/predictions", params={"competition": "premier_league"}).json()["total"] == 1
    assert client.get("/api/predictions", params={"team": "Nobody"}).json() == {"items": [], "total": 0}

    item = client.get("/api/predictions", params={"competition": "PL"}).json()["items"][0]
    assert set(item) == {
        "id", "made_at", "competition", "competition_name", "home", "away", "kickoff", "match_result",
        "total_goals_1_5", "total_goals_2_5", "projected_goals", "warnings_count",
    }  # fmt: skip
    assert item["competition"] == "PL" and item["competition_name"] == "Premier League"
    assert set(item["match_result"]) == {"home", "draw", "away", "pick"}
    assert set(item["total_goals_2_5"]) == {"over", "under", "pick"}
    assert set(item["projected_goals"]) == {"home", "away"}
    assert isinstance(item["warnings_count"], int)


def test_team_predictions_cover_home_and_away(client, fake):
    fake.history.save(sample())
    fake.history.save(sample(home="Chelsea FC", away="Arsenal FC"))
    fake.history.save(sample(home="Chelsea FC", away="Liverpool FC"))
    items = client.get("/api/teams/Arsenal FC/predictions").json()
    assert {(i["home"], i["away"]) for i in items} == {("Arsenal FC", "Real Madrid CF"), ("Chelsea FC", "Arsenal FC")}


def test_competitions(client):
    body = client.get("/api/competitions").json()
    assert {"code": "PL", "name": "Premier League"} in body and len(body) == 6


# --- matches ---


def test_matches_join_latest_prediction_and_runs(client, fake):
    fake.upcoming.replace_competition(
        "CL",
        [
            upcoming("1", "Arsenal FC", "Real Madrid CF", "2026-12-10T20:00:00+00:00"),
            upcoming("2", None, None, "2026-12-11T20:00:00+00:00"),
            upcoming("3", "Arsenal FC", "Real Madrid CF", "2026-12-30T20:00:00+00:00"),  # outside the window
        ],
        since=NOW,
        scraped_at=NOW,
    )
    fake.history.save(sample())
    latest = fake.history.save(sample().model_copy(update={"made_at": datetime(2026, 12, 9, 18, tzinfo=UTC)}))

    rows = client.get("/api/matches").json()  # default: today .. today + 7
    assert [r["source_match_id"] for r in rows] == ["1", "2"]
    first, placeholder = rows
    assert first["runs"] == 2 and first["latest_prediction"]["id"] == latest.id
    markets = first["latest_prediction"]["markets"]
    assert set(markets) == {"match_result", "total_goals_1_5", "total_goals_2_5"}
    assert set(markets["match_result"]) == {"home", "draw", "away", "pick"}
    assert first["latest_prediction"]["picks"] == {k: m["pick"] for k, m in markets.items()}
    assert first["kickoff"] == "2026-12-10T20:00:00+00:00" and first["competition"] == "CL"
    assert placeholder["home"] is None and placeholder["runs"] == 0 and placeholder["latest_prediction"] is None

    assert client.get("/api/matches", params={"competition": "PL"}).json() == []
    rows = client.get("/api/matches", params={"from": "2026-12-11", "to": "2026-12-11"}).json()
    assert [r["source_match_id"] for r in rows] == ["2"]


def test_sync_returns_reports_or_502(client, fake):
    assert client.post("/api/matches/sync").json() == [
        {"competition": "PL", "stored": 10, "provisional": 2, "unmapped": ["Spurs"]}
    ]
    fake.sync_result = SyncFailed("obscura fetch failed")
    r = client.post("/api/matches/sync")
    assert r.status_code == 502 and r.json()["detail"] == "obscura fetch failed"


# --- app shell ---


def test_cors_allows_the_vite_dev_server(client):
    r = client.get("/api/competitions", headers={"Origin": "http://localhost:5173"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
    r = client.get("/api/competitions", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_serves_the_built_frontend_with_spa_fallback(tmp_path, fake):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>")
    (dist / "assets" / "app.js").write_text("console.log(1)")
    with TestClient(create_app(fake.services(), dist=dist)) as c:
        assert c.get("/").text == "<html>app</html>"
        assert c.get("/teams/Arsenal FC").text == "<html>app</html>"
        assert c.get("/assets/app.js").text == "console.log(1)"
        assert c.get("/api/nope").status_code == 404
        assert c.get("/api/competitions").status_code == 200
