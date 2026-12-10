"""model: the probabilities a Strategy sees at a Time Point (spec decision 8).

- T-24h / T-3h: stats only (no Claude, nothing saved to Prediction History).
- T-60m: one full Prediction (`full_prediction`, saved to Prediction History); `from_prediction` reads it.
- In play: stats + the T-60m Team News nudge, conditioned on score and minute.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime

from predict import find, goals
from predict.paper.select import InPlayState
from predict.paper.strategy import MATCH_RESULT, TOTAL_1_5, TOTAL_2_5, Answer
from predict.schema import Market, Prediction
from predict.stats import Strengths

_LINE_MARKET = {1.5: TOTAL_1_5, 2.5: TOTAL_2_5}


@dataclass(frozen=True)
class ModelDeps:
    find_match: Callable[[str, datetime, date | None], find.Match]
    team_strengths: Callable[[find.Match, datetime], Strengths]
    full_prediction: Callable[[str, datetime, date], Prediction] | None  # runs and saves a full Prediction


@dataclass(frozen=True)
class ModelResult:
    probs: dict[Answer, float]
    nudge: tuple[float, float]
    second_opinion: dict[str, str]  # market -> Second Opinion's pick, when it names one
    prediction_id: int | None = None


def pre_match(deps: ModelDeps, home: str, away: str, kickoff: datetime, now: datetime) -> ModelResult:
    strengths = deps.team_strengths(deps.find_match(_text(home, away), now, kickoff.date()), now)
    markets, _ = goals.price(strengths, goals.Nudge(), None)
    return ModelResult(probs=probs(markets), nudge=(1.0, 1.0), second_opinion={})


def in_play(
    deps: ModelDeps,
    home: str,
    away: str,
    kickoff: datetime,
    now: datetime,
    state: InPlayState,
    nudge: tuple[float, float],
) -> ModelResult:
    strengths = deps.team_strengths(deps.find_match(_text(home, away), now, kickoff.date()), now)
    live = goals.InPlay(minute=state.minute, home_goals=state.home_goals, away_goals=state.away_goals)
    markets, _ = goals.price(strengths, goals.Nudge(home=nudge[0], away=nudge[1]), live)
    return ModelResult(probs=probs(markets), nudge=nudge, second_opinion={})


def full(deps: ModelDeps, home: str, away: str, kickoff: datetime, now: datetime) -> ModelResult:
    if deps.full_prediction is None:
        raise RuntimeError("no full_prediction wired")
    return from_prediction(deps.full_prediction(_text(home, away), now, kickoff.date()))


def from_prediction(doc: Prediction) -> ModelResult:
    multiplier = doc.projected_goals.team_news_multiplier
    return ModelResult(
        probs=probs(doc.markets),
        nudge=(multiplier.home, multiplier.away),
        second_opinion=_second_opinion_picks(doc),
        prediction_id=doc.id,
    )


def probs(markets: list[Market]) -> dict[Answer, float]:
    out: dict[Answer, float] = {}
    for m in markets:
        key = MATCH_RESULT if m.market == "match_result" else _LINE_MARKET[m.line]
        for answer, p in m.probabilities.model_dump().items():
            out[(key, answer)] = p
    return out


def _second_opinion_picks(doc: Prediction) -> dict[str, str]:
    opinion = doc.second_opinion
    if opinion is None or opinion.status != "ok":
        return {}
    picks: dict[str, str] = {}
    for m in opinion.markets:
        if m.market == "match_result":
            ranked = sorted(m.probabilities.model_dump().items(), key=lambda kv: -kv[1])
            if ranked[0][1] > ranked[1][1]:  # a tie names no pick
                picks[MATCH_RESULT] = ranked[0][0]
        elif m.pick is not None and m.line in _LINE_MARKET:
            picks[_LINE_MARKET[m.line]] = m.pick
    return picks


def _text(home: str, away: str) -> str:
    return f"{home} v {away}"
