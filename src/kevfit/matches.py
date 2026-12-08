"""Raw files -> the Matches frame: one row per played league Match, football-data.co.uk joined to Understat.

football-data.co.uk is the authority for which Matches exist, their date, goals, shots and odds (Understat kickoffs
before 2020/21 are not UTC). Understat adds per-team xG, npxG, PPDA and deep. Join key: (league, season, home,
away), with football-data names mapped to Understat names through the shared alias table and fuzzy matcher.
"""

import csv
import io
import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import polars as pl

from kevfit.paths import LEAGUES, SEASONS, fdcouk_path, understat_path
from kevfit.snapshot import snapshot_hash
from predict.domain import Competition, Team
from predict.errors import SourceError
from predict.teams import Aliases, TeamResolver

ALIAS_SOURCE = "football_data_couk"  # [source.football_data_couk] maps football-data names to Understat names

# First column present wins: `Avg*` from 2019/20, `BbAv*` before.
_PRE = {
    "odds_home": ("AvgH", "BbAvH"),
    "odds_draw": ("AvgD", "BbAvD"),
    "odds_away": ("AvgA", "BbAvA"),
    "odds_over_2_5": ("Avg>2.5", "BbAv>2.5"),
    "odds_under_2_5": ("Avg<2.5", "BbAv<2.5"),
}
# Closing odds are a benchmark only, never a feature. Closing O/U 2.5 exists from 2019/20; 1X2 before that is
# Pinnacle only.
_CLOSING = {
    "close_home": ("AvgCH", "PSCH"),
    "close_draw": ("AvgCD", "PSCD"),
    "close_away": ("AvgCA", "PSCA"),
    "close_over_2_5": ("AvgC>2.5",),
    "close_under_2_5": ("AvgC<2.5",),
}
_SHOTS = {"home_shots": "HS", "away_shots": "AS", "home_shots_on_target": "HST", "away_shots_on_target": "AST"}

SCHEMA: dict[str, pl.DataType] = {
    "match_id": pl.String,
    "league": pl.String,
    "season": pl.Int32,
    "date": pl.Date,
    "home": pl.String,
    "away": pl.String,
    "home_goals": pl.Int32,
    "away_goals": pl.Int32,
    **{c: pl.Int32 for c in _SHOTS},
    **{c: pl.Float64 for c in _PRE},
    **{c: pl.Float64 for c in _CLOSING},
    "understat_id": pl.String,
    "placeholder": pl.Boolean,
    **{
        f"{side}_{metric}": dtype
        for side in ("home", "away")
        for metric, dtype in (
            ("xg", pl.Float64),
            ("npxg", pl.Float64),
            ("ppda_att", pl.Int32),
            ("ppda_def", pl.Int32),
            ("deep", pl.Int32),
        )
    },
}


@dataclass(frozen=True)
class SeasonJoin:
    league: str
    season: int
    fdcouk: int  # played Matches in the football-data file
    understat: int | None  # played Matches in the Understat file; None = no Understat file
    matched: int
    fdcouk_only: tuple[str, ...]  # "home v away" football-data Matches with no Understat Match
    understat_only: tuple[str, ...]  # Understat Matches with no football-data Match (dropped)
    placeholders: int


@dataclass(frozen=True)
class Loaded:
    snapshot: str
    matches: pl.DataFrame
    joins: tuple[SeasonJoin, ...]
    unmapped_kept: tuple[str, ...]  # football-data names only seen in seasons without Understat data


def load(raw: Path, aliases: Aliases | None = None) -> Loaded:
    """Every raw league-season present under `raw`, joined. Raises SourceError for a name that maps to nothing."""
    aliases = aliases or Aliases.load()
    frames: list[pl.DataFrame] = []
    joins: list[SeasonJoin] = []
    unmapped_kept: list[str] = []
    for league in LEAGUES:
        seasons = [s for s in SEASONS if fdcouk_path(raw, league, s).exists()]
        if not seasons:
            continue
        couk = {s: parse_fdcouk(fdcouk_path(raw, league, s).read_text(encoding="utf-8")) for s in seasons}
        understat = {
            s: parse_understat(understat_path(raw, league, s).read_text(encoding="utf-8"))
            for s in seasons
            if understat_path(raw, league, s).exists()
        }
        names, kept = _map_names(league, couk, understat, aliases)
        unmapped_kept += [f"{league.value}: {n}" for n in kept]
        for season in seasons:
            rows, join = _join_season(league, season, couk[season], understat.get(season), names)
            frames.append(pl.DataFrame(rows, schema=SCHEMA, orient="row") if rows else pl.DataFrame(schema=SCHEMA))
            joins.append(join)
    if not frames:
        raise FileNotFoundError(f"no football-data files under {raw}; run `kevfit fetch` first")
    matches = pl.concat(frames).sort(["date", "league", "home"])
    return Loaded(snapshot_hash(raw), matches, tuple(joins), tuple(unmapped_kept))


