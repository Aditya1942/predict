"""strategy: the Strategy rules a Paper Account follows, the full grid of them, and the Headline Strategies.

Pure data. An answer is `(market, answer)`, e.g. `("total_goals_2_5", "over")` or `("match_result", "draw")`.
"""

from dataclasses import dataclass
from enum import StrEnum
from itertools import product

MATCH_RESULT = "match_result"
TOTAL_1_5 = "total_goals_1_5"
TOTAL_2_5 = "total_goals_2_5"
MARKETS = (MATCH_RESULT, TOTAL_1_5, TOTAL_2_5)
_SHORT = {MATCH_RESULT: "mr", TOTAL_1_5: "tg15", TOTAL_2_5: "tg25"}

type Answer = tuple[str, str]


class TimePoint(StrEnum):
    T24H = "T24H"
    T3H = "T3H"
    T60M = "T60M"
    HT = "HT"
    M60 = "M60"
    M75 = "M75"

    @property
    def in_play(self) -> bool:
        return self in (TimePoint.HT, TimePoint.M60, TimePoint.M75)


PRE_MATCH = (TimePoint.T24H, TimePoint.T3H, TimePoint.T60M)
IN_PLAY = (TimePoint.HT, TimePoint.M60, TimePoint.M75)


# --- Selection Rules ---


@dataclass(frozen=True)
class Threshold:
    min_prob: float

    def slug(self) -> str:
        return f"thr{self.min_prob:g}"


@dataclass(frozen=True)
class EdgeMin:
    min_edge: float

    def slug(self) -> str:
        return f"edge{self.min_edge:g}"


@dataclass(frozen=True)
class Agreement:
    """Our Pick = Second Opinion Pick, and Edge at least `min_edge`."""

    min_edge: float

    def slug(self) -> str:
        return f"agree{self.min_edge:g}"


@dataclass(frozen=True)
class NewsDriven:
    """Team News moved either side's Projected Goals by at least `min_nudge`, and Edge at least `min_edge`."""

    min_nudge: float
    min_edge: float

    def slug(self) -> str:
        return f"news{self.min_nudge:g}-{self.min_edge:g}"


@dataclass(frozen=True)
class DrawSpecialist:
    """Draw only, when model Draw% − implied Draw% ≥ `min_gap`."""

    min_gap: float

    def slug(self) -> str:
        return f"draw{self.min_gap:g}"


@dataclass(frozen=True)
class LateUnder:
    """In play: Under 2.5 when at most `max_goals` have been scored, Edge at least `min_edge`."""

    max_goals: int
    min_edge: float

    def slug(self) -> str:
        return f"lateunder{self.max_goals}-{self.min_edge:g}"


@dataclass(frozen=True)
class LateOver15:
    """In play: Over 1.5 when the score is 1–0 or 0–1, Edge at least `min_edge`."""

    min_edge: float

    def slug(self) -> str:
        return f"lateover15-{self.min_edge:g}"


@dataclass(frozen=True)
class Steam:
    """Pinnacle's Price for an answer dropped at least `min_drop` since T-24h. No model."""

    min_drop: float

    def slug(self) -> str:
        return f"steam{self.min_drop:g}"


@dataclass(frozen=True)
class Accumulator:
    """The day's `legs` highest-probability answers of at least `min_prob`, from different Matches."""

    legs: int
    min_prob: float

    def slug(self) -> str:
        return f"acca{self.legs}x{self.min_prob:g}"


type Selection = (
    Threshold | EdgeMin | Agreement | NewsDriven | DrawSpecialist | LateUnder | LateOver15 | Steam | Accumulator
)


# --- Stake Rules ---


@dataclass(frozen=True)
class FlatPct:
    """A share of the starting Bankroll."""

    pct: float

    def slug(self) -> str:
        return f"flat{self.pct:g}"


@dataclass(frozen=True)
class BankrollPct:
    """A share of the current Bankroll."""

    pct: float

    def slug(self) -> str:
        return f"roll{self.pct:g}"


@dataclass(frozen=True)
class Kelly:
    fraction: float

    def slug(self) -> str:
        return f"kelly{self.fraction:g}"


@dataclass(frozen=True)
class FlatInr:
    inr: int

    def slug(self) -> str:
        return f"inr{self.inr}"


type StakeRule = FlatPct | BankrollPct | Kelly | FlatInr


@dataclass(frozen=True)
class Strategy:
    markets: tuple[str, ...]  # in MARKETS order
    selection: Selection
    time_point: TimePoint
    odds_band: tuple[float, float] | None  # [lo, hi); None = any
    bet_limit: str  # "best" | "all"
    stake_rule: StakeRule
    bust_rule: str  # "stop" | "negative"
    answers: tuple[Answer, ...] | None = None  # only these answers; None = any in `markets`
    headline: str | None = None

    @property
    def id(self) -> str:
        markets = "+".join(_SHORT[m] for m in self.markets)
        if self.answers is not None:
            markets += ":" + "+".join(f"{_SHORT[m]}.{a}" for m, a in self.answers)
        band = "any" if self.odds_band is None else f"{self.odds_band[0]:g}-{self.odds_band[1]:g}"
        return "|".join(
            (
                markets,
                self.selection.slug(),
                self.time_point.value,
                band,
                self.bet_limit,
                self.stake_rule.slug(),
                self.bust_rule,
            )
        )


