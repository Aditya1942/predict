"""Throwaway probe: for every top-5 league season 2014..2025, fetch the latest full Wayback snapshot of the
Understat league page and report counts, schema, placeholder rows, and kickoff-time convention."""

import codecs
import gzip
import json
import re
import time
import urllib.request
from collections import Counter

LEAGUES = ["EPL", "La_liga", "Bundesliga", "Serie_A", "Ligue_1"]
EXPECTED = {"EPL": 380, "La_liga": 380, "Serie_A": 380, "Bundesliga": 306, "Ligue_1": 380}


def get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "research-probe"})
    with urllib.request.urlopen(req, timeout=90) as r:
        raw = r.read()
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return raw.decode("utf-8", "replace")


def snapshots(league: str, season: int) -> list[tuple[str, int]]:
    cdx = (
        "http://web.archive.org/cdx/search/cdx?url=understat.com/league/"
        f"{league}/{season}&output=json&filter=statuscode:200&fl=timestamp,length"
    )
    rows = json.loads(get(cdx) or "[[]]")[1:]
    # keep snapshots big enough to hold embedded data; newest first
    return sorted(((ts, int(n)) for ts, n in rows if int(n) > 15000), reverse=True)


for league in LEAGUES:
    for season in range(2014, 2026):
        try:
            snaps = snapshots(league, season)
        except Exception as exc:  # noqa: BLE001
            print(league, season, "cdx error", exc)
            continue
        if not snaps:
            print(f"{league} {season}: no usable snapshot")
            continue
        ok = False
        for ts, _ in snaps[:2]:
            time.sleep(1.5)
            try:
                html = get(f"http://web.archive.org/web/{ts}id_/https://understat.com/league/{league}/{season}")
            except Exception as exc:  # noqa: BLE001
                continue
            data = {
                v: json.loads(codecs.decode(raw, "unicode_escape"))
                for v, raw in re.findall(r"var\s+(\w+)\s*=\s*JSON\.parse\('([^']*)'\)", html)
            }
            if "teamsData" not in data:
                continue
            dates, teams = data["datesData"], data["teamsData"]
            played = [m for m in dates if m["isResult"]]
            rows = [(t["title"], h) for t in teams.values() for h in t["history"]]
            keys = {tuple(sorted(h)) for _, h in rows}
            zero = sorted({h["date"] for _, h in rows if h["ppda"]["att"] == 0})
            first = min(m["datetime"] for m in dates)
            print(
                f"{league} {season} snap={ts}: dates={len(dates)}/{EXPECTED[league]} played={len(played)} "
                f"teams={len(teams)} hist={len(rows)} schema_keys={len(next(iter(keys)))} n_schemas={len(keys)} "
                f"ppda_zero_dates={zero} first_ko={first}"
            )
            ok = True
            break
        if not ok:
            print(f"{league} {season}: snapshots exist but none parsed")
        time.sleep(1.5)
