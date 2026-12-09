"""stats: Match -> Team Strength (spec §7). Hides football-data.co.uk + UEFA loaders, per-source name maps,
per-league time-decayed Dixon-Coles fits, the League Strength fit and the fit cache (~/.predict/cache/fits/).

League Match: both teams' α/β, γ and ρ come from that league's fit. Champions League Match: each club's domestic
α/β times its league's League Strength shifts, with the UEFA γ (1 at the final) and UEFA ρ. A club whose league
has no co.uk data is rated from its UEFA results alone (with a Warning).

Fit cache: `fits/<league>.json` keyed by the league's latest result date; `fits/uefa.json` keyed by the latest
UEFA result date, every league fit's date and the alias overrides. A source that is down falls back to the last
cached fit with a Warning; with no cached fit the run stops (StatsUnavailable).
"""

import hashlib
import json
import math
import os
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from predict import _stats_couk as couk
from predict import _stats_uefa as uefa_api
from predict._stats_fit import (
    WINDOW_SEASONS,
    XI,
    LeagueFit,
    UefaGame,
    fit_league,
    fit_league_strength,
)
from predict.errors import Stop
from predict.find import Match
from predict.http import CachedHttp, SourceError
from predict.names import SOURCE_ACCEPT, SOURCE_LEAD, Aliases, normalize, score
from predict.schema import Warning

__all__ = [
    "XI",
    "WINDOW_SEASONS",
    "TeamStrength",
    "Strengths",
    "UnmappedTeam",
    "StatsUnavailable",
    "team_strengths",
]

FIT_VERSION = 1  # bump to invalidate every cached fit when the model changes
LEAGUE_OF_COMPETITION = {"PL": "E0", "PD": "SP1", "BL1": "D1", "SA": "I1", "FL1": "F1"}
UEFA_WINDOW_START_MONTH = 6  # UEFA seasons start with June/July qualifiers


@dataclass(frozen=True)
class TeamStrength:
    attack: float  # effective α (League Strength shift already applied for Champions League Matches)
    defence: float  # effective β
    xg_for_last6: float | None  # key stats only
    xg_against_last6: float | None
    league_strength: float | None  # key stats only: this team's league net shift; None for league Matches


@dataclass(frozen=True)
class Strengths:
    """λ = home.attack · away.defence · home_advantage ; μ = away.attack · home.defence"""

    home: TeamStrength
    away: TeamStrength
    home_advantage: float  # γ; 1.0 at a neutral venue
    rho: float  # Dixon-Coles ρ
    data_as_of: dict[str, date]  # latest result date per league code used, and "uefa"
    warnings: tuple[Warning, ...] = ()  # e.g. stale fit because a source was down


class UnmappedTeam(Stop):
    """A stats-source team name that cannot be mapped; the message names the source and the name."""


class StatsUnavailable(Stop):
    """Cold fit cache while the source is down."""


def team_strengths(match: Match, as_of: datetime, *, http: CachedHttp, cache_dir: Path, aliases: Aliases) -> Strengths:
    fits = _Fits(http, cache_dir / "fits", as_of, aliases)
    if match.competition in LEAGUE_OF_COMPETITION:
        return _league_match(match, LEAGUE_OF_COMPETITION[match.competition], fits, aliases)
    if match.competition == "CL":
        return _champions_league_match(match, fits, aliases)
    raise ValueError(f"no stats for competition {match.competition!r}")


def cached_rho(cache_dir: Path, competition: str) -> float | None:
    """The Dixon-Coles ρ of the cached fit a `competition` (football-data.org code) Match uses, or None. Offline:
    for readers that need ρ after the fact (Scoreline Probabilities of v1 documents)."""
    folder = cache_dir / "fits"
    if competition in LEAGUE_OF_COMPETITION:
        fit = _read_league(folder / f"{LEAGUE_OF_COMPETITION[competition]}.json")
    elif competition == "CL":
        fit = _read_uefa(folder / "uefa.json")[1]
    else:
        return None
    return None if fit is None else fit.rho


# --- league Match ---


def _league_match(match: Match, code: str, fits: "_Fits", aliases: Aliases) -> Strengths:
    fit = fits.league(code)
    sides = [_domestic(fit, _couk_name(aliases, code, fit, team.name), None) for team in (match.home, match.away)]
    return Strengths(
        home=sides[0],
        away=sides[1],
        home_advantage=1.0 if match.neutral else fit.gamma,
        rho=fit.rho,
        data_as_of={code: fit.latest},
        warnings=fits.warnings({code}),
    )