# ---- football-data.co.uk ----


@dataclass(frozen=True)
class CoukRow:
    date: date
    home: str
    away: str
    home_goals: int
    away_goals: int
    values: dict[str, float | int | None]  # shots, pre-match and closing odds


def parse_fdcouk(body: str) -> list[CoukRow]:
    """Played Matches in file order. Odds columns fall back across eras; a missing or empty value is None."""
    reader = csv.DictReader(io.StringIO(body.lstrip("﻿")))
    header = reader.fieldnames or []
    missing = [c for c in ("Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG") if c not in header]
    if missing:
        raise SourceError("football-data.co.uk", f"missing columns {', '.join(missing)}")
    if not any(c in header for c in _PRE["odds_home"]):
        raise SourceError("football-data.co.uk", "no pre-match 1X2 odds column (AvgH or BbAvH)")
    rows = []
    for raw in reader:
        get = {k: (v or "").strip() for k, v in raw.items() if k is not None}
        if not get.get("HomeTeam") or not get.get("FTHG"):
            continue  # blank trailing line or not played yet
        values: dict[str, float | int | None] = {}
        for column, sources in (_PRE | _CLOSING).items():
            values[column] = _first_float(get, sources)
        for column, source in _SHOTS.items():
            values[column] = int(get[source]) if get.get(source) else None
        rows.append(
            CoukRow(
                date=_couk_date(get["Date"]),
                home=get["HomeTeam"],
                away=get["AwayTeam"],
                home_goals=int(get["FTHG"]),
                away_goals=int(get["FTAG"]),
                values=values,
            )
        )
    return rows


def _first_float(get: dict[str, str], sources: tuple[str, ...]) -> float | None:
    for source in sources:
        if source in get:
            text = get[source]
            if not text:
                return None
            price = float(text)
            return price if price > 1.0 else None  # 0 / 1.0 are placeholders, not prices
    return None


def _couk_date(text: str) -> date:
    """dd/mm/yyyy, or dd/mm/yy in older files."""
    year_format = "%y" if len(text.rsplit("/", 1)[-1]) == 2 else "%Y"
    return datetime.strptime(text, f"%d/%m/{year_format}").date()


# ---- Understat ----


@dataclass(frozen=True)
class UnderstatMatch:
    id: str
    home: str
    away: str
    placeholder: bool
    home_stats: dict[str, float | int | None]  # xg, npxg, ppda_att, ppda_def, deep
    away_stats: dict[str, float | int | None]


def parse_understat(body: str) -> list[UnderstatMatch]:
    """Played Matches (`isResult`) with each side's `history` row joined on (team id, datetime).

    A placeholder Match (both sides' PPDA att and def = 0, e.g. Holstein Kiel v Bochum 2025-02-09) keeps its row
    but has xG, npxG, PPDA and deep set to None: its xG is just the goals.
    """
    try:
        payload = json.loads(body)
        history = {(str(team["id"]), row["date"]): row for team in payload["teams"].values() for row in team["history"]}
        out = []
        for raw in payload["dates"]:
            if not raw["isResult"]:  # unplayed, incl. Ligue 1 2019/20's abandoned Matches
                continue
            home_row = history[(str(raw["h"]["id"]), raw["datetime"])]
            away_row = history[(str(raw["a"]["id"]), raw["datetime"])]
            placeholder = _is_placeholder(home_row) and _is_placeholder(away_row)
            out.append(
                UnderstatMatch(
                    id=str(raw["id"]),
                    home=raw["h"]["title"],
                    away=raw["a"]["title"],
                    placeholder=placeholder,
                    home_stats=_stats(home_row, placeholder),
                    away_stats=_stats(away_row, placeholder),
                )
            )
    except (KeyError, TypeError, ValueError) as exc:
        raise SourceError("understat", f"unexpected payload: {exc!r}") from exc
    return out


