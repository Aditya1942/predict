"""Throwaway probe: parse archived (Wayback) Understat league pages, old embedded-JSON format.

Usage: python3 -I probe_wayback.py <saved_html_path> [label]
"""

import codecs
import json
import re
import sys
from collections import Counter

html = open(sys.argv[1], encoding="utf-8", errors="replace").read()
label = sys.argv[2] if len(sys.argv) > 2 else sys.argv[1]
found = {}
for var, raw in re.findall(r"var\s+(\w+)\s*=\s*JSON\.parse\('([^']*)'\)", html):
    found[var] = json.loads(codecs.decode(raw, "unicode_escape"))
print(label, "vars:", list(found))
teams = found.get("teamsData", {})
dates = found.get("datesData", [])
played = [m for m in dates if m["isResult"]]
keys = Counter(tuple(sorted(h)) for t in teams.values() for h in t["history"])
print(f"  dates={len(dates)} played={len(played)} teams={len(teams)} history_rows={sum(len(t['history']) for t in teams.values())}")
print("  history key sets:", list(keys))
zero = [(t["title"], h["date"]) for t in teams.values() for h in t["history"] if h["ppda"]["att"] == 0]
print("  ppda.att==0 rows:", zero)
if teams and len(sys.argv) > 3:
    t = next(iter(teams.values()))
    print("  example:", json.dumps({k: v for k, v in t.items() if k != "history"}), json.dumps(t["history"][0]))
    print("  dates[0]:", json.dumps(dates[0]))
