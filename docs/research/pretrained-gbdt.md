# Pre-trained GBDT / ML football model: does a usable one exist?

Researched 2026-12-09. Scope: free, already-trained model we run as-is (no training our side) giving 1X2 and/or O/U 1.5/2.5 (or per-team expected goals) for EPL, La Liga, Bundesliga, Serie A, Ligue 1, UCL.

## Answer

**None worth it. Stay parametric only.**

- No maintained, documented, licensed model ships trained weights for these leagues. What exists falls into three groups. (a) Hobby repos with pickles that are stale, unlicensed or badly documented. (b) Hugging Face toy models with junk or missing metrics, or with features that leak in-match stats. (c) Academic challenge code without the GBDT weights.
- **None outputs O/U 1.5/2.5 or per-team xG** except `dagbolade/all_leagues-_prediction`. That repo has no licence, needs its whole pipeline to build features, and reports 1X2 log-loss 1.022. That is far behind bookmaker odds.
- Even in the best academic entries, ML does not beat the bookmaker. In the 2023 Soccer Prediction Challenge, Yeung et al.'s pi-rating model scored RPS 0.2195 against a bookmaker consensus of 0.2063 ([arXiv 2309.14807](https://arxiv.org/html/2309.14807v1)). The challenge organisers concluded that "relatively simple learning algorithms perform remarkably well compared to more complex" ones ([Berrar, Lopes & Dubitzky 2024, *Machine Learning* 113:8165–8204](https://link.springer.com/article/10.1007/s10994-024-06625-9); abstract via search, paywalled, not read in full).
- Free pre-match probabilities worth using instead:
  1. **Market odds from football-data.co.uk.** They are the de facto benchmark. Use them as a prior or a sanity check, not as a model input.
  2. **ClubElo `/Fixtures`.** It gives Elo-based goal-difference probabilities for upcoming games. That yields 1X2, not totals. It is optional, as a cross-check.
- Staleness risk is a deal-breaker for frozen weights. Promotions, transfers and managers shift team strength. A model frozen at its last training date ("trained_through") can only follow that through input features (Elo/form), and the teams it was trained on may be gone. Every candidate below is either frozen 1–2+ seasons ago or retrains itself on someone else's schedule.

## Candidates (ranked)

