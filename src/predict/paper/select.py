"""select: which answers of one Match a Strategy backs at its Time Point. Pure.

Edge = probability × Price − 1. Order of filters: Markets (and `answers`) → Selection Rule → Odds Band → Bet Limit.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from predict.paper.strategy import (
    MARKETS,
    MATCH_RESULT,
    TOTAL_1_5,
    TOTAL_2_5,
    Accumulator,
    Agreement,
    Answer,
    DrawSpecialist,
    EdgeMin,
    LateOver15,
    LateUnder,
    NewsDriven,
    Steam,
    Strategy,
    Threshold,
)

ANSWERS: dict[str, tuple[str, ...]] = {
    MATCH_RESULT: ("home", "draw", "away"),
    TOTAL_1_5: ("over", "under"),
    TOTAL_2_5: ("over", "under"),
}


@dataclass(frozen=True)
class InPlayState:
    minute: int
    home_goals: int
    away_goals: int
    red_card: bool = False


@dataclass(frozen=True)
class Quote:
    """What a Strategy can see of one Match at its Time Point."""

    probs: Mapping[Answer, float]  # the model's; may be empty for Steam
    prices: Mapping[Answer, float | None]  # the Paper Bet's Bookmaker; None or absent = no Price (e.g. suspended)
    pinnacle_now: Mapping[Answer, float] = field(default_factory=dict)
    pinnacle_t24: Mapping[Answer, float] = field(default_factory=dict)
    second_opinion_picks: Mapping[str, str] = field(default_factory=dict)  # market -> answer
    nudge: tuple[float, float] = (1.0, 1.0)  # Team News multipliers (home, away)
    in_play: InPlayState | None = None


@dataclass(frozen=True)
class Choice:
    answer: Answer
    price: float
    prob: float | None
    edge: float | None


def select(strategy: Strategy, quote: Quote) -> list[Choice]:
    rule = strategy.selection
    if quote.in_play is not None and quote.in_play.red_card:
        return []
    chosen: list[tuple[float, Choice]] = []
    for market in (m for m in MARKETS if m in strategy.markets):
        candidates: list[tuple[float, Choice]] = []
        for answer in ((market, a) for a in ANSWERS[market]):
            if strategy.answers is not None and answer not in strategy.answers:
                continue
            price = quote.prices.get(answer)
            if price is None:
                continue
            prob = quote.probs.get(answer)
            edge = None if prob is None else prob * price - 1
            rank = _qualifies(rule, answer, price, prob, edge, quote)
            if rank is None or not _in_band(strategy.odds_band, price):
                continue
            candidates.append((rank, Choice(answer, price, prob, edge)))
        if strategy.bet_limit == "best" and candidates:
            candidates = [max(candidates, key=lambda c: c[0])]
        chosen += candidates
    return [c for _, c in chosen]


def _in_band(band: tuple[float, float] | None, price: float) -> bool:
    return band is None or band[0] <= price < band[1]


def _qualifies(
    rule, answer: Answer, price: float, prob: float | None, edge: float | None, quote: Quote
) -> float | None:
    """The answer's rank for the Bet Limit when it qualifies under `rule`, else None."""
    market, side = answer
    match rule:
        case Threshold(min_prob) | Accumulator(_, min_prob):
            return prob if prob is not None and prob >= min_prob else None
        case EdgeMin(min_edge):
            return _edge_at_least(edge, min_edge)
        case Agreement(min_edge):
            if quote.second_opinion_picks.get(market) != side or _our_pick(quote, market) != side:
                return None
            return _edge_at_least(edge, min_edge)
        case NewsDriven(min_nudge, min_edge):
            if max(abs(n - 1) for n in quote.nudge) < min_nudge - 1e-9:
                return None
            return _edge_at_least(edge, min_edge)
        case DrawSpecialist(min_gap):
            implied = _implied(quote, answer)
            if side != "draw" or prob is None or implied is None or prob - implied < min_gap - 1e-9:
                return None
            return edge
        case LateUnder(max_goals, min_edge):
            state = quote.in_play
            if state is None or answer != (TOTAL_2_5, "under") or state.home_goals + state.away_goals > max_goals:
                return None
            return _edge_at_least(edge, min_edge)
        case LateOver15(min_edge):
            state = quote.in_play
            if (
                state is None
                or answer != (TOTAL_1_5, "over")
                or (state.home_goals, state.away_goals) not in {(1, 0), (0, 1)}
            ):
                return None
            return _edge_at_least(edge, min_edge)
        case Steam(min_drop):
            before, now = quote.pinnacle_t24.get(answer), quote.pinnacle_now.get(answer)
            if before is None or now is None:
                return None
            drop = (before - now) / before
            return drop if drop >= min_drop - 1e-9 else None
    raise TypeError(f"unknown Selection Rule {rule!r}")


def _edge_at_least(edge: float | None, minimum: float) -> float | None:
    return edge if edge is not None and edge >= minimum - 1e-9 else None


def _our_pick(quote: Quote, market: str) -> str | None:
    probs = [(quote.probs.get((market, a)), a) for a in ANSWERS[market]]
    known = [(p, a) for p, a in probs if p is not None]
    return max(known, key=lambda pa: pa[0])[1] if known else None


def _implied(quote: Quote, answer: Answer) -> float | None:
    """The Bookmaker's normalised probability for `answer` from its own Prices for the whole Market."""
    market = answer[0]
    prices = [quote.prices.get((market, a)) for a in ANSWERS[market]]
    if any(p is None for p in prices):
        return None
    total = sum(1 / p for p in prices)
    return (1 / quote.prices[answer]) / total
