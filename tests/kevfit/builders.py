"""Tiny raw files in the shapes the live sources return."""

import json

MODERN_HEADER = (
    "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HS,AS,HST,AST,"
    "AvgH,AvgD,AvgA,Avg>2.5,Avg<2.5,AvgCH,AvgCD,AvgCA,AvgC>2.5,AvgC<2.5"
)
OLD_HEADER = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HS,AS,HST,AST,BbAvH,BbAvD,BbAvA,BbAv>2.5,BbAv<2.5,PSCH,PSCD,PSCA"


def couk_modern(rows: list[tuple[str, str, str, int, int]]) -> str:
    """rows: (dd/mm/yyyy, home, away, home goals, away goals)."""
    lines = [MODERN_HEADER]
    for d, h, a, hg, ag in rows:
        lines.append(f"E0,{d},15:00,{h},{a},{hg},{ag},H,10,8,4,3,2.10,3.40,3.50,1.90,1.95,2.00,3.50,3.60,1.85,2.00")
    return "\n".join(lines) + "\n"


def couk_old(rows: list[tuple[str, str, str, int, int]]) -> str:
    """rows: (dd/mm/yy, home, away, home goals, away goals)."""
    lines = [OLD_HEADER]
    for d, h, a, hg, ag in rows:
        lines.append(f"E0,{d},{h},{a},{hg},{ag},H,10,8,4,3,2.20,3.30,3.40,2.00,1.85,2.10,3.40,3.50")
    return "\n".join(lines) + "\n,,,,,,,,,,,,,,,,,,\n"  # old files end with a blank row


def _history(dt: str, h_a: str, xg: float, npxg: float, att: int, deff: int, deep: int) -> dict:
    return {
        "h_a": h_a,
        "xG": xg,
        "xGA": 0.5,
        "npxG": npxg,
        "npxGA": 0.5,
        "npxGD": 0.0,
        "ppda": {"att": att, "def": deff},
        "ppda_allowed": {"att": 100, "def": 10},
        "deep": deep,
        "deep_allowed": 3,
        "scored": 1,
        "missed": 0,
        "xpts": 1.5,
        "result": "w",
        "date": dt,
        "wins": 1,
        "draws": 0,
        "loses": 0,
        "pts": 3,
    }


def understat(matches: list[dict]) -> str:
    """matches: dicts with id, home, away, home_id, away_id, datetime, played, and optional per-side stats."""
    teams: dict[str, dict] = {}
    dates = []
    for m in matches:
        dates.append(
            {
                "id": m["id"],
                "isResult": m.get("played", True),
                "h": {"id": m["home_id"], "title": m["home"], "short_title": "H"},
                "a": {"id": m["away_id"], "title": m["away"], "short_title": "A"},
                "goals": {"h": "1", "a": "0"},
                "xG": {"h": "1.2", "a": "0.4"},
                "datetime": m["datetime"],
            }
        )
        if not m.get("played", True):
            continue
        for side, h_a in (("home", "h"), ("away", "a")):
            team = teams.setdefault(m[f"{side}_id"], {"id": m[f"{side}_id"], "title": m[side], "history": []})
            s = m.get(f"{side}_stats", (1.2, 1.2, 200, 20, 6))
            team["history"].append(_history(m["datetime"], h_a, *s))
    return json.dumps({"teams": teams, "players": [], "dates": dates})
