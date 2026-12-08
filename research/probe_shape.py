"""Throwaway probe: inspect cached Understat getLeagueData payloads from ~/.predict/predict.db."""

import json
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path

DB = Path.home() / ".predict" / "predict.db"
conn = sqlite3.connect(DB)
rows = conn.execute("select key, body, fetched_at from http_cache where key like '%understat%'").fetchall()

for key, body, fetched in rows:
    d = json.loads(body)
    name = key.split("getLeagueData/")[1]
    teams = d["teams"]
    dates = d["dates"]
    hist_lens = [len(t["history"]) for t in teams.values()]
    played = [m for m in dates if m["isResult"]]
    print(f"== {name} fetched {fetched}: dates={len(dates)} played={len(played)} teams={len(teams)} players={len(d['players'])} history_lens={sorted(Counter(hist_lens).items())}")
    # history keys
    keys = Counter()
    for t in teams.values():
        for h in t["history"]:
            keys[tuple(sorted(h))] += 1
    print("  history key sets:", list(keys.items()))
    # dates keys
    dkeys = Counter(tuple(sorted(m)) for m in dates)
    print("  dates key sets:", list(dkeys.items()))
    # join check: each history row date matches a dates datetime for that team
    by_team_dt = {}
    for m in played:
        by_team_dt[(m["h"]["id"], m["datetime"])] = ("h", m)
        by_team_dt[(m["a"]["id"], m["datetime"])] = ("a", m)
    miss = 0
    xg_mismatch = 0
    goal_mismatch = 0
    hv_mismatch = 0
    for tid, t in teams.items():
        for h in t["history"]:
            hit = by_team_dt.get((tid, h["date"]))
            if hit is None:
                miss += 1
                continue
            side, m = hit
            other = "a" if side == "h" else "h"
            if abs(float(m["xG"][side]) - h["xG"]) > 1e-4 or abs(float(m["xG"][other]) - h["xGA"]) > 1e-4:
                xg_mismatch += 1
            if int(m["goals"][side]) != h["scored"] or int(m["goals"][other]) != h["missed"]:
                goal_mismatch += 1
            if h["h_a"] != side:
                hv_mismatch += 1
    print(f"  join history->dates on (team_id, datetime): misses={miss} xg_mismatch={xg_mismatch} goal_mismatch={goal_mismatch} h_a_mismatch={hv_mismatch}")
    print(f"  sum(history)={sum(hist_lens)} vs 2*played={2 * len(played)}")
    # ppda sanity
    zero_def = sum(1 for t in teams.values() for h in t["history"] if h["ppda"]["def"] == 0)
    print(f"  ppda.def==0 rows: {zero_def}")
    npx_gt = sum(1 for t in teams.values() for h in t["history"] if h["npxG"] > h["xG"] + 1e-9)
    print(f"  npxG>xG rows: {npx_gt}")
    # postponed / unplayed in the past
    fetched_dt = datetime.fromisoformat(fetched).replace(tzinfo=None)
    stale = [m for m in dates if not m["isResult"] and datetime.strptime(m["datetime"], "%Y-%m-%d %H:%M:%S") < fetched_dt]
    print(f"  unplayed with past datetime: {len(stale)} {[(m['h']['title'], m['a']['title'], m['datetime']) for m in stale][:5]}")
    print(f"  first/last datetime: {min(m['datetime'] for m in dates)} .. {max(m['datetime'] for m in dates)}")

d = json.loads(next(b for k, b, _ in rows if k.endswith("EPL/2025")))
tid, t = next(iter(d["teams"].items()))
print("\nEXAMPLE team (EPL/2025):", json.dumps({k: v for k, v in t.items() if k != "history"}))
print(json.dumps(t["history"][:2], indent=1))
print("EXAMPLE dates[0]:", json.dumps(d["dates"][0]))
print("EXAMPLE players[0]:", json.dumps(d["players"][0]))
