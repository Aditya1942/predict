"""settle: whether a Paper Bet won, lost or was void, and what it pays.

Pure functions. A Match settles on the 90-minute score; extra time and penalties never count.
"""

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from predict.paper.strategy import MATCH_RESULT, TOTAL_1_5, TOTAL_2_5, Answer

type Outcome = Literal["won", "lost", "void"]

FINISHED: frozenset[str] = frozenset({"FT", "AET", "PEN"})
VOID: frozenset[str] = frozenset({"PST", "CANC", "ABD", "AWD", "WO"})


def outcome(answer: Answer, status: str, home90: int | None, away90: int | None) -> Outcome | None:
    if status in VOID:
        return "void"
    if status not in FINISHED:
        return None
    market, pick = answer
    if home90 is None or away90 is None:
        return None
    if market == MATCH_RESULT:
        if home90 > away90:
            actual = "home"
        elif home90 < away90:
            actual = "away"
        else:
            actual = "draw"
        return "won" if pick == actual else "lost"
    total = home90 + away90
    if market == TOTAL_1_5:
        over = total >= 2
    elif market == TOTAL_2_5:
        over = total >= 3
    else:
        raise ValueError(market)
    return "won" if (pick == "over") == over else "lost"


def payout(stake: int, price: float, outcome: Outcome) -> int:
    if outcome == "lost":
        return 0
    if outcome == "void":
        return stake
    amount = Decimal(stake) * Decimal(str(price))
    return int(amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _product(prices: Sequence[float]) -> float:
    price = 1.0
    for leg_price in prices:
        price *= leg_price
    return price


def accumulator(legs: Sequence[tuple[float, Outcome | None]]) -> tuple[Outcome | None, float]:
    prices = [price for price, _ in legs]
    if any(leg == "lost" for _, leg in legs):
        return ("lost", _product(prices))
    if any(leg is None for _, leg in legs):
        return (None, _product(prices))
    standing = [price for price, leg in legs if leg != "void"]
    if not standing:
        return ("void", 1.0)
    return ("won", _product(standing))
