# 03 — Data sources

Where every number comes from, what breaks, and what happens when it breaks.

## TL;DR

- 6 outside sources. Only 1 is required: **football-data.org** (needs a free token).
- Everything else is optional or has a fallback.
- All plain HTTP goes through one cached client: `src/predict/http.py`. Cache = SQLite at `~/.predict/predict.db`.
- Team names differ per source. `teams.py` + `data/aliases.toml` glue them together.
- Odds turn into probabilities by `1/price`, then scaled so they add up to 1 (`odds.py:9-18`).

## Cheat-sheet table

| Source | Data | Used for | Key? | If it's down |
|---|---|---|---|---|
| football-data.org | Teams, fixtures, results (90-min score) | Finding the Match, team list for name matching, recent form, logging results | **Yes** `FOOTBALL_DATA_ORG_TOKEN` | Nothing works. No fallback. (Cache helps if recently fetched.) |
| Understat | League results + xG per match | Season ratings (attack/defence) | No | Falls back to football-data.co.uk (`league_xg.py:27-34`) |
| football-data.co.uk | League CSVs: results, closing odds, xG (2026/27 on) | Backtest (odds) + Understat backup (xG) | No | Backtest fails. Live: error names both sources (`league_xg.py:34`) |
| ClubElo | Elo rating per club on a date | Champions League: compare teams across leagues | No | Uses last saved copy (`clubelo.py:62-69`). None saved → CL match goes ahead without Elo + a note (`ratings.py:104-107`) |
| FPL | Injury / suspension flags | Hints fed into Team News research | No | Hints are just empty (`news/research.py:179-187`) |
| The Odds API | Bookmaker odds: 1X2, totals, BTTS, team totals | Bookmaker probabilities + "hot takes" (model vs book) | Optional `ODDS_API_KEY` | Prediction still made, with `odds_note` saying why (`pipeline.py:161-173`) |

## Shared plumbing (read once)

- `CachedHttp` (`http.py:18-88`) does every GET except The Odds API.
- Cache key = URL + params. `apiKey` is stripped from the key (`http.py:15,98-104`).
- Each source picks its own cache time (TTL).
- A bad body (e.g. not JSON) is **not** cached (`http.py:78`).
- Any network error / non-2xx → `SourceError(host, ...)` (`http.py:74-77`).
- Rate limit = optional `min_interval` per host. Only football-data.org uses it.
- Rate limit is per process only. Separate runs don't know about each other.
- Store cache: `store.py:71-91`. `cache_latest` ignores age — used for "last good copy" fallbacks.

## Competitions supported

- 6 total, defined in `domain.py:37-45`: PL, La Liga (PD), Bundesliga (BL1), Serie A (SA), Ligue 1 (FL1), Champions League (CL).
- Per-source codes live in `domain.py:9-34`.
- CL has **no** Understat, **no** football-data.co.uk, **no** ClubElo country. That's why CL uses Elo instead.

---

## 1. football-data.org (the backbone)

File: `src/predict/sources/football_data_org.py`

- **Site:** `https://api.football-data.org/v4` (`:13`).
- **Key:** yes. Header `X-Auth-Token` (`:77`). Env var `FOOTBALL_DATA_ORG_TOKEN` (`config.py:15`). Required — the only required setting.
- **Rate limit:** free tier = 10 req/min. Code waits 6.5 s between calls (`:15,78`).
- **Endpoints + cache:**
  - `/competitions/{code}/teams` → team list. Cached 24 h (`:41-43`).
  - `/teams/{id}/matches?status=SCHEDULED,TIMED` → upcoming fixtures. Cached 1 h (`:45-47,59-70`).
  - `/teams/{id}/matches?status=FINISHED` → past results. Cached 1 h (`:49-51`).
  - `/matches?ids=...` → status/result of logged matches. **Not cached** (ttl 0) (`:53-57`).
- **Fields kept:**
  - Team: id, name, shortName, tla (3-letter code), country (`:94-102`).
  - Match: id, competition, home, away, kickoff (UTC), stage, neutral (`:109-120`).
  - Result: 90-minute score only. Extra time + penalties ignored (`:27-33`).
