"""The Paper page's API (paper betting spec, decision 18): leaderboard, one account, Missed by day."""

from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query

from predict.paper.report import AccountReport, account_report, bankroll_curve, missed_by_day, report
from predict.paper.store import Bet, PaperStore
from predict.paper.strategy import Strategy, all_strategies

SORTS = {
    "roi": lambda r: (r.roi is not None, r.roi or 0),
    "profit": lambda r: r.profit,
    "bets": lambda r: r.bets,
    "clv": lambda r: (r.mean_clv is not None, r.mean_clv or 0),
    "bankroll": lambda r: r.bankroll,
}


def paper_router(store: PaperStore) -> APIRouter:
    router = APIRouter(prefix="/api/paper")
    strategies = {s.id: s for s in all_strategies()}

    @router.get("/accounts")
    def accounts(
        headline: bool = False,
        time_point: str | None = None,
        market: str | None = None,
        min_bets: int = 0,
        sort: Literal["roi", "profit", "bets", "clv", "bankroll"] = "roi",
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> dict[str, Any]:
        rows = []
        for r in report(store, headline_only=headline):
            s = strategies.get(r.strategy_id)
            if time_point and (s is None or s.time_point.value != time_point):
                continue
            if market and (s is None or market not in s.markets):
                continue
            if r.bets < min_bets:
                continue
            rows.append((r, s))
        rows.sort(key=lambda rs: SORTS[sort](rs[0]), reverse=True)
        page = rows[offset : offset + limit]
        return {"items": [_summary(r, s) for r, s in page], "total": len(rows)}

    @router.get("/accounts/{account_id}")
    def account(account_id: int) -> dict[str, Any]:
        found = next((a for a in store.accounts() if a.id == account_id), None)
        if found is None:
            raise HTTPException(404, f"no Paper Account {account_id}")
        r = account_report(store, found)
        return {
            **_summary(r, strategies.get(found.strategy_id)),
            "curve": [{"at": at.isoformat(), "bankroll": b} for at, b in bankroll_curve(store, found)],
            "paper_bets": [_bet(b) for b in reversed(store.bets(account_id))],
        }

    @router.get("/missed")
    def missed(days: Annotated[int, Query(ge=1, le=60)] = 7) -> dict[str, dict[str, int]]:
        since = datetime.now(UTC) - timedelta(days=days)
        return {day: dict(c) for day, c in missed_by_day(store.missed_rows(since=since)).items()}

    return router


def _summary(r: AccountReport, s: Strategy | None) -> dict[str, Any]:
    out = asdict(r)
    out["bust_at"] = r.bust_at.isoformat() if r.bust_at else None
    out["passes"] = r.passes
    out["strategy"] = (
        None
        if s is None
        else {
            "markets": list(s.markets),
            "selection": s.selection.slug(),
            "time_point": s.time_point.value,
            "odds_band": list(s.odds_band) if s.odds_band else None,
            "bet_limit": s.bet_limit,
            "stake_rule": s.stake_rule.slug(),
            "bust_rule": s.bust_rule,
        }
    )
    return out


def _bet(b: Bet) -> dict[str, Any]:
    out = asdict(b)
    out["time_point"] = b.time_point.value
    for key in ("placed_at", "settled_at"):
        out[key] = out[key].isoformat() if out[key] else None
    return out
