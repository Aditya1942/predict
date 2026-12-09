# predict — Summary (read this first)

Details live in files 01–05. This page is the short version.

---

## 1. What it is (30 seconds)

- A command-line tool on your Mac.
- You type: `uv run predict "Arsenal v Chelsea"`
- It gives you the % chance for the next match between them:
  - Who wins (home / draw / away)
  - Both teams score? (yes / no)
  - Total goals over/under 1.5, 2.5, 3.5
  - Each team's goals over/under 0.5, 1.5, 2.5
- Why: to post smart picks in the group chat and keep a track record. Not for betting money.
- Only 6 competitions: Premier League, La Liga, Bundesliga, Serie A, Ligue 1, Champions League.
- One match at a time. Only before kickoff.

---

## 2. The big rule

- **The maths sets the %. The AI can only nudge a little.**
- AI can move a team's expected goals by at most **±25%**.
- Why: AI-guessed % are unreliable and contradict each other. One maths model keeps all numbers consistent.
- Written down in `docs/adr/0001-...md`.

---

## 3. What happens when you run it (step by step)

1. **Read keys** from `~/.predict/.env`.
2. **Download team lists** for all 6 competitions (slow the first time, ~1 min; saved for 24 h).
3. **Check old predictions**: any finished matches? Save their results.
4. **Find the match**: work out which teams you meant (fuzzy matching, e.g. "spurs" → Tottenham). If unsure, it asks you. Picks the next match within 60 days.
5. **Rate both teams** (the maths, see section 4).
6. **Team news** (optional):
   - Claude searches the web for injuries, suspensions, rotation, hot or cold streaks.
   - Kev (a small AI running on your Mac) scores how much each item matters.
   - Expected goals get nudged (max ±25%).
7. **Make all the %** from the expected goals.
8. **Get bookmaker odds** (optional) and compare. A gap of 10+ points = a **"Hot Take"**.
9. **Check kickoff again** (news research can take minutes). Kicked off = blocked.
10. **Save** to the database and **print** the table.
11. `--share` → also makes a short chat message and copies it.

---

## 4. The maths (simple version)

- Every team gets 2 numbers. 1.0 = league average.
  - **attack** = how much it scores
  - **concede** = how much it lets in (higher = worse defence)
- Built from:
  - Each past match: 70% xG + 30% real goals. (xG = how many goals the chances were "worth".)
  - **Season**: this season mixed with last. At 18 games played, only this season counts.
  - **Form**: last 6 games, newest counts most.
  - Final = season^0.7 × form^0.3
- New (promoted) team with no last-season data → assumed weaker (attack 0.85, concede 1.15).
- **Expected goals**:
  - home = league avg home goals × home attack × away concede
  - away = league avg away goals × away attack × home concede
- **Champions League only**: teams come from different leagues, so Elo ratings (ClubElo) compare them.
- **Score grid**: expected goals → chance of every score from 0-0 to 10-10 (Poisson + "Dixon-Coles" fix that adds a bit more 0-0 and 1-1).
- **Every market** = add up the right squares of that grid. So the numbers always agree with each other.
- All the settings are in `src/predict/params.py`.

Example: home xG 1.98 vs away 0.86 → home win 63%, draw 22%, away 15%, over 2.5 54%.

---

## 5. Where the data comes from

| Source | Gives | Need key? | If it's down |
|---|---|---|---|
| football-data.org | fixtures, teams, results | **YES** (required) | whole tool stops |
| Understat | xG per match (leagues) | no | uses football-data.co.uk instead |
| football-data.co.uk | results + odds CSVs (+ xG from 2026/27) | no | backup only / backtest |
| ClubElo | Elo ratings (Champions League) | no | uses last saved copy, else runs without Elo + warning |
| FPL (Fantasy PL) | injury flags (PL only) | no | no hints, fine |
| The Odds API | bookmaker odds | optional | no odds, no Hot Takes |

- Team names differ per site → fixed in `src/predict/data/aliases.toml`.
- Team won't match? Add a line there.

---

## 6. The AI part

- **Claude** = researcher.
  - Uses your Claude login (subscription), not an API key.
  - Web search and web fetch only. Max 5 searches and 6 news items per team.
  - Result saved for 6 h. `--fresh` = research again.
  - Default model: Opus. Hit a usage limit? Use `--model claude-sonnet-5-5`.
- **Kev** = scorer.
  - Small local model (kev-4b, built on Qwen 4B), runs on the Mac GPU (MLX).
  - Start it: `scripts/kev-serve.sh` → port 8009.
  - Weights live on the **KINGSTON external SSD**. No SSD = no news.
  - Not trained on football. Just used as-is.
  - Rates each news item 0–3 (no / small / clear / major change), for attack and for defence.
- **Jev** = the old paid hosted version of Kev. Replaced on 8 Dec.
- Anything fails → prediction still made with plain maths + a note explaining why.

---

