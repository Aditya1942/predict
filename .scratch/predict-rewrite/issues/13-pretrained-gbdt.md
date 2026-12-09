# Pre-trained GBDT football models, free and ready to use

Type: research
Status: resolved
Blocked by:

## Question

Is there a free, already-trained gradient-boosted (or similar ML) football model we can run as-is, with no training on our side, that outputs Match Result and/or Total Goals 1.5 / 2.5 probabilities (or Projected Goals) for top-5 leagues + Champions League? Cover open weights/models (GitHub, Hugging Face, Kaggle), hosted free APIs, their inputs at prediction time, licence, freshness (last updated / seasons trained on), any published accuracy (RPS/Brier/log-loss vs bookmakers), and whether the inputs are obtainable from our data sources. Recommend the best one, or say none is worth it.

## Answer

Full notes: `docs/research/pretrained-gbdt.md` on branch `research/pretrained-gbdt` (pushed, never merged).

**None worth it; stay parametric.**
- No maintained, licensed, documented pre-trained model for these Competitions exists. Closest: `dagbolade/all_leagues-_prediction` (current to 2026-08, 1X2 + totals) but no licence, tied to its own pipeline, log-loss 1.022 vs ~1.07 base-rate guess.
- Rest fail: `msoczi` XGBoost stale since 2024-03, no metrics; FootballGPT = uncredited copy of it; `ruslanmv` HF junk metrics; Podos needs in-match shots/corners; Yeung 2023 ships NN weights only; `penaltyblog`/`socceraction` no trained weights; pi-football/Dolores papers only; FiveThirtyEight frozen 2023-06.
- Context: best documented ML entry in 2023 Soccer Prediction Challenge RPS 0.2195 vs bookmakers 0.2063.
- Only one candidate gives O/U 1.5/2.5; our Dixon-Coles grid gives them free. Frozen models miss promotions, transfers, manager changes; time-decayed fit updates every matchday.
- Side options: football-data.co.uk odds as prior/benchmark (odds are out of scope); ClubElo `/Fixtures` as 1X2 cross-check (unverified columns, UCL coverage).
