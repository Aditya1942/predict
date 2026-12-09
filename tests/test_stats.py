"""stats.team_strengths against synthetic leagues served through MockTransport (no network)."""

import json
import math
from datetime import UTC, date, datetime, timedelta

import httpx
import numpy as np
import pytest

import predict.stats as stats
from predict.find import Match, Team
from predict.http import CachedHttp
from predict.names import Aliases
from predict.stats import StatsUnavailable, UnmappedTeam, team_strengths

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
LAST_RESULT = date(2026, 12, 7)


# --- synthetic world ---


class Clock:
    def __init__(self) -> None:
        self.t = NOW

    def __call__(self) -> datetime:
        return self.t


class Web:
    """co.uk files by path, UEFA matches filtered like the real API; `down` fails every request."""

    def __init__(self) -> None:
        self.files: dict[str, str] = {}
        self.uefa: list[dict] = []
        self.down = False
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.down:
            raise httpx.ConnectError("down", request=request)
        if request.url.host == "match.uefa.com":
            q = request.url.params
            lo, hi = q["fromDate"], q["toDate"]
            comps = set(q.get_list("competitionId"))
            hits = [m for m in self.uefa if lo <= m["kickOffTime"]["date"] <= hi and m["competition"]["id"] in comps]
            offset, limit = int(q["offset"]), int(q["limit"])
            return httpx.Response(200, json=hits[offset : offset + limit])
        body = self.files.get(request.url.path)
        return httpx.Response(200, text=body) if body is not None else httpx.Response(404, text="Not Found")


class World:
    def __init__(self, tmp_path) -> None:
        self.web = Web()
        self.clock = Clock()
        self.cache_dir = tmp_path / "cache"
        self.http = CachedHttp(
            httpx.Client(transport=httpx.MockTransport(self.web)), db_path=":memory:", now=self.clock
        )
        self.aliases = Aliases()

    def strengths(self, home: str, away: str, competition: str = "PL", stage: str | None = None, **kw):
        match = Match(
            competition=competition,
            home=Team(1, home, home),
            away=Team(2, away, away),
            kickoff=NOW + timedelta(days=2),
            status="scheduled",
            stage=stage,
        )
        return team_strengths(
            match, kw.get("as_of", self.clock.t), http=self.http, cache_dir=self.cache_dir, aliases=self.aliases
        )


def season_dates(start_year: int, n: int) -> list[date]:
    first = date(start_year, 8, 10)
    last = LAST_RESULT if start_year == 2026 else date(start_year + 1, 5, 20)
    span = (last - first).days
    return [first + timedelta(days=round(i * span / max(n - 1, 1))) for i in range(n)]


def league_season(
    teams: dict[str, tuple[float, float]],
    start_year: int,
    rng: np.random.Generator,
    *,
    rounds: int,
    gamma: float = 1.25,
    xg: bool = True,
) -> list[tuple]:
    """Rows (date, home, away, hg, ag, hxg, axg): `rounds` double round robins with Poisson goals; xG = the true
    rates."""
    names = list(teams)
    pairs = [(h, a) for _ in range(rounds) for h in names for a in names if h != a]
    rows = []
    for day, (h, a) in zip(season_dates(start_year, len(pairs)), pairs, strict=True):
        lam = teams[h][0] * teams[a][1] * gamma
        mu = teams[a][0] * teams[h][1]
        hg, ag = int(rng.poisson(lam)), int(rng.poisson(mu))
        rows.append((day, h, a, hg, ag, lam if xg else None, mu if xg else None))
    return rows


def main_csv(code: str, rows: list[tuple]) -> str:
    lines = ["Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HxG,AxG"]
    for day, h, a, hg, ag, hxg, axg in rows:
        res = "H" if hg > ag else "A" if ag > hg else "D"
        xs = f"{hxg:.3f},{axg:.3f}" if hxg is not None else ","
        lines.append(f"{code},{day:%d/%m/%Y},15:00,{h},{a},{hg},{ag},{res},{xs}")
    return "\n".join(lines) + "\n"