| # | Candidate | Predicts | Prediction-time inputs (free source?) | Licence | Trained / updated | Published accuracy | Status | Verdict |
|---|---|---|---|---|---|---|---|---|
| 1 | **Bookmaker odds** (football-data.co.uk CSVs) | 1X2, O/U 2.5 (implied) | Odds only (yes, free) | Free download (terms not checked here) | Every matchday | RPS 0.2063 on SPC-2023 matches, beats all ML entries cited ([Yeung et al.](https://arxiv.org/html/2309.14807v1)) | Live | **Use as benchmark/prior** (not a model, but the best "pre-trained" thing available) |
| 2 | **ClubElo `/Fixtures`** (`api.clubelo.com/Fixtures`) | P(goal diff) per upcoming fixture → 1X2 | None (hosted) | Free, no terms found | Live | None published | Live; we already use ClubElo ratings (`src/predict/sources/clubelo.py`) | Optional cross-check; no totals |
| 3 | [dagbolade/all_leagues-_prediction](https://github.com/dagbolade/all_leagues-_prediction) | 1X2 + goal totals, BTTS (from "one coherent score distribution") | 34 features incl. Elo, form, rest, Understat xG/xGA, H2H, built by its own `sportslab` pipeline | **None** (all rights reserved) | `trained_through` 2026-08-30, calibrated to 2026-10-30; last push 2026-10-31 | Holdout n=21,610 across 38 comps: acc 0.489, log-loss 1.022, Brier 0.613 (repo `manifest.json`) | Active, one-person, Windows-first | Reject: no licence, whole-pipeline lock-in, log-loss barely under a class-frequency baseline (≈1.07, computed) |
| 4 | [msoczi/football_predictions](https://github.com/msoczi/football_predictions) | 1X2 (XGBoost `multi:softprob`) + rule tree | 354 hand-made features from football-data.co.uk (form aggregates, shots, corners, cards, table position) | MIT | Last push 2024-03-22; trained on 7,210 rows | None published | Abandoned | Reject: stale ≥2.5 seasons, no metrics, top-5 leagues only (no UCL) |
| 5 | [calvinyeungck/Soccer-Prediction-Challenge-2023](https://github.com/calvinyeungck/Soccer-Prediction-Challenge-2023) | 1X2 | Berrar ratings from the challenge dataset (goals only) | Apache-2.0 | Data to April 2023; last push 2024-04-26 | RPS 0.2195 vs bookmaker 0.2063 | Paper code only | Reject: ships only the **NN** weights (`final_44_41.pt`); the CatBoost/pi-rating GBDT is not saved; stale |
| 6 | [ruslanmv/sports-trends-models](https://huggingface.co/ruslanmv/sports-trends-models) | 1X2 (sklearn HistGradientBoosting, isotonic) | Elo, form, H2H, rest, league strength (per `feature_schema.json`) | MIT | Retrained 2026-12-08 | `metrics.json`: **n=30, accuracy 1.0, log-loss 0.0143**: meaningless or leaking | Auto-retrained toy | Reject |
| 7 | [Bettensor/podos_soccer_model](https://huggingface.co/Bettensor/podos_soccer_model) | 1X2 (276K-param transformer) | 23 features incl. **same-match shots, corners, cards** (HS, AS, HST…) + odds | None stated | Updated 2024-08-15 | None; card admits home bias, overconfidence | Abandoned | Reject: needs in-match stats that don't exist before kickoff |
| 8 | Misc HF ([AmjadKha/FootballerModel](https://huggingface.co/AmjadKha/FootballerModel), [Decoder24/premier-league-prediction](https://huggingface.co/Decoder24/premier-league-prediction), [sergiopesch/wc2026-match-predictor](https://huggingface.co/sergiopesch/wc2026-match-predictor)) | 1X2 / WC only | Undocumented / internationals | None stated | 2024–2025 | Acc ~0.49–0.55 at best | Toy | Reject |
| 9 | [FootballGPT/football-model](https://github.com/FootballGPT/football-model) | 1X2 | Same files as #4 (`xgb_model.pkl`, `dicts2translate.pkl`…) | MIT | Created 2026-04 | None | Telegram tipster marketing | Reject: appears to be an uncredited copy of #4 |

### Packages and academic models (no trained weights to run)

- **penaltyblog** ([repo](https://github.com/martineastwood/penaltyblog), v1.13.2, 2026-11-24, MIT). Ships model *classes*: Poisson, Bivariate, Dixon-Coles, Bayesian, and Elo/Massey/Colley/Pi ratings. It also ships scrapers (Understat, ClubElo, FPL). It has no pre-trained weights. It is useful as a reference or dependency for our parametric core, which matches our plan anyway.
- **socceraction** ([repo](https://github.com/ML-KULeuven/socceraction), MIT). VAEP/xT value *on-ball actions* from event streams (StatsBomb/Opta/Wyscout). It does not predict match outcomes and ships no pretrained match model. Not applicable.
- **soccerdata / ScraperFC.** Data access only. No models.
- **Constantinou pi-football / Dolores.** These are Bayesian networks built in AgenaRisk. Only the papers are public ([pi-football](https://core.ac.uk/download/77039393.pdf); [Dolores](https://qmro.qmul.ac.uk/xmlui/bitstream/123456789/38063/1/Constantinou%20Dolores%20A%20model%202018%20Accepted.pdf)). No downloadable model was found. pi-ratings themselves are a formula, already available in penaltyblog.
- **2017 challenge winner** (Hubáček et al., gradient-boosted trees on relational features). Yeung et al. cite it inconsistently: they call it both the winner and give Berrar's k-NN (RPS 0.2149) as best. Its RPS is unverified. No released model found.
- **FiveThirtyEight SPI** (hosted, with goal projections). Frozen 2023-06-13 ([fivethirtyeight/data#335](https://www.github.com/fivethirtyeight/data/issues/335)). Dead.
- **API-Football `/predictions`.** Covered in a separate ticket. It is a hosted black box with no published calibration.
- **Kaggle.** No notebook found that ships a current saved model for these leagues. The well-known Kaggle soccer dataset covers 2008–2016 only.

## Why "parametric only" holds

1. No candidate beats market odds, and the best published ML entries are 6%+ worse in RPS than the bookmaker ([Yeung et al.](https://arxiv.org/html/2309.14807v1)).
2. Our needed outputs (O/U 1.5/2.5) come for free from a Dixon-Coles score matrix. Every GBDT candidate except #3 is 1X2-only.
3. Pickle/joblib from unknown authors runs arbitrary code on load. That is a security cost for no gain.
4. Frozen weights go stale for the current season. A time-decayed DC/π fit updates every matchday by construction.

## Unconfirmed

- The exact `/Fixtures` columns: goal-difference buckets are confirmed from third-party code ([ScraperFC](https://github.com/oseymour/ScraperFC/blob/main/src/ScraperFC/clubelo.py), [pitch-oracle-core](https://github.com/gmalbert/pitch-oracle-core/blob/main/fetch_clubelo.py)). Whether exact-score `R:x-y` columns are also present (which would allow O/U) was not verified, because api.clubelo.com timed out from here. Whether UCL fixtures are included was not verified either.
- The full 2023 SPC leaderboard: the official [results page](https://sites.google.com/view/2023soccerpredictionchallenge/results) embeds it as an image, and the Springer paper is paywalled. The figures above come from Yeung et al.
- The dagbolade class-frequency baseline (≈1.07) is my own calculation from typical H/D/A rates (~45/27/28%), not a number the repo reports.
