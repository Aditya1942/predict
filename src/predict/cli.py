"""Command line (spec §3): argument parsing and stop-line printing.

predict "<match>" [--date YYYY-MM-DD] [--fresh] [--no-news] [--json]
predict history [--team <name>] [--limit N]
predict history <id> [--json]
predict upcoming sync [--since YYYY-MM-DD] [--competition CODE ...]
predict upcoming [list] [--since YYYY-MM-DD] [--days N] [--competition CODE] [--json]
"""

import argparse
import sys
from contextlib import nullcontext
from datetime import UTC, date, datetime

from pydantic import ValidationError
from rich.console import Console
from rich.prompt import IntPrompt

from predict.errors import Stop
from predict.find import Team
from predict.prediction import App, build, run_prediction
from predict.render import render, render_history


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["history"]:
        return _history(_history_parser().parse_args(args[1:]))
    if args[:1] == ["upcoming"]:
        from predict.upcoming_cli import upcoming

        return upcoming(args[1:])
    return _predict(_predict_parser().parse_args(args))


def _predict_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="predict", description="Probabilities for one football Match.")
    p.add_argument("match", help='"Arsenal v Chelsea", or one team for its next Match')
    p.add_argument("--date", type=date.fromisoformat, help="the Match on this date (YYYY-MM-DD)")
    p.add_argument("--fresh", action="store_true", help="bypass live caches (fixtures, Team News, Second Opinion)")
    p.add_argument("--no-news", action="store_true", help="skip Team News (Claude + Kev)")
    p.add_argument("--json", action="store_true", help="print the raw Prediction document")
    return p


def _history_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="predict history", description="The Prediction History.")
    p.add_argument("id", nargs="?", type=int, help="redraw one stored Prediction")
    p.add_argument("--team", help="only Matches of this team")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--json", action="store_true")
    return p


def _predict(args: argparse.Namespace) -> int:
    out = Console()
    err = Console(stderr=True)
    try:
        app = _build(fresh=args.fresh)
        choose = None if args.json else _ask
        with err.status("Predicting…") if not args.json and err.is_terminal else nullcontext():
            doc = run_prediction(
                app.steps, args.match, datetime.now(UTC), args.date, no_news=args.no_news, choose=choose
            )
    except Stop as exc:
        err.print(str(exc), markup=False, highlight=False)
        return 1
    if args.json:
        print(doc.model_dump_json(indent=2))
    else:
        render(doc, out)
    return 0


def _history(args: argparse.Namespace) -> int:
    out = Console()
    err = Console(stderr=True)
    try:
        app = _build(fresh=False)
        if args.id is not None:
            doc = app.history.get(args.id)
            if doc is None:
                err.print(f"no Prediction #{args.id} in the history", markup=False)
                return 1
            if args.json:
                print(doc.model_dump_json(indent=2))
            else:
                render(doc, out)
            return 0
        team = app.resolve_team(args.team, _ask).name if args.team else None
    except Stop as exc:
        err.print(str(exc), markup=False, highlight=False)
        return 1
    render_history(app.history.list(team=team, limit=args.limit), out)
    return 0


def _build(*, fresh: bool) -> App:
    from predict.config import Settings

    try:
        settings = Settings()
    except ValidationError as exc:
        missing = ", ".join(str(e["loc"][0]).upper() for e in exc.errors())
        raise Stop(f"missing config: {missing} (set it in ~/.predict/.env)") from exc
    return build(settings, datetime.now(UTC), fresh=fresh)


def _ask(text: str, candidates: list[Team]) -> Team:
    console = Console(stderr=True)
    console.print(f"{text!r} could be:", markup=False)
    for i, team in enumerate(candidates, 1):
        console.print(f"  {i}. {team.name}", markup=False)
    choice = IntPrompt.ask("Which one", console=console, choices=[str(i) for i in range(1, len(candidates) + 1)])
    return candidates[choice - 1]
