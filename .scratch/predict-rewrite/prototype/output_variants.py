"""PROTOTYPE, throwaway. Output prototype for one Prediction (wayfinder ticket 09).

The Prediction is one JSON document (future API response, Prediction History body).
The terminal renderer reads ONLY that JSON.

Run:
  uv run python .scratch/predict-rewrite/prototype/output_variants.py json      # raw JSON
  uv run python .scratch/predict-rewrite/prototype/output_variants.py [a|b|c|all]  # rendered from JSON

Second Opinion comes from the real API-Football response in assets/.
Our numbers, Team News and Conclusion are made up but plausible.
"""

import json
import sys
from pathlib import Path

from rich.console import Console, Group
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

ASSETS = Path(__file__).resolve().parent.parent / "assets" / "api-football"


# =====================================================================
# 1. Build the Prediction JSON (pipeline side)
# =====================================================================
def so_line(under_over, line):
    """API-Football gives only a pick string like '+1.5'/'-2.5'. Map to our Line if implied."""
    if not under_over:
        return None
    sign, val = under_over[0], float(under_over[1:])
    if val == line:
        return "over" if sign == "+" else "under"
    if sign == "+" and val > line:
        return "over"
    if sign == "-" and val < line:
        return "under"
    return None


def build_prediction():
    raw = json.loads((ASSETS / "predictions-1635610.json").read_text())["response"][0]
    so = raw["predictions"]
    pct = lambda s: round(float(s.rstrip("%")) / 100, 4)

    def ou(line, over):
        return {
            "market": "total_goals",
            "line": line,
            "probabilities": {"over": over, "under": round(1 - over, 4)},
            "pick": "over" if over >= 0.5 else "under",
        }

    return {
        "schema_version": 1,
        "id": 42,
        "made_at": "2026-12-09T14:12:00Z",
        "match": {
            "competition": "champions_league",
            "competition_name": "Champions League",
            "home": "Arsenal",
            "away": "Real Madrid",
            "kickoff": "2026-12-10T20:00:00Z",
            "source_ids": {"api_football": raw.get("fixture", {}).get("id", 1635610)},
        },
        "markets": [
            {
                "market": "match_result",
                "probabilities": {"home": 0.47, "draw": 0.26, "away": 0.27},
                "pick": "home",
            },
            ou(1.5, 0.76),
            ou(2.5, 0.52),
        ],
        "projected_goals": {
            "stats": {"home": 1.52, "away": 1.21},
            "final": {"home": 1.44, "away": 1.18},
            "team_news_multiplier": {"home": 0.95, "away": 0.975},
        },
        "second_opinion": {
            "source": "api_football",
            "status": "ok",
            "markets": [
                {
                    "market": "match_result",
                    "probabilities": {k: pct(v) for k, v in so["percent"].items()},
                },
                {"market": "total_goals", "line": 1.5, "probabilities": None, "pick": so_line(so["under_over"], 1.5)},
                {"market": "total_goals", "line": 2.5, "probabilities": None, "pick": so_line(so["under_over"], 2.5)},
            ],
            "advice": so["advice"],
            "raw": so,
        },
        "team_news": {
            "lineups": {"status": "not_out", "expected_at": "2026-12-10T19:00:00Z"},
            "factors": [
                {"team": "home", "text": "Saka out (hamstring)", "affects": "attack", "direction": "down", "level": "high",
                 "sources": ["https://www.bbc.co.uk/sport/football/..."]},
                {"team": "home", "text": "Gabriel doubtful", "affects": "defence", "direction": "down", "level": "low",
                 "sources": ["https://www.arsenal.com/news/..."]},
                {"team": "away", "text": "Mbappé fit, trained Tuesday", "affects": None, "direction": "none", "level": None,
                 "sources": ["https://www.marca.com/..."]},
                {"team": "away", "text": "Courtois rested at the weekend", "affects": "defence", "direction": "up", "level": "low",
                 "sources": ["https://as.com/..."]},
            ],
        },
        "key_stats": {
            "home": {"attack": 1.38, "defence": 0.74, "xg_for_last6": 1.9, "xg_against_last6": 0.8, "league_strength": 0.04},
            "away": {"attack": 1.41, "defence": 0.81, "xg_for_last6": 2.0, "xg_against_last6": 1.1, "league_strength": 0.03},
        },
        "conclusion": (
            "Arsenal are slight favourites at home, but Saka's absence trims their attack and "
            "the stats already rated this close. Expect a tight game: Over 1.5 is the firmer "
            "call, 2.5 is close to a coin flip. The Second Opinion leans harder to Arsenal "
            "avoiding defeat and sees few goals in Madrid's favour."
        ),
        "warnings": [
            {"source": "second_opinion", "message": "Total Goals 2.5 not given by API-Football"},
        ],
        "versions": {"app": "2.0.0", "claude_model": "sonnet", "kev_model": "kev-4b", "data_as_of": "2026-12-08"},
    }


