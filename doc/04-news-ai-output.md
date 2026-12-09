# 04 — Team News, Kev, domain types, output

The AI part of `predict`. Big rule (ADR 0001): the stats model sets all probabilities. AI can only nudge Projected Goals, and only a little.

---

## 1. The flow (one picture)

```
predict "Arsenal v Chelsea"
  stats model  -> Projected Goals (base)      e.g. Arsenal 1.62, Chelsea 1.10
  Claude       -> web-searches Team News     -> News Dossier (cached 6 h)
  Kev (local)  -> rates each News Factor      -> multipliers
  adjust       -> base x multipliers, capped  -> Projected Goals (adjusted)
  model/       -> every Market from adjusted goals
  render       -> terminal table + Team News + footer
```

- Wired in `src/predict/pipeline.py:139-159` (`_news`).
- Any failure (Claude or Kev) = Prediction still made, stats-only, with a `news_note` saying why (`pipeline.py:149-152`).

---

## 2. What "Team News" is

- News that changes how a team plays in THIS match.
- 6 kinds (`domain.py:169`): `absence`, `doubtful`, `return`, `rotation`, `hot_streak`, `cold_streak`.
- One item = a **News Factor**. One team's list = **News Dossier**. Both teams = **Match Dossier**.

---

## 3. Research (step 1: Claude)

- Done by **Claude via the Claude Agent SDK** (`claude_agent_sdk.query`), `news/research.py:10,125`.
- Uses your **Claude subscription login**, not an API key.
  - If `ANTHROPIC_API_KEY` is set you get a warning: it would bill the key instead (`research.py:190-197`).
- Tools allowed: **only `WebSearch` and `WebFetch`** (`research.py:19`). No user/project Claude settings loaded (`setting_sources=[]`, `:106`).
- Max 30 agent turns (`research.py:20`).
- Default model: `claude-opus-5-5` (`config.py:17`). Override per run with `--model`.
  - If Claude hits a usage limit, the note suggests `--model claude-sonnet-5-5` (`pipeline.py:47,182-186`).
- Prompt (`research.py:31-67`) tells Claude:
  - find out / doubtful / returning / rotated / hot or cold streak players
  - check if official lineup is out
  - max **5 web searches per team**, max **6 factors per team** (`params.py:38-39`)
  - resolve dates into `misses_match`: yes / likely / no / n/a
  - count matches missed of last 6
  - 1-2 sentence facts + source URLs, no predictions, don't invent
- **FPL (Fantasy Premier League) injury flags** added as hints, if available. FPL down = just skip hints (`research.py:179-187`).
- Output forced to a JSON schema (`ResearchOutput`) — structured output (`research.py:108`). `$ref`s are inlined first (`inline_refs`, `:70-88`).
- Extra factors beyond 6 are cut (`research.py:148-149`).
- **Caching** (`DossierService.get`, `research.py:170-177`):
  - reuse saved dossier if same Claude model AND < 6 h old (`DOSSIER_TTL`, `params.py:40`)
  - `--fresh` forces new research
  - saved in SQLite `dossiers` table (`store.py:128`)

---

## 4. Scoring (step 2: Kev)

File: `news/scoring.py`.

- For each factor, Kev gets 2 **Score** questions (`scoring.py:131-136`):
  - "How much does this news change how many chances {team} **creates**?"
  - "... how many chances {team} **concedes**?"
- Each answered on **4 levels** (`scoring.py:14-20`):
  0. No real change (fringe player, or already out most of last 6)
  1. Small change (rotation player / like-for-like sub)
  2. Clear change (starter, weaker replacement)
  3. Major change (key player, no replacement)
- Plus a yes/no **Noul** question "Will X start?" — only if player named AND (`doubtful` or `misses_match == likely`) (`scoring.py:137-138`).
- Skipped entirely: absence/doubtful where `misses_match == "no"` (`scoring.py:128-129`).
- **One request per match** — all questions in one call (`scoring.py:154`).
- State sent to Kev: match info + today's date + both full dossiers as JSON (`scoring.py:141-153`).

### Turning answers into numbers

- Kev returns a probability per level. Multiplier = sum(prob x level multiplier) (`scoring.py:91-104`).
- Tables (`params.py:34-37`), levels 0..3:

