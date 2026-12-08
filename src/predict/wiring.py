"""Builds the real services: store, HTTP sources, team resolver, ratings and predictor."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

import httpx

from predict.config import Settings
from predict.domain import Competition
from predict.http import CachedHttp
from predict.news.research import ClaudeResearcher, DossierService
from predict.news.scoring import LocalKev
from predict.pipeline import Predictor
from predict.ratings import RatingsService
from predict.sources.clubelo import ClubElo
from predict.sources.football_data_couk import FootballDataCoUk
from predict.sources.football_data_org import FootballDataOrg
from predict.sources.fpl import Fpl
from predict.sources.league_xg import UnderstatWithBackup
from predict.sources.odds_api import OddsApi
from predict.sources.understat import Understat
from predict.store import Store
from predict.teams import Aliases, TeamResolver

_TIMEOUT = 30.0


def _nothing() -> None:
    pass


@dataclass(frozen=True)
class Services:
    store: Store
    fdo: FootballDataOrg
    resolver: TeamResolver
    ratings: RatingsService
    predictor: Predictor
    now: Callable[[], datetime]
    close: Callable[[], None] = _nothing
    odds: OddsApi | None = None
    kev: LocalKev | None = None


def build(
    settings: Settings, now: Callable[[], datetime], *, progress: Callable[[str], None] = lambda message: None
) -> Services:
    """Wire everything up. Fetches every Competition's team list (cached for a day) for the resolver.

    `progress` is told in words when a slow step (Claude research) starts.
    """
    store = Store(settings.predict_home / "predict.db")
    client = httpx.Client(timeout=_TIMEOUT, follow_redirects=True)

    def close() -> None:
        client.close()
        store.close()

    try:
        http = CachedHttp(store, client, now=now)
        fdo = FootballDataOrg(http, settings.football_data_org_token)
        teams = [team for comp in Competition for team in fdo.teams(comp)]
        aliases = Aliases.load()
        resolver = TeamResolver(teams, aliases)
        league_xg = UnderstatWithBackup(Understat(http), FootballDataCoUk(http), aliases)
        ratings = RatingsService(fdo, league_xg, ClubElo(http, store, now=now), resolver, now=now)
        odds = OddsApi(client, store, settings.odds_api_key, resolver, now=now) if settings.odds_api_key else None
        dossiers = DossierService(ClaudeResearcher(now=now, progress=progress), Fpl(http), resolver, store, now=now)
        kev = LocalKev(settings.kev_url, settings.kev_model) if settings.kev_url else None
        predictor = Predictor(
            fdo, ratings, resolver, store, odds, dossiers, kev, settings.claude_model, settings.kev_model, now=now
        )
    except BaseException:
        close()
        raise
    return Services(
        store=store,
        fdo=fdo,
        resolver=resolver,
        ratings=ratings,
        predictor=predictor,
        now=now,
        close=close,
        odds=odds,
        kev=kev,
    )