- **Neutral venue:** only the CL final (`:119`).
- **Knockout ties with unknown opponent** are skipped (`:123-127`).
- **Competitions filter:** always all 6 (`:16`).
- **If down:** no fallback. Startup fetches all 6 team lists (`wiring.py:63`) so the whole tool stops.
- **Gotcha:** first run with empty cache = 6 team-list calls × 6.5 s ≈ 40 s just to start.

## 2. Understat (league xG — main)

File: `src/predict/sources/understat.py`

- **Site:** `https://understat.com/getLeagueData/{league}/{season}` (`:10,25`).
- **Unofficial.** It's the hidden JSON endpoint behind the league web page.
- **Needs header** `X-Requested-With: XMLHttpRequest` or it refuses (`:12`).
- **Key:** no.
- **Cache:** 6 h (`:11`).
- **Fields:** datetime, home/away title, goals, xG. Only played matches (`isResult`) (`:28,34-44`).
- **Team ids not set** — names are mapped to football-data.org ids later (`ratings.py:134`).
- **Leagues:** EPL, La_liga, Bundesliga, Serie_A, Ligue_1. Not CL (`:23-24`, `domain.py:17-24`).
- **If down:** wrapped by `UnderstatWithBackup` → football-data.co.uk.
- **Risk:** undocumented endpoint. Can change or block anytime. Kickoff time assumed UTC (`:36`) — not verified.

## 3. football-data.co.uk (CSV files)

File: `src/predict/sources/football_data_couk.py`

- **Site:** `https://www.football-data.co.uk/mmz4281/{yyYY}/{div}.csv` e.g. `/2627/E0.csv` (`:15,71-72`).
- **Key:** no.
- **Divisions:** E0, SP1, D1, I1, F1. No CL (`domain.py:34`).
- **Two uses:**
  - `season()` — backtest. Results + market-average **closing** odds (home/draw/away, over/under 2.5). Cached 7 days (`:16,44-49`). Kickoff = date at 00:00 UTC (no time).
  - `league_matches()` — Understat backup. Results + xG (`HxG`/`AxG`). Cached 6 h (`:17,51-68`).
- **xG only exists from 2026/27 files on.** Older seasons → xG is `None` → ratings use goals only (`:84,92-93`, note at `ratings.py:114-117`).
- **Times are UK time**, converted to UTC (`:19,81-83`).
- Handles BOM at file start and 2-digit years in old files (`:60,99,129-132`).
- Unplayed rows / rows missing odds are skipped silently (`:78-79,113-114`).

## 4. League xG wrapper (Understat + backup)

File: `src/predict/sources/league_xg.py`

- Try Understat first (`:28-29`).
- On `SourceError` → try football-data.co.uk (`:30-32`).
- Both fail → one error naming both (`:33-34`).
- Backup team names are converted into **Understat names** via `[source.football_data_couk]` in aliases.toml (`:35-43`).
- Unmapped name → kept as-is (`:43`). Then fuzzy matching tries later.
- Backup records keep `source="football-data.co.uk"`, so the Prediction says "Understat down: ratings from football-data.co.uk" (`ratings.py:114-117`).

## 5. ClubElo (cross-league strength)

File: `src/predict/sources/clubelo.py`

- **Site:** `http://api.clubelo.com/{YYYY-MM-DD}` (`:14,47`). Note: plain **http**, not https.
- **Key:** no.
- **Cache:** 24 h per date (`:15`).
- **Fields:** CSV columns Club, Country, Level, Elo (`:17`).
- **Used for:** Champions League only.
  - Top-5-league team → its league's average Elo (mean of Level 1 clubs) (`:55-60`, `ratings.py:166-168`).
  - Other team (e.g. Benfica) → its own club Elo (`ratings.py:172-173`).
- **Future matches use today's ratings** (ClubElo has no future dates) (`ratings.py:102-104`).
- **If down:**
  - Every good response is saved as `clubelo:latest` (`:51`).
  - Failure or junk body → reuse that saved copy, any age (`:49-50,62-69`).
  - Nothing saved → `SourceError` → CL match continues with no Elo + note "teams not compared across leagues" (`ratings.py:107`).
- **Risk:** stale fallback is silent. No warning that the Elo might be weeks old.

## 6. FPL — Fantasy Premier League (injury hints)

File: `src/predict/sources/fpl.py`