def _couk_name(aliases: Aliases, code: str, fit: LeagueFit, canonical: str, fallback: str | None = None) -> str:
    found = aliases.find_in_source("football_data_couk", canonical, fit.teams) or fallback
    if found is None:
        raise UnmappedTeam(
            f"football-data.co.uk: no {couk.LEAGUES[code].name} team matches {canonical!r};"
            " add an override to [football_data_couk] in aliases.toml"
        )
    return found


def _domestic(fit: LeagueFit, name: str, shift: tuple[float, float] | None) -> TeamStrength:
    alpha, beta = fit.teams[name]
    xg = fit.xg_last6.get(name)
    a_shift, d_shift = shift if shift is not None else (0.0, 0.0)
    return TeamStrength(
        attack=alpha * math.exp(a_shift),
        defence=beta * math.exp(d_shift),
        xg_for_last6=xg[0] if xg else None,
        xg_against_last6=xg[1] if xg else None,
        league_strength=round(a_shift - d_shift, 3) if shift is not None else None,
    )


# --- Champions League Match ---


def _champions_league_match(match: Match, fits: "_Fits", aliases: Aliases) -> Strengths:
    strength = fits.uefa()
    sides: list[TeamStrength] = []
    leagues: set[str] = set()
    notes: list[Warning] = []
    for team in (match.home, match.away):
        club = _uefa_club(aliases, team.name, strength.clubs)
        if club is None:
            raise UnmappedTeam(f"UEFA: no club matches {team.name!r}; add an override to [uefa] in aliases.toml")
        code = couk.COUNTRY_LEAGUE.get(club["country"])
        if code is not None:
            fit = fits.league(code)
            name = _couk_name(aliases, code, fit, team.name, fallback=club.get("couk"))
            shift = tuple(strength.shifts.get(code, (0.0, 0.0)))
            sides.append(_domestic(fit, name, shift))
            leagues.add(code)
        elif club.get("rating") is not None:
            alpha, beta = club["rating"]
            sides.append(TeamStrength(alpha, beta, None, None, None))
            notes.append(
                Warning(
                    source="stats",
                    message=f"{team.name} has no domestic league data; rated from UEFA results only",
                )
            )
        else:
            raise StatsUnavailable(f"no rating for {team.name}: no domestic data and no UEFA results")
    as_of = {code: fits.league(code).latest for code in sorted(leagues)}
    as_of["uefa"] = strength.latest
    return Strengths(
        home=sides[0],
        away=sides[1],
        home_advantage=1.0 if match.neutral else strength.gamma,
        rho=strength.rho,
        data_as_of=as_of,
        warnings=fits.warnings(leagues) + tuple(notes),
    )