# =====================================================================
# 2. Render (terminal side) — reads the JSON dict only
# =====================================================================
def f(p):
    return f"{p * 100:.0f}%"


def market(markets, name, line=None):
    return next(m for m in markets if m["market"] == name and m.get("line") == line)


def team_name(d, side):
    return d["match"][side]


def pick_label(d, m):
    if m["market"] == "match_result":
        return {"home": d["match"]["home"], "draw": "Draw", "away": d["match"]["away"]}[m["pick"]]
    return f"{m['pick'].title()} {m['line']}"


def header(d):
    m = d["match"]
    return Text.assemble(
        (f"{m['home']} v {m['away']}", "bold"),
        f"   {m['competition_name']} · {m['kickoff'].replace('T', ' ')[:16]}",
        (f"   #{d['id']} made {d['made_at'].replace('T', ' ')[:16]}", "dim"),
    )


def effect_text(fct):
    if fct["direction"] == "none":
        return Text("no effect", "dim")
    arrow = "↓" if fct["direction"] == "down" else "↑"
    return Text(f"{fct['affects']} {arrow} {fct['level']}", "yellow" if arrow == "↓" else "green")


def news_table(d, urls=True):
    t = Table(box=None, show_header=False, padding=(0, 1))
    for fct in d["team_news"]["factors"]:
        row = [team_name(d, fct["team"]), fct["text"], effect_text(fct)]
        if urls:
            row.append(Text(" ".join(fct["sources"]), "dim"))
        t.add_row(*row)
    lu = d["team_news"]["lineups"]
    note = "Lineups confirmed" if lu["status"] == "confirmed" else f"Lineups not out (expected {lu['expected_at'][11:16]})"
    return Group(t, Text(note, "dim"))


def warnings(d):
    return Text("\n".join(f"⚠ {w['source']}: {w['message']}" for w in d["warnings"]), "yellow")


def pg_line(d):
    pg = d["projected_goals"]
    s, fl, mu = pg["stats"], pg["final"], pg["team_news_multiplier"]
    return f"Projected Goals  {fl['home']:.2f}–{fl['away']:.2f}  [dim](stats {s['home']:.2f}–{s['away']:.2f}, Team News ×{mu['home']} / ×{mu['away']})[/]"


def so_cell(d, name, line=None):
    som = market(d["second_opinion"]["markets"], name, line)
    if som.get("probabilities"):
        p = som["probabilities"]
        return " / ".join(f(p[k]) for k in ("home", "draw", "away"))
    return som["pick"].title() if som.get("pick") else "—"


# ---------- Variant A: dashboard table ----------
def variant_a(c, d):
    c.print(header(d))
    t = Table()
    for col, j in (("Market", "left"), ("Ours", "right"), ("Pick", "left"), ("Second Opinion", "right")):
        t.add_column(col, justify=j)
    mr = market(d["markets"], "match_result")
    p = mr["probabilities"]
    t.add_row("Match Result", f"{f(p['home'])} / {f(p['draw'])} / {f(p['away'])}", pick_label(d, mr), so_cell(d, "match_result"))
    for line in (1.5, 2.5):
        m = market(d["markets"], "total_goals", line)
        t.add_row(f"Total Goals {line}", f"O {f(m['probabilities']['over'])}", pick_label(d, m), so_cell(d, "total_goals", line))
    c.print(t)
    c.print(pg_line(d))
    c.print(Panel(news_table(d), title="Team News", title_align="left"))
    ks = d["key_stats"]
    st = Table(box=None)
    st.add_column("")
    st.add_column(d["match"]["home"], justify="right")
    st.add_column(d["match"]["away"], justify="right")
    st.add_row("Team Strength att/def", *(f"{ks[s]['attack']} / {ks[s]['defence']}" for s in ("home", "away")))
    st.add_row("xG for/against (last 6)", *(f"{ks[s]['xg_for_last6']} / {ks[s]['xg_against_last6']}" for s in ("home", "away")))
    st.add_row("League Strength", *(f"{ks[s]['league_strength']:+.2f}" for s in ("home", "away")))
    c.print(Panel(st, title="Key stats", title_align="left"))
    c.print(Panel(d["conclusion"], title="Conclusion", title_align="left"))
    c.print(warnings(d))