def serve_league(web: Web, code: str, seasons: dict[int, list[tuple]]) -> None:
    for start, rows in seasons.items():
        web.files[f"/mmz4281/{start % 100:02d}{(start + 1) % 100:02d}/{code}.csv"] = main_csv(code, rows)


def normalised(raw: dict[str, tuple[float, float]]) -> dict[str, tuple[float, float]]:
    """True params with β's geometric mean at 1, the fit's convention (α absorbs the scale)."""
    g = math.exp(np.mean([math.log(b) for _, b in raw.values()]))
    return {t: (a * g, b / g) for t, (a, b) in raw.items()}


TRUE = normalised(
    {
        "Arsenal": (1.9, 0.70),
        "Chelsea": (1.6, 0.80),
        "Liverpool": (1.4, 0.90),
        "Everton": (1.3, 1.00),
        "Fulham": (1.2, 1.05),
        "Brentford": (1.1, 1.15),
        "Burnley": (1.0, 1.25),
        "Watford": (0.8, 1.40),
    }
)


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def serve_true_league(world: World, *, rounds: int, xg: bool, seed: int = 7) -> None:
    rng = np.random.default_rng(seed)
    serve_league(world.web, "E0", {y: league_season(TRUE, y, rng, rounds=rounds, xg=xg) for y in range(2023, 2027)})


# --- recovery ---


@pytest.mark.parametrize(("xg", "rounds", "tolerance"), [(True, 3, 0.1), (False, 6, 0.15)])
def test_recovers_known_strengths_from_a_synthetic_league(world, xg, rounds, tolerance):
    serve_true_league(world, rounds=rounds, xg=xg)
    for team, (alpha, beta) in TRUE.items():
        s = world.strengths(f"{team} FC", "Chelsea FC")
        assert s.home.attack == pytest.approx(alpha, rel=tolerance), team
        assert s.home.defence == pytest.approx(beta, rel=tolerance), team
        assert s.home_advantage == pytest.approx(1.25, rel=0.06)
        assert s.home.league_strength is None
        assert -0.3 <= s.rho <= 0.3
        assert s.data_as_of == {"E0": LAST_RESULT}
        assert s.warnings == ()


def test_xg_last6_comes_from_the_source(world):
    serve_true_league(world, rounds=3, xg=True)
    s = world.strengths("Arsenal FC", "Watford FC")
    assert s.home.xg_for_last6 is not None and s.home.xg_against_last6 is not None
    assert s.home.xg_for_last6 > s.away.xg_for_last6


def test_xg_last6_is_none_without_xg_columns(world):
    serve_true_league(world, rounds=1, xg=False)
    s = world.strengths("Arsenal FC", "Watford FC")
    assert (s.home.xg_for_last6, s.home.xg_against_last6) == (None, None)


def test_neutral_venue_has_no_home_advantage(world):
    serve_true_league(world, rounds=1, xg=True)
    assert world.strengths("Arsenal FC", "Chelsea FC", stage="FINAL").home_advantage == 1.0


def test_promoted_team_shrinks_toward_past_promoted_teams_not_the_league_average(world):
    """Two weak teams were promoted earlier in the window; this season's newcomer has two 1-1 draws, so its
    params come mostly from its prior: weak, like past promoted teams, not average."""
    rng = np.random.default_rng(3)
    core = {t: TRUE[t] for t in list(TRUE)[:7]}
    weak = (0.7, 1.7)
    serve_league(
        world.web,
        "E0",
        {
            2023: league_season({**core, "Oldtown": (1.0, 1.0)}, 2023, rng, rounds=4),
            2024: league_season({**core, "Upstart": weak}, 2024, rng, rounds=4),
            2025: league_season({**core, "Climber": weak}, 2025, rng, rounds=4),
            2026: league_season(core, 2026, rng, rounds=1)
            + [
                (date(2026, 9, 1), "Newcomer", "Chelsea", 1, 1, None, None),
                (date(2026, 10, 1), "Everton", "Newcomer", 1, 1, None, None),
            ],
        },
    )
    s = world.strengths("Newcomer FC", "Chelsea FC")
    average_attack = np.mean([world.strengths(f"{t} FC", "Chelsea FC").home.attack for t in core])
    assert s.home.attack < 0.85 * average_attack
    assert s.home.defence > 1.15