| | Weakening (absence, doubt, rotation, cold) | Boosting (return, hot streak) |
|---|---|---|
| Own goals (attack) | 1.00, 0.97, 0.92, 0.85 | 1.00, 1.03, 1.06, 1.10 |
| Opponent goals (concede) | 1.00, 1.03, 1.08, 1.15 | 1.00, 0.97, 0.94, 0.90 |

- Start chance softens it: `m' = 1 - (1 - m) * (1 - p)` (`scoring.py:107-109`).
  - weakening news: p = P(starts) → if he likely starts, effect shrinks
  - boosting news: p = 1 - P(starts) → if he likely doesn't play, boost shrinks (`scoring.py:173`)
- Result per factor = `FactorImpact` (attack_mult, concede_mult, p_start).

---

## 5. Adjusting the prediction (step 3)

File: `news/adjust.py`.

- Home goals x= (all home attack mults) x (all away concede mults). Same for away (`adjust.py:17-23`).
- **Cap: total per side clamped to 0.75 – 1.25** (`NEWS_CAP`, `params.py:30`). So news moves a team's goals by max ±25%.
- `top_reasons` picks the 3 biggest factors per side for display; ignores ones under 0.5% (`adjust.py:8,30-33`).

---

## 6. Kev / Jev — what they are

- Both are **"System One" decision models**: you send a JSON `state` + questions, get back **calibrated probabilities**, not text.
  - Question types: **Choice** (pick one), **Noul** (yes/no prob), **Score** (ordered rubric).
- **Jev** = TypeSafe's hosted model (`jev-1.13.0`), paid API. **Used before**. Replaced in commit `40ee85b`.
- **Kev** = open-weights sibling, repo `jaredpalmer/kev`. Same API.
- **kev-4b** = rank-16 LoRA adapter + head on **Qwen3.5-4B-Base** (adapter 0.16 GB, base ~9.3 GB) (`.scratch/kev-finetune/issues/01-kev-reality-check.md`).
- Runs **zero-shot** (no football training).
- Old saved Predictions with `jev_model` still load, footer shows "Jev" (`domain.py:249-250`, `render.py:130`).

### How predict talks to Kev

- `LocalKev` (`scoring.py:38-77`) uses the **TypeSafe SDK** (`TypeSafeClient.system_one`) pointed at the local server.
  - SDK demands an API key → sends placeholder `"local"` (`scoring.py:61`).
  - Timeout 120 s.
- Settings (`config.py:18-19`):
  - `KEV_URL` default `http://127.0.0.1:8009` — **empty = Kev off = stats-only, no research at all**
  - `KEV_MODEL` default `kev-4b`
- Server down → error "Kev is not running at ...; start it with scripts/kev-serve.sh" (`scoring.py:64-65`).
- Speed (measured): ~6 s cold, ~2 s warm per request.

### scripts/kev-serve.sh

- Runs: `python -m kev.serve --run jaredpalmer/kev-4b --port 8009` (`kev-serve.sh:35`).
- Backend: **MLX on Apple GPU (mps), bfloat16**.
- Endpoint: `POST /v1/systemone` on port **8009**.
- Weights on **external SSD** `/Volumes/KINGSTON/kev` (`KEV_HOME`):
  - `src/` = kev git clone, `hf/` = HuggingFace cache (~9-10 GB)
- Python venv on internal disk `~/.predict/kev-venv` (exFAT breaks venvs) (`kev-serve.sh:7`).
- `HF_HUB_OFFLINE=1` — never downloads (`:31`).
- Fails fast if SSD not plugged in or venv missing (`:21-28`).
- Env overrides: `KEV_HOME`, `KEV_VENV`, `KEV_RUN`, `KEV_PORT`.
- First-time setup commands in script header (`:9-13`).
- Run it in its own terminal and leave it.

---

## 7. Fine-tune work (.scratch + research doc) — ABANDONED

### What was attempted

- Goal: **fine-tune kev-4b to predict match result (H/D/A) + xG directly**, and beat a Dixon-Coles + LightGBM baseline.
- Plan (`.scratch/kev-finetune/map.md`):
  - data: Understat (xG, npxG, PPDA) + football-data.co.uk (results, odds), top-5 leagues 2014–26
  - point-in-time features, strict anti-leakage
  - train on Modal (Mac M2 24 GB too small: ~60 s/record, ~14 days/epoch, likely OOM)
  - serve/eval locally on MLX
  - metrics: RPS, Brier, log-loss, xG RMSE
