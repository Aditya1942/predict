"""`predict upcoming`: sync and list the Upcoming Matches table (see `upcoming`)."""

import argparse
import json
from datetime import UTC, date, datetime, time, timedelta
from functools import partial

import httpx
from pydantic import ValidationError
from rich.console import Console
from rich.table import Table

from predict import find
from predict._team_news_research import obscura_command
from predict.errors import Stop
from predict.http import CachedHttp
from predict.names import Aliases
from predict.upcoming import FEEDS, SOURCE, SyncReport, UpcomingStore, obscura_fetch, sync

# Matches that kicked off this long ago may still be in play, so a sync keeps them.
IN_PLAY_WINDOW = timedelta(hours=3)


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="predict upcoming", description="The Upcoming Matches table.")
    p.add_argument("action", nargs="?", choices=["list", "sync"], default="list")
    p.add_argument("--since", type=date.fromisoformat, help="first day (default: 3h ago, for in-play)")
    p.add_argument("--days", type=int, default=30, help="list: days from --since (default 30)")
    p.add_argument("--competition", action="append", choices=list(FEEDS), help="repeatable; default all six")
    p.add_argument("--json", action="store_true", help="list: JSON rows")
    return p


def upcoming(argv: list[str]) -> int:
    args = _parser().parse_args(argv)
    err = Console(stderr=True)
    now = datetime.now(UTC)
    since = datetime.combine(args.since, time(), UTC) if args.since else default_since(now)
    try:
        from predict.config import Settings

        try:
            settings = Settings()
        except ValidationError as exc:
            missing = ", ".join(str(e["loc"][0]).upper() for e in exc.errors())
            raise Stop(f"missing config: {missing} (set it in ~/.predict/.env)") from exc
        from predict.db import shared_database

        store = UpcomingStore(shared_database())
        if args.action == "sync":
            return _sync(store, settings, since, now, args.competition or list(FEEDS), err)
    except Stop as exc:
        err.print(str(exc), markup=False, highlight=False)
        return 1
    codes = args.competition or [None]
    until = since + timedelta(days=args.days)
    rows = sorted(
        (m for c in codes for m in store.list(since=since, until=until, competition=c)),
        key=lambda m: (m.kickoff, m.competition),
    )
    if args.json:
        print(json.dumps([_jsonable(m) for m in rows], indent=2))
    else:
        _table(rows, Console())
    return 0


def default_since(now: datetime) -> datetime:
    """Not the start of today's UTC date: that drops evening kickoffs still ahead in time zones east of UTC."""
    return now - IN_PLAY_WINDOW


def _sync(store: UpcomingStore, settings, since: datetime, now: datetime, codes: list[str], err: Console) -> int:
    for r in run_sync(store, settings, since, now, codes):
        line = f"{r.competition}: {r.stored} upcoming ({r.provisional} with provisional kickoff)"
        if r.unmapped:
            line += f"; unmapped names (add to [fixturedownload] in aliases.toml): {', '.join(r.unmapped)}"
        err.print(line, markup=False, highlight=False)
    return 0


def run_sync(store: UpcomingStore, settings, since: datetime, now: datetime, codes: list[str]) -> list[SyncReport]:
    """The real upcoming sync (Obscura + football-data.org team lists); shared by the CLI and the web app."""
    obscura = obscura_command(settings.obscura_path)
    if obscura is None:
        raise Stop("obscura not found (put it on PATH or set OBSCURA_PATH)")
    client = httpx.Client(timeout=30, follow_redirects=True)
    http = CachedHttp(client, db_path=settings.cache_dir / "http.db", now=lambda: now)
    aliases = Aliases.load()
    teams = partial(find.competition_teams, http=http, token=settings.football_data_org_token)
    return sync(
        store,
        fetch=obscura_fetch(obscura),
        canonical=lambda code: [t.name for t in teams(code)],
        map_name=partial(aliases.map_source_name, SOURCE),
        since=since,
        now=now,
        competitions=codes,
    )


def _jsonable(m) -> dict:
    d = dict(m.__dict__)
    d["kickoff"] = m.kickoff.isoformat()
    return d


def _table(rows, out: Console) -> None:
    t = Table(title=f"Upcoming Matches ({len(rows)})")
    for col in ("Kickoff (UTC)", "Comp", "Rd", "Home", "Away", "Venue"):
        t.add_column(col)
    for m in rows:
        kickoff = m.kickoff.strftime("%a %Y-%m-%d") + (
            "  time TBC" if m.kickoff_provisional else m.kickoff.strftime(" %H:%M")
        )
        t.add_row(
            kickoff, m.competition, str(m.round or ""), m.home or f"? {m.home_source}",
            m.away or f"? {m.away_source}", m.venue or "",
        )  # fmt: skip
    out.print(t)