# --- fit cache ---


@pytest.fixture
def fit_calls(monkeypatch):
    calls = []
    real = stats.fit_league

    def counting(rows, **kw):
        calls.append(max(r.date for r in rows))
        return real(rows, **kw)

    monkeypatch.setattr(stats, "fit_league", counting)
    return calls


def test_fit_is_cached_by_league_and_latest_result_date(world, fit_calls):
    serve_true_league(world, rounds=1, xg=True)
    first = world.strengths("Arsenal FC", "Chelsea FC")
    saved = json.loads((world.cache_dir / "fits" / "E0.json").read_text())
    assert saved["latest"] == "2026-12-07"
    assert fit_calls == [LAST_RESULT]

    world.clock.t += timedelta(hours=7)  # current-season CSV expires and is refetched, unchanged
    assert world.strengths("Arsenal FC", "Chelsea FC") == first
    assert len(fit_calls) == 1

    rows = league_season(TRUE, 2026, np.random.default_rng(1), rounds=1)
    rows.append((date(2026, 12, 8), "Arsenal", "Chelsea", 5, 0, 3.0, 0.2))
    serve_league(world.web, "E0", {2026: rows})
    world.clock.t += timedelta(hours=7)
    later = world.strengths("Arsenal FC", "Chelsea FC")
    assert fit_calls == [LAST_RESULT, date(2026, 12, 8)]
    assert later.data_as_of == {"E0": date(2026, 12, 8)}
    assert later.home.attack > first.home.attack


def test_past_seasons_are_cached_forever_and_the_current_one_for_6h(world):
    serve_true_league(world, rounds=1, xg=True)
    world.strengths("Arsenal FC", "Chelsea FC")
    world.clock.t += timedelta(days=30)
    world.web.requests.clear()
    world.strengths("Arsenal FC", "Chelsea FC", as_of=NOW)
    assert [r.url.path for r in world.web.requests] == ["/mmz4281/2627/E0.csv"]


def test_source_down_uses_the_cached_fit_with_a_warning(world):
    serve_true_league(world, rounds=1, xg=True)
    fresh = world.strengths("Arsenal FC", "Chelsea FC")
    world.clock.t += timedelta(days=3)
    world.web.down = True
    later = world.strengths("Arsenal FC", "Chelsea FC")
    assert later.home == fresh.home
    [warning] = later.warnings
    assert warning.source == "stats"
    assert "football-data.co.uk" in warning.message
    assert "2026-12-07" in warning.message
    assert "5 days old" in warning.message


def test_source_down_with_a_cold_fit_cache_stops(world):
    world.web.down = True
    with pytest.raises(StatsUnavailable, match="football-data.co.uk"):
        world.strengths("Arsenal FC", "Chelsea FC")


def test_unmappable_team_stops_naming_source_and_name(world):
    serve_true_league(world, rounds=1, xg=True)
    with pytest.raises(UnmappedTeam, match=r"football-data\.co\.uk.*'Nowhere Rovers FC'.*\[football_data_couk\]"):
        world.strengths("Nowhere Rovers FC", "Chelsea FC")


def test_override_maps_a_name_fuzzy_matching_misses(world, tmp_path):
    serve_true_league(world, rounds=1, xg=True)
    path = tmp_path / "aliases.toml"
    path.write_text('[football_data_couk]\n"Watford" = "The Hornets FC"\n')
    world.aliases = Aliases.load(path)
    assert world.strengths("The Hornets FC", "Chelsea FC").home.attack < 1.0


