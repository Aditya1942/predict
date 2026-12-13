"""predict paper ...: paper betting from the terminal.

predict paper seed                       one Paper Account per Strategy (idempotent)
predict paper run                        the daemon (launchd keeps it alive: scripts/paper-launchd.sh)
predict paper tick                       one pass of the daemon, then exit
predict paper settle                     settle finished Matches now
predict paper replay --strategy ID [--since YYYY-MM-DD]
predict paper report [--headline] [--account ID] [--json] [--limit N]
"""

import argparse
import json
import logging
from dataclasses import asdict
from datetime import UTC, datetime

from rich.console import Console
from rich.table import Table

from predict.config import PREDICT_HOME
from predict.errors import Stop
from predict.paper.report import account_report, missed_by_day, report
from predict.paper.store import PaperStore
from predict.paper.strategy import all_strategies


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="predict paper", description="Paper betting: pretend bets, no real money.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed")
    sub.add_parser("run")
    sub.add_parser("tick")
    sub.add_parser("settle")
    rp = sub.add_parser("replay")
    rp.add_argument("--strategy", action="append", required=True, help="Strategy id (repeatable)")
    rp.add_argument("--since", type=datetime.fromisoformat)
    rep = sub.add_parser("report")
    rep.add_argument("--headline", action="store_true")
    rep.add_argument("--account", type=int)
    rep.add_argument("--json", action="store_true")
    rep.add_argument("--limit", type=int, default=30)
    args = p.parse_args(argv)
    err = Console(stderr=True)
    try:
        return _run(args)
    except Stop as exc:
        err.print(f"[red]{exc}[/red]")
        return 1


def _run(args: argparse.Namespace) -> int:
    from predict.db import shared_database

    store = PaperStore(shared_database())
    out = Console()
    if args.cmd == "seed":
        added = store.seed(all_strategies(), now=datetime.now(UTC))
        out.print(f"{added} Paper Accounts added ({len(store.accounts())} in all)")
        return 0
    if args.cmd == "report":
        return _report(store, args, out)
    from predict.paper.daemon import build_daemon

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(PREDICT_HOME / "paper.log"), logging.StreamHandler()],
    )
    daemon = build_daemon()
    if args.cmd == "run":
        daemon.run_forever()
    elif args.cmd == "tick":
        daemon.tick()
    elif args.cmd == "settle":
        out.print(f"{daemon.engine.settle()} bets settled")
    elif args.cmd == "replay":
        since = args.since.replace(tzinfo=UTC) if args.since and args.since.tzinfo is None else args.since
        out.print(f"{daemon.engine.replay(set(args.strategy), since=since)} Replay bets placed")
    return 0


def _report(store: PaperStore, args: argparse.Namespace, out: Console) -> int:
    if args.account is not None:
        account = next((a for a in store.accounts() if a.id == args.account), None)
        if account is None:
            raise Stop(f"no Paper Account {args.account}")
        rows = [account_report(store, account)]
    else:
        rows = report(store, headline_only=args.headline)
        rows.sort(key=lambda r: (r.roi is not None, r.roi or 0), reverse=True)
        rows = rows[: args.limit]
    if args.json:
        print(json.dumps([asdict(r) | {"passes": r.passes} for r in rows], default=str, indent=2))
        return 0
    table = Table(title="Paper Accounts")
    for col in ("#", "H", "Strategy", "Bets", "Settled", "Hit", "ROI", "Profit ₹", "Bankroll ₹", "CLV", "DD ₹", "Pass"):
        table.add_column(col, overflow="fold")
    for r in rows:
        table.add_row(
            str(r.account_id),
            r.headline or "",
            r.strategy_id,
            str(r.bets),
            str(r.settled),
            _pct(r.hit_rate),
            _pct(r.roi),
            f"{r.profit:+,}",
            f"{r.bankroll:,}",
            _pct(r.mean_clv),
            f"{r.max_drawdown:,}",
            ("✓" if r.passes else "✗") if r.headline else "",
        )
    out.print(table)
    missed = missed_by_day(store.missed_rows())
    if missed:
        out.print("Missed by day: " + "; ".join(f"{d} {dict(c)}" for d, c in sorted(missed.items())[-7:]))
    return 0


def _pct(x: float | None) -> str:
    return "–" if x is None else f"{x:+.1%}"