- Research doc (`docs/Research Document_ ... .md`, untracked): long AI-style brief. Covers System One primitives, Dixon-Coles, Pi-ratings, xG/xT/VAEP, feature list, Kev JSONL schema, roadmap. Map says treat its Kev claims as unverified (some were wrong, e.g. schema uses `label` not `answer`).

### Status

- **Dropped 2026-12-08** (user decision). Training and fine-tuning out.
- Code was built (`src/kevfit/`), **never run on real data**. No result says Kev helps.
- Archived on local branch **`archive/kevfit-build`** (commit `643fde1`, not pushed) (`issues/13-revert-kevfit-build.md`).
- ~1 GB fetched data still at `~/.predict/kevfit/`.
- `.scratch/kev-finetune-build/` = 11 build tickets. **Dead.**
- `vendor/kev/` = only a leftover `__pycache__/kev_modal.cpython-313.pyc`. Source was reverted. Junk.
- What came out of it instead: **local kev-4b replaces Jev** (issue 15) — this is shipped (commit `40ee85b`).
- Open ideas (not built) from `.scratch/kev-finetune/assets/state-of-play.md` §3:
  - more news questions (rotation risk, manager change, motivation)
  - "shadow" Kev 1X2 opinion logged next to stats (no influence)
  - temperature-only calibration on settled Predictions

---

## 8. domain.py — core types

All pydantic, frozen (`_Frozen`, `domain.py:98`).

- **Competition** (enum): `PL, PD, BL1, SA, FL1, CL`. Props: `display`, `is_league`, `understat_league`, `odds_sport`, `clubelo_country`, `couk_division` (`:37-69`). CL has no Understat/ClubElo/couk mapping.
- **LEAGUES**: the 5 leagues (no CL).
- **Side**: `"home" | "away"`.
- **Probabilities**: `{market_id: {answer: prob}}`.
- **MARKET_IDS**: result, btts, total:1.5/2.5/3.5, team:home:0.5/1.5/2.5, team:away:0.5/1.5/2.5 (`:83-95`).
- **Team**: id, name, short_name, tla?, country?
- **Match**: id, competition, home, away, kickoff (tz-aware), stage?, neutral
- **Result**: home_goals, away_goals
- **MatchRecord** (past match): kickoff, competition, home/away name, goals, xg?, ids?, source (`understat` or `football-data.co.uk`)
- **ProjectedGoals**: home, away (expected goals λ)
- **TeamRating**: attack, concede, elo?
- **LeagueBase**: home_goals, away_goals (league averages)
- **HotTake**: market, answer, model_p, book_p; `diff = model_p - book_p`
- **FactorKind**: the 6 news kinds
- **NewsFactor**: kind, player?, summary, misses_match (yes/likely/no/n/a), matches_missed_of_last_6?, sources[]
- **NewsDossier**: team, factors[], lineup_confirmed
- **ResearchOutput**: home, away dossiers (what Claude must return)
- **MatchDossier**: home, away, created_at, claude_model
- **FactorImpact**: side, factor, attack_mult, concede_mult, p_start?
- **Prediction** (`:225-250`): id?, match, created_at, projected_base, projected, probabilities, shared_at?, bookmaker?, hot_takes[], odds_note?, credits_remaining?, impacts[], news_applied, news_note?, claude_model?, ratings_note?, kev_model? (alias `jev_model`)
- **season_of(dt)**: July+ = that year's season (`:253-255`).

---

## 9. render.py — what you see

Three views:

- `full_view` (`render.py:141-180`) — main terminal output, plain text, 100 wide.
- `share_text` (`:187-213`) — short emoji version for group chat; `copy_to_clipboard` uses `pbcopy`.
- `log_view` (`:231-249`) — Prediction Log hit rates + recent results with ✓/✗.

### Example full view

Generated by running `full_view` on test-style data (numbers made up):

