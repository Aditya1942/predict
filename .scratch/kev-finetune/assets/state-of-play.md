# State of play: what is built, how it works, where Kev fits without fine-tuning

2026-12-08. Answer to [Report: what is built and where Kev fits without fine-tuning](../issues/14-report-kev-without-finetune.md).

## 1. What is on `main` (shipped, untouched)

`predict` CLI, ~3.4k lines in `src/predict/`, 560 tests.

```
query "Arsenal v Chelsea"
  → teams.py         resolve team (football-data.org + aliases, fuzzy)
  → pipeline.py      next Match in top-5 / UCL (football-data.org)
  → ratings.py       season xG (Understat) + form + ClubElo → Projected Goals (home λ, away λ)
  → news/research.py Claude (subscription) web-researches Team News → News Dossier (cached 6 h)
  → news/scoring.py  Jev (TypeSafe API, model jev-1.13.0) scores each News Factor:
                       Score q: attack impact, 4 levels; Score q: defence impact, 4 levels;
                       Noul q: "will X start?"
  → news/adjust.py   levels → expected multipliers (params.py tables), × λ, capped 0.75–1.25
  → model/           Dixon-Coles scoreline matrix → every Market (1X2, BTTS, totals, team goals)
  → odds.py          de-vigged bookmaker odds (the-odds-api) → Hot Takes (biggest disagreements)
  → store.py/log.py  Prediction saved, locked at kickoff, settled + scored later (Prediction Log)
backtest.py: walk-forward stats model vs closing odds (football-data.co.uk).
```

Rule (ADR 0001): the stats model sets every probability; AI only produces capped adjustments to Projected Goals. Without `TYPESAFE_API_KEY` it runs stats-only.

**So a Kev-family model is already in the product, zero-shot**: Jev is TypeSafe's hosted System One model; Kev is the open-weights sibling with the same API (`kev.serve` → `POST /v1/systemone`, TypeSafe SDK compatible).

## 2. What the fine-tune effort built (now archived)

Branch `archive/kevfit-build` (commit `643fde1`, local only). `src/kevfit/`, separate package, never imported by `predict`:

| module | does |
|---|---|
| `sources`, `matches`, `snapshot` | fetch Understat + football-data.co.uk 2014–26, join per Match (~100%), Parquet snapshot |
| `features`, `pi`, `dc` | point-in-time rolling npxG/PPDA/deep share, Pi-ratings, per-date Dixon-Coles, de-vigged odds; leakage tests |
| `state`, `splits` | Kev State JSON + JSONL (result / xG tiers / over 2.5), chronological splits |
| `lgbm`, `reference`, `ensemble` | LightGBM + Optuna baseline, uniform/climatology/market/DC Reference Rows, linear-pool ensemble |
| `kevmodel` + `vendor/kev` | Modal training wrapper, MLX local scoring, zero-shot path |
| `metrics`, `evaluate`, `runs`, `report` | RPS/Brier/log-loss/xG RMSE/ECE, paired bootstrap, immutable Runs, `docs/kevfit-results.md` |

Status at revert: code done, nothing ever run on real data (Understat in maintenance for some seasons; no Modal account). No result exists saying Kev helps or hurts. 1 GB of fetched data left at `~/.predict/kevfit/`.

## 3. Where Kev fits without fine-tuning

Kev without training = a frozen kev-4b (or kev-0.8b) answering Noul / Choice / Score questions about a JSON State, with calibrated per-option probabilities. Fits, ranked:

1. **Local drop-in for Jev (recommended first).** `TypeSafeClient` already takes `base_url`. Run `kev.serve` (MLX on the M2, ~10 GB) and point `TypeSafeJev` at it via a `JEV_BASE_URL` setting. Same questions, same code path, no API key, no cost, offline. Needs: a check that kev-4b's answers to the 4-level impact questions are sane vs Jev (side-by-side on ~20 dossiers). ADR 0001 untouched.
2. **More news questions, still capped adjustments.** Same mechanism, new zero-shot questions on the Dossier: rotation risk (cup week, dead rubber), likely XI strength, manager change, motivation. Each maps to a multiplier table like today. Stays inside ADR 0001.
3. **Shadow 1X2 opinion (no influence).** Ask Kev zero-shot "home / draw / away?" with a State of stats + odds; log it next to the stats Prediction, show it as a reference line, let the Prediction Log score it. Zero-shot can only use what the State says (no football priors trained in), so expect it to near-copy the odds; it's only useful as an experiment. Superseding ADR 0001 stays out unless it beats the stats model in the Log.
4. **Temperature-only calibration (optional, not training).** Fit one temperature on settled Predictions to calibrate Kev's impact-level probabilities. Cheap, no gradient updates, no GPU. Only worth it once enough Predictions are settled.

Not a fit without fine-tuning: Kev predicting xG or scorelines directly; that was the whole point of training and is dropped.

## 4. Open decisions for the redrawn map

- Pick the destination: (1) local Kev for Jev, (1)+(2), or also (3).
- kev-4b vs kev-0.8b on the M2 (latency per request vs answer quality).
- Keep Jev (TypeSafe) as fallback when local Kev is down, or replace it?
- Delete `~/.predict/kevfit/` (1 GB) and the archive branch, or keep them for (3)?