- **Site:** `https://fantasy.premierleague.com/api/bootstrap-static/` (`:11`). Official but undocumented.
- **Key:** no.
- **Cache:** 1 h (`:12`).
- **Fields:** teams (id, name), players (`web_name`, `status`, `chance_of_playing_next_round`, `news`).
- **Output:** one line per not-available player, e.g. `Saka: doubtful, 50% chance — Thigh injury` (`:21-37,40-50`).
- Status letters: d doubtful, i injured, s suspended, u unavailable, n not available (`:13`). Unknown letter → `status x`.
- i/s/u/n with no chance → shown as 0% (`:14,43-44`).
- **Premier League only.** Other teams → empty list (`:31-33`).
- **If down:** research runs with no hints (`news/research.py:179-187`).

## 7. The Odds API (live bookmaker odds)

File: `src/predict/sources/odds_api.py`

- **Site:** `https://api.the-odds-api.com` (`:24`).
- **Key:** `ODDS_API_KEY` (optional, `config.py:16`). Sent as `apiKey` query param (`:105`). No key → odds skipped (`wiring.py:68`).
- **Cost:** credits. ~4 per Match (one per market) (`:3`). Remaining credits read from header `x-requests-remaining` (`:27,75`) and shown in the Prediction.
- **Does NOT use `CachedHttp`.** Uses raw httpx + its own cache key `odds:{match_id}`, 60 min (`:57-63`, `params.py:41`).
- **Steps:**
  1. `GET /v4/sports/{sport}/events` — list events (`:82`).
  2. Pick the event within ±3 h of kickoff whose team names map to our two teams (`:25,91-101`).
  3. `GET /v4/sports/{sport}/events/{id}/odds?regions=eu&markets=h2h,totals,btts,team_totals&oddsFormat=decimal` (`:66-69`).
  4. Per bookmaker → per market → devig → median across bookmakers → renormalise (`:130-149`).
- **Markets kept:**
  - `result` (home/draw/away) (`:187-197`).
  - `btts` (yes/no) (`:200-208`).
  - `total:1.5/2.5/3.5` over/under (`:225-226`, `params.py:26`).
  - `team:home|away:0.5/1.5/2.5` over/under — side comes from the outcome's `description` (`:229-236`, `params.py:27`).
- A broken market for one bookmaker is dropped; the rest still count (`:165-172`).
- **Sports:** `soccer_epl`, `soccer_spain_la_liga`, `soccer_germany_bundesliga`, `soccer_italy_serie_a`, `soccer_france_ligue_one`, `soccer_uefa_champs_league` (`domain.py:25-32`).
- **If down / errors** → `OddsUnavailable` with a reason (prediction continues):
  - 401/429 → "quota used up or key invalid" (`:109-110`).
  - Other HTTP / network / bad JSON → generic message. Key never leaks into the message (`:106-108`).
  - No matching event → "bookmakers don't list X v Y". No odds call → no credits spent (`:89`).

---

## How team names are matched

Files: `src/predict/teams.py`, `src/predict/data/aliases.toml`

**Master list** = football-data.org teams from all 6 competitions. Deduped by id (`teams.py:97`).

### Step 0: normalise every name (`teams.py:33-39`)

- Lowercase. Strip accents (ß→ss, ø→o, etc.). Drop punctuation.
- Drop "club words": fc, afc, cf, sc, ac, as, ssc, rc, rcd, cd, ud, ca, club, de, calcio, 1 (`:27-29`).
- Example: "1. FC Köln" → "koln". "Club Atlético de Madrid" → "atletico madrid".

### A. What the user types (`resolve_query`, `:101-116`)

1. Check `[user]` aliases first. One team → done. Several → "which one?" (e.g. `real`, `milan`).
2. Else fuzzy match (rapidfuzz `WRatio`) against name + short name.
3. 3-letter code counts only on an **exact** hit (`:87-91`). Stops "ars" fuzzily hitting the wrong team.
4. Score ≥ 85 and ≥ 5 ahead of runner-up → accept (`:18-19`).
5. Score ≥ 70 → ask user, offer teams within 10 pts (`:20-21`).
6. Below → "not found" + 3 suggestions.
- Query split: "A v B", "A vs B", "A - B", en/em dash (`:16,42-47`).

### B. Mapping a source's list of names to ids (`map_source_names`, `:118-129`)

- Used for Understat (ratings) and The Odds API (event matching).
- Check `[source.<name>]` override first (`:155-157`).
- Else fuzzy. Stricter: ≥ 90 and ≥ 5 ahead (`:22-23,158-163`).
- No good match → `None` (team silently ignored).
- Two source names → same team → `SourceError` (`:126-127`).