# --- the grid ---

MARKET_SETS = ((MATCH_RESULT,), (TOTAL_1_5,), (TOTAL_2_5,), MARKETS)
BASE_SELECTIONS: tuple[Selection, ...] = (
    Threshold(0.8),
    Threshold(0.9),
    EdgeMin(0.03),
    EdgeMin(0.05),
    EdgeMin(0.10),
)
ODDS_BANDS = (None, (1.2, 1.5), (1.5, 2.0), (2.0, 3.5))
BET_LIMITS = ("best", "all")
STAKE_RULES: tuple[StakeRule, ...] = (FlatPct(0.02), BankrollPct(0.02), Kelly(0.25), FlatInr(100), FlatInr(500))
BUST_RULES = ("stop", "negative")

# family Selection Rule -> its Markets and the Time Points it can run at
FAMILIES: tuple[tuple[Selection, tuple[str, ...], tuple[TimePoint, ...]], ...] = (
    (Agreement(0.03), MARKETS, (TimePoint.T60M,)),
    (NewsDriven(0.10, 0.0), MARKETS, (TimePoint.T60M,)),
    (DrawSpecialist(0.05), (MATCH_RESULT,), PRE_MATCH),
    (LateUnder(1, 0.05), (TOTAL_2_5,), (TimePoint.M60, TimePoint.M75)),
    (LateOver15(0.0), (TOTAL_1_5,), (TimePoint.M60,)),
    (Steam(0.08), MARKETS, (TimePoint.T3H, TimePoint.T60M)),
    (Accumulator(3, 0.8), MARKETS, PRE_MATCH),
)


def _valid(selection: Selection, stake_rule: StakeRule) -> bool:
    """Kelly needs an Edge; rules that never look at the Price's fairness can't use it."""
    return not (isinstance(stake_rule, Kelly) and isinstance(selection, Threshold | Steam | Accumulator))


def grid() -> list[Strategy]:
    """Every Strategy from the spec's dimensions, base rules first, then the families. Headline Strategies are
    added by `all_strategies`."""
    out: list[Strategy] = []
    for markets, selection, tp, band, limit, stake, bust in product(
        MARKET_SETS, BASE_SELECTIONS, tuple(TimePoint), ODDS_BANDS, BET_LIMITS, STAKE_RULES, BUST_RULES
    ):
        if _valid(selection, stake):
            out.append(Strategy(markets, selection, tp, band, limit, stake, bust))
    for selection, markets, tps in FAMILIES:
        for tp, stake, bust in product(tps, STAKE_RULES, BUST_RULES):
            if _valid(selection, stake):
                out.append(Strategy(markets, selection, tp, None, "best", stake, bust))
    return out


def _headline(
    name: str,
    markets: tuple[str, ...],
    selection: Selection,
    tp: TimePoint,
    stake: StakeRule,
    answers: tuple[Answer, ...] | None = None,
) -> Strategy:
    return Strategy(markets, selection, tp, None, "best", stake, "stop", answers=answers, headline=name)


# fixed before day 1 (spec decision 5); only these count as evidence
HEADLINE: tuple[Strategy, ...] = (
    _headline("H1", MARKETS, EdgeMin(0.05), TimePoint.T60M, Kelly(0.25)),
    _headline("H2", MARKETS, EdgeMin(0.10), TimePoint.T60M, FlatPct(0.02)),
    _headline("H3", (MATCH_RESULT,), Threshold(0.8), TimePoint.T60M, FlatPct(0.02)),
    _headline("H4", (TOTAL_1_5,), Threshold(0.9), TimePoint.T60M, FlatPct(0.02), answers=((TOTAL_1_5, "over"),)),
    _headline("H5", (TOTAL_2_5,), EdgeMin(0.05), TimePoint.T3H, FlatPct(0.02)),
    _headline("H6", (MATCH_RESULT,), DrawSpecialist(0.05), TimePoint.T60M, FlatPct(0.01)),
    _headline("H7", MARKETS, Agreement(0.03), TimePoint.T60M, FlatPct(0.02)),
    _headline("H8", (TOTAL_2_5,), LateUnder(1, 0.05), TimePoint.M75, FlatPct(0.02)),
    _headline("H9", MARKETS, Steam(0.08), TimePoint.T60M, FlatPct(0.02)),
    _headline("H10", MARKETS, Accumulator(3, 0.8), TimePoint.T60M, FlatPct(0.01)),
)


def all_strategies() -> list[Strategy]:
    """The grid plus the Headline Strategies; a grid Strategy with a Headline's id is replaced by the Headline."""
    headline = {s.id: s for s in HEADLINE}
    out = [headline.pop(s.id, s) for s in grid()]
    return out + list(headline.values())
