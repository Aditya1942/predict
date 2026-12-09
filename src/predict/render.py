"""render: schema-v1 document -> rich terminal view (spec §11, variant A). Reads only the document.

CONTRACT (other modules build against this; implement behind it):
"""

from datetime import UTC, datetime
from urllib.parse import quote

from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from predict.schema import (
    Factor,
    KeyStats,
    Market,
    MatchResultMarket,
    Prediction,
    SecondOpinionMatchResult,
    TotalGoalsMarket,
)

DASH = "—"


def render(doc: Prediction, console: Console) -> None:
    console.print(_header(doc))
    console.print(_markets(doc))
    console.print(_projected_goals(doc))
    console.print(Panel(_team_news(doc), title="Team News", title_align="left"))
    console.print(Panel(_key_stats(doc), title="Key stats", title_align="left"))
    console.print(Panel(Text(doc.conclusion or DASH), title="Conclusion", title_align="left"))
    if doc.warnings:
        console.print(Text("\n".join(f"⚠ {w.source}: {w.message}" for w in doc.warnings), style="yellow"))


def render_history(docs: list[Prediction], console: Console) -> None:
    """One line per Prediction: made_at, Match, kickoff, Picks."""
    if not docs:
        console.print(Text("No Predictions yet.", style="dim"))
        return
    table = Table(box=None, padding=(0, 2))
    for column in ("#", "Made", "Match", "Kickoff", "Picks"):
        table.add_column(column, no_wrap=column in ("#", "Made", "Kickoff"))  # long Match/Picks wrap
    for doc in docs:
        table.add_row(
            f"#{doc.id}" if doc.id is not None else DASH,
            _when(doc.made_at),
            _match_name(doc),
            _when(doc.match.kickoff),
            " · ".join(_pick_label(doc, m) for m in doc.markets),
        )
    console.print(table)


# --- pieces ---


def _when(at: datetime) -> str:
    return at.astimezone(UTC).strftime("%Y-%m-%d %H:%M")


def _pct(p: float) -> str:
    return f"{p * 100:.0f}%"


def _num(value: float | None) -> str:
    return DASH if value is None else f"{value:.2f}"


def _match_name(doc: Prediction) -> str:
    return f"{doc.match.home} v {doc.match.away}"


def _header(doc: Prediction) -> Text:
    match = doc.match
    text = Text.assemble((_match_name(doc), "bold"), f"   {match.competition_name} · {_when(match.kickoff)} UTC")
    if match.status == "in_play":
        live = "LIVE"
        if match.score is not None:
            live += f" {match.score.home}–{match.score.away}"
        if match.minute is not None:
            live += f" {match.minute}'"
        text.append(f"   {live}", style="bold red")
    made = f"made {_when(doc.made_at)} UTC"
    text.append(f"   #{doc.id} {made}" if doc.id is not None else f"   {made}", style="dim")
    return text


def _market_label(m: Market) -> str:
    return "Match Result" if isinstance(m, MatchResultMarket) else f"Total Goals {m.line}"


def _pick_label(doc: Prediction, m: Market) -> str:
    if isinstance(m, MatchResultMarket):
        return {"home": doc.match.home, "draw": "Draw", "away": doc.match.away}[m.pick]
    return f"{m.pick.title()} {m.line}"


def _ours(m: Market) -> str:
    p = m.probabilities
    if isinstance(m, MatchResultMarket):
        return f"{_pct(p.home)} / {_pct(p.draw)} / {_pct(p.away)}"
    return f"O {_pct(p.over)} / U {_pct(p.under)}"


def _second_opinion(doc: Prediction, m: Market) -> str:
    so = doc.second_opinion
    if so.status != "ok":
        return DASH
    for other in so.markets:
        if isinstance(m, MatchResultMarket) and isinstance(other, SecondOpinionMatchResult):
            p = other.probabilities
            return f"{_pct(p.home)} / {_pct(p.draw)} / {_pct(p.away)}"
        if isinstance(m, TotalGoalsMarket) and other.market == "total_goals" and other.line == m.line:
            return other.pick.title() if other.pick else DASH
    return DASH


def _markets(doc: Prediction) -> Table:
    table = Table()
    for column, justify in (("Market", "left"), ("Ours", "right"), ("Pick", "left"), ("Second Opinion", "right")):
        table.add_column(column, justify=justify)
    for m in doc.markets:
        table.add_row(_market_label(m), _ours(m), _pick_label(doc, m), _second_opinion(doc, m))
    return table


def _projected_goals(doc: Prediction) -> Text:
    pg = doc.projected_goals
    s, f, mu = pg.stats, pg.final, pg.team_news_multiplier
    return Text.assemble(
        "Projected Goals  ",
        (f"{f.home:.2f}–{f.away:.2f}", "bold"),
        (f"  (stats {s.home:.2f}–{s.away:.2f}, Team News ×{mu.home} / ×{mu.away})", "dim"),
    )


def _effect(factor: Factor) -> Text:
    if factor.direction == "none":
        return Text("no effect", style="dim")
    arrow = "↓" if factor.direction == "down" else "↑"
    words = " ".join(part for part in (factor.affects, arrow, factor.level) if part)
    return Text(words, style="yellow" if factor.direction == "down" else "green")


def _team_news(doc: Prediction) -> Group:
    news = doc.team_news
    parts: list = []
    if news.factors:
        table = Table(box=None, show_header=False, padding=(0, 1))
        table.add_column(no_wrap=True)
        table.add_column(overflow="fold")  # summary, then its source URLs, never cut
        table.add_column(no_wrap=True)
        for factor in news.factors:
            detail = Text(factor.summary)
            if factor.sources:
                detail.append("\n" + " ".join(factor.sources), style="dim")
            table.add_row(getattr(doc.match, factor.team), detail, _effect(factor))
        parts.append(table)
    else:
        parts.append(Text("No News Factors", style="dim"))
    if news.lineups.status == "confirmed":
        lineups = "Lineups confirmed"
    elif news.lineups.expected_at is not None:
        lineups = f"Lineups not out (expected {news.lineups.expected_at.astimezone(UTC):%H:%M} UTC)"
    else:
        lineups = "Lineups not out"
    parts.append(Text(lineups, style="dim"))
    parts.append(Text(f"FotMob: {_fotmob_url(doc)}", style="dim"))
    return Group(*parts)


def _fotmob_url(doc: Prediction) -> str:
    return "https://www.fotmob.com/search?q=" + quote(f"{doc.match.home} {doc.match.away}")


def _key_stats(doc: Prediction) -> Table:
    sides: tuple[KeyStats, KeyStats] = (doc.key_stats.home, doc.key_stats.away)
    table = Table(box=None)
    table.add_column("")
    table.add_column(doc.match.home, justify="right")
    table.add_column(doc.match.away, justify="right")
    table.add_row("Team Strength att/def", *(f"{_num(k.attack)} / {_num(k.defence)}" for k in sides))
    table.add_row("xG for/against (last 6)", *(f"{_num(k.xg_for_last6)} / {_num(k.xg_against_last6)}" for k in sides))
    if any(k.league_strength is not None for k in sides):
        table.add_row(
            "League Strength", *(DASH if k.league_strength is None else f"{k.league_strength:+.2f}" for k in sides)
        )
    return table