## 7. Commands cheat-sheet

```
uv sync                                  # install
uv run predict "Arsenal v Chelsea"       # predict next meeting
uv run predict arsenal                   # team's next match
uv run predict arsenal --fresh           # redo news research
uv run predict arsenal --share           # + chat text copied to clipboard
uv run predict arsenal --model claude-sonnet-5-5
uv run predict log                       # your track record
uv run python -m predict.backtest --season 2025   # test model vs bookies
scripts/kev-serve.sh                     # start Kev (own terminal)
```

Best routine: run the day before. About 1 h before kickoff, run `--fresh --share`.

---

## 8. Keys / settings (`~/.predict/.env`)

- `FOOTBALL_DATA_ORG_TOKEN`: **required**
- `ODDS_API_KEY`: optional (500 free credits/month, ~4 per match)
- `CLAUDE_MODEL`: default `claude-opus-5-5`
- `KEV_URL`: default `http://127.0.0.1:8009` (empty = no news at all)
- `KEV_MODEL`: default `kev-4b` (just a label)
- `PREDICT_HOME`: default `~/.predict`
- **Do NOT set `ANTHROPIC_API_KEY`.** It would bill the API instead of your subscription.

Everything is saved in **`~/.predict/predict.db`** (SQLite). Delete it = lose your track record.

---

## 9. Track record (`predict log`)

- One prediction per match is "counted": the last one you shared, otherwise the last one before kickoff.
- Checked about 2.5 h after kickoff.
- Only the 90-minute score counts (no extra time or penalties).
- Postponed, cancelled, or moved by 48 h+ = void. Never scored.
- Shows hit rate per market, Hot Take record, last 10 matches.

---

## 10. History

- **23 Oct 2026**: whole v1 built in one day (24 commits).
- **8 Dec 2026**:
  - Jev → local Kev
  - Champions League works without ClubElo
  - Understat backup added
- **Kev fine-tune project: ABANDONED (8 Dec).** Code archived on local branch `archive/kevfit-build`. Never run on real data.

---

## 11. Status right now

- Tests: **573 pass, 1 fail** (`test_missing_token_is_a_clear_error`).
  - ⚠️ That test reads your real `.env`, runs a **real** prediction, and **spends odds credits** (maybe Claude usage too). Fix it.
- **Backtest vs bookmakers never actually ran** (the site timed out). So no proof yet the model is as good as bookies.
  - Model alone does beat a dumb baseline (score 0.598 vs ~0.646; lower = better).
  - Tuning hints: `form_weight 0.1` and `full 26` scored better than the current 0.3 / 18. Not applied yet.
- First-run live checklist in HOW-TO-RUN was never confirmed.

---

## 12. Problems / to-do (priority order)

1. 🔴 Fix the failing test (it spends real credits).
2. 🔴 Run the backtest vs bookmakers.
3. 🟠 Claude research runs **before** checking Kev is up → Kev down = Claude time wasted. Check Kev first.
4. 🟠 Champions League numbers (base goals 1.60/1.30, Elo strength) are guesses, never tested.
5. 🟠 `aliases.toml` names were written from memory, never checked against real data.
6. 🟡 Understat = unofficial endpoint, could break any time (backup exists).
7. 🟡 ClubElo fallback uses an old saved copy with **no warning** about its age.
8. 🟡 Odds: one team name doesn't match → "bookmakers don't list" even when they do.
9. 🟡 Database grows forever (cache never cleared).
10. 🟡 Docs out of date: design spec still says Jev / `TYPESAFE_API_KEY`. HOW-TO-RUN says "561 tests".
11. ⚪ Junk to clean (ask before deleting): `vendor/kev/`, `.scratch/kev-finetune-build/`, `~/.predict/kevfit/` (~1 GB), old branches/worktrees.
12. ⚪ TODO.md idea: add API-Football `/predictions` as another source. Not started.

---

## 13. Map of the code (one line each)

- `cli.py`: the `predict` command, flags, prints
- `pipeline.py`: runs a prediction, step by step
- `wiring.py`: connects all the parts together
- `config.py`: reads keys and settings
- `store.py`: SQLite database
- `http.py`: web requests + cache
- `log.py`: checks results, scores past predictions
- `teams.py` + `data/aliases.toml`: team-name matching
- `ratings.py`: team ratings from the data
- `model/strength.py`: attack/concede numbers
- `model/goals.py`: expected goals
- `model/scoreline.py`: score grid
- `model/markets.py`: % for each market
- `odds.py` + `sources/odds_api.py`: bookmaker odds + Hot Takes
- `news/research.py`: Claude web research
- `news/scoring.py`: Kev scoring
- `news/adjust.py`: apply news nudges (±25% cap)
- `render.py`: what you see on screen / in chat
- `domain.py`: all the data types
- `params.py`: all the settings
- `backtest.py`: test model on past seasons
- `sources/*`: one file per data website