### C. Finding one team inside a source (`find_in_source`, `:131-147`)

- Used for ClubElo and FPL.
- Override pointing to this team wins (`:134-136`).
- Names claimed by an override for another team are skipped (`:140`).
- Best fuzzy score ≥ 85 wins, else `SourceError` (`:24,145-146`).

### aliases.toml sections

- `[user]` — nicknames people type (barca, spurs, juve, psg...).
- `[source.understat]`, `[source.clubelo]`, `[source.odds_api]`, `[source.fpl]` — source name → football-data.org name. Only for names fuzzy can't get.
- `[source.football_data_couk]` — **different**: maps co.uk names → **Understat** names, not football-data.org names (`aliases.toml:7-8,79-106`).
- Fix when a team won't match: add a line here. The Understat error even tells you (`ratings.py:144-148`).

---

## How odds become probabilities (`odds.py`)

### Implied probability

- Decimal odds 2.0 → 1/2.0 = 50%.
- Odds 4.0 → 25%.

### The margin ("vig")

- Bookies' implied probabilities add up to more than 100%. E.g. 1.80 / 3.80 / 4.60 → 55.6% + 26.3% + 21.7% = 103.6%.
- The extra 3.6% is the bookie's cut.

### Removing it — `devig()` (`odds.py:9-18`)

- Divide each implied % by the total. So 55.6/103.6 = 53.7%, etc.
- Now they add to exactly 100%.
- This is the simplest "proportional" method. It spreads the margin evenly.
- Rejects empty or ≤ 0 prices (`:14-15`).

### Combining bookmakers (`odds_api.py:130-149`)

- Devig each bookmaker separately.
- Take the **median** per answer across bookmakers (resists outliers).
- Medians may not sum to 1 → divide by their sum again.

### Hot takes — `hot_takes()` (`odds.py:21-40`)

- Hot take = model and bookies differ by ≥ 10 points (`params.py:44`).
- 3-way result: any answer, either direction.
- 2-way markets (over/under, yes/no): only the side the model likes more (other side is the mirror image).
- Sorted biggest gap first.
- Tiny epsilon so exactly 10 pts counts despite float rounding (`:6`).

---

## Weird, unfinished, or risky

- **Understat = unofficial scrape-ish JSON.** Header trick needed (`understat.py:12`). Most fragile source. Backup exists for this reason.
- **FPL endpoint is undocumented.** Shape can change each season. Failure is harmless (empty hints).
- **aliases.toml canonical names were "written from memory" and never checked** against a live football-data.org dump (`aliases.toml:10-11`). Wrong name = alias silently does nothing (`teams.py:151` only keeps names found).
- **Stale comment:** aliases.toml says `[source.football_data_couk]` is "backtest only" (`:7-8`). Since commit d0fe816 it's also used live by the Understat backup (`league_xg.py:43`).
- **Backup xG gap:** football-data.co.uk only has xG from 2026/27. Last season's records via backup = goals only.
- **ClubElo uses http, not https** (`clubelo.py:14`).
- **ClubElo stale fallback is silent** — any-age copy used, no warning.
- **Odds fixture is hand-written,** not a real recorded response (`tests/fixtures/odds_event.json` `_note`). Real API shape not proven in tests.
- **Odds only from `regions=eu`** bookmakers (`odds_api.py:68`). UK/US books not included.
- **Odds event match is all-or-nothing:** if either team name fails to map (or two map to one team), the event is skipped → "bookmakers don't list" even when they do (`odds_api.py:99-101`). Fix = add `[source.odds_api]` alias.
- **Understat names that don't map are dropped silently** (`ratings.py:134`). Only caught if the team has zero matches (`ratings.py:144-148`).
- **Rate limit is in-memory only.** Two runs at once can exceed football-data.org's 10/min.
- **`matches_by_ids` is never cached** — every log check hits the API.
- **Kickoff timezones:** Understat assumed UTC; co.uk assumed UK time. Both are assumptions; matter for "played before kickoff" filters and xG joins by date (`ratings.py:138-142`).
- **Proportional devig** ignores favourite-longshot bias. Fine for a hobby tool, slightly overrates longshots.
- `src/predict/sources/__init__.py` is empty (just a package marker).
