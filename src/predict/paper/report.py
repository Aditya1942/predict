"""report: how each Paper Account is doing (spec decision 18) and the month-1 pass mark (spec Goal).

Staked and ROI count won and lost bets only (void Stakes came back, open ones aren't decided). Replayed bets are
left out unless asked for. CLV = Price / Closing Price − 1, pre-match bets with a Closing Price only.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from predict.paper.store import Account, Bet, MissedRow, PaperStore

PASS_MIN_SETTLED = 100
AGE_BUCKETS = (("<60m", 0, 3600), ("60-180m", 3600, 10800), (">180m", 10800, None))


@dataclass(frozen=True)
class AccountReport:
    account_id: int
    strategy_id: str
    headline: str | None
    start: int
    bets: int
    settled: int
    won: int
    lost: int
    void: int
    staked: int
    profit: int
    roi: float | None
    hit_rate: float | None
    bankroll: int
    max_drawdown: int
    mean_clv: float | None
    roi_by_price_age: dict[str, float | None]
    bust_at: datetime | None

    @property
    def passes(self) -> bool:
        """The month-1 pass mark: ≥ 100 settled, ROI > 0, mean CLV > 0."""
        return (
            self.settled >= PASS_MIN_SETTLED
            and self.roi is not None
            and self.roi > 0
            and self.mean_clv is not None
            and self.mean_clv > 0
        )


def account_report(
    store: PaperStore, account: Account, *, include_replay: bool = False, bets: list[Bet] | None = None
) -> AccountReport:
    """`bets`: the account's bets when already loaded (`report` loads every account's in one query)."""
    bets = [b for b in (store.bets(account.id) if bets is None else bets) if include_replay or not b.replay]
    decided = [b for b in bets if b.status in ("won", "lost")]
    counts = Counter(b.status for b in bets)
    staked = sum(b.stake for b in decided)
    profit = sum(_profit(b) for b in decided)
    clvs = [b.price / b.closing_price - 1 for b in decided if b.closing_price]
    return AccountReport(
        account_id=account.id,
        strategy_id=account.strategy_id,
        headline=account.headline,
        start=account.start,
        bets=len(bets),
        settled=len([b for b in bets if b.status != "open"]),
        won=counts["won"],
        lost=counts["lost"],
        void=counts["void"],
        staked=staked,
        profit=profit,
        roi=profit / staked if staked else None,
        hit_rate=counts["won"] / len(decided) if decided else None,
        bankroll=account.start + sum(_profit(b) for b in bets if b.status != "open"),
        max_drawdown=_max_drawdown(account.start, bets),
        mean_clv=sum(clvs) / len(clvs) if clvs else None,
        roi_by_price_age={name: _roi([b for b in decided if _in_age(b, lo, hi)]) for name, lo, hi in AGE_BUCKETS},
        bust_at=account.bust_at,
    )


def report(store: PaperStore, *, headline_only: bool = False, include_replay: bool = False) -> list[AccountReport]:
    accounts = [a for a in store.accounts() if not headline_only or a.headline]
    by_account: dict[int, list[Bet]] = {}
    for b in store.bets():
        by_account.setdefault(b.account_id, []).append(b)
    return [account_report(store, a, include_replay=include_replay, bets=by_account.get(a.id, [])) for a in accounts]


def bankroll_curve(store: PaperStore, account: Account) -> list[tuple[datetime, int]]:
    """Bankroll after each settled bet, in settlement order, starting from the account's creation."""
    points = [(account.created_at, account.start)]
    for b in _settled_in_order(store.bets(account.id)):
        points.append((b.settled_at, points[-1][1] + _profit(b)))  # type: ignore[arg-type]
    return points


def missed_by_day(rows: list[MissedRow]) -> dict[str, Counter]:
    out: dict[str, Counter] = {}
    for r in rows:
        out.setdefault(r.at.date().isoformat(), Counter())[r.reason] += 1
    return out


def _profit(b: Bet) -> int:
    return (b.payout or 0) - b.stake


def _roi(bets: list[Bet]) -> float | None:
    staked = sum(b.stake for b in bets)
    return sum(_profit(b) for b in bets) / staked if staked else None


def _in_age(b: Bet, lo: int, hi: int | None) -> bool:
    return b.price_age_s is not None and b.price_age_s >= lo and (hi is None or b.price_age_s < hi)


def _settled_in_order(bets: list[Bet]) -> list[Bet]:
    settled = [b for b in bets if b.status != "open" and not b.replay and b.settled_at is not None]
    return sorted(settled, key=lambda b: (b.settled_at, b.id))


def _max_drawdown(start: int, bets: list[Bet]) -> int:
    bankroll = peak = start
    worst = 0
    for b in _settled_in_order(bets):
        bankroll += _profit(b)
        peak = max(peak, bankroll)
        worst = max(worst, peak - bankroll)
    return worst