```
Arsenal v Chelsea · Premier League · Sun 25 Oct, 22:00 IST
Projected Goals (base → adjusted): Arsenal 1.62 → 1.49 · Chelsea 1.10 → 1.19

Market                Probabilities                                                Bookies
──────────────────────────────────────────────────────────────────────────────────────────────────
Match Result          Arsenal to win 44%  ·  Draw 27%  ·  Chelsea to win 30%       52% · 25% · 23%
Both teams to score   BTTS: Yes 55%  ·  BTTS: No 45%                               —
Total goals 1.5       Over 1.5 goals 75%  ·  Under 1.5 goals 25%                   —
Total goals 2.5       Over 2.5 goals 50%  ·  Under 2.5 goals 50%                   —
Total goals 3.5       Over 3.5 goals 28%  ·  Under 3.5 goals 72%                   —
Arsenal goals 0.5     Arsenal over 0.5 goals 77%  ·  Arsenal under 0.5 goals 23%   —
Arsenal goals 1.5     Arsenal over 1.5 goals 44%  ·  Arsenal under 1.5 goals 56%   —
Arsenal goals 2.5     Arsenal over 2.5 goals 19%  ·  Arsenal under 2.5 goals 81%   —
Chelsea goals 0.5     Chelsea over 0.5 goals 70%  ·  Chelsea under 0.5 goals 30%   —
Chelsea goals 1.5     Chelsea over 1.5 goals 33%  ·  Chelsea under 1.5 goals 67%   —
Chelsea goals 2.5     Chelsea over 2.5 goals 12%  ·  Chelsea under 2.5 goals 88%   —
Hot Takes: none (nothing is 10+ points from the bookmakers)
Team News
Arsenal
  Saka: Out for three weeks with a hamstring injury. → Arsenal goals -8% → Chelsea goals +8%
    https://example.com/saka
Chelsea
  Palmer: Back from suspension. → Chelsea goals +4%
news applied ✓ · Claude claude-opus-5-5 · Kev kev-4b
Odds credits remaining: 412
```

Rules worth knowing:
- Bookies column only if odds were fetched. "—" where bookies don't list a market.
- Hot Take = 10+ point gap vs bookies (`HOT_TAKE_THRESHOLD`, `params.py:44`).
- Team News section only if news applied. Top 3 per team. Only first source URL shown.
- Opponent effect hidden if under 1% (`render.py:24,118`).
- Nothing big → "nothing that changes the numbers".
- Not applied → footer `⚠️ news not applied (reason)`.
- Weaker ratings → `⚠️ {ratings_note}`. No odds → `Bookmaker odds unavailable: ...`.

### Example share text (from `tests/test_render.py:301`)

```
⚽ Arsenal v Chelsea · Premier League · Sat 25 Oct, 22:00
🏆 Arsenal 54% · Draw 24% · Chelsea 22%
🎯 Both teams to score: Yes 52%
🥅 Total goals: Over 2.5 · 51%
👟 Arsenal over 1.5 goals 58% · Chelsea under 1.5 goals 66%
🔥 Hot Take: Arsenal to win (54% vs bookies 44%)
📈 Record: 21/32 results called
```

---

## 10. Weird / unfinished / risky

- **Claude runs before Kev is checked.** If Kev server is down, you still spend minutes + Claude usage on research, then get stats-only (`pipeline.py:147-148`). Dossier is saved though, so a rerun within 6 h reuses it.
- **Kev is zero-shot and mushy** on small stuff. Measured: third-choice keeper ill got spread 0.25/0.25/0.32/0.17 instead of "no change" (`issues/15-local-kev-replaces-jev.md`). Not yet compared vs old Jev answers.
- **Depends on external SSD** `/Volumes/KINGSTON`. No SSD = no news.
- **`kev_model` saved = config value, not what the server actually runs.** `KEV_RUN` in the script and `KEV_MODEL` in config can drift apart silently.
- Kev scores are **not cached** — every predict re-asks Kev (cheap, ~2 s).
- Dossier cache key ignores FPL hints and today's date (only match + model + 6 h).
- Still uses `typesafe_sdk` with fake key `"local"` against a local server — tied to that SDK's behaviour.
- Footer "Jev vs Kev" guess is by string prefix `jev` (`render.py:130`). Hacky but fine.
- `.scratch/kev-finetune/map.md` is **stale/contradictory**: "Out of scope: integrating Kev into predict CLI" but issue 15 did exactly that. Issue 15 also says "Not committed" — it was, in `40ee85b`.
- **Leftovers to clean** (ask before deleting): `vendor/kev/__pycache__`, `.scratch/kev-finetune-build/`, `~/.predict/kevfit/` (1 GB), branches `archive/kevfit-build`, `research/*`, `worktree-agent-*`, stale worktree under `.claude/worktrees/`.
- 1 known failing test `test_missing_token_is_a_clear_error` — reads real `~/.predict/.env` (pre-existing, per issue 13).
- Research doc is AI-generated-looking; some claims wrong/unverified (e.g. "Qwen3.8" base models).
- `TODO.md`: idea to add API-Football predictions endpoint as a source. Not started.
