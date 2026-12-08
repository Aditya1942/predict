"""Throwaway probe: symmetry and derived-field checks on cached Understat payloads."""

import json
import sqlite3
from collections import Counter
from pathlib import Path

DB = Path.home() / ".predict" / "predict.db"
rows = sqlite3.connect(DB).execute("select key, body from http_cache where key like '%understat%'").fetchall()

pen_hist = Counter()
for key, body in rows:
    d = json.loads(body)
    name = key.split("getLeagueData/")[1]
    played = {}
    for m in d["dates"]:
        played[(m["h"]["id"], m["datetime"])] = m["a"]["id"]
        played[(m["a"]["id"], m["datetime"])] = m["h"]["id"]
    hist = {(tid, h["date"]): h for tid, t in d["teams"].items() for h in t["history"]}
    sym = Counter()
    for (tid, dt), h in hist.items():
        o = hist[(played[(tid, dt)], dt)]
        sym["ppda.att==opp.ppda_allowed.att"] += h["ppda"]["att"] == o["ppda_allowed"]["att"]
        sym["ppda.def==opp.ppda_allowed.def"] += h["ppda"]["def"] == o["ppda_allowed"]["def"]
        sym["deep==opp.deep_allowed"] += h["deep"] == o["deep_allowed"]
        sym["npxG==opp.npxGA"] += abs(h["npxG"] - o["npxGA"]) < 1e-6
        diff = h["xG"] - h["npxG"]
        pen_hist[round(diff / 0.761, 2)] += 1
    sorted_ok = all(
        [h["date"] for h in t["history"]] == sorted(h["date"] for h in t["history"]) for t in d["teams"].values()
    )
    zero = [(t["title"], h["date"], h["ppda"], h["ppda_allowed"]) for t in d["teams"].values() for h in t["history"]
            if h["ppda"]["def"] == 0 or h["ppda_allowed"]["def"] == 0]
    deep_zero = sum(1 for t in d["teams"].values() for h in t["history"] if h["deep"] + h["deep_allowed"] == 0)
    print(name, f"rows={len(hist)}", dict(sym), f"history_sorted={sorted_ok}", f"ppda_def_zero={zero}", f"deep_both_zero={deep_zero}")
print("(xG-npxG)/0.761 distribution:", sorted(pen_hist.items())[:15])
diffs = Counter()
for key, body in rows:
    d = json.loads(body)
    for t in d["teams"].values():
        for h in t["history"]:
            x = round(h["xG"] - h["npxG"], 4)
            if x:
                diffs[x] += 1
print("nonzero xG-npxG values:", diffs.most_common(8))