def _is_placeholder(row: dict) -> bool:
    return row["ppda"]["att"] == 0 and row["ppda"]["def"] == 0


def _stats(row: dict, placeholder: bool) -> dict[str, float | int | None]:
    if placeholder:
        return dict.fromkeys(("xg", "npxg", "ppda_att", "ppda_def", "deep"))
    return {
        "xg": float(row["xG"]),
        "npxg": float(row["npxG"]),
        "ppda_att": int(row["ppda"]["att"]),
        "ppda_def": int(row["ppda"]["def"]),
        "deep": int(row["deep"]),
    }


# ---- names and join ----


def _map_names(
    league: Competition,
    couk: dict[int, list[CoukRow]],
    understat: dict[int, list[UnderstatMatch]],
    aliases: Aliases,
) -> tuple[dict[str, str], list[str]]:
    """football-data name -> Understat name over all of a league's seasons.

    A name that maps to nothing is an error, unless it only appears in seasons without Understat data: then it
    keeps its football-data name (it still feeds rating warm-up) and is reported.
    """
    understat_names = sorted({n for ms in understat.values() for m in ms for n in (m.home, m.away)})
    teams = [Team(id=i, name=n, short_name=n) for i, n in enumerate(understat_names, start=1)]
    by_id = {t.id: t.name for t in teams}
    couk_names = sorted({n for rows in couk.values() for r in rows for n in (r.home, r.away)})
    mapped = TeamResolver(teams, aliases).map_source_names(ALIAS_SOURCE, couk_names) if teams else {}
    covered = {n for s, rows in couk.items() if s in understat for r in rows for n in (r.home, r.away)}
    names: dict[str, str] = {}
    kept: list[str] = []
    errors: list[str] = []
    for name in couk_names:
        team_id = mapped.get(name)
        if team_id is not None:
            names[name] = by_id[team_id]
        elif name in covered:
            errors.append(name)
        else:
            names[name] = name
            kept.append(name)
    if errors:
        raise SourceError(
            "football-data.co.uk",
            f"{league.value}: no Understat team for {', '.join(map(repr, errors))}; "
            f"add them to [source.{ALIAS_SOURCE}] in aliases.toml",
        )
    return names, kept


def _join_season(
    league: Competition,
    season: int,
    couk: list[CoukRow],
    understat: list[UnderstatMatch] | None,
    names: dict[str, str],
) -> tuple[list[tuple], SeasonJoin]:
    by_pair = {(m.home, m.away): m for m in understat or []}
    if len(by_pair) != len(understat or []):
        raise SourceError("understat", f"{league.value} {season}: a home/away pair appears twice")
    rows: list[tuple] = []
    seen: set[tuple[str, str]] = set()
    fdcouk_only: list[str] = []
    for r in couk:
        home, away = names[r.home], names[r.away]
        if (home, away) in seen:
            raise SourceError("football-data.co.uk", f"{league.value} {season}: {home} v {away} appears twice")
        seen.add((home, away))
        m = by_pair.get((home, away))
        if m is None and understat is not None:
            fdcouk_only.append(f"{home} v {away}")
        rows.append(_row(league, season, r, home, away, m))
    understat_only = sorted(f"{h} v {a}" for (h, a) in by_pair if (h, a) not in seen)
    join = SeasonJoin(
        league=league.value,
        season=season,
        fdcouk=len(couk),
        understat=None if understat is None else len(understat),
        matched=len(couk) - len(fdcouk_only) if understat is not None else 0,
        fdcouk_only=tuple(fdcouk_only),
        understat_only=tuple(understat_only),
        placeholders=sum(1 for m in understat or [] if m.placeholder),
    )
    return rows, join


def _row(league: Competition, season: int, r: CoukRow, home: str, away: str, m: UnderstatMatch | None) -> tuple:
    stats = ("xg", "npxg", "ppda_att", "ppda_def", "deep")
    understat_values = (
        [None] * 12
        if m is None
        else [m.id, m.placeholder, *(m.home_stats[s] for s in stats), *(m.away_stats[s] for s in stats)]
    )
    return (
        f"{league.value}:{season}:{home}:{away}",
        league.value,
        season,
        r.date,
        home,
        away,
        r.home_goals,
        r.away_goals,
        *(r.values[c] for c in _SHOTS),
        *(r.values[c] for c in _PRE),
        *(r.values[c] for c in _CLOSING),
        *understat_values,
    )
