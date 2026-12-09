import json
from datetime import UTC, datetime

import pytest

from predict.upcoming import FEED_URL, FEEDS, SyncFailed, UpcomingStore, parse_feed, sync

SINCE = datetime(2026, 12, 10, tzinfo=UTC)
NOW = datetime(2026, 12, 9, 12, tzinfo=UTC)


def row(n, date, home="Fulham", away="Brentford", rnd=15, score=None, group=None):
    return {
        "MatchNumber": n, "RoundNumber": rnd, "DateUtc": date, "Location": "Craven Cottage",
        "HomeTeam": home, "AwayTeam": away, "Group": group, "HomeTeamScore": score, "AwayTeamScore": score,
    }  # fmt: skip


def feed(*rows) -> str:
    return json.dumps(list(rows))


def test_parse_drops_played_and_before_since_and_sorts():
    body = feed(
        row(3, "2026-12-13 16:30:00Z"),
        row(1, "2026-12-01 15:00:00Z"),  # before since
        row(2, "2026-12-12 15:00:00Z", score=1),  # played
        row(4, "2026-12-12 12:30:00Z"),
    )
    got = parse_feed(body, "PL", SINCE)
    assert [m.source_match_id for m in got] == ["4", "3"]
    assert got[0].kickoff == datetime(2026, 12, 12, 12, 30, tzinfo=UTC)
    assert got[0].venue == "Craven Cottage" and got[0].home is None and got[0].home_source == "Fulham"


def test_round_with_one_shared_time_is_provisional():
    body = feed(
        row(1, "2027-03-06 00:00:00Z", rnd=27),
        row(2, "2027-03-07 00:00:00Z", rnd=27),
        row(3, "2027-03-08 00:00:00Z", rnd=27),
        row(4, "2026-12-12 15:00:00Z", rnd=15),
        row(5, "2026-12-12 17:30:00Z", rnd=15),
        row(6, "2026-12-13 15:00:00Z", rnd=15),
    )
    flags = {m.source_match_id: m.kickoff_provisional for m in parse_feed(body, "PL", SINCE)}
    assert flags == {"1": True, "2": True, "3": True, "4": False, "5": False, "6": False}


def test_bad_feed_stops():
    with pytest.raises(SyncFailed):
        parse_feed("<html>Just a moment...</html>", "PL", SINCE)


def test_sync_maps_names_upserts_and_removes_vanished(tmp_path):
    store = UpcomingStore(tmp_path / "u.db")
    bodies = {
        FEED_URL.format(slug=FEEDS["PL"]): feed(
            row(1, "2026-12-12 15:00:00Z", home="Spurs"), row(2, "2026-12-13 15:00:00Z")
        )
    }
    canon = {"Spurs": "Tottenham Hotspur FC", "Fulham": "Fulham FC", "Brentford": "Brentford FC"}
    run = lambda: sync(  # noqa: E731
        store, fetch=bodies.__getitem__, canonical=lambda c: canon.values(), map_name=lambda n, _: canon.get(n),
        since=SINCE, now=NOW, competitions=["PL"],
    )  # fmt: skip
    (report,) = run()
    assert report.stored == 2 and report.unmapped == ()
    rows = store.list(since=SINCE)
    assert [(m.home, m.away) for m in rows] == [("Tottenham Hotspur FC", "Brentford FC"), ("Fulham FC", "Brentford FC")]

    # match 1 moved, match 2 vanished from the feed
    bodies[FEED_URL.format(slug=FEEDS["PL"])] = feed(row(1, "2026-12-14 20:00:00Z", home="Spurs"))
    run()
    rows = store.list(since=SINCE)
    assert [(m.source_match_id, m.kickoff.day) for m in rows] == [("1", 14)]


def test_unmapped_names_reported_and_stored_null(tmp_path):
    store = UpcomingStore(tmp_path / "u.db")
    url = FEED_URL.format(slug=FEEDS["FL1"])
    (report,) = sync(
        store, fetch={url: feed(row(1, "2026-12-12 15:00:00Z", home="Havre AC", away="Lens"))}.__getitem__,
        canonical=lambda c: ["RC Lens"], map_name=lambda n, _: "RC Lens" if n == "Lens" else None,
        since=SINCE, now=NOW, competitions=["FL1"],
    )  # fmt: skip
    assert report.unmapped == ("Havre AC",)
    (m,) = store.list(since=SINCE, competition="FL1")
    assert m.home is None and m.home_source == "Havre AC" and m.away == "RC Lens"