# ---------- Variant B: headline first ----------
def variant_b(c, d):
    c.print(header(d))
    heads = []
    for m in d["markets"]:
        heads.append(f"{pick_label(d, m)} ({f(m['probabilities'][m['pick']])})")
    c.print(Text("  ·  ".join(heads), "bold cyan"))
    c.print(Text(d["conclusion"], "italic"))
    c.print(Rule(style="dim"))
    p = market(d["markets"], "match_result")["probabilities"]
    c.print(f"[dim]Match Result[/]     H {f(p['home'])}  D {f(p['draw'])}  A {f(p['away'])}     [dim]2nd Opinion[/] {so_cell(d, 'match_result')}")
    for line in (1.5, 2.5):
        q = market(d["markets"], "total_goals", line)["probabilities"]
        c.print(f"[dim]Total Goals {line}[/]  O {f(q['over'])}  U {f(q['under'])}     [dim]2nd Opinion[/] {so_cell(d, 'total_goals', line)}")
    c.print(pg_line(d))
    c.print(Rule("Team News", style="dim"))
    c.print(news_table(d, urls=False))
    c.print(warnings(d))


# ---------- Variant C: bars vs Second Opinion ----------
def bar(p, width=30, style="cyan"):
    n = round(p * width)
    return Text("█" * n, style) + Text("░" * (width - n), "grey30")


def variant_c(c, d):
    c.print(header(d))
    t = Table(box=None, padding=(0, 1))
    for col in ("", "Ours", "", "Second Opinion", ""):
        t.add_column(col)
    p = market(d["markets"], "match_result")["probabilities"]
    sp = market(d["second_opinion"]["markets"], "match_result")["probabilities"]
    t.add_row(Text("Match Result", "bold"), "", "", "", "")
    for k, label in (("home", d["match"]["home"]), ("draw", "Draw"), ("away", d["match"]["away"])):
        t.add_row(f"  {label}", bar(p[k]), f(p[k]), bar(sp[k], style="magenta"), f(sp[k]))
    for line in (1.5, 2.5):
        q = market(d["markets"], "total_goals", line)["probabilities"]
        spick = market(d["second_opinion"]["markets"], "total_goals", line).get("pick")
        t.add_row(Text(f"Total Goals {line}", "bold"), "", "", "", "")
        for side in ("over", "under"):
            mark = Text("pick", "magenta") if spick == side else Text("")
            t.add_row(f"  {side.title()}", bar(q[side]), f(q[side]), mark, "")
        if not spick:
            t.add_row("", "", "", Text("— no Second Opinion", "dim"), "")
    c.print(t)
    c.print(pg_line(d))
    c.print(Panel(Group(news_table(d), Rule(style="dim"), Text(d["conclusion"])), title="Team News → Conclusion", title_align="left"))
    c.print(warnings(d))


VARIANTS = {"a": ("A: dashboard table", variant_a), "b": ("B: headline first", variant_b), "c": ("C: bars vs Second Opinion", variant_c)}

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    doc = json.dumps(build_prediction(), ensure_ascii=False, indent=2)
    if which == "json":
        print(doc)
        sys.exit()
    d = json.loads(doc)  # renderer only ever sees parsed JSON
    c = Console(width=110)
    for key, (name, fn) in VARIANTS.items():
        if which in (key, "all"):
            c.print(Rule(f"[bold magenta]PROTOTYPE variant {name}"))
            fn(c, d)
            c.print()
