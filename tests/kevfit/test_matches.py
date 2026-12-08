from datetime import date
from pathlib import Path

import pytest

from kevfit import matches
from kevfit.paths import fdcouk_path, understat_path
from predict.domain import Competition
from predict.errors import SourceError
from predict.teams import Aliases
from tests.kevfit.builders import couk_modern, couk_old, understat

PL = Competition.PL
ALIASES = Aliases(source={"football_data_couk": {"man united": "Manchester United", "qpr": "Queens Park Rangers"}})


def _write(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)


def _match(id, home, away, home_id, away_id, dt, **extra):
    return {"id": id, "home": home, "away": away, "home_id": home_id, "away_id": away_id, "datetime": dt, **extra}


def test_modern_csv_reads_avg_odds_shots_and_closing_odds():
    [row] = matches.parse_fdcouk(couk_modern([("16/08/2025", "Arsenal", "Chelsea", 2, 1)]))
    assert row.date == date(2025, 8, 16)
    assert (row.home, row.away, row.home_goals, row.away_goals) == ("Arsenal", "Chelsea", 2, 1)
    assert row.values["odds_home"] == 2.10 and row.values["odds_over_2_5"] == 1.90
    assert row.values["close_home"] == 2.00 and row.values["close_under_2_5"] == 2.00
    assert row.values["home_shots"] == 10 and row.values["away_shots_on_target"] == 3


def test_old_csv_falls_back_to_bbav_and_pinnacle_closing_and_skips_blank_rows():
    rows = matches.parse_fdcouk(couk_old([("16/08/14", "Arsenal", "Chelsea", 2, 1)]))
    assert len(rows) == 1
    [row] = rows
    assert row.date == date(2014, 8, 16)
    assert row.values["odds_home"] == 2.20 and row.values["odds_under_2_5"] == 1.85
    assert row.values["close_draw"] == 3.40
    assert row.values["close_over_2_5"] is None  # no closing O/U before 2019/20


def test_csv_without_any_pre_match_odds_column_is_an_error():
    with pytest.raises(SourceError, match="pre-match"):
        matches.parse_fdcouk("Div,Date,HomeTeam,AwayTeam,FTHG,FTAG\nE0,16/08/2025,A,B,1,0\n")


def test_unplayed_csv_rows_are_skipped():
    unplayed = "E0,23/08/2025,15:00,Chelsea,Arsenal,,,,,,,,,,,,,,,,,\n"
    body = couk_modern([("16/08/2025", "Arsenal", "Chelsea", 2, 1)]) + unplayed
    assert len(matches.parse_fdcouk(body)) == 1


def test_understat_joins_history_and_drops_unplayed():
    body = understat(
        [
            _match(
                "1",
                "Arsenal",
                "Chelsea",
                "83",
                "80",
                "2025-08-16 14:00:00",
                home_stats=(1.9, 1.14, 180, 30, 9),
                away_stats=(0.6, 0.6, 250, 12, 4),
            ),
            _match("2", "Chelsea", "Arsenal", "80", "83", "2025-08-23 14:00:00", played=False),
        ]
    )
    [m] = matches.parse_understat(body)
    assert (m.id, m.home, m.away, m.placeholder) == ("1", "Arsenal", "Chelsea", False)
    assert m.home_stats == {"xg": 1.9, "npxg": 1.14, "ppda_att": 180, "ppda_def": 30, "deep": 9}
    assert m.away_stats["ppda_def"] == 12


def test_placeholder_match_has_stats_set_to_none():
    body = understat(
        [
            _match(
                "27930",
                "Holstein Kiel",
                "Bochum",
                "1",
                "2",
                "2025-02-09 14:30:00",
                home_stats=(2.0, 2.0, 0, 0, 0),
                away_stats=(2.0, 2.0, 0, 0, 0),
            ),
        ]
    )
    [m] = matches.parse_understat(body)
    assert m.placeholder
    assert set(m.home_stats.values()) == {None} and set(m.away_stats.values()) == {None}


def test_understat_payload_without_history_row_is_a_source_error():
    body = understat([_match("1", "A", "B", "1", "2", "2025-08-16 14:00:00")]).replace("2025-08-16 14:00:00", "x", 1)
    with pytest.raises(SourceError):
        matches.parse_understat(body)


