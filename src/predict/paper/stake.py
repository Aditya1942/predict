"""stake: how many rupees a Stake Rule puts on one Paper Bet, and when a Bust Rule stops the account."""

import math

from predict.paper.strategy import BankrollPct, FlatInr, FlatPct, Kelly, StakeRule


def stake(rule: StakeRule, *, free_bankroll: int, start: int, price: float, prob: float, bust_rule: str) -> int | None:
    raw = _raw(rule, free_bankroll=free_bankroll, start=start, price=price, prob=prob, bust_rule=bust_rule)
    if raw is None:
        return None
    rounded = _nearest_ten(raw)
    if rounded < 10:
        return None
    if bust_rule == "stop" and rounded > free_bankroll:
        return None
    return rounded


def is_bust(free_bankroll: int, open_bets: int) -> bool:
    """A stop account is finished when less than ₹10 is free and no bet is still open."""
    return free_bankroll < 10 and open_bets == 0


def _raw(rule: StakeRule, *, free_bankroll: int, start: int, price: float, prob: float, bust_rule: str) -> float | None:
    if isinstance(rule, FlatInr):
        return rule.inr
    if isinstance(rule, FlatPct):
        return start * rule.pct
    base = free_bankroll if bust_rule == "stop" else max(free_bankroll, round(start * 0.01))
    if isinstance(rule, BankrollPct):
        return rule.pct * base
    if isinstance(rule, Kelly):
        edge = prob * price - 1
        if edge <= 0:
            return None
        return rule.fraction * edge / (price - 1) * base
    return None


def _nearest_ten(amount: float) -> int:
    """Nearest ₹10, with a halfway case (15, 25, …) rounding up."""
    return math.floor(amount / 10 + 0.5) * 10