# --- Champions League ---

ENG = normalised({"Arsenal": (1.9, 0.7), "Chelsea": (1.6, 0.8), "Everton": (1.3, 1.0), "Watford": (1.0, 1.4)})
POR = normalised({"Benfica": (2.0, 0.6), "Porto": (1.9, 0.65), "Braga": (1.4, 0.9), "Arouca": (1.0, 1.4)})
SHIFT = {"E0": (0.15, -0.15), "P1": (-0.15, 0.15)}  # log attack / defence shifts; net 0.3 vs −0.3
UEFA_GAMMA = 1.3


def uefa_team(club_id: str, name: str, country: str) -> dict:
    return {
        "id": club_id,
        "internationalName": name,
        "countryCode": country,
        "translations": {"displayOfficialName": {"EN": name}},
    }


def serve_uefa_world(world: World, *, n_games: int = 900, seed: int = 3) -> None:
    rng = np.random.default_rng(seed)
    serve_league(world.web, "E0", {y: league_season(ENG, y, rng, rounds=8) for y in range(2023, 2027)})
    serve_league(world.web, "P1", {y: league_season(POR, y, rng, rounds=8, xg=False) for y in range(2023, 2027)})
    clubs = [(n, "ENG", "E0", ab) for n, ab in ENG.items()] + [(n, "POR", "P1", ab) for n, ab in POR.items()]
    clubs.append(("Slavia Praha", "CZE", None, (1.2, 1.1)))
    ids = {c[0]: str(100 + i) for i, c in enumerate(clubs)}
    days = [date(2024, 7, 1) + timedelta(days=int(d)) for d in sorted(rng.integers(0, 880, n_games))]
    for k, day in enumerate(days):
        h, a = rng.choice(len(clubs), 2, replace=False)
        (hn, hc, hl, (ha, hb)), (an, ac, al, (aa, ab)) = clubs[h], clubs[a]
        hs, as_ = SHIFT.get(hl, (0.0, 0.0)), SHIFT.get(al, (0.0, 0.0))
        lam = ha * math.exp(hs[0]) * ab * math.exp(as_[1]) * UEFA_GAMMA
        mu = aa * math.exp(as_[0]) * hb * math.exp(hs[1])
        world.web.uefa.append(
            {
                "id": str(5000 + k),
                "status": "FINISHED",
                "seasonYear": str(day.year + 1 if day.month >= 7 else day.year),
                "kickOffTime": {"date": day.isoformat()},
                "competition": {"id": "1" if k % 2 else "14"},
                "homeTeam": uefa_team(ids[hn], hn, hc),
                "awayTeam": uefa_team(ids[an], an, ac),
                "score": {"regular": {"home": int(rng.poisson(lam)), "away": int(rng.poisson(mu))}},
                "round": {"mode": "GROUP"},
                "stadium": {"countryCode": hc},
            }
        )


def test_champions_league_applies_league_strength(world):
    serve_uefa_world(world)
    s = world.strengths("Arsenal FC", "Benfica", competition="CL")
    true_lam = ENG["Arsenal"][0] * math.exp(0.15) * POR["Benfica"][1] * math.exp(0.15) * UEFA_GAMMA
    true_mu = POR["Benfica"][0] * math.exp(-0.15) * ENG["Arsenal"][1] * math.exp(-0.15)
    assert s.home.attack * s.away.defence * s.home_advantage == pytest.approx(true_lam, rel=0.15)
    assert s.away.attack * s.home.defence == pytest.approx(true_mu, rel=0.15)
    assert s.home_advantage == pytest.approx(UEFA_GAMMA, rel=0.1)
    assert s.home.league_strength - s.away.league_strength == pytest.approx(0.6, abs=0.15)
    assert set(s.data_as_of) == {"E0", "P1", "uefa"}
    assert s.warnings == ()