def _season(raw: Path, season: int, couk_rows, us_matches) -> None:
    _write(fdcouk_path(raw, PL, season), couk_modern(couk_rows))
    if us_matches is not None:
        _write(understat_path(raw, PL, season), understat(us_matches))


def test_load_joins_on_mapped_names_and_reports_coverage(tmp_path):
    _season(
        tmp_path,
        2024,
        [("17/08/2024", "Man United", "QPR", 1, 0), ("24/08/2024", "QPR", "Man United", 2, 2)],
        [
            _match("10", "Manchester United", "Queens Park Rangers", "89", "202", "2024-08-17 19:00:00"),
            _match("11", "Queens Park Rangers", "Manchester United", "202", "89", "2024-08-24 11:30:00"),
        ],
    )
    loaded = matches.load(tmp_path, ALIASES)
    df = loaded.matches
    assert df.height == 2
    assert df["home"].to_list() == ["Manchester United", "Queens Park Rangers"]
    assert df["understat_id"].to_list() == ["10", "11"]
    assert df["home_xg"].to_list() == [1.2, 1.2]
    assert df["match_id"][0] == "PL:2024:Manchester United:Queens Park Rangers"
    assert df["date"][0] == date(2024, 8, 17)  # football-data date, not Understat's
    [join] = loaded.joins
    assert (join.fdcouk, join.understat, join.matched, join.fdcouk_only, join.understat_only) == (2, 2, 2, (), ())
    assert len(loaded.snapshot) == 12


def test_unmatched_rows_are_reported_and_kept_without_understat(tmp_path):
    _season(
        tmp_path,
        2024,
        [("17/08/2024", "Arsenal", "Chelsea", 1, 0), ("24/08/2024", "Chelsea", "Arsenal", 0, 0)],
        [
            _match("10", "Arsenal", "Chelsea", "1", "2", "2024-08-17 19:00:00"),
            _match("12", "Arsenal", "Everton", "1", "3", "2024-08-31 19:00:00"),
        ],
    )
    loaded = matches.load(tmp_path, Aliases())
    [join] = loaded.joins
    assert join.matched == 1
    assert join.fdcouk_only == ("Chelsea v Arsenal",)
    assert join.understat_only == ("Arsenal v Everton",)
    assert loaded.matches.filter(loaded.matches["home"] == "Chelsea")["understat_id"][0] is None


def test_name_mapping_to_nothing_in_a_covered_season_is_an_error(tmp_path):
    _season(
        tmp_path,
        2024,
        [("17/08/2024", "Zzyzx Rovers", "Chelsea", 1, 0)],
        [_match("10", "Arsenal", "Chelsea", "1", "2", "2024-08-17 19:00:00")],
    )
    with pytest.raises(SourceError, match="Zzyzx Rovers.*aliases.toml"):
        matches.load(tmp_path, Aliases())


def test_season_without_understat_keeps_rows_and_unmapped_names(tmp_path):
    _season(tmp_path, 2014, [("16/08/14", "Burnley", "Chelsea", 1, 3)], None)
    _season(
        tmp_path,
        2024,
        [("17/08/2024", "Arsenal", "Chelsea", 1, 0)],
        [_match("10", "Arsenal", "Chelsea", "1", "2", "2024-08-17 19:00:00")],
    )
    # the 2014 file is old-format in reality; the modern builder is fine for the join
    loaded = matches.load(tmp_path, Aliases())
    early = loaded.matches.filter(loaded.matches["season"] == 2014)
    assert early["home"].to_list() == ["Burnley"]
    assert early["home_xg"][0] is None
    assert loaded.unmapped_kept == ("PL: Burnley",)
    assert loaded.joins[0].understat is None


def test_snapshot_hash_depends_on_content_only(tmp_path):
    from kevfit.snapshot import snapshot_hash

    a, b = tmp_path / "a", tmp_path / "b"
    for root in (a, b):
        _write(root / "fdcouk" / "PL" / "2024.csv", "x")
    assert snapshot_hash(a) == snapshot_hash(b)
    (b / "fdcouk" / "PL" / "2024.csv").write_text("y")
    assert snapshot_hash(a) != snapshot_hash(b)
