"""prediction: the orchestrator (spec §4) and the composition root `build(settings, now)`.

`run_prediction` takes `Steps`: each module's interface with its dependencies already bound. `build` binds the
real ones; tests bind plain functions. Stop conditions propagate (nothing saved); everything else is a Warning.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date as Date
from datetime import datetime
from functools import partial
from importlib.metadata import PackageNotFoundError, version

import httpx

from predict import conclusion as conclusion_mod
from predict import find, goals, second_opinion, stats, team_news
from predict.claude import ClaudeFailed, SdkClaude
from predict.config import Settings
from predict.db import shared_database
from predict.history import History
from predict.http import CachedHttp
from predict.names import Aliases
from predict.schema import (
    KeyStats,
    Lineups,
    Match,
    Prediction,
    Score,
    SideKeyStats,
    SourceIds,
    TeamNews,
    Versions,
    Warning,
)

HTTP_TIMEOUT = 30.0

# `on_step` names, each sent once its step has finished (team_news also when skipped)
STEP_NAMES = ("find", "team_strength", "team_news", "second_opinion", "conclusion", "saved")


@dataclass(frozen=True)
class Steps:
    find_match: Callable[[str, datetime, Date | None, find.Chooser | None], find.Match]
    team_strengths: Callable[[find.Match, datetime], stats.Strengths]
    team_news: Callable[[find.Match, datetime], team_news.TeamNewsResult]
    second_opinion: Callable[[find.Match, datetime], second_opinion.SecondOpinionResult]
    conclusion: Callable[[Prediction], str]
    save: Callable[[Prediction], Prediction]
    claude_model: str


def run_prediction(
    steps: Steps,
    text: str,
    now: datetime,
    date: Date | None = None,
    *,
    no_news: bool = False,
    choose: find.Chooser | None = None,
    on_step: Callable[[str], None] | None = None,
) -> Prediction:
    """`on_step(name)` is told as each step finishes (`STEP_NAMES`); it is never told of a step that stopped."""
    step = on_step or (lambda name: None)
    match = steps.find_match(text, now, date, choose)
    step("find")
    strengths = steps.team_strengths(match, now)
    step("team_strength")
    news = _skipped_news() if no_news else steps.team_news(match, now)
    step("team_news")
    in_play = _in_play(match)
    markets, projected = goals.price(strengths, news.nudge, in_play)
    opinion = steps.second_opinion(match, now)
    step("second_opinion")

    doc = Prediction(
        schema_version=2,
        id=None,
        made_at=now,
        match=_match(match, opinion.api_football_id),
        markets=markets,
        projected_goals=projected,
        second_opinion=opinion.opinion,
        team_news=news.news,
        key_stats=SideKeyStats(home=_key_stats(strengths.home), away=_key_stats(strengths.away)),
        conclusion=None,
        warnings=[*match.warnings, *strengths.warnings, *news.warnings, *opinion.warnings],
        versions=Versions(
            app=_app_version(),
            claude_model=steps.claude_model,
            scorer_model=news.scorer_model,
            xi=stats.XI,
            window_seasons=stats.WINDOW_SEASONS,
            data_as_of=strengths.data_as_of,
        ),
        scorelines=goals.scorelines(projected.final, strengths.rho, in_play),
    )
    try:
        doc = doc.model_copy(update={"conclusion": steps.conclusion(doc)})
    except ClaudeFailed as exc:
        doc = doc.model_copy(update={"warnings": [*doc.warnings, Warning(source="conclusion", message=str(exc))]})
    step("conclusion")
    saved = steps.save(doc)
    step("saved")
    return saved


def _skipped_news() -> team_news.TeamNewsResult:
    return team_news.TeamNewsResult(
        news=TeamNews(lineups=Lineups(status="not_out", expected_at=None), factors=[]),
        nudge=goals.Nudge(),
        scorer_model=None,
        warnings=(Warning(source="team_news", message="Team News skipped (--no-news); stats only"),),
    )


def _in_play(match: find.Match) -> goals.InPlay | None:
    if match.status != "in_play" or match.score is None:
        return None
    return goals.InPlay(minute=match.minute or 0, home_goals=match.score[0], away_goals=match.score[1])


def _match(match: find.Match, api_football_id: int | None) -> Match:
    slug, name = find.COMPETITIONS[match.competition]
    return Match(
        competition=slug,
        competition_name=name,
        home=match.home.name,
        away=match.away.name,
        kickoff=match.kickoff,
        status=match.status,
        score=None if match.score is None else Score(home=match.score[0], away=match.score[1]),
        minute=match.minute,
        source_ids=SourceIds(football_data_org=match.football_data_org_id, api_football=api_football_id),
    )


def _key_stats(s: stats.TeamStrength) -> KeyStats:
    return KeyStats(
        attack=s.attack,
        defence=s.defence,
        xg_for_last6=s.xg_for_last6,
        xg_against_last6=s.xg_against_last6,
        league_strength=s.league_strength,
    )


def _app_version() -> str:
    try:
        return version("predict")
    except PackageNotFoundError:
        return "unknown"


# --- composition root ---


@dataclass(frozen=True)
class App:
    steps: Steps
    history: History
    resolve_team: Callable[[str, find.Chooser | None], find.Team]


def build(settings: Settings, now: datetime, *, fresh: bool = False, budget: object | None = None) -> App:
    """Wire the real adapters. `now` is the run's clock (fixed for the run). `budget`: paper betting's API-Football
    call budget, so Second Opinion's calls count against the day (None: not counted)."""
    client = httpx.Client(timeout=HTTP_TIMEOUT, follow_redirects=True)
    http = CachedHttp(client, db_path=settings.cache_dir / "http.db", now=lambda: now, fresh=fresh)
    claude = SdkClaude(settings.claude_model)
    scorers = (team_news.HttpKev(settings.kev_url, client), team_news.ClaudeScorer(SdkClaude(settings.scorer_model)))
    aliases = Aliases.load()
    history = History(shared_database())
    token = settings.football_data_org_token

    def find_match(text: str, now: datetime, date: Date | None, choose: find.Chooser | None) -> find.Match:
        return find.find_match(text, now, date, http=http, claude=claude, token=token, aliases=aliases, choose=choose)

    steps = Steps(
        find_match=find_match,
        team_strengths=partial(stats.team_strengths, http=http, cache_dir=settings.cache_dir, aliases=aliases),
        team_news=partial(
            team_news.team_news,
            claude=claude,
            scorers=scorers,
            cache_dir=settings.cache_dir,
            fresh=fresh,
            obscura_path=settings.obscura_path,
        ),
        second_opinion=partial(
            second_opinion.second_opinion,
            http=http,
            api_key=settings.api_football_key,
            aliases=aliases,
            budget=budget,  # type: ignore[arg-type]
        ),
        conclusion=partial(conclusion_mod.conclusion, claude=claude),
        save=history.save,
        claude_model=claude.model,
    )

    def resolve_team(text: str, choose: find.Chooser | None) -> find.Team:
        return find.resolve_team(text, http=http, token=token, aliases=aliases, choose=choose)

    return App(steps=steps, history=history, resolve_team=resolve_team)