def test_same_league_champions_league_match_keeps_domestic_ratio(world):
    serve_uefa_world(world)
    cl = world.strengths("Arsenal FC", "Watford FC", competition="CL")
    assert cl.home.league_strength == cl.away.league_strength
    assert cl.home.attack / cl.away.attack == pytest.approx(ENG["Arsenal"][0] / ENG["Watford"][0], rel=0.15)


def test_club_without_league_data_is_rated_from_uefa_results_with_a_warning(world):
    serve_uefa_world(world)
    s = world.strengths("Arsenal FC", "SK Slavia Praha", competition="CL")
    assert s.away.league_strength is None
    assert 0.3 < s.away.attack < 3 and 0.3 < s.away.defence < 3
    assert any("SK Slavia Praha" in w.message and "UEFA results only" in w.message for w in s.warnings)


def test_champions_league_final_is_neutral(world):
    serve_uefa_world(world, n_games=300)
    assert world.strengths("Arsenal FC", "Benfica", competition="CL", stage="FINAL").home_advantage == 1.0


def test_unknown_uefa_club_stops(world):
    serve_uefa_world(world, n_games=300)
    with pytest.raises(UnmappedTeam, match=r"UEFA.*'Nowhere Rovers FC'.*\[uefa\]"):
        world.strengths("Arsenal FC", "Nowhere Rovers FC", competition="CL")


def test_league_strength_fit_is_cached_and_reused_when_uefa_is_down(world):
    serve_uefa_world(world, n_games=300)
    fresh = world.strengths("Arsenal FC", "Benfica", competition="CL")
    saved = json.loads((world.cache_dir / "fits" / "uefa.json").read_text())
    assert set(saved["shifts"]) == {"E0", "P1"}
    world.clock.t += timedelta(days=2)
    world.web.down = True
    stale = world.strengths("Arsenal FC", "Benfica", competition="CL")
    assert (stale.home, stale.away, stale.rho) == (fresh.home, fresh.away, fresh.rho)
    messages = [w.message for w in stale.warnings]
    assert any(m.startswith("UEFA unreachable; using the cached League Strength fit") for m in messages)
    assert any("Premier League fit" in m for m in messages)


def test_league_strength_cold_cache_with_uefa_down_stops(world):
    serve_uefa_world(world, n_games=50)
    world.web.uefa = []
    world.web.down = True
    with pytest.raises(StatsUnavailable):
        world.strengths("Arsenal FC", "Benfica", competition="CL")


def test_league_strength_name_map_follows_overrides_over_fuzzy_lookalikes():
    """UEFA's "Paris" is PSG; the checked-in overrides must beat its exact fuzzy match with co.uk's "Paris FC"."""
    from predict._stats_uefa import Club

    names = ["Lyon", "Paris FC", "Paris SG"]
    psg = Club("52747", "Paris", "Paris Saint-Germain", "FRA")
    assert stats._bulk_couk_name(Aliases.load(), psg, names) == "Paris SG"
    assert stats._bulk_couk_name(Aliases(), psg, names) == "Paris FC"  # the trap the override exists for
    atleti = Club("50124", "Atleti", "Atlético de Madrid", "ESP")
    assert stats._bulk_couk_name(Aliases.load(), atleti, ["Ath Bilbao", "Ath Madrid", "Real Madrid"]) == "Ath Madrid"


def test_cached_rho_reads_the_fit_a_competition_uses(tmp_path):
    from predict._stats_fit import LeagueFit

    fit = LeagueFit(date(2026, 12, 8), 1.2, -0.07, {"Arsenal": (1.4, 0.8)}, {"Arsenal": None})
    stats._write(tmp_path / "fits" / "E0.json", stats._league_json("E0", fit))
    assert stats.cached_rho(tmp_path, "PL") == pytest.approx(-0.07)
    assert stats.cached_rho(tmp_path, "PD") is None  # no cached fit
    assert stats.cached_rho(tmp_path, "CL") is None
    assert stats.cached_rho(tmp_path, "XX") is None
