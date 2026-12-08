"""Throwaway probe: how much does the deep-completion share proxy add beyond npxG share?"""

import json
import sqlite3
from pathlib import Path
from statistics import correlation, mean

rows = sqlite3.connect(Path.home() / ".predict" / "predict.db").execute(
    "select body from http_cache where key like '%understat%'"
).fetchall()
deep_share, npxg_share, deep_cnt = [], [], []
for (body,) in rows:
    for t in json.loads(body)["teams"].values():
        for h in t["history"]:
            d = h["deep"] + h["deep_allowed"]
            x = h["npxG"] + h["npxGA"]
            if d == 0 or x == 0 or h["ppda"]["att"] == 0:
                continue
            deep_share.append(h["deep"] / d)
            npxg_share.append(h["npxG"] / x)
            deep_cnt.append(h["deep"])
print("n", len(deep_share), "mean deep per team-match", round(mean(deep_cnt), 2))
print("per-match corr(deep share, npxG share)", round(correlation(deep_share, npxg_share), 3))
print("min/median deep+deep_allowed", min(deep_cnt), sorted(deep_cnt)[len(deep_cnt) // 2])