def _uefa_club(aliases: Aliases, canonical: str, clubs: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """The UEFA club for a canonical name: an [uefa] override pointing at it, else a clear fuzzy match among this
    season's Champions League clubs, else among every club in the window."""
    overrides = aliases.source.get("uefa", {})
    target = normalize(canonical)
    for club in clubs.values():
        if any(normalize(overrides.get(normalize(n), "")) == target for n in (club["name"], club["official"])):
            return club
    for pool in ([c for c in clubs.values() if c.get("ucl")], list(clubs.values())):
        scored = {c["id"]: max(score(canonical, c["name"]), score(canonical, c["official"])) for c in pool}
        best = _clear_best(scored)
        if best is not None:
            return clubs[best]
    return None


def _clear_best(scored: dict[str, float]) -> str | None:
    ranked = sorted(scored.items(), key=lambda kv: (-kv[1], kv[0]))
    if not ranked:
        return None
    runner_up = ranked[1][1] if len(ranked) > 1 else 0.0
    top, top_score = ranked[0]
    return top if top_score >= SOURCE_ACCEPT and top_score - runner_up >= SOURCE_LEAD else None


def _bulk_couk_name(aliases: Aliases, club: uefa_api.Club, couk_names: list[str]) -> str | None:
    """The co.uk name of a UEFA club in its own league, for the League Strength fit: names compared directly and
    through both sources' overrides (each maps to a canonical name). A co.uk override naming this club decides
    outright, so "Paris" (PSG) cannot fuzzy-match "Paris FC"."""
    u_over, c_over = aliases.source.get("uefa", {}), aliases.source.get("football_data_couk", {})
    u_keys = {club.name, club.official} | {v for n in (club.name, club.official) if (v := u_over.get(normalize(n)))}
    u_norm = {normalize(u) for u in u_keys}
    decided = [n for n in couk_names if normalize(n) in c_over and normalize(c_over[normalize(n)]) in u_norm]
    if len(decided) == 1:
        return decided[0]
    scored = {}
    for name in couk_names:
        keys = {name} | ({c_over[normalize(name)]} if normalize(name) in c_over else set())
        scored[name] = max(score(u, k) for u in u_keys for k in keys)
    return _clear_best(scored)


# --- fit cache ---


@dataclass(frozen=True)
class _UefaFit:
    latest: date
    gamma: float
    rho: float
    shifts: dict[str, tuple[float, float]]
    clubs: dict[str, dict[str, Any]]  # UEFA id -> name, official, country, couk|None, rating|None, ucl


class _Fits:
    """League and League Strength fits for one run: cached on disk by latest result date, refit when it moves,
    the cached fit (with a Warning) when the source is down."""

    def __init__(self, http: CachedHttp, folder: Path, as_of: datetime, aliases: Aliases) -> None:
        self._http = http
        self._folder = folder
        self._as_of = as_of
        self._aliases = aliases
        self._leagues: dict[str, LeagueFit] = {}
        self._stale: dict[str, tuple[str, date]] = {}  # league code or "uefa" -> (source, fit as-of)

    def warnings(self, match_leagues: set[str]) -> tuple[Warning, ...]:
        out = []
        for key in sorted(self._stale):
            source, latest = self._stale[key]
            if key == "uefa":
                what = "League Strength fit"
            elif key in match_leagues:
                what = f"{couk.LEAGUES[key].name} fit"
            else:
                continue
            age = (self._as_of.date() - latest).days
            out.append(
                Warning(
                    source="stats",
                    message=f"{source} unreachable; using the cached {what} as of {latest} ({age} days old)",
                )
            )
        others = [k for k in self._stale if k != "uefa" and k not in match_leagues]
        if others:
            out.append(
                Warning(
                    source="stats",
                    message=f"{couk.SOURCE} unreachable; League Strength used cached fits for {len(others)}"
                    f" other leagues ({', '.join(sorted(others))})",
                )
            )
        return tuple(out)

    def league(self, code: str) -> LeagueFit:
        if code in self._leagues:
            return self._leagues[code]
        path = self._folder / f"{code}.json"
        cached = _read_league(path)
        try:
            loaded = couk.load_league(self._http, code, self._as_of.date())
        except SourceError:
            loaded = None
        fit: LeagueFit | None = None
        if loaded is not None and loaded.rows:
            latest = max(r.date for r in loaded.rows)
            if cached is not None and cached.latest == latest:
                fit = cached
            elif not loaded.stale or cached is None:
                fit = fit_league(loaded.rows, use_xg=couk.LEAGUES[code].top5)
                _write(path, _league_json(code, fit))
        if fit is None:
            fit = cached
        if fit is None:
            raise StatsUnavailable(
                f"{couk.SOURCE} is unreachable and there is no cached {couk.LEAGUES[code].name} fit; try again later"
            )
        if loaded is None or loaded.stale:
            self._stale[code] = (couk.SOURCE, fit.latest)
        self._leagues[code] = fit
        return fit

    def uefa(self) -> _UefaFit:
        path = self._folder / "uefa.json"
        cached_key, cached = _read_uefa(path)
        start = date(couk.season_start(self._as_of.date()) - (WINDOW_SEASONS - 1), UEFA_WINDOW_START_MONTH, 1)
        try:
            loaded = uefa_api.load_results(self._http, start, self._as_of)
        except SourceError:
            loaded = None
        if loaded is not None and loaded.results:
            leagues: dict[str, LeagueFit] = {}
            for code in couk.LEAGUES:
                try:
                    leagues[code] = self.league(code)
                except StatsUnavailable:
                    continue  # its clubs are rated from UEFA results alone
            key = {
                "version": FIT_VERSION,
                "uefa": max(r.date for r in loaded.results).isoformat(),
                "leagues": {code: fit.latest.isoformat() for code, fit in sorted(leagues.items())},
                "aliases": self._alias_digest(),
            }
            if cached is not None and cached_key == key and not loaded.stale:
                return cached
            if not loaded.stale or cached is None:
                fit = self._fit_uefa(loaded.results, leagues)
                _write(path, _uefa_json(key, fit))
                if loaded.stale:
                    self._stale["uefa"] = (uefa_api.SOURCE, fit.latest)
                return fit
        if cached is None:
            raise StatsUnavailable(f"the {uefa_api.SOURCE} match API is unreachable and there is no cached fit")
        self._stale["uefa"] = (uefa_api.SOURCE, cached.latest)
        return cached

    def _fit_uefa(self, results: list[uefa_api.Result], leagues: dict[str, LeagueFit]) -> _UefaFit:
        clubs: dict[str, dict[str, Any]] = {}
        names_by_league = {code: sorted(fit.teams) for code, fit in leagues.items()}
        latest_ucl = max((r.season_year for r in results if r.competition == "1"), default=None)
        for r in results:
            for club in (r.home, r.away):
                entry = clubs.get(club.id)
                if entry is None:
                    code = couk.COUNTRY_LEAGUE.get(club.country)
                    name = (
                        _bulk_couk_name(self._aliases, club, names_by_league[code]) if code in names_by_league else None
                    )
                    entry = clubs[club.id] = {
                        "id": club.id,
                        "name": club.name,
                        "official": club.official,
                        "country": club.country,
                        "league": code if name is not None else None,
                        "couk": name,
                        "rating": None,
                        "ucl": False,
                    }
                if r.competition == "1" and r.season_year == latest_ucl:
                    entry["ucl"] = True
        rated = {
            cid: (*leagues[c["league"]].teams[c["couk"]], c["league"])
            for cid, c in clubs.items()
            if c["league"] is not None
        }
        means = {
            code: (
                sum(math.log(a) for a, _ in fit.teams.values()) / len(fit.teams),
                sum(math.log(b) for _, b in fit.teams.values()) / len(fit.teams),
            )
            for code, fit in leagues.items()
        }
        games = [UefaGame(r.date, r.home.id, r.away.id, r.home_goals, r.away_goals, r.neutral) for r in results]
        fit = fit_league_strength(games, rated, means)
        for cid, rating in fit.unrated.items():
            clubs[cid]["rating"] = list(rating)
        return _UefaFit(max(r.date for r in results), fit.gamma, fit.rho, fit.shifts, clubs)

    def _alias_digest(self) -> str:
        relevant = {s: dict(sorted(self._aliases.source.get(s, {}).items())) for s in ("football_data_couk", "uefa")}
        return hashlib.sha256(json.dumps(relevant, sort_keys=True).encode()).hexdigest()[:16]


def _league_json(code: str, fit: LeagueFit) -> dict[str, Any]:
    return {
        "version": FIT_VERSION,
        "league": code,
        "latest": fit.latest.isoformat(),
        "gamma": fit.gamma,
        "rho": fit.rho,
        "teams": {name: list(ab) for name, ab in sorted(fit.teams.items())},
        "xg_last6": {name: (list(xg) if xg else None) for name, xg in sorted(fit.xg_last6.items())},
    }


def _read_league(path: Path) -> LeagueFit | None:
    data = _read(path)
    if data is None:
        return None
    try:
        return LeagueFit(
            latest=date.fromisoformat(data["latest"]),
            gamma=float(data["gamma"]),
            rho=float(data["rho"]),
            teams={name: (float(a), float(b)) for name, (a, b) in data["teams"].items()},
            xg_last6={name: (tuple(xg) if xg else None) for name, xg in data["xg_last6"].items()},
        )
    except (KeyError, TypeError, ValueError):
        return None


def _uefa_json(key: dict[str, Any], fit: _UefaFit) -> dict[str, Any]:
    return {
        "version": FIT_VERSION,
        "key": key,
        "latest": fit.latest.isoformat(),
        "gamma": fit.gamma,
        "rho": fit.rho,
        "shifts": {code: list(ad) for code, ad in sorted(fit.shifts.items())},
        "clubs": fit.clubs,
    }


def _read_uefa(path: Path) -> tuple[dict[str, Any] | None, _UefaFit | None]:
    data = _read(path)
    if data is None:
        return None, None
    try:
        fit = _UefaFit(
            latest=date.fromisoformat(data["latest"]),
            gamma=float(data["gamma"]),
            rho=float(data["rho"]),
            shifts={code: (float(a), float(d)) for code, (a, d) in data["shifts"].items()},
            clubs=data["clubs"],
        )
    except (KeyError, TypeError, ValueError):
        return None, None
    return data.get("key"), fit


def _read(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("version") == FIT_VERSION else None


def _write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)
